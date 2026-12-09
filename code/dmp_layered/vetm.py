"""The vETM: root E0 (registry + controlled English + verified claim units), spokes attached in parallel, a hub that fuses.

Interpretation notes (docs/vETM-E0-CLM-design.md): the hub-and-spoke reading, the .CLM file format, the vII types, the
judge, and "GG on" for symbolic messages are OURS. Steven's: one central meaning space at the root; hyper-layers attach to it
in parallel through vII-typed vAPIs that keep the narrow GG channel specs; E0 plus the .CLM is one vETM.

No spoke ever receives another spoke's output, and none removes a candidate for another: numeric spokes score every
document, symbolic spokes return a set, and the hub fuses by a fixed weighted sum.
"""
import hashlib
import os
import re
from array import array
from collections import Counter
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import yaml

from .e0 import Registry, parse_doc, parse_sentence, render_query
from .gg import (GG_VERSION, SCHEMA, GGMessage, Gate, Kind, Refuted, VAPICard, as_complex, compose, gg_content, gg_pack,
                 gg_unpack, seal, unit_norm)
from .judge import Judge, qhash_of
from .text import clauses
from .vii import Door

# ---- the .CLM file ---------------------------------------------------------------------------------------------

DTYPES = {"int64": np.int64, "float64": np.float64, "float32": np.float32, "bool": np.bool_, "uint8": np.uint8}
ROLES = ("proposer", "scorer")
CODECS = ("xor-lead", "nearest-code", "registry-ids")   # run 3: every layer declares its vII codec
COMBINE = ("sum",)


class CLMError(ValueError):
    pass


def parse_field_spec(spec: str):
    m = re.fullmatch(r"(int64|float64|float32|bool|uint8)\[([0-9]+)\]", str(spec))
    if not m:
        raise CLMError("field spec %r is not <dtype>[<ndim>]" % (spec,))
    return DTYPES[m.group(1)], int(m.group(2))


def validate_message_decl(decl: dict, where: str):
    """A vAPI message declaration must equal the GG spec of its kind: version, field names, dtypes, ranks."""
    try:
        kind = Kind(decl["kind"])
    except (KeyError, ValueError):
        raise CLMError("%s: unknown message kind %r" % (where, decl.get("kind")))
    if decl.get("gg_version", GG_VERSION) != GG_VERSION:
        raise CLMError("%s: gg_version %r != %d" % (where, decl.get("gg_version"), GG_VERSION))
    declared = {k: parse_field_spec(v) for k, v in decl["fields"].items()}
    spec = {k: (np.dtype(d), n) for k, (d, n) in SCHEMA[kind].items()}
    got = {k: (np.dtype(d), n) for k, (d, n) in declared.items()}
    if got != spec:
        raise CLMError("%s: fields of %s do not equal the GG spec (%s vs %s)" % (where, kind.value, sorted(got), sorted(spec)))
    return kind


@dataclass
class CLM:
    data: dict
    base_dir: str

    @property
    def layers(self) -> List[dict]:
        return self.data["layers"]

    def layer(self, lid: str) -> dict:
        return next(l for l in self.layers if l["id"] == lid)

    @property
    def registry_path(self) -> str:
        return os.path.join(self.base_dir, self.data["e0"]["registry"]["file"])


