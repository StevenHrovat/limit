"""Machine-checkable 'Owns / Calls / Must not do' component contracts for the vETM / IM / GG stack.

Adapted from gke-labs/env-rl's docs/architecture.md §Components contract style.
See docs/ARCHITECTURE-CONTRACTS.md for the human-readable architecture contract specification.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Sequence, Tuple

import numpy as np

from .gg import GG_VERSION, GGMessage, GGViolation, Gate, Kind, Refuted, VAPICard, seal
from .judge import Judge
from .vetm import Hub


class ContractViolation(AssertionError):
    """Raised when a runtime component contract check fails."""


@dataclass(frozen=True)
class ComponentContract:
    """Explicit Owns / Calls / Must not do contract for one architectural component."""
    name: str
    owns: Tuple[str, ...]
    calls: Tuple[str, ...]
    must_not_do: Tuple[str, ...]


CONTRACTS: Dict[str, ComponentContract] = {
    "e0": ComponentContract(
        name="e0",
        owns=(
            "Canonical label registry (LIMIT:DOC:<n>, LIMIT:ATTR:<n>) pinned by SHA-256",
            "Controlled-English grammar (E0-LIMIT-1) and round-trip query rendering",
            "Verified claim set E0Claims holding only Judge-PASS units",
        ),
        calls=(
            "Pure local registry lookups and grammar parsing (zero network or external I/O)",
        ),
        must_not_do=(
            "Must not admit FAIL or OPEN units into E0Claims",
            "Must not silently accept unknown or inactive registry IDs as PASS",
            "Must not mutate source passages",
        ),
    ),
    "vapi": ComponentContract(
        name="vapi",
        owns=(
            "VAPICard: one claim, one named open slot (R136a1 hypothesis), one per-step check",
            "Central Layer Mapping (.CLM) declarations binding each layer's codec, kinds, and frame",
        ),
        calls=(
            "GG schema validation and card check predicates on every emitted GGMessage",
        ),
        must_not_do=(
            "Must not treat an open slot as a proven axiom",
            "Must not silently ignore a failing step (one failing step must raise Refuted)",
            "Must not drift from gg.SCHEMA without a GG_VERSION bump",
        ),
    ),
    "spokes": ComponentContract(
        name="spokes",
        owns=(
            "Per-layer scoring (ClaimsSpoke, VIISpoke, PhaseSpoke, IdentitySpoke) over documents 1..N",
            "Own layer vII Door and VAPICard",
        ),
        calls=(
            "Own Door.receive / seal and own VAPICard.assert_step",
        ),
        must_not_do=(
            "Must not see or depend on any other spoke's output",
            "Must not remove or gate candidates for another spoke",
            "Must not mutate the incoming QUERY_IDS / GG_CODE message",
            "Must not emit scores outside [0, 1] or for out-of-range document IDs",
        ),
    ),
    "gg_gate": ComponentContract(
        name="gg_gate",
        owns=(
            "Double-checked message hand-over: seal() at sender and Gate.receive() / Door.receive() at receiver",
            "SHA-256 digest integrity, strict SCHEMA validation, GG_VERSION enforcement, and TTL decrement",
        ),
        calls=(
            "Pure cryptographic hashing and numpy dtype/rank/length checks",
        ),
        must_not_do=(
            "Must not accept an expired TTL (<= 0), wrong version, wrong Kind, unknown field, or tampered payload",
            "Must not leave sealed message arrays writeable",
            "Must not silently coerce field dtypes or drop unknown fields",
        ),
    ),
    "judge": ComponentContract(
        name="judge",
        owns=(
            "Deterministic PASS / FAIL / OPEN adjudication of claim units against passages and Registry",
            "Strict JSON parsing (size/depth/duplicate-key/NaN rejection) and UTF-8 byte-span quote verification",
        ),
        calls=(
            "e0.Registry and e0.parse_doc locally (zero network calls)",
        ),
        must_not_do=(
            "Must not return PASS for missing, unknown, inactive, ambiguous, or out-of-bounds units",
            "Must not accept unknown fields or both quote and qhash on one unit",
            "Must not mutate source passages or registry entries",
        ),
    ),
    "hub": ComponentContract(
        name="hub",
        owns=(
            "Query compilation to QUERY_IDS and round-trip verification",
            "Parallel dispatch of identical QUERY_IDS to every spoke and fixed weighted-sum fusion (fuse_top)",
        ),
        calls=(
            "e0.parse_sentence / render_query, each spoke's Door, and each spoke's step() / raw()",
        ),
        must_not_do=(
            "Must not pass one spoke's scores into another spoke",
            "Must not let one spoke eliminate candidates before another spoke scores them",
            "Must not bypass GG doors when gg=True",
        ),
    ),
}


def verify_spoke_isolation(hub: Hub, attr: int, qi: int = 0) -> Dict[str, np.ndarray]:
    """Verify the 'no spoke sees another spoke's output' contract on a Hub.

    Checks:
      1. Full-hub scores for each spoke equal the scores that spoke produces when run alone in a
         single-spoke Hub (no cross-spoke dependency or gating).
      2. Reversing spoke order produces bit-for-bit identical per-spoke score arrays.
      3. Every spoke's scores lie in [0, 1] and have length reg.n_docs.
    """
    full_scores = hub.collect(qi, attr)

    # 1. Single-spoke isolation check
    for spoke in hub.spokes:
        solo_hub = Hub(hub.reg, [spoke], gg=hub.gg)
        solo_scores = solo_hub.collect(qi, attr)[spoke.name]
        if not np.array_equal(full_scores[spoke.name], solo_scores):
            raise ContractViolation(
                f"spoke isolation violated: spoke {spoke.name!r} output differed when run alone"
            )
        arr = full_scores[spoke.name]
        if arr.shape != (hub.reg.n_docs,):
            raise ContractViolation(
                f"spoke {spoke.name!r}: expected shape ({hub.reg.n_docs},), got {arr.shape}"
            )
        if not bool(np.all((arr >= 0.0) & (arr <= 1.0))):
            raise ContractViolation(f"spoke {spoke.name!r}: emitted score outside [0, 1]")

    # 2. Order independence check
    if len(hub.spokes) > 1:
        rev_hub = Hub(hub.reg, list(reversed(hub.spokes)), gg=hub.gg)
        rev_scores = rev_hub.collect(qi, attr)
        for spoke in hub.spokes:
            if not np.array_equal(full_scores[spoke.name], rev_scores[spoke.name]):
                raise ContractViolation(
                    f"spoke order dependence detected for spoke {spoke.name!r}"
                )

    return full_scores


def verify_gate_double_check(msg: GGMessage) -> None:
    """Verify GG Gate contract: sealed arrays are read-only, and invalid mutations/headers are rejected."""
    for name, arr in msg.fields.items():
        if arr.flags.writeable:
            raise ContractViolation(f"sealed message field {name!r} is still writeable")

    gate = Gate()
    # Wrong version must raise GGViolation
    bad_ver = GGMessage(msg.version + 1, msg.kind, msg.sender, msg.query_index, max(msg.ttl, 1), msg.fields, msg.digest)
    try:
        gate.receive(bad_ver, msg.kind)
        raise ContractViolation("Gate accepted wrong GG_VERSION")
    except GGViolation:
        pass

    # Expired TTL must raise GGViolation
    bad_ttl = GGMessage(msg.version, msg.kind, msg.sender, msg.query_index, 0, msg.fields, msg.digest)
    try:
        gate.receive(bad_ttl, msg.kind)
        raise ContractViolation("Gate accepted TTL <= 0")
    except GGViolation:
        pass

    # Tampered digest must raise GGViolation
    bad_dig = GGMessage(msg.version, msg.kind, msg.sender, msg.query_index, max(msg.ttl, 1), msg.fields, "0" * 64)
    try:
        gate.receive(bad_dig, msg.kind)
        raise ContractViolation("Gate accepted tampered digest")
    except GGViolation:
        pass


def verify_judge_no_implicit_pass(judge: Judge, invalid_units: Sequence[Any]) -> None:
    """Verify Judge contract: none of the given invalid/ambiguous units ever yields PASS."""
    for idx, u in enumerate(invalid_units):
        rep = judge.check(u)
        if rep.verdict == "PASS":
            raise ContractViolation(f"Judge returned PASS for invalid unit #{idx}: {u!r}")


def verify_vapi_card_refutes_on_violation(card: VAPICard, bad_msg: GGMessage) -> None:
    """Verify vAPI card contract: one failing step must refute the card (raise Refuted)."""
    try:
        card.assert_step(bad_msg)
    except Refuted:
        return
    raise ContractViolation(f"VAPICard {card.name!r} failed to raise Refuted on violating message")
