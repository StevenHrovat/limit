"""E0 for natural text (run 3, grammar E0-TEXT-1): registry of documents, terms and queries; a token proposer; a judge
in the raredx pattern (PASS / FAIL / OPEN, byte-exact quotes, unknown ID FAIL, non-active OPEN); E0.claims as term -> docs.

All of this is OUR interpretation [I] (docs/run3-preregistration.md section 3.1), carried over from E0-LIMIT-1:
  claim    ::= DOC " mentions " TERM "."
  question ::= "Which documents mention " TERM {", " TERM} [" and " TERM] "?"
A TERM label is a lower-case ASCII token [a-z0-9]+ read from [A-Za-z0-9]+ runs of the passage bytes.
"""
import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .e0 import plural_key
from .judge import Report, qhash_of

GRAMMAR = "E0-TEXT-1"
VERSION = "quora-1"
TOK = re.compile(rb"[A-Za-z0-9]+")
_ALNUM = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")


def toks(b: bytes) -> List[str]:
    return [m.group(0).lower().decode("ascii") for m in TOK.finditer(b)]


class TextRegistry:
    """QUORA:DOC:<n> (label = BEIR id), QUORA:TERM:<n> (label = token), QUORA:QUERY:<n> (label = query text). All active."""

    def __init__(self, doc_labels: Sequence[str], passages: Sequence[bytes], query_labels: Sequence[str], prefix: str = "QUORA"):
        self.prefix = prefix
        self.doc_labels = list(doc_labels)
        vocab = set()
        for p in passages:
            vocab.update(m.group(0).lower() for m in TOK.finditer(p))
        self.term_labels = sorted(v.decode("ascii") for v in vocab)
        self.term_by_label = {t: i + 1 for i, t in enumerate(self.term_labels)}
        al: Dict[str, List[int]] = {}
        for t, i in self.term_by_label.items():
            al.setdefault(plural_key(t), []).append(i)
        self.alias = al
        self.query_labels = list(query_labels)
        self.status = {}                         # (kind, n) -> status; absent = active
        self.n_docs, self.n_terms, self.n_queries = len(self.doc_labels), len(self.term_labels), len(self.query_labels)

    def _h(self, parts) -> str:
        h = hashlib.sha256()
        for x in parts:
            h.update(x.encode("utf-8")); h.update(b"\n")
        return h.hexdigest()

    @property
    def sha256(self) -> str:                     # documents + terms (+ statuses): what claims are checked against
        return self._h([VERSION, GRAMMAR, self.prefix, "DOC"] + self.doc_labels + ["TERM"] + self.term_labels
                       + ["STATUS"] + ["%s:%d:%s" % (k, n, s) for (k, n), s in sorted(self.status.items())])

    @property
    def sha256_queries(self) -> str:
        return self._h(["QUERY"] + self.query_labels)

    def doc_id(self, n): return "%s:DOC:%d" % (self.prefix, n)
    def term_id(self, n): return "%s:TERM:%d" % (self.prefix, n)

    def parse_id(self, s) -> Optional[Tuple[str, int]]:
        m = re.fullmatch(re.escape(self.prefix) + r":(DOC|TERM|QUERY):([1-9][0-9]*)", s) if isinstance(s, str) else None
        if not m:
            return None
        k, n = m.group(1), int(m.group(2))
        lim = {"DOC": self.n_docs, "TERM": self.n_terms, "QUERY": self.n_queries}[k]
        return (k, n) if n <= lim else None

    def st(self, kind, n) -> str:
        return self.status.get((kind, n), "active")

    def resolve_term(self, t: str) -> Tuple[str, Optional[int], str]:
        """('PASS', n, via) | ('OPEN', None, reason)."""
        n = self.term_by_label.get(t)
        if n is not None:
            return ("PASS", n, "label") if self.st("TERM", n) == "active" else ("OPEN", None, "term not active")
        c = self.alias.get(plural_key(t), [])
        if len(c) == 1:
            return ("PASS", c[0], "alias")
        if len(c) > 1:
            return ("OPEN", None, "ambiguous alias")
        return ("OPEN", None, "unresolved term")

    def stats(self) -> dict:
        return {"grammar": GRAMMAR, "version": VERSION, "docs": self.n_docs, "terms": self.n_terms, "queries": self.n_queries,
                "sha256": self.sha256, "sha256_queries": self.sha256_queries}


