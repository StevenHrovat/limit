"""Run 8 (docs/run8-preregistration.md): answer-first storage. Ingest turns every document into a record in grammar E0-ASK-2
(`HEAD! : S1! : S2! ...`), stores it (gzip) next to the full text; asking reads only what is parsed back from the store.

  python code/run8_answer_first.py dev            # builds stores for SciFact, NFCorpus, FiQA; selects the rule on dev data only; writes results/run8-config.json
  python code/run8_answer_first.py test fiqa|arguana   # refuses to start unless results/run8-config.json is committed; each test split once
"""
import argparse, gzip, json, math, multiprocessing as mp, os, platform, random, re, subprocess, sys, time
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import scipy.sparse as sp
import pytrec_eval

from dmp_layered.ask2 import Sentence, meaning, parse, render
from dmp_layered.baselines import BM25, topk_strict
from dmp_layered.data import REPO_ROOT
from run6_ask import evaluate
from run7_ctv import chain_codes, fit_chain, prefix_len, stopwords

MINILM = "sentence-transformers/all-MiniLM-L6-v2"
C = os.path.join(REPO_ROOT, "cache"); C8 = os.path.join(C, "run8"); os.makedirs(C8, exist_ok=True)
R = os.path.join(REPO_ROOT, "results")
M = 100
KS = (8, 16)
MIXES = {"V": (1, 0, 0), "H": (0, 1, 0), "S": (0, 0, 1), "VS": (.5, 0, .5), "HS": (0, .5, .5), "VHS": (1 / 3, 1 / 3, 1 / 3)}
LAMBDAS = (0.02, 0.05, 0.1, 0.2, 0.4, 0.8)
GRID = [(mx, K, lam) for mx in MIXES for K in (KS if MIXES[mx][1] > 0 else (KS[0],)) for lam in LAMBDAS]   # K only matters when aH > 0
DEV = [("scifact", "train"), ("nfcorpus", "dev"), ("fiqa", "dev")]
SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)


# ------------------------------------------------------------------------------------------------ ingest
def build_records(texts, idf, term_by_label, K):
    """One record text per document: head (K labels by tf x idf, ties by label) first, then the sentences."""
    from dmp_layered.e0_text import toks
    out = []
    for t in texts:
        sents = [toks(s.encode()) for s in SPLIT_RE.split(t)]
        sents = [s for s in sents if s]
        tf = Counter(w for s in sents for w in s)
        head = sorted(tf, key=lambda w: (-tf[w] * idf[term_by_label[w]], w))[:K]
        out.append(render([Sentence(list(head), "!")] + [Sentence(list(dict.fromkeys(s)), "!") for s in sents]))
    return out


_G = {}


def _work(args):
    """Parse back a chunk of stored record lines; check round trip, ',' shuffle invariance; return label ids per sentence."""
    lo, lines = args
    lab = _G["lab"]; rng = random.Random(8 * 1000003 + lo)
    is_label = lab.__contains__
    viol = Counter(); nsent, slen, flat = [], [], []
    for line in lines:
        v, t, why = parse(line, is_label)
        if v != "PASS":
            viol["no_parse"] += 1; nsent.append(1); slen.append(0); continue
        if render(t) != line:
            viol["no_round_trip"] += 1
        sh = []
        for x in t:
            y = list(x.tree); rng.shuffle(y); sh.append(Sentence(y, x.mark, x.residue))
        v2, t2, _ = parse(render(sh), is_label)
        if v2 != "PASS" or meaning(t2) != meaning(t):
            viol["shuffle_changes_meaning"] += 1
        nsent.append(len(t))
        for x in t:
            ids = [lab[l] for l in x.labels()]
            slen.append(len(ids)); flat.extend(ids)
    return lo, viol, np.array(nsent, np.int32), np.array(slen, np.int32), np.array(flat, np.int32)