def load_clm(path: str, check_registry: bool = True) -> CLM:
    with open(path, "r", encoding="utf-8") as f:
        d = yaml.safe_load(f)
    if not isinstance(d, dict) or d.get("clm_version") != 1:
        raise CLMError("clm_version must be 1")
    for k in ("name", "e0", "hub", "layers"):
        if k not in d:
            raise CLMError("missing section %r" % k)
    reg = d["e0"].get("registry", {})
    for k in ("file", "registry_version", "grammar", "sha256"):
        if k not in reg:
            raise CLMError("e0.registry.%s missing" % k)
    frames = {f["id"] for f in d["e0"].get("frames", [])}
    if d["hub"].get("combine") not in COMBINE:
        raise CLMError("hub.combine must be one of %s" % (COMBINE,))
    ids = [l["id"] for l in d["layers"]]
    if len(set(ids)) != len(ids):
        raise CLMError("layer ids are not unique")
    for l in d["layers"]:
        if l.get("role") not in ROLES:
            raise CLMError("layer %s: role must be one of %s" % (l.get("id"), ROLES))
        if not l.get("vii_type"):
            raise CLMError("layer %s: vii_type missing" % l["id"])
        if l.get("codec", {}).get("name") not in CODECS:
            raise CLMError("layer %s: codec (its vII: encode / decode pattern) missing or unknown" % l["id"])
        vapi = l.get("vapi", {})
        card = vapi.get("card", {})
        if not card.get("claim") or not card.get("open_slot"):
            raise CLMError("layer %s: the vAPI card needs a claim and a named open slot" % l["id"])
        decls = vapi.get("accepts", []) + vapi.get("emits", [])
        if not vapi.get("emits"):
            raise CLMError("layer %s emits nothing" % l["id"])
        for decl in decls:
            validate_message_decl(decl, "layer %s" % l["id"])
        if l.get("map", {}).get("frame") not in frames:
            raise CLMError("layer %s: map.frame %r is not declared in e0.frames" % (l["id"], l.get("map", {}).get("frame")))
    clm = CLM(d, os.path.dirname(os.path.abspath(path)))
    if check_registry:
        rp = clm.registry_path
        if not os.path.exists(rp):
            raise CLMError("registry file %s not found" % rp)
        r = Registry.load(rp)
        if r.sha256 != reg["sha256"]:
            raise CLMError("registry hash %s != pinned %s" % (r.sha256, reg["sha256"]))
        if r.version != reg["registry_version"] or r.grammar != reg["grammar"]:
            raise CLMError("registry version or grammar differs from the .CLM")
    return clm


# ---- claim units, proposers -----------------------------------------------------------------------------------

@dataclass
class Batch:
    doc: int
    attr: List[int]
    start: List[int]
    end: List[int]
    quotes: List[str]


def clause_spans(text: str) -> List[Tuple[int, int]]:
    """Byte spans of the clauses `text.clauses` returns (same strip and leading-'and ' rules)."""
    cuts = [m.start() for m in re.finditer(r"[,;.]", text)] + [len(text)]
    spans, start = [], 0
    for c in cuts:
        seg = text[start:c]
        a = start + (len(seg) - len(seg.lstrip()))
        b = start + len(seg.rstrip())
        if b > a and text[a:b].lower().startswith("and "):
            a += 4
            a += len(text[a:b]) - len(text[a:b].lstrip())
        if b > a:
            spans.append((a, b))
        start = c + 1
    if text.isascii():
        return spans
    cum = np.concatenate([[0], np.cumsum([len(ch.encode("utf-8")) for ch in text])])
    return [(int(cum[a]), int(cum[b])) for a, b in spans]


class GrammarProposer:
    """Spoke `grammar`: reads each document with the document grammar and proposes one unit per unambiguous item."""
    name = "grammar"

    def __init__(self, reg: Registry, passages: Sequence[bytes]):
        self.reg, self.passages = reg, passages
        self.open_regions: List[Tuple[int, int, int, str]] = []
        self.door = Door(self.name)
        self.card = VAPICard("grammar.propose", "every unit names registry IDs and a byte span inside its passage",
                             "R136a1: the document grammar reads LIMIT's sentences (one verb, ', ' lists, one final ' and ')",
                             lambda m: units_in_range(m, reg, passages))

    def propose(self, d: int) -> Batch:
        p = self.passages[d - 1]
        dp = parse_doc(p, self.reg.doc[d]["label"])
        for s, e, why in dp.opens:
            self.open_regions.append((d, s, e, why))
        attrs, st, en, qs = [], [], [], []
        for s, e in dp.items:
            q = p[s:e].decode("utf-8")
            attrs.append(self.reg.attr_by_label[q]); st.append(s); en.append(e); qs.append(q)
        return Batch(d, attrs, st, en, qs)


