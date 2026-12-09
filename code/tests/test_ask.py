import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from dmp_layered.ask import Ask, parse, render  # noqa: E402

L = {"python", "learn", "St. Louis", 'a "b"', "and"}.__contains__


def test_round_trip():
    for s in ['."python"! : ."learn" ; how do i?', '."St. Louis"!?', '(."python"! : ."and") : ."learn"?', '."a \\"b\\""! ; x?']:
        v, a, why = parse(s, L)
        assert v == "PASS", (s, why)
        assert render(a) == s


def test_semantics():
    _, a, _ = parse('(."python"! : ."learn") ; how?', L)
    _, b, _ = parse('."python"! : ."learn" ; how?', L)
    assert (a.hard, a.soft, a.residue) == (b.hard, b.soft, b.residue) == (["python"], ["learn"], ["how"])   # () only groups


def test_open():
    assert parse('."python"!, ."learn"?', L)[0] == "OPEN"       # ',' undefined
    assert parse('.""!?', L)[0] == "OPEN"                        # "" is the empty set
    assert parse('."zebra"!?', L)[0] == "OPEN"                   # unknown label
    assert parse('."python"!', L)[0] == "OPEN"                   # no ?
    assert parse('."python"! ; How?', L)[0] == "OPEN"            # residue outside [a-z0-9]


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("ok", n)
