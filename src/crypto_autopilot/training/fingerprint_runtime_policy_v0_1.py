"""Versioned runtime policy for the weekly Core100 V0.2 baseline comparison.

GitHub replaces the hosted runner image roughly every week. The V0.2 comparator
treated the image build number and kernel release as result identity, so every
rotation raised RUNTIME_CHANGED and hid whether anything else had moved.

This policy tolerates exactly those two provenance values. Everything else in
the runtime manifest (Python build, libc, OS family, architecture and every
installed distribution), all source blobs and the dataset stay exact. The
workflow pins the runner OS and Python patch so those exact values can hold.
A tolerated difference is accepted only when substituting the two baseline
values reproduces the baseline experiment fingerprint bit for bit.

The module is pure: no file, network, storage or training access.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .fingerprint_v0_2 import normalize_runtime_manifest
from .fingerprint_v0_2_execution import build_fingerprint

POLICY_SCHEMA = "qookey-core100-runtime-comparison-policy-v0.1"
POLICY_STATUS = "AUTHORIZED_ON_MAIN_MERGE"
TOLERATED_FIELDS = ("release", "runner_image.version")
_BASELINE_FIELDS = {
    "training_run_id", "contract_sha256", "implementation_receipt_git_blob_sha",
    "dataset_fingerprint", "experiment_fingerprint", "runtime_guard_fingerprint",
    "workflow_blob_sha",
}


class RuntimePolicyError(ValueError):
    """The runtime policy is malformed or wider than the reviewed scope."""


def validate_policy(policy: Mapping[str, Any]) -> None:
    baseline = policy.get("baseline")
    authority = policy.get("authority")
    if (
        policy.get("schema") != POLICY_SCHEMA
        or policy.get("status") != POLICY_STATUS
        or policy.get("tolerated_runtime_fields") != list(TOLERATED_FIELDS)
        or not isinstance(baseline, Mapping)
        or set(baseline) != _BASELINE_FIELDS
        or not all(isinstance(value, str) and value for value in baseline.values())
        or not isinstance(policy.get("workflow_blob_sha"), str)
        or not isinstance(authority, Mapping)
        or not authority
        or any(value is not False for value in authority.values())
    ):
        raise RuntimePolicyError("invalid Core100 runtime policy")


def _flatten(runtime: Mapping[str, Any]) -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for field, value in runtime.items():
        if field in {"distributions", "install_tools"}:
            flat.update({f"{field}.{row['name']}": row["version"] for row in value})
        elif field == "runner_image":
            image = value or {"os": None, "version": None}
            flat.update({f"runner_image.{key}": image[key] for key in ("os", "version")})
        else:
            flat[field] = value
    return flat


def runtime_differences(
    baseline: Mapping[str, Any], observed: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """List every differing field with both values; versions only, no secrets."""
    before = _flatten(normalize_runtime_manifest(baseline))
    after = _flatten(normalize_runtime_manifest(observed))
    return [
        {"field": field, "baseline": before.get(field), "observed": after.get(field)}
        for field in sorted(before.keys() | after.keys())
        if before.get(field) != after.get(field)
    ]


def _is_tolerated(difference: Mapping[str, Any]) -> bool:
    # A missing value is incomplete evidence, not an image rotation.
    return (
        difference["field"] in TOLERATED_FIELDS
        and difference["baseline"] is not None
        and difference["observed"] is not None
    )


def _review(*reasons: str, differences: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "status": "REVIEW_REQUIRED",
        "reason": reasons[0],
        "all_reasons": list(reasons),
        "runtime_differences": differences or [],
    }


def compare_with_runtime_policy(
    *,
    contract: Mapping[str, Any],
    policy: Mapping[str, Any],
    previous: Mapping[str, Any],
    dataset_fingerprint: str,
    git_blobs: Mapping[str, str],
    runtime_manifest: Mapping[str, Any],
) -> dict[str, Any]:
    """Compare current evidence with the one pinned baseline; fail closed."""
    validate_policy(policy)
    baseline = policy["baseline"]
    workflow_path = contract["execution_context"]["workflow_path"]
    try:
        rebuilt = build_fingerprint(
            contract=contract,
            dataset_fingerprint=previous["dataset_fingerprint"],
            git_blobs=previous["git_blobs"],
            runtime_manifest=previous["runtime_manifest"],
        )
        if dict(previous) != rebuilt:
            return _review("INVALID_V0_2_EVIDENCE")
        if (
            contract["contract_sha256"] != baseline["contract_sha256"]
            or rebuilt["git_blobs"][workflow_path] != baseline["workflow_blob_sha"]
            or any(
                rebuilt[field] != baseline[field]
                for field in (
                    "dataset_fingerprint", "experiment_fingerprint", "runtime_guard_fingerprint",
                )
            )
        ):
            return _review("BASELINE_CHANGED")

        reasons: list[str] = []
        expected_blobs = {**rebuilt["git_blobs"], workflow_path: policy["workflow_blob_sha"]}
        if dict(git_blobs) != expected_blobs:
            reasons.append("SOURCE_OR_EXECUTION_CONTEXT_CHANGED")
        differences = runtime_differences(rebuilt["runtime_manifest"], runtime_manifest)
        if not all(_is_tolerated(row) for row in differences):
            reasons.append("RUNTIME_CHANGED")
        if dataset_fingerprint != rebuilt["dataset_fingerprint"]:
            reasons.append("DATASET_CHANGED")
        if reasons:
            return _review(*reasons, differences=differences)

        substituted = normalize_runtime_manifest(runtime_manifest)
        substituted["release"] = rebuilt["runtime_manifest"]["release"]
        if substituted["runner_image"] is not None:
            substituted["runner_image"]["version"] = (
                rebuilt["runtime_manifest"]["runner_image"]["version"]
            )
        equivalent = build_fingerprint(
            contract=contract,
            dataset_fingerprint=dataset_fingerprint,
            git_blobs={**git_blobs, workflow_path: baseline["workflow_blob_sha"]},
            runtime_manifest=substituted,
        )
        if equivalent != rebuilt:
            return _review("RESULT_INPUT_CHANGED", differences=differences)
    except (TypeError, KeyError, ValueError, AttributeError):
        return _review("INVALID_V0_2_EVIDENCE")
    return {
        "status": "NO_CHANGE",
        "reason": (
            "MATCH_EXCEPT_HOSTED_IMAGE_ROTATION" if differences
            else "EXACT_V0_2_FINGERPRINT_MATCH"
        ),
        "all_reasons": [],
        "runtime_differences": differences,
    }
