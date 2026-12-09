"""Run 5 (docs/run5-preregistration.md): leak-filtered Quora pairs -> contrastive adapter on MiniLM -> trained chain (Q5T),
trained door (Q4T), fallback fix (Q6, Q6T). Resumable: stages write cache/run5/<name>; reuses run 4's cache (E0, Q3 lists, door)."""
import csv, json, os, platform, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pytrec_eval
import torch

from dmp_layered.baselines import topk_strict
from dmp_layered.beir import load_beir
from dmp_layered.data import REPO_ROOT
from dmp_layered.e0_text import TextClaims, TextRegistry, toks
from dmp_layered.im import DenseItemIM, PhaseIM, encode_cached
from dmp_layered.vetm import encoder_factor

MINILM = "sentence-transformers/all-MiniLM-L6-v2"
C = os.path.join(REPO_ROOT, "cache"); C4 = os.path.join(C, "run4"); C5 = os.path.join(C, "run5")
OUT = os.path.join(REPO_ROOT, "results", "run5-quora.json")
TOP, RMAX, K = 100, 10, 50
TAUS = [round(0.60 + 0.02 * i, 2) for i in range(20)]
log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)
norm_t = lambda s: " ".join(s.lower().split())


def main():
    res = json.load(open(OUT)) if os.path.exists(OUT) else {}
    res.update({"python": platform.python_version(), "torch": torch.__version__})
    save = lambda: json.dump(res, open(OUT, "w"), indent=1, default=str)
    corpus, qt, qrels_t = load_beir("quora", "test"); _, qd, qrels_d = load_beir("quora", "dev")
    doc_ids = list(corpus); texts = [corpus[d] for d in doc_ids]; ps = [t.encode() for t in texts]; N = len(doc_ids)
    dnum = {d: i + 1 for i, d in enumerate(doc_ids)}
    splits = {"test": (list(qt), [qt[q] for q in qt], qrels_t), "dev": (list(qd), [qd[q] for q in qd], qrels_d)}

    # ---- 1. leak filter
    csv.field_size_limit(10 ** 9)
    rows = list(csv.DictReader(open(os.path.join(C5, "quora_duplicate_questions.tsv"), encoding="utf-8"), delimiter="\t"))
    forb_id = set(qt) | set(qd) | {d for qr in (qrels_t, qrels_d) for ds in qr.values() for d in ds}
    forb_tx = {norm_t(qt[q]) for q in qt} | {norm_t(qd[q]) for q in qd} | {norm_t(corpus[d]) for d in forb_id if d in corpus}
    kept, why = [], {"pairs_total": len(rows), "dropped_id": 0, "dropped_text_only": 0}
    for r in rows:
        if r["qid1"] in forb_id or r["qid2"] in forb_id:
            why["dropped_id"] += 1; continue
        if norm_t(r["question1"]) in forb_tx or norm_t(r["question2"]) in forb_tx:
            why["dropped_text_only"] += 1; continue
        kept.append(r)
    why["kept"] = len(kept); why["kept_duplicates"] = sum(r["is_duplicate"] == "1" for r in kept)
    why["kept_non_duplicates"] = len(kept) - why["kept_duplicates"]
    why["forbidden_ids"] = len(forb_id); why["forbidden_texts"] = len(forb_tx)
    tq = {}
    for r in kept:
        tq[r["qid1"]] = r["question1"]; tq[r["qid2"]] = r["question2"]
    why["C1_overlap_ids"] = len(set(tq) & forb_id); why["C1_overlap_texts"] = sum(norm_t(t) in forb_tx for t in tq.values())
    why["C1_pass"] = why["C1_overlap_ids"] == 0 and why["C1_overlap_texts"] == 0
    why["train_questions"] = len(tq)
    res["filter"] = why; log("filter", why); save()

    # ---- 2. vectors of the training questions (corpus vector when the text is identical, else encoded)
    dv = encode_cached(MINILM, texts, os.path.join(C, "quora-docs-" + MINILM.replace("/", "_") + ".npy"), 4)
    qids_tr = sorted(tq, key=int); pos = {q: i for i, q in enumerate(qids_tr)}
    f = os.path.join(C5, "train_vecs.npy")
    if not os.path.exists(f):
        X = np.zeros((len(qids_tr), dv.shape[1]), np.float32); miss = []
        for i, q in enumerate(qids_tr):
            if q in dnum and corpus[q] == tq[q]:
                X[i] = dv[dnum[q] - 1]
            else:
                miss.append(i)
        enc = encode_cached(MINILM, [tq[qids_tr[i]] for i in miss], os.path.join(C5, "train_missing.npy"), 4) if miss else None
        if miss:
            X[miss] = enc
        np.save(f, X); res["train_vectors_encoded_fresh"] = len(miss)
    X = np.load(f)

    # ---- 3. contrastive adapter
    wf = os.path.join(C5, "W.npy")
    if not os.path.exists(wf):
        torch.manual_seed(0); torch.set_num_threads(4); rng = np.random.default_rng(0)
        dup = np.array([(pos[r["qid1"]], pos[r["qid2"]]) for r in kept if r["is_duplicate"] == "1"])
        hard = {}
        for r in kept:
            if r["is_duplicate"] == "0":
                hard.setdefault(pos[r["qid1"]], pos[r["qid2"]]); hard.setdefault(pos[r["qid2"]], pos[r["qid1"]])
        Xt = torch.from_numpy(X)
        W = torch.nn.Parameter(torch.eye(X.shape[1]))
        opt = torch.optim.AdamW([W], lr=1e-3)
        losses = []
        for ep in range(3):
            perm = rng.permutation(len(dup))
            for b in range(0, len(perm), 512):
                p = dup[perm[b:b + 512]]
                a = torch.nn.functional.normalize(Xt[p[:, 0]] @ W, dim=1)
                c = torch.nn.functional.normalize(Xt[p[:, 1]] @ W, dim=1)
                hn = [hard[i] for i in p[:, 0] if i in hard]
                cand = torch.cat([c, torch.nn.functional.normalize(Xt[hn] @ W, dim=1)]) if hn else c
                lab = torch.arange(len(p))
                loss = torch.nn.functional.cross_entropy(a @ cand.T / 0.05, lab) + torch.nn.functional.cross_entropy(c @ a.T / 0.05, lab)
                opt.zero_grad(); loss.backward(); opt.step(); losses.append(float(loss))
            log("epoch", ep, "mean loss", float(np.mean(losses[-(len(perm) // 512):])))
        np.save(wf, W.detach().numpy()); res["train"] = {"pairs": len(dup), "hard_negatives": len(hard), "steps": len(losses),
                                                         "loss_first": losses[0], "loss_last_epoch_mean": float(np.mean(losses[-(len(dup) // 512):]))}
        save()
    W = np.load(wf)
    nz = lambda x: (lambda y: y / np.maximum(np.linalg.norm(y, axis=1, keepdims=True), 1e-12))(x @ W).astype(np.float32)
    dvT = np.concatenate([nz(dv[a:a + 65536]) for a in range(0, N, 65536)])
    qv = {"test": encode_cached(MINILM, splits["test"][1], os.path.join(C, "quora-test-queries-" + MINILM.replace("/", "_") + ".npy"), 4),
          "dev": encode_cached(MINILM, splits["dev"][1], os.path.join(C4, "quora-dev-queries.npy"), 4)}
    qvT = {s: nz(v) for s, v in qv.items()}

    # ---- 4. top lists: Dense (top 110) and Dense-T (top 110), both splits
    def toplist(name, Q, D):
        f = os.path.join(C5, name + ".npz")
        if not os.path.exists(f):
            I = np.zeros((len(Q), TOP + RMAX), np.int64); S = np.zeros_like(I, dtype=np.float32)
            for a in range(0, len(Q), 256):
                sc = Q[a:a + 256] @ D.T
                for k, row in enumerate(sc):
                    ix = topk_strict(row, TOP + RMAX); I[a + k] = ix; S[a + k] = row[ix]
            np.savez(f, I=I, S=S); log("toplist", name)
        z = np.load(f); return z["I"], z["S"]
    TL = {(s, sp): toplist("%s_%s" % (s, sp), (qv if s == "dense" else qvT)[sp], dv if s == "dense" else dvT)
          for s in ("dense", "denseT") for sp in splits}

    # ---- E0, Q3 (run 4 caches)
    reg = TextRegistry(doc_ids, ps, [])
    z = np.load(os.path.join(C4, "e0_claims.npz")); claims = TextClaims(N, reg.n_terms, z["doc"], z["term"], z["start"], z["end"])
    res["e0_sha256"] = claims.sha256()
    q3 = {s: np.concatenate([np.load(os.path.join(C4, "q3_%s_%05d.npy" % (s, ch))) for ch in range(0, len(splits[s][0]), 1000)]) for s in splits}

    def content_terms(q):
        out = []
        for t in dict.fromkeys(toks(q.encode())):
            v, n, _ = reg.resolve_term(t)
            if v == "PASS" and claims.df(n) <= 0.5 * N and n not in out:
                out.append(n)
        return out
    terms = {s: [content_terms(q) for q in v[1]] for s, v in splits.items()}

    def check_e0(s, i, d):
        for t in terms[s][i]:
            L = claims.docs_for(t); j = np.searchsorted(L, d + 1)
            if j < len(L) and L[j] == d + 1:
                return True
        return False

    # numeric spokes for ordering resolved sets (as run 4)
    pim = PhaseIM(dim=256, seed=0).fit(texts); pdv = pim.encode_corpus(); pim._doc_tokens = None
    iim = DenseItemIM(MINILM, r=384, cache_dir=C, threads=4).fit(texts, "quora")
    pcode = {s: pim.encode_queries(v[1]) for s, v in splits.items()}
    vcode = {"test": iim.encode_queries(splits["test"][1], "quora-test"), "dev": iim.encode_queries(splits["dev"][1], "run4/quora-dev")}

    def numeric_for(s, i, docs):
        docs = np.asarray(docs, np.int64)
        a = encoder_factor(pdv[docs] @ pcode[s][i]).astype(np.float64)
        b = np.array([encoder_factor(np.max(iim.item_vecs[iim.flat_idx[iim.offsets[d]:iim.offsets[d + 1]]] @ vcode[s][i])) for d in docs])
        return a + b

    EV = {s: pytrec_eval.RelevanceEvaluator({q: splits[s][2][q] for q in splits[s][0]}, {"ndcg_cut.10", "recall.2,10,100"}) for s in splits}

    def metrics(s, ranks, subset=None):
        qids = splits[s][0]
        run = {qids[i]: {doc_ids[j]: float(len(r) - k) for k, j in enumerate(r)} for i, r in enumerate(ranks) if len(r)}
        per = EV[s].evaluate(run); idx = range(len(qids)) if subset is None else subset
        out = {}
        for m, k in (("ndcg@10", "ndcg_cut_10"), ("recall@2", "recall_2"), ("recall@10", "recall_10"), ("recall@100", "recall_100")):
            v = [per[qids[i]][k] if qids[i] in per else 0.0 for i in idx]
            out[m] = float(np.mean(v)) if len(v) else None
        return out

    q3_rank = lambda s, i, ex=(): [int(x) for x in q3[s][i] if x >= 0 and x not in ex]
    emb_rank = lambda key, s, i, ex=(): [int(x) for x in TL[(key, s)][0][i] if x not in ex]

    def rank_with(s, i, R, fallback):
        if not R:
            return fallback(s, i)[:TOP]
        sc = numeric_for(s, i, R); o = np.lexsort((np.array(R), -sc)); head = [R[j] for j in o]
        return (head + fallback(s, i, set(head)))[:TOP]

    def door_cands(key, s, i, tau):
        I, S = TL[(key, s)][0][i][:K], TL[(key, s)][1][i][:K]
        R = []
        for d, c in zip(I, S):
            if c < tau or len(R) >= RMAX:
                break
            if check_e0(s, i, int(d)):
                R.append(int(d))
        return R

    def arm(key, s, tau, fallback):
        ranks, rv = [], []
        for i in range(len(splits[s][0])):
            R = door_cands(key, s, i, tau)
            if R:
                rv.append(i)
            ranks.append(rank_with(s, i, R, fallback))
        return ranks, rv

    # ---- 5. tau for Q4T on dev (Q6 keeps run 4's tau 0.88)
    if "tau_T" not in res:
        grid = {}
        for tau in TAUS:
            r, rv = arm("denseT", "dev", tau, q3_rank)
            grid[str(tau)] = {"ndcg@10": metrics("dev", r)["ndcg@10"], "resolved_share": len(rv) / len(r)}
            log("dev tau", tau, grid[str(tau)])
        res["dev_grid_T"] = grid; res["tau_T"] = max(TAUS, key=lambda t: (grid[str(t)]["ndcg@10"], -t))
        res["dev"] = {"Dense": metrics("dev", [emb_rank("dense", "dev", i)[:TOP] for i in range(len(splits["dev"][0]))]),
                      "Dense-T": metrics("dev", [emb_rank("denseT", "dev", i)[:TOP] for i in range(len(splits["dev"][0]))])}
        save()
    tauT = res["tau_T"]; log("tau_T", tauT)

    # ---- 6. chains: run 4 (untrained) and trained; prefix sharing on held-out test pairs; Q5T
    S6, KC = 6, 256
    cf = os.path.join(C5, "rq_chain_T.npz")
    if not os.path.exists(cf):
        rng = np.random.default_rng(0); samp = dvT[np.sort(rng.choice(N, 100000, replace=False))].copy()
        cents = []; r_ = samp.copy()
        for st in range(S6):
            cc = r_[rng.choice(len(r_), KC, replace=False)].copy()
            for it in range(10):
                a = np.argmin((cc ** 2).sum(1)[None] - 2 * r_ @ cc.T, axis=1)
                for k in range(KC):
                    mk = a == k
                    if mk.any():
                        cc[k] = r_[mk].mean(0)
            cents.append(cc); a = np.argmin((cc ** 2).sum(1)[None] - 2 * r_ @ cc.T, axis=1); r_ = r_ - cc[a]
        cents = np.stack(cents)

        def chain(x):
            codes = np.zeros((len(x), S6), np.uint8); r = x.copy()
            for st in range(S6):
                cc = cents[st]
                a = np.concatenate([np.argmin((cc ** 2).sum(1)[None] - 2 * r[b:b + 65536] @ cc.T, axis=1) for b in range(0, len(r), 65536)])
                codes[:, st] = a; r = r - cc[a]
            return codes
        np.savez(cf, cents=cents, docs=chain(dvT), test=chain(qvT["test"]))
    z = np.load(cf); cents, dcode, qcode = z["cents"], z["docs"], z["test"]
    s = "test"; NQ = len(splits[s][0])
    lf = os.path.join(C5, "rq_len_test_T.npy")
    if not os.path.exists(lf):
        recon = np.cumsum(cents[np.arange(S6)[None, :], qcode.astype(np.int64)], axis=1)
        nn = np.zeros((NQ, S6), np.int64)
        for st in range(S6):
            for a in range(0, NQ, 500):
                nn[a:a + 500, st] = np.argmax(recon[a:a + 500, st] @ dvT.T, axis=1)
            log("rq nn stage", st)
        L = np.full(NQ, S6, np.int64)
        for i in range(NQ):
            for k in range(S6 - 1):
                if nn[i, k] == nn[i, k + 1]:
                    L[i] = k + 1; break
        np.save(lf, L)
    L = np.load(lf)
    qi_ = {q: i for i, q in enumerate(splits[s][0])}
    pairs = [(qi_[q], dnum[d] - 1) for q, ds in qrels_t.items() for d in ds]
    rr = np.random.default_rng(1); rnd = [(a, int(rr.integers(N))) for a, _ in pairs]
    z4 = np.load(os.path.join(C4, "rq_chain.npz")); d4, q4c = z4["docs"], z4["test"]
    share = lambda Q, D, P, k: float(np.mean([np.array_equal(Q[a, :k], D[b, :k]) for a, b in P]))
    res["prefix_sharing"] = {"before (run 4 chain)": {"pairs": {k: share(q4c, d4, pairs, k) for k in (1, 2, 3)}, "random": {k: share(q4c, d4, rnd, k) for k in (1, 2, 3)}},
                             "after (trained chain)": {"pairs": {k: share(qcode, dcode, pairs, k) for k in (1, 2, 3)}, "random": {k: share(qcode, dcode, rnd, k) for k in (1, 2, 3)}},
                             "held_out_pairs": len(pairs)}
    res["chain_T"] = {"mean_length_test_queries": float(L.mean()), "length_counts": {int(k): int(v) for k, v in zip(*np.unique(L, return_counts=True))}}
    log("prefix", res["prefix_sharing"], res["chain_T"]); save()
    r5, rv5 = [], []
    for i in range(NQ):
        cand = np.nonzero(np.all(dcode[:, :L[i]] == qcode[i, :L[i]], axis=1))[0]
        if len(cand):
            cs = dvT[cand] @ qvT[s][i]; cand = cand[np.lexsort((cand, -cs))]
        R = []
        for d in cand:
            if check_e0(s, i, int(d)):
                R.append(int(d))
                if len(R) >= RMAX:
                    break
        if R:
            rv5.append(i)
        r5.append(rank_with(s, i, R, q3_rank))

    # ---- 7. test, once
    arms = {"Dense": [emb_rank("dense", s, i)[:TOP] for i in range(NQ)], "Dense-T": [emb_rank("denseT", s, i)[:TOP] for i in range(NQ)],
            "Q5T trained chain": r5}
    rv = {"Q5T trained chain": rv5}
    r, v = arm("denseT", s, tauT, q3_rank); arms["Q4T trained door, fallback Q3"] = r; rv["Q4T trained door, fallback Q3"] = v
    r, v = arm("dense", s, 0.88, lambda s_, i, ex=(): emb_rank("dense", s_, i, ex)); arms["Q6 door, fallback Dense"] = r; rv["Q6 door, fallback Dense"] = v
    r, v = arm("denseT", s, tauT, lambda s_, i, ex=(): emb_rank("denseT", s_, i, ex)); arms["Q6T trained door, fallback Dense-T (primary)"] = r
    rv["Q6T trained door, fallback Dense-T (primary)"] = v
    res["test"] = {}
    for a, rk in arms.items():
        row = {"all": metrics(s, rk)}
        if a in rv:
            fb = sorted(set(range(NQ)) - set(rv[a]))
            row.update({"resolved_share": len(rv[a]) / NQ, "resolved": metrics(s, rk, rv[a]), "fallback": metrics(s, rk, fb),
                        "Dense_on_resolved": metrics(s, arms["Dense"], rv[a]), "Dense_on_fallback": metrics(s, arms["Dense"], fb)})
        res["test"][a] = row; log(a, json.dumps(row["all"]))
    t = res["test"]; P = res["prefix_sharing"]
    res["bars"] = {"C1": why["C1_pass"],
                   "C2": P["after (trained chain)"]["pairs"][2] >= P["before (run 4 chain)"]["pairs"][2] + 0.05,
                   "C3": t["Q5T trained chain"]["all"]["ndcg@10"] > 0.698,
                   "C4": t["Q6 door, fallback Dense"]["all"]["ndcg@10"] >= 0.875,
                   "C5": t["Q6T trained door, fallback Dense-T (primary)"]["all"]["ndcg@10"] > 0.875}
    log("bars", res["bars"]); save(); log("done")


if __name__ == "__main__":
    main()
