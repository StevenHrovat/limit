"""Baselines run in the same harness: BM25, single-vector dense, single-vector PhaseIM, ColBERT-style MaxSim."""
import math
import os
from collections import Counter
from typing import List

import numpy as np
import scipy.sparse as sp

from .im import encode_cached, pca_basis, project
from .text import tokens


def topk_strict(scores: np.ndarray, k: int) -> np.ndarray:
    """Indices of the k best scores; ties broken by corpus order (lower index first)."""
    k = min(k, scores.shape[0])
    part = np.argpartition(-scores, k - 1)[:k]
    # make sure no tied element just outside the cut is preferred over an earlier one
    thresh = scores[part].min()
    cand = np.nonzero(scores >= thresh)[0]
    order = np.lexsort((cand, -scores[cand]))
    return cand[order][:k]


class BM25:
    """Okapi BM25 with Anserini's default k1 = 0.9, b = 0.4 (fixed before any run), same tokeniser as everything else."""

    def __init__(self, k1: float = 0.9, b: float = 0.4):
        self.k1, self.b = k1, b

    def fit(self, texts: List[str]):
        toks = [tokens(t) for t in texts]
        df = Counter()
        for ts in toks:
            df.update(set(ts))
        self.vocab = {t: i for i, t in enumerate(sorted(df))}
        n = len(texts)
        dfa = np.array([df[t] for t in sorted(df)], dtype=np.float64)
        self.idf = np.log(1.0 + (n - dfa + 0.5) / (dfa + 0.5))
        lens = np.array([len(ts) for ts in toks], dtype=np.float64)
        avg = lens.mean()
        rows, cols, vals = [], [], []
        for d, ts in enumerate(toks):
            norm = self.k1 * (1 - self.b + self.b * lens[d] / avg)
            for t, tf in Counter(ts).items():
                j = self.vocab[t]
                rows.append(j); cols.append(d)
                vals.append(self.idf[j] * tf * (self.k1 + 1) / (tf + norm))
        self.mat = sp.csr_matrix((vals, (rows, cols)), shape=(len(self.vocab), n), dtype=np.float64)
        self.postings_per_doc = len(vals) / n
        self.posting_len = np.diff(self.mat.indptr)
        return self

    def search(self, queries: List[str], top: int = 100):
        out, touched = [], []
        for q in queries:
            ids = [self.vocab[t] for t in set(tokens(q)) if t in self.vocab]
            if ids:
                s = np.asarray(self.mat[ids].sum(axis=0)).ravel()
                touched.append(int(self.posting_len[ids].sum()))
            else:
                s = np.zeros(self.mat.shape[1]); touched.append(0)
            out.append(topk_strict(s, top))
        return out, float(np.mean(touched))


def dense_search(q: np.ndarray, d: np.ndarray, top: int = 100, chunk: int = 128):
    out = []
    for s in range(0, q.shape[0], chunk):
        sc = q[s:s + chunk] @ d.T
        out.extend(topk_strict(row, top) for row in sc)
    return out


class ColBERTMaxSim:
    """Late interaction with a real small ColBERT checkpoint (pylate), optional PCA to r dims (fitted on
    document token vectors only). Exhaustive MaxSim over the whole corpus (no PLAID / no pruning)."""

    def __init__(self, model_name: str = "answerdotai/answerai-colbert-small-v1", cache_dir: str = "", threads: int = 4):
        self.model_name = model_name
        self.cache_dir = cache_dir
        self.threads = threads

    def _model(self):
        import torch
        from pylate import models
        torch.set_num_threads(self.threads)
        return models.ColBERT(model_name_or_path=self.model_name, device="cpu")

    def encode(self, docs: List[str], queries: List[str], tag: str):
        base = os.path.join(self.cache_dir, f"{tag}-colbert-{self.model_name.replace('/', '_')}")
        if os.path.exists(base + "-docs.npy"):
            flat = np.load(base + "-docs.npy"); offs = np.load(base + "-offs.npy")
            qv = np.load(base + "-queries.npy")
        else:
            m = self._model()
            dv = m.encode(docs, is_query=False, batch_size=64, show_progress_bar=False)
            qv = np.stack(m.encode(queries, is_query=True, batch_size=64, show_progress_bar=False)).astype(np.float32)
            lens = np.array([len(x) for x in dv])
            offs = np.concatenate([[0], np.cumsum(lens)])
            flat = np.concatenate(dv).astype(np.float16)
            os.makedirs(self.cache_dir, exist_ok=True)
            np.save(base + "-docs.npy", flat); np.save(base + "-offs.npy", offs); np.save(base + "-queries.npy", qv)
        self.flat, self.offs, self.qv = flat, offs, qv
        self.mean_tokens = float(np.diff(offs).mean())
        self.full_dim = flat.shape[1]
        return self

    def search(self, r: int = 0, top: int = 100, seed: int = 0, doc_chunk: int = 2000, q_batch: int = 8):
        """Exhaustive MaxSim, streamed over document chunks so that no padded copy of the whole corpus is held.
        Returns (rankings, dim, lmax, seconds_scoring); PCA fitting is excluded from the timing."""
        import time
        import torch
        torch.set_num_threads(self.threads)
        qv = self.qv
        mean = basis = None
        if r and r < self.full_dim:
            rng = np.random.default_rng(seed)
            pick = np.sort(rng.choice(self.flat.shape[0], size=min(200_000, self.flat.shape[0]), replace=False))
            mean, basis = pca_basis(self.flat[pick].astype(np.float32), r)
            qv = project(qv.reshape(-1, qv.shape[-1]), mean, basis).reshape(qv.shape[0], qv.shape[1], r)
        dim = qv.shape[-1]
        n = len(self.offs) - 1
        lens = np.diff(self.offs)
        lmax = int(lens.max())
        Q = torch.from_numpy(np.ascontiguousarray(qv, dtype=np.float32))
        scores = torch.empty((Q.shape[0], n))
        t0 = time.time()
        for ds in range(0, n, doc_chunk):
            de = min(n, ds + doc_chunk)
            block = self.flat[self.offs[ds]:self.offs[de]].astype(np.float32)
            if basis is not None:
                block = project(block, mean, basis)
            cl = lens[ds:de]
            cm = int(cl.max())
            pad = np.zeros((de - ds, cm, dim), dtype=np.float32)
            mask = np.arange(cm)[None, :] < cl[:, None]
            pad[mask] = block
            P = torch.from_numpy(pad); M = torch.from_numpy(mask)
            for qs in range(0, Q.shape[0], q_batch):
                sim = torch.einsum("nld,bqd->bnlq", P, Q[qs:qs + q_batch])
                sim.masked_fill_(~M[None, :, :, None], float("-inf"))
                scores[qs:qs + q_batch, ds:de] = sim.max(dim=2).values.sum(dim=-1)
        out = [topk_strict(row, top) for row in scores.numpy()]
        return out, dim, lmax, time.time() - t0
