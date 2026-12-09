"""Narrow, typed interfaces between the parts of the layered retriever ("GG channel" and vAPI cards).

What Steven's texts say (quoted in DMP_REPORT.md with path and line):
  * GG: "the verified protocol between clusters of systems" (gravity docs/paper/D6/draft/01-part-I-dmp.md l. 43).
  * Milky Way "checks twice, by hash and TTL, that the IM is correct and a valid act, and only then sends it out as GG"
    (gravity docs/paper/D6/draft/11-outlook-settling-machine.md l. 22-23).
  * IM's wire contract: "Changing a field, a tag or the algorithm is a contract change (C4) and a new IM version"
    (im README.md l. 27-28).
  * vAPI: "a vibe API: a card asserting its circle's closure as the next step" ... "a card with one open slot, R136a1;
    refuted by one failing step" (gravity docs/paper/D6/draft/01-part-I-dmp.md l. 37); "a card states one claim with one
    open slot, a named hypothesis R136a1, never an axiom ... its box checks the claim at every step ... and one failing
    step refutes it" (gravity docs/paper/D6/draft/00-abstract-introduction.md l. 189-192).
  * The phrase "GG channel" itself does not occur in any repository we searched, and no message schema for GG exists there.
  * Steven's clarification (chat, 2026-12-09, relayed): "GG is just the content part of any external IM, so the thing that
    survived rotation (in binary just dropping the leading 0), so complex multiplication with another part."
    The binary case is in the repos: "rotating an n-bit word left is an exact doubling exactly when its leading bit is 0
    (rotl_eq_double_iff)" (im arsenal/core/ArsenalCore/Toy.lean l. 22-23).

OUR interpretation (not Steven's specification):
  * Every hand-over between two parts is one sealed GGMessage of a declared Kind. Its fields are fixed by SCHEMA
    (exact names, dtypes, ranks, equal lengths); a message is sealed with a SHA-256 digest and a TTL (doors left).
  * The receiving Gate checks version, kind, schema, digest and TTL; the sender checks the same when it seals, so each
    message is checked twice. Adding or changing a field means a new GG_VERSION, never a silent change.
  * Every part also carries a VAPICard: one claim, one named open slot (the hypothesis it rests on but cannot check),
    and a check run on every message it emits; one failing check refutes the card (raises Refuted).
  * GG content (GG_VERSION 2): a channel carries only the GG part of a code. A real code of even length 2m is read as m
    complex numbers (first half real parts, second half imaginary parts). Its global phase is redundant (a rotation
    e^{i phi} z carries the same content), so the code is rotated until its leading component is real and positive, and
    that component's imaginary part (now 0) is dropped: 2m - 1 reals cross the channel. Composition across a channel is
    complex multiplication with the other side's part, summed: c = |sum_k conj(q_k) d_k|, which is unchanged by any
    rotation of either side. This is our operationalisation of the clarification, not a definition from the repos.
  * Each part exposes one command (a typing.Protocol with one method), so a new layer, IM or certificate plugs in by
    implementing that one method on these message kinds.
"""
import hashlib
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Dict, Mapping, Protocol, Tuple

import numpy as np

GG_VERSION = 4  # 2: QUERY_CODE carries GG content (2m - 1 reals) instead of the raw code
                # 3: new kinds for the vETM (QUERY_IDS, CLAIM_UNITS, SPOKE_SCORES); fields of kinds 1 and 2 unchanged
                # 4: (run 3) new kind CLAIM_CODE: claim units in their layer's vII code (vii.XorLeadCodec bytes); others unchanged


class Kind(str, Enum):
    QUERY_CODE = "query_code"   # a query re-encoded in one layer's IM (raw code; the v1 path, kept as an ablation)
    GG_CODE = "gg_code"         # the GG content of a query code: 2m - 1 reals, leading phase removed (v2)
    LEDGER = "ledger"           # candidates with the factor paid at the last door and the mass carried
    VBOX_SET = "vbox_set"       # final candidates with closure flags (input to ranking)
    QUERY_IDS = "query_ids"     # (v3) a query compiled into E0 registry attr numbers (LIMIT:ATTR:<n>); no text
    CLAIM_UNITS = "claim_units" # (v3) proposed claim units: registry doc / attr numbers, byte span, quote hash; no text
    SPOKE_SCORES = "spoke_scores"  # (v3) one spoke's scores in [0, 1] for documents (registry doc numbers 1..N)
    CLAIM_CODE = "claim_code"   # (v4) a batch of claim units in the sending layer's vII code (bytes); no text


