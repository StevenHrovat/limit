"""Run 11 runner: the rotation-vII method, strictly by docs/run11-preregistration.md.  Stages (each refuses to start unless the pre-registration and this file are committed):

  python code/run11_arms.py selftest      # synthetic checks only (complex transport, phase decode, ranking, bootstrap); no run 11 data scored
  python code/run11_arms.py tune          # tune.jsonl ONLY (S corpus): Z5t (SN reproduction on tune), grid over the rotation-vII parameters, RV+E's r_emb;
                                          # writes results/run11-tune.json and data/run11-params.json (to be committed before scoring)
  python code/run11_arms.py score         # eval.jsonl, run once (refuses if results/run11-results.json exists): phase A bars, then every arm once; writes results

The method (docs/vII-definition-v1.md, v1.1 addendum; parameters P1-P9 settled by Moin on tune only, see the pre-registration):
 * A route from a query phrase (input form) to a registry label is a chain of steps; each step is the complex factor r * exp(i * (phi(next) - phi(current))).
   Every node has a phase; a registry label k of K has phi = 2*pi*k/K (P3), the input form has phi = 0, an OEWN synset a fixed hash phase.
   The product telescopes: arg(z) = phi(target label) exactly (lossless transport), |z| = prod r (decay). The label of a route is DECODED from arg(z).
 * Step types and moduli (P1/P2): lookup of the whole phrase in OEWN (r = 1, not a meaning step), head-word step (modifier dropped, r_head), synonym step
   (same synset, different string, r_syn), hypernym/hyponym hop (r_hyp each). Routes go up from the query side to a common ancestor and down to the label
   side (tree order, at most D hops; P4). Identical normalised forms: the empty route, |z| = 1, no step.
 * Integer count of a route = number of meaning steps (head + synonym + hops); reported as a diagnostic.
 * "But not" (P6, Steven 2026-12-10): a DIRECT LINK. The Y phrase gets its own route to the label it excludes; the not-step hooks straight onto that label
   (no phase change: it stays the excluded label), carries the tag "not" and its own modulus r_not < 1.
 * Document score: s(d) = A_X(d) * (1 - N_Y(d)), A_X(d) = max |z| of X-routes whose decoded label d holds, N_Y(d) = max |z_not| likewise; routes below theta
   are dropped (abstain, P9). Ranking: s(d) descending, then the frozen run 10 SN score, then corpus order (so an abstaining query is ranked exactly as SN).
"""
import gzip, hashlib, itertools, json, math, os, platform, random, subprocess, sys, time
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

import run10_arms as R10
from run10_arms import Corpus, Oewn, build_pools, hard_set, rank_with, sn_score, tune_sn, wilson, verdict, parts_of
from run9_synonyms import MINILM, ORIG, SYN, enc, jl, load, alignment, ws, rank
from run10_leakage import forms, lookup
from dmp_layered.data import REPO_ROOT

SEED = 11
PREREG = "docs/run11-preregistration.md"
SELF = "code/run11_arms.py"
PARAMS = "data/run11-params.json"
RES = "results/run11-results.json"
R = lambda *p: os.path.join(REPO_ROOT, *p)
TWO_PI = 2 * math.pi
log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)

GRID = {"D": [1, 2], "theta": [0.0, 0.25, 0.5], "r_not": [0.5, 0.9, 0.99], "r_syn": [0.99, 0.95, 0.9], "r_hyp": [0.9, 0.7, 0.5, 0.3], "r_head": [0.9, 0.7, 0.5, 0.3]}
# preference order for ties on tune R@1 (pre-registered): D ascending, then theta descending, then the listed order of each r grid (larger first)
GRID_EMB = [0.9, 0.7, 0.5, 0.3]
RUN10_SN = ("lin", 0.25)


# ------------------------------------------------------------------ guards
def git(*a):
    return subprocess.run(["git", *a], cwd=REPO_ROOT, capture_output=True, text=True).stdout.strip()


def committed_guard(extra=()):
    for f in (PREREG, SELF, "code/run10_arms.py", "data/run10-butnot/eval.jsonl", "data/run10-butnot/tune.jsonl") + tuple(extra):
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch", f], cwd=REPO_ROOT, capture_output=True).returncode == 0
        assert tracked and not git("status", "--porcelain", f), "not committed: " + f
    return git("rev-parse", "HEAD")


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def pboot(d, level, seed=SEED):
    return R10.pboot(d, level, seed=seed)


