"""vII = the defined encoding / decoding pattern (codec) of one hyper-layer; one door (GG channel) per layer to E0.

Steven (2026-12-09, relayed): "vIIs are the defined encoding/decoding pattern for each hyper layer. Hyper-Layering takes
advantage of the uniqueness of binary, that lets you encode meaning through an XOR and compress it to its ultimate state by
dropping the leading 0. This enables lightning fast transcode, as our toy shows. The GG-Channel is the one door per layer to
the root E0 ETM. An IM wire contract should be roughly a vII."

The toy followed here: StevenHrovat/im @ 6b37eb2, arsenal/core/ArsenalCore/Toy.lean (rotl, rotr, rotl_eq_double_iff,
moin_byte, rotl_never_smelly) and arsenal/Arsenal/Decode.lean (Smelly enc dec x := dec (enc x) != x; never_smelly_iff).
The toy has no XOR; the XOR step is from Steven's sentence.

OUR operationalisation (labelled [I] in docs/run3-preregistration.md, amendment 1):
  * XorLeadCodec, symbolic layers: each integer column is XORed with its previous value in the same column (the first with
    the reference 0; mode "prev"), or with a fixed 64-bit key of the layer (mode "key", the variant first pre-registered),
    then every word keeps only its bit_length bits (its leading zeros are dropped; what is left starts with a 1, so by
    rotl_eq_double_iff one more left rotation would no longer be a doubling: nothing more to drop). Layout: [n: 32 bits]
    then per column [n lengths of 7 bits][the kept bits, most significant first]; packed into bytes.
  * NumericVII, numeric layers: encode(E0 claim) = the layer's IM code of the claim's canonical sentence; decode(code) =
    the registry entry with the nearest code. Not injective in general, so it can be smelly; the rate is measured.
  * Door: the one GG door of a layer: its Gate (second check of every GG message) and its codec.
"""
import hashlib
import json
from collections import Counter
from typing import Dict, List, Sequence

import numpy as np

from .gg import Gate, GGMessage, Kind, seal, compose


# ---- the toy, ported (checked against the Lean statements in tests/test_vii.py) --------------------------------

def rotl(n: int, x: int) -> int:
    """Toy.lean: rotl n x = (2 * x) % 2 ^ n + x / 2 ^ (n - 1)."""
    return (2 * x) % 2 ** n + x // 2 ** (n - 1)


def rotr(n: int, x: int) -> int:
    """Toy.lean: rotr n x = x / 2 + (x % 2) * 2 ^ (n - 1)."""
    return x // 2 + (x % 2) * 2 ** (n - 1)


def smelly(enc, dec, x) -> bool:
    """Decode.lean: Smelly enc dec x := dec (enc x) != x."""
    return dec(enc(x)) != x


# ---- the symbolic codec ----------------------------------------------------------------------------------------

LEN_BITS = 7          # bit lengths 0..64
_SHIFTS = np.arange(63, -1, -1, dtype=np.uint64)


def _bit_length(x: np.ndarray) -> np.ndarray:
    """bit_length of uint64 words, vectorised (0 for 0)."""
    x = x.astype(np.uint64)
    out = np.zeros(x.shape, dtype=np.int64)
    for s in (32, 16, 8, 4, 2, 1):
        hi = x >> np.uint64(s)
        m = hi != 0
        out[m] += s
        x = np.where(m, hi, x)
    out += (x != 0)
    return out


def _uint_bits(x: np.ndarray, width: int) -> np.ndarray:
    """Bits (MSB first) of the low `width` bits of each word: [n, width] uint8."""
    sh = np.arange(width - 1, -1, -1, dtype=np.uint64)
    return ((x[:, None] >> sh[None, :]) & np.uint64(1)).astype(np.uint8)


def _layer_key(layer: str, field: str) -> np.uint64:
    return np.uint64(int.from_bytes(hashlib.sha256(("vII|%s|%s" % (layer, field)).encode()).digest()[:8], "big"))


