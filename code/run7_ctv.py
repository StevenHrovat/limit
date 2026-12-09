"""Run 7 (docs/run7-preregistration.md): construct-then-verify asking, E0-ASK-2, on BEIR SciFact (fresh), Quora and NFCorpus.

  python code/run7_ctv.py scifact | quora | nfcorpus [--smoke]
--smoke runs on the SciFact train split only (code check; no choice is made from it). Results: results/run7-<dataset>.json."""
import argparse, json, os, platform, random, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

from dmp_layered.ask2 import Sentence, meaning, parse, render
from dmp_layered.baselines import BM25, topk_strict
from dmp_layered.data import REPO_ROOT
from run6_ask import Root, evaluate

MINILM = "sentence-transformers/all-MiniLM-L6-v2"
C = os.path.join(REPO_ROOT, "cache"); C7 = os.path.join(C, "run7"); os.makedirs(C7, exist_ok=True)
M, S6, KC = 100, 6, 256
CODE = re.compile(r"c([1-6])=(\d{1,3})")
log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)


def stopwords():
    return frozenset(l.strip() for l in open(os.path.join(REPO_ROOT, "docs", "run7-stopwords.txt")) if l.strip() and not l.startswith("#"))


def fit_chain(dv):
    """Run 4's residual quantiser procedure (code/run4_quora.py, Q5): seed 0, min(N, 100000) sample, 10 Lloyd iterations per stage."""
    N = len(dv); rng = np.random.default_rng(0)
    samp = dv[np.sort(rng.choice(N, min(N, 100000), replace=False))].copy()
    cents, res_s = [], samp.copy()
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
    return np.stack(cents)


def chain_codes(cents, x):
    codes = np.zeros((len(x), S6), np.uint8); r = np.array(x, np.float32, copy=True)
    for st in range(S6):
        cc = cents[st]
        a = np.concatenate([np.argmin((cc ** 2).sum(1)[None] - 2 * r[b:b + 65536] @ cc.T, axis=1) for b in range(0, len(r), 65536)])
        codes[:, st] = a; r = r - cc[a]
    return codes


def decode(cents, code):
    return cents[np.arange(S6), code.astype(np.int64)].sum(0)


def lut_score(cents, vec, dcode):
    L = cents @ vec                                   # [S6, KC]
    s = L[0][dcode[:, 0]].astype(np.float32)
    for st in range(1, S6):
        s += L[st][dcode[:, st]]
    return s