class Store:
    """What the stored records say, as parsed back from the store file: head row + sentence rows per document."""

    def __init__(self, N, V, nsent, slen, flat):
        self.N, self.V = N, V
        self.doc_ptr = np.concatenate([[0], np.cumsum(nsent)]).astype(np.int64)         # sentence rows per doc, head row first
        sptr = np.concatenate([[0], np.cumsum(slen)]).astype(np.int64)
        Sm = sp.csr_matrix((np.ones(len(flat), np.float32), flat, sptr), shape=(len(slen), V + 1))
        Sm.sum_duplicates(); Sm.data[:] = 1
        self.Sm = Sm
        head_rows = self.doc_ptr[:-1]
        self.Hm = Sm[head_rows]
        det = np.ones(len(slen), bool); det[head_rows] = False
        docs_of_row = np.repeat(np.arange(N), nsent)
        rows = np.repeat(docs_of_row, np.diff(Sm.indptr))
        keep = np.repeat(det, np.diff(Sm.indptr))
        Dm = sp.csr_matrix((np.ones(int(keep.sum()), np.float32), (rows[keep], Sm.indices[keep])), shape=(N, V + 1))
        Dm.sum_duplicates(); Dm.data[:] = 1
        self.Dm = Dm

    def comps(self, cand, qids, qw, W, wbuf):
        """V, H, S for the candidate documents (arrays over cand); the question is the posed label set (qids, weights qw)."""
        if W <= 0 or not len(qids):
            z = np.zeros(len(cand), np.float64); return z, z.copy(), z.copy()
        wbuf[qids] = qw
        V = self.Dm[cand] @ wbuf / W
        H = self.Hm[cand] @ wbuf / W
        a, b = self.doc_ptr[cand] + 1, self.doc_ptr[cand + 1]                      # detail rows of each candidate
        ln = b - a
        rows = np.concatenate([np.arange(x, y) for x, y in zip(a, b)]) if ln.sum() else np.zeros(0, np.int64)
        S = np.zeros(len(cand))
        if len(rows):
            sc = self.Sm[rows] @ wbuf
            st = np.concatenate([[0], np.cumsum(ln)[:-1]]); nz = ln > 0
            S[nz] = np.maximum.reduceat(sc, st[nz]) / W
        wbuf[qids] = 0
        return V, H, S


def ingest(name, corpus_texts, doc_ids, ps, reg, claims, idf, term_by_label, V, threads):
    """Write the record store (gzip) per K, parse it back in worker processes, check, return {K: Store} and stats."""
    N = len(doc_ids); stats = {"docs": N}
    keys = np.sort(claims.doc.astype(np.int64) * (V + 1) + claims.term.astype(np.int64))
    stores = {}
    for K in KS:
        fn = os.path.join(C8, "%s_records_K%d.txt.gz" % (name, K))
        t0 = time.time()
        if not os.path.exists(fn):
            recs = build_records(corpus_texts, idf, term_by_label, K)
            with gzip.open(fn + ".tmp", "wt", encoding="ascii", compresslevel=3) as f:
                for r in recs:
                    f.write(r + "\n")
            os.replace(fn + ".tmp", fn); del recs
            stats["ingest_seconds_K%d" % K] = time.time() - t0
        with gzip.open(fn, "rt", encoding="ascii") as f:
            lines = f.read().split("\n")
        assert lines[-1] == "" and len(lines) == N + 1, (len(lines), N)
        lines = lines[:-1]
        t0 = time.time(); _G["lab"] = term_by_label
        ch = 2000; jobs = [(lo, lines[lo:lo + ch]) for lo in range(0, N, ch)]
        with mp.get_context("fork").Pool(threads) as pool:
            parts = sorted(pool.map(_work, jobs, chunksize=1), key=lambda x: x[0])
        viol = Counter()
        for p in parts:
            viol.update(p[1])
        nsent = np.concatenate([p[2] for p in parts]); slen = np.concatenate([p[3] for p in parts]); flat = np.concatenate([p[4] for p in parts])
        # truth: every stated label is a judge-verified E0 unit "DOC mentions TERM" of that document (claims.doc is 1-based)
        rowdoc = np.repeat(np.repeat(np.arange(N), nsent), slen)
        ck = (rowdoc + 1) * (V + 1) + flat.astype(np.int64)
        pos = np.searchsorted(keys, ck); pos[pos >= len(keys)] = len(keys) - 1
        viol["label_not_verified_by_e0"] = int((keys[pos] != ck).sum())
        stats["K%d" % K] = {"violations": int(sum(viol.values())), "detail": dict(viol), "stated_labels": int(len(flat)),
                            "sentences_incl_head": int(len(slen)), "store_bytes_gz": os.path.getsize(fn),
                            "store_bytes_plain": int(sum(len(l) + 1 for l in lines)), "parse_check_seconds": time.time() - t0}
        stores[K] = Store(N, V, nsent, slen, flat)
        if K == KS[0]:
            stats["examples"] = [lines[i][:600] for i in (0, min(1, N - 1))]
        del lines, parts
        log(name, "store K=%d" % K, json.dumps(stats["K%d" % K]))
    return stores, stats


