"""Run 11 runner (v2): rotation-vII as a route of WHY-LINKS, strictly by docs/run11-preregistration.md (v3, frozen at merge cf5be78).  Stages (each refuses to start unless the
pre-registration and this file are committed):

  python code/run11_arms.py selftest      # synthetic checks only (complex why-link product, ranking, bootstrap); no run 11 data scored
  python code/run11_arms.py tune          # tune.jsonl ONLY (S corpus): Z5t, grid (R@1, ties by MRR, then fixed order), RV+E's r_emb; writes results/run11-tune.json, data/run11-params.json
  python code/run11_arms.py score         # eval.jsonl, run once (refuses if results/run11-results.json exists): phase A bars, then every arm once

The method (docs/vII-definition-v1.md, addenda v1.1 and v1.2; numbers are Moin's, settled on tune only):
 * A why-link is a triple (A, R, B) with a binary phase: 0 = yes, R holds; pi = no, R explicitly does not hold; and a modulus r <= 1 (decay).
   A route is a chain of why-links; its complex value is z = prod r_j * exp(i * phi_j), so |z| = prod r_j (decay) and arg z = pi * (number of "no" links) mod 2 pi.
 * OEWN why-links (all answered yes): head word ("is a kind of", modifier dropped; r_hyp), synonym ("is the same as"; r_syn), hypernym / hyponym hop ("is a kind of" / "has as a kind"; r_hyp).
   Lookup of a whole phrase and identical normalised forms are not meaning steps (r = 1). Routes: up a hypernyms then down b hyponyms, a + b <= D.
 * The query's why is "likes" (the E0 unit "DOC likes LABEL"). "Who likes X but not Y?": X's route ends in the link (person, likes, label) answered YES (phase 0, r = 1);
   Y's route ends in the direct link (person, likes, label) answered NO (phase pi, modulus r_not).
 * Commitment tick (per phrase): if the best label's modulus exceeds the second-best by at least tau_c, the phrase is committed: its link to that label becomes certain (modulus 1),
   the other candidates are dropped; count += 1.
 * Document amplitude Z(d) = z_X(d) + z_Y(d): the best yes-route of X into a label d holds plus the best no-route of Y into a label d holds (coherent sum; a no-link cancels a yes-link
   on the same document). Score = Re Z(d). Ranking: score descending, then run 10's frozen SN score, then corpus order.
"""
import gzip, hashlib, itertools, json, math, os, platform, random, subprocess, sys, time
from collections import defaultdict, Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

import run10_arms as R10
from run10_arms import Corpus, Oewn, build_pools, hard_set, rank_with, sn_score, tune_sn, wilson, verdict
from run9_synonyms import ORIG, SYN, load, alignment, ws, rank
from run10_leakage import forms, lookup
from dmp_layered.data import REPO_ROOT

SEED = 11
PREREG = "docs/run11-preregistration.md"
SELF = "code/run11_arms.py"
PARAMS = "data/run11-params.json"
RES = "results/run11-results.json"
R = lambda *p: os.path.join(REPO_ROOT, *p)
log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)
R_SYN = 0.95                                   # fixed ("nearly full modulus"), not tuned
GRID = {"D": [1, 2], "theta": [0.3, 0.0], "r_hyp": [0.9, 0.7, 0.5], "r_not": [0.99, 0.9, 0.5], "tau_c": [0.4, 0.2, 0.05]}   # 108 settings; listed order = tie order
GRID_EMB = [0.9, 0.5]
RUN10_SN = ("lin", 0.25)
ARMS_RV = ["RV", "RV-gate", "RV-phase0", "RV-noNot", "RV-flatDecay", "RV-noTick", "RV+X", "RV+E"]


def git(*a):
    return subprocess.run(["git", *a], cwd=REPO_ROOT, capture_output=True, text=True).stdout.strip()


def committed_guard(extra=()):
    for f in (PREREG, SELF, "code/run10_arms.py", "data/run10-butnot/eval.jsonl", "data/run10-butnot/tune.jsonl") + tuple(extra):
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch", f], cwd=REPO_ROOT, capture_output=True).returncode == 0
        assert tracked and not git("status", "--porcelain", f), "not committed: " + f
    return git("rev-parse", "HEAD")


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


