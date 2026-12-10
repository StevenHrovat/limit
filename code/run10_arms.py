"""Run 10 runner, strictly by docs/run10-preregistration.md (v2, merge c05234a).  Stages (each refuses to start unless the pre-registration and this file are committed):

  python code/run10_arms.py selftest      # synthetic checks only (ranking, bootstrap, linker pre-filter); no judge, no qrels, no run 10 data scored
  python code/run10_arms.py judgetest     # KV-cache path vs full forward on made-up pairs (code correctness; not a self-check item)
  python code/run10_arms.py selfcheck     # Z1: the 24-item judge self-check (ladder Qwen2.5-1.5B -> SmolLM2-1.7B); writes results/run10-selfcheck.json
  python code/run10_arms.py judge         # computes p_yes for every (attribute, label) pair the arms will need; RESUMABLE (results/run10-judge-cache.jsonl);
                                          # reads NO qrels and NO relevance; enforces the 8 h budget formula
  python code/run10_arms.py score         # phase A: sanity bars Z1-Z4a (stop on any failure); phase B: SN tuning, every arm once, intervals, Z4b; writes results/run10-results.json

Implementation details not fixed word-for-word by the pre-registration (all declared in results/run10-results.json "implementation_notes"):
 * MiniLM top-10 pool: cosine between the bare attribute phrase and the bare labels (all-MiniLM-L6-v2, normalised). MaxSim parts: "Who likes P?" encoded with MiniLM, no prefix.
 * OEWN hits come from code/run10_leakage.py's Linker (RELAXED lookup, incl. its same-head exclusion): core hit = tier "synonym" or a string match of the normalised forms;
   near hit = tier "hyper1" or tier "near2" with a sibling link. A cheap necessary-condition pre-filter selects which pairs go to Linker.link (checked equal to brute force in selftest).
 * The judge is a chat model with the system line, the 8 few-shot items as user/assistant turns, then the pair; the few-shot prefix is computed once (KV cache, cropped back after each call).
 * JN: argmax p_yes over the pool (ties: MiniLM cosine, then registry order), then that label's own threshold (0.90 if near-flagged, else 0.75), as the pre-registration words it.
 * Single-attribute secondary set: the 1,000 original queries on S; ranking = resolved label's documents first, then MaxSim-MiniLM order (as run 9); recall as run 9 (fraction of the 2 relevant docs).
"""
import copy, csv, gzip, hashlib, json, math, os, platform, random, re, subprocess, sys, time
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

from run9_synonyms import MINILM, ORIG, SYN, Q_RE, alignment, enc, jl, load, maxsim_scores, rank, read_grammar, registry, ws
from run10_leakage import Linker, forms, load_oewn, lookup
from dmp_layered.data import REPO_ROOT
from dmp_layered.e0 import norm_key

SEED = 10
PREREG = "docs/run10-preregistration.md"
SELF = "code/run10_arms.py"
R = lambda *p: os.path.join(REPO_ROOT, *p)
CACHE = R("results", "run10-judge-cache.jsonl")
JUDGES = [("qwen2.5-1.5b", "Qwen/Qwen2.5-1.5B-Instruct", "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"),
          ("smollm2-1.7b", "HuggingFaceTB/SmolLM2-1.7B-Instruct", "31b70e2e869a7173562077fd711b654946d38674")]
XE_MODEL, XE_REV = "cross-encoder/stsb-roberta-base", "d576534b67143e2c70ee9966d7fdbf5835728d13"
QUESTION = "Do A and B name the same thing, or nearly the same thing (a synonym, a scientific name, a translation, a paraphrase)?"
SYSTEM = "Answer with Yes or No."
T_YES, T_NEAR, XE_ABS = 0.75, 0.90, 0.75
LAMBDAS = [0, 0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3]
TAUS = [round(0.30 + 0.05 * i, 2) for i in range(13)]
BUT_RE = re.compile(r"Who likes (.+) but not (.+)\?\Z")
DOES_RE = re.compile(r"Who likes (.+) and doesn't like (.+)\?\Z")
BUDGET_S = 8 * 3600
log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)


# ------------------------------------------------------------------ guards
def git(*a):
    return subprocess.run(["git", *a], cwd=REPO_ROOT, capture_output=True, text=True).stdout.strip()


def committed_guard():
    for f in (PREREG, SELF, "data/run10-judge-items.json", "data/run10-butnot/eval.jsonl", "data/run10-butnot/tune.jsonl"):
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch", f], cwd=REPO_ROOT, capture_output=True).returncode == 0
        assert tracked and not git("status", "--porcelain", f), "not committed: " + f
    return git("rev-parse", "HEAD")


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


# ------------------------------------------------------------------ statistics
def wilson(k, n, z=1.959964):
    if n == 0: return [None, None]
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [(c - h) / d, (c + h) / d]