class VIIProposer:
    """Spoke `vii_proposer`: for each clause, the registry attribute whose label vector is nearest (r=64 dot product).
    It guesses; the judge decides. No similarity threshold."""
    name = "vii_proposer"

    def __init__(self, reg: Registry, passages: Sequence[bytes], texts: Sequence[str], item_im, attr_vecs: np.ndarray):
        self.reg, self.passages, self.texts, self.im = reg, passages, texts, item_im
        U = item_im.item_vecs.shape[0]
        nearest = np.zeros(U, dtype=np.int64)
        for s in range(0, U, 4096):
            nearest[s:s + 4096] = np.argmax(item_im.item_vecs[s:s + 4096] @ attr_vecs[1:].T, axis=1) + 1
        self.nearest = nearest
        self.door = Door(self.name)
        self.card = VAPICard("vii_proposer.propose", "every unit names registry IDs and a byte span inside its passage",
                             "the off-the-shelf encoder puts a clause near the label of the attribute it states",
                             lambda m: units_in_range(m, reg, passages))

    def propose(self, d: int) -> Batch:
        t, p = self.texts[d - 1], self.passages[d - 1]
        spans = clause_spans(t)
        uidx = self.im.doc_item_idx[d - 1]
        if len(spans) != len(uidx):
            raise RuntimeError("clause spans and clause vectors disagree on document %d" % d)
        return Batch(d, [int(self.nearest[u]) for u in uidx], [s for s, _ in spans], [e for _, e in spans],
                     [p[s:e].decode("utf-8") for s, e in spans])


def units_in_range(msg: GGMessage, reg: Registry, passages: Sequence[bytes]) -> bool:
    f = msg.fields
    if len(f["doc"]) == 0:
        return True
    if not (np.all((f["doc"] >= 1) & (f["doc"] <= reg.n_docs)) and np.all((f["attr"] >= 1) & (f["attr"] <= reg.n_attrs))):
        return False
    d = int(f["doc"][0])
    return bool(np.all(f["doc"] == d) and np.all(f["start"] >= 0) and np.all(f["end"] > f["start"])
                and np.all(f["end"] <= len(passages[d - 1])))


# ---- E0.claims: the verified units ----------------------------------------------------------------------------

class E0Claims:
    """E0.claims: only judge-PASS units. Doc and attr are registry numbers; (start, end) is the provenance."""

    def __init__(self, n_docs: int, n_attrs: int, doc, attr, start, end):
        doc, attr, start, end = (np.asarray(x, dtype=np.int64) for x in (doc, attr, start, end))
        # one unit per (doc, attr): the first one given wins
        key = doc * (n_attrs + 1) + attr
        _, first = np.unique(key, return_index=True)
        first.sort()
        self.doc, self.attr, self.start, self.end = doc[first], attr[first], start[first], end[first]
        self.n_docs, self.n_attrs = n_docs, n_attrs
        order = np.lexsort((self.doc, self.attr))
        self._docs_by_attr = self.doc[order]
        self._ptr = np.concatenate([[0], np.cumsum(np.bincount(self.attr, minlength=n_attrs + 1))])

    def __len__(self):
        return len(self.doc)

    def docs_for(self, attr: int) -> np.ndarray:
        return self._docs_by_attr[self._ptr[attr]:self._ptr[attr + 1]]

    def sha256(self) -> str:
        o = np.lexsort((self.attr, self.doc))
        h = hashlib.sha256()
        for a in (self.doc, self.attr, self.start, self.end):
            h.update(np.ascontiguousarray(a[o]).tobytes())
        return h.hexdigest()


@dataclass
class BuildResult:
    per_proposer: Dict[str, dict]
    pass_units: Dict[str, Tuple[array, array, array, array]]   # per proposer: doc, attr, start, end of its PASS units
    open_regions: List[Tuple[int, int, int, str]]
    seconds: float