def cboot(d, cl, level, seed=SEED):
    return R10.cboot(d, cl, level, seed=seed)


# ------------------------------------------------------------------ the complex step (the core mechanism)
def node_phase(node, K, lab_ix):
    kind, v = node
    if kind == "form": return 0.0
    if kind == "label": return TWO_PI * lab_ix[v] / K
    h = int(hashlib.sha256(("syn:" + v).encode()).hexdigest()[:12], 16)
    return TWO_PI * (h / float(1 << 48))


def route_z(nodes, moduli, K, lab_ix):
    """nodes: [n0, n1, ..., nk]; moduli: [r1..rk] for the k steps.  z = prod r_j * exp(i (phi_j - phi_{j-1}))."""
    z = complex(1.0, 0.0); ph = [node_phase(n, K, lab_ix) for n in nodes]
    for j, r in enumerate(moduli):
        z *= r * complex(math.cos(ph[j + 1] - ph[j]), math.sin(ph[j + 1] - ph[j]))
    return z


def decode(z, K):
    a = math.atan2(z.imag, z.real) % TWO_PI
    return int(round(a * K / TWO_PI)) % K


# ------------------------------------------------------------------ OEWN routes
class RouteNet:
    """For every phrase: entry synsets (with head flag) and ancestors up to 2 hops with a parent pointer; inverse index over registry labels."""
    def __init__(self, ox):
        self.ox = ox; self.lemma = ox.L.lemma; self.hyper = ox.L.hyper; self._ent = {}

    def entry(self, p):
        if p not in self._ent:
            S, kind = lookup(self.lemma, p, True)
            h = 1 if kind == "head" else 0
            anc = {}                                            # synset -> (ups, entry synset, path of synsets from entry to it)
            for s in sorted(S):
                if s not in anc or anc[s][0] > 0: anc[s] = (0, s, (s,))
            frontier = [(s, (s,)) for s in sorted(S)]
            for up in (1, 2):
                nxt = []
                for s, path in frontier:
                    for t in sorted(self.hyper.get(s, ())):
                        if t not in anc: anc[t] = (up, path[0], path + (t,)); nxt.append((t, path + (t,)))
                frontier = nxt
            self._ent[p] = (h, anc)
        return self._ent[p]

    def index(self, labels):
        inv = defaultdict(list)
        for l in labels:
            h, anc = self.entry(l)
            for c, (b, s1, path) in anc.items(): inv[c].append((l, b, h, path))
        fm = defaultdict(set)
        for l in labels:
            for f in forms(l): fm[f].add(l)
        return inv, fm

    def routes(self, X, inv, fm):
        """{label: {vector (n_head, n_syn, n_hyp): witness}}; witness = list of nodes; Pareto-pruned later by the modulus."""
        out = defaultdict(dict)
        for f in forms(X):
            for l in fm.get(f, ()): out[l][(0, 0, 0)] = ("identity",)
        hX, anc = self.entry(X)
        for c, (a, s0, pX) in anc.items():
            for (l, b, hl, pl) in inv.get(c, ()):
                if a + b > 2: continue
                v = (hX + hl, 1 if a + b == 0 else 0, a + b)
                if l in out and (0, 0, 0) in out[l]: continue
                if v not in out[l]: out[l][v] = ("path", hX, hl, pX, tuple(reversed(pl)))
        return out


def modulus(v, p):
    nh, ns, nk = v
    return (p["r_head"] ** nh) * (p["r_syn"] ** ns) * (p["r_hyp"] ** nk)


def best_route(rts, p, D):
    """rts: {vector: witness} for one (X, label). Best vector by modulus among those with n_hyp <= D; ties: fewer steps, then vector order."""
    c = [(modulus(v, p), -sum(v), v) for v in rts if v[2] <= D]
    if not c: return None
    m, _, v = max(c, key=lambda t: (t[0], t[1], tuple(-x for x in t[2])))
    return m, v


def witness_nodes(X, l, v, w, p):
    """Turn a witness into explicit nodes and step moduli (for the complex product).  Moduli multiply to modulus(v, p)."""
    if w[0] == "identity": return [("form", X), ("label", l)], [1.0]
    _, hX, hl, pX, pDown = w
    nodes = [("form", X)] + [("syn", s) for s in pX] + [("syn", s) for s in pDown[1:]] + [("label", l)]
    mods = [p["r_head"] if hX else 1.0] + [p["r_hyp"]] * (len(pX) - 1 + len(pDown) - 1)
    last = (p["r_head"] if hl else 1.0) * (p["r_syn"] if v[2] == 0 else 1.0)
    return nodes, mods + [last]