pboot = lambda d, level: R10.pboot(d, level, seed=SEED)
cboot = lambda d, cl, level: R10.cboot(d, cl, level, seed=SEED)


# ------------------------------------------------------------------ the why-link (the core mechanism)
YES, NO = 0.0, math.pi


def chain_z(links):
    """links: [(relation, phase, r)] -> z = prod r * exp(i phase)."""
    z = complex(1.0, 0.0)
    for _, ph, r in links: z *= r * complex(math.cos(ph), math.sin(ph))
    return z


# ------------------------------------------------------------------ OEWN routes (as v1: tree paths up a, down b)
class RouteNet:
    def __init__(self, ox):
        self.lemma = ox.L.lemma; self.hyper = ox.L.hyper; self._ent = {}

    def entry(self, p):
        if p not in self._ent:
            S, kind = lookup(self.lemma, p, True); h = 1 if kind == "head" else 0; anc = {}
            for s in sorted(S): anc.setdefault(s, (0, (s,)))
            frontier = [(s, (s,)) for s in sorted(S)]
            for up in (1, 2):
                nxt = []
                for s, path in frontier:
                    for t in sorted(self.hyper.get(s, ())):
                        if t not in anc: anc[t] = (up, path + (t,)); nxt.append((t, path + (t,)))
                frontier = nxt
            self._ent[p] = (h, anc)
        return self._ent[p]

    def index(self, labels):
        inv = defaultdict(list)
        for l in labels:
            h, anc = self.entry(l)
            for c, (b, path) in anc.items(): inv[c].append((l, b, h))
        fm = defaultdict(set)
        for l in labels:
            for f in forms(l): fm[f].add(l)
        return inv, fm

    def routes(self, X, inv, fm):
        """{label: set of vectors (n_head, n_syn, n_hop)}"""
        out = defaultdict(set)
        for f in forms(X):
            for l in fm.get(f, ()): out[l].add((0, 0, 0))
        hX, anc = self.entry(X)
        for c, (a, _) in anc.items():
            for (l, b, hl) in inv.get(c, ()):
                if a + b <= 2: out[l].add((hX + hl, 1 if a + b == 0 else 0, a + b))
        return out


def links_of(v, p, flat=False):
    """why-links of a route vector (all answered yes)."""
    nh, ns, nk = v; rh = 1.0 if flat else p["r_hyp"]; rs = 1.0 if flat else R_SYN
    return [("is a kind of (head word)", YES, rh)] * nh + [("is the same as", YES, rs)] * ns + [("is a kind of / has as a kind", YES, rh)] * nk


class RV:
    def __init__(self, c, net, attrs, sim, ai):
        self.c = c; self.K = len(c.labels); self.lix = {l: j for j, l in enumerate(c.labels)}; self.sim = sim; self.ai = ai
        inv, fm = net.index(c.labels); self.vec = {}
        for X in attrs:
            li, V = [], []
            for l, vs in net.routes(X, inv, fm).items():
                for v in vs: li.append(self.lix[l]); V.append(v)
            self.vec[X] = (np.array(li, int), np.array(V, float).reshape(-1, 3))
        self.LD = np.zeros((self.K, c.n))
        for l, ds in c.ld.items(): self.LD[self.lix[l], sorted(ds)] = 1.0
        self.check = {"routes": 0, "mod_err": 0.0, "phase_err": 0.0}

    def amp(self, X, p, variant, check=False, side="X"):
        """best yes-route modulus per label (K,), after theta.  check: multiply each route's actual why-links incl. its final likes-link (yes for X; no, r_not for Y)."""
        li, V = self.vec[X]; a = np.zeros(self.K); flat = variant == "RV-flatDecay"
        if len(li):
            ok = V[:, 2] <= p["D"]
            rh = 1.0 if flat else p["r_hyp"]; rs = 1.0 if flat else R_SYN
            m = (rh ** V[ok, 0]) * (rs ** V[ok, 1]) * (rh ** V[ok, 2])
            np.maximum.at(a, li[ok], m)
            if check:
                for v, mm in zip(V[ok], m):
                    final = ("likes", YES, 1.0) if side == "X" else ("likes", NO, p["r_not"])
                    ch = links_of(tuple(int(x) for x in v), p, flat) + [final]
                    z = chain_z(ch); self.check["routes"] += 1
                    expect = mm * (1.0 if side == "X" else -p["r_not"])
                    self.check["mod_err"] = max(self.check["mod_err"], abs(z - expect))
                    self.check["routes_with_2plus_no_links"] = self.check.get("routes_with_2plus_no_links", 0) + int(sum(1 for l in ch if l[1] == NO) >= 2)
        if variant == "RV+E":
            row = self.sim[self.ai[X]]
            for j in np.argsort(-row, kind="stable")[:10]: a[j] = max(a[j], p["r_emb"] * max(float(row[j]), 0.0))
        a[a < p["theta"]] = 0.0
        return a

    def top2(self, a, X):
        if not a.any(): return None, 0.0, 0.0
        i = self.ai[X]; order = sorted(np.flatnonzero(a), key=lambda j: (-a[j], -float(self.sim[i, j]), j))
        return order[0], a[order[0]], (a[order[1]] if len(order) > 1 else 0.0)

    def commit(self, a, X, p):
        j, m1, m2 = self.top2(a, X)
        if j is not None and m1 - m2 >= p["tau_c"]:
            b = np.zeros(self.K); b[j] = 1.0; return b, True, j
        return a, False, j


