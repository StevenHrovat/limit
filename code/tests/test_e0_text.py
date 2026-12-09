"""Run 3: E0-TEXT-1 (registry, grammar round trip, token judge, build with and without doors, compile)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from dmp_layered.e0_text import (TextRegistry, TokenJudge, TokenProposer, attack_text, build_text_e0, compile_query,  # noqa: E402
                                 parse_question, recheck_text, render_claim, render_question)

DOCS = ["What is the most populous state in the USA?", "Which state in the United States has the most people?",
        "How do I learn Python fast?", "Is Python 3 faster than Python 2?", "What are good books on cars?", "Caf\u00e9 or tea?",
        "What car should I buy?", "??"]


def setup():
    ids = [str(i * 7) for i in range(1, len(DOCS) + 1)]
    ps = [d.encode() for d in DOCS]
    reg = TextRegistry(ids, ps, ["How can I learn Python quickly?"])
    return reg, ps


def test_registry_and_grammar():
    reg, ps = setup()
    assert reg.sha256 == TextRegistry(reg.doc_labels, ps, ["x"]).sha256      # the query part has its own hash
    t = [reg.term_by_label[x] for x in ("python", "learn", "fast")]
    assert parse_question(reg, render_question(reg, t)) == t
    assert parse_question(reg, render_question(reg, t[:1])) == t[:1]
    assert render_claim(reg, 3, t[0]) == "21 mentions python."
    assert reg.parse_id("QUORA:TERM:0") is None and reg.parse_id("QUORA:TERM:%d" % (reg.n_terms + 1)) is None


def test_build_judge_attack():
    reg, ps = setup()
    j = TokenJudge(reg, ps)
    c0, s0 = build_text_e0(reg, ps, TokenProposer(reg, ps), j, False)
    c1, s1 = build_text_e0(reg, ps, TokenProposer(reg, ps), j, True)
    assert c0.sha256() == c1.sha256() and s1["door_smelly_batches"] == 0
    assert s0["proposed"] == s0["pass"] and s0["docs_without_tokens"] == 1
    assert recheck_text(reg, c0, ps) == 0
    # "Caf\u00e9": the token is "caf" (ASCII run), byte-exact
    assert "caf" in reg.term_by_label
    a = attack_text(reg, ps, c0, j, total=60, seed=0)
    assert a["passed_mutations"] == 0, a
    assert a["per_type"]["json: unmutated"].get("PASS", 0) == min(500, len(c0))


def test_compile():
    reg, ps = setup()
    j = TokenJudge(reg, ps)
    c, _ = build_text_e0(reg, ps, TokenProposer(reg, ps), j, False)
    st, terms, M, why, rt = compile_query(reg, c, "How do I learn Python?", None)
    assert st == "PASS" and rt and M.tolist() == [3]
    st, *_ , why, rt = compile_query(reg, c, "How do I learn Python?", 3)    # its own document does not count
    assert st == "OPEN" and why == "empty match set"
    assert compile_query(reg, c, "Zebra?", None)[3] == "unresolved term"
    assert compile_query(reg, c, "book cars", None)[0] == "PASS"            # 'book' -> alias of 'books'


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("ok", n)