def render_claim(reg: TextRegistry, d: int, t: int) -> str:
    return "%s mentions %s." % (reg.doc_labels[d - 1], reg.term_labels[t - 1])


def render_question(reg: TextRegistry, terms: Sequence[int]) -> str:
    labs = [reg.term_labels[t - 1] for t in terms]
    body = labs[0] if len(labs) == 1 else ", ".join(labs[:-1]) + " and " + labs[-1]
    return "Which documents mention %s?" % body


def parse_question(reg: TextRegistry, s: str) -> Optional[List[int]]:
    m = re.fullmatch(r"Which documents mention (.+)\?", s)
    if not m:
        return None
    body = m.group(1)
    parts = body.split(" and ")
    if len(parts) > 2:
        return None
    labs = parts[0].split(", ") + (parts[1:] if len(parts) == 2 else [])
    out = []
    for l in labs:
        n = reg.term_by_label.get(l)
        if n is None:
            return None
        out.append(n)
    return out


@dataclass
class Batch:
    doc: int
    term: List[int]
    start: List[int]
    end: List[int]
    quotes: List[bytes]


class TokenProposer:
    """One unit per distinct (document, term), quoting the first occurrence."""
    name = "token"

    def __init__(self, reg: TextRegistry, passages: Sequence[bytes]):
        from .vii import Door
        from .gg import VAPICard
        self.reg, self.passages = reg, passages
        self.door = Door(self.name)
        self.card = VAPICard("token.propose", "every unit names registry IDs and a byte span inside its passage",
                             "R136a1: a token of the passage is a term the document mentions", lambda m: _in_range(m, reg, passages))

    def propose(self, d: int) -> Batch:
        p = self.passages[d - 1]
        seen, b = set(), Batch(d, [], [], [], [])
        for m in TOK.finditer(p):
            t = m.group(0).lower().decode("ascii")
            if t in seen:
                continue
            seen.add(t)
            b.term.append(self.reg.term_by_label[t]); b.start.append(m.start()); b.end.append(m.end()); b.quotes.append(m.group(0))
        return b


def _in_range(msg, reg, passages) -> bool:
    f = msg.fields
    if len(f["doc"]) == 0:
        return True
    d = int(f["doc"][0])
    return bool(np.all(f["doc"] == d) and 1 <= d <= reg.n_docs and np.all((f["attr"] >= 1) & (f["attr"] <= reg.n_terms))
                and np.all(f["start"] >= 0) and np.all(f["end"] > f["start"]) and np.all(f["end"] <= len(passages[d - 1])))


KEYS_Q = {"doc", "term", "start", "end", "quote"}
KEYS_H = {"doc", "term", "start", "end", "qhash"}