class XorLeadCodec:
    """encode(dict of int64 columns, equal length) -> bytes;  decode(bytes) -> the same dict. Lossless (never smelly)."""

    def __init__(self, layer: str, fields: Sequence[str], mode: str = "prev"):
        if mode not in ("prev", "key"):
            raise ValueError(mode)
        self.layer, self.fields, self.mode = layer, list(fields), mode
        self.keys = {f: _layer_key(layer, f) for f in self.fields}

    def _xor(self, f: str, u: np.ndarray) -> np.ndarray:
        if self.mode == "key":
            return u ^ self.keys[f]
        prev = np.concatenate([np.zeros(1, np.uint64), u[:-1]])
        return u ^ prev

    def encode(self, cols: Dict[str, np.ndarray]) -> bytes:
        n = len(cols[self.fields[0]])
        parts = [_uint_bits(np.array([n], np.uint64), 32).ravel()]
        for f in self.fields:
            u = np.ascontiguousarray(cols[f], dtype=np.int64).view(np.uint64)
            if len(u) != n:
                raise ValueError("unequal column lengths")
            x = self._xor(f, u)
            L = _bit_length(x)
            parts.append(_uint_bits(L.astype(np.uint64), LEN_BITS).ravel())
            if n:
                bits = _uint_bits(x, 64)
                keep = np.arange(64)[None, :] >= (64 - L)[:, None]     # drop the leading zeros
                parts.append(bits[keep])
        return np.packbits(np.concatenate(parts)).tobytes()

    def decode(self, data: bytes) -> Dict[str, np.ndarray]:
        b = np.unpackbits(np.frombuffer(data, dtype=np.uint8))
        w32 = (np.uint64(1) << np.arange(31, -1, -1, dtype=np.uint64))
        n = int((b[:32].astype(np.uint64) * w32).sum())
        pos = 32
        out = {}
        wl = (np.uint64(1) << np.arange(LEN_BITS - 1, -1, -1, dtype=np.uint64))
        for f in self.fields:
            L = (b[pos:pos + n * LEN_BITS].reshape(n, LEN_BITS).astype(np.uint64) * wl).sum(axis=1).astype(np.int64)
            pos += n * LEN_BITS
            total = int(L.sum())
            pay = b[pos:pos + total]
            pos += total
            if n:
                starts = np.concatenate([[0], np.cumsum(L)[:-1]])
                j = np.arange(64)[None, :]
                valid = j < L[:, None]
                idx = np.where(valid, starts[:, None] + j, 0)
                bits = np.where(valid, pay[np.minimum(idx, max(total - 1, 0))] if total else 0, 0).astype(np.uint64)
                sh = np.where(valid, (L[:, None] - 1 - j), 0).astype(np.uint64)
                x = np.bitwise_or.reduce(np.where(valid, bits << sh, np.uint64(0)), axis=1).astype(np.uint64)
            else:
                x = np.zeros(0, np.uint64)
            if self.mode == "key":
                u = x ^ self.keys[f]
            else:
                u = np.bitwise_xor.accumulate(x) if n else x
            out[f] = u.view(np.int64)
        return out


class PlainCodec:
    """The plain baseline: fixed-width int64 columns, tobytes / frombuffer; no XOR, nothing dropped."""

    def __init__(self, fields: Sequence[str]):
        self.fields = list(fields)

    def encode(self, cols):
        return b"".join(np.ascontiguousarray(cols[f], dtype=np.int64).tobytes() for f in self.fields)

    def decode(self, data):
        a = np.frombuffer(data, dtype=np.int64).reshape(len(self.fields), -1)
        return {f: a[i] for i, f in enumerate(self.fields)}


class JsonCodec:
    def __init__(self, fields: Sequence[str]):
        self.fields = list(fields)

    def encode(self, cols):
        n = len(cols[self.fields[0]])
        lists = [np.asarray(cols[f]).tolist() for f in self.fields]
        return json.dumps([dict(zip(self.fields, row)) for row in zip(*lists)] if n else []).encode()

    def decode(self, data):
        rows = json.loads(data)
        return {f: np.array([r[f] for r in rows], dtype=np.int64) for f in self.fields}