# field name -> (dtype, ndim). All 1-d fields of one message must have equal length.
SCHEMA: Dict[Kind, Dict[str, Tuple[type, int]]] = {
    Kind.QUERY_CODE: {"vec": (np.float32, 1)},
    Kind.GG_CODE: {"vec": (np.float32, 1)},
    Kind.LEDGER: {"cand": (np.int64, 1), "fac": (np.float64, 1), "mass": (np.float64, 1), "best": (np.int64, 1)},
    Kind.VBOX_SET: {"cand": (np.int64, 1), "mass": (np.float64, 1), "closed": (np.bool_, 1), "best": (np.int64, 1)},
    Kind.QUERY_IDS: {"attr": (np.int64, 1)},
    Kind.CLAIM_UNITS: {"doc": (np.int64, 1), "attr": (np.int64, 1), "start": (np.int64, 1), "end": (np.int64, 1),
                       "qhash": (np.int64, 1)},
    Kind.SPOKE_SCORES: {"doc": (np.int64, 1), "score": (np.float64, 1)},
    Kind.CLAIM_CODE: {"code": (np.uint8, 1)},
}
EQUAL_LENGTH = {Kind.LEDGER, Kind.VBOX_SET, Kind.CLAIM_UNITS, Kind.SPOKE_SCORES}


class GGViolation(RuntimeError):
    pass


class Refuted(RuntimeError):
    pass


@dataclass(frozen=True)
class GGMessage:
    version: int
    kind: Kind
    sender: str
    query_index: int
    ttl: int
    fields: Mapping[str, np.ndarray]
    digest: str


def _digest(version, kind, sender, query_index, fields) -> str:
    h = hashlib.sha256()
    h.update(f"{version}|{kind.value}|{sender}|{query_index}".encode())
    for name in sorted(fields):
        a = fields[name]
        h.update(name.encode()); h.update(str(a.dtype).encode()); h.update(str(a.shape).encode())
        h.update(np.ascontiguousarray(a).tobytes())
    return h.hexdigest()


def _check_schema(kind: Kind, fields: Mapping[str, np.ndarray]):
    spec = SCHEMA[kind]
    if set(fields) != set(spec):
        raise GGViolation(f"{kind.value}: fields {sorted(fields)} != schema {sorted(spec)}")
    lengths = set()
    for name, (dtype, ndim) in spec.items():
        a = fields[name]
        if not isinstance(a, np.ndarray) or a.dtype != np.dtype(dtype) or a.ndim != ndim:
            raise GGViolation(f"{kind.value}.{name}: expected {np.dtype(dtype)}[{ndim}d]")
        lengths.add(a.shape[0])
    if kind in EQUAL_LENGTH and len(lengths) > 1:
        raise GGViolation(f"{kind.value}: unequal field lengths {lengths}")


def seal(kind: Kind, sender: str, query_index: int, ttl: int, **fields) -> GGMessage:
    _check_schema(kind, fields)                       # first check: at the sender
    for a in fields.values():
        a.setflags(write=False)
    msg = GGMessage(GG_VERSION, kind, sender, query_index, ttl, dict(fields),
                    _digest(GG_VERSION, kind, sender, query_index, fields))
    return msg


class Gate:
    """The receiving door: the second check (version, kind, schema, digest, TTL). Returns the message with TTL - 1."""

    def receive(self, msg: GGMessage, expect: Kind) -> GGMessage:
        if msg.version != GG_VERSION:
            raise GGViolation(f"version {msg.version} != {GG_VERSION}")
        if msg.kind != expect:
            raise GGViolation(f"kind {msg.kind.value} != expected {expect.value}")
        if msg.ttl <= 0:
            raise GGViolation("TTL expired")
        _check_schema(msg.kind, msg.fields)
        if _digest(msg.version, msg.kind, msg.sender, msg.query_index, msg.fields) != msg.digest:
            raise GGViolation("digest mismatch: message changed in transit")
        return GGMessage(msg.version, msg.kind, msg.sender, msg.query_index, msg.ttl - 1, msg.fields, msg.digest)