def score_query(rv, X, Y, p, variant, state=None, check=False):
    """returns (score vector over docs, info)."""
    ax, ay = rv.amp(X, p, variant, check, "X"), rv.amp(Y, p, variant, check, "Y")
    info = {"commit": [], "Y_route": bool(ay.any()), "X_route": bool(ax.any())}
    if variant == "RV+X":                                  # flagged: one-to-one renaming (public) -> exclusivity + E0 aliases, causal stream
        alias, taken = state
        cand = []
        for q, a in (("X", ax), ("Y", ay)):
            ph = X if q == "X" else Y
            if ph in alias:
                b = np.zeros(rv.K); b[alias[ph]] = 1.0; cand.append((q, b, True))
            else: cand.append((q, a, False))
        res = {}
        order = sorted([c for c in cand if not c[2]], key=lambda c: -(lambda t: t[1] - t[2])(rv.top2(c[1], X if c[0] == "X" else Y)))
        for q, b, _ in cand:
            if _: res[q] = b; info["commit"].append(q)
        for q, a, _ in order:
            ph = X if q == "X" else Y; a = a.copy()
            own = alias.get(ph)
            for t in taken:
                if t != own: a[t] = 0.0
            for q2, b2 in res.items():
                if b2.max() == 1.0 and b2.sum() == 1.0: a[int(np.argmax(b2))] = 0.0      # within-query distinctness (one-to-one)
            b, ok, j = rv.commit(a, ph, p)
            if ok: alias[ph] = j; taken.add(j); info["commit"].append(q)
            res[q] = b
        ax, ay = res["X"], res["Y"]
    elif variant != "RV-noTick":
        ax, okx, _ = rv.commit(ax, X, p); ay, oky, _ = rv.commit(ay, Y, p)
        info["commit"] = [q for q, o in (("X", okx), ("Y", oky)) if o]
    AX = (ax[:, None] * rv.LD).max(0); NY = (ay[:, None] * rv.LD).max(0)
    if variant == "RV-noNot": s = AX
    elif variant == "RV-gate": s = AX * (1.0 - p["r_not"] * NY)                 # the v1 real gate (no phase)
    else:
        ph = YES if variant == "RV-phase0" else NO                                # the not-link answered no (pi) / ablation: yes (0)
        zY = p["r_not"] * complex(math.cos(ph), math.sin(ph))
        s = AX + zY.real * NY                                                     # Re( z_X(d) + z_Y(d) )
        if check:
            for d in np.flatnonzero(AX + NY):
                Z = chain_z([("likes", YES, AX[d])]) + chain_z([("likes", ph, NY[d] * p["r_not"])]) if NY[d] > 0 else chain_z([("likes", YES, AX[d])])
                rv.check["phase_err"] = max(rv.check["phase_err"], abs(Z.real - s[d]))
    return s, info


