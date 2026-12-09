"""Recall@k as MTEB computes it for retrieval tasks: pytrec_eval's recall_k, averaged over queries.

Ties: every method hands over a strict ranking (its own deterministic order), converted here to
strictly decreasing scores, so pytrec_eval's tie-breaking by document id never decides anything.
"""
from typing import Dict, List, Sequence

import pytrec_eval


def ranking_to_run(rankings: Dict[str, List[str]]) -> Dict[str, Dict[str, float]]:
    return {q: {d: float(len(docs) - i) for i, d in enumerate(docs)} for q, docs in rankings.items()}


def recall_at(rankings: Dict[str, List[str]], qrels, ks: Sequence[int] = (2, 10, 100)) -> Dict[str, float]:
    run = ranking_to_run(rankings)
    measures = {"recall." + ",".join(str(k) for k in ks)}
    ev = pytrec_eval.RelevanceEvaluator({q: qrels[q] for q in run}, measures)
    per_q = ev.evaluate(run)
    out = {}
    for k in ks:
        vals = [m[f"recall_{k}"] for m in per_q.values()]
        out[f"recall@{k}"] = sum(vals) / len(vals)
    return out
