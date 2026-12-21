"""Unit tests for strict capability negotiation and unknown-field rejection (code/dmp_layered/negotiation.py)."""
import copy
import os

import numpy as np
import pytest
import yaml

from dmp_layered.gg import GG_VERSION, Kind
from dmp_layered.negotiation import (
    CLM_VERSION,
    CapabilityError,
    NegotiationRequest,
    get_server_info,
    negotiate,
    validate_clm_strict,
    validate_message_strict,
)
from dmp_layered.vetm import load_clm

CLM_PATH = os.path.join(os.path.dirname(__file__), "..", "dmp_layered", "limit.clm")


def test_negotiate_success_and_optional_features():
    clm = load_clm(CLM_PATH)
    info = get_server_info(clm)
    req = NegotiationRequest(
        client="test-harness",
        gg_version=GG_VERSION,
        clm_version=CLM_VERSION,
        required_kinds=(Kind.QUERY_IDS, Kind.SPOKE_SCORES, Kind.CLAIM_CODE),
        required_codecs=("xor-lead", "nearest-code"),
        required_features=("gg_channel", "snapshot_fork", "readonly_probe"),
        optional_features=("strict_clm", "future_unknown_flag"),
    )
    res = negotiate(info, req)
    assert res.gg_version == GG_VERSION
    assert res.enabled_optional == ("strict_clm",)
    assert res.ignored_optional == ("future_unknown_flag",)


def test_negotiate_fails_hard_on_version_or_missing_capability():
    info = get_server_info()

    with pytest.raises(CapabilityError, match="gg_version mismatch"):
        negotiate(info, NegotiationRequest(client="c", gg_version=GG_VERSION + 1))

    with pytest.raises(CapabilityError, match="clm_version mismatch"):
        negotiate(info, NegotiationRequest(client="c", clm_version=99))

    with pytest.raises(CapabilityError, match="unsupported vII codecs"):
        negotiate(info, NegotiationRequest(client="c", required_codecs=("nonexistent-codec",)))

    with pytest.raises(CapabilityError, match="missing required features"):
        negotiate(info, NegotiationRequest(client="c", required_features=("quantum_teleport",)))


def test_validate_clm_strict_passes_real_limit_clm_and_rejects_unknown_fields():
    with open(CLM_PATH, "r", encoding="utf-8") as f:
        base = yaml.safe_load(f)

    # Real limit.clm must pass strict validation cleanly
    validate_clm_strict(base)

    # Unknown top-level field -> fail hard
    bad_top = copy.deepcopy(base)
    bad_top["undocumented_flag"] = True
    with pytest.raises(CapabilityError, match="unknown field"):
        validate_clm_strict(bad_top)

    # Unknown nested layer field -> fail hard
    bad_layer = copy.deepcopy(base)
    bad_layer["layers"][0]["secret_fallback"] = "silent"
    with pytest.raises(CapabilityError, match="unknown field"):
        validate_clm_strict(bad_layer)

    # Unknown codec field -> fail hard
    bad_codec = copy.deepcopy(base)
    bad_codec["layers"][0]["codec"]["mystery_param"] = 42
    with pytest.raises(CapabilityError, match="unknown field"):
        validate_clm_strict(bad_codec)

    # Unsupported codec backend -> fail hard
    bad_backend = copy.deepcopy(base)
    bad_backend["layers"][0]["codec"]["name"] = "unregistered-codec"
    with pytest.raises(CapabilityError, match="unsupported codec"):
        validate_clm_strict(bad_backend)


def test_validate_message_strict_rejects_unknown_fields_and_bad_version():
    # Valid payload passes
    validate_message_strict(
        Kind.QUERY_IDS,
        {"attr": np.array([1, 2], dtype=np.int64)},
    )

    # Unknown extra field -> fail hard
    with pytest.raises(CapabilityError, match="unknown field"):
        validate_message_strict(
            Kind.QUERY_IDS,
            {"attr": np.array([1], dtype=np.int64), "extra": np.array([0], dtype=np.int64)},
        )

    # Missing required field -> fail hard
    with pytest.raises(CapabilityError, match="missing field"):
        validate_message_strict(Kind.SPOKE_SCORES, {"doc": np.array([1], dtype=np.int64)})

    # Wrong version -> fail hard
    with pytest.raises(CapabilityError, match="gg_version"):
        validate_message_strict(Kind.QUERY_IDS, {"attr": np.array([1], dtype=np.int64)}, version=GG_VERSION - 1)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
