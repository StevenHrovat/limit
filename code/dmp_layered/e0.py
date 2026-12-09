"""E0: the root meaning space of the vETM. A versioned label registry and a controlled-English grammar (E0-LIMIT-1).

Everything here is OUR interpretation of Steven's idea (see docs/vETM-E0-CLM-design.md, sections 2 and 3):
  * registry: stable IDs LIMIT:DOC:<n> and LIMIT:ATTR:<n>, canonical labels, aliases, statuses, a version and a hash;
  * grammar:  claim    ::= DOC " likes " ATTR "."
              question ::= "Who likes " ATTR "?"
              doc text ::= DOC " likes " list ".",  list ::= ITEM {", " ITEM} [" and " ITEM]
    Anything that does not parse, does not resolve, or reads two ways is OPEN with a reason. Nothing is guessed.
"""
import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

GRAMMAR = "E0-LIMIT-1"
REGISTRY_FORMAT = 1
REGISTRY_VERSION = "limit-e0-1"
STATUSES = ("active", "deprecated", "merged", "ambiguous")
ID_RE = re.compile(r"LIMIT:(DOC|ATTR):([1-9][0-9]{0,9})\Z")
LIKES = b" likes "


# ---- aliases ---------------------------------------------------------------------------------------------------

def norm_key(s: str) -> str:
    """Case-folded, every run of non-alphanumeric characters read as one space."""
    return re.sub(r"[\W_]+", " ", s.casefold()).strip()


def plural_key(k: str) -> str:
    """One trailing 's' dropped, only for keys of at least 4 characters that do not end in 'ss'."""
    return k[:-1] if len(k) >= 4 and k.endswith("s") and not k.endswith("ss") else k


def aliases_of(label: str) -> List[str]:
    out = []
    for a in (label.casefold(), norm_key(label), plural_key(norm_key(label))):
        if a and a != label and a not in out:
            out.append(a)
    return out


def perturb_term(term: str, plural: bool) -> str:
    """Stress S1: lower-case, hyphens read as spaces; S1b also drops a trailing 's' by the alias rule."""
    t = term.casefold().replace("-", " ")
    return plural_key(t) if plural else t


# ---- document grammar --------------------------------------------------------------------------------------------

@dataclass
class DocParse:
    items: List[Tuple[int, int]] = field(default_factory=list)          # byte spans of unambiguous items
    opens: List[Tuple[int, int, str]] = field(default_factory=list)     # byte spans the grammar cannot split, with reason
    base: int = 0                                                       # byte offset of the list body

    def item_end(self) -> Dict[int, int]:
        return {s: e for s, e in self.items}


def parse_doc(passage: bytes, label: str) -> DocParse:
    """Read one document passage with the document grammar. Spans are UTF-8 byte offsets into the passage."""
    prefix = label.encode("utf-8") + LIKES
    out = DocParse(base=len(prefix))
    if not passage.startswith(prefix) or not passage.endswith(b".") or len(passage) <= len(prefix) + 1:
        out.opens.append((0, len(passage), "document does not read as '<DOC> likes <list>.'"))
        return out
    base = len(prefix)
    body = passage[base:-1]
    segs, pos = [], 0
    for part in body.split(b", "):
        segs.append((pos, pos + len(part)))
        pos += len(part) + 2
    for s, e in segs[:-1]:
        if e > s:
            out.items.append((base + s, base + e))
        else:
            out.opens.append((base + s, base + e, "empty item"))
    s, e = segs[-1]
    tail = body[s:e]
    n_and = tail.count(b" and ")
    if len(segs) > 1:
        if n_and == 1:
            i = tail.index(b" and ")
            out.items.append((base + s, base + s + i))
            out.items.append((base + s + i + 5, base + e))
        elif n_and == 0:
            out.opens.append((base + s, base + e, "no ' and ' before the last item"))
        else:
            out.opens.append((base + s, base + e, "tail has %d ' and ': the last split is ambiguous" % n_and))
    else:
        if n_and == 0 and e > s:
            out.items.append((base + s, base + e))
        elif n_and == 0:
            out.opens.append((base + s, base + e, "empty item"))
        else:
            out.opens.append((base + s, base + e, "list without ', ' and with ' and ': one item or two?"))
    return out


