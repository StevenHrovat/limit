"""The ETM: the top-level running system of the layered retriever, wired through GG messages and vAPI cards.

Source: StevenHrovat/gravity docs/unified/ETM.md section 2 (l. 103-110): a running system is states X with a step, a
factor fac: X -> [0, 1] ("the encoder factor of the boundary the next step crosses"), a mass >= 0, and the ledger law
mass(step x) <= e^delta * fac(x) * mass(x). Section 1 (l. 57): "A ledger is the full record of a run: the list of
factors paid and the list of amounts carried, step by step." Using this shape as a retrieval pipeline is OUR
interpretation; the ETM's universality over Kleene codes plays no role here.

For one query:
  root      LEDGER: every document, fac 1, mass 1
  layer A   PhaseLayer (IM_A = PhaseIM, one vector per document): fac_A = clip(c_A, 0, 1)^2, mass_A = fac_A * 1;
            the door keeps the k_a largest masses
  layer B   MWTranscoder (IM_B = vIIs): fac_B, mass_B = fac_B * mass_A
  vBox      IdentityCertifier: closure flags; collapsed open boxes dropped
  halt      after the last layer (balance), or when no candidate is left; ranking = closed first, then mass
Every hand-over is a sealed GGMessage checked twice (sender and Gate); every part's vAPI card is checked on every
message it emits. The ledger of each run is recorded with the digests of its messages.
"""
from collections import defaultdict
from typing import List, Optional

import numpy as np

from .gg import GGMessage, Gate, Kind, VAPICard, as_complex, compose, gg_content, gg_pack, gg_unpack, seal, unit_norm
from .transcoder import MWTranscoder, check_unit, encoder_factor
from .vbox import VBox


class ArrayQueryEncoder:
    """QueryEncoder over query codes precomputed by one layer's IM (batch encoding is an implementation detail)."""

    def __init__(self, name: str, codes: np.ndarray, open_slot: str, gg: bool = False):
        self.name = name
        self.gg = gg
        self.kind = Kind.GG_CODE if gg else Kind.QUERY_CODE
        codes = np.ascontiguousarray(codes, dtype=np.float32)
        self.codes = gg_pack(gg_content(as_complex(codes))) if gg else codes   # GG: 2m - 1 reals per query
        self.card = VAPICard(f"{name}.encode", "the query code has unit norm (identity kept)", open_slot, unit_norm)

    def encode(self, query_index: int, ttl: int) -> GGMessage:
        msg = seal(self.kind, self.name, query_index, ttl, vec=self.codes[query_index].copy())
        return self.card.assert_step(msg)


class PhaseLayer:
    """Layer A: single-vector PhaseIM scoring, then the door keeps the k_a largest masses."""

    def __init__(self, phase_docs: np.ndarray, k_a: Optional[int], gg: bool = False):
        check_unit(phase_docs, "layer A documents")
        self.docs = phase_docs
        self.gg = gg
        if gg:  # documents held as GG content (complex, leading phase removed)
            self.docs_c = gg_content(as_complex(phase_docs))
        self.k_a = k_a
        self._in_mass = None
        self.card = VAPICard("A:PhaseLayer.step", "fac in [0,1] and mass' <= fac * mass for every kept candidate",
                             "R136a1: the phase code keeps token identities apart (hash collisions negligible)",
                             self._law)

    def _law(self, msg):
        f, m = msg.fields["fac"], msg.fields["mass"]
        prev = self._in_mass[msg.fields["cand"]]
        return bool(np.all((f >= 0) & (f <= 1)) and np.all(m <= f * prev + 1e-12))

    def step(self, ledger: GGMessage, query: GGMessage) -> GGMessage:
        cand_in, mass_in = ledger.fields["cand"], ledger.fields["mass"]
        n = len(self.docs)
        full = len(cand_in) == n and bool(np.all(cand_in == np.arange(n)))
        if self.gg:
            qc = gg_unpack(query.fields["vec"])
            c = compose(qc, self.docs_c if full else self.docs_c[cand_in])
        else:
            c = self.docs @ query.fields["vec"] if full else self.docs[cand_in] @ query.fields["vec"]
        fac = encoder_factor(c).astype(np.float64)
        mass = fac * mass_in
        k = len(cand_in) if (self.k_a is None or self.k_a >= len(cand_in)) else self.k_a
        keep = np.sort(np.argpartition(-mass, k - 1)[:k]) if k < len(cand_in) else np.arange(len(cand_in))
        self._in_mass = np.zeros(n); self._in_mass[cand_in] = mass_in
        out = seal(Kind.LEDGER, "A:PhaseLayer", query.query_index, ledger.ttl,
                   cand=cand_in[keep].astype(np.int64), fac=fac[keep], mass=mass[keep],
                   best=np.full(len(keep), -1, dtype=np.int64))
        return self.card.assert_step(out)


