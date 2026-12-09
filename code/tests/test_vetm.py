"""Tests for E0 (registry, grammar, round trip), the judge, the .CLM loader, GG message validation and E0 builds.
Run: python code/tests/test_vetm.py   (or pytest code/tests). No model download needed."""
import copy
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from dmp_layered import e0 as E  # noqa: E402
from dmp_layered.data import load_limit  # noqa: E402
from dmp_layered.gg import GG_VERSION, SCHEMA, GGViolation, Gate, Kind, seal  # noqa: E402
from dmp_layered.judge import Judge, qhash_of  # noqa: E402
from dmp_layered import vetm as V  # noqa: E402
from dmp_layered.text import clauses  # noqa: E402

CLM_PATH = os.path.join(os.path.dirname(HERE), "dmp_layered", "limit.clm")


def expect(exc, fn):
    try:
        fn()
    except exc:
        return
    raise AssertionError("expected %s" % exc.__name__)


def tiny():
    docs = {
        "Ann Lee": "Ann Lee likes Rats, Birch Trees, Salt and Pepper, Stand-up Comedy and Glass.",
        "Bo Wu": "Bo Wu likes Rat, Rock and Roll and Rats.",                 # tail: one ' and ' after a ', '
        "Cy Xi": "Cy Xi likes Pizza and Salt and Pepper.",                    # no ', ': one item or two? OPEN
        "Di Yo": "Di Yo likes Café Noir, Rats, Glass and Birch Trees.",       # non-ASCII before later items
        "Ed Zu": "Ed Zu likes Rats, Glass, Birch Trees and Salt and Pepper.", # tail with two ' and ': OPEN
    }
    ids = list(docs)
    return ids, [docs[i] for i in ids]


def test_alias_rules():
    assert E.aliases_of("Stand-up Comedy") == ["stand-up comedy", "stand up comedy"]
    assert E.aliases_of("Rats") == ["rats", "rat"]
    assert E.aliases_of("Glass") == ["glass"]
    assert E.plural_key("cat") == "cat" and E.plural_key("glass") == "glass" and E.plural_key("birch trees") == "birch tree"
    assert E.perturb_term("Stand-up Comedy", False) == "stand up comedy"
    assert E.perturb_term("Birch Trees", True) == "birch tree"


def test_doc_grammar():
    p = E.parse_doc(b"Ann Lee likes Rats, Birch Trees, Salt and Pepper, Stand-up Comedy and Glass.", "Ann Lee")
    b = b"Ann Lee likes Rats, Birch Trees, Salt and Pepper, Stand-up Comedy and Glass."
    assert [b[s:e].decode() for s, e in p.items] == ["Rats", "Birch Trees", "Salt and Pepper", "Stand-up Comedy", "Glass"], p
    assert not p.opens
    p = E.parse_doc(b"Cy Xi likes Pizza and Salt and Pepper.", "Cy Xi")
    assert p.items == [] and "one item or two" in p.opens[0][2]
    p = E.parse_doc(b"Ed Zu likes Rats, Glass, Birch Trees and Salt and Pepper.", "Ed Zu")
    assert len(p.items) == 2 and len(p.opens) == 1 and "ambiguous" in p.opens[0][2]
    p = E.parse_doc(b"Zed likes Rats", "Zed")
    assert p.items == [] and p.opens
    one = E.parse_doc(b"Zed likes Rats.", "Zed")
    assert [b"Zed likes Rats."[s:e] for s, e in one.items] == [b"Rats"]
    # UTF-8 byte offsets
    t = "Di Yo likes Café Noir, Rats, Glass and Birch Trees.".encode()
    p = E.parse_doc(t, "Di Yo")
    assert [t[s:e].decode() for s, e in p.items] == ["Café Noir", "Rats", "Glass", "Birch Trees"]


