"""Bind the V0.1 Shadow preflight and synthetic trial batch to reviewed inputs."""

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from crypto_autopilot.strategy_research_loop import CandidateRegistry, build_candidate_registry

# Prepared research-loop receipt, 2026-08-28. Includes the audit policy and permissions.
RESEARCH_CONFIG_SHA256 = "1d57bcb358971940b0b617c1580bf54938ebd04598e689fb2ab51990e0a3e655"
# SHADOW_PREFLIGHT in hosted job 151538146551, before introducing this check.
_REGISTRY_SHA256 = "a72fd246aad74b8715d1128064be35362cdc2176a738fb9256c2c66e9c76b654"


def read_frozen_policy(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != RESEARCH_CONFIG_SHA256:
        raise ValueError("Research policy digest mismatch")
    return json.loads(raw)


def build_frozen_registry(config: Mapping[str, Any]) -> CandidateRegistry:
    """Check the ordered trial payload before selecting a family or horizon."""
    registry = build_candidate_registry(config)
    # IDs include an ordinal. Duplicate hypotheses can still have unique IDs.
    raw = json.dumps(
        [candidate.payload() for candidate in registry.candidates],
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    actual = hashlib.sha256(raw).hexdigest()
    if actual != _REGISTRY_SHA256 or registry.registry_sha256 != actual:
        raise ValueError("Trial registry digest mismatch")
    return registry