# ------------------------------------------------------------------------------------------------ per-dataset preparation
class Corpus:
    def __init__(self, name, threads):
        from dmp_layered.beir import load_beir
        from dmp_layered.e0_text import TextClaims, TextRegistry, TokenJudge, TokenProposer, build_text_e0, toks
        from dmp_layered.im import encode_cached
        self.name, self.threads, self.toks, self.encode_cached = name, threads, toks, encode_cached
        corpus, _, _ = load_beir(name, "test" if name == "arguana" else "dev" if name in ("fiqa", "nfcorpus") else "train")
        self.doc_ids = list(corpus); self.texts = [corpus[d] for d in self.doc_ids]; N = self.N = len(self.doc_ids)
        ps = [t.encode() for t in self.texts]
        reg = self.reg = TextRegistry(self.doc_ids, ps, [], prefix=name.upper())
        cf = os.path.join(C8, "%s_e0_claims.npz" % name)
        if not os.path.exists(cf):
            t0 = time.time(); c, st = build_text_e0(reg, ps, TokenProposer(reg, ps), TokenJudge(reg, ps), False)
            np.savez(cf, doc=c.doc, term=c.term, start=c.start, end=c.end); log(name, "E0 built", len(c), "units in", round(time.time() - t0), "s")
        z = np.load(cf); claims = TextClaims(N, reg.n_terms, z["doc"], z["term"], z["start"], z["end"]); del ps
        self.V = reg.n_terms; self.lab = reg.term_by_label
        df = np.bincount(claims.term, minlength=self.V + 1).astype(np.float64)
        self.df = df
        self.idf = np.where(df > 0, np.log(1.0 + (N - df + 0.5) / (df + 0.5)), 0.0)
        self.e0_units = len(claims); self.e0_sha256 = claims.sha256()
        self.stores, self.ingest_stats = ingest(name, self.texts, self.doc_ids, None, reg, claims, self.idf, self.lab, self.V, threads)
        self.ingest_stats.update({"e0_units": self.e0_units, "e0_sha256": self.e0_sha256, "n_terms": self.V})
        json.dump(self.ingest_stats, open(os.path.join(R, "run8-ingest-%s.json" % name), "w"), indent=1)
        tag = MINILM.replace("/", "_")
        dvf = os.path.join(C8, "%s-docs.npy" % name)
        self.dv = encode_cached(MINILM, self.texts, dvf, threads)
        self.qcache = {}

    def questions(self, split):
        from dmp_layered.beir import load_beir
        _, q, qr = load_beir(self.name, split)
        return list(q), [q[i] for i in q], qr

    def posed(self, q):
        """Question as posed labels: distinct tokens with df > 0 (question words kept); the rest is the residue."""
        ws = list(dict.fromkeys(self.toks(q.encode())))
        k = [w for w in ws if w in self.lab and self.df[self.lab[w]] > 0]
        res = [w for w in ws if w not in self.lab or self.df[self.lab[w]] == 0]
        return k, res

    def check_questions(self, qtexts):
        """P: the text `."t1" , ... ; residue?` of every question parses, renders back, shuffle-invariant. Returns violations."""
        rng = random.Random(8); viol = 0
        is_label = lambda l: l in self.lab and self.df[self.lab[l]] > 0
        for q in qtexts:
            k, res = self.posed(q)
            src = render([Sentence(list(k), "?", tuple(res))])
            v, t, _ = parse(src, is_label)
            bad = v != "PASS" or render(t) != src
            if not bad:
                y = list(k); rng.shuffle(y)
                v2, t2, _ = parse(render([Sentence(y, "?", tuple(res))]), is_label)
                bad = v2 != "PASS" or meaning(t2) != meaning(t)
            viol += bad
        return viol

    def dense(self, split, qtexts, drop_ids=None):
        """Exact Dense top-(M+10) (cosine), MiniLM, whole question vs whole document; cached."""
        qv = self.encode_cached(MINILM, qtexts, os.path.join(C8, "%s-%s-queries.npy" % (self.name, split)), self.threads)
        f = os.path.join(C8, "%s_dense_%s.npz" % (self.name, split))
        if not os.path.exists(f):
            I = np.zeros((len(qv), M + 11), np.int64); Sc = np.zeros(I.shape, np.float32)
            for a in range(0, len(qv), 128):
                sc = qv[a:a + 128] @ self.dv.T
                for k, row in enumerate(sc):
                    ix = topk_strict(row, M + 11); I[a + k] = ix; Sc[a + k] = row[ix]
            np.savez(f, I=I, S=Sc)
        z = np.load(f); return qv, z["I"], z["S"]


