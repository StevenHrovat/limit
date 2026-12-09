"""Why does compile_query report round-trip violations on Quora? (diagnostic after the run; changes no arm)"""
import os, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dmp_layered.beir import load_beir
from dmp_layered.e0_text import TextRegistry, TokenJudge, TokenProposer, build_text_e0, compile_query, render_question, parse_question
c, q, r = load_beir(); ids = list(c); ps = [c[d].encode() for d in ids]; qids = list(q); dnum = {d: i + 1 for i, d in enumerate(ids)}
reg = TextRegistry(ids, ps, [q[x] for x in qids])
claims, _ = build_text_e0(reg, ps, TokenProposer(reg, ps), TokenJudge(reg, ps), False)
ex, cnt = Counter(), Counter()
for i, x in enumerate(qids):
    st, terms, M, why, rt = compile_query(reg, claims, q[x], dnum.get(x))
    if not rt:
        back = parse_question(reg, render_question(reg, terms))
        cnt[st] += 1
        kind = "render returned None" if back is None else "order changed" if sorted(back) == sorted(terms) else "terms changed"
        cnt[kind] += 1
        if kind not in ex:
            ex[kind] = (q[x], [reg.term_labels[t - 1] for t in terms], render_question(reg, terms), None if back is None else [reg.term_labels[t - 1] for t in back])
print(dict(cnt)); [print(k, ":", v) for k, v in ex.items()]
bad = 0; has_and = 0
for i, x in enumerate(qids):
    st, terms, M, why, rt = compile_query(reg, claims, q[x], dnum.get(x))
    if not rt:
        bad += 1; has_and += "and" in [reg.term_labels[t - 1] for t in terms]
print("violations", bad, "whose term list contains the token 'and'", has_and)