def run_arm(rv, rows, p, variant, sn, check=False):
    state = ({}, set()) if variant == "RV+X" else None
    ranks, infos = [], []
    for i, r in enumerate(rows):
        s, info = score_query(rv, r["X"], r["Y"], p, variant, state, check)
        ranks.append(list(np.lexsort([np.arange(len(s)), -sn[i], -s]))); infos.append(info)
    return ranks, infos


def run_arm_order(rv, rows, p, variant, sn, seed):
    """RV+X in a shuffled causal order (seed); results mapped back to file order."""
    idx = list(range(len(rows))); random.Random(seed).shuffle(idx)
    rk, inf = run_arm(rv, [rows[i] for i in idx], p, variant, [sn[i] for i in idx])
    out = [None] * len(rows)
    for k, i in enumerate(idx): out[i] = rk[k]
    return out


def metrics(ranks, rel):
    r1 = np.array([rk[0] == rel[i] for i, rk in enumerate(ranks)], float)
    mrr = np.array([1.0 / (rk.index(rel[i]) + 1) for i, rk in enumerate(ranks)])
    return r1, mrr


def setup():
    ev, tu, single = R10.load_queries(); attrs = R10.all_attributes(ev, tu, single)
    corp = {"S": Corpus("S", SYN), "O": Corpus("O", ORIG)}
    ox = Oewn(); pools = build_pools(attrs, corp, ox); net = RouteNet(ox)
    return ev, tu, attrs, corp, pools, net, {a: i for i, a in enumerate(attrs)}


def selftest():
    z = chain_z([("is a kind of", YES, 0.7), ("is the same as", YES, 0.95), ("likes", NO, 0.9)])
    assert abs(abs(z) - 0.7 * 0.95 * 0.9) < 1e-12 and abs(z.real + 0.7 * 0.95 * 0.9) < 1e-12
    assert abs(chain_z([("likes", NO, 1), ("likes", NO, 1)]).real - 1) < 1e-12            # two no's make a yes
    assert abs((chain_z([("likes", YES, 1)]) + chain_z([("likes", NO, 1)]))) < 1e-12        # yes and no on one document cancel
    n = 4; s = np.zeros(n); sn = np.array([.1, .5, .3, .5])
    assert list(np.lexsort([np.arange(n), -sn, -s])) == rank(n, score=sn)
    p = {"r_hyp": .5}; assert [l[2] for l in links_of((1, 0, 2), p)] == [.5, .5, .5]
    print("selftest ok")