class TokenJudge:
    """schema -> id -> quote (or qhash) -> item (a whole ASCII alphanumeric run) -> support (label or unique alias)."""

    def __init__(self, reg: TextRegistry, passages: Sequence[bytes]):
        self.reg, self.passages = reg, passages

    def check(self, u) -> Report:
        r = Report()
        if not isinstance(u, dict) or set(u) not in (KEYS_Q, KEYS_H):
            r.add("$", "schema", "FAIL", "fields are not exactly %s" % sorted(KEYS_Q)); return r
        s, e = u["start"], u["end"]
        if not (type(s) is int and type(e) is int and 0 <= s < e):
            r.add("$.start", "schema", "FAIL", "start/end are not integers with 0 <= start < end"); return r
        pd, pt = self.reg.parse_id(u["doc"]), self.reg.parse_id(u["term"])
        if pd is None or pd[0] != "DOC":
            r.add("$.doc", "id", "FAIL", "unknown document ID"); return r
        if pt is None or pt[0] != "TERM":
            r.add("$.term", "id", "FAIL", "unknown term ID"); return r
        d, t = pd[1], pt[1]
        if self.reg.st("DOC", d) != "active" or self.reg.st("TERM", t) != "active":
            r.add("$", "id", "OPEN", "ID not active"); return r
        p = self.passages[d - 1]
        if e > len(p):
            r.add("$.end", "quote", "FAIL", "span outside the passage"); return r
        span = p[s:e]
        if "quote" in u:
            q = u["quote"]
            if not isinstance(q, (bytes, str)) or (q.encode("utf-8") if isinstance(q, str) else q) != span:
                r.add("$.quote", "quote", "FAIL", "quote is not byte-exact at the span"); return r
        elif type(u["qhash"]) is not int or u["qhash"] != qhash_of(span):
            r.add("$.qhash", "quote", "FAIL", "quote hash differs from the span"); return r
        if any(c not in _ALNUM for c in span) or (s > 0 and p[s - 1] in _ALNUM) or (e < len(p) and p[e] in _ALNUM):
            r.add("$", "item", "FAIL", "span is not one whole token"); return r
        w = span.lower().decode("ascii")
        lab = self.reg.term_labels[t - 1]
        if w == lab:
            r.add("$", "support", "PASS", "token equals the term label"); return r
        c = self.reg.alias.get(plural_key(w), [])
        if t in c and len(c) == 1:
            r.add("$", "support", "PASS", "token is the term's unique alias"); return r
        if t in c:
            r.add("$", "support", "OPEN", "token is an alias of several terms"); return r
        r.add("$", "support", "FAIL", "token does not state the term"); return r


class TextClaims:
    """E0.claims (PASS units only): term -> sorted document numbers; provenance (start, end) kept."""

    def __init__(self, n_docs, n_terms, doc, term, start, end):
        doc, term, start, end = (np.asarray(x, np.int64) for x in (doc, term, start, end))
        key = doc * (n_terms + 1) + term
        _, first = np.unique(key, return_index=True)
        first.sort()
        self.doc, self.term, self.start, self.end = doc[first], term[first], start[first], end[first]
        o = np.lexsort((self.doc, self.term))
        self._docs = self.doc[o].astype(np.int32)
        self._ptr = np.concatenate([[0], np.cumsum(np.bincount(self.term, minlength=n_terms + 1))])
        self.n_docs, self.n_terms = n_docs, n_terms

    def __len__(self):
        return len(self.doc)

    def docs_for(self, t: int) -> np.ndarray:
        return self._docs[self._ptr[t]:self._ptr[t + 1]]

    def df(self, t: int) -> int:
        return int(self._ptr[t + 1] - self._ptr[t])

    def sha256(self) -> str:
        o = np.lexsort((self.term, self.doc))
        h = hashlib.sha256()
        for a in (self.doc, self.term, self.start, self.end):
            h.update(np.ascontiguousarray(a[o]).tobytes())
        return h.hexdigest()