UNIT_FIELDS = ("doc", "attr", "start", "end", "qhash")


def ultimate(codec_bytes: bytes, codec: XorLeadCodec) -> bool:
    """Every kept word starts with a 1 (nothing more to drop): read back the lengths and the first kept bit of each word."""
    b = np.unpackbits(np.frombuffer(codec_bytes, dtype=np.uint8))
    n = int("".join(map(str, b[:32])), 2)
    pos = 32
    wl = (1 << np.arange(LEN_BITS - 1, -1, -1))
    for _ in codec.fields:
        L = (b[pos:pos + n * LEN_BITS].reshape(n, LEN_BITS) * wl).sum(axis=1)
        pos += n * LEN_BITS
        starts = pos + np.concatenate([[0], np.cumsum(L)[:-1]]).astype(np.int64)
        nz = L > 0
        if np.any(b[starts[nz]] != 1):
            return False
        pos += int(L.sum())
    return True


# ---- the door --------------------------------------------------------------------------------------------------

class Door:
    """The one GG door of a layer to E0: every message of the layer passes this Gate; claim units cross as CLAIM_CODE."""

    def __init__(self, layer: str, mode: str = "prev"):
        self.layer = layer
        self.gate = Gate()
        self.codec = XorLeadCodec(layer, UNIT_FIELDS, mode)
        self.passed = Counter()
        self.bytes_units = [0, 0]      # (bytes of CLAIM_CODE, units)

    def receive(self, msg: GGMessage, expect: Kind) -> GGMessage:
        r = self.gate.receive(msg, expect)
        self.passed[expect.value] += 1
        return r

    def send_units(self, units: GGMessage, ttl: int = 2) -> GGMessage:
        """The layer side: its sealed CLAIM_UNITS (already checked by its card) -> one sealed CLAIM_CODE."""
        code = self.codec.encode(units.fields)
        self.bytes_units[0] += len(code); self.bytes_units[1] += len(units.fields["doc"])
        return seal(Kind.CLAIM_CODE, units.sender, units.query_index, ttl, code=np.frombuffer(code, dtype=np.uint8).copy())

    def receive_units(self, msg: GGMessage) -> Dict[str, np.ndarray]:
        """The E0 side: the door's check, then decode."""
        r = self.receive(msg, Kind.CLAIM_CODE)
        return self.codec.decode(r.fields["code"].tobytes())


# ---- numeric layers ---------------------------------------------------------------------------------------------

class NumericVII:
    """encode(E0 entry number) -> the layer code (row of `codes`); decode(code) -> the entry with the nearest code."""

    def __init__(self, name: str, codes: np.ndarray, gg: bool):
        self.name, self.codes, self.gg = name, codes, gg     # row 0 unused (registry numbers start at 1)

    def encode(self, n: int) -> np.ndarray:
        return self.codes[n]

    def decode_many(self, vecs: np.ndarray, chunk: int = 1024) -> np.ndarray:
        from .gg import gg_unpack
        out = np.zeros(len(vecs), dtype=np.int64)
        C = self.codes[1:]
        Cz = gg_unpack(C) if self.gg else None
        for s in range(0, len(vecs), chunk):
            v = vecs[s:s + chunk]
            if self.gg:
                sims = np.abs(Cz @ np.conj(gg_unpack(v)).T).T
            else:
                sims = v @ C.T
            out[s:s + chunk] = np.argmax(sims, axis=1) + 1
        return out

    def smelly_rate(self) -> dict:
        n = len(self.codes) - 1
        dec = self.decode_many(self.codes[1:])
        bad = int(np.sum(dec != np.arange(1, n + 1)))
        return {"entries": n, "smelly": bad, "rate": bad / max(1, n)}
