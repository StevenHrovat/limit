"""Loader for a BEIR dataset downloaded into cache/beir/<name>/ (corpus.jsonl, queries.jsonl, qrels/<split>.tsv).

The data are not part of this repository (Quora: "subject to our Terms of Service, allowing for non-commercial use").
A document's text is title + " " + text, stripped, as in data.load_limit (Quora titles are all empty).
"""
import csv
import json
import os
from typing import Dict, Tuple

from .data import REPO_ROOT

QUORA_ZIP_MD5 = "18fb154900ba42a600f84b839c173167"   # BEIR README, equal to the downloaded file


def load_beir(name: str = "quora", split: str = "test") -> Tuple[Dict[str, str], Dict[str, str], Dict[str, Dict[str, int]]]:
    base = os.path.join(REPO_ROOT, "cache", "beir", name)
    corpus = {}
    with open(os.path.join(base, "corpus.jsonl"), encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            corpus[row["_id"]] = ((row.get("title") or "") + " " + row["text"]).strip()
    qrels: Dict[str, Dict[str, int]] = {}
    with open(os.path.join(base, "qrels", split + ".tsv"), encoding="utf-8") as f:
        r = csv.reader(f, delimiter="\t")
        header = next(r)
        assert header == ["query-id", "corpus-id", "score"], header
        for q, d, s in r:
            qrels.setdefault(q, {})[d] = int(s)
    queries = {}
    with open(os.path.join(base, "queries.jsonl"), encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if row["_id"] in qrels:
                queries[row["_id"]] = row["text"]
    return corpus, queries, qrels
