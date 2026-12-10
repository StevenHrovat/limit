"""Run 9 (docs/run9-preregistration.md): meaning under the LIMIT structure. LIMIT-small-synonyms (S), original LIMIT-small (O),
template-reworded queries (T) and composed queries (C-and, C-not); arms BM25, Dense, MaxSim, A1, B5, D2 (E0 + resolver), D2-oracle,
D2-shuffled, generic-clause variants; encoders MiniLM (primary) and bge-small (secondary replication).

  python code/run9_synonyms.py selftest      # synthetic corpus only, checks the ranking code; touches no run 9 data
  python code/run9_synonyms.py test          # refuses to start unless the pre-registration is committed; every set run once
"""
import hashlib, json, os, platform, random, re, subprocess, sys, time
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

from dmp_layered.baselines import BM25
from dmp_layered.data import REPO_ROOT
from dmp_layered.e0 import norm_key, parse_doc, plural_key
from dmp_layered.text import clauses

SEED = 9
MINILM = "sentence-transformers/all-MiniLM-L6-v2"
BGE = "BAAI/bge-small-en-v1.5"
BGE_Q = "Represent this sentence for searching relevant passages: "
SYN = os.path.join(REPO_ROOT, "cache", "limit-small-synonyms")
ORIG = os.path.join(REPO_ROOT, "data", "limit-small")
PREREG = "docs/run9-preregistration.md"
TEMPLATES = ("Which people like {}?", "Who is a fan of {}?", "Who enjoys {}?", "Name the people who are into {}.")
Q_RE = re.compile(r"Who likes (.+)\?\Z")
AND_RE = re.compile(r"Who likes (.+) and (.+)\?\Z")
NOT_RE = re.compile(r"Who likes (.+) but not (.+)\?\Z")
log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)


def jl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def load(base):
    c = jl(os.path.join(base, "corpus.jsonl"))
    q = {r["_id"]: r["text"] for r in jl(os.path.join(base, "queries.jsonl"))}
    qr = defaultdict(set)
    for r in jl(os.path.join(base, "qrels.jsonl")):
        if int(r["score"]) > 0:
            qr[r["query-id"]].add(r["corpus-id"])
    return [r["_id"] for r in c], [r["text"] for r in c], q, dict(qr)


def ws(s):
    return " ".join(s.split())


# ------------------------------------------------------------------ corpus reading: items, verified E0 units, registry
def read_grammar(doc_ids, texts):
    items, units, opens = [], [], 0
    for d, (lab, t) in enumerate(zip(doc_ids, texts)):
        b = t.encode("utf-8"); p = parse_doc(b, lab)
        its = []
        for s, e in p.items:
            lab_s = ws(b[s:e].decode("utf-8"))
            assert ws(b[s:e].decode("utf-8")) == lab_s and lab_s   # byte-exact unit check (span re-read equals label)
            its.append(lab_s); units.append((d, lab_s))
        for s, e, _ in p.opens:
            opens += 1; its.append(ws(b[s:e].decode("utf-8")))  # OPEN spans: text for MaxSim, never a verified label
        items.append(its)
    return items, units, opens


def read_generic(texts):
    items = [[ws(c) for c in clauses(t)] for t in texts]
    units = [(d, c) for d, its in enumerate(items) for c in its]
    return items, units, 0


def registry(units):
    docs = defaultdict(set)
    for d, lab in units:
        docs[lab].add(d)
    labels = sorted(docs)
    return labels, [docs[l] for l in labels]


# ------------------------------------------------------------------ ranking
def rank(n, hard=None, score=None):
    """Full ranking of n docs: hard set first, then by score descending, ties by corpus order."""
    keys = [np.arange(n)]
    keys.append(-(score if score is not None else np.zeros(n)))
    keys.append(-(hard.astype(float) if hard is not None else np.zeros(n)))
    return list(np.lexsort(keys))


def maxsim_scores(qv, item_vecs, item_doc, n):
    s = qv @ item_vecs.T                      # (q, items)
    out = np.full((qv.shape[0], n), -np.inf)
    for j, d in enumerate(item_doc):
        out[:, d] = np.maximum(out[:, d], s[:, j])
    return out


def recall(ranks, rels, doc_ids, k):
    return np.array([len({doc_ids[j] for j in r[:k]} & rel) / len(rel) for r, rel in zip(ranks, rels)])


def boot(a, b, seed=SEED, B=10000):
    rng = np.random.default_rng(seed); d = a - b; n = len(d)
    m = d[rng.integers(0, n, size=(B, n))].mean(axis=1)
    return [float(d.mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))]


