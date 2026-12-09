"""Evaluate the DMP-layered retriever and the baselines on LIMIT / LIMIT-small.

All hyperparameters are fixed in the constants below before any run; nothing is fitted on queries or qrels.
Usage (from the repository root):
  python code/run_dmp_eval.py --dataset limit-small --out results/limit-small.json
  python code/run_dmp_eval.py --dataset limit --out results/limit.json
Seeds: PhaseIM seed 0, PCA sample seed 0. Threads: --threads (default 4).
"""
import argparse
import json
import os
import platform
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dmp_layered.baselines import BM25, ColBERTMaxSim, dense_search  # noqa: E402
from dmp_layered.data import REPO_ROOT, load_limit  # noqa: E402
from dmp_layered.etm import ETM  # noqa: E402
from dmp_layered.im import DenseItemIM, PhaseIM, encode_cached  # noqa: E402
from dmp_layered.metrics import recall_at  # noqa: E402
from dmp_layered.text import tokens  # noqa: E402

MINILM = "sentence-transformers/all-MiniLM-L6-v2"
PHASE_DIMS = [64, 256, 1024, 4096]         # complex dims; stored reals = 2x
COLBERT_R = [int(x) for x in os.environ.get("COLBERT_R", "16,32,0").split(",")]  # 0 = full model dimension (96)
ITEM_R = [16, 32, 64]
DMP = dict(d_a=256, k_a=1000)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="limit-small", choices=["limit", "limit-small"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=os.path.join(REPO_ROOT, "cache"))
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--skip", default="", help="comma list of method families to skip: bm25,dense,phase,colbert,item,idcheck,dmp")
    args = ap.parse_args()
    skip = set(filter(None, args.skip.split(",")))

    corpus, queries, qrels = load_limit(args.dataset)
    doc_ids = list(corpus)
    docs = [corpus[d] for d in doc_ids]
    qids = list(queries)
    qtexts = [queries[q] for q in qids]
    n = len(docs)
    tag = args.dataset
    results = {"dataset": args.dataset, "n_docs": n, "n_queries": len(qids),
               "python": platform.python_version(), "argv": sys.argv, "methods": []}

    def record(name, ranked, budget, seconds, extra=None):
        if ranked and len(ranked[0]) and not isinstance(ranked[0][0], str):
            rankings = {q: [doc_ids[i] for i in r] for q, r in zip(qids, ranked)}
        else:
            rankings = dict(zip(qids, ranked))
        rec = recall_at(rankings, qrels)
        row = {"method": name, **rec, **budget, "query_seconds_per_query": seconds / len(qids)}
        if extra:
            row.update(extra)
        results["methods"].append(row)
        print(json.dumps({k: v for k, v in row.items() if k != "example_ledger"}), flush=True)
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w") as f:
            json.dump(results, f, indent=1)

    mean_tokens = float(np.mean([len(tokens(t)) for t in docs]))

    if "bm25" not in skip:
        bm = BM25().fit(docs)
        t = time.time(); r, touched = bm.search(qtexts); dt = time.time() - t
        record("BM25 (k1=0.9, b=0.4)", r, {"floats_per_doc": bm.postings_per_doc, "ints_per_doc": bm.postings_per_doc,
               "query_mult_adds": touched, "vectors_per_doc": 0}, dt)

    if "dense" not in skip:
        dv = encode_cached(MINILM, docs, os.path.join(args.cache, f"{tag}-docs-minilm.npy"), args.threads)
        qv = encode_cached(MINILM, qtexts, os.path.join(args.cache, f"{tag}-qdocs-minilm.npy"), args.threads)
        t = time.time(); r = dense_search(qv, dv); dt = time.time() - t
        record("Dense single vector (all-MiniLM-L6-v2, d=384)", r, {"floats_per_doc": 384, "ints_per_doc": 0,
               "query_mult_adds": n * 384, "vectors_per_doc": 1}, dt)

    phase_cache = {}

    def phase(D):
        if D not in phase_cache:
            im = PhaseIM(dim=D, seed=0).fit(docs)
            phase_cache[D] = (im, im.encode_corpus(), im.encode_queries(qtexts))
        return phase_cache[D]

    if "phase" not in skip:
        for D in PHASE_DIMS:
            im, dv, qv = phase(D)
            t = time.time(); r = dense_search(qv, dv); dt = time.time() - t
            record(f"PhaseIM single vector (D={D} complex = {2*D} reals)", r, {"floats_per_doc": 2 * D, "ints_per_doc": 0,
                   "query_mult_adds": n * 2 * D, "vectors_per_doc": 1}, dt)
            if D != DMP["d_a"]:
                phase_cache.pop(D)

    if "colbert" not in skip:
        cb = ColBERTMaxSim(cache_dir=args.cache, threads=args.threads).encode(docs, qtexts, tag)
        for rr in COLBERT_R:
            r, dim, lmax, dt = cb.search(r=rr)
            lq = cb.qv.shape[1]
            record(f"ColBERT MaxSim (answerai-colbert-small-v1, dim={dim})", r,
                   {"floats_per_doc": cb.mean_tokens * dim, "ints_per_doc": 0,
                    "query_mult_adds": n * cb.mean_tokens * lq * dim, "vectors_per_doc": cb.mean_tokens}, dt)
        del cb

    if "item" not in skip or "dmp" not in skip:
        item_ims = {rr: DenseItemIM(MINILM, r=rr, cache_dir=args.cache, threads=args.threads).fit(docs, tag) for rr in ITEM_R}
        q_items = {rr: im.encode_queries(qtexts, tag) for rr, im in item_ims.items()}

    if "item" not in skip:
        pim, pdv, pqv = phase(DMP["d_a"])
        for rr in ITEM_R:
            etm = ETM(doc_ids, pim, pdv, item_ims[rr], k_a=None, use_vbox=False, use_layer_a=False)
            t = time.time(); r, _ = etm.run_all(qtexts, pqv, q_items[rr]); dt = time.time() - t
            im = item_ims[rr]
            record(f"Clause multi-vector MaxSim (vIIs only, r={rr})", r,
                   {"floats_per_doc": im.stored_floats_per_doc(), "ints_per_doc": 0,
                    "query_mult_adds": n * im.mean_items * rr, "vectors_per_doc": im.mean_items}, dt)

    if "idcheck" not in skip:
        # control: the vBox identity check alone (closed documents in corpus order, nothing else)
        from dmp_layered.etm import IdentityIndex
        pim = phase(DMP["d_a"])[0]
        idx = IdentityIndex(item_ims[ITEM_R[0]])
        t = time.time()
        r = [sorted(idx.closing_docs(pim.content_tokens(q)))[:100] for q in qtexts]
        dt = time.time() - t
        record("Control: vBox identity check only (clause contains all query content tokens)", r,
               {"floats_per_doc": 0, "ints_per_doc": mean_tokens, "query_mult_adds": 0, "vectors_per_doc": 0}, dt)

    if "dmp" not in skip:
        D = DMP["d_a"]; ka = DMP["k_a"]
        pim, pdv, pqv = phase(D)
        variants = [(rr, True, True, False) for rr in ITEM_R] + [(64, False, True, False), (64, True, False, False)]
        variants += [(rr, True, True, True) for rr in ITEM_R] + [(64, False, True, True), (64, True, False, True)]  # GG content channels
        only = os.environ.get("DMP_ONLY", "")       # "gg" runs only the GG-channel variants
        if only == "gg":
            variants = [v for v in variants if v[3]]
        for rr, use_vbox, use_a, gg in variants:
            im = item_ims[rr]
            etm = ETM(doc_ids, pim, pdv, im, k_a=ka, use_vbox=use_vbox, use_layer_a=use_a, gg=gg)
            t = time.time(); r, ledgers = etm.run_all(qtexts, pqv, q_items[rr]); dt = time.time() - t
            k_eff = min(ka, n) if use_a else n
            floats = (2 * D if use_a else 0) + im.stored_floats_per_doc()
            if gg:  # GG content: one real fewer per complex code (layer A vector and every vII)
                floats = ((2 * D - 1) if use_a else 0) + im.mean_items * (rr - 1)
            ints = mean_tokens if use_vbox else 0  # clause token ids for the identity check
            cost = (n * 2 * D if use_a else 0) + k_eff * im.mean_items * rr
            name = "DMP-ETM " + ("(layer A PhaseIM D=%d, k_a=%d) + " % (D, ka) if use_a else "(no layer A) + ") \
                   + f"MW transcoder + vIIs r={rr}" + (" + vBox" if use_vbox else " (no vBox)") \
                   + (" [GG content channels]" if gg else "")
            closed = float(np.mean([l[-1].get("closed", 0) for l in ledgers]))
            record(name, r, {"floats_per_doc": floats, "ints_per_doc": ints, "query_mult_adds": cost,
                             "vectors_per_doc": (1 if use_a else 0) + im.mean_items}, dt,
                   {"mean_closed_boxes_in_top100": closed, "example_ledger": ledgers[0]})


if __name__ == "__main__":
    main()
