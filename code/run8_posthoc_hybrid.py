"""Run 8 POST HOC arm (not pre-registered; written after the run 8 test numbers were seen): the standard hybrid, Dense cosine + lambda x BM25
(BM25 scores of the same Dense top-100, divided by their maximum), lambda chosen on the same three dev sets and the same lambda grid as run 8.
Purpose: is the run 8 gain more than plain Dense+BM25 fusion?   python code/run8_posthoc_hybrid.py dev | test fiqa|arguana"""
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import run8_answer_first as r8
from dmp_layered.baselines import BM25
from dmp_layered.text import tokens

R = r8.R; CFG = os.path.join(R, "run8-posthoc-hybrid-config.json")


def bm_norm(cp, qtexts, CI, bm):
    out = []
    for i, q in enumerate(qtexts):
        ids = [bm.vocab[t] for t in set(tokens(q)) if t in bm.vocab]
        s = np.asarray(bm.mat[ids].sum(axis=0)).ravel()[CI[i]] if ids else np.zeros(len(CI[i]))
        out.append(s / s.max() if s.max() > 0 else s)
    return out


def ranks(CI, CS, B, lam):
    return [[int(x) for x in CI[i][np.lexsort((np.arange(len(CI[i])), -(CS[i].astype(np.float64) + lam * B[i])))]] for i in range(len(CI))]


def main():
    mode = sys.argv[1]; threads = 6
    import torch; torch.set_num_threads(threads)
    if mode == "dev":
        per = {}
        for name, split in r8.DEV:
            cp = r8.Corpus(name, threads); qids, qt, qr = cp.questions(split); qv, I, S = cp.dense(split, qt)
            CI, CS = r8.self_removed(I, S, qids, cp.doc_ids, False)
            B = bm_norm(cp, qt, CI, BM25().fit(cp.texts))
            d = float(np.mean(r8.perq_ndcg(qids, qr, cp.doc_ids, [list(r) for r in CI])))
            per[name] = {"dense": d, "lam": {str(l): float(np.mean(r8.perq_ndcg(qids, qr, cp.doc_ids, ranks(CI, CS, B, l)))) for l in r8.LAMBDAS}}
            print(name, per[name], flush=True)
        gain = {str(l): float(np.mean([per[n]["lam"][str(l)] - per[n]["dense"] for n in per])) for l in r8.LAMBDAS}
        best = max(r8.LAMBDAS, key=lambda l: (round(gain[str(l)], 12), -l))
        json.dump({"per_set": per, "mean_gain": gain, "lambda": best if gain[str(best)] > 0 else 0.0, "POST_HOC": True}, open(CFG, "w"), indent=1)
        print("chosen", best, gain)
    else:
        name = sys.argv[2]
        rel = os.path.relpath(CFG, r8.REPO_ROOT)
        assert subprocess.run(["git", "diff", "--quiet", "HEAD", "--", rel], cwd=r8.REPO_ROOT).returncode == 0, "config not committed"
        lam = json.load(open(CFG))["lambda"]
        cp = r8.Corpus(name, threads); qids, qt, qr = cp.questions("test"); qv, I, S = cp.dense("test", qt)
        CI, CS = r8.self_removed(I, S, qids, cp.doc_ids, name == "arguana")
        bm = BM25().fit(cp.texts); B = bm_norm(cp, qt, CI, bm)
        rk = ranks(CI, CS, B, lam); res = {"POST_HOC": True, "lambda": lam, "hybrid": r8.evaluate(qids, qr, cp.doc_ids, rk)}
        pq = r8.perq_ndcg(qids, qr, cp.doc_ids, rk); r8json = json.load(open(os.path.join(R, "run8-%s.json" % name)))
        r8pq = r8.perq_ndcg(qids, qr, cp.doc_ids, [[int(x) for x in r] for r in CI])  # dense, for the interval
        res["boot_hybrid_minus_Dense"] = r8.boot(pq, r8pq)
        # R8 per-question from the stored rankings is not saved; recompute R8 ranking
        cfg = json.load(open(os.path.join(R, "run8-config.json")))["R8"]
        comps, _ = r8.components(cp, qt, CI, CS)
        r8pq2 = r8.perq_ndcg(qids, qr, cp.doc_ids, r8.rankings(CI, CS, comps, cfg["mix"], cfg["K"], cfg["lambda"]))
        res["R8_check_ndcg10"] = float(r8pq2.mean()); res["boot_R8_minus_hybrid"] = r8.boot(r8pq2, pq)
        json.dump(res, open(os.path.join(R, "run8-posthoc-hybrid-%s.json" % name), "w"), indent=1); print(json.dumps(res))


main()