# ------------------------------------------------------------------ scoring one arm
class RV:
    """The rotation-vII arm family on one corpus.  variant in {RV, RV-noNot, RV-noH, RV-flat, RV+E}."""
    def __init__(self, c, net, attrs, sim, attrs_ix):
        self.c = c; self.K = len(c.labels); self.lab_ix = {l: j for j, l in enumerate(c.labels)}
        self.inv, self.fm = net.index(c.labels); self.net = net
        self.rts = {X: net.routes(X, self.inv, self.fm) for X in attrs}
        self.sim = sim; self.attrs_ix = attrs_ix
        self.doc_labels = defaultdict(set)
        for l, ds in c.ld.items():
            for d in ds: self.doc_labels[d].add(l)
        self.label_docs = {l: sorted(ds) for l, ds in c.ld.items()}
        self.transport_log = {"routes": 0, "decode_ok": 0, "mod_err_max": 0.0}

    def amplitudes(self, X, p, D, variant, check=False):
        """{label: |z|} of the best route per label decoded from the phase, after the theta cut."""
        amp = {}
        for l, rv in self.rts[X].items():
            br = best_route(rv, p, D)
            if br is None: continue
            m, v = br
            if variant == "RV-flat": m = 1.0
            if check:
                pp = {k: (1.0 if variant == "RV-flat" else p[k]) for k in ("r_head", "r_syn", "r_hyp")}
                nodes, mods = witness_nodes(X, l, v, rv[v], pp)
                z = route_z(nodes, mods, self.K, self.lab_ix); k = decode(z, self.K)
                self.transport_log["routes"] += 1; self.transport_log["decode_ok"] += int(self.c.labels[k] == l)
                self.transport_log["mod_err_max"] = max(self.transport_log["mod_err_max"], abs(abs(z) - m), abs(np.prod(mods) - m))
                l_dec = self.c.labels[k]                     # the label is read from the phase; the modulus stays the exact product
            else:
                l_dec = l
            if m >= p["theta"] and m > 0: amp[l_dec] = max(amp.get(l_dec, 0.0), m)
        if variant == "RV+E":
            i = self.attrs_ix[X]; row = self.sim[i]
            for j in np.argsort(-row, kind="stable")[:10]:
                l = self.c.labels[j]; m = p["r_emb"] * max(float(row[j]), 0.0)
                if check:
                    z = route_z([("form", X), ("label", l)], [m], self.K, self.lab_ix); k = decode(z, self.K)
                    self.transport_log["routes"] += 1; self.transport_log["decode_ok"] += int(self.c.labels[k] == l)
                if m >= p["theta"] and m > 0: amp[l] = max(amp.get(l, 0.0), m)
        return amp

    def _vec(self, X):
        if not hasattr(self, "_vc"): self._vc = {}
        if X not in self._vc:
            li, V = [], []
            for l, rv in self.rts[X].items():
                for v in rv: li.append(self.lab_ix[l]); V.append(v)
            self._vc[X] = (np.array(li, int), np.array(V, float).reshape(-1, 3))
        return self._vc[X]

    def amp_dense(self, X, p, D, variant):
        li, V = self._vec(X); a = np.zeros(self.K)
        if len(li):
            ok = V[:, 2] <= D
            m = np.ones(ok.sum()) if variant == "RV-flat" else (p["r_head"] ** V[ok, 0]) * (p["r_syn"] ** V[ok, 1]) * (p["r_hyp"] ** V[ok, 2])
            np.maximum.at(a, li[ok], m)
        if variant == "RV+E":
            row = self.sim[self.attrs_ix[X]]
            for j in np.argsort(-row, kind="stable")[:10]: a[j] = max(a[j], p["r_emb"] * max(float(row[j]), 0.0))
        a[a < p["theta"]] = 0.0
        return a

    def counts(self, X, p, D):
        out = []
        for l, rv in self.rts[X].items():
            br = best_route(rv, p, D)
            if br and br[0] >= p["theta"]: out.append(sum(br[1]))
        return out

    def LD(self):
        if not hasattr(self, "_LD"):
            self._LD = np.zeros((self.K, self.c.n))
            for l, ds in self.label_docs.items(): self._LD[self.lab_ix[l], ds] = 1.0
        return self._LD

    def doc_scores_fast(self, X, Y, p, variant):
        D = 0 if variant == "RV-noH" else p["D"]; LD = self.LD()
        ax = self.amp_dense(X, p, D, variant); sx = (ax[:, None] * LD).max(0)
        if variant == "RV-noNot": return sx, ax, None
        ay = self.amp_dense(Y, p, D, variant); r_not = 1.0 if variant == "RV-flat" else p["r_not"]
        ny = (r_not * ay[:, None] * LD).max(0)
        return sx * (1.0 - ny), ax, ay

    def top_dense(self, a, X):
        if not a.any(): return None
        i = self.attrs_ix[X]; js = np.flatnonzero(a == a.max())
        return self.c.labels[sorted(js, key=lambda j: (-float(self.sim[i, j]), j))[0]]

    def doc_scores(self, X, Y, p, variant, check=False):
        D = 0 if variant == "RV-noH" else p["D"]
        ax = self.amplitudes(X, p, D, variant, check)
        sx = np.zeros(self.c.n)
        for l, m in ax.items():
            for d in self.label_docs[l]: sx[d] = max(sx[d], m)
        if variant == "RV-noNot": return sx, ax, {}
        ay = self.amplitudes(Y, p, D, variant, check)
        r_not = 1.0 if variant == "RV-flat" else p["r_not"]
        ny = np.zeros(self.c.n)
        for l, m in ay.items():                       # the not-step: direct link onto the excluded label (no rotation), modulus r_not
            for d in self.label_docs[l]: ny[d] = max(ny[d], r_not * m)
        return sx * (1.0 - ny), ax, ay

    def top_label(self, amp, X):
        if not amp: return None
        i = self.attrs_ix[X]
        return sorted(amp, key=lambda l: (-amp[l], -float(self.sim[i, self.lab_ix[l]]), self.lab_ix[l]))[0]


