"""Run the pre-registered vETM arms (docs/vETM-preregistration.md) on LIMIT / LIMIT-small.

  python code/run_vetm_eval.py --dataset limit-small --out results/vetm-limit-small.json
  python code/run_vetm_eval.py --dataset limit --out results/vetm-limit.json
Arms: A1 E0-constructive, A2 numeric hub, A3 full vETM, with ablations, GG off and on. Nothing is fitted on queries or qrels.
"""
import argparse
import json
import os
import platform
import sys
import time
from collections import Counter

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dmp_layered.baselines import BM25, topk_strict  # noqa: E402
from dmp_layered.data import REPO_ROOT, load_limit  # noqa: E402
from dmp_layered.e0 import build_registry, perturb_term  # noqa: E402
from dmp_layered.etm import IdentityIndex  # noqa: E402
from dmp_layered.im import DenseItemIM, PhaseIM, encode_cached, project  # noqa: E402
from dmp_layered.judge import Judge  # noqa: E402
from dmp_layered.metrics import recall_at  # noqa: E402
from dmp_layered.vetm import (ClaimsSpoke, GrammarProposer, Hub, IdentitySpoke, PhaseSpoke, VIIProposer, VIISpoke,  # noqa: E402
                              attack_test, build_e0, e0_from, fuse_top, recheck)
from dmp_layered.e0 import render_query  # noqa: E402
from dmp_layered.vii import NumericVII  # noqa: E402

MINILM = "sentence-transformers/all-MiniLM-L6-v2"
PHASE_D = 256
R = 64
BUDGET = 3331          # numbers per document (pre-registered)

