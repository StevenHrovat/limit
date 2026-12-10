"""Build check for data/run10-judge-items.json: no A/B string equals a LIMIT-small attribute or a LIMIT-small-synonyms item (case-insensitive).
  python code/run10_check_judge_items.py   -> prints OK or the offending items; exit code 1 on overlap."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run9_synonyms import ORIG, SYN, Q_RE, alignment, load
from dmp_layered.data import REPO_ROOT
d = json.load(open(os.path.join(REPO_ROOT, "data", "run10-judge-items.json")))
oids, otexts, oq, _ = load(ORIG); _, stexts, _, _ = load(SYN)
mp = alignment(oids, otexts, stexts)
vocab = {w.lower() for a, b in mp.items() for w in (a, b)} | {Q_RE.match(t).group(1).lower() for t in oq.values()}
bad = [(i["A"], i["B"]) for k in ("fewshot", "selfcheck") for i in d[k] if i["A"].lower() in vocab or i["B"].lower() in vocab]
print("OK" if not bad else bad, "fewshot", len(d["fewshot"]), "selfcheck", len(d["selfcheck"]),
      "yes/no selfcheck", sum(i["answer"] == "Yes" for i in d["selfcheck"]), sum(i["answer"] == "No" for i in d["selfcheck"]))
sys.exit(1 if bad else 0)