def rank_rv(s, sn):
    n = len(s)
    return list(np.lexsort([np.arange(n), -sn, -s]))


def r1_rows(c, rows, rankings):
    rel = [c.doc_ids.index(r["relevant"][0]) for r in rows]
    return np.array([rk[0] == rel[i] for i, rk in enumerate(rankings)], float), rel


# ------------------------------------------------------------------ stages
def setup():
    ev, tu, single = R10.load_queries(); attrs = R10.all_attributes(ev, tu, single)
    corp = {"S": Corpus("S", SYN), "O": Corpus("O", ORIG)}
    ox = Oewn(); pools = build_pools(attrs, corp, ox); net = RouteNet(ox)
    ai = {a: i for i, a in enumerate(attrs)}
    return ev, tu, attrs, corp, ox, pools, net, ai


def selftest():
    labs = ["a", "b", "c", "d", "e"]; K = 5; ix = {l: i for i, l in enumerate(labs)}
    for t in labs:
        nodes = [("form", "X"), ("syn", "s1"), ("syn", "s2"), ("label", t)]; mods = [0.9, 0.5, 0.95]
        z = route_z(nodes, mods, K, ix)
        assert labs[decode(z, K)] == t and abs(abs(z) - 0.9 * 0.5 * 0.95) < 1e-12
    K = 2000; ix = {str(k): k for k in range(K)}
    for k in range(0, K, 7):
        z = route_z([("form", "X")] + [("syn", "n%d" % j) for j in range(6)] + [("label", str(k))], [0.7] * 7, K, ix)
        assert decode(z, K) == k
    n = 5; s = np.zeros(n); sn = np.array([.1, .5, .3, .5, .2])
    assert rank_rv(s, sn) == rank(n, score=sn)                    # zero RV score -> exactly the SN ranking
    s[4] = 0.3; assert rank_rv(s, sn)[0] == 4
    p = {"r_head": .5, "r_syn": .9, "r_hyp": .7}
    assert abs(modulus((1, 0, 2), p) - .5 * .49) < 1e-12 and best_route({(0, 1, 0): 0, (0, 0, 1): 0}, p, 2)[1] == (0, 1, 0)
    assert best_route({(0, 0, 2): 0}, p, 1) is None
    ox = Oewn(); net = RouteNet(ox); inv, fm = net.index(["Churches", "Sofas", "Wolves", "Chess"])
    r = net.routes("Cathedrals", inv, fm); print("Cathedrals ->", {l: sorted(v) for l, v in r.items()})
    r = net.routes("Couches", inv, fm); print("Couches ->", {l: sorted(v) for l, v in r.items()})
    assert (0, 1, 0) in net.routes("Couches", inv, fm).get("Sofas", {})
    print("selftest ok")


