"""Post-hoc comparisons among the judge-free arms (post hoc: not listed as primary in the pre-registration), same bootstrap code and seed as run10_arms."""
import sys, json, gzip
sys.path.insert(0, "/workspace/limit-dmp/code")
import run10_arms as r
import numpy as np
per = json.load(gzip.open("/workspace/limit-dmp/results/run10-perquery.json.gz"))
ev = r.jl(r.R("data", "run10-butnot", "eval.jsonl"))
strata = {"all": lambda x: True, "U": lambda x: x["stratum"] == "U", "L": lambda x: x["stratum"] == "L", "Uc": lambda x: x["substratum"] == "Uc", "Um": lambda x: x["substratum"] == "Um"}
masks = {k: np.array([f(x) for x in ev]) for k, f in strata.items()}
cl = [x["relevant"][0] for x in ev]
out = {}
pairs = [("N0", "SN"), ("XE-abs", "SN"), ("XE", "SN"), ("N0", "XE-abs"), ("N0", "XE"), ("XE-abs", "XE"), ("ORACLE", "SN"), ("SN", "SHUF"), ("SN", "SN-untuned(lambda=1)")]
for cn in ("S", "O"):
    for a, b in pairs:
        for s_, m in masks.items():
            if cn == "O" and s_ != "all": continue
            d = np.array(per[cn][a]["R1"]) - np.array(per[cn][b]["R1"])
            q = r.pboot(d[m], 95); c = r.cboot(d[m], [x for x, k in zip(cl, m) if k], 95)
            out["%s|%s-%s|%s" % (cn, a, b, s_)] = {"n": int(m.sum()), "diff": q[0], "ci95_query": q[1:], "ci95_cluster": c[1:], "verdict_query": r.verdict(q), "verdict_cluster": r.verdict(c)}
json.dump(out, open("/workspace/limit-run10/jf_compare.json", "w"), indent=1)
for k, v in out.items():
    print("%-34s n=%4d diff %+.3f  q[%+.3f,%+.3f] %-9s cl[%+.3f,%+.3f] %s" % (k, v["n"], v["diff"], *v["ci95_query"], v["verdict_query"], *v["ci95_cluster"], v["verdict_cluster"]))
