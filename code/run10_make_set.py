"""Run 10 fresh held-out "X but not Y" set (docs/run10-preregistration.md). No encoder, no retrieval, no arm is scored here.

  python code/run10_make_set.py       # writes data/run10-butnot/{tune,eval}.jsonl and results/run10-butnot-build.json

Pool: ordered attribute pairs (X, Y) of original LIMIT-small with |docs(X) & docs(Y)| = 1 (so exactly one relevant document, docs(X) \\ docs(Y)); attributes
containing the words "and"/"not" excluded (as in run 9's C-not). Excluded: every pair used in run 9's C-not (either order). Shuffle seed 10.
tune = first 300 pairs (only used to tune the soft-negation baseline), eval = next 1000 (never used for any choice). Surface template alternates by index:
  even i: "Who likes X but not Y?"      odd i: "Who likes X and doesn't like Y?"
Each query also carries its leakage stratum: U if the renamings of both X and Y are "not_linked" under the RELAXED OEWN measure (results/run10-leakage-pairs.csv
is the strict one; the relaxed tier is recomputed here with code/run10_leakage.py's Linker), else L; U splits into Uc (both phrases of both renamings are found in
OEWN by the STRICT lookup, so "not linked" is a finding) and Um (OEWN lacks at least one phrase); and a flag for the oracle ceiling.
"""
import hashlib, json, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collections import defaultdict
from run9_synonyms import ORIG, SYN, Q_RE, alignment, jl, load, pairs_C, read_grammar, registry, ws
from run10_leakage import Linker, load_oewn
from dmp_layered.data import REPO_ROOT

SEED = 10
TEMPL = ("Who likes {} but not {}?", "Who likes {} and doesn't like {}?")


def main():
    oids, otexts, oq, oqr = load(ORIG); sids, stexts, _, _ = load(SYN)
    qids = list(oq); qt = [oq[q] for q in qids]; rels = [oqr[q] for q in qids]
    attrs = {}
    for t, rel in zip(qt, rels):
        x = Q_RE.match(t).group(1)
        if re.search(r"\b(and|not)\b", x, re.I): continue
        attrs[x] = rel
    names = sorted(attrs)
    used9, _, _ = pairs_C(qt, rels, "not"); used9 = set(used9) | {(y, x) for x, y in used9}
    pool = [(x, y) for x in names for y in names if x != y and len(attrs[x] & attrs[y]) == 1 and (x, y) not in used9]
    rng = random.Random(SEED); rng.shuffle(pool)
    tune, ev = pool[:300], pool[300:1300]
    mp = alignment(oids, otexts, stexts)
    # relaxed OEWN tier per attribute
    L = Linker(*load_oewn()); tier = {}
    covered = {}   # strict lookup finds BOTH phrases of the renaming in OEWN (so "unlinked" is a finding, not a gap)
    for a, s in mp.items():
        tier[a] = L.link(a, s, True)[0] or "not_linked"; covered[a] = all(L.link(a, s, False)[2])
    # oracle ceiling on S: set logic with the verified label->docs map of the synonym corpus
    _, units, _ = read_grammar(sids, stexts); labels, ldocs = registry(units); ld = dict(zip(labels, ldocs))
    idx = {d: i for i, d in enumerate(oids)}

    def rec(pairs, name):
        rows = []
        for i, (x, y) in enumerate(pairs):
            rel = sorted(attrs[x] - attrs[y]); assert len(rel) == 1
            st = "U" if tier.get(x) == "not_linked" and tier.get(y) == "not_linked" else "L"
            sub = ("Uc" if covered.get(x) and covered.get(y) else "Um") if st == "U" else "L"
            ok = x in mp and y in mp and ld.get(mp[x], set()) - ld.get(mp[y], set()) == {idx[rel[0]]}
            rows.append({"qid": "%s-%04d" % (name, i), "text": TEMPL[i % 2].format(x, y), "X": x, "Y": y, "relevant": rel, "stratum": st, "substratum": sub,
                         "oracle_set_logic_hits": bool(ok), "template": i % 2})
        return rows
    out = {"run": 10, "seed": SEED, "pool_size": len(pool), "run9_pairs_excluded": len(used9)}
    os.makedirs(os.path.join(REPO_ROOT, "data", "run10-butnot"), exist_ok=True)
    for name, pairs in (("tune", tune), ("eval", ev)):
        rows = rec(pairs, name); p = os.path.join(REPO_ROOT, "data", "run10-butnot", name + ".jsonl")
        with open(p, "w", encoding="utf-8") as f:
            for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
        out[name] = {"n": len(rows), "sha256": hashlib.sha256(open(p, "rb").read()).hexdigest(), "U": sum(r["stratum"] == "U" for r in rows),
                     "L": sum(r["stratum"] == "L" for r in rows),
                     "Uc": sum(r["substratum"] == "Uc" for r in rows), "Um": sum(r["substratum"] == "Um" for r in rows), "oracle_ceiling": sum(r["oracle_set_logic_hits"] for r in rows) / len(rows),
                     "oracle_ceiling_U": sum(r["oracle_set_logic_hits"] for r in rows if r["stratum"] == "U") / max(1, sum(r["stratum"] == "U" for r in rows)),
                     "distinct_X": len({r["X"] for r in rows}), "distinct_Y": len({r["Y"] for r in rows})}
    out["attribute_relaxed_tier_counts"] = {t: sum(1 for a in attrs if tier.get(a) == t) for t in sorted(set(tier.values()))}
    out["attributes_without_alignment"] = sum(1 for a in attrs if a not in mp)
    json.dump(out, open(os.path.join(REPO_ROOT, "results", "run10-butnot-build.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
