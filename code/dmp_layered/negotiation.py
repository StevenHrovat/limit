"""Strict capability negotiation and fail-hard boundary validation for GG / vII / CLM.

Adapted from gke-labs/env-rl's GetServerInfo + strict feature-flag negotiation
(proto/ateenv/v1alpha/env.proto):
  * Components advertise their exact protocol version, supported GG Kinds, supported vII codecs,
    and named feature flags via ServerInfo / get_server_info().
  * Callers negotiate required capabilities up front; version mismatches or missing required
    kinds/codecs/features fail hard with CapabilityError instead of silently falling back or
    half-applying.
  * Unknown optional feature names are reported in ignored_optional (matching env.proto:
    "Clients must ignore names they do not know").
  * Strict CLM and GG message validators reject unknown fields up front so channel specs and
    vII types cannot drift silently.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

import numpy as np

from .gg import GG_VERSION, SCHEMA, GGViolation, Kind, _check_schema
from .vetm import CLM, CODECS, COMBINE, ROLES, CLMError, validate_message_decl

CLM_VERSION = 1

DEFAULT_FEATURES: Tuple[str, ...] = (
    "gg_channel",
    "vii_xor_lead",
    "vii_numeric",
    "vapi_cards",
    "snapshot_fork",
    "readonly_probe",
    "strict_clm",
)


class CapabilityError(GGViolation):
    """Raised when capability negotiation or strict boundary validation fails."""


@dataclass(frozen=True)
class ServerInfo:
    """Identity, protocol versions, and supported capabilities of a vETM / GG runtime."""
    component: str
    gg_version: int
    clm_version: int
    supported_kinds: Tuple[Kind, ...]
    supported_codecs: Tuple[str, ...]
    features: Tuple[str, ...]


@dataclass(frozen=True)
class NegotiationRequest:
    """Client capability requirements negotiated before sending messages across a GG / vII boundary."""
    client: str
    gg_version: int = GG_VERSION
    clm_version: int = CLM_VERSION
    required_kinds: Tuple[Kind, ...] = ()
    required_codecs: Tuple[str, ...] = ()
    required_features: Tuple[str, ...] = ()
    optional_features: Tuple[str, ...] = ()


@dataclass(frozen=True)
class NegotiationResult:
    """Verified capability intersection returned on successful negotiation."""
    server: str
    client: str
    gg_version: int
    clm_version: int
    enabled_optional: Tuple[str, ...]
    ignored_optional: Tuple[str, ...]


def get_server_info(
    clm: Optional[CLM] = None,
    *,
    component: str = "dmp-layered-vetm",
    extra_features: Sequence[str] = (),
) -> ServerInfo:
    """Build a ServerInfo advertisement for the current runtime (and optional loaded CLM)."""
    kinds: Tuple[Kind, ...] = tuple(SCHEMA.keys())
    codecs: Tuple[str, ...] = tuple(CODECS)
    feats: List[str] = list(DEFAULT_FEATURES)
    if clm is not None:
        feats.append(f"clm:{clm.data.get('name', 'unnamed')}")
    for f in extra_features:
        if f not in feats:
            feats.append(f)
    return ServerInfo(
        component=component,
        gg_version=GG_VERSION,
        clm_version=CLM_VERSION,
        supported_kinds=kinds,
        supported_codecs=codecs,
        features=tuple(feats),
    )


def negotiate(server: ServerInfo, req: NegotiationRequest) -> NegotiationResult:
    """Strictly negotiate versions and capabilities; fail hard on any mismatch or missing requirement."""
    errors = []

    if req.gg_version != server.gg_version:
        errors.append(
            f"gg_version mismatch: client {req.client!r} wants {req.gg_version}, "
            f"server {server.component!r} serves {server.gg_version}"
        )

    if req.clm_version != server.clm_version:
        errors.append(
            f"clm_version mismatch: client {req.client!r} wants {req.clm_version}, "
            f"server {server.component!r} serves {server.clm_version}"
        )

    missing_kinds = [k.value for k in req.required_kinds if k not in server.supported_kinds]
    if missing_kinds:
        errors.append(f"unsupported GG kinds: {missing_kinds}")

    missing_codecs = [c for c in req.required_codecs if c not in server.supported_codecs]
    if missing_codecs:
        errors.append(f"unsupported vII codecs: {missing_codecs}")

    server_feat_set = set(server.features)
    missing_feats = [f for f in req.required_features if f not in server_feat_set]
    if missing_feats:
        errors.append(f"missing required features: {missing_feats}")

    if errors:
        raise CapabilityError("; ".join(errors))

    enabled_opt = tuple(f for f in req.optional_features if f in server_feat_set)
    ignored_opt = tuple(f for f in req.optional_features if f not in server_feat_set)

    return NegotiationResult(
        server=server.component,
        client=req.client,
        gg_version=server.gg_version,
        clm_version=server.clm_version,
        enabled_optional=enabled_opt,
        ignored_optional=ignored_opt,
    )


# ---- Strict unknown-field rejection for .CLM manifests & GG messages -----------------------------------------

_TOP_KEYS = {"clm_version", "name", "interpretation", "e0", "hub", "layers"}
_E0_KEYS = {"registry", "frames"}
_REGISTRY_KEYS = {"file", "registry_version", "grammar", "sha256"}
_FRAME_KEYS = {"id", "type", "dim"}
_HUB_KEYS = {"combine", "tie", "top"}
_LAYER_KEYS = {"id", "role", "vii_type", "codec", "weight", "vapi", "map"}
_CODEC_KEYS = {"name", "mode", "len_bits", "fields"}
_VAPI_KEYS = {"card", "accepts", "emits"}
_CARD_KEYS = {"claim", "open_slot"}
_MSG_DECL_KEYS = {"kind", "gg_version", "fields"}
_MAP_KEYS = {"frame", "via"}


def _reject_unknown_keys(obj: Mapping[str, Any], allowed: Set[str], where: str) -> None:
    if not isinstance(obj, Mapping):
        raise CapabilityError(f"{where}: expected a mapping, got {type(obj).__name__}")
    unknown = sorted(set(obj.keys()) - allowed)
    if unknown:
        raise CapabilityError(f"{where}: unknown field(s) {unknown} (allowed: {sorted(allowed)})")


def validate_clm_strict(data: Mapping[str, Any], *, server: Optional[ServerInfo] = None) -> None:
    """Strictly validate a parsed .CLM dictionary: reject unknown fields, missing backends, and spec drift."""
    info = server if server is not None else get_server_info()
    _reject_unknown_keys(data, _TOP_KEYS, "clm")

    if data.get("clm_version") != info.clm_version:
        raise CapabilityError(f"clm: clm_version {data.get('clm_version')!r} != {info.clm_version}")
    for req_k in ("name", "e0", "hub", "layers"):
        if req_k not in data:
            raise CapabilityError(f"clm: missing required section {req_k!r}")

    e0 = data["e0"]
    _reject_unknown_keys(e0, _E0_KEYS, "clm.e0")
    reg = e0.get("registry", {})
    _reject_unknown_keys(reg, _REGISTRY_KEYS, "clm.e0.registry")
    for req_k in ("file", "registry_version", "grammar", "sha256"):
        if req_k not in reg:
            raise CapabilityError(f"clm.e0.registry: missing required field {req_k!r}")

    frames: Set[str] = set()
    for idx, fr in enumerate(e0.get("frames", [])):
        _reject_unknown_keys(fr, _FRAME_KEYS, f"clm.e0.frames[{idx}]")
        if "id" not in fr or "type" not in fr:
            raise CapabilityError(f"clm.e0.frames[{idx}]: requires 'id' and 'type'")
        frames.add(fr["id"])

    hub = data["hub"]
    _reject_unknown_keys(hub, _HUB_KEYS, "clm.hub")
    if hub.get("combine") not in COMBINE:
        raise CapabilityError(f"clm.hub: unsupported combine {hub.get('combine')!r} (supported: {COMBINE})")

    layers = data["layers"]
    if not isinstance(layers, list) or not layers:
        raise CapabilityError("clm.layers: must be a non-empty list")

    seen_ids: Set[str] = set()
    for idx, layer in enumerate(layers):
        where = f"clm.layers[{idx}]"
        _reject_unknown_keys(layer, _LAYER_KEYS, where)
        lid = layer.get("id")
        if not lid or not isinstance(lid, str):
            raise CapabilityError(f"{where}: missing string 'id'")
        if lid in seen_ids:
            raise CapabilityError(f"{where}: duplicate layer id {lid!r}")
        seen_ids.add(lid)
        where = f"clm.layer({lid})"

        if layer.get("role") not in ROLES:
            raise CapabilityError(f"{where}: unsupported role {layer.get('role')!r}")
        if not layer.get("vii_type"):
            raise CapabilityError(f"{where}: vii_type missing")

        codec = layer.get("codec")
        _reject_unknown_keys(codec, _CODEC_KEYS, f"{where}.codec")
        if codec.get("name") not in info.supported_codecs:
            raise CapabilityError(
                f"{where}.codec: unsupported codec {codec.get('name')!r} "
                f"(supported: {list(info.supported_codecs)})"
            )

        vapi = layer.get("vapi")
        _reject_unknown_keys(vapi, _VAPI_KEYS, f"{where}.vapi")
        card = vapi.get("card")
        _reject_unknown_keys(card, _CARD_KEYS, f"{where}.vapi.card")
        if not card.get("claim") or not card.get("open_slot"):
            raise CapabilityError(f"{where}.vapi.card: claim and open_slot are required")

        emits = vapi.get("emits", [])
        accepts = vapi.get("accepts", [])
        if not emits:
            raise CapabilityError(f"{where}.vapi: emits must be non-empty")
        for group_name, decls in (("accepts", accepts), ("emits", emits)):
            for d_idx, decl in enumerate(decls):
                d_where = f"{where}.vapi.{group_name}[{d_idx}]"
                _reject_unknown_keys(decl, _MSG_DECL_KEYS, d_where)
                try:
                    kind = validate_message_decl(decl, d_where)
                except CLMError as exc:
                    raise CapabilityError(str(exc)) from exc
                if kind not in info.supported_kinds:
                    raise CapabilityError(f"{d_where}: kind {kind.value!r} not supported by server")

        lmap = layer.get("map")
        _reject_unknown_keys(lmap, _MAP_KEYS, f"{where}.map")
        if lmap.get("frame") not in frames:
            raise CapabilityError(f"{where}.map: frame {lmap.get('frame')!r} not declared in e0.frames")


def validate_message_strict(
    kind: Kind,
    fields: Mapping[str, np.ndarray],
    *,
    version: int = GG_VERSION,
    server: Optional[ServerInfo] = None,
) -> None:
    """Strictly validate a GG message payload against ServerInfo and SCHEMA before sealing/applying."""
    info = server if server is not None else get_server_info()
    if version != info.gg_version:
        raise CapabilityError(f"gg_version {version} != server gg_version {info.gg_version}")
    if kind not in info.supported_kinds:
        raise CapabilityError(f"GG kind {kind.value!r} is not supported by server {info.component!r}")
    spec = SCHEMA[kind]
    unknown = sorted(set(fields.keys()) - set(spec.keys()))
    missing = sorted(set(spec.keys()) - set(fields.keys()))
    if unknown or missing:
        parts = []
        if unknown:
            parts.append(f"unknown field(s) {unknown}")
        if missing:
            parts.append(f"missing field(s) {missing}")
        raise CapabilityError(f"{kind.value}: " + ", ".join(parts))
    try:
        _check_schema(kind, fields)
    except GGViolation as exc:
        raise CapabilityError(str(exc)) from exc
