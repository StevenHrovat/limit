"""Run 3, the paraphrase test on BEIR Quora (docs/run3-preregistration.md section 3, amendment 1).

Arms: BM25, Dense (MiniLM single vector), Q1 E0 alone, Q2 vETM (E0, OPEN -> fallback to the numeric spokes through their
doors), Q3 numeric hub, Q2 ablations. Evaluation as BEIR: test split, a document with the query's own id is removed."""
import argparse, json, os, platform, sys, time
from collections import Counter
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pytrec_eval

from dmp_layered.baselines import BM25, topk_strict
from dmp_layered.beir import load_beir
from dmp_layered.data import REPO_ROOT
from dmp_layered.e0_text import (TextRegistry, TokenJudge, TokenProposer, attack_text, build_text_e0, compile_query,
                                 recheck_text)
from dmp_layered.gg import Kind, VAPICard, seal
from dmp_layered.im import DenseItemIM, PhaseIM, encode_cached
from dmp_layered.text import clauses
from dmp_layered.vetm import PhaseSpoke, Spoke, VIISpoke, scores_in_range
from dmp_layered.vii import Door, NumericVII

MINILM = "sentence-transformers/all-MiniLM-L6-v2"
PHASE_D, R, W_CLAIMS, TOP = 256, 384, 3.0, 100


