"""Tokenisation and clause splitting, shared by every method so that none gets a private advantage.

Clause (item) splitting is generic punctuation splitting: , ; . and a leading "and ". It does not
parse the LIMIT template ("<name> likes A, B, ..."); the first clause keeps the name and the verb.
"""
import re
from typing import List

_TOKEN = re.compile(r"[a-z0-9]+")
_CLAUSE = re.compile(r"[,;.]")


def tokens(text: str) -> List[str]:
    return _TOKEN.findall(text.lower())


def clauses(text: str) -> List[str]:
    out = []
    for part in _CLAUSE.split(text):
        part = part.strip()
        if part.lower().startswith("and "):
            part = part[4:].strip()
        if part:
            out.append(part)
    return out