def self_removed(I, S, qids, doc_ids, drop_self):
    """Top-M candidates per question (ids and cosines); with drop_self the document with the question's own id is removed first."""
    CI = np.zeros((len(I), M), np.int64); CS = np.zeros((len(I), M), np.float32)
    pos = {d: i for i, d in enumerate(doc_ids)} if drop_self else {}
    for i in range(len(I)):
        keep = np.ones(I.shape[1], bool)
        if drop_self and qids[i] in pos:
            keep &= I[i] != pos[qids[i]]
        ix = np.nonzero(keep)[0][:M]; CI[i] = I[i][ix]; CS[i] = S[i][ix]
    return CI, CS


def perq_ndcg(qids, qrels, doc_ids, ranks):
    ev = pytrec_eval.RelevanceEvaluator({q: qrels[q] for q in qids}, {"ndcg_cut.10"})
    run = {qids[i]: {doc_ids[j]: float(len(r) - k) for k, j in enumerate(r)} for i, r in enumerate(ranks) if len(r)}
    per = ev.evaluate(run)
    return np.array([per[q]["ndcg_cut_10"] if q in per else 0.0 for q in qids])


def components(cp, split_qtexts, CI, CS, K_list=KS):
    """Per question: arrays over the candidates: cos, V, S (from the K=8 store), H per K."""
    out = []; lat = []
    wbuf = np.zeros(cp.V + 1)
    for i, q in enumerate(split_qtexts):
        t0 = time.perf_counter()
        k, _ = cp.posed(q); qids = np.array([cp.lab[w] for w in k], np.int64); qw = cp.idf[qids] if len(qids) else np.zeros(0); W = float(qw.sum())
        V, H8, S = cp.stores[8].comps(CI[i], qids, qw, W, wbuf)
        _, H16, S16 = cp.stores[16].comps(CI[i], qids, qw, W, wbuf)
        lat.append(time.perf_counter() - t0)
        out.append((V, {8: H8, 16: H16}, S, S16))
    return out, lat


def rank_for(cos, comp, mix, K, lam):
    V, H, S, _ = comp; a = MIXES[mix]
    sc = cos + lam * (a[0] * V + a[1] * H[K] + a[2] * S)
    return np.lexsort((np.arange(len(sc)), -sc))


def rankings(CI, CS, comps, mix, K, lam):
    return [[int(x) for x in CI[i][rank_for(CS[i].astype(np.float64), comps[i], mix, K, lam)]] for i in range(len(CI))]


def git_committed(path):
    rel = os.path.relpath(path, REPO_ROOT)
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", rel], cwd=REPO_ROOT, capture_output=True).returncode == 0
    clean = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", rel], cwd=REPO_ROOT).returncode == 0
    return tracked and clean