def pboot(d, level, B=10000, seed=SEED):
    rng = np.random.default_rng(seed); n = len(d)
    m = d[rng.integers(0, n, size=(B, n))].mean(axis=1); a = (100 - level) / 2
    return [float(d.mean()), float(np.percentile(m, a)), float(np.percentile(m, 100 - a))]


def cboot(d, cl, level, B=10000, seed=SEED):
    ids = sorted(set(cl)); ix = {c: i for i, c in enumerate(ids)}
    s = np.zeros(len(ids)); k = np.zeros(len(ids))
    for v, c in zip(d, cl): s[ix[c]] += v; k[ix[c]] += 1
    rng = np.random.default_rng(seed + 1); idx = rng.integers(0, len(ids), size=(B, len(ids)))
    m = s[idx].sum(axis=1) / k[idx].sum(axis=1); a = (100 - level) / 2
    return [float(d.mean()), float(np.percentile(m, a)), float(np.percentile(m, 100 - a))]


def verdict(iv, tie=0.03):
    if iv[1] > 0: return "beats"
    if iv[1] >= -tie and iv[2] <= tie: return "tie"
    return "not shown"


# ------------------------------------------------------------------ corpus / OEWN structures
class Corpus:
    def __init__(self, name, base):
        self.name = name
        self.doc_ids, self.texts, _, _ = load(base)
        self.items, units, _ = read_grammar(self.doc_ids, self.texts)
        self.labels, ldocs = registry(units)
        self.ld = dict(zip(self.labels, ldocs)); self.n = len(self.doc_ids)
        self.flat = [it for its in self.items for it in its]; self.item_doc = [d for d, its in enumerate(self.items) for _ in its]
        self._iv = None; self._lv = None

    def iv(self):
        if self._iv is None: self._iv = enc(MINILM, self.flat)
        return self._iv

    def lv(self):
        if self._lv is None: self._lv = enc(MINILM, self.labels)
        return self._lv

    def maxsim(self, parts):                 # parts: list of phrase P -> (len, n) MaxSim of "Who likes P?"
        qv = enc(MINILM, ["Who likes %s?" % p for p in parts], query=True)
        return maxsim_scores(qv, self.iv(), self.item_doc, self.n)


class Oewn:
    """Hits of an attribute against registry labels, via run10_leakage.Linker with a necessary-condition pre-filter."""
    def __init__(self):
        lemma, rel = load_oewn(); self.L = Linker(lemma, rel); self.rel = rel; self._info = {}

    def info(self, p):
        if p not in self._info:
            S, k = lookup(self.L.lemma, p, True)
            P = set().union(*[self.L.hyper.get(s, set()) for s in S]) if S else set()
            C = set()
            for s in S: C |= self.rel.get(s, {}).get("hyponym", set()) | self.rel.get(s, {}).get("instance_hyponym", set())
            self._info[p] = (S, P, C, set(forms(p)))
        return self._info[p]

    def hits(self, X, labels, prefilter=True):
        SA, PA, CA, FA = self.info(X); core, near = [], []
        for l in labels:
            SB, PB, CB, FB = self.info(l)
            if prefilter and not ((SA & SB) or ((PA | CA) & SB) or ((PB | CB) & SA) or (PA & PB) or (FA & FB)): continue
            t, ty, _ = self.L.link(X, l, True)
            if FA & FB or t == "synonym": core.append(l)
            elif t == "hyper1" or (t == "near2" and "sibling" in ty): near.append(l)
        return core, near


# ------------------------------------------------------------------ judge
class Judge:
    def __init__(self, key, model_id, rev):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        torch.set_num_threads(os.cpu_count() or 8)
        self.torch, self.key = torch, key
        self.tok = AutoTokenizer.from_pretrained(model_id, revision=rev)
        self.model = AutoModelForCausalLM.from_pretrained(model_id, revision=rev, dtype=torch.float32).eval()
        items = json.load(open(R("data", "run10-judge-items.json")))
        self.items = items
        msgs = [{"role": "system", "content": SYSTEM}]
        for e in items["fewshot"]:
            msgs += [{"role": "user", "content": self.user(e["A"], e["B"])}, {"role": "assistant", "content": e["answer"]}]
        self.prefix_msgs = msgs
        self.prefix_text = self.tok.apply_chat_template(msgs, tokenize=False)
        self.prefix_ids = self.tok(self.prefix_text, add_special_tokens=False, return_tensors="pt").input_ids
        self.yes = self.tok.encode("Yes", add_special_tokens=False); self.no = self.tok.encode("No", add_special_tokens=False)
        assert len(self.yes) == 1 and len(self.no) == 1, (self.yes, self.no)
        self.yes, self.no = self.yes[0], self.no[0]
        with torch.no_grad():
            self.cache = self.model(input_ids=self.prefix_ids, use_cache=True).past_key_values
        self.plen = self.prefix_ids.shape[1]

    @staticmethod
    def user(a, b):
        return "%s\nA: %s\nB: %s" % (QUESTION, a, b)

    def p_yes(self, a, b):
        torch = self.torch
        full = self.tok.apply_chat_template(self.prefix_msgs + [{"role": "user", "content": self.user(a, b)}], tokenize=False, add_generation_prompt=True)
        assert full.startswith(self.prefix_text)
        ids = self.tok(full[len(self.prefix_text):], add_special_tokens=False, return_tensors="pt").input_ids
        with torch.no_grad():
            out = self.model(input_ids=ids, past_key_values=self.cache, use_cache=True)
            lg = out.logits[0, -1].float()
        self.cache.crop(self.plen)
        two = torch.stack([lg[self.yes], lg[self.no]])
        return float(torch.softmax(two, 0)[0])