def build_e0(reg: Registry, passages: Sequence[bytes], proposers: Sequence, judge: Judge, gg: bool,
             reject_log=None, log_cap: int = 100000, progress: Optional[Callable[[int], None]] = None) -> BuildResult:
    """Run every proposer on every document; the judge decides each unit; conservation is asserted."""
    import json
    import time
    t0 = time.time()
    st = {p.name: {"proposed": 0, "pass_new": 0, "pass_dup": 0, "fail": 0, "open": 0, "reasons": Counter()} for p in proposers}
    passed = {p.name: (array("q"), array("q"), array("q"), array("q")) for p in proposers}
    logged = 0
    seen_in_prop = {p.name: set() for p in proposers}
    for d in range(1, reg.n_docs + 1):
        seen_union = set()
        did = reg.doc_id(d)
        for p in proposers:
            seen_p = set()
            b = p.propose(d)
            k = len(b.attr)
            if k == 0:
                continue
            if gg:
                qh = np.array([qhash_of(q.encode("utf-8")) for q in b.quotes], dtype=np.int64)
                msg = seal(Kind.CLAIM_UNITS, p.name, d, 2, doc=np.full(k, d, np.int64), attr=np.array(b.attr, np.int64),
                           start=np.array(b.start, np.int64), end=np.array(b.end, np.int64), qhash=qh)
                p.card.assert_step(msg)                      # the proposer's own check, then its one door to E0
                f = p.door.receive_units(p.door.send_units(msg))   # vII encode -> CLAIM_CODE -> door check -> decode
                attr, start, end = f["attr"].tolist(), f["start"].tolist(), f["end"].tolist()
                qh = f["qhash"].tolist()
                if f["doc"].tolist() != [d] * k:
                    raise RuntimeError("door %s: decoded doc numbers differ" % p.door.layer)
            else:
                attr, start, end = b.attr, b.start, b.end
            s = st[p.name]
            for i in range(k):
                unit = {"doc": did, "attr": reg.attr_id(attr[i]), "start": start[i], "end": end[i]}
                if gg:
                    unit["qhash"] = qh[i]
                else:
                    unit["quote"] = b.quotes[i]
                rep = judge.check(unit)
                v = rep.verdict
                s["proposed"] += 1
                if v == "PASS":
                    key = attr[i]
                    if key in seen_union:
                        s["pass_dup"] += 1
                    else:
                        s["pass_new"] += 1
                        seen_union.add(key)
                    if key not in seen_p:
                        seen_p.add(key)
                        pa = passed[p.name]
                        pa[0].append(d); pa[1].append(key); pa[2].append(start[i]); pa[3].append(end[i])
                else:
                    it = rep.first(v)
                    s["fail" if v == "FAIL" else "open"] += 1
                    s["reasons"][(v, it.check, re.sub(r"\d+", "#", it.reason)[:90])] += 1
                    if reject_log is not None and logged < log_cap:
                        reject_log.write(json.dumps({"proposer": p.name, "doc": did, "attr": unit["attr"], "start": start[i],
                                                     "end": end[i], "quote": b.quotes[i], "verdict": v, "check": it.check,
                                                     "reason": it.reason}, ensure_ascii=False) + "\n")
                        logged += 1
        if progress and d % 5000 == 0:
            progress(d)
    for p in proposers:
        s = st[p.name]
        assert s["proposed"] == s["pass_new"] + s["pass_dup"] + s["fail"] + s["open"], "conservation violated for " + p.name
        s["reasons"] = {" | ".join(k): v for k, v in s["reasons"].items()}
    regions = []
    for p in proposers:
        regions += getattr(p, "open_regions", [])
    return BuildResult(st, passed, regions, time.time() - t0)


def e0_from(reg: Registry, res: BuildResult, names: Sequence[str]) -> E0Claims:
    """E0.claims from the PASS units of the named proposers, in the given order (the first unit per (doc, attr) wins)."""
    parts = [res.pass_units[n] for n in names]
    cat = [np.concatenate([np.frombuffer(p[i], dtype=np.int64) for p in parts]) if parts else np.zeros(0, np.int64)
           for i in range(4)]
    return E0Claims(reg.n_docs, reg.n_attrs, *cat)


# ---- independent re-check and attack ---------------------------------------------------------------------------

