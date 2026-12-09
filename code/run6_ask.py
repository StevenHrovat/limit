"""Run 6 (docs/run6-preregistration.md): the asking mechanism E0-ASK-1 on LIMIT, BEIR Quora and BEIR NFCorpus.

  python code/run6_ask.py limit | quora | nfcorpus
Resumable: long stages cache under cache/run6/; results/run6-<dataset>.json is rewritten after every stage."""
import argparse, json, os, platform, statistics, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pytrec_eval

from dmp_layered.ask import Ask, parse, render
from dmp_layered.baselines import BM25, topk_strict
from dmp_layered.data import REPO_ROOT

MINILM = "sentence-transformers/all-MiniLM-L6-v2"
C = os.path.join(REPO_ROOT, "cache"); C6 = os.path.join(C, "run6"); os.makedirs(C6, exist_ok=True)
TOP = 100
TAUS = [round(0.30 + 0.02 * i, 2) for i in range(35)]
log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)


class Root:
    """E0 as label -> sorted 0-based documents, and document -> labels (for the tie-break)."""

    def __init__(self, n_docs, n_labels, doc1, lab):
        assert np.min(doc1) >= 1, "registry document numbers are 1-based"
        doc = np.asarray(doc1, np.int64) - 1; lab = np.asarray(lab, np.int64)
        key = np.unique(doc * (n_labels + 1) + lab)
        doc, lab = key // (n_labels + 1), key % (n_labels + 1)
        o = np.lexsort((doc, lab))
        self.by_lab = doc[o].astype(np.int32)
        self.lptr = np.concatenate([[0], np.cumsum(np.bincount(lab, minlength=n_labels + 1))])
        self.by_doc = lab.astype(np.int32)           # key is sorted by doc already
        self.dptr = np.concatenate([[0], np.cumsum(np.bincount(doc, minlength=n_docs))])
        self.n_docs, self.n_labels = n_docs, n_labels

    def docs(self, l): return self.by_lab[self.lptr[l]:self.lptr[l + 1]]
    def df(self, l): return int(self.lptr[l + 1] - self.lptr[l])
    def has(self, d, l):
        x = self.docs(l); j = np.searchsorted(x, d); return j < len(x) and x[j] == d


def execute(a: Ask, root: Root, lab_id, fuzzy, fallback):
    """Exact first: H = docs holding every hard label; ordered by posed labels satisfied, then the fuzzy score; then the fallback.
    Returns (ranking, H, posed counts) or (fallback, None, None) when OPEN."""
    if not a.hard:
        return list(fallback)[:TOP], None, None
    H = root.docs(lab_id[a.hard[0]])
    for h in a.hard[1:]:
        H = np.intersect1d(H, root.docs(lab_id[h]), assume_unique=True)
        if not len(H):
            break
    if not len(H):
        return list(fallback)[:TOP], None, None
    soft = np.zeros(len(H), np.int32)
    for s in a.soft:
        soft += np.isin(H, root.docs(lab_id[s]), assume_unique=True)
    f = fuzzy(H)
    o = np.lexsort((H, -f, -soft))
    head = [int(x) for x in H[o[:TOP]]]
    hs = set(head)
    return (head + [int(x) for x in fallback if int(x) not in hs])[:TOP], H[o], soft[o]


def tie_stats(H, soft, root: Root, exclude, gold=None):
    """Tie = top group of H with equal posed count, more than one document. Best split = label (not asked) closest to half."""
    if H is None:
        return None
    m = int(np.sum(soft == soft[0])); G = H[:m]
    if m < 2:
        return {"tie": False}
    st = root.dptr[G]; ln = root.dptr[G + 1] - st
    labs = root.by_doc[np.arange(ln.sum()) - np.repeat(np.cumsum(ln) - ln, ln) + np.repeat(st, ln)]
    cnt = np.bincount(labs, minlength=root.n_labels + 1); cnt[list(exclude)] = 0; cnt[0] = 0
    best = int(np.argmin(np.where(cnt > 0, np.abs(cnt - m / 2.0), np.inf)))
    k = int(cnt[best])
    out = {"tie": True, "m": m, "k": k, "one_attr_resolves": max(k, m - k) <= 1, "splits": 0 < k < m, "best": best, "G": G}
    return out


def oracle_rank(rank, ts, root, gold_set):
    """Labelled ORACLE: the best-split question is answered from the gold (does the first relevant tied document hold it?)."""
    if not ts or not ts["tie"] or not ts["splits"]:
        return rank, None
    G = ts["G"]; g = next((int(d) for d in G if int(d) in gold_set), None)
    if g is None:
        return rank, None
    hv = np.isin(G, root.docs(ts["best"]), assume_unique=True)
    keep = [int(d) for d in G[hv == root.has(g, ts["best"])]]
    ks = set(keep)
    return (keep + [x for x in rank if x not in ks])[:TOP], len(keep) == 1


