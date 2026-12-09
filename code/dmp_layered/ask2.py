"""The asking language E0-ASK-2 (run 7): D6 operators with the meanings Steven gave on 2026-12-09 (t1226u / t1227u, relayed).
Meanings, sources and what is still undefined: docs/asking-operators.md.

  text     := sentence { " : " sentence }       ':' relates full sentences: A, from there follows B (ordered, not commutative)
  sentence := group [ " ; " residue ] mark       ';' the decidability edge: left decided by E0, right the residue E0 cannot name
  mark     := "?" | "!"                          '?' asks (posed, never assumed); '!' states (certified by a check anyone can run)
  group    := '""' | term { " , " term }         ',' commutative, builds structure inside one sentence; '""' the empty set
  term     := "(" group ")" | "." literal        '.' inclusion (the answer contains the literal); '()' grouping only, no meaning
  literal  := '"' label '"'                      label: one or more characters; '"' and '\\' escaped with '\\'
  residue  := [a-z0-9]+ words, single spaces

Meaning of a sentence (canonical form): (mark, frozenset of labels, tuple of residue words). '()' and the order of ',' sides do not
change it; the order of ':' sentences does. A group that is '""' has the empty label set.
"""
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

EMPTY = '""'


class AskError(ValueError):
    pass


@dataclass
class Sentence:
    tree: object                   # list of nodes; a node is a label (str) or a nested list (a '()' group); [] = '""'
    mark: str                      # '?' or '!'
    residue: Tuple[str, ...] = ()

    def labels(self) -> List[str]:
        out = []
        def walk(n):
            for x in n:
                walk(x) if isinstance(x, list) else out.append(x)
        walk(self.tree)
        return out

    def meaning(self):
        return (self.mark, frozenset(self.labels()), tuple(self.residue))


def lit(label: str) -> str:
    if label == "":
        raise AskError('"" is the empty set, not a label')
    return '"' + label.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_sentence(s: Sentence) -> str:
    def g(node, top):
        if not node:
            if not top:
                raise AskError("an empty group is written \"\" at the top of a sentence only")
            return EMPTY
        body = " , ".join(g(x, False) if isinstance(x, list) else "." + lit(x) for x in node)
        return body if top else "(" + body + ")"
    out = g(s.tree, True)
    if s.residue:
        out += " ; " + " ".join(s.residue)
    if s.mark not in "?!" or len(s.mark) != 1:
        raise AskError("a sentence ends with ? or !")
    return out + s.mark


def render(text: List[Sentence]) -> str:
    return " : ".join(render_sentence(s) for s in text)


def parse(src: str, is_label: Callable[[str], bool]) -> Tuple[str, Optional[List[Sentence]], str]:
    """-> ('PASS', [Sentence, ...], '') or ('OPEN', None, reason)."""
    pos = 0

    def err(m):
        raise AskError("%s at %d" % (m, pos))

    def literal():
        nonlocal pos
        if not src.startswith('"', pos):
            err('a label literal starts with "')
        pos += 1
        out = []
        while pos < len(src):
            c = src[pos]
            if c == "\\" and pos + 1 < len(src) and src[pos + 1] in '"\\':
                out.append(src[pos + 1]); pos += 2; continue
            if c == '"':
                pos += 1
                lab = "".join(out)
                if lab == "":
                    err('"" is the empty set, not a label')
                if not is_label(lab):
                    err("unknown label %r" % lab)
                return lab
            out.append(c); pos += 1
        err("unterminated literal")

    def group(top):
        nonlocal pos
        if top and src.startswith(EMPTY, pos) and not src.startswith(EMPTY + '"', pos):
            pos += 2
            return []
        nodes = [term()]
        while src.startswith(" , ", pos):
            pos += 3
            nodes.append(term())
        return nodes

    def term():
        nonlocal pos
        if src.startswith("(", pos):
            pos += 1
            n = group(False)
            if not src.startswith(")", pos):
                err("missing )")
            pos += 1
            return n
        if src.startswith(".", pos):
            pos += 1
            return literal()
        err("expected . or ( or \"\"")

    def sentence():
        nonlocal pos
        tree = group(True)
        residue = ()
        if src.startswith(" ; ", pos):
            pos += 3
            j = pos
            while j < len(src) and src[j] not in "?!":
                j += 1
            words = src[pos:j].split(" ")
            if any(not w or not all(c.isascii() and (c.islower() or c.isdigit()) for c in w) for w in words):
                err("the residue is [a-z0-9]+ words with single spaces")
            residue = tuple(words); pos = j
        if pos >= len(src) or src[pos] not in "?!":
            err("a sentence ends with ? or !")
        mark = src[pos]; pos += 1
        return Sentence(tree, mark, residue)

    try:
        text = [sentence()]
        while src.startswith(" : ", pos):
            pos += 3
            text.append(sentence())
        if pos != len(src):
            err("unexpected text")
    except AskError as e:
        return "OPEN", None, str(e)
    return "PASS", text, ""


def meaning(text: List[Sentence]):
    return tuple(s.meaning() for s in text)