# ------------------------------------------------------------------ encoders
_models = {}
def enc(name, texts, query=False):
    from sentence_transformers import SentenceTransformer
    if name not in _models:
        _models[name] = SentenceTransformer(name, device="cpu")
    if name == BGE and query:
        texts = [BGE_Q + t for t in texts]
    return np.asarray(_models[name].encode(list(texts), batch_size=64, normalize_embeddings=True, show_progress_bar=False), dtype=np.float32)


# ------------------------------------------------------------------ the arms on one set
def run_set(name, doc_ids, texts, qids, qtexts, rels, parts, mode, oracle_map, encs, kind):
    """parts[i] = (X,) for single queries, (X, Y) for composed; mode in {'single','and','not'}."""
    n = len(doc_ids); res = {}; ranks_all = {}
    bm = BM25().fit(texts)
    def bm_scores(qs):
        out = []
        for q in qs:
            from dmp_layered.text import tokens
            ids = [bm.vocab[t] for t in set(tokens(q)) if t in bm.vocab]
            out.append(np.asarray(bm.mat[ids].sum(axis=0)).ravel() if ids else np.zeros(n))
        return np.array(out)
    ranks_all["BM25"] = [rank(n, score=s) for s in bm_scores(qtexts)]
    readings = {"grammar": read_grammar(doc_ids, texts), "generic": read_generic(texts)}
    diag = {"open_spans_grammar": readings["grammar"][2]}
    for E in encs:
        tag = "MiniLM" if E == MINILM else "bge"
        dv = enc(E, texts); qv = enc(E, qtexts, query=True)
        ranks_all["Dense-" + tag] = [rank(n, score=s) for s in qv @ dv.T]
        for rd in (("grammar",) if tag == "bge" else ("grammar", "generic")):
            items, units, _ = readings[rd]
            suf = "" if rd == "grammar" else "-generic"
            flat = [it for its in items for it in its]; item_doc = [d for d, its in enumerate(items) for _ in its]
            iv = enc(E, flat)
            labels, ldocs = registry(units); lv = enc(E, labels)
            lindex = {l: i for i, l in enumerate(labels)}
            if mode == "single":
                ms = maxsim_scores(qv, iv, item_doc, n)
                top = np.argmax(qv @ lv.T, axis=1)
                tops = [(int(t),) for t in top]
            else:
                pv = [enc(E, ["Who likes %s?" % p[k] for p in parts], query=True) for k in (0, 1)]
                m0, m1 = (maxsim_scores(v, iv, item_doc, n) for v in pv)
                ms = m0 + m1 if mode == "and" else m0 - m1
                tops = list(zip(*(np.argmax(v @ lv.T, axis=1).tolist() for v in pv)))
            def hard_of(tp, ld):
                if mode == "single": return ld[tp[0]]
                if mode == "and": return ld[tp[0]] & ld[tp[1]]
                return ld[tp[0]] - ld[tp[1]]
            def hv(S):
                h = np.zeros(n, bool); h[list(S)] = True; return h
            ranks_all["MaxSim-%s%s" % (tag, suf)] = [rank(n, score=s) for s in ms]
            ranks_all["D2-%s%s" % (tag, suf)] = [rank(n, hard=hv(hard_of(tp, ldocs)), score=s) for tp, s in zip(tops, ms)]
            # resolver accuracy (diagnostic; uses qrels)
            diag["resolver_acc_%s%s" % (tag, suf)] = float(np.mean([hard_of(tp, ldocs) == {doc_ids.index(x) for x in rel} for tp, rel in zip(tops, rels)]))
            if rd == "grammar":
                exp = []
                for q, tp in zip(qtexts, tops):
                    add = [labels[tp[0]]] if mode in ("single", "not") else [labels[tp[0]], labels[tp[1]]]
                    exp.append(q + " " + " ".join(add))
                ranks_all["B5-" + tag] = [rank(n, score=s) for s in bm_scores(exp)]
            if tag == "MiniLM" and rd == "grammar":
                rng = random.Random(SEED); perm = list(range(len(ldocs))); rng.shuffle(perm)
                sh = [ldocs[p] for p in perm]
                ranks_all["D2-shuffled"] = [rank(n, hard=hv(hard_of(tp, sh)), score=s) for tp, s in zip(tops, ms)]
                otops = []
                for p in parts:
                    ls = [lindex.get(oracle_map.get(x, x)) for x in p]
                    otops.append(tuple(ls))
                def ohard(tp):
                    if any(t is None for t in tp): return set()
                    return hard_of(tp, ldocs)
                ranks_all["D2-oracle"] = [rank(n, hard=hv(ohard(tp)), score=s) for tp, s in zip(otops, ms)]
                diag["oracle_unresolved"] = sum(any(t is None for t in tp) for tp in otops)
                if mode == "single":
                    keys = defaultdict(set)
                    for l, ds in zip(labels, ldocs):
                        keys[norm_key(l)] |= ds; keys[plural_key(norm_key(l))] |= ds
                    a1 = []
                    for p in parts:
                        k = norm_key(p[0]); S = keys.get(k) or keys.get(plural_key(k)) or set()
                        a1.append(rank(n, hard=hv(S)))
                    if kind != "T": ranks_all["A1"] = a1
                d2, mx = ranks_all["D2-MiniLM"], ranks_all["MaxSim-MiniLM"]
                diag["D2_vs_MaxSim_top2_differ"] = sum(set(a[:2]) != set(b[:2]) for a, b in zip(d2, mx))
    ks = (1, 2, 10)
    per = {arm: {k: recall(r, rels, doc_ids, k) for k in ks} for arm, r in ranks_all.items()}
    res = {arm: {"R@%d" % k: float(v[k].mean()) for k in ks} for arm, v in per.items()}
    return res, per, diag