def items_by_str(text: str, label: str) -> List[Tuple[int, str]]:
    """Independent re-reading of a document with plain str operations: (byte offset, item) of every unambiguous item."""
    pre = label + " likes "
    if not text.startswith(pre) or not text.endswith(".") or len(text) <= len(pre) + 1:
        return []
    body = text[len(pre):-1]
    parts = body.split(", ")
    out, pos = [], len(pre)
    for part in parts[:-1]:
        if part:
            out.append((pos, part))
        pos += len(part) + 2
    tail = parts[-1]
    n = tail.count(" and ")
    if len(parts) > 1 and n == 1:
        a, b = tail.split(" and ")
        out.append((pos, a)); out.append((pos + len(a) + 5, b))
    elif len(parts) == 1 and n == 0 and tail:
        out.append((pos, tail))
    res = []
    for cpos, item in out:
        res.append((len(text[:cpos].encode("utf-8")), item))
    return res


def recheck(reg: Registry, e0: E0Claims, texts: Sequence[str]) -> int:
    """Number of E0 units that a separate str-based reading of the document does not confirm (must be 0)."""
    bad = 0
    cache_d, cache_items = -1, {}
    for d, a, s, e in zip(e0.doc.tolist(), e0.attr.tolist(), e0.start.tolist(), e0.end.tolist()):
        if d != cache_d:
            cache_items = {(pos, pos + len(it.encode("utf-8"))): it for pos, it in items_by_str(texts[d - 1], reg.doc[d]["label"])}
            cache_d = d
        it = cache_items.get((s, e))
        if it is None and s == 0 and cache_items:       # the first item with its frame '<doc label> likes '
            (fs, fe), fit = min(cache_items.items())
            if e == fe:
                it = fit
        if it is None or it != reg.attr[a]["label"] or reg.attr[a]["status"] != "active":
            bad += 1
    return bad


# ---- spokes (numeric and symbolic) ---------------------------------------------------------------------------

def encoder_factor(c: np.ndarray) -> np.ndarray:
    return np.clip(c, 0.0, 1.0) ** 2


def scores_in_range(n_docs: int):
    def check(msg: GGMessage) -> bool:
        f = msg.fields
        return bool(np.all((f["score"] >= 0) & (f["score"] <= 1)) and (len(f["doc"]) == 0 or
                    (f["doc"].min() >= 1 and f["doc"].max() <= n_docs)))
    return check


class Spoke:
    """A hyper-layer attached to E0. One command: QUERY_IDS in -> SPOKE_SCORES out (a vAPI with its card)."""
    name = ""
    gg_capable = False

    def raw(self, attr: int) -> np.ndarray:           # scores for documents 1..N, plain call (GG off)
        raise NotImplementedError

    def step(self, q: GGMessage, gg: bool) -> GGMessage:   # through the GG channel (GG on)
        raise NotImplementedError

    def _out(self, q: GGMessage, scores: np.ndarray) -> GGMessage:
        n = len(scores)
        return self.card.assert_step(seal(Kind.SPOKE_SCORES, self.name, q.query_index, q.ttl, doc=np.arange(1, n + 1, dtype=np.int64),
                                          score=np.ascontiguousarray(scores, dtype=np.float64)))


class AttrCodes:
    """IM of one spoke: the code of the canonical sentence 'Who likes <label>?' for every registry attribute (row n)."""

    def __init__(self, name: str, codes: np.ndarray, gg: bool):
        self.name, self.gg = name, gg
        if gg:
            z = gg_content(as_complex(np.ascontiguousarray(codes[1:], dtype=np.float32)))
            packed = gg_pack(z)
            self.codes = np.vstack([np.zeros((1, packed.shape[1]), np.float32), packed])
        else:
            self.codes = np.ascontiguousarray(codes, dtype=np.float32)
        self.kind = Kind.GG_CODE if gg else Kind.QUERY_CODE
        self.card = VAPICard(name + ".encode", "the query code has unit norm (identity kept)",
                             "the sentence 'Who likes <label>?' is the query this spoke has to answer", unit_norm)

    def encode(self, attr: int, query_index: int, ttl: int) -> GGMessage:
        return self.card.assert_step(seal(self.kind, self.name, query_index, ttl, vec=self.codes[attr].copy()))


