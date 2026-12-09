"""Run 3: the vII codecs, the toy's facts re-checked in Python, the doors. Run: python code/tests/test_vii.py (or pytest)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from dmp_layered.gg import GGViolation, Kind, seal  # noqa: E402
from dmp_layered.vii import (UNIT_FIELDS, Door, JsonCodec, NumericVII, PlainCodec, XorLeadCodec, _bit_length, rotl,  # noqa: E402
                             rotr, smelly, ultimate)


def test_toy_facts():
    # moin_byte / rotl_eq_double_iff (Toy.lean): rotl 8 b = 2 b  <->  b < 128, on all 256 bytes
    assert all((rotl(8, b) == 2 * b) == (b < 128) for b in range(256))
    # rotl_never_smelly: rotr 8 (rotl 8 b) = b on all bytes
    assert all(not smelly(lambda x: rotl(8, x), lambda y: rotr(8, y), b) for b in range(256))
    # vx_rotl: every byte of "vxunderground" has a leading 0, so rotl 8 doubles it
    vx = [ord(c) for c in "vxunderground"]
    assert [rotl(8, b) for b in vx] == [2 * b for b in vx]
    # rotl_eq_double_iff for every word of 1..16 bits (exhaustive)
    for n in range(1, 17):
        for x in range(2 ** n):
            assert (rotl(n, x) == 2 * x) == (x < 2 ** (n - 1)), (n, x)
            assert rotr(n, rotl(n, x)) == x


def test_bit_length():
    rng = np.random.default_rng(0)
    xs = np.concatenate([np.array([0, 1, 2, 3, 2 ** 63, 2 ** 64 - 1], dtype=np.uint64),
                         rng.integers(0, 2 ** 63, 2000, dtype=np.uint64)])
    assert _bit_length(xs).tolist() == [int(x).bit_length() for x in xs.tolist()]


def _cols(rng, n):
    return {"doc": np.full(n, int(rng.integers(1, 50000)), np.int64), "attr": rng.integers(1, 2000, n).astype(np.int64),
            "start": np.sort(rng.integers(0, 500, n)).astype(np.int64), "end": np.sort(rng.integers(500, 900, n)).astype(np.int64),
            "qhash": rng.integers(-2 ** 63, 2 ** 63 - 1, n, dtype=np.int64)}


def test_round_trip_and_ultimate():
    rng = np.random.default_rng(1)
    for mode in ("prev", "key"):
        c = XorLeadCodec("grammar", UNIT_FIELDS, mode)
        for n in (0, 1, 2, 45, 1000):
            x = _cols(rng, n)
            b = c.encode(x)
            y = c.decode(b)
            assert all(np.array_equal(x[f], y[f]) for f in UNIT_FIELDS), (mode, n)
            assert ultimate(b, c)
    # extreme values
    c = XorLeadCodec("grammar", UNIT_FIELDS)
    x = {f: np.array([0, -1, 2 ** 63 - 1, -2 ** 63, 0], np.int64) for f in UNIT_FIELDS}
    y = c.decode(c.encode(x))
    assert all(np.array_equal(x[f], y[f]) for f in UNIT_FIELDS)
    for C in (PlainCodec(UNIT_FIELDS), JsonCodec(UNIT_FIELDS)):
        x = _cols(rng, 45)
        y = C.decode(C.encode(x))
        assert all(np.array_equal(x[f], y[f]) for f in UNIT_FIELDS)


def test_layers_have_their_own_code():
    rng = np.random.default_rng(2)
    x = _cols(rng, 45)
    a, b = XorLeadCodec("grammar", UNIT_FIELDS, "key"), XorLeadCodec("vii_proposer", UNIT_FIELDS, "key")
    assert a.encode(x) != b.encode(x)
    # decoding with the wrong layer's codec is smelly
    y = b.decode(a.encode(x))
    assert not all(np.array_equal(x[f], y[f]) for f in UNIT_FIELDS)


def test_door():
    rng = np.random.default_rng(3)
    x = _cols(rng, 45)
    d = Door("grammar")
    units = seal(Kind.CLAIM_UNITS, "grammar", 7, 2, **x)
    msg = d.send_units(units)
    assert msg.kind == Kind.CLAIM_CODE and msg.fields["code"].dtype == np.uint8
    y = d.receive_units(msg)
    assert all(np.array_equal(x[f], y[f]) for f in UNIT_FIELDS)
    assert d.passed["claim_code"] == 1
    # a changed byte is caught at the door
    bad = msg.fields["code"].copy(); bad[5] ^= 1
    forged = type(msg)(msg.version, msg.kind, msg.sender, msg.query_index, msg.ttl, {"code": bad}, msg.digest)
    try:
        d.receive_units(forged)
        raise AssertionError("forged code accepted")
    except GGViolation:
        pass


def test_numeric_vii():
    rng = np.random.default_rng(4)
    C = rng.normal(size=(51, 16)).astype(np.float32)
    C /= np.linalg.norm(C, axis=1, keepdims=True)
    C[0] = 0
    v = NumericVII("phase", C, gg=False)
    assert v.smelly_rate()["smelly"] == 0
    C2 = C.copy(); C2[7] = C2[3]                     # two entries with the same code: one of them is smelly
    assert NumericVII("phase", C2, gg=False).smelly_rate()["smelly"] == 1


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok", name)