class TranscoderLayer:
    """Layer B behind the MW transcoder (vIIs)."""

    def __init__(self, item_im, gg: bool = False):
        check_unit(item_im.item_vecs, "layer B vIIs")
        self.gg = gg
        self.tc = MWTranscoder(item_im, gg=gg)
        self._in_mass = None
        self.card = VAPICard("B:MWTranscoder.step", "fac in [0,1] and mass' <= fac * mass (floor 0)",
                             "fac = clip(c,0,1)^2 is the right transmission reading of the encoder at this door",
                             self._law)

    def _law(self, msg):
        f, m = msg.fields["fac"], msg.fields["mass"]
        return bool(np.all((f >= 0) & (f <= 1)) and np.all(m <= f * self._in_mass + 1e-12))

    def step(self, ledger: GGMessage, query: GGMessage) -> GGMessage:
        cand, mass_in = ledger.fields["cand"], ledger.fields["mass"]
        q = gg_unpack(query.fields["vec"]) if self.gg else query.fields["vec"]
        mass, fac, best = self.tc.carry(q, cand, mass_in)
        self._in_mass = mass_in
        out = seal(Kind.LEDGER, "B:MWTranscoder", query.query_index, ledger.ttl,
                   cand=cand.copy(), fac=np.asarray(fac, np.float64), mass=np.asarray(mass, np.float64),
                   best=np.asarray(best, np.int64))
        return self.card.assert_step(out)


class IdentityIndex:
    """Clause-level identity check: which documents have one clause containing every content token of the query."""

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


class IdentityCertifier:
    """vBox stage: closed when T (the clauses) alone gives X; collapsed open boxes (mass 0) are dropped."""

    def __init__(self, item_im, phase_im):
        self.index = IdentityIndex(item_im)
        self.phase_im = phase_im
        self.card = VAPICard("vBox.close", "no open box with mass <= 0 is passed on (no vacuous box)",
                             "R136a1: a clause containing every content token of q states that d answers q",
                             lambda m: bool(np.all(m.fields["closed"] | (m.fields["mass"] > 0))))

    def close(self, ledger: GGMessage, query_text: str) -> GGMessage:
        cand, mass = ledger.fields["cand"], ledger.fields["mass"]
        closing = self.index.closing_docs(self.phase_im.content_tokens(query_text))
        closed = np.fromiter((d in closing for d in cand.tolist()), dtype=bool, count=len(cand)) \
            if closing else np.zeros(len(cand), dtype=bool)
        keep = closed | (mass > 0.0)
        out = seal(Kind.VBOX_SET, "vBox", ledger.query_index, ledger.ttl, cand=cand[keep].copy(),
                   mass=mass[keep].copy(), closed=closed[keep], best=ledger.fields["best"][keep].copy())
        return self.card.assert_step(out)


class NullCertifier:
    """Ablation: no vBox stage (every box open, nothing dropped)."""
    card = VAPICard("noBox.close", "passes every candidate unchanged", "none", lambda m: True)

    def close(self, ledger: GGMessage, query_text: str) -> GGMessage:
        f = ledger.fields
        out = seal(Kind.VBOX_SET, "noBox", ledger.query_index, ledger.ttl, cand=f["cand"].copy(), mass=f["mass"].copy(),
                   closed=np.zeros(len(f["cand"]), dtype=bool), best=f["best"].copy())
        return self.card.assert_step(out)


