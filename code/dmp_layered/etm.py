"""The ETM: the top-level running system of the layered retriever.

Source: StevenHrovat/gravity docs/unified/ETM.md section 2 (lines 103-110): a running system is states X with a
step, a factor fac: X -> [0, 1] ("the encoder factor of the boundary the next step crosses"), a mass >= 0, and
the ledger law mass(step x) <= e^delta * fac(x) * mass(x). Section 1: "A ledger is the full record of a run:
the list of factors paid and the list of amounts carried, step by step." The ETM paper object itself is a
universal machine over Kleene codes; using its running-system shape as a retrieval pipeline is OUR
interpretation.

Here, for one query:
  state   = (layer l, candidate documents, their masses)
  layer 0 = every document with mass 1 (every document exists with one unit)
  step 1  = layer A: PhaseIM single vector; fac_A = clip(c_A, 0, 1)^2; the door keeps the k_a largest masses
  step 2  = MW transcoder into layer B (vIIs); fac_B per candidate; mass_B = fac_B * mass_A
  halt    = after the last layer (balance), or earlier when no candidate is left
  output  = one vBox per surviving candidate, closed boxes first, then by mass; collapsed boxes dropped
The ledger of each run (factors paid and masses carried per step) is kept for audit.
"""
from collections import defaultdict
from typing import Dict, List, Optional

import numpy as np

from .transcoder import MWTranscoder, check_unit, encoder_factor
from .vbox import VBox


class IdentityIndex:
    """Clause-level identity check for vBox closure: which documents have one clause containing every
    content token of the query. Built from the clause table of DenseItemIM (no vectors involved)."""

    def __init__(self, item_im):
        self.postings = defaultdict(set)
        for u, toks in enumerate(item_im.item_tokens):
            for t in toks:
                self.postings[t].add(u)
        self.item_docs = defaultdict(list)
        for d, idx in enumerate(item_im.doc_item_idx):
            for u in set(idx.tolist()):
                self.item_docs[u].append(d)

    def closing_docs(self, content_tokens) -> set:
        if not content_tokens:
            return set()
        sets = sorted((self.postings.get(t, set()) for t in content_tokens), key=len)
        items = set(sets[0])
        for s in sets[1:]:
            items &= s
            if not items:
                return set()
        docs = set()
        for u in items:
            docs.update(self.item_docs[u])
        return docs


class ETM:
    def __init__(self, doc_ids: List[str], phase_im, phase_docs: np.ndarray, item_im,
                 k_a: Optional[int] = 1000, use_vbox: bool = True, use_layer_a: bool = True):
        self.doc_ids = doc_ids
        self.phase_im = phase_im
        self.phase_docs = phase_docs
        self.item_im = item_im
        self.k_a = k_a
        self.use_vbox = use_vbox
        self.use_layer_a = use_layer_a
        self.transcoder = MWTranscoder(item_im)
        self.identity = IdentityIndex(item_im) if use_vbox else None
        check_unit(phase_docs, "layer A documents")
        check_unit(item_im.item_vecs, "layer B vIIs")

    def run_all(self, query_texts: List[str], q_phase: np.ndarray, q_items: np.ndarray, top: int = 100):
        n = len(self.doc_ids)
        rankings, ledgers = [], []
        chunk = 64
        for s in range(0, len(query_texts), chunk):
            if self.use_layer_a:
                c_a = q_phase[s:s + chunk] @ self.phase_docs.T     # (chunk, n)
            for j in range(min(chunk, len(query_texts) - s)):
                qi = s + j
                ledger = [{"step": 0, "layer": "root", "n": n, "mass_sum": float(n)}]
                mass0 = np.ones(n)
                if self.use_layer_a:
                    fac_a = encoder_factor(c_a[j])
                    mass_a = fac_a * mass0
                    k = n if (self.k_a is None or self.k_a >= n) else self.k_a
                    cand = np.argpartition(-mass_a, k - 1)[:k] if k < n else np.arange(n)
                    cand = np.sort(cand)  # corpus order, so ties never depend on argpartition
                    m = mass_a[cand]
                    ledger.append({"step": 1, "layer": "A:PhaseIM", "n": int(len(cand)),
                                   "fac_mean": float(fac_a[cand].mean()), "mass_sum": float(m.sum())})
                else:
                    cand, m = np.arange(n), mass0
                if len(cand) == 0:
                    ledgers.append(ledger); rankings.append([]); continue  # halted: nothing left
                mass_b, fac_b, best = self.transcoder.carry(q_items[qi], cand, m)
                ledger.append({"step": 2, "layer": "B:vII", "n": int(len(cand)),
                               "fac_mean": float(fac_b.mean()), "mass_sum": float(mass_b.sum())})
                closing = self.identity.closing_docs(self.phase_im.content_tokens(query_texts[qi])) if self.use_vbox else set()
                closed = np.fromiter((d in closing for d in cand.tolist()), dtype=bool, count=len(cand)) \
                    if closing else np.zeros(len(cand), dtype=bool)
                keep = np.ones(len(cand), dtype=bool)
                if self.use_vbox:
                    keep = closed | (mass_b > 0.0)          # collapsed open boxes are vacuous: dropped
                    order = np.lexsort((np.arange(len(cand)), -mass_b, ~closed))  # closed first, then mass
                else:
                    order = np.lexsort((np.arange(len(cand)), -mass_b))
                order = order[keep[order]][:top]
                boxes = [VBox(doc_id=self.doc_ids[cand[i]], claim="answers query",
                              evidence=f"clause {int(best[i])}",
                              open_step=None if closed[i] else f"semantic match, mass={mass_b[i]:.3f}",
                              mass=float(mass_b[i])) for i in order]
                ledger.append({"step": 3, "layer": "halt", "closed": sum(bx.closed for bx in boxes[:top]),
                               "returned": min(top, len(boxes))})
                ledgers.append(ledger)
                rankings.append([bx.doc_id for bx in boxes[:top]])
        return rankings, ledgers