def build_text_e0(reg: TextRegistry, passages, proposer: TokenProposer, judge: TokenJudge, gg: bool, progress=None):
    """Every unit through the judge; GG on: every batch crosses the proposer's door in its vII code. Conservation asserted."""
    import time
    from .gg import Kind, seal
    t0 = time.time()
    st = Counter()
    reasons = Counter()
    D, T, S, E = [], [], [], []
    smelly = 0
    for d in range(1, reg.n_docs + 1):
        b = proposer.propose(d)
        k = len(b.term)
        if k == 0:
            st["docs_without_tokens"] += 1
            continue
        did = reg.doc_id(d)
        if gg:
            cols = dict(doc=np.full(k, d, np.int64), attr=np.array(b.term, np.int64), start=np.array(b.start, np.int64),
                        end=np.array(b.end, np.int64), qhash=np.array([qhash_of(q) for q in b.quotes], np.int64))
            msg = proposer.card.assert_step(seal(Kind.CLAIM_UNITS, proposer.name, d, 2, **cols))
            f = proposer.door.receive_units(proposer.door.send_units(msg))
            if not all(np.array_equal(f[x], cols[x]) for x in cols):
                smelly += 1
            term, start, end, qh = f["attr"].tolist(), f["start"].tolist(), f["end"].tolist(), f["qhash"].tolist()
        else:
            term, start, end = b.term, b.start, b.end
        for i in range(k):
            u = {"doc": did, "term": reg.term_id(term[i]), "start": start[i], "end": end[i]}
            if gg:
                u["qhash"] = qh[i]
            else:
                u["quote"] = b.quotes[i]
            rep = judge.check(u)
            v = rep.verdict
            st["proposed"] += 1
            if v == "PASS":
                st["pass"] += 1
                D.append(d); T.append(term[i]); S.append(start[i]); E.append(end[i])
            else:
                st["fail" if v == "FAIL" else "open"] += 1
                it = rep.first(v)
                reasons[(v, it.check, it.reason)] += 1
        if progress and d % 50000 == 0:
            progress(d)
    assert st["proposed"] == st["pass"] + st["fail"] + st["open"], "conservation violated"
    claims = TextClaims(reg.n_docs, reg.n_terms, D, T, S, E)
    out = dict(st)
    out.update({"reasons": {" | ".join(k): v for k, v in reasons.items()}, "seconds": time.time() - t0, "e0_units": len(claims),
                "e0_sha256": claims.sha256(), "door_smelly_batches": smelly})
    if gg:
        out["door"] = {"messages": dict(proposer.door.passed), "code_bytes": proposer.door.bytes_units[0],
                       "units": proposer.door.bytes_units[1],
                       "bytes_per_unit": proposer.door.bytes_units[0] / max(1, proposer.door.bytes_units[1])}
    return claims, out


def recheck_text(reg: TextRegistry, claims: TextClaims, passages) -> int:
    """Independent re-reading with bytes methods (isalnum / isascii / lower): units it does not confirm (must be 0)."""
    bad = 0
    for d, t, s, e in zip(claims.doc.tolist(), claims.term.tolist(), claims.start.tolist(), claims.end.tolist()):
        p = passages[d - 1]
        w = p[s:e]
        ok = w.isascii() and w.isalnum() and not (s > 0 and p[s - 1:s].isascii() and p[s - 1:s].isalnum()) \
            and not (e < len(p) and p[e:e + 1].isascii() and p[e:e + 1].isalnum())
        lab = reg.term_labels[t - 1]
        if not ok or not (w.lower().decode() == lab or reg.alias.get(plural_key(w.lower().decode()), []) == [t]):
            bad += 1
    return bad