def score_arm(rv, rows, p, variant, sn_rows, check=False):
    """Fast dense path for the ranking; with check=True the explicit complex routes are also built and must give the same document scores (Z6)."""
    ranks, abst = [], {"X": [], "Y": []}; tops = {"X": [], "Y": []}
    for i, r in enumerate(rows):
        s, axd, ayd = rv.doc_scores_fast(r["X"], r["Y"], p, variant)
        if check:
            s2, _, _ = rv.doc_scores(r["X"], r["Y"], p, variant, True)
            rv.transport_log["score_err_max"] = max(rv.transport_log.get("score_err_max", 0.0), float(np.abs(s - s2).max()))
        ax = {rv.c.labels[j]: axd[j] for j in np.flatnonzero(axd)}; ay = {} if ayd is None else {rv.c.labels[j]: ayd[j] for j in np.flatnonzero(ayd)}
        ranks.append(rank_rv(s, sn_rows[i])); abst["X"].append(not ax); abst["Y"].append(not ay if variant != "RV-noNot" else None)
        tops["X"].append(rv.top_dense(axd, r["X"])); tops["Y"].append(rv.top_dense(ayd, r["Y"]) if ayd is not None else None)
    return ranks, abst, tops


def stage_tune():
    head = committed_guard(); t0 = time.time()
    ev, tu, attrs, corp, ox, pools, net, ai = setup(); S = corp["S"]
    out = {"run": 11, "stage": "tune", "head_at_start": head, "seed": SEED, "n_tune": len(tu)}
    # Z5t: SN reproduction on tune (run 10 tune table)
    mtx, mty = S.maxsim([r["X"] for r in tu]), S.maxsim([r["Y"] for r in tu])
    rel = [S.doc_ids.index(r["relevant"][0]) for r in tu]
    setting, tr1, table = tune_sn(S, tu, mtx, mty, rel)
    old = json.load(open(R("results", "run10-results.json")))["SN"]
    z5t = {"setting": list(setting), "tune_R1": tr1, "run10_setting": old["setting"], "run10_tune_R1": old["tune_R1"],
           "pass": list(setting) == list(old["setting"]) and abs(tr1 - old["tune_R1"]) < 1e-12 and [list(t) for t in table] == [list(t) for t in old["tune_table"]]}
    out["Z5t_SN_reproduction_tune"] = z5t; log("Z5t", z5t["pass"], setting, tr1)
    if not z5t["pass"]:
        json.dump(out, open(R("results", "run11-tune.json"), "w"), indent=1); print("STOP: Z5t failed"); sys.exit(2)
    sn = [sn_score(setting, mtx[i], mty[i]) for i in range(len(tu))]
    sim = pools["S"][1]; rv = RV(S, net, attrs, sim, ai)
    keys = list(GRID); grid = []
    for D in sorted(GRID["D"]):
        for th in sorted(GRID["theta"], reverse=True):
            for combo in itertools.product(GRID["r_not"], GRID["r_syn"], GRID["r_hyp"], GRID["r_head"]):
                grid.append(dict(D=D, theta=th, r_not=combo[0], r_syn=combo[1], r_hyp=combo[2], r_head=combo[3]))
    table, best = [], None
    for g in grid:
        rk, _, _ = score_arm(rv, tu, g, "RV", sn); r1 = float(np.mean([k[0] == rel[i] for i, k in enumerate(rk)]))
        table.append({**g, "R1": r1})
        if best is None or r1 > best[1]: best = (g, r1)
    out["grid_size"] = len(grid); out["RV_best"] = {"params": best[0], "tune_R1": best[1]}
    out["RV_tune_table"] = table
    log("RV best", best)
    pE, bestE, tabE = dict(best[0]), None, []
    for e in GRID_EMB:
        g = {**pE, "r_emb": e}; rk, _, _ = score_arm(rv, tu, g, "RV+E", sn); r1 = float(np.mean([k[0] == rel[i] for i, k in enumerate(rk)]))
        tabE.append({"r_emb": e, "R1": r1})
        if bestE is None or r1 > bestE[1]: bestE = (e, r1)
    out["RVE_best"] = {"r_emb": bestE[0], "tune_R1": bestE[1]}; out["RVE_tune_table"] = tabE
    sn_r1 = float(np.mean([rank(S.n, score=sn[i])[0] == rel[i] for i in range(len(tu))]))
    out["SN_tune_R1"] = sn_r1
    for v in ("RV-noNot", "RV-noH", "RV-flat"):
        rk, _, _ = score_arm(rv, tu, best[0], v, sn); out.setdefault("ablations_tune_R1", {})[v] = float(np.mean([k[0] == rel[i] for i, k in enumerate(rk)]))
    out["tune_seconds"] = time.time() - t0
    json.dump(out, open(R("results", "run11-tune.json"), "w"), indent=1)
    params = {"frozen_on": "tune.jsonl (S corpus, R@1), by code/run11_arms.py tune; chosen by Moin's pre-registered grid and tie order, not by Steven",
              "RV": best[0], "RV+E": {**best[0], "r_emb": bestE[0]}, "SN": list(setting), "tune_R1": {"RV": best[1], "RV+E": bestE[1], "SN": sn_r1}}
    json.dump(params, open(R(PARAMS), "w"), indent=1)
    print(json.dumps({k: out[k] for k in ("Z5t_SN_reproduction_tune", "RV_best", "RVE_best", "SN_tune_R1", "ablations_tune_R1")}, indent=1))


