"""Read-only probe paths for GG messages, Judge units, E0Claims, and Hub.

Adapted from gke-labs/env-rl's ProbeEnvironment invariant (internal/apiservice/probe.go,
TestAE24ProbeSendsNoRouterRequestUnlessRunning):
  * Inspecting / probing a component MUST NEVER wake a spoke, decrement a message TTL,
    populate or mutate an internal cache, or alter any observable state.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from .gg import GG_VERSION, GGMessage, GGViolation, Kind, _check_schema, _digest
from .judge import Judge, Report
from .vetm import E0Claims, Hub


@dataclass(frozen=True)
class MessageProbeResult:
    """Result of a non-mutating inspection of a GGMessage (TTL is never decremented)."""
    ok: bool
    version_ok: bool
    kind_ok: bool
    schema_ok: bool
    digest_ok: bool
    ttl_ok: bool
    ttl_remaining: int
    errors: Tuple[str, ...]


@dataclass(frozen=True)
class JudgeProbeResult:
    """Result of a read-only Judge inspection that never mutates Judge._cache / _cache_doc."""
    verdict: str
    report: Report


@dataclass(frozen=True)
class E0ProbeResult:
    """Result of a read-only inspection of an E0Claims snapshot."""
    count: int
    n_docs: int
    n_attrs: int
    sha256: str


@dataclass(frozen=True)
class HubProbeResult:
    """Result of a read-only Hub inspection that never wakes or calls any spoke."""
    gg: bool
    spoke_names: Tuple[str, ...]
    card_name: str
    compile_stats: Dict[str, int]


def probe_message(
    msg: GGMessage,
    expect: Optional[Kind] = None,
    *,
    check_ttl: bool = True,
) -> MessageProbeResult:
    """Inspect a GGMessage without consuming TTL or mutating any field array."""
    errors: List[str] = []

    version_ok = msg.version == GG_VERSION
    if not version_ok:
        errors.append(f"version {msg.version} != {GG_VERSION}")

    kind_ok = True if expect is None else (msg.kind == expect)
    if not kind_ok and expect is not None:
        errors.append(f"kind {msg.kind.value} != expected {expect.value}")

    ttl_ok = True if not check_ttl else (msg.ttl > 0)
    if not ttl_ok:
        errors.append(f"TTL expired ({msg.ttl})")

    schema_ok = True
    try:
        _check_schema(msg.kind, msg.fields)
    except (GGViolation, KeyError) as exc:
        schema_ok = False
        errors.append(f"schema: {exc}")

    digest_ok = False
    if schema_ok:
        try:
            computed = _digest(msg.version, msg.kind, msg.sender, msg.query_index, msg.fields)
            digest_ok = computed == msg.digest
            if not digest_ok:
                errors.append("digest mismatch: message changed in transit")
        except Exception as exc:
            errors.append(f"digest error: {exc}")

    ok = version_ok and kind_ok and schema_ok and digest_ok and ttl_ok
    return MessageProbeResult(
        ok=ok,
        version_ok=version_ok,
        kind_ok=kind_ok,
        schema_ok=schema_ok,
        digest_ok=digest_ok,
        ttl_ok=ttl_ok,
        ttl_remaining=msg.ttl,
        errors=tuple(errors),
    )


def probe_unit(judge: Judge, unit: Any) -> JudgeProbeResult:
    """Inspect a claim unit against judge.reg and judge.passages without mutating judge._cache.

    Unlike Judge.check(), which updates judge._cache_doc and judge._cache on every new doc,
    probe_unit evaluates against an ephemeral Judge sharing the same read-only reg/passages.
    """
    ephemeral = Judge(judge.reg, judge.passages)
    report = ephemeral.check(unit)
    return JudgeProbeResult(verdict=report.verdict, report=report)


def probe_e0(e0: E0Claims) -> E0ProbeResult:
    """Read-only inspection of an E0Claims snapshot."""
    return E0ProbeResult(
        count=len(e0),
        n_docs=e0.n_docs,
        n_attrs=e0.n_attrs,
        sha256=e0.sha256(),
    )


def probe_hub(hub: Hub) -> HubProbeResult:
    """Inspect a Hub's configuration and stats without waking or calling any attached spoke."""
    return HubProbeResult(
        gg=hub.gg,
        spoke_names=tuple(s.name for s in hub.spokes),
        card_name=hub.card.name,
        compile_stats=dict(hub.compile_stats),
    )