# ---- registry ----------------------------------------------------------------------------------------------------

@dataclass
class Resolution:
    verdict: str            # PASS | OPEN
    n: Optional[int] = None
    via: str = ""           # label | alias
    reason: str = ""


class Registry:
    """Versioned label registry. `data` is the canonical content; everything else is an index over it."""

    def __init__(self, data: dict):
        self.data = data
        self.version = data["registry_version"]
        self.grammar = data["grammar"]
        self.entries = data["entries"]
        self.doc: List[Optional[dict]] = [None]    # index n (1-based) -> entry
        self.attr: List[Optional[dict]] = [None]
        for e in self.entries:
            ID = ID_RE.fullmatch(e["id"])
            kind, n = ("doc" if ID.group(1) == "DOC" else "attr"), int(ID.group(2))
            tbl = self.doc if kind == "doc" else self.attr
            if n != len(tbl) or e["kind"] != kind or e["status"] not in STATUSES:
                raise ValueError("registry entry %s is out of order or malformed" % e["id"])
            tbl.append(e)
        self.doc_by_label = {e["label"]: i for i, e in enumerate(self.doc) if e}
        self.attr_by_label = {e["label"]: i for i, e in enumerate(self.attr) if e}
        self.attr_by_alias: Dict[str, List[int]] = {}
        for i, e in enumerate(self.attr):
            if e:
                for a in e["aliases"]:
                    self.attr_by_alias.setdefault(a, []).append(i)
        self._sha = None

    n_docs = property(lambda self: len(self.doc) - 1)
    n_attrs = property(lambda self: len(self.attr) - 1)

    def canonical_bytes(self) -> bytes:
        return json.dumps(self.data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    @property
    def sha256(self) -> str:
        if self._sha is None:
            self._sha = hashlib.sha256(self.canonical_bytes()).hexdigest()
        return self._sha

    def save(self, path: str):
        with open(path, "wb") as f:
            f.write(self.canonical_bytes())

    @classmethod
    def load(cls, path: str) -> "Registry":
        with open(path, "rb") as f:
            return cls(json.loads(f.read().decode("utf-8")))

    def stats(self) -> dict:
        st = {}
        for e in self.entries:
            st[e["status"]] = st.get(e["status"], 0) + 1
        alias_ids = sum(len(e["aliases"]) for e in self.attr if e)
        ambiguous_aliases = sum(1 for v in self.attr_by_alias.values() if len(v) > 1)
        return {"registry_version": self.version, "grammar": self.grammar, "entries": len(self.entries),
                "docs": self.n_docs, "attrs": self.n_attrs, "by_status": st, "alias_strings": len(self.attr_by_alias),
                "alias_entries": alias_ids, "ambiguous_alias_strings": ambiguous_aliases,
                "bytes": len(self.canonical_bytes()), "sha256": self.sha256}

    # -- ids ----------------------------------------------------------------------------------------------------
    @staticmethod
    def doc_id(n: int) -> str:
        return "LIMIT:DOC:%d" % n

    @staticmethod
    def attr_id(n: int) -> str:
        return "LIMIT:ATTR:%d" % n

    def parse_id(self, s: str) -> Optional[Tuple[str, int]]:
        m = ID_RE.fullmatch(s) if isinstance(s, str) else None
        return (("doc" if m.group(1) == "DOC" else "attr"), int(m.group(2))) if m else None

    def entry(self, kind: str, n: int) -> Optional[dict]:
        tbl = self.doc if kind == "doc" else self.attr
        return tbl[n] if 0 < n < len(tbl) else None

    # -- term resolution (queries) -----------------------------------------------------------------------------
    def resolve_attr(self, term: str) -> Resolution:
        n = self.attr_by_label.get(term)
        if n is not None:
            st = self.attr[n]["status"]
            if st != "active":
                return Resolution("OPEN", n, "label", "attribute %s is %s" % (self.attr_id(n), st))
            return Resolution("PASS", n, "label")
        c = self.attr_by_alias.get(term)
        if not c:
            return Resolution("OPEN", None, "", "unresolved term")
        if len(c) > 1:
            return Resolution("OPEN", None, "alias", "alias maps to %d IDs" % len(c))
        st = self.attr[c[0]]["status"]
        if st != "active":
            return Resolution("OPEN", c[0], "alias", "attribute %s is %s" % (self.attr_id(c[0]), st))
        return Resolution("PASS", c[0], "alias")

    def resolve_doc(self, term: str) -> Resolution:
        n = self.doc_by_label.get(term)
        if n is None:
            return Resolution("OPEN", None, "", "unresolved term")
        st = self.doc[n]["status"]
        return Resolution("PASS" if st == "active" else "OPEN", n, "label", "" if st == "active" else "document is %s" % st)


def build_registry(doc_ids: Sequence[str], texts: Sequence[str], version: str = REGISTRY_VERSION) -> Registry:
    """The registrar: deterministic, from the corpus only (never queries or qrels)."""
    entries = []
    for i, d in enumerate(doc_ids, 1):
        entries.append({"id": Registry.doc_id(i), "kind": "doc", "label": d, "aliases": [], "status": "active"})
    seen: Dict[str, int] = {}
    labels: List[str] = []
    for d, t in zip(doc_ids, texts):
        b = t.encode("utf-8")
        p = parse_doc(b, d)
        for s, e in p.items:
            lab = b[s:e].decode("utf-8")
            if lab not in seen:
                seen[lab] = len(labels) + 1
                labels.append(lab)
    groups: Dict[str, int] = {}
    for lab in labels:
        groups[norm_key(lab)] = groups.get(norm_key(lab), 0) + 1
    for i, lab in enumerate(labels, 1):
        entries.append({"id": Registry.attr_id(i), "kind": "attr", "label": lab, "aliases": aliases_of(lab),
                        "status": "ambiguous" if groups[norm_key(lab)] > 1 else "active"})
    return Registry({"registry_format": REGISTRY_FORMAT, "registry_version": version, "grammar": GRAMMAR, "entries": entries})


# ---- sentences ---------------------------------------------------------------------------------------------------

@dataclass
class Parsed:
    kind: str                      # claim | query | ""
    verdict: str                   # PASS | OPEN
    doc: Optional[int] = None
    attr: Optional[int] = None
    via: str = ""
    reason: str = ""


def render_claim(reg: Registry, doc: int, attr: int) -> str:
    return "%s likes %s." % (reg.doc[doc]["label"], reg.attr[attr]["label"])


def render_query(reg: Registry, attr: int) -> str:
    return "Who likes %s?" % reg.attr[attr]["label"]


def parse_sentence(reg: Registry, s: str) -> Parsed:
    if s.startswith("Who likes ") and s.endswith("?"):
        r = reg.resolve_attr(s[len("Who likes "):-1])
        return Parsed("query", r.verdict, None, r.n if r.verdict == "PASS" else None, r.via, r.reason)
    if s.endswith(".") and " likes " in s:
        body = s[:-1]
        cands = []
        i = body.find(" likes ")
        while i >= 0:
            d = reg.doc_by_label.get(body[:i])
            a = reg.attr_by_label.get(body[i + 7:])
            if d is not None and a is not None:
                cands.append((d, a))
            i = body.find(" likes ", i + 1)
        if len(cands) == 1:
            d, a = cands[0]
            bad = [x for x, e in (("document", reg.doc[d]), ("attribute", reg.attr[a])) if e["status"] != "active"]
            if bad:
                return Parsed("claim", "OPEN", d, a, "label", "%s not active" % "/".join(bad))
            return Parsed("claim", "PASS", d, a, "label")
        if len(cands) > 1:
            return Parsed("claim", "OPEN", reason="sentence reads %d ways" % len(cands))
        return Parsed("claim", "OPEN", reason="a slot does not resolve to a registry label")
    return Parsed("", "OPEN", reason="outside the grammar")