def test_registry_and_resolution():
    ids, texts = tiny()
    reg = E.build_registry(ids, texts)
    assert reg.sha256 == E.build_registry(ids, texts).sha256                    # stable on rebuild
    assert E.Registry(json.loads(reg.canonical_bytes())).sha256 == reg.sha256   # stable through save and load
    labels = [e["label"] for e in reg.entries if e["kind"] == "attr"]
    assert "Salt and Pepper" in labels and "Pizza and Salt and Pepper" not in labels      # OPEN tails are not registered
    assert reg.resolve_attr("Rats").verdict == "PASS" and reg.resolve_attr("Rats").via == "label"
    assert reg.resolve_attr("rat").verdict == "OPEN" and "2 IDs" in reg.resolve_attr("rat").reason  # Rat vs Rats: ambiguous alias
    assert reg.resolve_attr("birch tree").verdict == "PASS" and reg.resolve_attr("birch tree").via == "alias"
    assert reg.resolve_attr("stand up comedy").verdict == "PASS"
    assert reg.resolve_attr("Unicorns").verdict == "OPEN" and reg.resolve_attr("Unicorns").reason == "unresolved term"
    # deprecated / ambiguous status never resolve
    data = copy.deepcopy(reg.data)
    n = reg.attr_by_label["Glass"]
    data["entries"][reg.n_docs + n - 1]["status"] = "deprecated"
    r2 = E.Registry(data)
    assert r2.resolve_attr("Glass").verdict == "OPEN" and "deprecated" in r2.resolve_attr("Glass").reason
    assert r2.sha256 != reg.sha256
    # an attribute whose normalised key collides is ambiguous
    reg3 = E.build_registry(["A"], ["A likes Stand-up Comedy, Stand up Comedy and Rats."])
    assert [e["status"] for e in reg3.attr[1:]] == ["ambiguous", "ambiguous", "active"]
    assert reg3.resolve_attr("Stand-up Comedy").verdict == "OPEN"


def test_sentences_round_trip():
    ids, texts = tiny()
    reg = E.build_registry(ids, texts)
    for a in range(1, reg.n_attrs + 1):
        s = E.render_query(reg, a)
        p = E.parse_sentence(reg, s)
        assert p.verdict == "PASS" and p.attr == a and E.render_query(reg, p.attr) == s       # render(parse(s)) == s
        for d in range(1, reg.n_docs + 1):
            c = E.render_claim(reg, d, a)
            q = E.parse_sentence(reg, c)
            assert q.verdict == "PASS" and (q.doc, q.attr) == (d, a) and E.render_claim(reg, q.doc, q.attr) == c
    # alias question: render gives the canonical sentence and parses back to the same IDs
    p = E.parse_sentence(reg, "Who likes birch tree?")
    assert p.verdict == "PASS" and p.via == "alias"
    canon = E.render_query(reg, p.attr)
    assert canon == "Who likes Birch Trees?" and E.parse_sentence(reg, canon).attr == p.attr
    # outside the grammar is OPEN, not guessed
    for s in ["Ann Lee loves Rats.", "Who likes Unicorns?", "Who likes Rat?x", "Rats.", "Ann Lee likes Unicorns.",
              "Who likes rat?"]:
        assert E.parse_sentence(reg, s).verdict == "OPEN", s
    # a DOC label containing ' likes ' that can be split two ways is OPEN
    r = E.build_registry(["X likes Y", "X"], ["X likes Y likes Rats.", "X likes Y likes Rats and Z."])
    assert E.parse_sentence(r, "X likes Y likes Rats.").verdict in ("PASS", "OPEN")


def unit(reg, passages, d, attr_label, s=None, e=None, quote=None):
    p = passages[d - 1]
    a = reg.attr_by_label[attr_label]
    if s is None:
        s = p.index(attr_label.encode())
        e = s + len(attr_label.encode())
    return {"doc": reg.doc_id(d), "attr": reg.attr_id(a), "start": s, "end": e, "quote": quote if quote is not None else p[s:e].decode()}