def pairs_C(qtexts_orig, rels_orig, mode, n=500):
    attrs = {}
    for t, rel in zip(qtexts_orig, rels_orig):
        x = Q_RE.match(t).group(1)
        if re.search(r"\b(and|not)\b", x, re.I): continue
        attrs[x] = rel
    names = sorted(attrs); cand = []
    for i, x in enumerate(names):
        for j, y in enumerate(names):
            if i == j or (mode == "and" and j < i): continue
            if len(attrs[x] & attrs[y]) == 1:
                cand.append((x, y))
    rng = random.Random(SEED + (0 if mode == "and" else 1)); rng.shuffle(cand)
    out = cand[:n]
    rel = [attrs[x] & attrs[y] if mode == "and" else attrs[x] - attrs[y] for x, y in out]
    txt = ["Who likes %s and %s?" % p if mode == "and" else "Who likes %s but not %s?" % p for p in out]
    return out, txt, rel


def alignment(orig_ids, orig_texts, syn_texts):
    mp = {}
    for lab, ot, st in zip(orig_ids, orig_texts, syn_texts):
        def its(t):
            body = t[len(lab) + 7:].rstrip("."); a, b = body.rsplit(" and ", 1); return a.split(", ") + [b]
        o, s = its(ot), its(st)
        if len(o) == len(s):
            for a, b in zip(o, s): mp[a] = ws(b)
    return mp


def selftest():
    ids = ["A", "B", "C", "D"]
    texts = ["A likes Red fruit, Big cats and Old cars.", "B likes Big cats, Blue sea and Pine trees.",
             "C likes Old cars, Red fruit and Jazz.", "D likes Jazz, Pine trees and Blue sea."]
    items, units, op = read_grammar(ids, texts); assert op == 0 and items[0] == ["Red fruit", "Big cats", "Old cars"], items
    labels, ldocs = registry(units); assert ldocs[labels.index("Red fruit")] == {0, 2}
    r = rank(4, hard=np.array([0, 0, 1, 1], bool), score=np.array([.9, .1, .2, .3])); assert r == [3, 2, 0, 1], r
    assert rank(4, score=np.array([1., 1., 0., 2.])) == [3, 0, 1, 2]
    ms = maxsim_scores(np.eye(3, dtype=np.float32)[:1], np.eye(3, dtype=np.float32), [0, 1, 1], 2); assert ms.tolist() == [[1.0, 0.0]]
    rels = [{"A", "C"}]; assert recall([[0, 1, 2, 3]], rels, ids, 2)[0] == 0.5
    print("selftest ok")


