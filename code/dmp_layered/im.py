"""Per-layer embedding engines ("IM", one custom engine per layer).

Source for the reading used here (see DMP_REPORT.md, glossary): StevenHrovat/im README.md, "A second
reading of the letters: Identity Multiplication ... multiplication by a number on the unit circle, which
keeps the norm and moves only the phase, so what is carried keeps its identity across every step."
Turning that sentence into a retrieval encoder is OUR interpretation, not Steven's specification:

  PhaseIM      every token identity is a vector of unit-modulus complex numbers (phases on the unit
               circle); a text is the idf-weighted sum of its tokens' phase vectors; stored as 2*D reals.
               This is a single vector per document (the paper's sign-rank bound applies to it).
  DenseItemIM  every clause of a document (an "item") gets its own unit-norm vector from a small
               off-the-shelf sentence encoder, reduced to r dimensions by PCA fitted on corpus clauses
               only (no queries, no qrels). These per-item vectors are what we call vIIs.
"""
import math
import os
from collections import Counter
from typing import Dict, List, Sequence

import numpy as np
import scipy.sparse as sp

from .text import clauses, tokens


class PhaseIM:
    """Unit-circle phase code (complex random features) over tokens, idf weighted."""

    def __init__(self, dim: int = 256, seed: int = 0):
        self.dim = dim
        self.seed = seed

    def fit(self, texts: Sequence[str]):
        toks = [tokens(t) for t in texts]
        df = Counter()
        for ts in toks:
            df.update(set(ts))
        self.n_docs = len(texts)
        self.vocab = {t: i for i, t in enumerate(sorted(df))}
        self.df = np.array([df[t] for t in sorted(df)], dtype=np.float64)
        self.idf = np.log(self.n_docs / self.df)
        rng = np.random.default_rng(self.seed)
        theta = rng.uniform(0.0, 2.0 * math.pi, size=(len(self.vocab), self.dim)).astype(np.float32)
        # real representation of the complex phase vector: [cos | sin]
        self.phase = np.concatenate([np.cos(theta), np.sin(theta)], axis=1) / math.sqrt(self.dim)
        self._doc_tokens = toks
        return self

    def _weights(self, list_of_tokens: List[List[str]]) -> sp.csr_matrix:
        rows, cols, vals = [], [], []
        for r, ts in enumerate(list_of_tokens):
            for t, tf in Counter(ts).items():
                j = self.vocab.get(t)
                if j is None:
                    continue  # a token unseen in the corpus carries no evidence in this index
                rows.append(r)
                cols.append(j)
                vals.append(tf * self.idf[j])
        return sp.csr_matrix((vals, (rows, cols)), shape=(len(list_of_tokens), len(self.vocab)), dtype=np.float32)

    def _encode(self, list_of_tokens):
        w = self._weights(list_of_tokens)
        out = np.zeros((w.shape[0], 2 * self.dim), dtype=np.float32)
        step = 5000
        for s in range(0, w.shape[0], step):
            out[s:s + step] = w[s:s + step] @ self.phase
        n = np.linalg.norm(out, axis=1, keepdims=True)
        n[n == 0] = 1.0
        return out / n

    def encode_corpus(self) -> np.ndarray:
        return self._encode(self._doc_tokens)

    def encode_queries(self, texts: Sequence[str]) -> np.ndarray:
        return self._encode([tokens(t) for t in texts])

    def stored_floats_per_doc(self) -> int:
        return 2 * self.dim

    def content_tokens(self, text: str, max_df_share: float = 0.5) -> frozenset:
        """Query tokens that can carry identity evidence: seen in the corpus, in at most half the documents."""
        out = set()
        for t in tokens(text):
            j = self.vocab.get(t)
            if j is not None and self.df[j] <= max_df_share * self.n_docs:
                out.add(t)
        return frozenset(out)


def _st_model(name: str, threads: int):
    import torch
    from sentence_transformers import SentenceTransformer
    torch.set_num_threads(threads)
    return SentenceTransformer(name, device="cpu")