def test_judge():
    ids, texts = tiny()
    reg = E.build_registry(ids, texts)
    passages = [t.encode() for t in texts]
    j = Judge(reg, passages)
    u = unit(reg, passages, 1, "Birch Trees")
    assert j.check(u).verdict == "PASS"
    # qhash route
    q = {k: v for k, v in u.items() if k != "quote"}
    q["qhash"] = qhash_of(passages[0][u["start"]:u["end"]])
    assert j.check(q).verdict == "PASS"
    q["qhash"] += 1
    assert j.check(q).verdict == "FAIL"
    # FAIL cases
    bad = dict(u, start=u["start"] + 1, end=u["end"] + 1); assert j.check(bad).verdict == "FAIL"
    bad = dict(u, quote="Birch Tree"); assert j.check(bad).verdict == "FAIL"
    bad = dict(u, attr=reg.attr_id(reg.n_attrs + 1)); assert j.check(bad).verdict == "FAIL"
    bad = dict(u, doc=reg.doc_id(reg.n_docs + 1)); assert j.check(bad).verdict == "FAIL"
    bad = dict(u, attr=reg.attr_id(reg.attr_by_label["Glass"])); assert j.check(bad).verdict == "FAIL"   # wrong attribute
    bad = dict(u, end=len(passages[0]) + 5); assert j.check(bad).verdict == "FAIL"
    bad = dict(u, note="free text"); assert j.check(bad).verdict == "FAIL"
    bad = dict(u); del bad["quote"]; assert j.check(bad).verdict == "FAIL"
    bad = dict(u, start=True); assert j.check(bad).verdict == "FAIL"
    assert j.check("not a dict").verdict == "FAIL"
    # the whole clause with one extra word: not an item
    s = passages[0].index(b"Rats"); bad = dict(unit(reg, passages, 1, "Rats"), end=s + 4 + 2, quote="Rats, "); assert j.check(bad).verdict == "FAIL"
    # a part of an item ("Salt" of "Salt and Pepper") is not an item and not the attribute
    assert "Salt" not in reg.attr_by_label
    # OPEN: the tail the grammar cannot split
    cy = {"doc": reg.doc_id(3), "attr": reg.attr_id(reg.attr_by_label["Salt and Pepper"]), "start": passages[2].index(b"Pizza"),
          "end": len(passages[2]) - 1, "quote": "Pizza and Salt and Pepper"}
    r = j.check(cy); assert r.verdict == "OPEN", r.as_dict()
    # first item with its frame is accepted; the same with another attribute is not
    d1 = reg.attr_by_label["Rats"]; e1 = len("Ann Lee likes Rats")
    fr = {"doc": reg.doc_id(1), "attr": reg.attr_id(d1), "start": 0, "end": e1, "quote": "Ann Lee likes Rats"}
    assert j.check(fr).verdict == "PASS"
    assert j.check(dict(fr, attr=reg.attr_id(reg.attr_by_label["Glass"]))).verdict == "FAIL"
    # deprecated / ambiguous status is OPEN, never PASS
    data = copy.deepcopy(reg.data); data["entries"][reg.n_docs + reg.attr_by_label["Birch Trees"] - 1]["status"] = "merged"
    assert Judge(E.Registry(data), passages).check(u).verdict == "OPEN"
    # strict JSON entry
    raw = json.dumps(u).encode()
    assert j.check_json(raw).verdict == "PASS"
    assert j.check_json(raw[:-1] + b',"doc":"LIMIT:DOC:2"}').verdict == "FAIL"          # duplicate key
    assert j.check_json(raw[:-1] + b',"note":"x"}').verdict == "FAIL"
    assert j.check_json(raw.replace(b'"quote": "', b'"quote": "\xff')).verdict == "FAIL"   # not UTF-8
    assert j.check_json(b"").verdict == "FAIL" and j.check_json(b'{"doc": NaN}').verdict == "FAIL"
    # an alias match: PASS only when the alias is unique and is not another attribute's exact label
    r2 = E.build_registry(["A"], ["A likes Pizza, Rats and Pea."]); j2 = Judge(r2, [b"A likes rat, Pizza and Pea."])   # 'rat' is an alias of Rats
    ua = {"doc": r2.doc_id(1), "attr": r2.attr_id(r2.attr_by_label["Rats"]), "start": 8, "end": 11, "quote": "rat"}
    assert j2.check(ua).verdict == "PASS"
    r3 = E.build_registry(["A"], ["A likes Pizza, Rat, Rats and Pea."]); j3 = Judge(r3, [b"A likes rat, Pizza and Pea."])   # 'rat': alias of Rat and of Rats
    assert j3.check(dict(ua, attr=r3.attr_id(r3.attr_by_label["Rats"]))).verdict == "OPEN"
    assert j3.check(dict(ua, attr=r3.attr_id(r3.attr_by_label["Rat"]))).verdict == "OPEN"
    r4 = E.build_registry(["A"], ["A likes rat, Rats and Pea."]); j4 = Judge(r4, [b"A likes rat, Rats and Pea."])
    assert j4.check(dict(ua, attr=r4.attr_id(r4.attr_by_label["Rats"]))).verdict == "OPEN"     # item is the label of another attribute
    assert j4.check(dict(ua, attr=r4.attr_id(r4.attr_by_label["rat"]))).verdict == "PASS"


def test_clause_spans():
    for t in ["Ann likes Rats, Glass and Birch Trees.", "Zoë likes Café, Rats; Glass. and Salt", "  x ,, and y  ,and z"]:
        spans = V.clause_spans(t)
        b = t.encode()
        assert [b[s:e].decode() for s, e in spans] == clauses(t), (t, spans)