def prefix_len(qc, dc):
    eq = dc == qc[None]
    return np.where(eq.all(1), S6, np.argmin(eq, axis=1))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("dataset", choices=["scifact", "quora", "nfcorpus"])
    ap.add_argument("--smoke", action="store_true"); ap.add_argument("--threads", type=int, default=4); args = ap.parse_args()
    name = args.dataset
    import torch; torch.set_num_threads(args.threads)
    from dmp_layered.beir import load_beir
    from dmp_layered.e0_text import TextClaims, TextRegistry, TokenJudge, TokenProposer, build_text_e0, toks
    from dmp_layered.im import encode_cached
    other = "train" if name == "scifact" else "dev"
    main_split = other if args.smoke else "test"
    out = os.path.join(REPO_ROOT, "results", "run7-%s%s.json" % (name, "-smoke-train" if args.smoke else ""))
    res = {"python": platform.python_version(), "argv": sys.argv, "grammar": "E0-ASK-2", "M": M, "chain": [S6, KC], "split": main_split}
    save = lambda: json.dump(res, open(out, "w"), indent=1, default=str)
    SW = stopwords(); res["stopwords"] = len(SW)

    corpus, qt, qrels_t = load_beir(name, "test"); _, qo, qrels_o = load_beir(name, other)
    doc_ids = list(corpus); texts = [corpus[d] for d in doc_ids]; ps = [t.encode() for t in texts]; N = len(doc_ids)
    splits = {"test": (list(qt), [qt[q] for q in qt], qrels_t), other: (list(qo), [qo[q] for q in qo], qrels_o)}
    res["n_docs"] = N; res["n_queries"] = {s: len(v[0]) for s, v in splits.items()}; res["split_query_overlap"] = len(set(qt) & set(qo))
    del corpus
    reg = TextRegistry(doc_ids, ps, [], prefix="QUORA" if name == "quora" else name.upper())
    cf = {"quora": os.path.join(C, "run4", "e0_claims.npz"), "nfcorpus": os.path.join(C, "run6", "nfcorpus_e0_claims.npz")}.get(
        name, os.path.join(C7, "%s_e0_claims.npz" % name))
    if not os.path.exists(cf):
        c, st = build_text_e0(reg, ps, TokenProposer(reg, ps), TokenJudge(reg, ps), False)
        np.savez(cf, doc=c.doc, term=c.term, start=c.start, end=c.end); res["e0_build"] = {k: v for k, v in st.items() if k != "reasons"}
    z = np.load(cf); claims = TextClaims(N, reg.n_terms, z["doc"], z["term"], z["start"], z["end"])
    res["e0_units"] = len(claims); res["e0_sha256"] = claims.sha256()
    root = Root(N, reg.n_terms, claims.doc, claims.term); del claims, z, ps
    lab_id = reg.term_by_label
    df = lambda w: root.df(lab_id[w]) if w in lab_id else 0
    idf = lambda w: float(np.log(1.0 + (N - df(w) + 0.5) / (df(w) + 0.5)))

    def is_label(l):
        m = CODE.fullmatch(l)
        if m:
            return int(m.group(2)) < KC and str(int(m.group(2))) == m.group(2)
        return df(l) > 0
    save(); log(name, "N", N, "E0 units", res["e0_units"])

    # ---- vectors: documents, whole questions (Dense), keyword strings (encoder input)
    tag = MINILM.replace("/", "_")
    if name == "quora":
        dvf = os.path.join(C, "quora-docs-" + tag + ".npy")
        qvf = {"test": os.path.join(C, "quora-test-queries-" + tag + ".npy"), "dev": os.path.join(C, "run4", "quora-dev-queries.npy")}
    elif name == "nfcorpus":
        dvf = os.path.join(C, "run6", "nfcorpus-docs.npy"); qvf = {s: os.path.join(C, "run6", "nfcorpus-%s-queries.npy" % s) for s in splits}
    else:
        dvf = os.path.join(C7, "scifact-docs.npy"); qvf = {s: os.path.join(C7, "scifact-%s-queries.npy" % s) for s in splits}
    if not os.path.exists(dvf):
        encode_cached(MINILM, texts, dvf, args.threads)
    dv = np.load(dvf, mmap_mode="r"); assert dv.shape[0] == N
    del texts
    s = main_split
    qv = encode_cached(MINILM, splits[s][1], qvf[s], args.threads)

    def keywords(q):
        return [t for t in dict.fromkeys(toks(q.encode())) if t not in SW]
    KW = {sp: [keywords(q) for q in splits[sp][1]] for sp in splits}
    kstr = {sp: [" ".join(k) if k else q for k, q in zip(KW[sp], splits[sp][1])] for sp in splits}
    res["empty_keyword_questions"] = {sp: sum(1 for k in KW[sp] if not k) for sp in splits}
    kv = {sp: encode_cached(MINILM, kstr[sp], os.path.join(C7, "%s-%s-keywords.npy" % (name, sp)), args.threads) for sp in splits}

    # ---- the chain (auto-encoder)
    if name == "quora":
        zc = np.load(os.path.join(C, "run4", "rq_chain.npz")); cents, dcode = zc["cents"], zc["docs"]; res["chain_source"] = "cache/run4/rq_chain.npz"
    else:
        chf = os.path.join(C7, "%s_chain.npz" % name)
        if not os.path.exists(chf):
            dva = np.asarray(dv); ce = fit_chain(dva); np.savez(chf, cents=ce, docs=chain_codes(ce, dva)); del dva
        zc = np.load(chf); cents, dcode = zc["cents"], zc["docs"]; res["chain_source"] = "fitted here (run-4 procedure)"
    qcode = {sp: chain_codes(cents, kv[sp]) for sp in splits}
    log("chain ready")

    def texts_for(sp, i):
        k = KW[sp][i]; k0 = [w for w in k if df(w) > 0]; resid = tuple(w for w in k if df(w) == 0)
        codes = ["c%d=%d" % (st + 1, int(qcode[sp][i][st])) for st in range(S6)]
        return k0, [Sentence(list(k0), "?", resid), Sentence(list(k0) + codes, "?")]

    # ---- P1 over every Q? : A? text of both splits
    rng = random.Random(7)
    viol, n_txt, examples = 0, 0, []

    def check(txt):
        nonlocal viol
        src = render(txt); v, t, _ = parse(src, is_label)
        bad = v != "PASS" or render(t) != src
        if not bad:
            sh = []
            for x in txt:
                y = list(x.tree); rng.shuffle(y); sh.append(Sentence(y, x.mark, x.residue))
            v2, t2, _ = parse(render(sh), is_label)
            bad = v2 != "PASS" or meaning(t2) != meaning(t)
        viol += bad
        return src
    for sp in splits:
        for i in range(len(KW[sp])):
            n_txt += 1; src = check(texts_for(sp, i)[1])
            if sp == s and i % max(1, len(KW[sp]) // 6) == 0:
                examples.append({"q": splits[sp][1][i], "text": src})
    res["P1_texts"] = {"texts": n_txt, "violations": viol}; res["examples"] = examples; save(); log("P1 texts", res["P1_texts"])

    # ---- baselines on the main split
    qids, qtexts, qr = splits[s]
    EV = lambda ranks, subset=None: evaluate(qids, qr, doc_ids, ranks, subset)
    dense_f = {"quora": os.path.join(C, "run5", "dense_%s.npz" % s), "nfcorpus": os.path.join(C, "run6", "nfcorpus_dense_%s.npz" % s)}.get(
        name, os.path.join(C7, "%s_dense_%s.npz" % (name, s)))

    def dense_top(Q):
        I = np.zeros((len(Q), M + 10), np.int64); Sc = np.zeros(I.shape, np.float32)
        for a in range(0, len(Q), 256):
            sc = np.zeros((min(256, len(Q) - a), N), np.float32)
            for b in range(0, N, 100000):
                sc[:, b:b + 100000] = Q[a:a + 256] @ np.asarray(dv[b:b + 100000]).T
            for k, row in enumerate(sc):
                ix = topk_strict(row, I.shape[1]); I[a + k] = ix; Sc[a + k] = row[ix]
        return I, Sc
    if not os.path.exists(dense_f):
        I, Sc = dense_top(qv); np.savez(dense_f, I=I, S=Sc)
    dz = np.load(dense_f); dI, dS = dz["I"], dz["S"]
    res["Dense"] = EV([list(r[:M]) for r in dI])
    if name == "scifact":
        bm = BM25().fit([load_beir(name, "test")[0][d] for d in doc_ids]); res["BM25"] = EV(bm.search(qtexts, M)[0]); del bm
    else:
        r6 = json.load(open(os.path.join(REPO_ROOT, "results", "run6-%s.json" % name)))
        res["BM25"] = r6["BM25"]["test"] if not args.smoke else None
        res["run6"] = r6["Ask"]["all"]
    log("Dense", res["Dense"]["ndcg@10"], "BM25", res["BM25"] and res["BM25"]["ndcg@10"]); save()

    # ---- run 7 and the diagnostic arms
    arms = {k: [] for k in ("CTV", "chain_only", "adc_only", "labels_only", "dense_candidates")}
    viol_o, n_o, verified_any, lat = 0, 0, 0, []
    P_top1 = []
    for i in range(len(qids)):
        t1 = time.perf_counter()
        k0, txt = texts_for(s, i)
        src = render(txt); v, t, _ = parse(src, is_label)
        A = t[1]; qc = qcode[s][i]
        rq = decode(cents, qc)
        sc = lut_score(cents, rq, dcode)
        cand = topk_strict(sc, M)
        P = prefix_len(qc, dcode[cand]); csc = sc[cand]
        V = np.zeros(len(cand))
        for w in k0:
            V += idf(w) * np.isin(cand, root.docs(lab_id[w]), assume_unique=True)
        o = np.lexsort((cand, -csc, -P, -V)); rank = cand[o]
        lat.append(time.perf_counter() - t1)
        arms["CTV"].append([int(x) for x in rank])
        P_top1.append(int(P[o[0]])); verified_any += bool(V.max() > 0)
        # stated overlap sentences of the top 10
        for j in o[:10]:
            d = int(cand[j]); labs = [w for w in k0 if root.has(d, lab_id[w])] + ["c%d=%d" % (st + 1, int(qc[st])) for st in range(int(P[j]))]
            ss = Sentence(labs, "!"); n_o += 1
            src2 = render([ss]); v2, t2, _ = parse(src2, is_label)
            viol_o += v2 != "PASS" or render(t2) != src2 or not set(labs) <= set(A.labels())
        arms["chain_only"].append([int(x) for x in cand])
        arms["adc_only"].append([int(x) for x in topk_strict(lut_score(cents, kv[s][i], dcode), M)])
        o3 = np.lexsort((cand, -csc, -V)); arms["labels_only"].append([int(x) for x in cand[o3]])
        dc = dI[i][:M]; Vd = np.zeros(len(dc))
        for w in k0:
            Vd += idf(w) * np.isin(dc, root.docs(lab_id[w]), assume_unique=True)
        o4 = np.lexsort((dc, -dS[i][:M], -prefix_len(qc, dcode[dc]), -Vd)); arms["dense_candidates"].append([int(x) for x in dc[o4]])
    res["P1_overlap_sentences"] = {"sentences": n_o, "violations": viol_o}
    res["P1"] = {"violations": res["P1_texts"]["violations"] + viol_o, "texts": n_txt, "overlap_sentences": n_o}
    for k, r in arms.items():
        res[k] = EV(r)
    res["dense_K"] = EV([list(r[:M]) for r in dense_top(kv[s])[0]])
    res["verified_overlap_nonempty_share"] = verified_any / len(qids)
    res["top1_shared_stages_counts"] = {int(a): int(b) for a, b in zip(*np.unique(P_top1, return_counts=True))}
    lat.sort()
    res["latency_ms"] = {"median": 1000 * lat[len(lat) // 2], "p95": 1000 * lat[int(0.95 * len(lat))], "n": len(lat),
                         "includes": "render + parse + chain decode + chain match over all docs + top-M + verify + rank; keyword extraction and "
                                     "chain encode are in the next field; MiniLM encoding excluded"}
    # keyword extraction + chain encode, and MiniLM batch-1 encoding of the keyword string
    from dmp_layered.im import _st_model
    model = _st_model(MINILM, args.threads); te, tk = [], []
    nl = min(len(qids), 1000)
    for i in range(nl):
        t1 = time.perf_counter(); k = keywords(qtexts[i]); chain_codes(cents, kv[s][i:i + 1]); tk.append(time.perf_counter() - t1)
        t1 = time.perf_counter(); model.encode([kstr[s][i]], normalize_embeddings=True, show_progress_bar=False); te.append(time.perf_counter() - t1)
    pc = lambda x: {"median_ms": 1000 * sorted(x)[len(x) // 2], "p95_ms": 1000 * sorted(x)[int(0.95 * len(x))], "n": len(x)}
    res["latency_keywords_chain_encode"] = pc(tk); res["latency_minilm_encode_batch1"] = pc(te)
    res["bars"] = {"P1": res["P1"]["violations"] == 0, "no_harm_vs_BM25": bool(res["BM25"]) and res["CTV"]["ndcg@10"] >= res["BM25"]["ndcg@10"],
                   "win_vs_Dense": res["CTV"]["ndcg@10"] > res["Dense"]["ndcg@10"]}
    save(); log(json.dumps({k: res[k] for k in ("P1", "CTV", "Dense", "BM25", "bars", "latency_ms")}, default=str))


if __name__ == "__main__":
    main()