class PhaseSpoke(Spoke):
    """Layer A as a spoke: one point per document (the sign-rank bound applies to it); it scores, it never gates."""
    name = "phase"

    def __init__(self, reg, doc_vecs: np.ndarray, attr_codes: np.ndarray, gg_mode: bool):
        self.docs = doc_vecs
        self.gg = gg_mode
        self.enc = AttrCodes("IM_A:PhaseIM", attr_codes, gg_mode)
        if gg_mode:
            self.docs_c = gg_content(as_complex(doc_vecs))
        self.door = Door(self.name)
        self.card = VAPICard("phase.step", "scores in [0,1] for registry documents",
                             "R136a1: the phase code keeps token identities apart (hash collisions negligible)",
                             scores_in_range(len(doc_vecs)))

    def raw(self, attr: int) -> np.ndarray:
        return encoder_factor(self.docs @ self.enc.codes[attr]).astype(np.float64)

    def step(self, q: GGMessage, gg: bool) -> GGMessage:
        attr = int(q.fields["attr"][0])
        code = self.door.receive(self.enc.encode(attr, q.query_index, 1), self.enc.kind)
        c = compose(gg_unpack(code.fields["vec"]), self.docs_c)
        return self._out(q, encoder_factor(c))


class VIISpoke(Spoke):
    """Layer B as a spoke: a set of points per document (one per clause), set-to-set max-sim over E0.items."""
    name = "vii_scorer"

    def __init__(self, reg, item_im, attr_codes: np.ndarray, gg_mode: bool):
        self.im, self.gg = item_im, gg_mode
        self.enc = AttrCodes("IM_B:vII", attr_codes, gg_mode)
        self.starts = item_im.offsets[:-1]
        if np.any(np.diff(item_im.offsets) <= 0):
            raise ValueError("a document without clauses")
        self.flat = item_im.flat_idx
        if gg_mode:
            self.items_c = gg_content(as_complex(item_im.item_vecs))
        self.door = Door(self.name)
        self.card = VAPICard("vii_scorer.step", "scores in [0,1] for registry documents",
                             "fac = clip(c,0,1)^2 is the right transmission reading of the encoder at this door",
                             scores_in_range(len(self.starts)))

    def _doc_max(self, sims_u: np.ndarray) -> np.ndarray:
        return np.maximum.reduceat(sims_u[self.flat], self.starts)

    def raw(self, attr: int) -> np.ndarray:
        return encoder_factor(self._doc_max(self.im.item_vecs @ self.enc.codes[attr])).astype(np.float64)

    def step(self, q: GGMessage, gg: bool) -> GGMessage:
        attr = int(q.fields["attr"][0])
        code = self.door.receive(self.enc.encode(attr, q.query_index, 1), self.enc.kind)
        qc = gg_unpack(code.fields["vec"])
        sims = np.abs(self.items_c @ np.conj(qc)).astype(np.float64)
        return self._out(q, encoder_factor(self._doc_max(sims)))

    def scores_for_vec(self, v: np.ndarray) -> np.ndarray:    # used by the perturbation baseline (raw, free-text query)
        return encoder_factor(self._doc_max(self.im.item_vecs @ v)).astype(np.float64)


class IdentitySpoke(Spoke):
    """The vBox identity check as a spoke: score 1 when some clause holds every content token of the query."""
    name = "identity"

    def __init__(self, reg: Registry, index, phase_im, n_docs: int):
        self.reg, self.index, self.pim, self.n = reg, index, phase_im, n_docs
        self.cache: Dict[int, np.ndarray] = {}
        self.door = Door(self.name)
        self.card = VAPICard("identity.step", "scores in [0,1] for registry documents",
                             "R136a1: a clause containing every content token of q states that d answers q", scores_in_range(n_docs))

    def raw(self, attr: int) -> np.ndarray:
        a = self.cache.get(attr)
        if a is None:
            a = np.zeros(self.n)
            docs = self.index.closing_docs(self.pim.content_tokens(render_query(self.reg, attr)))
            if docs:
                a[np.fromiter(docs, dtype=np.int64, count=len(docs))] = 1.0
            self.cache[attr] = a
        return a

    def step(self, q: GGMessage, gg: bool) -> GGMessage:
        return self._out(q, self.raw(int(q.fields["attr"][0])))