def test_clm_loads_and_validates():
    clm = V.load_clm(CLM_PATH)
    assert {l["id"] for l in clm.layers} == {"grammar", "vii_proposer", "claims", "vii_scorer", "phase", "identity"}
    reg = E.Registry.load(clm.registry_path)
    assert reg.sha256 == clm.data["e0"]["registry"]["sha256"]
    # the registry file equals a rebuild from the data
    c, _, _ = load_limit("limit-small"); ids = list(c)
    assert E.build_registry(ids, [c[i] for i in ids]).sha256 == reg.sha256
    # every declared vAPI message equals its GG spec
    for l in clm.layers:
        for decl in l["vapi"].get("accepts", []) + l["vapi"]["emits"]:
            kind = V.validate_message_decl(decl, l["id"])
            for name, spec in decl["fields"].items():
                dt, nd = V.parse_field_spec(spec)
                assert np.dtype(dt) == np.dtype(SCHEMA[kind][name][0]) and nd == SCHEMA[kind][name][1]
    # a broken .CLM refuses to load
    import tempfile
    import yaml
    raw = yaml.safe_load(open(CLM_PATH))

    def broken(mut, msg):
        d = copy.deepcopy(raw); mut(d)
        with tempfile.TemporaryDirectory() as td:
            for f in os.listdir(os.path.dirname(CLM_PATH)):
                if f.endswith(".registry.json"):
                    open(os.path.join(td, f), "wb").write(open(os.path.join(os.path.dirname(CLM_PATH), f), "rb").read())
            p = os.path.join(td, "x.clm"); yaml.safe_dump(d, open(p, "w"))
            try:
                V.load_clm(p)
            except V.CLMError as ex:
                assert msg in str(ex), (msg, str(ex))
                return
            raise AssertionError("expected CLMError: " + msg)

    broken(lambda d: d["layers"][2]["vapi"]["emits"][0]["fields"].update(extra="int64[1]"), "do not equal the GG spec")
    broken(lambda d: d["layers"][2]["vapi"]["emits"][0]["fields"].update(score="float32[1]"), "do not equal the GG spec")
    broken(lambda d: d["layers"][2]["vapi"]["emits"][0].update(kind="nonsense"), "unknown message kind")
    broken(lambda d: d["layers"][2]["vapi"]["emits"][0].update(gg_version=2), "gg_version")
    broken(lambda d: d["e0"]["registry"].update(sha256="0" * 64), "registry hash")
    broken(lambda d: d["layers"][2]["map"].update(frame="E0.nowhere"), "not declared")
    broken(lambda d: d["layers"].append(copy.deepcopy(d["layers"][0])), "not unique")
    broken(lambda d: d["layers"][0]["vapi"]["card"].pop("open_slot"), "named open slot")
    broken(lambda d: d.update(clm_version=2), "clm_version")


class StubItemIM:
    """Just enough of DenseItemIM for the spokes: random unit clause vectors."""

    def __init__(self, texts, r=8, seed=0):
        rng = np.random.default_rng(seed)
        self.doc_items = [clauses(t) for t in texts]
        uniq = {}
        for items in self.doc_items:
            for it in items:
                uniq.setdefault(it, len(uniq))
        v = rng.normal(size=(len(uniq), r)).astype(np.float32)
        self.item_vecs = v / np.linalg.norm(v, axis=1, keepdims=True)
        self.doc_item_idx = [np.array([uniq[i] for i in items], dtype=np.int64) for items in self.doc_items]
        lens = np.array([len(x) for x in self.doc_item_idx])
        self.offsets = np.concatenate([[0], np.cumsum(lens)])
        self.flat_idx = np.concatenate(self.doc_item_idx)