VARIANTS = {
    "A1 E0-constructive (grammar + vii_proposer)": {"claims": 1},
    "A1 drop grammar (vii_proposer units only)": {"claims-noP1": 1},
    "A1 drop vii_proposer (grammar units only)": {"claims-noP2": 1},
    "A2 numeric hub (phase + vii_scorer + identity)": {"phase": 1, "vii_scorer": 1, "identity": 1},
    "A2 drop phase": {"vii_scorer": 1, "identity": 1},
    "A2 drop vii_scorer": {"phase": 1, "identity": 1},
    "A2 drop identity": {"phase": 1, "vii_scorer": 1},
    "A3 full vETM (phase + vii_scorer + claims)": {"phase": 1, "vii_scorer": 1, "claims": 1},
    "A3 drop phase": {"vii_scorer": 1, "claims": 1},
    "A3 drop vii_scorer": {"phase": 1, "claims": 1},
    "A3 drop claims": {"phase": 1, "vii_scorer": 1},
    "Re-run baseline: clause vectors r=64 alone (vii_scorer only)": {"vii_scorer": 1},
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="limit-small", choices=["limit", "limit-small"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=os.path.join(REPO_ROOT, "cache"))
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--no-stress", action="store_true")
    args = ap.parse_args()
    corpus, queries, qrels = load_limit(args.dataset)
    doc_ids = list(corpus)
    texts = [corpus[d] for d in doc_ids]
    passages = [t.encode("utf-8") for t in texts]
    qids = list(queries)
    qtexts = [queries[q] for q in qids]
    n = len(texts)
    tag = args.dataset
    res = {"dataset": tag, "n_docs": n, "n_queries": len(qids), "python": platform.python_version(), "argv": sys.argv,
           "arms": [], "integrity": {}, "diagnostics": {}}
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)

    def save():
        with open(args.out, "w") as f:
            json.dump(res, f, indent=1, default=str)

    def log(*a):
        print(time.strftime("%H:%M:%S"), *a, flush=True)

    # ---- registry
    t = time.time()
    reg = build_registry(doc_ids, texts)
    reg2 = build_registry(doc_ids, texts)
    assert reg.sha256 == reg2.sha256, "registry hash is not stable on rebuild"
    res["registry"] = reg.stats()
    res["registry"]["build_seconds"] = time.time() - t
    res["integrity"]["registry_hash_stable_on_rebuild"] = True
    reg_path = os.path.join(args.cache, f"registry-{tag}.json")
    os.makedirs(args.cache, exist_ok=True)
    reg.save(reg_path)
    log("registry", json.dumps(res["registry"]))
    save()

    # ---- IMs
    pim = PhaseIM(dim=PHASE_D, seed=0).fit(texts)
    pdv = pim.encode_corpus()
    iim = DenseItemIM(MINILM, r=R, cache_dir=args.cache, threads=args.threads).fit(texts, tag)
    sentences = [render_query(reg, a) for a in range(1, reg.n_attrs + 1)]
    z = lambda x: np.vstack([np.zeros((1, x.shape[1]), np.float32), x])
    phase_codes = z(pim.encode_queries(sentences))
    vii_codes = z(iim.encode_queries(sentences, tag + "-attrsent"))
    lab_full = encode_cached(MINILM, [reg.attr[a]["label"] for a in range(1, reg.n_attrs + 1)],
                             os.path.join(args.cache, f"{tag}-attrlabels-minilm.npy"), args.threads)
    attr_label_vecs = z(project(lab_full, iim.mean, iim.basis))
    log("IMs ready; unique clauses", iim.item_vecs.shape[0])

    # ---- E0 builds (GG off, GG on)
    judge = Judge(reg, passages)
    builds, e0s = {}, {}
    for gg in (False, True):
        props = [GrammarProposer(reg, passages), VIIProposer(reg, passages, texts, iim, attr_label_vecs)]
        rej = open(os.path.join(os.path.dirname(os.path.abspath(args.out)), f"vetm-rejected-{tag}.jsonl"), "w", encoding="utf-8") if not gg else None
        log("building E0, gg =", gg)
        b = build_e0(reg, passages, props, judge, gg, reject_log=rej, progress=lambda d: log("  docs", d))
        if rej:
            rej.close()
        builds[gg] = b
        if gg:   # run 3: what crossed each proposer's one door, in its vII code
            res.setdefault("vii", {})["doors_build"] = {
                pr.name: {"messages": dict(pr.door.passed), "code_bytes": pr.door.bytes_units[0], "units": pr.door.bytes_units[1],
                          "bytes_per_unit": pr.door.bytes_units[0] / max(1, pr.door.bytes_units[1]),
                          "plain_int64_bytes_per_unit": 8 * 5} for pr in props}
        e0s[gg] = {"full": e0_from(reg, b, ["grammar", "vii_proposer"]), "noP1": e0_from(reg, b, ["vii_proposer"]),
                   "noP2": e0_from(reg, b, ["grammar"])}
        log("  built in %.1fs; units %d" % (b.seconds, len(e0s[gg]["full"])), json.dumps({k: {x: y for x, y in v.items() if x != "reasons"} for k, v in b.per_proposer.items()}))
    for gg in (False, True):
        b = builds[gg]
        res["integrity"]["build_gg_" + ("on" if gg else "off")] = {
            "per_proposer": b.per_proposer, "build_seconds": b.seconds, "conservation_asserted": True,
            "grammar_open_regions": len(b.open_regions), "docs_with_open_region": len({r[0] for r in b.open_regions}),
            "open_region_reasons": dict(Counter(__import__("re").sub(r"\d+", "#", r[3]) for r in b.open_regions)),
            "e0_units": {k: len(v) for k, v in e0s[gg].items()},
            "e0_sha256": {k: v.sha256() for k, v in e0s[gg].items()}}
    res["integrity"]["gg_parity_e0_identical"] = all(e0s[False][k].sha256() == e0s[True][k].sha256() for k in e0s[False])
    res["integrity"]["independent_recheck_violations"] = {k: recheck(reg, v, texts) for k, v in e0s[False].items()}
    log("recheck", res["integrity"]["independent_recheck_violations"], "parity", res["integrity"]["gg_parity_e0_identical"])
    save()
    t = time.time()
    res["integrity"]["judge_attack"] = attack_test(reg, passages, e0s[False]["full"], total=10000, seed=0)
    res["integrity"]["judge_attack"]["seconds"] = time.time() - t
    log("attack", json.dumps(res["integrity"]["judge_attack"]))
    save()

    # ---- storage
    mi = iim.mean_items
    units_per_doc = len(e0s[False]["full"]) / n
    reg_share = res["registry"]["bytes"] / 4 / n
    res["storage"] = {"registry_bytes": res["registry"]["bytes"], "registry_numbers_per_doc": reg_share,
                      "units_per_doc_A1": units_per_doc, "A1_numbers_ids_only": units_per_doc + reg_share,
                      "A1_numbers_with_spans": 3 * units_per_doc + reg_share,
                      "A2_numbers_raw": 2 * PHASE_D + mi * R + 76 + reg_share,
                      "A2_numbers_gg": (2 * PHASE_D - 1) + mi * (R - 1) + 76 + reg_share,
                      "A3_numbers_raw": 2 * PHASE_D + mi * R + 3 * units_per_doc + reg_share,
                      "A3_numbers_gg": (2 * PHASE_D - 1) + mi * (R - 1) + 3 * units_per_doc + reg_share,
                      "budget": BUDGET}
    log("storage", json.dumps(res["storage"]))

    # ---- baselines (BM25 re-run)
    bm = BM25().fit(texts)
    to_ids = lambda rr: [[doc_ids[i] if not isinstance(i, str) else i for i in r] for r in rr]
    r_bm, _ = bm.search(qtexts)
    r_bm = to_ids(r_bm)
    bm_rec = recall_at(dict(zip(qids, r_bm)), qrels)
    res["baseline_bm25_rerun"] = bm_rec
    log("bm25", bm_rec)

    # ---- query-time runs
    ii = IdentityIndex(iim)
    for gg in (False, True):
        spokes = [PhaseSpoke(reg, pdv, phase_codes, gg), VIISpoke(reg, iim, vii_codes, gg), IdentitySpoke(reg, ii, pim, n),
                  ClaimsSpoke("claims", e0s[gg]["full"]), ClaimsSpoke("claims-noP1", e0s[gg]["noP1"]),
                  ClaimsSpoke("claims-noP2", e0s[gg]["noP2"])]
        hub = Hub(reg, spokes, gg)
        res.setdefault("vii", {})["numeric_smelly_gg_" + ("on" if gg else "off")] = {
            sp.name: NumericVII(sp.name, sp.enc.codes, gg).smelly_rate() for sp in spokes if hasattr(sp, "enc")}
        rankings = {v: [] for v in VARIANTS}
        opens, parse_info = [], []
        t = time.time()
        for qi, text in enumerate(qtexts):
            p = hub.compile(text)
            if p.verdict != "PASS":
                opens.append(qi)
                for v in VARIANTS:
                    rankings[v].append([])
                continue
            sc = hub.collect(qi, p.attr)
            parse_info.append((qi, p.attr))
            for v, w in VARIANTS.items():
                rankings[v].append([doc_ids[i] for i in fuse_top(sc, w)])
            if qi % 200 == 0:
                log("  gg", gg, "query", qi)
        dt = time.time() - t
        for v in VARIANTS:
            rec = recall_at(dict(zip(qids, rankings[v])), qrels)
            res["arms"].append({"arm": v, "gg": gg, **rec, "seconds_per_query_all_spokes": dt / len(qids)})
            log(v, "GG" if gg else "raw", json.dumps(rec))
        res["diagnostics"]["compile_gg_" + ("on" if gg else "off")] = dict(hub.compile_stats)
        if gg:
            res["vii"]["doors_query"] = {sp.name: dict(sp.door.passed) for sp in spokes}
        if not gg:
            qattr = dict(parse_info)
            e0 = e0s[False]["full"]
            miss = Counter()
            open_docs = {r[0] for r in builds[False].open_regions}
            for qi, q in enumerate(qids):
                for d in qrels[q]:
                    di = doc_ids.index(d) + 1 if n < 5000 else doc_index[d] if "doc_index" in globals() else None
                    if di is None:
                        globals()["doc_index"] = {x: i + 1 for i, x in enumerate(doc_ids)}
                        di = doc_index[d]
                    miss["pairs"] += 1
                    if qi not in qattr:
                        miss["missing_query_open"] += 1
                    elif di not in set(e0.docs_for(qattr[qi]).tolist()):
                        miss["missing_doc_unit_not_in_E0"] += 1
                        miss["missing_and_doc_has_open_region" if di in open_docs else "missing_and_doc_has_no_open_region"] += 1
            res["diagnostics"]["a1_qrels_pairs"] = dict(miss)
        save()

    # ---- stress S1 (full LIMIT only)
    if args.dataset == "limit" and not args.no_stress:
        spoke = VIISpoke(reg, iim, vii_codes, False)
        claims = ClaimsSpoke("claims", e0s[False]["full"])
        hub = Hub(reg, [claims], False)
        for name, plural in (("S1a lower-case, hyphen as space", False), ("S1b S1a + drop trailing s", True)):
            pt = ["Who likes " + perturb_term(q[len("Who likes "):-1], plural) + "?" for q in qtexts]
            hub.compile_stats.clear()
            r_a1 = []
            for qi, text in enumerate(pt):
                p = hub.compile(text)
                r_a1.append([] if p.verdict != "PASS" else [doc_ids[i] for i in fuse_top({"claims": claims.raw(p.attr)}, {"claims": 1})])
            r_bm2, _ = bm.search(pt)
            r_bm2 = to_ids(r_bm2)
            qv = iim.encode_queries(pt, tag + "-" + name[:3])
            r_cv = [[doc_ids[i] for i in fuse_top({"c": spoke.scores_for_vec(qv[k])}, {"c": 1})] for k in range(len(pt))]
            res["diagnostics"]["stress_" + name] = {
                "A1": recall_at(dict(zip(qids, r_a1)), qrels), "BM25": recall_at(dict(zip(qids, r_bm2)), qrels),
                "clause vectors r=64": recall_at(dict(zip(qids, r_cv)), qrels), "A1 compile": dict(hub.compile_stats)}
            log(name, json.dumps(res["diagnostics"]["stress_" + name]))
            save()
    save()
    log("done")


if __name__ == "__main__":
    main()