@dataclass(frozen=True)
class VAPICard:
    """One claim, one named open slot, one check run on every emitted message."""
    name: str
    claim: str
    open_slot: str
    check: Callable[[GGMessage], bool]

    def assert_step(self, msg: GGMessage) -> GGMessage:
        if not self.check(msg):
            raise Refuted(f"{self.name}: claim refuted at query {msg.query_index}: {self.claim}")
        return msg


# ---- the one-command interfaces -------------------------------------------------------------------------------

class QueryEncoder(Protocol):
    """An IM for one layer: one command, query index -> GG_CODE (or raw QUERY_CODE) in this layer's code."""
    card: VAPICard

    def encode(self, query_index: int, ttl: int) -> GGMessage: ...


class Layer(Protocol):
    """A layer behind a door: one command, (LEDGER in, QUERY_CODE in its own IM) -> LEDGER out."""
    card: VAPICard

    def step(self, ledger: GGMessage, query: GGMessage) -> GGMessage: ...


class Certifier(Protocol):
    """The vBox stage: one command, LEDGER -> VBOX_SET (closure flags)."""
    card: VAPICard

    def close(self, ledger: GGMessage, query_text: str) -> GGMessage: ...


# ---- common card checks ---------------------------------------------------------------------------------------

def unit_norm(msg: GGMessage, tol: float = 1e-3) -> bool:
    n = float(np.linalg.norm(msg.fields["vec"]))
    return n == 0.0 or abs(n - 1.0) <= tol


def ledger_law(prev_mass_of: Callable[[np.ndarray], np.ndarray], delta: float = 0.0):
    """Claim of a layer: fac in [0, 1] and mass' <= e^delta * fac * mass at every candidate."""
    def check(msg: GGMessage) -> bool:
        f, m = msg.fields["fac"], msg.fields["mass"]
        prev = prev_mass_of(msg.fields["cand"])
        return bool(np.all((f >= 0) & (f <= 1)) and np.all(m <= np.exp(delta) * f * prev + 1e-12))
    return check


# ---- GG content: the part of a code that survives rotation ------------------------------------------------------

def as_complex(x: np.ndarray) -> np.ndarray:
    """Real code [re | im] of even length 2m -> m complex numbers."""
    m = x.shape[-1] // 2
    if 2 * m != x.shape[-1]:
        raise GGViolation("a GG code needs an even number of reals")
    return (x[..., :m] + 1j * x[..., m:]).astype(np.complex64)


def gg_content(z: np.ndarray) -> np.ndarray:
    """Rotate each complex code so that its leading component is real and >= 0 (the redundant phase removed)."""
    lead = z[..., :1]
    mag = np.abs(lead)
    phase = np.where(mag > 0, np.conj(lead) / np.where(mag > 0, mag, 1), 1)
    return (z * phase).astype(np.complex64)


def gg_pack(zc: np.ndarray) -> np.ndarray:
    """GG content -> 2m - 1 reals: Re z_0, Re z_1..z_{m-1}, Im z_1..z_{m-1} (Im z_0 = 0 is dropped)."""
    return np.concatenate([zc.real, zc.imag[..., 1:]], axis=-1).astype(np.float32)


def gg_unpack(x: np.ndarray) -> np.ndarray:
    m = (x.shape[-1] + 1) // 2
    if 2 * m - 1 != x.shape[-1]:
        raise GGViolation("a packed GG code has an odd number of reals")
    re = x[..., :m]
    im = np.concatenate([np.zeros(x.shape[:-1] + (1,), x.dtype), x[..., m:]], axis=-1)
    return (re + 1j * im).astype(np.complex64)


def compose(q: np.ndarray, d: np.ndarray) -> np.ndarray:
    """Complex multiplication with the other side's part, summed, as a modulus: |sum_k conj(q_k) d_k| (rotation-free)."""
    return np.abs(d @ np.conj(q))