def stage_tune():
    head = committed_guard(); t0 = time.time()
    ev, tu, attrs, corp, pools, net, ai = setup(); S = corp["S"]
    out = {"run": 11, "stage": "tune", "head_at_start": head, "seed": SEED, "n_tune": len(tu)}
    mtx, mty = S.maxsim([r["X"] for r in tu]), S.maxsim([r["Y"] for r in tu]); rel = [S.doc_ids.index(r["relevant"][0]) for r in tu]
    setting, tr1, table = tune_sn(S, tu, mtx, mty, rel); old = json.load(open(R("results", "run10-results.json")))["SN"]
    z5t = {"setting": list(setting), "tune_R1": tr1, "pass": list(setting) == list(old["setting"]) and abs(tr1 - old["tune_R1"]) < 1e-12 and [list(t) for t in table] == [list(t) for t in old["tune_table"]]}
    out["Z5t_SN_reproduction_tune"] = z5t; log("Z5t", z5t)
    if not z5t["pass"]:
        json.dump(out, open(R("results", "run11-tune.json"), "w"), indent=1); print("STOP: Z5t failed"); sys.exit(2)
    sn = [sn_score(setting, mtx[i], mty[i]) for i in range(len(tu))]
    rv = RV(S, net, attrs, pools["S"][1], ai)
    grid = [dict(zip(GRID, v)) for v in itertools.product(*GRID.values())]
    tab, best = [], None
    for g in grid:
        rk, _ = run_arm(rv, tu, g, "RV", sn); r1, mrr = metrics(rk, rel); row = {**g, "R1": float(r1.mean()), "MRR": float(mrr.mean())}; tab.append(row)
        if best is None or (row["R1"], row["MRR"]) > (best[1]["R1"], best[1]["MRR"]): best = (g, row)
    out["grid_size"] = len(grid); out["RV_best"] = best[1]; out["RV_tune_table"] = tab
    out["plateau_same_R1"] = sum(1 for t in tab if t["R1"] == best[1]["R1"]); out["plateau_same_R1_MRR"] = sum(1 for t in tab if (t["R1"], t["MRR"]) == (best[1]["R1"], best[1]["MRR"]))
    bE = None
    for e in GRID_EMB:
        g = {**best[0], "r_emb": e}; rk, _ = run_arm(rv, tu, g, "RV+E", sn); r1, mrr = metrics(rk, rel)
        if bE is None or (r1.mean(), mrr.mean()) > (bE[1], bE[2]): bE = (e, float(r1.mean()), float(mrr.mean()))
    out["RVE_best"] = {"r_emb": bE[0], "R1": bE[1], "MRR": bE[2]}
    r1, mrr = metrics([rank(S.n, score=sn[i]) for i in range(len(tu))], rel); out["SN_tune"] = {"R1": float(r1.mean()), "MRR": float(mrr.mean())}
    out["ablations_tune_R1"] = {v: float(metrics(run_arm(rv, tu, {**best[0], "r_emb": bE[0]}, v, sn)[0], rel)[0].mean()) for v in ARMS_RV}
    out["tune_seconds"] = time.time() - t0
    json.dump(out, open(R("results", "run11-tune.json"), "w"), indent=1)
    json.dump({"frozen_on": "tune.jsonl only (S corpus): R@1, ties by MRR, then the listed grid order; chosen by Moin's pre-registered rule, not by Steven",
               "RV": best[0], "RV+E": {**best[0], "r_emb": bE[0]}, "r_syn_fixed": R_SYN, "SN": list(setting)}, open(R(PARAMS), "w"), indent=1)
    print(json.dumps({k: out[k] for k in ("Z5t_SN_reproduction_tune", "RV_best", "plateau_same_R1", "plateau_same_R1_MRR", "RVE_best", "SN_tune", "ablations_tune_R1")}, indent=1))