def evaluate(qids, qrels, doc_ids, ranks, subset=None):
    ev = pytrec_eval.RelevanceEvaluator({q: qrels[q] for q in qids}, {"ndcg_cut.10", "recall.2,10,100"})
    run = {qids[i]: {doc_ids[j]: float(len(r) - k) for k, j in enumerate(r)} for i, r in enumerate(ranks) if len(r)}
    per = ev.evaluate(run)
    idx = range(len(qids)) if subset is None else subset
    out = {}
    for m, k in (("ndcg@10", "ndcg_cut_10"), ("recall@2", "recall_2"), ("recall@10", "recall_10"), ("recall@100", "recall_100")):
        v = [per[qids[i]][k] if qids[i] in per else 0.0 for i in idx]
        out[m] = float(np.mean(v)) if len(v) else None
    out["n"] = len(idx)
    return out


def summarise_ties(T, gold_hits=None):
    t = [x for x in T if x is not None]
    ties = [x for x in t if x["tie"]]
    return {"queries_with_exact_set": len(t), "ties": len(ties), "tie_rate": len(ties) / max(1, len(t)),
            "mean_group": float(np.mean([x["m"] for x in ties])) if ties else None,
            "median_group": float(np.median([x["m"] for x in ties])) if ties else None,
            "best_attr_splits_group": sum(x["splits"] for x in ties),
            "one_extra_attr_resolves": sum(x["one_attr_resolves"] for x in ties),
            "one_extra_attr_resolves_share": sum(x["one_attr_resolves"] for x in ties) / max(1, len(ties)),
            "mean_larger_side_share": float(np.mean([max(x["k"], x["m"] - x["k"]) / x["m"] for x in ties])) if ties else None}


