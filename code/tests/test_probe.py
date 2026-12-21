"""Unit tests proving the read-only, no-wake probe invariant (code/dmp_layered/probe.py)."""
import numpy as np

from dmp_layered.e0 import build_registry
from dmp_layered.gg import GGMessage, Kind, seal
from dmp_layered.judge import Judge
from dmp_layered.probe import probe_e0, probe_hub, probe_message, probe_unit
from dmp_layered.vetm import ClaimsSpoke, E0Claims, Hub, Spoke


def _mini_world():
    texts = ["Alice likes Bagels.", "Bob likes Apples."]
    reg = build_registry(["Alice", "Bob"], texts)
    passages = [t.encode("utf-8") for t in texts]
    a_bagels = reg.attr_by_label["Bagels"]
    a_apples = reg.attr_by_label["Apples"]
    e0 = E0Claims(2, 2, [1, 2], [a_bagels, a_apples], [12, 10], [18, 16])
    return reg, passages, e0


def test_probe_message_never_decrements_ttl_or_mutates():
    msg = seal(Kind.QUERY_IDS, "compiler", 7, 3, attr=np.array([1], dtype=np.int64))
    before_bytes = msg.fields["attr"].tobytes()

    for _ in range(5):
        res = probe_message(msg, expect=Kind.QUERY_IDS)
        assert res.ok
        assert res.ttl_remaining == 3
        assert res.errors == ()

    assert msg.ttl == 3
    assert msg.fields["attr"].tobytes() == before_bytes
    assert not msg.fields["attr"].flags.writeable

    # Expired / bad messages are reported cleanly without raising or mutating
    expired = GGMessage(msg.version, msg.kind, msg.sender, msg.query_index, 0, msg.fields, msg.digest)
    res_exp = probe_message(expired, expect=Kind.QUERY_IDS)
    assert not res_exp.ok
    assert not res_exp.ttl_ok
    assert res_exp.ttl_remaining == 0
    assert expired.ttl == 0

    tampered = GGMessage(msg.version, msg.kind, msg.sender, msg.query_index, 2, msg.fields, "0" * 64)
    res_tam = probe_message(tampered, expect=Kind.SPOKE_SCORES)
    assert not res_tam.ok
    assert not res_tam.kind_ok
    assert not res_tam.digest_ok


def test_probe_unit_never_mutates_judge_cache():
    reg, passages, _ = _mini_world()
    judge = Judge(reg, passages)
    assert judge._cache_doc == -1
    assert judge._cache is None

    unit_ok = {"doc": "LIMIT:DOC:1", "attr": reg.attr_id(reg.attr_by_label["Bagels"]), "start": 12, "end": 18, "quote": "Bagels"}
    r1 = probe_unit(judge, unit_ok)
    assert r1.verdict == "PASS"
    # Judge's internal cache MUST remain untouched
    assert judge._cache_doc == -1
    assert judge._cache is None

    # Even if Judge already had doc 2 cached, probing doc 1 must NOT evict or alter doc 2's cache
    unit_2 = {"doc": "LIMIT:DOC:2", "attr": reg.attr_id(reg.attr_by_label["Apples"]), "start": 10, "end": 16, "quote": "Apples"}
    assert judge.check(unit_2).verdict == "PASS"
    cached_obj = judge._cache
    assert judge._cache_doc == 2

    r_again = probe_unit(judge, unit_ok)
    assert r_again.verdict == "PASS"
    assert judge._cache_doc == 2
    assert judge._cache is cached_obj


def test_probe_e0_is_pure_read_only():
    _, _, e0 = _mini_world()
    before_hash = e0.sha256()
    before_doc = e0.doc.tobytes()

    r = probe_e0(e0)
    assert r.count == 2
    assert r.n_docs == 2
    assert r.n_attrs == 2
    assert r.sha256 == before_hash
    assert e0.sha256() == before_hash
    assert e0.doc.tobytes() == before_doc


def test_probe_hub_never_wakes_spokes_or_mutates_stats():
    reg, _, e0 = _mini_world()

    class SleepingSpySpoke(Spoke):
        name = "spy"
        woken = 0

        def raw(self, attr: int) -> np.ndarray:
            self.woken += 1
            raise AssertionError("probe_hub must never wake a spoke via raw()")

        def step(self, q: GGMessage, gg: bool) -> GGMessage:
            self.woken += 1
            raise AssertionError("probe_hub must never wake a spoke via step()")

    spy = SleepingSpySpoke()
    claims = ClaimsSpoke("claims", e0)
    hub = Hub(reg, [claims, spy], gg=True)

    res = probe_hub(hub)
    assert spy.woken == 0
    assert res.gg is True
    assert res.spoke_names == ("claims", "spy")
    assert res.card_name == "compiler.emit"
    assert res.compile_stats == {}

    # Mutating the returned compile_stats copy must not mutate hub.compile_stats
    res.compile_stats["injected"] = 99
    assert "injected" not in hub.compile_stats


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