class ClaimsSpoke(Spoke):
    """E0.claims as a spoke: score 1 for every document with a verified unit (doc, attr). A set match, not a dot product."""

    def __init__(self, name: str, e0: E0Claims):
        self.name, self.e0 = name, e0
        self.door = Door(self.name)
        self.card = VAPICard(name + ".step", "scores in [0,1] for registry documents, 1 only where E0.claims holds a PASS unit",
                             "R136a1: the judge's PASS means the document states the attribute", scores_in_range(e0.n_docs))

    def raw(self, attr: int) -> np.ndarray:
        a = np.zeros(self.e0.n_docs)
        a[self.e0.docs_for(attr) - 1] = 1.0
        return a

    def step(self, q: GGMessage, gg: bool) -> GGMessage:
        return self._out(q, self.raw(int(q.fields["attr"][0])))


# ---- the hub --------------------------------------------------------------------------------------------------

class Hub:
    """Compiles a query into registry IDs, hands the same QUERY_IDS message to every spoke, collects their scores.
    GG on: every hand-over is a sealed GGMessage checked at the sender and at the door of the spoke it passes (one door per layer). GG off: plain calls."""

    def __init__(self, reg: Registry, spokes: Sequence[Spoke], gg: bool):
        self.reg, self.spokes, self.gg = reg, list(spokes), gg
        self.card = VAPICard("compiler.emit", "a compiled query names only registry attribute numbers",
                             "R136a1: the controlled-English grammar reads the query as the user meant it",
                             lambda m: bool(np.all((m.fields["attr"] >= 1) & (m.fields["attr"] <= reg.n_attrs))))
        self.compile_stats = Counter()

    def compile(self, text: str):
        p = parse_sentence(self.reg, text)
        if p.verdict == "PASS" and p.kind == "query":
            self.compile_stats["resolved_" + p.via] += 1
            # round-trip law: the canonical sentence of the IDs parses back to the same IDs
            q = parse_sentence(self.reg, render_query(self.reg, p.attr))
            if not (q.verdict == "PASS" and q.attr == p.attr and (p.via != "label" or render_query(self.reg, p.attr) == text)):
                self.compile_stats["roundtrip_violation"] += 1
            return p
        self.compile_stats["open: " + (p.reason or "outside the grammar")] += 1
        return p

    def collect(self, qi: int, attr: int) -> Dict[str, np.ndarray]:
        if not self.gg:
            return {s.name: s.raw(attr) for s in self.spokes}
        msg = self.card.assert_step(seal(Kind.QUERY_IDS, "compiler", qi, 3, attr=np.array([attr], dtype=np.int64)))
        out = {}
        for s in self.spokes:                         # each spoke's one door: the query in, its scores out
            q = s.door.receive(msg, Kind.QUERY_IDS)
            r = s.door.receive(s.step(q, True), Kind.SPOKE_SCORES)
            full = np.zeros(self.reg.n_docs)
            full[r.fields["doc"] - 1] = r.fields["score"]
            out[s.name] = full
        return out


def fuse_top(scores: Dict[str, np.ndarray], weights: Dict[str, float], top: int = 100) -> np.ndarray:
    """Fixed weighted sum; ties in corpus order; documents with fused score 0 are not returned. Returns 0-based doc indices."""
    from .baselines import topk_strict
    total = None
    for name, w in weights.items():
        total = scores[name] * w if total is None else total + scores[name] * w
    idx = topk_strict(total, top)
    return idx[total[idx] > 0]


# ---- attack test for the judge ---------------------------------------------------------------------------------