def attack_text(reg: TextRegistry, passages, claims: TextClaims, judge: TokenJudge, total: int = 10000, seed: int = 0) -> dict:
    """Mutations of true units, each must not PASS: wrong term, shifted span, unknown term ID, extended span, partial token,
    term deprecated in a registry copy, and three JSON-path mutations."""
    import copy
    from .judge import strict
    rng = np.random.default_rng(seed)
    per = total // 6
    out = {"per_type": {}, "passed_mutations": 0}

    def base(i):
        d, t, s, e = int(claims.doc[i]), int(claims.term[i]), int(claims.start[i]), int(claims.end[i])
        return d, t, s, e, {"doc": reg.doc_id(d), "term": reg.term_id(t), "start": s, "end": e, "quote": passages[d - 1][s:e]}

    def run(name, mut):
        c = Counter()
        for i in rng.choice(len(claims), size=min(per, len(claims)), replace=False):
            d, t, s, e, u = base(int(i))
            m = mut(d, t, s, e, u)
            if m is None:
                c["skipped"] += 1; continue
            c[judge.check(m).verdict] += 1
        out["per_type"][name] = dict(c); out["passed_mutations"] += c.get("PASS", 0)

    def wrong(d, t, s, e, u):
        for _ in range(20):
            t2 = int(rng.integers(1, reg.n_terms + 1))
            if plural_key(reg.term_labels[t2 - 1]) != plural_key(reg.term_labels[t - 1]):
                return dict(u, term=reg.term_id(t2))
        return None

    def shift(d, t, s, e, u):
        p = passages[d - 1]
        if e + 1 > len(p):
            return None
        return dict(u, start=s + 1, end=e + 1, quote=p[s + 1:e + 1])

    def extend(d, t, s, e, u):
        p = passages[d - 1]
        if e + 4 > len(p):
            return None
        return dict(u, end=e + 4, quote=p[s:e + 4])

    def partial(d, t, s, e, u):
        if e - s < 2:
            return None
        return dict(u, start=s + 1, quote=passages[d - 1][s + 1:e])

    run("wrong term", wrong)
    run("span shifted by 1 byte", shift)
    run("unknown term ID", lambda d, t, s, e, u: dict(u, term="%s:TERM:%d" % (reg.prefix, reg.n_terms + 1)))
    run("span extended by 4 bytes", extend)
    run("partial token (start + 1)", partial)
    # deprecated in a registry copy
    reg2 = copy.copy(reg)
    idx = rng.choice(len(claims), size=min(per, len(claims)), replace=False)
    reg2.status = dict(reg.status)
    for i in idx:
        reg2.status[("TERM", int(claims.term[i]))] = "deprecated"
    j2 = TokenJudge(reg2, passages)
    c = Counter(j2.check(base(int(i))[4]).verdict for i in idx)
    out["per_type"]["term deprecated in a registry copy"] = dict(c); out["passed_mutations"] += c.get("PASS", 0)
    # JSON path, via the LIMIT judge's strict parser
    jc = {"duplicate key": Counter(), "extra free-text field": Counter(), "non-UTF-8 byte": Counter(), "unmutated": Counter()}

    def from_json(raw):
        try:
            v = strict(raw)
        except Exception:
            return "FAIL"
        return judge.check(v).verdict

    for i in rng.choice(len(claims), size=min(500, len(claims)), replace=False):
        u = base(int(i))[4]
        u = dict(u, quote=u["quote"].decode("ascii"))
        raw = json.dumps(u, separators=(",", ":")).encode()
        jc["duplicate key"][from_json(raw[:-1] + b',"term":"%s"}' % reg.term_id(1).encode())] += 1
        jc["extra free-text field"][from_json(raw[:-1] + b',"note":"free text"}')] += 1
        jc["non-UTF-8 byte"][from_json(raw.replace(b'"quote":"', b'"quote":"\xff', 1))] += 1
        jc["unmutated"][from_json(raw)] += 1
    for k, c in jc.items():
        out["per_type"]["json: " + k] = dict(c)
        if k != "unmutated":
            out["passed_mutations"] += c.get("PASS", 0)
    return out


def compile_query(reg: TextRegistry, claims: TextClaims, qtext: str, own_doc: Optional[int], max_df_share: float = 0.5):
    """-> (status, terms, M, reason, roundtrip_ok). status 'PASS' (resolved, M non-empty) or 'OPEN'."""
    seen, terms = [], []
    for t in toks(qtext.encode("utf-8")):
        if t not in seen:
            seen.append(t)
    content = []
    for t in seen:
        n = reg.term_by_label.get(t)
        if n is not None and claims.df(n) > max_df_share * reg.n_docs:
            continue
        content.append(t)
    if not content:
        return "OPEN", [], None, "no content term", True
    for t in content:
        v, n, why = reg.resolve_term(t)
        if v != "PASS":
            return "OPEN", [], None, why, True
        if n not in terms:
            terms.append(n)
    rt = parse_question(reg, render_question(reg, terms)) == terms
    lists = sorted((claims.docs_for(n) for n in terms), key=len)
    M = lists[0]
    for L in lists[1:]:
        M = M[np.isin(M, L, assume_unique=True)]
        if len(M) == 0:
            break
    if own_doc is not None:
        M = M[M != own_doc]
    if len(M) == 0:
        return "OPEN", terms, None, "empty match set", rt
    return "PASS", terms, M, "", rt