# ------------------------------------------------------------------------------------------------ dev selection
def run_dev(threads):
    res = {"python": platform.python_version(), "grid": [list(g) for g in GRID], "dev_sets": DEV, "lambda": LAMBDAS, "K": KS, "mixes": MIXES}
    per_set = {}
    for name, split in DEV:
        cp = Corpus(name, threads)
        qids, qtexts, qr = cp.questions(split)
        qv, I, S = cp.dense(split, qtexts)
        CI, CS = self_removed(I, S, qids, cp.doc_ids, False)
        comps, lat = components(cp, qtexts, CI, CS)
        assert all(np.allclose(c[2], c[3]) for c in comps), "S differs between the K=8 and K=16 stores"
        dense_nd = float(np.mean(perq_ndcg(qids, qr, cp.doc_ids, [list(r) for r in CI])))
        res.setdefault("dev_ingest", {})[name] = {k: v for k, v in cp.ingest_stats.items() if k != "examples"}
        res.setdefault("dev_question_violations", {})[name + "-" + split] = cp.check_questions(qtexts)
        table = {}
        for g in GRID:
            nd = float(np.mean(perq_ndcg(qids, qr, cp.doc_ids, rankings(CI, CS, comps, *g))))
            table["|".join(map(str, g))] = nd
        per_set[name] = {"split": split, "n": len(qids), "dense": dense_nd, "configs": table}
        log(name, split, "Dense", round(dense_nd, 4), "best", max(table.values()))
        del cp, comps
    res["per_set"] = per_set
    gain = {}
    for g in GRID:
        k = "|".join(map(str, g))
        gain[k] = float(np.mean([per_set[n]["configs"][k] - per_set[n]["dense"] for n, _ in DEV]))
    res["mean_gain_vs_dense"] = gain

    def best(sub):
        cands = sorted(sub, key=lambda g: (-round(gain["|".join(map(str, g))], 12), g[2], list(MIXES).index(g[0]), g[1]))
        g = cands[0]
        return {"mix": g[0], "K": g[1], "lambda": g[2], "mean_gain": gain["|".join(map(str, g))]} if gain["|".join(map(str, g))] > 0 else {"mix": "off", "K": None, "lambda": 0.0, "mean_gain": 0.0}
    res["chosen"] = best(GRID); res["chosen_A3_V_only"] = best([g for g in GRID if g[0] == "V"])
    json.dump(res, open(os.path.join(R, "run8-dev.json"), "w"), indent=1, default=str)
    json.dump({"R8": res["chosen"], "A3": res["chosen_A3_V_only"], "selected_on": [n + ":" + s for n, s in DEV]}, open(os.path.join(R, "run8-config.json"), "w"), indent=1)
    log("chosen", res["chosen"], "A3", res["chosen_A3_V_only"])


# ------------------------------------------------------------------------------------------------ test
def boot(a, b, seed=8, n=10000):
    d = np.asarray(a) - np.asarray(b); rng = np.random.default_rng(seed); m = len(d)
    means = np.array([d[rng.integers(0, m, m)].mean() for _ in range(n)])
    return {"mean": float(d.mean()), "ci95": [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]}


