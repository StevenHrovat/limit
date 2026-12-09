"""Run 4 Part B (docs/run4-preregistration.md + amendment 1): the encoder at the GG door on BEIR Quora, plus the grammar check G1
and the residual chain arm Q5. Resumable: every long stage writes cache/run4/<name> and is skipped when that file exists."""
import argparse, json, os, platform, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pytrec_eval

from dmp_layered.baselines import topk_strict
from dmp_layered.beir import load_beir
from dmp_layered.data import REPO_ROOT
from dmp_layered.e0_text import (TextClaims, TextRegistry, TokenJudge, TokenProposer, build_text_e0, parse_question,
                                 render_question, toks)
from dmp_layered.im import DenseItemIM, PhaseIM, encode_cached
from dmp_layered.vetm import encoder_factor

MINILM = "sentence-transformers/all-MiniLM-L6-v2"
C = os.path.join(REPO_ROOT, "cache"); C4 = os.path.join(C, "run4"); os.makedirs(C4, exist_ok=True)
TOP, RMAX, W = 100, 10, 3.0
TAUS = [round(0.60 + 0.02 * i, 2) for i in range(20)]
log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default=os.path.join(REPO_ROOT, "results", "run4-quora.json"))
    ap.add_argument("--threads", type=int, default=4); args = ap.parse_args()
    res = json.load(open(args.out)) if os.path.exists(args.out) else {}
    res.update({"python": platform.python_version(), "argv": sys.argv})
    save = lambda: json.dump(res, open(args.out, "w"), indent=1, default=str)
    corpus, qt, qrels_t = load_beir("quora", "test"); _, qd, qrels_d = load_beir("quora", "dev")
    doc_ids = list(corpus); texts = [corpus[d] for d in doc_ids]; ps = [t.encode() for t in texts]; N = len(doc_ids)
    splits = {"test": (list(qt), [qt[q] for q in qt], qrels_t), "dev": (list(qd), [qd[q] for q in qd], qrels_d)}
    dnum = {d: i + 1 for i, d in enumerate(doc_ids)}
    res["n_queries"] = {s: len(v[0]) for s, v in splits.items()}
    res["dev_test_query_overlap"] = len(set(qt) & set(qd))

    # ---- registry + E0 (cached)
    reg = TextRegistry(doc_ids, ps, [])
    cf = os.path.join(C4, "e0_claims.npz")
    if not os.path.exists(cf):
        c, st = build_text_e0(reg, ps, TokenProposer(reg, ps), TokenJudge(reg, ps), False)
        np.savez(cf, doc=c.doc, term=c.term, start=c.start, end=c.end); res["e0_build"] = {k: v for k, v in st.items() if k != "reasons"}
    z = np.load(cf); claims = TextClaims(N, reg.n_terms, z["doc"], z["term"], z["start"], z["end"])
    res["registry"] = reg.stats(); res["e0_sha256"] = claims.sha256(); save()

    def content_terms(q):
        out = []
        for t in dict.fromkeys(toks(q.encode())):
            v, n, _ = reg.resolve_term(t)
            if v == "PASS" and claims.df(n) <= 0.5 * N and n not in out:
                out.append(n)
        return out

    terms = {s: [content_terms(q) for q in v[1]] for s, v in splits.items()}

    # ---- G1: grammar E0-TEXT-2 round trip in Python and Rust
    viol = 0; lines = []; sents = []
    for s in ("test", "dev"):
        for t in terms[s]:
            lines.append(" ".join(map(str, t)))
            sents.append(render_question(reg, t) if t else "")
            if t and parse_question(reg, sents[-1]) != t:
                viol += 1
    open(os.path.join(C4, "labels.txt"), "w").write("\n".join(reg.term_labels) + "\n")
    open(os.path.join(C4, "lists.txt"), "w").write("\n".join(lines) + "\n")
    open(os.path.join(C4, "py_sentences.txt"), "w").write("\n".join(sents) + "\n")
    rs = json.loads(subprocess.run([os.path.join(REPO_ROOT, "rust/vii/target/release/vii"), "grammar", os.path.join(C4, "labels.txt"),
                                    os.path.join(C4, "lists.txt"), os.path.join(C4, "py_sentences.txt")], capture_output=True, text=True, check=True).stdout)
    res["G1"] = {"python_roundtrip_violations": viol, "term_lists_nonempty": sum(1 for l in lines if l), **rs,
                 "lists_containing_and": sum("and" in [reg.term_labels[x - 1] for x in t] for s in terms for t in terms[s])}
    res["G1"]["pass"] = viol == 0 and rs["rust_roundtrip_violations"] == 0 and rs["rust_render_equals_python"] == rs["term_lists"]
    log("G1", res["G1"]); save()

    # ---- embeddings: docs (door index = Dense vectors), queries
    dv = encode_cached(MINILM, texts, os.path.join(C, "quora-docs-" + MINILM.replace("/", "_") + ".npy"), args.threads)
    qv = {"test": encode_cached(MINILM, splits["test"][1], os.path.join(C, "quora-test-queries-" + MINILM.replace("/", "_") + ".npy"), args.threads),
          "dev": encode_cached(MINILM, splits["dev"][1], os.path.join(C4, "quora-dev-queries.npy"), args.threads)}

    # ---- door: top-K by cosine (float32) and int8 fast path
    K = 50
    for s in splits:
        f = os.path.join(C4, "door_%s.npz" % s)
        if os.path.exists(f):
            continue
        I = np.zeros((len(qv[s]), K), np.int64); S = np.zeros((len(qv[s]), K), np.float32)
        for a in range(0, len(qv[s]), 256):
            sc = qv[s][a:a + 256] @ dv.T
            for k, row in enumerate(sc):
                ix = topk_strict(row, K); I[a + k] = ix; S[a + k] = row[ix]
        np.savez(f, I=I, S=S); log("door", s)
    door = {s: dict(np.load(os.path.join(C4, "door_%s.npz" % s))) for s in splits}

    # ---- numeric hub (Q3) top lists, chunked
    need = [s for s in splits for ch in range(0, len(qv[s]), 1000) if not os.path.exists(os.path.join(C4, "q3_%s_%05d.npy" % (s, ch)))]
    pim = PhaseIM(dim=256, seed=0).fit(texts); pdv = pim.encode_corpus(); pim._doc_tokens = None
    iim = DenseItemIM(MINILM, r=384, cache_dir=C, threads=args.threads).fit(texts, "quora")
    starts, flat = iim.offsets[:-1], iim.flat_idx
    pcode = {s: pim.encode_queries(v[1]) for s, v in splits.items()}
    vcode = {"test": iim.encode_queries(splits["test"][1], "quora-test"), "dev": iim.encode_queries(splits["dev"][1], "run4/quora-dev")}

    def numeric_full(s, i):
        a = encoder_factor(pdv @ pcode[s][i]).astype(np.float64)
        b = encoder_factor(np.maximum.reduceat((iim.item_vecs @ vcode[s][i])[flat], starts)).astype(np.float64)
        return a + b

    def numeric_for(s, i, docs):
        docs = np.asarray(docs, np.int64)
        a = encoder_factor(pdv[docs] @ pcode[s][i]).astype(np.float64)
        b = np.array([encoder_factor(np.max(iim.item_vecs[flat[starts[d]:(iim.offsets[d + 1])]] @ vcode[s][i])) for d in docs])
        return a + b

    for s in splits:
        n = len(qv[s])
        for ch in range(0, n, 1000):
            f = os.path.join(C4, "q3_%s_%05d.npy" % (s, ch))
            if os.path.exists(f):
                continue
            T = np.zeros((min(1000, n - ch), TOP + RMAX), np.int64)
            for k in range(T.shape[0]):
                sc = numeric_full(s, ch + k); ix = topk_strict(sc, TOP + RMAX)
                ix[sc[ix] <= 0] = -1; T[k] = ix
            np.save(f, T); log("q3", s, ch)
    q3 = {s: np.concatenate([np.load(os.path.join(C4, "q3_%s_%05d.npy" % (s, ch))) for ch in range(0, len(qv[s]), 1000)]) for s in splits}

    # ---- metrics
    def evaluator(s):
        qids, _, qr = splits[s]
        return pytrec_eval.RelevanceEvaluator({q: qr[q] for q in qids}, {"ndcg_cut.10", "recall.2,10,100"})
    EV = {s: evaluator(s) for s in splits}

    def metrics(s, ranks, subset=None):
        qids = splits[s][0]
        run = {qids[i]: {doc_ids[j]: float(len(r) - k) for k, j in enumerate(r)} for i, r in enumerate(ranks) if len(r)}
        per = EV[s].evaluate(run)
        idx = range(len(qids)) if subset is None else subset
        out = {}
        for m, k in (("ndcg@10", "ndcg_cut_10"), ("recall@2", "recall_2"), ("recall@10", "recall_10"), ("recall@100", "recall_100")):
            v = [per[qids[i]][k] if qids[i] in per else 0.0 for i in idx]
            out[m] = float(np.mean(v)) if len(v) else None
        return out

    def q3_rank(s, i, excl=()):
        r = [int(x) for x in q3[s][i] if x >= 0 and x not in excl]
        return r

    def check_e0(s, i, d):
        return any(np.searchsorted(claims.docs_for(t), d + 1) < claims.df(t) and claims.docs_for(t)[np.searchsorted(claims.docs_for(t), d + 1)] == d + 1
                   for t in terms[s][i])

    def resolve_door(s, i, tau, I=None, S=None):
        I = door[s]["I"][i] if I is None else I; S = door[s]["S"][i] if S is None else S
        R, cs = [], []
        for d, c in zip(I, S):
            if c < tau or len(R) >= RMAX:
                break
            if check_e0(s, i, int(d)):
                R.append(int(d)); cs.append(float(c))
        return R, cs

    def rank_with(s, i, R, order_by=None):
        if not R:
            return q3_rank(s, i)[:TOP]
        if order_by is None:
            sc = numeric_for(s, i, R)
            o = np.lexsort((np.array(R), -sc))
        else:
            o = np.lexsort((np.array(R), -np.array(order_by)))
        head = [R[j] for j in o]
        return (head + q3_rank(s, i, set(head)))[:TOP]

    # cache the E0-checked door candidates per query at the lowest tau, so every tau reuses them
    cand = {}
    for s in splits:
        cand[s] = [resolve_door(s, i, TAUS[0]) for i in range(len(qv[s]))]

    def arm_q4(s, tau, cosine_order=False):
        ranks, resolved = [], []
        for i in range(len(qv[s])):
            R = [d for d, c in zip(*cand[s][i]) if c >= tau]
            cs = [c for c in cand[s][i][1] if c >= tau]
            if R:
                resolved.append(i)
            ranks.append(rank_with(s, i, R, cs if cosine_order else None))
        return ranks, resolved

    # ---- tau on dev
    if "tau" not in res:
        grid = {}
        for tau in TAUS:
            r, rv = arm_q4("dev", tau); grid[str(tau)] = {"ndcg@10": metrics("dev", r)["ndcg@10"], "resolved_share": len(rv) / len(r)}
            log("dev tau", tau, grid[str(tau)])
        res["dev_grid"] = grid
        res["dev_Q3"] = metrics("dev", [q3_rank("dev", i)[:TOP] for i in range(len(qv["dev"]))])
        res["tau"] = max(TAUS, key=lambda t: (grid[str(t)]["ndcg@10"], -t))
        save()
    tau = res["tau"]; log("tau", tau)

    # ---- test, once
    s = "test"; NQ = len(qv[s])
    r3 = [q3_rank(s, i)[:TOP] for i in range(NQ)]
    rd = [[int(x) for x in door[s]["I"][i]] for i in range(NQ)]   # Dense = door order, top 50 (nDCG@10 exact; recall@100 not)
    r4, rv4 = arm_q4(s, tau); r4c, _ = arm_q4(s, tau, cosine_order=True)
    fb = sorted(set(range(NQ)) - set(rv4))
    arms = {"Q3 numeric hub": r3, "Q4 door encoder (primary)": r4, "Q4c door, cosine order": r4c, "Dense top-50 (check)": rd}
    res["test"] = {a: {"all": metrics(s, r), "resolved": metrics(s, r, rv4), "fallback": metrics(s, r, fb)} for a, r in arms.items()}
    res["test_resolved_share"] = len(rv4) / NQ
    log("test", json.dumps({a: v["all"]["ndcg@10"] for a, v in res["test"].items()}), "resolved", len(rv4) / NQ); save()

    # ---- int8 fast path: agreement and latency
    scale = np.abs(dv).max(axis=1, keepdims=True) / 127.0
    d8 = np.round(dv / scale).astype(np.int8)
    agree = 0; n8 = 1000
    for i in range(n8):
        sc = (d8.astype(np.float32) @ qv[s][i]) * scale[:, 0] if i == 0 else None
        break
    t8 = []; tf = []; agr = 0
    D8f = None
    for i in range(n8):
        t = time.perf_counter(); scf = dv @ qv[s][i]; ix = topk_strict(scf, K); tf.append(time.perf_counter() - t)
        t = time.perf_counter(); sc8 = np.zeros(N, np.float32)
        for a in range(0, N, 65536):
            sc8[a:a + 65536] = (d8[a:a + 65536].astype(np.float32) @ qv[s][i]) * scale[a:a + 65536, 0]
        ix8 = topk_strict(sc8, K); t8.append(time.perf_counter() - t)
        R1 = resolve_door(s, i, tau)[0]; R2 = resolve_door(s, i, tau, ix8, sc8[ix8])[0]
        agr += R1 == R2
    from dmp_layered.im import _st_model
    m = _st_model(MINILM, args.threads); te = []
    for q in splits[s][1][:n8]:
        t = time.perf_counter(); m.encode([q], normalize_embeddings=True, show_progress_bar=False); te.append(time.perf_counter() - t)
    pc = lambda v: {"median_ms": 1000 * float(np.median(v)), "p95_ms": 1000 * float(np.percentile(v, 95))}
    res["latency"] = {"queries": n8, "minilm_encode_batch1": pc(te), "door_search_float32": pc(tf), "door_search_int8": pc(t8),
                      "int8_same_R_share": agr / n8, "index_bytes_float32": int(dv.nbytes), "index_bytes_int8": int(d8.nbytes + scale.nbytes)}
    log("latency", res["latency"]); save(); del d8

    # ---- Q5: residual chain (unsupervised, corpus only)
    S6, KC = 6, 256
    cf = os.path.join(C4, "rq_chain.npz")
    if not os.path.exists(cf):
        rng = np.random.default_rng(0); samp = dv[np.sort(rng.choice(N, 100000, replace=False))].copy()
        cents = []
        res_s = samp.copy()
        for st in range(S6):
            cc = res_s[rng.choice(len(res_s), KC, replace=False)].copy()
            for it in range(10):
                a = np.argmin(((res_s ** 2).sum(1)[:, None] - 2 * res_s @ cc.T + (cc ** 2).sum(1)[None]), axis=1)
                for k in range(KC):
                    mk = a == k
                    if mk.any():
                        cc[k] = res_s[mk].mean(0)
            cents.append(cc); a = np.argmin(((res_s ** 2).sum(1)[:, None] - 2 * res_s @ cc.T + (cc ** 2).sum(1)[None]), axis=1)
            res_s = res_s - cc[a]
        cents = np.stack(cents)

        def chain(x):
            codes = np.zeros((len(x), S6), np.uint8); r = x.copy()
            for st in range(S6):
                cc = cents[st]
                a = np.concatenate([np.argmin((cc ** 2).sum(1)[None] - 2 * r[b:b + 65536] @ cc.T, axis=1) for b in range(0, len(r), 65536)])
                codes[:, st] = a; r = r - cc[a]
            return codes
        np.savez(cf, cents=cents, docs=chain(dv), test=chain(qv["test"]))
    z = np.load(cf); cents, dcode, qcode = z["cents"], z["docs"], z["test"]
    # adaptive length: first k with nn(recon_k) == nn(recon_{k+1}); exact nearest document over the corpus
    lf = os.path.join(C4, "rq_len_test.npy")
    if not os.path.exists(lf):
        recon = np.cumsum(cents[np.arange(S6)[None, :], qcode.astype(np.int64)], axis=1)   # [NQ, S6, d]
        nn = np.zeros((NQ, S6), np.int64)
        for st in range(S6):
            for a in range(0, NQ, 500):
                nn[a:a + 500, st] = np.argmax(recon[a:a + 500, st] @ dv.T, axis=1)
            log("rq nn stage", st)
        L = np.full(NQ, S6, np.int64)
        for i in range(NQ):
            for k in range(S6 - 1):
                if nn[i, k] == nn[i, k + 1]:
                    L[i] = k + 1; break
        np.save(lf, L)
    L = np.load(lf)
    r5, rv5 = [], []
    for i in range(NQ):
        mk = np.all(dcode[:, :L[i]] == qcode[i, :L[i]], axis=1)
        cand5 = np.nonzero(mk)[0]
        if len(cand5):
            cs = dv[cand5] @ qv[s][i]; o = np.lexsort((cand5, -cs)); cand5 = cand5[o]
        R = [int(d) for d in cand5 if check_e0(s, i, int(d))][:RMAX]
        if R:
            rv5.append(i)
        r5.append(rank_with(s, i, R))
    qd_ = {q: i for i, q in enumerate(splits[s][0])}
    pairs = [(qd_[q], dnum[d] - 1) for q, ds in qrels_t.items() for d in ds]
    rng = np.random.default_rng(1); rnd = [(a, int(rng.integers(N))) for a, _ in pairs]
    share = lambda P, k: float(np.mean([np.array_equal(qcode[a, :k], dcode[b, :k]) for a, b in P]))
    res["Q5"] = {"mean_chain_length_test_queries": float(L.mean()), "chain_length_counts": {int(k): int(v) for k, v in zip(*np.unique(L, return_counts=True))},
                 "prefix_share_pairs": {k: share(pairs, k) for k in (1, 2, 3)}, "prefix_share_random": {k: share(rnd, k) for k in (1, 2, 3)},
                 "resolved_share": len(rv5) / NQ, "test": {"all": metrics(s, r5), "resolved": metrics(s, r5, rv5)},
                 "Q3_on_Q5_resolved": metrics(s, r3, rv5), "held_out_pairs": len(pairs)}
    log("Q5", json.dumps(res["Q5"])); save(); log("done")


if __name__ == "__main__":
    main()
