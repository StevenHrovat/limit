"""Checks that the GG gate and vAPI cards refuse what they claim to refuse. Run: python code/tests/test_gg.py"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dmp_layered.gg import GGMessage, GGViolation, Gate, Kind, Refuted, VAPICard, seal, unit_norm  # noqa: E402


def expect(exc, fn):
    try:
        fn()
    except exc:
        return
    raise AssertionError(f"expected {exc.__name__}")


g = Gate()
v = np.ones(4, np.float32) / 2
m = seal(Kind.QUERY_CODE, "IM", 0, 2, vec=v.copy())
assert g.receive(m, Kind.QUERY_CODE).ttl == 1
expect(GGViolation, lambda: g.receive(m, Kind.LEDGER))                                   # wrong kind
expect(GGViolation, lambda: g.receive(GGMessage(m.version, m.kind, m.sender, m.query_index, 0, m.fields, m.digest),
                                      Kind.QUERY_CODE))                                  # TTL expired
forged = GGMessage(m.version, m.kind, m.sender, m.query_index, m.ttl, {"vec": np.zeros(4, np.float32)}, m.digest)
expect(GGViolation, lambda: g.receive(forged, Kind.QUERY_CODE))                          # digest mismatch
expect(GGViolation, lambda: seal(Kind.QUERY_CODE, "IM", 0, 1, vec=v.astype(np.float64)))  # wrong dtype
expect(GGViolation, lambda: seal(Kind.QUERY_CODE, "IM", 0, 1, vec=v.copy(), extra=v.copy()))  # extra field
expect(GGViolation, lambda: seal(Kind.LEDGER, "L", 0, 1, cand=np.arange(3), fac=np.ones(2), mass=np.ones(3),
                                 best=np.zeros(3, np.int64)))                            # unequal lengths
card = VAPICard("IM", "unit norm", "none", unit_norm)
expect(Refuted, lambda: card.assert_step(seal(Kind.QUERY_CODE, "IM", 0, 1, vec=np.ones(4, np.float32))))
print("test_gg: OK")