def run_test(name, threads):
    cfgf = os.path.join(R, "run8-config.json")
    if not git_committed(cfgf):
        sys.exit("results/run8-config.json is not committed: the rule must be committed before any test question is run")
    cfg = json.load(open(cfgf))
    res = {"python": platform.python_version(), "argv": sys.argv, "config": cfg, "split": "test"}
    out = os.path.join(R, "run8-%s.json" % name); save = lambda: json.dump(res, open(out, "w"), indent=1, default=str)
    cp = Corpus(name, threads); drop_self = name == "arguana"
    qids, qtexts, qr = cp.questions("test")
    res["n_docs"], res["n_queries"] = cp.N, len(qids); res["ingest"] = {k: v for k, v in cp.ingest_stats.items() if k != "examples"}; res["record_examples"] = cp.ingest_stats["examples"]
    res["question_violations"] = cp.check_questions(qtexts)
    qv, I, S = cp.dense("test", qtexts)
    CI, CS = self_removed(I, S, qids, cp.doc_ids, drop_self)
    EV = lambda ranks: evaluate(qids, qr, cp.doc_ids, ranks)
    PQ = lambda ranks: perq_ndcg(qids, qr, cp.doc_ids, ranks)
    arms = {}
    # Dense
    arms["Dense"] = [[int(x) for x in r] for r in CI]
    # BM25 (self removed on ArguAna)
    bm = BM25().fit(cp.texts); br = bm.search(qtexts, M + 1)[0]; del bm
    pos = {d: i for i, d in enumerate(cp.doc_ids)}
    arms["BM25"] = [[int(x) for x in r if not (drop_self and int(x) == pos.get(qids[i], -1))][:M] for i, r in enumerate(br)]
    # chain + A2 (run 7 side arm, exactly)
    SW = stopwords(); toks = cp.toks
    kw = [[t for t in dict.fromkeys(toks(q.encode())) if t not in SW] for q in qtexts]
    kstr = [" ".join(k) if k else q for k, q in zip(kw, qtexts)]
    kv = cp.encode_cached(MINILM, kstr, os.path.join(C8, "%s-test-keywords.npy" % name), threads)
    chf = os.path.join(C8, "%s_chain.npz" % name)
    if not os.path.exists(chf):
        ce = fit_chain(np.asarray(cp.dv)); np.savez(chf, cents=ce, docs=chain_codes(ce, np.asarray(cp.dv)))
    zc = np.load(chf); cents, dcode = zc["cents"], zc["docs"]; qcode = chain_codes(cents, kv)
    root_df = cp.df; idf = cp.idf; Dm = cp.stores[8].Dm
    a2 = []
    for i in range(len(qids)):
        k0 = [w for w in kw[i] if w in cp.lab and root_df[cp.lab[w]] > 0]
        dc = CI[i]; Vd = np.zeros(len(dc))
        if k0:
            ids = np.array([cp.lab[w] for w in k0]); Vd = (Dm[dc][:, ids].toarray() * idf[ids][None]).sum(1)
        o = np.lexsort((dc, -CS[i], -prefix_len(qcode[i], dcode[dc]), -Vd)); a2.append([int(x) for x in dc[o]])
    arms["A2_run7_side_arm"] = a2
    # components once; configs
    comps, lat = components(cp, qtexts, CI, CS)
    chosen, a3c = cfg["R8"], cfg["A3"]
    arms["R8"] = arms["Dense"] if chosen["mix"] == "off" else rankings(CI, CS, comps, chosen["mix"], chosen["K"], chosen["lambda"])
    arms["A3_query_time_fusion"] = arms["Dense"] if a3c["mix"] == "off" else rankings(CI, CS, comps, "V", 8, a3c["lambda"])
    if chosen["mix"] != "off":
        for mx in ("V", "H", "S"):
            arms["ablation_%s_only" % mx] = rankings(CI, CS, comps, mx, chosen["K"], chosen["lambda"])
    pq = {}
    for k, r in arms.items():
        res[k] = EV(r); pq[k] = PQ(r); log(k, round(res[k]["ndcg@10"], 4))
    lat.sort(); res["latency_ms_fusion_step"] = {"median": 1000 * lat[len(lat) // 2], "p95": 1000 * lat[int(0.95 * len(lat))], "n": len(lat),
                                               "includes": "question tokens, posed labels, V/H/S for the 100 candidates from both stores (K=8 and K=16); MiniLM encoding and the Dense search excluded"}
    res["boot_R8_minus"] = {k: boot(pq["R8"], pq[k]) for k in ("Dense", "A2_run7_side_arm", "A3_query_time_fusion", "BM25")}
    res["recall100_equals_dense"] = res["R8"]["recall@100"] == res["Dense"]["recall@100"]
    nd = lambda k: res[k]["ndcg@10"]
    res["bars"] = {"R1_store_violations": res["ingest"]["K8"]["violations"] + res["ingest"]["K16"]["violations"] + res["question_violations"],
                   "R_win_vs_Dense": nd("R8") > nd("Dense"), "R8_gt_A2": nd("R8") > nd("A2_run7_side_arm"), "R8_gt_A3": nd("R8") > nd("A3_query_time_fusion"),
                   "R8_gt_BM25": nd("R8") > nd("BM25")}
    save(); log(json.dumps({k: res[k] for k in ("bars", "config")}, default=str))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("mode", choices=["dev", "test"]); ap.add_argument("dataset", nargs="?", choices=["fiqa", "arguana"])
    ap.add_argument("--threads", type=int, default=6); a = ap.parse_args()
    import torch; torch.set_num_threads(a.threads)
    if a.mode == "dev":
        run_dev(a.threads)
    else:
        run_test(a.dataset, a.threads)
