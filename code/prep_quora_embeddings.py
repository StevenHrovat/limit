"""Encode Quora once (cached): documents (Dense baseline), unique clauses (vii_scorer), test queries. No scoring here."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dmp_layered.beir import load_beir
from dmp_layered.im import encode_cached
from dmp_layered.text import clauses
M = "sentence-transformers/all-MiniLM-L6-v2"
C = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache")
th = int(sys.argv[1]) if len(sys.argv) > 1 else 4
corpus, queries, qrels = load_beir()
docs = list(corpus.values()); qs = list(queries.values())
t = time.time(); encode_cached(M, qs, os.path.join(C, "quora-test-queries-" + M.replace("/", "_") + ".npy"), th); print("queries", time.time() - t, flush=True)
t = time.time(); encode_cached(M, docs, os.path.join(C, "quora-docs-" + M.replace("/", "_") + ".npy"), th); print("docs", time.time() - t, flush=True)
uniq = {}
for d in docs:
    for it in clauses(d):
        uniq.setdefault(it, len(uniq))
print("unique clauses", len(uniq), flush=True)
t = time.time(); encode_cached(M, list(uniq), os.path.join(C, "quora-items-" + M.replace("/", "_") + ".npy"), th); print("items", time.time() - t, flush=True)
