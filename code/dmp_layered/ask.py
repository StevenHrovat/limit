"""The asking language E0-ASK-1 (run 6): D6 operators over E0 labels. Meanings and sources: docs/asking-operators.md.

  ask     := body "?"                         ? asks: posed, never assumed
  body    := conj [ " ; " residue ]           ; the decidability edge: exact left, residue right
  conj    := item { " : " item }              : commutative: hard labels intersected, posed labels counted
  item    := "(" conj ")" | "." literal ["!"] . inclusion; ! settled by E0's verified units (hard); no ! = posed (soft)
  literal := '"' label '"'                    labels quoted like D6's "R136a1"; "" (the empty set) is not a label
  residue := [a-z0-9]+ words, single spaces
',' has no meaning in D6 ([undefined]) and is outside the grammar; '()' only groups; there is no alternative (OR).
"""
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple


@dataclass
class Ask:
    hard: List[str] = field(default_factory=list)
    soft: List[str] = field(default_factory=list)
    residue: List[str] = field(default_factory=list)
    tree: object = None            # nested lists of ("hard"|"soft", label), for exact rendering


class AskError(ValueError):
    pass


def _lit(label: str) -> str:
    if label == "":
        raise AskError('"" is the empty set, not a label')
    return '"' + label.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render(a: Ask) -> str:
    def r(node, top):
        if isinstance(node, tuple):
            return "." + _lit(node[1]) + ("!" if node[0] == "hard" else "")
        s = " : ".join(r(x, False) for x in node)
        return s if top else "(" + s + ")"
    tree = a.tree if a.tree is not None else [("hard", h) for h in a.hard] + [("soft", s) for s in a.soft]
    body = r(tree, True)
    if a.residue:
        body += " ; " + " ".join(a.residue)
    return body + "?"


def parse(s: str, is_label: Callable[[str], bool]) -> Tuple[str, Optional[Ask], str]:
    """-> ('PASS', Ask, '') or ('OPEN', None, reason)."""
    if not s.endswith("?"):
        return "OPEN", None, "an asking sentence ends with ?"
    body = s[:-1]
    pos = 0
    a = Ask()

    def err(m):
        raise AskError(m)

    def literal():
        nonlocal pos
        if pos >= len(body) or body[pos] != '"':
            err("a label literal starts with \"")
        pos += 1
        out = []
        while pos < len(body):
            c = body[pos]
            if c == "\\" and pos + 1 < len(body) and body[pos + 1] in '"\\':
                out.append(body[pos + 1]); pos += 2; continue
            if c == '"':
                pos += 1
                lab = "".join(out)
                if lab == "":
                    err('"" is the empty set, not a label')
                return lab
            out.append(c); pos += 1
        err("unterminated literal")

    def item():
        nonlocal pos
        if body.startswith("(", pos):
            pos += 1
            node = conj()
            if not body.startswith(")", pos):
                err("missing )")
            pos += 1
            return node
        if body.startswith(".", pos):
            pos += 1
            lab = literal()
            hard = body.startswith("!", pos)
            if hard:
                pos += 1
            if not is_label(lab):
                err("unknown label %r" % lab)
            (a.hard if hard else a.soft).append(lab)
            return ("hard" if hard else "soft", lab)
        if body.startswith(",", pos):
            err("',' has no meaning in D6 ([undefined])")
        err("expected . or ( at %d" % pos)

    def conj():
        nonlocal pos
        nodes = [item()]
        while body.startswith(" : ", pos):
            pos += 3
            nodes.append(item())
        return nodes

    try:
        tree = conj()
        if body.startswith(" ; ", pos):
            pos += 3
            rest = body[pos:]
            words = rest.split(" ")
            if not rest or any(not w or not all(c.isascii() and (c.islower() or c.isdigit()) for c in w) for w in words):
                err("the residue is [a-z0-9]+ words with single spaces")
            a.residue = words
            pos = len(body)
        if pos != len(body):
            err("unexpected text at %d" % pos)
    except AskError as e:
        return "OPEN", None, str(e)
    a.tree = tree
    return "PASS", a, ""