class ETM:
    def __init__(self, doc_ids: List[str], phase_im, phase_docs: np.ndarray, item_im,
                 k_a: Optional[int] = 1000, use_vbox: bool = True, use_layer_a: bool = True, gg: bool = False):
        self.doc_ids = doc_ids
        self.gg = gg
        self.layer_a = PhaseLayer(phase_docs, k_a, gg=gg) if use_layer_a else None
        self.layer_b = TranscoderLayer(item_im, gg=gg)
        self.certifier = IdentityCertifier(item_im, phase_im) if use_vbox else NullCertifier()
        self.gate = Gate()

    def run_all(self, query_texts: List[str], q_phase: np.ndarray, q_items: np.ndarray, top: int = 100):
        n = len(self.doc_ids)
        enc_a = ArrayQueryEncoder("IM_A:PhaseIM", q_phase,
                                  "R136a1: tokens unseen in the corpus carry no evidence", gg=self.gg) if self.layer_a else None
        enc_b = ArrayQueryEncoder("IM_B:vII", q_items,
                                  "the off-the-shelf encoder places a query near the clause it asks about", gg=self.gg)
        qkind = Kind.GG_CODE if self.gg else Kind.QUERY_CODE
        g = self.gate
        rankings, ledgers = [], []
        for qi, text in enumerate(query_texts):
            ttl = 4  # doors: layer A, layer B, vBox, ranking
            msg = seal(Kind.LEDGER, "root", qi, ttl, cand=np.arange(n, dtype=np.int64), fac=np.ones(n),
                       mass=np.ones(n), best=np.full(n, -1, dtype=np.int64))
            ledger = [{"step": 0, "sender": "root", "n": n, "mass_sum": float(n), "digest": msg.digest[:12]}]
            if self.layer_a:
                msg = self.layer_a.step(g.receive(msg, Kind.LEDGER), g.receive(enc_a.encode(qi, 1), qkind))
                ledger.append({"step": 1, "sender": msg.sender, "n": int(len(msg.fields["cand"])),
                               "fac_mean": float(msg.fields["fac"].mean()), "mass_sum": float(msg.fields["mass"].sum()),
                               "digest": msg.digest[:12]})
            if len(msg.fields["cand"]) == 0:
                ledgers.append(ledger); rankings.append([]); continue  # halted: nothing left
            msg = self.layer_b.step(g.receive(msg, Kind.LEDGER), g.receive(enc_b.encode(qi, 1), qkind))
            ledger.append({"step": 2, "sender": msg.sender, "n": int(len(msg.fields["cand"])),
                           "fac_mean": float(msg.fields["fac"].mean()), "mass_sum": float(msg.fields["mass"].sum()),
                           "digest": msg.digest[:12]})
            box = g.receive(self.certifier.close(g.receive(msg, Kind.LEDGER), text), Kind.VBOX_SET)
            f = box.fields
            k = len(f["cand"])
            if isinstance(self.certifier, NullCertifier):
                order = np.lexsort((np.arange(k), -f["mass"]))
            else:
                order = np.lexsort((np.arange(k), -f["mass"], ~f["closed"]))  # closed first, then mass
            order = order[:top]
            boxes = [VBox(doc_id=self.doc_ids[f["cand"][i]], claim="answers query", evidence=f"clause {int(f['best'][i])}",
                          open_step=None if f["closed"][i] else f"semantic match, mass={f['mass'][i]:.3f}",
                          mass=float(f["mass"][i])) for i in order]
            ledger.append({"step": 3, "sender": "halt", "closed": sum(bx.closed for bx in boxes),
                           "returned": len(boxes), "digest": box.digest[:12]})
            ledgers.append(ledger)
            rankings.append([bx.doc_id for bx in boxes])
        return rankings, ledgers