def stage_score():
    assert not os.path.exists(R(RES)), "eval already scored once: " + RES
    head = committed_guard((PARAMS,)); t0 = time.time()
    P = json.load(open(R(PARAMS)))
    ev, tu, attrs, corp, ox, pools, net, ai = setup()
    old = json.load(gzip.open(R("results", "run10-perquery.json.gz")))
    oids, otexts, _, _ = load(ORIG); sids, stexts, _, _ = load(SYN); mp = alignment(oids, otexts, stexts)
    oracle = {"S": lambda x: mp.get(x) if mp.get(x) in corp["S"].ld else None, "O": lambda x: ws(x) if ws(x) in corp["O"].ld else None}
    out = {"run": 11, "head_at_start": head, "python": platform.python_version(), "seed": SEED, "params": P,
           "sha256": {"prereg": sha(R(PREREG)), "runner": sha(R(SELF)), "params": sha(R(PARAMS)), "eval": sha(R("data/run10-butnot/eval.jsonl")),
                      "tune": sha(R("data/run10-butnot/tune.jsonl")), "oewn": sha(R("cache", "oewn", "english-wordnet-2025.xml.gz"))}}
    strata = {"all": lambda r: True, "U": lambda r: r["stratum"] == "U", "L": lambda r: r["stratum"] == "L", "Uc": lambda r: r["substratum"] == "Uc", "Um": lambda r: r["substratum"] == "Um"}
    masks = {k: np.array([f(r) for r in ev]) for k, f in strata.items()}
    cl = [r["relevant"][0] for r in ev]
    setting = tuple(P["SN"]); assert setting == RUN10_SN
    per, diag, Z = {}, {}, {}
    rvs = {}
    for cn, c in corp.items():
        mx, my = c.maxsim([r["X"] for r in ev]), c.maxsim([r["Y"] for r in ev])
        sn = [sn_score(setting, mx[i], my[i]) for i in range(len(ev))]
        pl, sim = pools[cn]; lix = {l: j for j, l in enumerate(c.labels)}
        arms = {"SN": [rank(c.n, score=sn[i]) for i in range(len(ev))]}
        def n0(X):
            p = pl[X]; return sorted(p["core"], key=lambda l: (-float(sim[ai[X], lix[l]]), lix[l]))[0] if p["core"] else None
        arms["N0"] = [rank_with(c.n, hard_set(c, n0(r["X"]), n0(r["Y"])) if n0(r["X"]) is not None else None, sn[i]) for i, r in enumerate(ev)]
        arms["ORACLE"] = [rank_with(c.n, hard_set(c, oracle[cn](r["X"]), oracle[cn](r["Y"])) if oracle[cn](r["X"]) is not None else None, sn[i]) for i, r in enumerate(ev)]
        rng = random.Random(10); idx = list(range(len(c.labels))); rng.shuffle(idx)          # run 10's SHUF permutation (seed 10), for reproduction
        perm = {l: c.ld[c.labels[idx[j]]] for j, l in enumerate(c.labels)}
        arms["SHUF"] = [rank_with(c.n, (perm[oracle[cn](r["X"])] - perm[oracle[cn](r["Y"])]) if oracle[cn](r["X"]) and oracle[cn](r["Y"]) else None, sn[i]) for i, r in enumerate(ev)]
        rv = RV(c, net, attrs, sim, ai); rvs[cn] = rv; diag[cn] = {}
        for v in ("RV", "RV-noNot", "RV-noH", "RV-flat", "RV+E"):
            p = P["RV+E"] if v == "RV+E" else P["RV"]
            rk, ab, tops = score_arm(rv, ev, p, v, sn, check=True); arms[v] = rk
            okX = [t is not None and oracle[cn](r["X"]) is not None and c.ld[t] == c.ld[oracle[cn](r["X"])] for t, r in zip(tops["X"], ev)]
            dd = {"abstain_X": float(np.mean(ab["X"])), "abstain_X_U": float(np.mean(np.array(ab["X"])[masks["U"]])), "abstain_X_L": float(np.mean(np.array(ab["X"])[masks["L"]])),
                  "resolver_X_accuracy_all": float(np.mean(okX)), "resolver_X_accuracy_U": float(np.mean(np.array(okX)[masks["U"]])), "resolver_X_accuracy_L": float(np.mean(np.array(okX)[masks["L"]]))}
            k = sum(not a for a in ab["X"]); dd["resolver_X_accuracy_resolved"] = (sum(okX) / k if k else None); dd["resolver_X_accuracy_resolved_wilson95"] = wilson(sum(okX), k)
            if v != "RV-noNot":
                okY = [t is not None and oracle[cn](r["Y"]) is not None and c.ld[t] == c.ld[oracle[cn](r["Y"])] for t, r in zip(tops["Y"], ev)]
                dd.update({"abstain_Y": float(np.mean(ab["Y"])), "abstain_Y_U": float(np.mean(np.array(ab["Y"])[masks["U"]])), "resolver_Y_accuracy_all": float(np.mean(okY))})
            diag[cn][v] = dd
        cnt = defaultdict(int)
        for r in ev:
            for k in rv.counts(r["X"], P["RV"], P["RV"]["D"]): cnt[k] += 1
        diag[cn]["RV_route_count_hist_X"] = dict(sorted(cnt.items()))
        diag[cn]["transport"] = dict(rv.transport_log)
        rel = [c.doc_ids.index(r["relevant"][0]) for r in ev]
        per[cn] = {a: {"R1": np.array([rk[0] == rel[i] for i, rk in enumerate(v)], float), "R2": np.array([rel[i] in rk[:2] for i, rk in enumerate(v)], float),
                       "MRR": np.array([1.0 / (rk.index(rel[i]) + 1) for i, rk in enumerate(v)])} for a, v in arms.items()}
    # ---------------- phase A: bars (checked before any comparison is computed or printed)
    S, O = corp["S"], corp["O"]
    Z["Z2_oracle_S_R1"] = {"value": float(per["S"]["ORACLE"]["R1"].mean())}; Z["Z2_oracle_S_R1"]["pass"] = Z["Z2_oracle_S_R1"]["value"] >= 0.99
    Z["Z3_RV_O_R1"] = {"value": float(per["O"]["RV"]["R1"].mean())}; Z["Z3_RV_O_R1"]["pass"] = Z["Z3_RV_O_R1"]["value"] >= 0.99
    Z["Z3_RV_O_resolver_X"] = {"value": diag["O"]["RV"]["resolver_X_accuracy_all"]}; Z["Z3_RV_O_resolver_X"]["pass"] = Z["Z3_RV_O_resolver_X"]["value"] >= 0.95
    sims = []
    for s_ in range(20):
        rng = random.Random(s_); lab = sorted(S.ld); pm = lab[:]; rng.shuffle(pm); pmap = dict(zip(lab, pm)); hits = []
        for r in ev:
            lx, ly = oracle["S"](r["X"]), oracle["S"](r["Y"])
            H = list(S.ld[pmap[lx]] - S.ld[pmap[ly]]); rest = [d for d in range(S.n) if d not in H]; rng.shuffle(H); rng.shuffle(rest)
            hits.append(S.doc_ids[(H + rest)[0]] == r["relevant"][0])
        sims.append(float(np.mean(hits)))
    Z["Z4a_shuffled_random_fallback_R1"] = {"mean": float(np.mean(sims)), "max": max(sims), "pass": max(sims) <= 0.06}
    rep = {}
    for cn in ("S", "O"):
        for a in ("SN", "N0", "ORACLE", "SHUF"):
            rep["%s:%s" % (cn, a)] = bool(np.array_equal(per[cn][a]["R1"], np.array(old[cn][a]["R1"])))
    Z["Z5_run10_reproduction"] = {"per_arm": rep, "pass": all(rep.values())}
    tr = {cn: diag[cn]["transport"] for cn in corp}
    Z["Z6_transport"] = {"per_corpus": tr, "pass": all(t["routes"] > 0 and t["decode_ok"] == t["routes"] and t["mod_err_max"] < 1e-9 and t.get("score_err_max", 1.0) < 1e-9 for t in tr.values())}
    out["sanity_phase_A"] = Z
    failed = [k for k, v in Z.items() if not v["pass"]]; out["phase_A_failed"] = failed
    log("phase A:", "ALL PASS" if not failed else "FAILED " + str(failed))
    with gzip.open(R("results", "run11-perquery.json.gz"), "wt") as f:
        json.dump({cn: {a: {m: v[m].tolist() for m in ("R1", "R2", "MRR")} for a, v in per[cn].items()} for cn in per}, f)
    if failed:
        out["STOPPED"] = "sanity bar(s) failed: %s; no comparison computed (stop rule)" % failed
        json.dump(out, open(R(RES), "w"), indent=1); print("STOP: sanity bar(s) failed:", failed); sys.exit(2)
    # ---------------- phase B
    stats = {cn: {a: {sn_: {m: {"mean": float(per[cn][a][m][mk].mean()), "ci95": pboot(per[cn][a][m][mk], 95)[1:]} for m in ("R1", "R2", "MRR")}
                         for sn_, mk in (masks.items() if cn == "S" else [("all", masks["all"])])} for a in per[cn]} for cn in per}
    out["eval_stats"] = stats; out["diagnostics"] = diag
    def comp(cn, a, b, level, strat):
        mk = masks[strat]; d = per[cn][a]["R1"][mk] - per[cn][b]["R1"][mk]
        q = pboot(d, level); c_ = cboot(d, [x for x, k in zip(cl, mk) if k], level)
        return {"n": int(mk.sum()), "diff_R1": q[0], "level": level, "ci_query": q[1:], "ci_cluster": c_[1:], "verdict": verdict(q), "verdict_cluster": verdict(c_)}
    prim = {"P1 RV-SN all": ("RV", "SN", "all"), "P2 RV-SN U": ("RV", "SN", "U"), "P3 RV-N0 all": ("RV", "N0", "all")}
    out["primary"] = {}
    for k, (a, b, s_) in prim.items():
        out["primary"][k] = {"bonferroni_98.33": comp("S", a, b, 100 - 5 / 3, s_), "ci95": comp("S", a, b, 95, s_),
                             "context": {st: comp("S", a, b, 95, st) for st in ("all", "U", "L", "Uc", "Um") if st != s_}}
    sec = [("RV", "RV-noNot"), ("RV", "RV-noH"), ("RV", "RV-flat"), ("RV+E", "RV"), ("RV+E", "SN"), ("N0", "SN"), ("ORACLE", "RV"), ("SN", "SHUF")]
    out["secondary"] = {"%s-%s" % (a, b): {st: comp("S", a, b, 95, st) for st in ("all", "U", "L")} for a, b in sec}
    out["control_O"] = {"%s-%s" % (a, b): comp("O", a, b, 95, "all") for a, b in [("RV", "SN"), ("RV", "N0"), ("RV", "RV-noNot")]}
    out["Z4b_SN_minus_SHUF"] = out["secondary"]["SN-SHUF"]["all"]
    out["score_seconds"] = time.time() - t0
    json.dump(out, open(R(RES), "w"), indent=1)
    log("scored; wrote", RES)
    print(json.dumps({k: {x: v["bonferroni_98.33"][x] for x in ("diff_R1", "ci_query", "verdict", "n")} for k, v in out["primary"].items()}, indent=1))


def main():
    st = sys.argv[1:2]
    {"selftest": selftest, "tune": stage_tune, "score": stage_score}[st[0]]()


if __name__ == "__main__":
    main()