class TermClaimsSpoke(Spoke):
    """E0.claims as a spoke for text: QUERY_IDS{attr: TERM numbers} in, score 1 where every term has a verified unit."""
    name = "claims"

    def __init__(self, claims, n_docs):
        self.claims, self.n = claims, n_docs
        self.door = Door(self.name)
        self.card = VAPICard("claims.step", "scores in [0,1]; 1 only where E0.claims holds a PASS unit for every term",
                             "R136a1: a document mentioning every content term of the question answers it", scores_in_range(n_docs))

    def raw_terms(self, terms):
        lists = sorted((self.claims.docs_for(t) for t in terms), key=len)
        M = lists[0]
        for L in lists[1:]:
            M = M[np.isin(M, L, assume_unique=True)]
        a = np.zeros(self.n)
        a[M.astype(np.int64) - 1] = 1.0
        return a

    def step(self, q, gg):
        return self._out(q, self.raw_terms(q.fields["attr"].tolist()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=os.path.join(REPO_ROOT, "cache"))
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--limit-queries", type=int, default=0)   # smoke tests only
    args = ap.parse_args()
    t_all = time.time()
    log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)
    corpus, queries, qrels = load_beir("quora", "test")
    doc_ids = list(corpus); texts = [corpus[d] for d in doc_ids]; passages = [t.encode("utf-8") for t in texts]
    qids = list(queries)
    if args.limit_queries:
        qids = qids[:args.limit_queries]
    qtexts = [queries[q] for q in qids]
    N, NQ = len(doc_ids), len(qids)
    dnum = {d: i + 1 for i, d in enumerate(doc_ids)}
    own = [dnum.get(q) for q in qids]
    res = {"dataset": "BEIR quora test", "n_docs": N, "n_queries": NQ, "qrels_rows": sum(len(qrels[q]) for q in qids),
           "queries_whose_id_is_a_corpus_id": sum(o is not None for o in own), "python": platform.python_version(),
           "argv": sys.argv, "arms": [], "integrity": {}, "diagnostics": {}}
    textset = set(texts)
    res["queries_whose_text_equals_a_document"] = sum(q in textset for q in qtexts)
    del textset
    save = lambda: json.dump(res, open(args.out, "w"), indent=1, default=str)

    # ---- metrics: over all queries, a query with no ranking counts 0
    ev = pytrec_eval.RelevanceEvaluator({q: qrels[q] for q in qids}, {"ndcg_cut.10", "recall.2,10,100"})

    def metrics(rank_idx, subset=None):
        run = {}
        for i, q in enumerate(qids):
            r = rank_idx[i]
            if len(r):
                run[q] = {doc_ids[int(j)]: float(len(r) - k) for k, j in enumerate(r)}
        per = ev.evaluate(run)
        idx = range(NQ) if subset is None else subset
        out = {}
        for m, k in (("ndcg@10", "ndcg_cut_10"), ("recall@2", "recall_2"), ("recall@10", "recall_10"), ("recall@100", "recall_100")):
            v = [per[qids[i]][k] if qids[i] in per else 0.0 for i in idx]
            out[m] = float(np.mean(v)) if v else None
        return out

    def top_excl(scores, i, positive_only):
        s = scores.astype(np.float64, copy=True)
        if own[i] is not None:
            s[own[i] - 1] = -np.inf
        idx = topk_strict(s, TOP)
        return idx[s[idx] > 0] if positive_only else idx[np.isfinite(s[idx])]

    # ---- registry
    t = time.time()
    reg = TextRegistry(doc_ids, passages, qtexts)
    reg2 = TextRegistry(doc_ids, passages, qtexts)
    assert reg.sha256 == reg2.sha256 and reg.sha256_queries == reg2.sha256_queries
    del reg2
    res["registry"] = reg.stats(); res["registry"]["build_seconds"] = time.time() - t
    log("registry", json.dumps(res["registry"])); save()

    # ---- E0 (GG off and on)
    judge = TokenJudge(reg, passages)
    e0 = {}
    for gg in (False, True):
        prop = TokenProposer(reg, passages)
        c, st = build_text_e0(reg, passages, prop, judge, gg, progress=lambda d: log("  docs", d))
        e0[gg] = c
        res["integrity"]["build_gg_" + ("on" if gg else "off")] = st
        log("E0 gg", gg, json.dumps({k: v for k, v in st.items() if k != "reasons"}))
    res["integrity"]["gg_parity_e0_identical"] = e0[False].sha256() == e0[True].sha256()
    claims = e0[False]; del e0
    res["integrity"]["independent_recheck_violations"] = recheck_text(reg, claims, passages)
    t = time.time()
    res["integrity"]["judge_attack"] = attack_text(reg, passages, claims, judge, total=10000, seed=0)
    res["integrity"]["judge_attack"]["seconds"] = time.time() - t
    log("recheck", res["integrity"]["independent_recheck_violations"], "attack", json.dumps(res["integrity"]["judge_attack"])); save()

    # ---- compile every query (the compiler's vII); resolved vs OPEN
    comp = [compile_query(reg, claims, qt, own[i]) for i, qt in enumerate(qtexts)]
    resolved = [i for i, c in enumerate(comp) if c[0] == "PASS"]
    fallback = [i for i, c in enumerate(comp) if c[0] != "PASS"]
    res["diagnostics"]["compile"] = {"resolved": len(resolved), "open": len(fallback), "share_resolved": len(resolved) / NQ,
                                     "open_reasons": dict(Counter(c[3] for c in comp if c[0] != "PASS")),
                                     "roundtrip_violations": sum(not c[4] for c in comp),
                                     "mean_match_set_size_resolved": float(np.mean([len(comp[i][2]) for i in resolved])) if resolved else None,
                                     "median_match_set_size_resolved": float(np.median([len(comp[i][2]) for i in resolved])) if resolved else None}
    log("compile", json.dumps(res["diagnostics"]["compile"])); save()
    subsets = {"all": None, "resolved": resolved, "fallback": fallback}

    def record(arm, gg, ranks, seconds=None):
        row = {"arm": arm, "gg": gg}
        for name, sub in subsets.items():
            row[name] = metrics(ranks, sub)
        if seconds is not None:
            row["seconds_per_query"] = seconds
        res["arms"].append(row); log(arm, "GG" if gg else "raw", json.dumps(row["all"])); save()

    # ---- baselines
    t = time.time()
    bm = BM25().fit(texts)
    r_bm = []
    for i, q in enumerate(qtexts):
        ids = [bm.vocab[x] for x in set(__import__("dmp_layered.text", fromlist=["tokens"]).tokens(q)) if x in bm.vocab]
        s = np.asarray(bm.mat[ids].sum(axis=0)).ravel() if ids else np.zeros(N)
        r_bm.append(top_excl(s, i, positive_only=False))
    record("BM25", False, r_bm, (time.time() - t) / NQ)
    del bm
    dv = encode_cached(MINILM, texts, os.path.join(args.cache, "quora-docs-" + MINILM.replace("/", "_") + ".npy"), args.threads)
    qv = encode_cached(MINILM, qtexts if not args.limit_queries else qtexts,
                       os.path.join(args.cache, "quora-test-queries-" + MINILM.replace("/", "_") + ".npy") if not args.limit_queries else "",
                       args.threads)
    t = time.time()
    r_dn = []
    for s0 in range(0, NQ, 64):
        sc = qv[s0:s0 + 64] @ dv.T
        for k, row in enumerate(sc):
            r_dn.append(top_excl(row, s0 + k, positive_only=False))
    record("Dense (MiniLM, 1 vector)", False, r_dn, (time.time() - t) / NQ)
    del dv, sc
    q1 = [comp[i][2][:0] if comp[i][0] != "PASS" else None for i in range(NQ)]
    r_q1 = [np.zeros(0, np.int64) if comp[i][0] != "PASS" else np.sort(comp[i][2]).astype(np.int64)[:TOP] - 1 for i in range(NQ)]
    record("Q1 E0 alone", False, r_q1)

    # ---- numeric IMs
    pim = PhaseIM(dim=PHASE_D, seed=0).fit(texts)
    pdv = pim.encode_corpus()
    pim._doc_tokens = None
    no_clause = [i for i, t in enumerate(texts) if not clauses(t)]
    res["diagnostics"]["docs_without_clause"] = len(no_clause)
    iim = DenseItemIM(MINILM, r=R, cache_dir=args.cache, threads=args.threads).fit(texts, "quora")
    z = lambda x: np.vstack([np.zeros((1, x.shape[1]), np.float32), x])
    phase_codes = z(pim.encode_queries(qtexts))
    vii_codes = z(iim.encode_queries(qtexts, "quora-test" if not args.limit_queries else "quora-smoke"))
    res["diagnostics"]["unique_clauses"] = int(iim.item_vecs.shape[0]); res["diagnostics"]["mean_clauses_per_doc"] = iim.mean_items
    log("IMs ready"); save()
    adapter = SimpleNamespace(n_docs=N, n_attrs=NQ)
    compiler_card = VAPICard("compiler.emit", "a compiled query names only registry numbers",
                             "R136a1: the question's content terms are what the user asks for",
                             lambda m: bool(np.all(m.fields["attr"] >= 1)))

    def run_mode(gg, phase, vii):
        cl = TermClaimsSpoke(claims, N)
        res.setdefault("vii", {})["numeric_smelly_gg_" + ("on" if gg else "off")] = {
            s.name: NumericVII(s.name, s.enc.codes, gg).smelly_rate() for s in (phase, vii)}
        ranks = {a: [] for a in ("Q2 vETM", "Q3 numeric hub", "Q2 drop phase", "Q2 drop vii_scorer")}
        t = time.time()
        for i in range(NQ):
            if gg:
                msg = compiler_card.assert_step(seal(Kind.QUERY_IDS, "compiler", i, 3, attr=np.array([i + 1], np.int64)))
                sc = {}
                for s in (phase, vii):
                    q = s.door.receive(msg, Kind.QUERY_IDS)
                    r = s.door.receive(s.step(q, True), Kind.SPOKE_SCORES)
                    sc[s.name] = r.fields["score"]
                if comp[i][0] == "PASS":
                    m2 = compiler_card.assert_step(seal(Kind.QUERY_IDS, "compiler", i, 3, attr=np.array(comp[i][1], np.int64)))
                    r = cl.door.receive(cl.step(cl.door.receive(m2, Kind.QUERY_IDS), True), Kind.SPOKE_SCORES)
                    sc["claims"] = r.fields["score"]
            else:
                sc = {"phase": phase.raw(i + 1), "vii_scorer": vii.raw(i + 1)}
                if comp[i][0] == "PASS":
                    sc["claims"] = cl.raw_terms(comp[i][1])
            c = W_CLAIMS * sc["claims"] if "claims" in sc else 0.0
            ranks["Q2 vETM"].append(top_excl(c + sc["phase"] + sc["vii_scorer"], i, True))
            ranks["Q3 numeric hub"].append(top_excl(sc["phase"] + sc["vii_scorer"], i, True))
            ranks["Q2 drop phase"].append(top_excl(c + sc["vii_scorer"], i, True))
            ranks["Q2 drop vii_scorer"].append(top_excl(c + sc["phase"], i, True))
            if i % 1000 == 0:
                log("  gg", gg, "query", i)
        dt = (time.time() - t) / NQ
        for a, rk in ranks.items():
            record(a, gg, rk, dt)
        if gg:
            res["vii"]["doors_query"] = {s.name: dict(s.door.passed) for s in (phase, vii, cl)}
        return ranks

    ph = PhaseSpoke(adapter, pdv, phase_codes, False); vi = VIISpoke(adapter, iim, vii_codes, False)
    off = run_mode(False, ph, vi)
    del ph, vi
    ph = PhaseSpoke(adapter, pdv, phase_codes, True); ph.docs = None; del pdv
    vi = VIISpoke(adapter, iim, vii_codes, True); iim.item_vecs = None
    on = run_mode(True, ph, vi)
    res["integrity"]["gg_parity_max_abs_diff"] = max(
        abs(a["all"][m] - b["all"][m]) for a in res["arms"] if not a["gg"] for b in res["arms"]
        if b["gg"] and b["arm"] == a["arm"] for m in a["all"])
    res["integrity"]["gg_parity_identical_rankings_Q2"] = sum(
        np.array_equal(x, y) for x, y in zip(off["Q2 vETM"], on["Q2 vETM"])) / NQ
    # storage (numbers per document, as in run 2): E0 units x 3 (term, start, end); numeric codes
    upd = len(claims) / N
    res["storage"] = {"e0_units_per_doc": upd, "e0_numbers_per_doc_with_spans": 3 * upd,
                      "e0_code_bytes_per_unit_door": res["integrity"]["build_gg_on"]["door"]["bytes_per_unit"],
                      "phase_numbers_per_doc_raw": 2 * PHASE_D, "vii_numbers_per_doc_raw": iim.mean_items * R,
                      "dense_numbers_per_doc": 384}
    res["seconds_total"] = time.time() - t_all
    save(); log("done")


if __name__ == "__main__":
    main()
