"""Unit tests for component contracts and executable verifiers (code/dmp_layered/contracts.py)."""
import numpy as np
import pytest

from dmp_layered.contracts import (
    CONTRACTS,
    ContractViolation,
    verify_gate_double_check,
    verify_judge_no_implicit_pass,
    verify_spoke_isolation,
    verify_vapi_card_refutes_on_violation,
)
from dmp_layered.e0 import build_registry
from dmp_layered.gg import Kind, VAPICard, seal
from dmp_layered.judge import Judge
from dmp_layered.vetm import ClaimsSpoke, E0Claims, Hub, Spoke, scores_in_range
from dmp_layered.vii import Door


def _mini_world():
    texts = ["Alice likes Bagels.", "Bob likes Apples.", "Cara likes Bagels, Apples."]
    reg = build_registry(["Alice", "Bob", "Cara"], texts)
    passages = [t.encode("utf-8") for t in texts]
    a_bagels = reg.attr_by_label["Bagels"]
    a_apples = reg.attr_by_label["Apples"]
    e0 = E0Claims(3, 2, [1, 2, 3, 3], [a_bagels, a_apples, a_bagels, a_apples], [12, 10, 11, 19], [18, 16, 17, 25])
    return reg, passages, e0


def test_all_core_components_have_complete_contracts():
    expected = {"e0", "vapi", "spokes", "gg_gate", "judge", "hub"}
    assert set(CONTRACTS.keys()) == expected
    for name, c in CONTRACTS.items():
        assert c.name == name
        assert len(c.owns) >= 1
        assert len(c.calls) >= 1
        assert len(c.must_not_do) >= 1


def test_verify_spoke_isolation_passes_for_isolated_spokes():
    reg, _, e0 = _mini_world()
    s1 = ClaimsSpoke("claims_a", e0)
    s2 = ClaimsSpoke("claims_b", e0)
    for gg_mode in (False, True):
        hub = Hub(reg, [s1, s2], gg=gg_mode)
        a_bagels = reg.attr_by_label["Bagels"]
        scores = verify_spoke_isolation(hub, attr=a_bagels, qi=0)
        assert set(scores.keys()) == {"claims_a", "claims_b"}
        assert np.array_equal(scores["claims_a"], np.array([1.0, 0.0, 1.0]))


def test_verify_spoke_isolation_catches_leaky_spoke():
    reg, _, e0 = _mini_world()
    shared_state = {"seen_other": False}

    class WriterSpoke(Spoke):
        def __init__(self):
            self.name = "writer"
            self.door = Door("writer")
            self.card = VAPICard("writer", "scores in [0,1]", "test", scores_in_range(reg.n_docs))

        def raw(self, attr: int) -> np.ndarray:
            shared_state["seen_other"] = True
            return np.array([0.5, 0.5, 0.5])

        def step(self, q, gg):
            return self._out(q, self.raw(int(q.fields["attr"][0])))

    class LeakySpoke(Spoke):
        def __init__(self):
            self.name = "leaky"
            self.door = Door("leaky")
            self.card = VAPICard("leaky", "scores in [0,1]", "test", scores_in_range(reg.n_docs))

        def raw(self, attr: int) -> np.ndarray:
            val = 0.9 if shared_state["seen_other"] else 0.1
            shared_state["seen_other"] = False
            return np.array([val, 0.0, 0.0])

        def step(self, q, gg):
            return self._out(q, self.raw(int(q.fields["attr"][0])))

    hub = Hub(reg, [WriterSpoke(), LeakySpoke()], gg=True)
    with pytest.raises(ContractViolation, match=r"spoke (isolation violated|order dependence detected)"):
        verify_spoke_isolation(hub, attr=1)


def test_verify_gate_double_check_and_vapi_refutation():
    msg = seal(Kind.QUERY_IDS, "compiler", 1, 3, attr=np.array([1], dtype=np.int64))
    verify_gate_double_check(msg)

    card = VAPICard("spoke.test", "scores in [0, 1]", "R136a1: test", scores_in_range(3))
    bad = seal(
        Kind.SPOKE_SCORES,
        "spoke.test",
        1,
        2,
        doc=np.array([1, 2], dtype=np.int64),
        score=np.array([0.5, 1.5], dtype=np.float64),
    )
    verify_vapi_card_refutes_on_violation(card, bad)


def test_verify_judge_no_implicit_pass():
    reg, passages, _ = _mini_world()
    judge = Judge(reg, passages)
    bad_units = [
        {"doc": "LIMIT:DOC:99", "attr": "LIMIT:ATTR:1", "start": 0, "end": 5, "quote": "Alice"},
        {"doc": "LIMIT:DOC:1", "attr": "LIMIT:ATTR:1", "start": 12, "end": 18, "quote": "Bagels", "extra": 1},
        {"doc": "LIMIT:DOC:1", "attr": "LIMIT:ATTR:1", "start": 12, "end": 18, "quote": "Apples"},
        {"doc": "LIMIT:DOC:1", "attr": "LIMIT:ATTR:1", "start": 0, "end": 500, "quote": "Bagels"},
    ]
    verify_judge_no_implicit_pass(judge, bad_units)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