def attack_test(reg: Registry, passages: Sequence[bytes], e0: E0Claims, total: int = 10000, seed: int = 0,
                json_each: int = 300) -> dict:
    """Mutate PASS units of E0 five ways (seed `seed`) and three more ways through the strict JSON path. None may PASS."""
    import json
    from .e0 import Registry as R
    rng = np.random.default_rng(seed)
    judge = Judge(reg, passages)
    per = max(1, total // 5)
    out = {"per_type": {}, "passed_mutations": 0}

    def sample(k):
        return rng.integers(0, len(e0), size=k) if len(e0) else np.zeros(0, dtype=np.int64)

    def base(i):
        d, a, s, e = int(e0.doc[i]), int(e0.attr[i]), int(e0.start[i]), int(e0.end[i])
        return d, a, s, e, {"doc": reg.doc_id(d), "attr": reg.attr_id(a), "start": s, "end": e,
                            "quote": passages[d - 1][s:e].decode("utf-8")}

    def run(name, mutate, judge_=judge):
        c = Counter()
        for i in sample(per):
            u = mutate(*base(int(i)))
            c[judge_.check(u).verdict] += 1
        out["per_type"][name] = dict(c)
        out["passed_mutations"] += c.get("PASS", 0)

    def m_shift(d, a, s, e, u):
        u["start"], u["end"] = s + 1, e + 1
        return u

    def m_other_attr(d, a, s, e, u):
        a2 = int(rng.integers(1, reg.n_attrs + 1))
        if a2 == a:
            a2 = a % reg.n_attrs + 1
        u["attr"] = reg.attr_id(a2)
        return u

    def m_unknown(d, a, s, e, u):
        u["attr"] = reg.attr_id(reg.n_attrs + 1 + int(rng.integers(0, 1000)))
        return u

    def m_extend(d, a, s, e, u):
        p = passages[d - 1]
        if e + 4 <= len(p):
            e2, s2 = e + 4, s
        else:
            e2, s2 = e, max(0, s - 4)
        u["start"], u["end"], u["quote"] = s2, e2, p[s2:e2].decode("utf-8", errors="replace")
        return u

    run("span shifted by +1 byte", m_shift)
    run("attr replaced by another attr", m_other_attr)
    run("unknown attr ID", m_unknown)
    run("span extended by 4 bytes", m_extend)
    # deprecated status: a copy of the registry in which the sampled attributes are deprecated
    ids = {int(e0.attr[i]) for i in sample(per)}
    data = dict(reg.data)
    data["entries"] = [dict(e, status="deprecated") if (e["kind"] == "attr" and int(e["id"].rsplit(":", 1)[1]) in ids) else e
                       for e in reg.entries]
    reg2 = R(data)
    judge2 = Judge(reg2, passages)
    c = Counter()
    for i in range(len(e0)):
        if int(e0.attr[i]) in ids:
            c[judge2.check(base(i)[4]).verdict] += 1
            if sum(c.values()) >= per:
                break
    out["per_type"]["attr deprecated in a registry copy"] = dict(c)
    out["passed_mutations"] += c.get("PASS", 0)
    # strict JSON path
    jc = {"duplicate key": Counter(), "extra free-text field": Counter(), "non-UTF-8 byte": Counter()}
    for i in sample(json_each):
        u = base(int(i))[4]
        raw = json.dumps(u, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        jc["duplicate key"][judge.check_json(raw[:-1] + b',"attr":"LIMIT:ATTR:1"}').verdict] += 1
        jc["extra free-text field"][judge.check_json(raw[:-1] + b',"note":"free text"}').verdict] += 1
        jc["non-UTF-8 byte"][judge.check_json(raw.replace(b'"quote":"', b'"quote":"\xff', 1)).verdict] += 1
        # sanity: the unmutated JSON passes
        out.setdefault("unmutated_json_pass", 0)
        out["unmutated_json_pass"] += judge.check_json(raw).verdict == "PASS"
    for k, c in jc.items():
        out["per_type"]["json: " + k] = dict(c)
        out["passed_mutations"] += c.get("PASS", 0)
    out["n_sampled_units"] = len(e0)
    return out