# ------------------------------------------------------------------------------------------------ text benchmarks
def text_bench(name, args):
    from dmp_layered.beir import load_beir
    from dmp_layered.e0_text import TextClaims, TextRegistry, TokenJudge, TokenProposer, build_text_e0, toks
    from dmp_layered.im import encode_cached
    out = os.path.join(REPO_ROOT, "results", "run6-%s%s.json" % (name, "-posthoc-posed-off" if args.posed_off else ""))
    res = json.load(open(out)) if os.path.exists(out) else {}
    if args.posed_off:   # POST-HOC diagnostic (after the test run): posed labels do not reorder H; tau re-chosen on dev
        res["label"] = "POST-HOC diagnostic, not pre-registered: posed (soft) labels ignored inside the exact set"; res["BM25"] = "see run6-%s.json" % name
    res.update({"python": platform.python_version(), "argv": sys.argv, "grammar": "E0-ASK-1"})
    save = lambda: json.dump(res, open(out, "w"), indent=1, default=str)
    corpus, qt, qrels_t = load_beir(name, "test"); _, qd, qrels_d = load_beir(name, "dev")
    doc_ids = list(corpus); texts = [corpus[d] for d in doc_ids]; ps = [t.encode() for t in texts]; N = len(doc_ids)
    splits = {"test": (list(qt), [qt[q] for q in qt], qrels_t), "dev": (list(qd), [qd[q] for q in qd], qrels_d)}
    res["n_docs"] = N; res["n_queries"] = {s: len(v[0]) for s, v in splits.items()}
    res["dev_test_query_overlap"] = len(set(qt) & set(qd))
    reg = TextRegistry(doc_ids, ps, [], prefix="QUORA" if name == "quora" else name.upper())
    cf = os.path.join(C, "run4", "e0_claims.npz") if name == "quora" else os.path.join(C6, "%s_e0_claims.npz" % name)
    if not os.path.exists(cf):
        c, st = build_text_e0(reg, ps, TokenProposer(reg, ps), TokenJudge(reg, ps), False)
        np.savez(cf, doc=c.doc, term=c.term, start=c.start, end=c.end); res["e0_build"] = {k: v for k, v in st.items() if k != "reasons"}
    z = np.load(cf); claims = TextClaims(N, reg.n_terms, z["doc"], z["term"], z["start"], z["end"])
    res["e0_units"] = len(claims); res["e0_sha256"] = claims.sha256(); res["registry"] = reg.stats()
    root = Root(N, reg.n_terms, claims.doc, claims.term)
    lab_id = reg.term_by_label
    is_label = lambda l: l in lab_id and root.df(lab_id[l]) > 0
    save(); log(name, "N", N, "E0 units", len(claims))

    # embeddings (Dense = the door's index)
    if name == "quora":
        dv = encode_cached(MINILM, texts, os.path.join(C, "quora-docs-" + MINILM.replace("/", "_") + ".npy"), args.threads)
        qv = {"test": encode_cached(MINILM, splits["test"][1], os.path.join(C, "quora-test-queries-" + MINILM.replace("/", "_") + ".npy"), args.threads),
              "dev": encode_cached(MINILM, splits["dev"][1], os.path.join(C, "run4", "quora-dev-queries.npy"), args.threads)}
    else:
        dv = encode_cached(MINILM, texts, os.path.join(C6, "%s-docs.npy" % name), args.threads)
        qv = {s: encode_cached(MINILM, splits[s][1], os.path.join(C6, "%s-%s-queries.npy" % (name, s)), args.threads) for s in splits}
    # Dense top lists (fallback) and the door's top-1
    dense = {}
    for s in splits:
        f = os.path.join(C6, "%s_dense_%s.npz" % (name, s))
        if name == "quora":
            f = os.path.join(C, "run5", "dense_%s.npz" % s)    # run 5's Dense top-110 lists (same vectors)
        if not os.path.exists(f):
            I = np.zeros((len(qv[s]), TOP + 10), np.int64); S = np.zeros(I.shape, np.float32)
            for a in range(0, len(qv[s]), 256):
                sc = qv[s][a:a + 256] @ dv.T
                for k, row in enumerate(sc):
                    ix = topk_strict(row, I.shape[1]); I[a + k] = ix; S[a + k] = row[ix]
            np.savez(f, I=I, S=S); log("dense", s)
        dense[s] = dict(np.load(f))
    EV = lambda s, ranks, subset=None: evaluate(splits[s][0], splits[s][2], doc_ids, ranks, subset)
    for s in splits:
        res.setdefault("Dense", {})[s] = EV(s, [list(r) for r in dense[s]["I"]])
    if "BM25" not in res:
        bm = BM25().fit(texts)
        res["BM25"] = {s: EV(s, bm.search(splits[s][1], TOP)[0]) for s in splits}
    log("Dense", res["Dense"]["test"]["ndcg@10"], "BM25", res["BM25"]["test"]["ndcg@10"]); save()

    # ---- rewrite every question once (tau-free part): named words, residue, door top-1 and its verified named words
    def named_and_residue(q):
        named, residue = [], []
        for t in dict.fromkeys(toks(q.encode())):
            n = lab_id.get(t)
            if n is not None and 0 < root.df(n) <= 0.5 * N:
                named.append(t)
            else:
                residue.append(t)
        return named, residue

    rw = {}
    for s in splits:
        rw[s] = []
        for i, q in enumerate(splits[s][1]):
            named, residue = named_and_residue(q)
            d1, c1 = int(dense[s]["I"][i][0]), float(dense[s]["S"][i][0])
            ver = [w for w in named if root.has(d1, lab_id[w])]
            rw[s].append((named, residue, d1, c1, ver))

    def sentence(s, i, tau):
        named, residue, d1, c1, ver = rw[s][i]
        if not named:
            return None
        hard = set(ver) if c1 >= tau else set()
        a = Ask(tree=[("hard" if w in hard else "soft", w) for w in named], residue=residue)
        return render(a)

    # fuzzy scores: primary = whole question (door embedding); ablation = residue words alone
    rq = {}
    for s in splits:
        rt = [" ".join(r[1]) for r in rw[s]]
        rq[s] = encode_cached(MINILM, rt, os.path.join(C6, "%s-%s-residue.npy" % (name, s)), args.threads)

    def run_arm(s, tau, fuzzy="question", collect=False):
        ranks, T, viol, opens, resolved = [], [], 0, 0, []
        for i in range(len(qv[s])):
            fb = dense[s]["I"][i]
            snt = sentence(s, i, tau)
            if snt is None:
                ranks.append(list(fb)[:TOP]); T.append(None); opens += 1; continue
            v, a, why = parse(snt, is_label)
            if v != "PASS" or render(a) != snt:
                viol += 1; ranks.append(list(fb)[:TOP]); T.append(None); continue
            if args.posed_off:
                a.soft = []
            vec = qv[s][i] if fuzzy == "question" else rq[s][i]
            r, H, soft = execute(a, root, lab_id, lambda H: dv[H] @ vec, fb)
            ranks.append(r)
            if H is not None:
                resolved.append(i)
            if collect:
                T.append(tie_stats(H, soft, root, {lab_id[w] for w in rw[s][i][0]}) if H is not None else None)
        return ranks, T, viol, opens, resolved

    # ---- tau on dev only
    if "tau" not in res:
        grid = {}
        for tau in TAUS:
            r, _, viol, _, rv = run_arm("dev", tau)
            grid[str(tau)] = {"ndcg@10": EV("dev", r)["ndcg@10"], "exact_share": len(rv) / len(r), "violations": viol}
            log("dev tau", tau, grid[str(tau)])
        res["dev_grid"] = grid
        res["tau"] = max(TAUS, key=lambda t: (grid[str(t)]["ndcg@10"], -t)); save()
    tau = res["tau"]; log("tau", tau)

    # ---- P1 over both splits at the chosen tau and the grid edges
    viol, n_sent = 0, 0
    for s in splits:
        for t in (tau, TAUS[0], TAUS[-1]):
            for i in range(len(qv[s])):
                snt = sentence(s, i, t)
                if snt is None:
                    continue
                n_sent += 1
                v, a, _ = parse(snt, is_label)
                viol += v != "PASS" or render(a) != snt
    res["P1"] = {"sentences": n_sent, "violations": viol}

    # ---- test, once
    s = "test"; qids, _, qr = splits[s]
    t0 = time.time()
    r, T, v, opens, rv = run_arm(s, tau, "question", collect=True)
    res["timing_arm_seconds"] = time.time() - t0
    rres, _, _, _, _ = run_arm(s, tau, "residue")
    rvs = set(rv); fb_only = [i for i in range(len(qids)) if i not in rvs]
    res["Ask"] = {"all": EV(s, r), "exact": EV(s, r, rv), "fallback": EV(s, r, fb_only),
                  "exact_share": len(rv) / len(qids), "nothing_named": opens, "violations": v}
    res["Dense_on_exact"] = EV(s, [list(x) for x in dense[s]["I"]], rv)
    res["Ask_residue_fuzzy"] = {"all": EV(s, rres), "exact": EV(s, rres, rv)}
    res["ties"] = summarise_ties(T)
    # labelled oracle arm
    solo, asked = 0, 0
    dnum = {d: j for j, d in enumerate(doc_ids)}
    orr = []
    for i in range(len(qids)):
        gs = {dnum[d] for d, g in qr[qids[i]].items() if g > 0 and d in dnum}
        x, one = oracle_rank(r[i], T[i], root, gs)
        orr.append(x)
        if one is not None:
            asked += 1; solo += one
    res["ORACLE_one_answer"] = {"label": "ORACLE (gold-simulated answer; not a main score)", **EV(s, orr),
                                "questions_asked": asked, "kept_side_single_doc": solo}
    # latency: live door search + rewrite + parse + execute, per test question (MiniLM encoding excluded, cached)
    lat = []
    for i in range(len(qids)):
        t1 = time.perf_counter()
        sc = dv @ qv[s][i]; fb = topk_strict(sc, TOP + 10); d1, c1 = int(fb[0]), float(sc[fb[0]])
        named, residue = named_and_residue(splits[s][1][i])
        hard = {w for w in named if root.has(d1, lab_id[w])} if c1 >= tau else set()
        if named:
            snt = render(Ask(tree=[("hard" if w in hard else "soft", w) for w in named], residue=residue))
            _, a, _ = parse(snt, is_label)
            execute(a, root, lab_id, lambda H: dv[H] @ qv[s][i], fb)
        lat.append(time.perf_counter() - t1)
    lat.sort()
    res["latency_ms"] = {"median": 1000 * lat[len(lat) // 2], "p95": 1000 * lat[int(0.95 * len(lat))], "n": len(lat),
                         "includes": "door search (float32 dot over all docs) + rewrite + render + parse + execute; MiniLM query encoding excluded"}
    res["examples"] = [{"q": splits[s][1][i], "ask": sentence(s, i, tau)} for i in range(0, len(qids), max(1, len(qids) // 8))]
    save(); log(json.dumps({k: res[k] for k in ("tau", "P1", "Ask", "ties", "ORACLE_one_answer", "latency_ms")}, default=str))


# ------------------------------------------------------------------------------------------------ LIMIT
def limit_bench(args):
    from dmp_layered.data import load_limit
    from dmp_layered.e0 import build_registry, parse_sentence
    from dmp_layered.im import DenseItemIM, encode_cached, project
    from dmp_layered.judge import Judge
    from dmp_layered.metrics import recall_at
    from dmp_layered.vetm import GrammarProposer, VIIProposer, build_e0, e0_from
    out = os.path.join(REPO_ROOT, "results", "run6-limit.json")
    res = {"python": platform.python_version(), "argv": sys.argv, "grammar": "E0-ASK-1"}
    corpus, queries, qrels = load_limit("limit")
    doc_ids = list(corpus); texts = [corpus[d] for d in doc_ids]; passages = [t.encode() for t in texts]
    qids = list(queries); qtexts = [queries[q] for q in qids]; N = len(texts)
    reg = build_registry(doc_ids, texts)
    cf = os.path.join(C6, "limit_e0.npz")
    if not os.path.exists(cf):
        iim = DenseItemIM(MINILM, r=64, cache_dir=C, threads=args.threads).fit(texts, "limit")
        lab = encode_cached(MINILM, [reg.attr[a]["label"] for a in range(1, reg.n_attrs + 1)], os.path.join(C, "limit-attrlabels-minilm.npy"), args.threads)
        alv = np.vstack([np.zeros((1, 64), np.float32), project(lab, iim.mean, iim.basis)])
        b = build_e0(reg, passages, [GrammarProposer(reg, passages), VIIProposer(reg, passages, texts, iim, alv)], Judge(reg, passages), False)
        e = e0_from(reg, b, ["grammar", "vii_proposer"])
        np.savez(cf, doc=e.doc, attr=e.attr); res["e0_sha256"] = e.sha256()
    z = np.load(cf); root = Root(N, reg.n_attrs, z["doc"], z["attr"]); res["e0_units"] = int(len(z["doc"]))
    lab_id = reg.attr_by_label
    is_label = lambda l: l in lab_id and reg.attr[lab_id[l]]["status"] == "active"
    viol, opens, ranks, T, lat, sents, via = 0, 0, [], [], [], [], {}
    for i, q in enumerate(qtexts):
        t1 = time.perf_counter()
        p = parse_sentence(reg, q)                       # run-2 compiler, exact label only
        via[p.via or p.reason] = via.get(p.via or p.reason, 0) + 1
        if p.verdict != "PASS" or p.via != "label":
            opens += 1; ranks.append([]); T.append(None); lat.append(time.perf_counter() - t1); continue
        label = reg.attr[p.attr]["label"]
        residue = [w for w in q[:-len(label) - 1].lower().split(" ") if w]
        snt = render(Ask(tree=[("hard", label)], residue=residue)); sents.append(snt)
        v, a, _ = parse(snt, is_label)
        if v != "PASS" or render(a) != snt:
            viol += 1; ranks.append([]); T.append(None); continue
        r, H, soft = execute(a, root, lab_id, lambda H: np.zeros(len(H)), [])
        lat.append(time.perf_counter() - t1)
        ranks.append([doc_ids[j] for j in r]); T.append(tie_stats(H, soft, root, {p.attr}))
    res["P1"] = {"sentences": len(sents), "violations": viol}
    res["compile"] = via; res["open"] = opens
    res["Ask"] = recall_at(dict(zip(qids, ranks)), qrels)
    res["A1_run2"] = {"recall@2": 1.0, "recall@10": 1.0, "recall@100": 1.0}
    res["BM25_run2"] = {"recall@2": 0.9285, "recall@10": 0.9455, "recall@100": 0.9645}
    res["ties"] = summarise_ties(T)
    sizes = [len(x) for x in ranks]
    res["exact_set_size"] = {"mean": float(np.mean(sizes)), "max": int(max(sizes)), "min": int(min(sizes))}
    dnum = {d: j for j, d in enumerate(doc_ids)}
    orr, asked, solo = [], 0, 0
    for i in range(len(qids)):
        gs = {dnum[d] for d, g in qrels[qids[i]].items() if g > 0}
        x, one = oracle_rank([dnum[d] for d in ranks[i]], T[i], root, gs)
        orr.append([doc_ids[j] for j in x])
        if one is not None:
            asked += 1; solo += one
    res["ORACLE_one_answer"] = {"label": "ORACLE (gold-simulated answer; not a main score)", **recall_at(dict(zip(qids, orr)), qrels),
                                "questions_asked": asked, "kept_side_single_doc": solo}
    lat.sort()
    res["latency_ms"] = {"median": 1000 * lat[len(lat) // 2], "p95": 1000 * lat[int(0.95 * len(lat))], "n": len(lat)}
    res["examples"] = sents[:5]
    json.dump(res, open(out, "w"), indent=1, default=str); log(json.dumps(res, default=str)[:3000])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("dataset", choices=["limit", "quora", "nfcorpus"])
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--posed-off", action="store_true", help="post-hoc diagnostic only"); args = ap.parse_args()
    limit_bench(args) if args.dataset == "limit" else text_bench(args.dataset, args)