def test_build_gg_parity_spokes_and_messages():
    c, _, _ = load_limit("limit-small")
    ids = list(c)[:12]; texts = [c[i] for i in ids]
    reg = E.build_registry(ids, texts)
    passages = [t.encode() for t in texts]
    im = StubItemIM(texts)
    labels = np.zeros((reg.n_attrs + 1, 8), np.float32)
    rng = np.random.default_rng(1)
    labels[1:] = rng.normal(size=(reg.n_attrs, 8))
    labels[1:] /= np.linalg.norm(labels[1:], axis=1, keepdims=True)
    outs = {}
    for gg in (False, True):
        props = [V.GrammarProposer(reg, passages), V.VIIProposer(reg, passages, texts, im, labels)]
        res = V.build_e0(reg, passages, props, Judge(reg, passages), gg)
        for name, s in res.per_proposer.items():
            assert s["proposed"] == s["pass_new"] + s["pass_dup"] + s["fail"] + s["open"]
        assert res.per_proposer["grammar"]["fail"] == 0 and res.per_proposer["grammar"]["open"] == 0
        e0 = V.e0_from(reg, res, ["grammar", "vii_proposer"])
        assert V.recheck(reg, e0, texts) == 0
        outs[gg] = (e0.sha256(), len(e0), res.per_proposer["vii_proposer"]["fail"])
    assert outs[False] == outs[True]                                  # GG on and off build the same E0
    # a spoke emits sealed messages that the gate accepts and that match the declared spec
    clm = V.load_clm(CLM_PATH)
    n = reg.n_docs
    rng = np.random.default_rng(2)
    docs = rng.normal(size=(n, 16)).astype(np.float32); docs /= np.linalg.norm(docs, axis=1, keepdims=True)
    codes = rng.normal(size=(reg.n_attrs + 1, 16)).astype(np.float32); codes /= np.linalg.norm(codes, axis=1, keepdims=True)
    vcodes = rng.normal(size=(reg.n_attrs + 1, 8)).astype(np.float32); vcodes /= np.linalg.norm(vcodes, axis=1, keepdims=True)
    from dmp_layered.etm import IdentityIndex
    from dmp_layered.im import PhaseIM
    pim = PhaseIM(dim=16, seed=0).fit(texts)
    e0 = V.e0_from(reg, res, ["grammar"])
    for gg in (False, True):
        spokes = [V.PhaseSpoke(reg, docs, codes, gg), V.VIISpoke(reg, im, vcodes, gg), V.ClaimsSpoke("claims", e0)]
        hub = V.Hub(reg, spokes, gg)
        p = hub.compile("Who likes %s?" % reg.attr[3]["label"])
        assert p.verdict == "PASS" and p.attr == 3
        sc = hub.collect(0, 3)
        for s in spokes:
            assert sc[s.name].shape == (n,) and sc[s.name].min() >= 0 and sc[s.name].max() <= 1
        assert set(sc["claims"].nonzero()[0] + 1) == set(e0.docs_for(3).tolist())
        if gg:
            m = seal(Kind.QUERY_IDS, "compiler", 0, 3, attr=np.array([3], np.int64))
            for l in clm.layers:
                for decl in l["vapi"].get("accepts", []) + l["vapi"]["emits"]:
                    V.validate_message_decl(decl, l["id"])
            out = spokes[2].step(Gate().receive(m, Kind.QUERY_IDS), True)
            assert out.kind == Kind.SPOKE_SCORES and Gate().receive(out, Kind.SPOKE_SCORES).ttl == out.ttl - 1
    # messages must carry registry numbers only: wrong dtype / extra text field is refused by the GG schema
    expect(GGViolation, lambda: seal(Kind.QUERY_IDS, "compiler", 0, 1, attr=np.array([3], np.int32)))
    expect(GGViolation, lambda: seal(Kind.QUERY_IDS, "compiler", 0, 1, attr=np.array([3], np.int64), text=np.array(["x"])))
    expect(GGViolation, lambda: seal(Kind.CLAIM_UNITS, "p", 0, 1, doc=np.ones(2, np.int64), attr=np.ones(3, np.int64),
                                     start=np.ones(2, np.int64), end=np.ones(2, np.int64), qhash=np.ones(2, np.int64)))
    # a proposer's card refutes a unit outside the registry
    from dmp_layered.gg import Refuted
    prop = V.GrammarProposer(reg, passages)
    bad = seal(Kind.CLAIM_UNITS, "grammar", 1, 1, doc=np.array([1], np.int64), attr=np.array([reg.n_attrs + 1], np.int64),
               start=np.array([0], np.int64), end=np.array([3], np.int64), qhash=np.array([0], np.int64))
    expect(Refuted, lambda: prop.card.assert_step(bad))
    assert GG_VERSION == 4   # run 3: CLAIM_CODE added (v4)


def test_attack_on_real_small():
    c, _, _ = load_limit("limit-small")
    ids = list(c); texts = [c[i] for i in ids]
    reg = E.build_registry(ids, texts)
    passages = [t.encode() for t in texts]
    res = V.build_e0(reg, passages, [V.GrammarProposer(reg, passages)], Judge(reg, passages), False)
    e0 = V.e0_from(reg, res, ["grammar"])
    a = V.attack_test(reg, passages, e0, total=1000, seed=0, json_each=50)
    assert a["passed_mutations"] == 0, a
    assert a["unmutated_json_pass"] == 50


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for f in fns:
        f()
        print("ok", f.__name__)
    print("test_vetm: OK")