def main():
    if sys.argv[1:] == ["selftest"]:
        return selftest()
    assert sys.argv[1:] == ["test"], __doc__
    st = subprocess.run(["git", "status", "--porcelain", PREREG], cwd=REPO_ROOT, capture_output=True, text=True).stdout
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", PREREG], cwd=REPO_ROOT, capture_output=True).returncode == 0
    assert tracked and not st.strip(), "pre-registration not committed"
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True).stdout.strip()
    sids, stexts, sq, sqr = load(SYN); oids, otexts, oq, oqr = load(ORIG)
    assert sids == oids and sq == oq and sqr == oqr
    qids = list(oq); qt = [oq[q] for q in qids]; rels = [sqr[q] for q in qids]
    X = [(Q_RE.match(t).group(1),) for t in qt]
    mp = alignment(oids, otexts, stexts)
    out = {"run": 9, "head_at_start": head, "python": platform.python_version(), "seed": SEED,
           "data_sha256": {f: hashlib.sha256(open(os.path.join(SYN, f), "rb").read()).hexdigest() for f in ("corpus.jsonl", "queries.jsonl", "qrels.jsonl")},
           "alignment_map_size": len(mp), "sets": {}}
    per_all = {}
    plan = [("S", sids, stexts, qt, rels, X, "single", mp, (MINILM, BGE)),
            ("O", oids, otexts, qt, rels, X, "single", {}, (MINILM, BGE)),
            ("T", sids, stexts, [TEMPLATES[i % 4].format(x[0]) for i, x in enumerate(X)], rels, X, "single", mp, (MINILM, BGE))]
    for mode in ("and", "not"):
        prs, txt, rl = pairs_C(qt, rels, mode)
        rl = [set(r) for r in rl]
        out["C_%s_pairs_sha256" % mode] = hashlib.sha256(json.dumps(prs).encode()).hexdigest()
        out["C_%s_n" % mode] = len(prs)
        plan.append(("C-" + mode, sids, stexts, txt, rl, prs, mode, mp, (MINILM, BGE)))
    for name, ids, texts, qtexts, rl, parts, mode, omap, encs in plan:
        t0 = time.time(); log("set", name, len(qtexts), "queries")
        res, per, diag = run_set(name, ids, texts, qids, qtexts, rl, parts, mode, omap, encs, name)
        out["sets"][name] = {"recall": res, "diagnostics": diag, "seconds": round(time.time() - t0, 1), "example_query": qtexts[0]}
        per_all[name] = per
        log(name, json.dumps({a: v["R@2"] for a, v in res.items()}))
    # bars and intervals (MiniLM)
    k2 = lambda s, a, k=2: per_all[s][a][k]
    B = {}
    def beats(s, a, others, k):
        best = max(others, key=lambda o: k2(s, o, k).mean())
        iv = boot(k2(s, a, k), k2(s, best, k))
        return {"vs": best, "diff_ci": iv, "pass": bool(iv[0] > 0 and iv[1] > 0)}
    B["M1"] = beats("S", "D2-MiniLM", ["BM25", "Dense-MiniLM"], 2)
    B["M2"] = beats("S", "D2-MiniLM", ["MaxSim-MiniLM", "B5-MiniLM"], 2)
    B["M3_and"] = beats("C-and", "D2-MiniLM", ["MaxSim-MiniLM", "B5-MiniLM", "Dense-MiniLM", "BM25"], 1)
    B["M3_not"] = beats("C-not", "D2-MiniLM", ["MaxSim-MiniLM", "B5-MiniLM", "Dense-MiniLM", "BM25"], 1)
    B["M4"] = beats("T", "D2-MiniLM", ["BM25", "Dense-MiniLM"], 2)
    S, O = out["sets"]["S"]["recall"], out["sets"]["O"]["recall"]
    B["sanity_A1"] = {"S": S["A1"]["R@2"], "O": O["A1"]["R@2"], "pass": S["A1"]["R@2"] <= 0.05 and O["A1"]["R@2"] >= 0.99}
    B["sanity_shuffled"] = {"D2": S["D2-MiniLM"]["R@2"], "shuffled": S["D2-shuffled"]["R@2"], "pass": S["D2-MiniLM"]["R@2"] - S["D2-shuffled"]["R@2"] >= 0.5}
    out["bars"] = B
    rep = {}
    for s in per_all:
        k = 1 if s.startswith("C") else 2
        rep[s] = {"D2-MiniLM minus %s (R@%d)" % (a, k): boot(k2(s, "D2-MiniLM", k), k2(s, a, k)) for a in per_all[s] if a != "D2-MiniLM"}
        if "D2-bge" in per_all[s]:
            rep[s].update({"D2-bge minus %s (R@%d)" % (a, k): boot(k2(s, "D2-bge", k), k2(s, a, k)) for a in ("MaxSim-bge", "B5-bge", "Dense-bge", "BM25")})
    out["intervals"] = rep
    json.dump(out, open(os.path.join(REPO_ROOT, "results", "run9-synonyms.json"), "w"), indent=1)
    log("bars", json.dumps(B))


if __name__ == "__main__":
    main()
