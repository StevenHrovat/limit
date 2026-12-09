"""The E0 judge: a deterministic PASS / FAIL / OPEN check of one claim unit against its source passage and the registry.

ORIGIN. Adapted from /workspace/raredx-check/check.py (the local pre-checker for pequalnp rare-diseases answers, built for
open-goat/pequalnp-proofs #38781). Kept from it: the principle (every item PASS, FAIL or OPEN, nothing assumed; missing means
FAIL; unresolvable, ambiguous or obsolete means OPEN, never PASS), the strict JSON reader `strict`, the `Item` / `Report`
shape, and the byte-level quote check `quote.encode('utf-8') == passage[start:end]`. Dropped: the answer schemas for
pequalnp kinds and every live resolver (OLS, ChEMBL, UniProt, RxNav); there are no network calls here. The E0 registry is the
local resolver. /workspace/raredx-check itself is not modified.

A claim unit (strict JSON, no free text beyond the quote, which is evidence and not the claim):
  {"doc": "LIMIT:DOC:12", "attr": "LIMIT:ATTR:7", "quote": "Bagels", "start": 20, "end": 26}
Inside the GG channel the quote is not carried: the message holds `qhash` (first 8 bytes of SHA-256 of the quote bytes, as a
signed integer) and the judge checks `qhash == hash(passage[start:end])`. A unit has exactly one of `quote` and `qhash`.
"""
import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from .e0 import DocParse, Registry, parse_doc

UNIT_BYTES = 4096
DEPTH = 3
QUOTE_MAX = 400


class No(Exception):
    pass


def no(m: str) -> None:
    raise No(m)


def word(x: Any, n: int = 200) -> str:
    return re.sub(r"[^ -~]", " ", str(x))[:n]


def strict(raw: bytes, limit: int = UNIT_BYTES, depth: int = DEPTH) -> Any:
    """One JSON document, UTF-8, at most `limit` bytes, brackets at most `depth` deep, no NaN or Infinity, no key twice.
    (Adapted from raredx-check `strict`.)"""
    if not raw or len(raw) > limit:
        no("the unit is one JSON document of 1 to %d bytes" % limit)
    try:
        t = raw.decode("utf-8")
    except UnicodeDecodeError:
        no("the unit is not UTF-8 text")
    d = m = 0
    q = False
    i = 0
    while i < len(t):
        c = t[i]
        if q:
            if c == "\\":
                i += 1
            elif c == '"':
                q = False
        elif c == '"':
            q = True
        elif c in "{[":
            d += 1
            m = max(m, d)
        elif c in "}]":
            d -= 1
        i += 1
    if m > depth:
        no("the unit nests deeper than %d" % depth)

    def pairs(kv):
        o = {}
        for k, x in kv:
            if k in o:
                no("the key %s is there twice" % (k if re.fullmatch(r"[A-Za-z0-9_]{1,40}", k) else "<a key>"))
            o[k] = x
        return o

    def const(c):
        no("the unit is not strict JSON (%s)" % c)

    try:
        return json.loads(t, object_pairs_hook=pairs, parse_constant=const)
    except No:
        raise
    except ValueError as e:
        no("the unit is not strict JSON (%s)" % word(e, 120))


@dataclass
class Item:
    path: str
    check: str
    verdict: str
    reason: str

    def as_dict(self) -> Dict[str, str]:
        return {"path": self.path, "check": self.check, "verdict": self.verdict, "reason": self.reason}


class Report:
    def __init__(self):
        self.items: List[Item] = []

    def add(self, path, check, verdict, reason):
        self.items.append(Item(path, check, verdict, reason))

    @property
    def verdict(self) -> str:
        v = [i.verdict for i in self.items]
        if "FAIL" in v:
            return "FAIL"
        if "OPEN" in v:
            return "OPEN"
        return "PASS" if v else "OPEN"

    def first(self, verdict: str) -> Optional[Item]:
        for i in self.items:
            if i.verdict == verdict:
                return i
        return None

    def as_dict(self) -> dict:
        return {"overall": self.verdict, "items": [i.as_dict() for i in self.items]}


def qhash_of(b: bytes) -> int:
    return int.from_bytes(hashlib.sha256(b).digest()[:8], "big", signed=True)