def load_cache(key):
    c = {}
    if os.path.exists(CACHE):
        for l in open(CACHE, encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                if r["m"] == key: c[(r["A"], r["B"])] = r["p"]
    return c


def chosen_judge():
    p = R("results", "run10-selfcheck.json")
    assert os.path.exists(p), "run the selfcheck first"
    d = json.load(open(p)); assert d.get("chosen"), "no judge passed the self-check (Z1 failed): judge arms stop here"
    return d["chosen"]


# ------------------------------------------------------------------ data and pools
def parts_of(text):
    m = BUT_RE.match(text) or DOES_RE.match(text); assert m, text
    return m.group(1), m.group(2)


def load_queries():
    ev = jl(R("data", "run10-butnot", "eval.jsonl")); tu = jl(R("data", "run10-butnot", "tune.jsonl"))
    for r in ev + tu: assert parts_of(r["text"]) == (r["X"], r["Y"])
    oids, otexts, oq, oqr = load(ORIG)
    single = [(q, Q_RE.match(t).group(1), oqr[q]) for q, t in oq.items()]
    return ev, tu, single


def all_attributes(ev, tu, single):
    return sorted({r[k] for r in ev + tu for k in ("X", "Y")} | {x for _, x, _ in single})


def build_pools(attrs, corp, ox):
    """pool[corpus][X] = dict(top10, core, near); uses no qrels."""
    out = {}
    for c in corp.values():
        xv = enc(MINILM, attrs); sim = xv @ c.lv().T
        pools = {}
        for i, X in enumerate(attrs):
            order = sorted(range(len(c.labels)), key=lambda j: (-float(sim[i, j]), j))
            top = [c.labels[j] for j in order[:10]]
            core, near = ox.hits(X, c.labels)
            pools[X] = {"top10": top, "core": core, "near": near, "cos": {c.labels[j]: float(sim[i, j]) for j in order[:10]}}
        out[c.name] = (pools, sim)
    return out


def needed_pairs(attrs, pools):
    s = set()
    for cname, (pl, _) in pools.items():
        for X in attrs:
            p = pl[X]
            for l in p["top10"]: s.add((X, l))                                        # J0 pool
            if not p["core"]:
                for l in p["near"]: s.add((X, l))                                     # JN pool (top10 + near)
    return sorted(s)


# ------------------------------------------------------------------ resolvers
def cos_of(pools_c, sim_c, attrs_ix, c, X, l):
    return float(sim_c[attrs_ix[X], c.labels.index(l)]) if l in c.labels else -1.0


class Resolvers:
    """resolve[arm][corpus][X] -> label or None."""
    def __init__(self, attrs, corp, pools, cache, xe_scores):
        self.attrs_ix = {a: i for i, a in enumerate(attrs)}; self.out = defaultdict(lambda: defaultdict(dict))
        for cname, c in corp.items():
            pl, sim = pools[cname]; lix = {l: j for j, l in enumerate(c.labels)}
            for X in attrs:
                p = pl[X]; cosf = lambda l: float(sim[self.attrs_ix[X], lix[l]])
                pool = list(dict.fromkeys(p["top10"] + p["core"] + p["near"])); nearset = set(p["near"])
                key = lambda l: (-cosf(l), lix[l])
                # N0 / core
                core = sorted(p["core"], key=key)[0] if p["core"] else None
                self.out["N0"][cname][X] = core
                # J0: judge over top-10, threshold 0.75
                pj = {l: cache[(X, l)] for l in p["top10"]}
                b = sorted(pj, key=lambda l: (-pj[l], -cosf(l), lix[l]))[0]
                self.out["J0"][cname][X] = b if pj[b] >= T_YES else None
                # JN / JN-f
                if core is not None:
                    self.out["JN"][cname][X] = core; self.out["JN-f"][cname][X] = core
                else:
                    jp = {l: cache[(X, l)] for l in dict.fromkeys(p["top10"] + p["near"])}
                    b = sorted(jp, key=lambda l: (-jp[l], -cosf(l), lix[l]))[0]
                    th = T_NEAR if b in nearset else T_YES
                    self.out["JN"][cname][X] = b if jp[b] >= th else None
                    self.out["JN-f"][cname][X] = b
                # XE / XE-abs
                xs = {l: xe_scores[(X, l)] for l in pool}
                b = sorted(xs, key=lambda l: (-xs[l], -cosf(l), lix[l]))[0]
                self.out["XE"][cname][X] = b
                self.out["XE-abs"][cname][X] = b if xs[b] >= XE_ABS else None


def hard_set(c, lx, ly, mode="not"):
    if lx is None: return None
    h = set(c.ld[lx])
    if mode == "not" and ly is not None: h -= c.ld[ly]
    return h


def rank_with(n, H, score):
    hv = np.zeros(n, bool)
    if H: hv[list(H)] = True
    return rank(n, hard=hv if H else None, score=score)


# ------------------------------------------------------------------ SN
def sn_score(setting, mx, my):
    kind, v = setting
    if kind == "lin": return mx - v * my
    return mx - 10.0 * (my >= v)


def tune_sn(c, tune, mx, my, rel_idx):
    cands = [("lin", l) for l in sorted(LAMBDAS)] + [("gate", t) for t in sorted(TAUS, reverse=True)]
    best, table = None, []
    for s in cands:
        sc = sn_score(s, mx, my)
        r1 = float(np.mean([rank(c.n, score=sc[i])[0] == rel_idx[i] for i in range(len(tune))]))
        table.append((s[0], s[1], r1))
        if best is None or r1 > best[1]: best = (s, r1)
    return best[0], best[1], table


# ------------------------------------------------------------------ stages
def selftest():
    n = 4
    assert rank(n, hard=np.array([0, 0, 1, 1], bool), score=np.array([.9, .1, .2, .3])) == [3, 2, 0, 1]
    assert rank_with(n, None, np.array([0., 0, 0, 0])) == [0, 1, 2, 3]
    d = np.array([1.0] * 80 + [0.0] * 20); iv = pboot(d, 95); assert iv[1] < 0.8 < iv[2], iv
    cl = [i % 4 for i in range(100)]; iv = cboot(d, cl, 95); assert iv[0] == 0.8
    assert verdict([0.1, 0.02, 0.2]) == "beats" and verdict([0.0, -0.02, 0.02]) == "tie" and verdict([0.0, -0.1, 0.1]) == "not shown"
    assert abs(sum(wilson(20, 24)) / 2 - 0.80) < 0.06 and wilson(20, 24)[0] < 0.65
    ox = Oewn(); labs = ["Couches", "Sofas", "Beaches", "Shores", "Chess", "Axes", "Hatchets", "Beanies", "Caps", "Wolves"]
    for X in ["Sofas", "Beaches", "Axes", "Caps"]:
        a = ox.hits(X, labs, True); b = ox.hits(X, labs, False); assert a == b, (X, a, b)
    print("hits sample:", {X: ox.hits(X, labs) for X in ["Sofas", "Beaches", "Axes"]})
    print("selftest ok")


def stage_judgetest():
    """Code-correctness test of the KV-cache path against a full uncached forward, on made-up pairs that are NOT self-check, few-shot or LIMIT items."""
    key, mid, rev = JUDGES[0]; J = Judge(key, mid, rev); torch = J.torch; rows = []
    for a, b in [("Trams", "Streetcars"), ("Owls", "Cheese"), ("Tuna", "Thunnus")]:
        p1 = J.p_yes(a, b); p2 = J.p_yes(a, b)
        full = J.tok.apply_chat_template(J.prefix_msgs + [{"role": "user", "content": J.user(a, b)}], tokenize=False, add_generation_prompt=True)
        ids = J.tok(full, add_special_tokens=False, return_tensors="pt").input_ids
        with torch.no_grad(): lg = J.model(input_ids=ids).logits[0, -1].float()
        p3 = float(torch.softmax(torch.stack([lg[J.yes], lg[J.no]]), 0)[0]); rows.append((a, b, p1, p2, p3))
        assert abs(p1 - p2) < 1e-4 and abs(p1 - p3) < 2e-3, rows[-1]
    from sentence_transformers import CrossEncoder
    xe = CrossEncoder(XE_MODEL, revision=XE_REV, device="cpu"); v = xe.predict([["Trams", "Streetcars"], ["Owls", "Cheese"]])
    assert 0 <= v.min() and v.max() <= 1, v
    print("judgetest ok", rows, "xe", v.tolist(), "yes/no ids", J.yes, J.no)


def stage_selfcheck():
    head = committed_guard(); items = json.load(open(R("data", "run10-judge-items.json")))["selfcheck"]; res = {"head": head, "attempts": [], "chosen": None}
    for key, mid, rev in JUDGES:
        t0 = time.time(); J = Judge(key, mid, rev); load_s = time.time() - t0
        rows, t1 = [], time.time()
        for it in items:
            p = J.p_yes(it["A"], it["B"])
            ok = p >= T_YES if it["answer"] == "Yes" else p <= 1 - T_YES
            rows.append({"A": it["A"], "B": it["B"], "answer": it["answer"], "p_yes": p, "correct": bool(ok)})
        k = sum(r["correct"] for r in rows)
        att = {"key": key, "model": mid, "revision": rev, "token_ids": {"Yes": J.yes, "No": J.no}, "prefix_tokens": J.plen, "load_seconds": load_s,
               "seconds_per_call": (time.time() - t1) / len(items), "correct": k, "n": len(items), "wilson95": wilson(k, len(items)), "pass": k >= 20, "items": rows}
        res["attempts"].append(att); log(key, "self-check", k, "/", len(items), "s/call %.2f" % att["seconds_per_call"])
        if att["pass"]:
            res["chosen"] = key; break
        del J
    json.dump(res, open(R("results", "run10-selfcheck.json"), "w"), indent=1)
    print("Z1", "PASS" if res["chosen"] else "FAIL", res["chosen"])


def prepare(need_judge_cache=False):
    ev, tu, single = load_queries(); attrs = all_attributes(ev, tu, single)
    corp = {"S": Corpus("S", SYN), "O": Corpus("O", ORIG)}
    ox = Oewn(); pools = build_pools(attrs, corp, ox)
    return ev, tu, single, attrs, corp, ox, pools


def stage_judge():
    head = committed_guard(); key = chosen_judge()
    ev, tu, single, attrs, corp, ox, pools = prepare()
    need = needed_pairs(attrs, pools); cache = load_cache(key)
    todo = [p for p in need if p not in cache]
    sc = json.load(open(R("results", "run10-selfcheck.json"))); spc = [a for a in sc["attempts"] if a["key"] == key][0]["seconds_per_call"]
    log("pairs needed", len(need), "cached", len(need) - len(todo), "todo", len(todo), "self-check seconds/call %.2f" % spc)
    meta = {"head": head, "judge": key, "needed": len(need), "todo_at_start": len(todo), "attributes": len(attrs)}
    cfg = [j for j in JUDGES if j[0] == key][0]; J = Judge(*cfg)
    TF = R("results", "run10-judge-time.json"); prev = json.load(open(TF))["total_seconds"] if os.path.exists(TF) else 0.0
    t0 = time.time(); done0 = len(cache); f = open(CACHE, "a", encoding="utf-8")
    for i, (a, b) in enumerate(todo):
        cache[(a, b)] = p = J.p_yes(a, b)
        f.write(json.dumps({"m": key, "A": a, "B": b, "p": p}, ensure_ascii=False) + "\n")
        if i % 200 == 199:
            f.flush(); el = time.time() - t0; per = el / (i + 1); proj = per * len(todo)
            json.dump({"total_seconds": prev + el, "note": "cumulative wall seconds of the judge stage over all sessions"}, open(TF, "w"))
            log("judge %d/%d, %.3f s/call, projected remaining %.1f h" % (i + 1, len(todo), per, per * (len(todo) - i - 1) / 3600))
            if i == 199 or i % 2000 == 1999:
                spent_prev = meta.get("spent_before_s", 0)
                if prev + per * len(todo) > BUDGET_S:
                    json.dump({**meta, "stopped": "projected cumulative judge time %.1f h > 8 h budget" % ((prev + per * len(todo)) / 3600), "s_per_call": per}, open(R("results", "run10-budget-stop.json"), "w"), indent=1)
                    f.close(); print("BUDGET STOP"); sys.exit(3)
    f.close(); log("judge done", len(cache), "pairs cached; wall %.1f min this session" % ((time.time() - t0) / 60))


def resolver_stats(c, res, parts, truth):
    """parts: list of attributes; truth: oracle label per attribute (or None)."""
    k = sum(res[x] is not None for x in parts); ok = sum(res[x] is not None and truth.get(x) is not None and c.ld[res[x]] == c.ld[truth[x]] for x in parts)
    n = len(parts)
    return {"n": n, "coverage": k / n, "abstain_rate": 1 - k / n, "accuracy_all": ok / n, "accuracy_all_wilson95": wilson(ok, n),
            "accuracy_resolved": (ok / k if k else None), "accuracy_resolved_wilson95": wilson(ok, k)}


def stage_score():
    head = committed_guard(); key = chosen_judge(); t_start = time.time()
    sc = json.load(open(R("results", "run10-selfcheck.json")))
    ev, tu, single, attrs, corp, ox, pools = prepare(); cache = load_cache(key)
    need = needed_pairs(attrs, pools); miss = [p for p in need if p not in cache]; assert not miss, "judge cache incomplete: %d pairs missing; run the judge stage" % len(miss)
    # cross-encoder scores over the shared pool (no qrels)
    from sentence_transformers import CrossEncoder
    xe = CrossEncoder(XE_MODEL, revision=XE_REV, device="cpu"); xs = {}
    for cname, (pl, _) in pools.items():
        prs = sorted({(X, l) for X in attrs for l in dict.fromkeys(pl[X]["top10"] + pl[X]["core"] + pl[X]["near"])})
        sc_ = xe.predict([list(p) for p in prs], batch_size=128, show_progress_bar=False)
        for p, v in zip(prs, sc_): xs[(cname,) + p] = float(v)
    xe_by_c = {cn: {(X, l): v for (c2, X, l), v in xs.items() if c2 == cn} for cn in corp}
    Rv = {cn: Resolvers(attrs, {cn: corp[cn]}, {cn: pools[cn]}, cache, xe_by_c[cn]) for cn in corp}
    arms_res = ["N0", "J0", "JN", "JN-f", "XE", "XE-abs"]
    # alignment (oracle labels); SHUF permutation
    oids, otexts, _, _ = load(ORIG); sids, stexts, _, _ = load(SYN); mp = alignment(oids, otexts, stexts)
    oracle = {"S": lambda x: mp.get(x) if mp.get(x) in corp["S"].ld else None, "O": lambda x: ws(x) if ws(x) in corp["O"].ld else None}
    perm = {}
    for cn, c in corp.items():
        rng = random.Random(SEED); idx = list(range(len(c.labels))); rng.shuffle(idx)
        perm[cn] = {l: c.ld[c.labels[idx[j]]] for j, l in enumerate(c.labels)}
    out = {"run": 10, "head_at_start": head, "python": platform.python_version(), "seed": SEED, "judge": key,
           "sha256": {"prereg": sha(R(PREREG)), "runner": sha(R(SELF)), "eval": sha(R("data/run10-butnot/eval.jsonl")), "tune": sha(R("data/run10-butnot/tune.jsonl")),
                      "judge_items": sha(R("data/run10-judge-items.json")), "judge_cache": sha(CACHE)},
           "selfcheck": {a["key"]: {"correct": a["correct"], "n": a["n"], "wilson95": a["wilson95"], "pass": a["pass"], "seconds_per_call": a["seconds_per_call"], "token_ids": a["token_ids"]} for a in sc["attempts"]},
           "implementation_notes": __doc__.split("Implementation details", 1)[1].split('"""')[0]}
    # ---------------- phase A: sanity bars
    S, O = corp["S"], corp["O"]
    ms_ev = {cn: (corp[cn].maxsim([r["X"] for r in ev]), corp[cn].maxsim([r["Y"] for r in ev])) for cn in corp}
    zero = np.zeros(S.n)
    def r1_of(c, rows, lab_x, lab_y, docsmap=None, score=None):
        hits = []
        for i, r in enumerate(rows):
            lx, ly = lab_x(r["X"]), lab_y(r["Y"])
            if docsmap is None: H = hard_set(c, lx, ly)
            else: H = (docsmap[lx] - docsmap[ly]) if lx is not None and ly is not None else None
            rk = rank_with(c.n, H, zero if score is None else score[i])
            hits.append(c.doc_ids[rk[0]] == r["relevant"][0])
        return float(np.mean(hits))
    Z = {"Z1": {"pass": bool(sc["chosen"]), "judge": sc["chosen"]}}
    Z["Z2_oracle_S_R1"] = {"value": r1_of(S, ev, oracle["S"], oracle["S"])}; Z["Z2_oracle_S_R1"]["pass"] = Z["Z2_oracle_S_R1"]["value"] >= 0.99
    exO = r1_of(O, ev, oracle["O"], oracle["O"]); Z["Z3_exact_O_R1"] = {"value": exO, "pass": exO >= 0.99}
    xs_ev = sorted({r["X"] for r in ev}); Z["Z3_resolver_X_accuracy_O"] = {}
    for a in arms_res:
        st = resolver_stats(O, Rv["O"].out[a]["O"], xs_ev, {x: oracle["O"](x) for x in xs_ev}); Z["Z3_resolver_X_accuracy_O"][a] = {**st, "pass": st["accuracy_all"] >= 0.95}
    rs, sims = [], []
    for s_ in range(20):
        rng = random.Random(s_); lab = sorted(S.ld); pm = lab[:]; rng.shuffle(pm); pmap = dict(zip(lab, pm)); hits = []
        for r in ev:
            lx, ly = oracle["S"](r["X"]), oracle["S"](r["Y"])
            H = list(S.ld[pmap[lx]] - S.ld[pmap[ly]]); rest = [d for d in range(S.n) if d not in H]; rng.shuffle(H); rng.shuffle(rest)
            hits.append(S.doc_ids[(H + rest)[0]] == r["relevant"][0])
        sims.append(float(np.mean(hits)))
    Z["Z4a_shuffled_random_fallback_R1"] = {"mean": float(np.mean(sims)), "max": max(sims), "pass": max(sims) <= 0.06}
    out["sanity_phase_A"] = Z
    failed = [k for k, v in Z.items() if (isinstance(v, dict) and "pass" in v and not v["pass"])] + \
             ["Z3:" + a for a, v in Z["Z3_resolver_X_accuracy_O"].items() if not v["pass"]]
    out["phase_A_failed"] = failed
    json.dump(out, open(R("results", "run10-results.json"), "w"), indent=1)
    log("phase A:", "ALL PASS" if not failed else "FAILED " + str(failed))
    if failed:
        print("STOP: sanity bar(s) failed:", failed); sys.exit(2)
    # ---------------- phase B
    # SN tuning on tune.jsonl, S corpus
    rel_idx = lambda c, rows: [c.doc_ids.index(r["relevant"][0]) for r in rows]
    mtx, mty = S.maxsim([r["X"] for r in tu]), S.maxsim([r["Y"] for r in tu])
    setting, tr1, table = tune_sn(S, tu, mtx, mty, rel_idx(S, tu))
    out["SN"] = {"setting": setting, "tune_R1": tr1, "tune_table": table}; log("SN setting", setting, "tune R@1 %.3f" % tr1)
    strata = {"all": lambda r: True, "U": lambda r: r["stratum"] == "U", "L": lambda r: r["stratum"] == "L", "Uc": lambda r: r["substratum"] == "Uc", "Um": lambda r: r["substratum"] == "Um"}
    masks = {k: np.array([f(r) for r in ev]) for k, f in strata.items()}
    per = {}; stats = {}
    for cn, c in corp.items():
        mx, my = ms_ev[cn]; relev = rel_idx(c, ev)
        def ranks_for(fun):
            return [fun(i, r) for i, r in enumerate(ev)]
        def mk(sc_fn, labs_fn):
            res = []
            for i, r in enumerate(ev):
                lx, ly = labs_fn(r["X"]), labs_fn(r["Y"]); H = hard_set(c, lx, ly) if lx is not None else None
                res.append(rank_with(c.n, H, sc_fn(i)))
            return res
        sn_s = lambda i: sn_score(setting, mx[i], my[i])
        arms = {"SN": [rank(c.n, score=sn_s(i)) for i in range(len(ev))],
                "SN-untuned(lambda=1)": [rank(c.n, score=mx[i] - my[i]) for i in range(len(ev))]}
        for a in arms_res: arms[a] = mk(sn_s, lambda x, a=a, cn=cn: Rv[cn].out[a][cn][x])
        arms["ORACLE"] = mk(sn_s, oracle[cn])
        shuf = []
        for i, r in enumerate(ev):
            lx, ly = oracle[cn](r["X"]), oracle[cn](r["Y"]); H = (perm[cn][lx] - perm[cn][ly]) if lx and ly else None
            shuf.append(rank_with(c.n, H, sn_s(i)))
        arms["SHUF"] = shuf
        per[cn] = {a: {"R1": np.array([rk[0] == relev[i] for i, rk in enumerate(v)], float), "R2": np.array([relev[i] in rk[:2] for i, rk in enumerate(v)], float),
                       "MRR": np.array([1.0 / (rk.index(relev[i]) + 1) for i, rk in enumerate(v)])} for a, v in arms.items()}
        stats[cn] = {a: {sn: {m: {"mean": float(per[cn][a][m][mask].mean()), "ci95": pboot(per[cn][a][m][mask], 95)[1:]} for m in ("R1", "R2", "MRR")} for sn, mask in masks.items()} for a in arms}
        # resolver diagnostics (parts X and Y separately, eval attributes)
        xs_, ys_ = sorted({r["X"] for r in ev}), sorted({r["Y"] for r in ev})
        for a in arms_res:
            stats[cn][a]["resolver_X"] = resolver_stats(c, Rv[cn].out[a][cn], xs_, {x: oracle[cn](x) for x in xs_})
            stats[cn][a]["resolver_Y"] = resolver_stats(c, Rv[cn].out[a][cn], ys_, {x: oracle[cn](x) for x in ys_})
            for sn in ("U", "L"):
                pxs = sorted({r["X"] for r in ev if strata[sn](r)}); stats[cn][a]["resolver_X_" + sn] = resolver_stats(c, Rv[cn].out[a][cn], pxs, {x: oracle[cn](x) for x in pxs})
    out["eval_stats"] = stats
    # comparisons on S
    cl = [r["relevant"][0] for r in ev]; P = {}
    def cmp(a, b, stratum, level):
        d = per["S"][a]["R1"] - per["S"][b]["R1"]; m = masks[stratum]
        q = pboot(d[m], level); c_ = cboot(d[m], [x for x, k in zip(cl, m) if k], level)
        return {"A": a, "B": b, "stratum": stratum, "n": int(m.sum()), "level": level, "diff_R1": q[0], "ci_query": q[1:], "ci_cluster_by_relevant_doc": c_[1:],
                "verdict": verdict(q), "verdict_cluster": verdict(c_), "note": ("beats at query level only" if verdict(q) == "beats" and verdict(c_) != "beats" else "")}
    primaries = {"P1": ("JN", "SN", "U"), "P2a": ("JN", "XE-abs", "U"), "P2b": ("JN-f", "XE", "U"), "P3": ("JN", "J0", "all")}
    for k, (a, b, s_) in primaries.items(): P[k] = cmp(a, b, s_, 98.75)
    out["primary"] = P
    out["context_comparisons"] = {k: {s_: cmp(a, b, s_, 95) for s_ in strata} for k, (a, b, _) in primaries.items()}
    out["context_comparisons"]["P3_on_U_safety"] = cmp("JN", "J0", "U", 95)
    out["context_comparisons"]["ORACLE_vs_SN"] = {s_: cmp("ORACLE", "SN", s_, 95) for s_ in strata}
    out["Z4b"] = {"SN_minus_SHUF": cmp("SN", "SHUF", "all", 95)}; out["Z4b"]["pass"] = out["Z4b"]["SN_minus_SHUF"]["verdict"] == "beats"
    # O corpus comparisons (control, no renaming), same arms
    out["control_O_primary_like"] = {k: {**{"A": a, "B": b}, "diff_R1_all": pboot(per["O"][a]["R1"] - per["O"][b]["R1"], 95)} for k, (a, b, _) in primaries.items()}
    # ---------------- secondary: single-attribute queries on S (seen data)
    sing = {}
    qs = [s_[1] for s_ in single]; rels_single = [{S.doc_ids.index(d) for d in s_[2]} for s_ in single]
    qtext = ["Who likes %s?" % x for x in qs]
    qv = enc(MINILM, qtext, query=True); ms1 = maxsim_scores(qv, S.iv(), S.item_doc, S.n)
    tier_u = {}
    ox_ = ox
    for a_, s_ in mp.items():
        t = ox_.L.link(a_, s_, True)[0] or "not_linked"; tier_u[a_] = "U" if t == "not_linked" else "L"
    def rec2(rk, rel):
        return [len(set(rk[:k]) & rel) / len(rel) for k in (1, 2)]
    def sing_arm(fun):
        rk = [fun(i, x) for i, x in enumerate(qs)]; v = np.array([rec2(r_, rel) for r_, rel in zip(rk, rels_single)]); return v
    arms_s = {"MaxSim-MiniLM": lambda i, x: rank(S.n, score=ms1[i])}
    for a in arms_res: arms_s[a] = (lambda i, x, a=a: rank_with(S.n, S.ld[Rv["S"].out[a]["S"][x]] if Rv["S"].out[a]["S"][x] else None, ms1[i]))
    arms_s["ORACLE"] = lambda i, x: rank_with(S.n, S.ld[oracle["S"](x)] if oracle["S"](x) else None, ms1[i])
    um = np.array([tier_u.get(x) == "U" for x in qs])
    for a, fun in arms_s.items():
        v = sing_arm(fun); d = {"R@1": float(v[:, 0].mean()), "R@2": float(v[:, 1].mean()), "R@2_ci95": pboot(v[:, 1], 95)[1:], "R@2_U": float(v[um, 1].mean()), "R@2_L": float(v[~um, 1].mean()), "n_U": int(um.sum())}
        if a in arms_res or a == "ORACLE":
            res_ = Rv["S"].out[a]["S"] if a in arms_res else {x: oracle["S"](x) for x in qs}
            ok = [res_[x] is not None and S.ld[res_[x]] == rel for x, rel in zip(qs, rels_single)]; kk = [res_[x] is not None for x in qs]
            d.update({"resolver_accuracy_all": float(np.mean(ok)), "coverage": float(np.mean(kk)), "abstain_rate": 1 - float(np.mean(kk)),
                      "resolver_accuracy_resolved": (sum(ok) / sum(kk) if sum(kk) else None), "resolver_accuracy_U": float(np.mean(np.array(ok)[um])), "resolver_accuracy_L": float(np.mean(np.array(ok)[~um]))})
        sing[a] = d
    out["secondary_single_S_seen"] = sing
    # judge diagnostics (p_yes distribution on tune attributes; diagnostic only)
    tun_attrs = sorted({r[k] for r in tu for k in ("X", "Y")}); pv = [cache[(X, l)] for X in tun_attrs for l in pools["S"][0][X]["top10"]]
    out["judge_pyes_hist_tune_S"] = np.histogram(pv, bins=10, range=(0, 1))[0].tolist()
    out["judge_calls_cached"] = len(cache); out["score_seconds"] = time.time() - t_start
    json.dump(out, open(R("results", "run10-results.json"), "w"), indent=1)
    with gzip.open(R("results", "run10-perquery.json.gz"), "wt") as f:
        json.dump({cn: {a: {m: v[m].tolist() for m in ("R1", "R2", "MRR")} for a, v in per[cn].items()} for cn in per}, f)
    log("scored; wrote results/run10-results.json"); 
    print(json.dumps({"primary": {k: {x: v[x] for x in ("diff_R1", "ci_query", "verdict", "n")} for k, v in P.items()}}, indent=1))


def main():
    st = sys.argv[1:2]
    if st == ["selftest"]: return selftest()
    {"judgetest": stage_judgetest, "selfcheck": stage_selfcheck, "judge": stage_judge, "score": stage_score}[st[0]]()


if __name__ == "__main__":
    main()
