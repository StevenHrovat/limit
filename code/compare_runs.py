"""Refactor check (run 3 pre-registration section 2): every recall and every E0 SHA-256 of a run equals run 2."""
import json, sys
a, b = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
key = lambda r: (r["arm"], r["gg"])
ra = {key(r): r for r in a["arms"]}; rb = {key(r): r for r in b["arms"]}
diff = [(k, m, ra[k][m], rb.get(k, {}).get(m)) for k in ra for m in ra[k] if m.startswith("recall") and rb.get(k, {}).get(m) != ra[k][m]]
sh = lambda r: {g: r["integrity"][g]["e0_sha256"] for g in ("build_gg_off", "build_gg_on")}
st = lambda r: {k: v for k, v in r["diagnostics"].items() if k.startswith("stress")}
out = {"arms_run2": len(ra), "arms_run3": len(rb), "recall_differences": diff, "e0_sha256_equal": sh(a) == sh(b),
       "stress_equal": st(a) == st(b), "registry_sha_equal": a["registry"]["sha256"] == b["registry"]["sha256"],
       "attack_passed_run3": b["integrity"]["judge_attack"]["passed_mutations"]}
print(json.dumps(out, indent=1))