class Judge:
    """Judges units against passages (bytes per document, index = doc number - 1) and a registry."""

    def __init__(self, reg: Registry, passages: Sequence[bytes]):
        self.reg = reg
        self.passages = passages
        self._cache_doc = -1
        self._cache: Optional[DocParse] = None

    def _parse(self, n: int) -> DocParse:
        if n != self._cache_doc:
            self._cache = parse_doc(self.passages[n - 1], self.reg.doc[n]["label"])
            self._cache_doc = n
        return self._cache

    # -- one unit ---------------------------------------------------------------------------------------------
    def check(self, u: Any) -> Report:
        r = Report()
        reg = self.reg
        # 1. schema (strict shape; no unknown field; exactly one of quote / qhash)
        if not isinstance(u, dict):
            r.add("$", "schema", "FAIL", "a unit is a JSON object")
            return r
        keys = set(u)
        base = {"doc", "attr", "start", "end"}
        if not (keys == base | {"quote"} or keys == base | {"qhash"}):
            r.add("$", "schema", "FAIL", "fields %s are not doc, attr, start, end and exactly one of quote / qhash" % sorted(keys))
            return r
        for k in ("start", "end"):
            if not isinstance(u[k], int) or isinstance(u[k], bool):
                r.add("$." + k, "schema", "FAIL", k + " must be an integer")
                return r
        if "quote" in u and (not isinstance(u["quote"], str) or not (0 < len(u["quote"]) <= QUOTE_MAX)):
            r.add("$.quote", "schema", "FAIL", "quote must be a string of 1 to %d characters" % QUOTE_MAX)
            return r
        if "qhash" in u and (not isinstance(u["qhash"], int) or isinstance(u["qhash"], bool)):
            r.add("$.qhash", "schema", "FAIL", "qhash must be an integer")
            return r
        if not u["end"] > u["start"] or u["start"] < 0:
            r.add("$", "schema", "FAIL", "need 0 <= start < end")
            return r
        pd, pa = reg.parse_id(u["doc"]), reg.parse_id(u["attr"])
        if pd is None or pd[0] != "doc" or pa is None or pa[0] != "attr":
            r.add("$", "schema", "FAIL", "doc and attr must be LIMIT:DOC:<n> and LIMIT:ATTR:<n>")
            return r
        r.add("$", "schema", "PASS", "shape ok")
        # 2. ids
        de, ae = reg.entry("doc", pd[1]), reg.entry("attr", pa[1])
        for path, ident, e in (("$.doc", u["doc"], de), ("$.attr", u["attr"], ae)):
            if e is None:
                r.add(path, "id", "FAIL", "unknown ID " + ident)
            elif e["status"] != "active":
                r.add(path, "id", "OPEN", "%s is %s, never PASS" % (ident, e["status"]))
            else:
                r.add(path, "id", "PASS", "resolves to %r" % e["label"][:60])
        if de is None or ae is None:
            return r                                   # no source passage or no attribute: nothing else can be checked
        p = self.passages[pd[1] - 1]
        s, e_ = u["start"], u["end"]
        # 3. frame
        label_b = de["label"].encode("utf-8")
        if not (p.startswith(label_b + b" likes ") and p.endswith(b".")):
            r.add("$.doc", "frame", "FAIL", "the passage does not begin with '<doc label> likes ' and end in '.'")
            return r
        r.add("$.doc", "frame", "PASS", "passage reads '<doc label> likes ...'")
        # 4. quote bytes (adapted from raredx-check quote_item)
        if e_ > len(p):
            r.add("$", "quote", "FAIL", "span %d..%d is outside the passage (%d bytes)" % (s, e_, len(p)))
            return r
        got = p[s:e_]
        if "quote" in u:
            if got != u["quote"].encode("utf-8"):
                r.add("$.quote", "quote", "FAIL", "quote is not the passage's bytes at %d..%d (passage has %r)" % (s, e_, got[:80]))
                return r
            r.add("$.quote", "quote", "PASS", "quote equals passage[%d:%d] at UTF-8 byte level" % (s, e_))
        else:
            if qhash_of(got) != u["qhash"]:
                r.add("$.qhash", "quote", "FAIL", "quote hash is not the hash of the passage's bytes at %d..%d" % (s, e_))
                return r
            r.add("$.qhash", "quote", "PASS", "quote hash equals hash of passage[%d:%d]" % (s, e_))
        # 5. item: the span must be a grammar item, or the first item with its frame '<doc label> likes '
        dp = self._parse(pd[1])
        ends = dp.item_end()
        frame = False
        if s in ends and ends[s] == e_:
            item_b = got
        elif dp.items and s == 0 and e_ == dp.items[0][1]:
            frame, item_b = True, got[dp.base:]
        else:
            for os_, oe, why in dp.opens:
                if s < oe and e_ > os_:
                    r.add("$", "item", "OPEN", "span lies in a part the grammar cannot split: " + why)
                    return r
            r.add("$", "item", "FAIL", "span is not an item of the document grammar")
            return r
        r.add("$", "item", "PASS", "span is %s" % ("the first item with its frame" if frame else "an item"))
        # 6. support: the item states the attribute, by exact label, or by a unique alias
        if item_b == ae["label"].encode("utf-8"):
            r.add("$.attr", "support", "PASS", "item equals the label of the attribute")
        else:
            try:
                alias = item_b.decode("utf-8")
            except UnicodeDecodeError:
                alias = None
            if alias is not None and pa[1] in reg.attr_by_alias.get(alias, ()):
                if alias in reg.attr_by_label:
                    r.add("$.attr", "support", "OPEN", "the item is the exact label of another attribute")
                elif len(reg.attr_by_alias[alias]) == 1:
                    r.add("$.attr", "support", "PASS", "item equals a unique alias of the attribute")
                else:
                    r.add("$.attr", "support", "OPEN", "alias maps to %d IDs" % len(reg.attr_by_alias[alias]))
            else:
                r.add("$.attr", "support", "FAIL", "the quoted item is neither the label nor an alias of the attribute")
        return r

    def check_json(self, raw: bytes) -> Report:
        """The file entry, as in raredx-check: strict JSON first, then the unit checks."""
        try:
            u = strict(raw)
        except No as ex:
            r = Report()
            r.add("$", "json", "FAIL", str(ex))
            return r
        return self.check(u)