def encode_cached(model_name: str, texts: List[str], cache_path: str, threads: int = 4, batch_size: int = 128) -> np.ndarray:
    if cache_path and os.path.exists(cache_path):
        arr = np.load(cache_path)
        if arr.shape[0] == len(texts):
            return arr
    model = _st_model(model_name, threads)
    arr = model.encode(texts, batch_size=batch_size, normalize_embeddings=True, show_progress_bar=False,
                       convert_to_numpy=True).astype(np.float32)
    if cache_path:
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        np.save(cache_path, arr)
    return arr


def pca_basis(x: np.ndarray, r: int):
    """Deterministic PCA (eigendecomposition of the covariance). Returns (mean, basis[d, r])."""
    mean = x.mean(axis=0)
    xc = x - mean
    cov = (xc.T @ xc) / max(1, xc.shape[0] - 1)
    w, v = np.linalg.eigh(cov.astype(np.float64))
    order = np.argsort(w)[::-1][:r]
    basis = v[:, order]
    # fix the sign of each axis deterministically
    basis *= np.sign(basis[np.abs(basis).argmax(axis=0), np.arange(basis.shape[1])])
    return mean.astype(np.float32), basis.astype(np.float32)


def project(x: np.ndarray, mean: np.ndarray, basis: np.ndarray) -> np.ndarray:
    y = (x - mean) @ basis
    n = np.linalg.norm(y, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return (y / n).astype(np.float32)


class DenseItemIM:
    """Clause-level vectors (vIIs) from a small sentence encoder, PCA-reduced to r dims."""

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2", r: int = 64,
                 cache_dir: str = "", threads: int = 4):
        self.model_name = model_name
        self.r = r
        self.cache_dir = cache_dir
        self.threads = threads

    def fit(self, doc_texts: Sequence[str], tag: str):
        self.doc_items: List[List[str]] = [clauses(t) for t in doc_texts]
        uniq: Dict[str, int] = {}
        for items in self.doc_items:
            for it in items:
                if it not in uniq:
                    uniq[it] = len(uniq)
        self.unique_items = list(uniq)
        self.item_tokens = [frozenset(tokens(it)) for it in self.unique_items]
        cache = os.path.join(self.cache_dir, f"{tag}-items-{self.model_name.replace('/', '_')}.npy") if self.cache_dir else ""
        full = encode_cached(self.model_name, self.unique_items, cache, self.threads)
        self.full_dim = full.shape[1]
        self.mean, self.basis = pca_basis(full, self.r)
        self.item_vecs = project(full, self.mean, self.basis)  # one row per unique clause
        # doc -> indices into the unique clause table (an implementation detail; the budget counts
        # every clause of every document as stored, i.e. no cross-document deduplication)
        self.doc_item_idx = [np.array([uniq[it] for it in items], dtype=np.int64) for items in self.doc_items]
        # run 3: a document without any clause (one in Quora: ".") gets one zero vector (it scores 0); none in LIMIT
        self.n_docs_without_clause = sum(len(x) == 0 for x in self.doc_item_idx)
        if self.n_docs_without_clause:
            zero = self.item_vecs.shape[0]
            self.item_vecs = np.vstack([self.item_vecs, np.zeros((1, self.item_vecs.shape[1]), np.float32)])
            self.doc_item_idx = [x if len(x) else np.array([zero], dtype=np.int64) for x in self.doc_item_idx]
        lens = np.array([len(x) for x in self.doc_item_idx])
        self.offsets = np.concatenate([[0], np.cumsum(lens)])
        self.flat_idx = np.concatenate(self.doc_item_idx)
        self.mean_items = float(lens.mean())
        return self

    def encode_queries(self, texts: Sequence[str], tag: str) -> np.ndarray:
        cache = os.path.join(self.cache_dir, f"{tag}-queries-{self.model_name.replace('/', '_')}.npy") if self.cache_dir else ""
        full = encode_cached(self.model_name, list(texts), cache, self.threads)
        return project(full, self.mean, self.basis)

    def doc_vectors(self, d: int) -> np.ndarray:
        return self.item_vecs[self.doc_item_idx[d]]

    def stored_floats_per_doc(self) -> float:
        return self.mean_items * self.r