def stage_score():
    assert not os.path.exists(R(RES)), "eval already scored once: " + RES
    head = committed_guard((PARAMS,)); t0 = time.time(); P = json.load(open(R(PARAMS)))
    ev, tu, attrs, corp, pools, net, ai = setup()
    old = json.load(gzip.open(R("results", "run10-perquery.json.gz")))
    oids, otexts, _, _ = load(ORIG); sids, stexts, _, _ = load(SYN); mp = alignment(oids, otexts, stexts)
    oracle = {"S": lambda x: mp.get(x) if mp.get(x) in corp["S"].ld else None, "O": lambda x: ws(x) if ws(x) in corp["O"].ld else None}
    out = {"run": 11, "head_at_start": head, "python": platform.python_version(), "seed": SEED, "params": P,
           "sha256": {"prereg": sha(R(PREREG)), "runner": sha(R(SELF)), "params": sha(R(PARAMS)), "eval": sha(R("data/run10-butnot/eval.jsonl")),
                      "oewn": sha(R("cache", "oewn", "english-wordnet-2025.xml.gz"))}}
    strata = {"all": lambda r: True, "U": lambda r: r["stratum"] == "U", "L": lambda r: r["stratum"] == "L", "Uc": lambda r: r["substratum"] == "Uc", "Um": lambda r: r["substratum"] == "Um"}
    masks = {k: np.array([f(r) for r in ev]) for k, f in strata.items()}; cl = [r["relevant"][0] for r in ev]
    setting = tuple(P["SN"]); assert setting == RUN10_SN
    per, ranks_all, infos_all, diag = {}, {}, {}, {}
    for cn, c in corp.items():
        mx, my = c.maxsim([r["X"] for r in ev]), c.maxsim([r["Y"] for r in ev]); sn = [sn_score(setting, mx[i], my[i]) for i in range(len(ev))]
        pl, sim = pools[cn]; lix = {l: j for j, l in enumerate(c.labels)}
        n0 = lambda X: (sorted(pl[X]["core"], key=lambda l: (-float(sim[ai[X], lix[l]]), lix[l]))[0] if pl[X]["core"] else None)
        arms = {"SN": [rank(c.n, score=sn[i]) for i in range(len(ev))]}
        arms["N0"] = [rank_with(c.n, hard_set(c, n0(r["X"]), n0(r["Y"])) if n0(r["X"]) is not None else None, sn[i]) for i, r in enumerate(ev)]
        arms["ORACLE"] = [rank_with(c.n, hard_set(c, oracle[cn](r["X"]), oracle[cn](r["Y"])) if oracle[cn](r["X"]) is not None else None, sn[i]) for i, r in enumerate(ev)]
        rng = random.Random(10); idx = list(range(len(c.labels))); rng.shuffle(idx); perm = {l: c.ld[c.labels[idx[j]]] for j, l in enumerate(c.labels)}
        arms["SHUF"] = [rank_with(c.n, (perm[oracle[cn](r["X"])] - perm[oracle[cn](r["Y"])]) if oracle[cn](r["X"]) and oracle[cn](r["Y"]) else None, sn[i]) for i, r in enumerate(ev)]
        rv = RV(c, net, attrs, sim, ai); infos_all[cn] = {}; diag[cn] = {}
        for v in ARMS_RV:
            rk, inf = run_arm(rv, ev, P["RV+E"] if v == "RV+E" else P["RV"], v, sn, check=(v == "RV")); arms[v] = rk; infos_all[cn][v] = inf
        for v in ARMS_RV:                                                  # resolver diagnostics (top label of each phrase, as the arm sees it)
            pv = P["RV+E"] if v == "RV+E" else P["RV"]; okX, okY, abX, abY = [], [], [], []
            for r in ev:
                for q, ok, ab in (("X", okX, abX), ("Y", okY, abY)):
                    a = rv.amp(r[q], pv, v); j = rv.top2(a, r[q])[0]; ab.append(j is None)
                    t = oracle[cn](r[q]); ok.append(j is not None and t is not None and c.ld[c.labels[j]] == c.ld[t])
            k = sum(not a for a in abX)
            diag[cn][v] = {"abstain_X": float(np.mean(abX)), "abstain_Y": float(np.mean(abY)), "abstain_X_U": float(np.mean(np.array(abX)[masks["U"]])), "abstain_X_L": float(np.mean(np.array(abX)[masks["L"]])),
                           "toplabel_acc_X": float(np.mean(okX)), "toplabel_acc_Y": float(np.mean(okY)), "toplabel_acc_X_U": float(np.mean(np.array(okX)[masks["U"]])),
                           "toplabel_acc_X_resolved": (sum(okX) / k if k else None), "toplabel_acc_X_resolved_wilson95": wilson(sum(okX), k),
                           "commit_rate_X": float(np.mean(["X" in i["commit"] for i in infos_all[cn][v]])), "commit_rate_Y": float(np.mean(["Y" in i["commit"] for i in infos_all[cn][v]]))}
        diag[cn]["check"] = dict(rv.check)
        rel_ = [c.doc_ids.index(r["relevant"][0]) for r in ev]
        diag[cn]["RV+X_orders_R1"] = {"file": float(metrics(arms["RV+X"], rel_)[0].mean()),
                                      **{"shuffle_seed_%d" % sd: float(metrics(run_arm_order(rv, ev, P["RV"], "RV+X", sn, sd), rel_)[0].mean()) for sd in (1, 2)}}
        rel = [c.doc_ids.index(r["relevant"][0]) for r in ev]
        per[cn] = {a: dict(zip(("R1", "MRR"), metrics(v, rel))) for a, v in arms.items()}
        for a, v in arms.items(): per[cn][a]["R2"] = np.array([rel[i] in rk[:2] for i, rk in enumerate(v)], float)
        ranks_all[cn] = arms
    S = corp["S"]; Z = {}
    Z["Z2_oracle_S_R1"] = {"value": float(per["S"]["ORACLE"]["R1"].mean())}; Z["Z2_oracle_S_R1"]["pass"] = Z["Z2_oracle_S_R1"]["value"] >= 0.99
    Z["Z3_RV_O_R1"] = {"value": float(per["O"]["RV"]["R1"].mean())}; Z["Z3_RV_O_R1"]["pass"] = Z["Z3_RV_O_R1"]["value"] >= 0.99
    Z["Z3_RV_O_toplabel_X_Y"] = {"X": diag["O"]["RV"]["toplabel_acc_X"], "Y": diag["O"]["RV"]["toplabel_acc_Y"]}
    Z["Z3_RV_O_toplabel_X_Y"]["pass"] = min(Z["Z3_RV_O_toplabel_X_Y"]["X"], Z["Z3_RV_O_toplabel_X_Y"]["Y"]) >= 0.95
    sims = []
    for s_ in range(20):
        rng = random.Random(s_); lab = sorted(S.ld); pm = lab[:]; rng.shuffle(pm); pmap = dict(zip(lab, pm)); hits = []
        for r in ev:
            lx, ly = oracle["S"](r["X"]), oracle["S"](r["Y"]); H = list(S.ld[pmap[lx]] - S.ld[pmap[ly]]); rest = [d for d in range(S.n) if d not in H]; rng.shuffle(H); rng.shuffle(rest)
            hits.append(S.doc_ids[(H + rest)[0]] == r["relevant"][0])
        sims.append(float(np.mean(hits)))
    Z["Z4a_shuffled_random_fallback_R1"] = {"mean": float(np.mean(sims)), "max": max(sims), "pass": max(sims) <= 0.06}
    rep = {"%s:%s" % (cn, a): bool(np.array_equal(per[cn][a]["R1"], np.array(old[cn][a]["R1"]))) for cn in ("S", "O") for a in ("SN", "N0", "ORACLE", "SHUF")}
    Z["Z5_run10_reproduction"] = {"per_arm": rep, "pass": all(rep.values())}
    ch = {cn: diag[cn]["check"] for cn in corp}
    Z["Z6_code_check_why_links"] = {"per_corpus": ch, "pass": all(v["routes"] > 0 and v["mod_err"] < 1e-9 and v["phase_err"] < 1e-9 for v in ch.values()),
                                    "note": "unit check of the implementation (|z| = prod r, Re Z = score); not evidence for the mechanism"}
    out["sanity_phase_A"] = Z; failed = [k for k, v in Z.items() if not v["pass"]]; out["phase_A_failed"] = failed
    log("phase A:", "ALL PASS" if not failed else "FAILED " + str(failed))
    with gzip.open(R("results", "run11-perquery.json.gz"), "wt") as f:
        json.dump({cn: {a: {m: v[m].tolist() for m in v} for a, v in per[cn].items()} for cn in per}, f)
    if failed:
        out["STOPPED"] = "sanity bar(s) failed: %s; no comparison computed (stop rule 2)" % failed
        json.dump(out, open(R(RES), "w"), indent=1); print("STOP:", failed); sys.exit(2)
    # ---------------- phase B
    out["eval_stats"] = {cn: {a: {st: {m: {"mean": float(per[cn][a][m][mk].mean()), "ci95": pboot(per[cn][a][m][mk], 95)[1:]} for m in ("R1", "R2", "MRR")}
                                  for st, mk in (masks.items() if cn == "S" else [("all", masks["all"])])} for a in per[cn]} for cn in per}
    out["diagnostics"] = diag
    def comp(cn, a, b, st, level=95):
        mk = masks[st]; d = per[cn][a]["R1"][mk] - per[cn][b]["R1"][mk]; q = pboot(d, level); c_ = cboot(d, [x for x, k in zip(cl, mk) if k], level)
        return {"n": int(mk.sum()), "diff_R1": q[0], "ci95_query": q[1:], "ci95_cluster": c_[1:], "verdict": verdict(q), "verdict_cluster": verdict(c_)}
    out["primary"] = {"RV-N0 all": comp("S", "RV", "N0", "all"), "context": {st: comp("S", "RV", "N0", st) for st in ("U", "L", "Uc", "Um")}}
    sec = [("RV", "SN"), ("RV", "RV-gate"), ("RV", "RV-phase0"), ("RV", "RV-noNot"), ("RV", "RV-flatDecay"), ("RV", "RV-noTick"), ("RV-noNot", "N0"), ("RV-flatDecay", "RV-noTick"), ("RV+X", "RV"), ("RV+E", "RV"), ("RV+E", "SN"), ("N0", "SN"), ("ORACLE", "RV"), ("SN", "SHUF")]
    out["secondary"] = {"%s-%s" % (a, b): {st: comp("S", a, b, st) for st in ("all", "U", "L")} for a, b in sec}
    out["control_O"] = {"%s-%s" % (a, b): comp("O", a, b, "all") for a, b in [("RV", "SN"), ("RV", "N0"), ("RV", "RV-phase0")]}
    # rank-change counts (Lesson 4): where each ablation can act, and everywhere
    inf = infos_all["S"]["RV"]; A = ranks_all["S"]
    can = {"RV-gate": [i["Y_route"] for i in inf], "RV-phase0": [i["Y_route"] for i in inf], "RV-noNot": [i["Y_route"] for i in inf],
           "RV-flatDecay": [i["X_route"] or i["Y_route"] for i in inf], "RV-noTick": [bool(i["commit"]) for i in inf],
           "RV+X": [True] * len(ev), "RV+E": [True] * len(ev)}
    rc = {}
    for v, mask in can.items():
        full = [A["RV"][i] != A[v][i] for i in range(len(ev))]; top = [A["RV"][i][0] != A[v][i][0] for i in range(len(ev))]
        rc[v] = {"can_act": int(sum(mask)), "ranking_changed_where_can_act": int(sum(f and m for f, m in zip(full, mask))), "top1_changed_where_can_act": int(sum(t and m for t, m in zip(top, mask))),
                 "ranking_changed_all": int(sum(full)), "top1_changed_all": int(sum(top))}
    for v in ("RV-gate", "RV-phase0", "RV-noNot"):
        st = {"a_X_routed_Y_routed": lambda i: i["X_route"] and i["Y_route"], "b_X_not_routed_Y_routed": lambda i: (not i["X_route"]) and i["Y_route"], "c_Y_not_routed": lambda i: not i["Y_route"]}
        rc[v]["top1_changed_by_stratum"] = {k: {"n": int(sum(f(i) for i in inf)), "top1_changed": int(sum(f(i) and A["RV"][q][0] != A[v][q][0] for q, i in enumerate(inf)))} for k, f in st.items()}
    # RV - RV-noNot split by whether RV's top label for Y is the true (alignment) label: post-hoc diagnostic of what the not-link test measures (C7)
    rvS = None
    for cn_ in ("S",):
        c = corp[cn_]; pl, sim = pools[cn_]; rvS = RV(c, net, attrs, sim, ai); yok = []
        for r in ev:
            j = rvS.top2(rvS.amp(r["Y"], P["RV"], "RV"), r["Y"])[0]; t = oracle[cn_](r["Y"])
            yok.append(j is not None and t is not None and c.ld[c.labels[j]] == c.ld[t])
        yok = np.array(yok); d = per[cn_]["RV"]["R1"] - per[cn_]["RV-noNot"]["R1"]
        out["RV_minus_noNot_by_Y_resolution"] = {"Y_top_label_correct": {"n": int(yok.sum()), "diff_R1": float(d[yok].mean()) if yok.any() else None},
                                                 "Y_top_label_wrong_or_none": {"n": int((~yok).sum()), "diff_R1": float(d[~yok].mean()) if (~yok).any() else None}}
    rc["RV_vs_N0"] = {"top1_changed_all": int(sum(A["RV"][i][0] != A["N0"][i][0] for i in range(len(ev))))}
    out["rank_changes_S_eval"] = rc
    out["score_seconds"] = time.time() - t0
    json.dump(out, open(R(RES), "w"), indent=1); log("scored; wrote", RES)
    print(json.dumps({"primary": out["primary"]["RV-N0 all"], "rank_changes": rc}, indent=1))


def main():
    {"selftest": selftest, "tune": stage_tune, "score": stage_score}[sys.argv[1]]()


if __name__ == "__main__":
    main()
