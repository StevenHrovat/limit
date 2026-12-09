"""Loaders for the LIMIT data shipped in this repository (MTEB jsonl format).

The upstream repository has no Python loader of its own; its README evaluates through MTEB.
These functions read exactly the files in data/<name>/ and nothing else.
"""
import json
import os
from typing import Dict, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _jsonl(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def load_limit(name: str = "limit-small") -> Tuple[Dict[str, str], Dict[str, str], Dict[str, Dict[str, int]]]:
    """Return (corpus, queries, qrels) for 'limit' or 'limit-small'.

    corpus:  doc_id -> text (title is empty in LIMIT and is ignored)
    queries: query_id -> text
    qrels:   query_id -> {doc_id: relevance}
    Order of corpus keys is the file order; every method uses that order to break ties.
    """
    base = os.path.join(REPO_ROOT, "data", name)
    corpus = {}
    for row in _jsonl(os.path.join(base, "corpus.jsonl")):
        corpus[row["_id"]] = ((row.get("title") or "") + " " + row["text"]).strip()
    queries = {row["_id"]: row["text"] for row in _jsonl(os.path.join(base, "queries.jsonl"))}
    qrels: Dict[str, Dict[str, int]] = {}
    for row in _jsonl(os.path.join(base, "qrels.jsonl")):
        qrels.setdefault(row["query-id"], {})[row["corpus-id"]] = int(row["score"])
    return corpus, queries, qrels
