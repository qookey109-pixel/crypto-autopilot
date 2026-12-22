#!/usr/bin/env python3
"""Cloud-only weekly or manual Core100 baseline comparison under runtime policy V0.1.

Comparison only. The one-time V0.2 bootstrap is consumed, so this entrypoint has
no training call, no R2 write call and no path that republishes the baseline.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Mapping

from crypto_autopilot.history.detailed import DetailedHistoryAuthorityError
from crypto_autopilot.storage.ephemeral import require_ephemeral_output
from crypto_autopilot.training import fingerprint_collector_v0_2 as collector
from crypto_autopilot.training.fingerprint_runtime_policy_v0_1 import (
    RuntimePolicyError,
    compare_with_runtime_policy,
    validate_policy,
)
from crypto_autopilot.training.fingerprint_v0_2_execution import (
    SuccessorContractError,
    build_fingerprint,
    validate_successor_contract,
)

ROOT = Path(__file__).resolve().parents[1]
_V04_PATH = ROOT / "scripts/train_binance_detailed_history_models_v0_4.py"
_spec = importlib.util.spec_from_file_location("core100_training_v0_4_runtime", _V04_PATH)
if _spec is None or _spec.loader is None:
    raise RuntimeError("existing Core100 V0.4 runtime is unavailable")
v04 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v04)

POLICY_PATH = "config/core100_runtime_comparison_policy_v0_1.json"
POLICY_RECEIPT_PATH = "research/receipts/2026-12-22-core100-manual-comparison-v0-1.json"
RECEIPT_SCHEMA = "qookey-core100-runtime-comparison-policy-receipt-v0.1"
ENTRYPOINT_PATH = "scripts/compare_core100_training_baseline_v0_5.py"
POLICY_MODULE_PATH = "src/crypto_autopilot/training/fingerprint_runtime_policy_v0_1.py"


def _parent_contract() -> tuple[dict[str, Any], dict[str, Any]]:
    implementation = v04._load_json(ROOT / v04.IMPLEMENTATION_RECEIPT_PATH)
    contract = validate_successor_contract(
        contract_bytes=(ROOT / v04.SUCCESSOR_CONTRACT_PATH).read_bytes(),
        expected_sha256=str(implementation.get("successor_contract_sha256")),
        parent_contract_bytes=(ROOT / v04.PARENT_CONTRACT_PATH).read_bytes(),
    )
    return contract, implementation


def _expected_inventory(
    implementation: Mapping[str, Any], receipt: Mapping[str, Any]
) -> dict[str, str]:
    """Old frozen inventory, with only the workflow superseded and new files added."""
    added = receipt.get("source_inventory")
    if not isinstance(added, dict) or set(added) != {
        v04.WORKFLOW_PATH, POLICY_PATH, ENTRYPOINT_PATH, POLICY_MODULE_PATH,
        v04.IMPLEMENTATION_RECEIPT_PATH,
    }:
        raise v04.BootstrapBlocked("runtime policy inventory is incomplete or expanded")
    return {**implementation["source_inventory"], **added}


def _validate_policy_and_sources() -> tuple[dict[str, Any], dict[str, Any]]:
    contract, implementation = _parent_contract()
    policy = v04._load_json(ROOT / POLICY_PATH)
    receipt = v04._load_json(ROOT / POLICY_RECEIPT_PATH)
    validate_policy(policy)
    if (
        receipt.get("schema") != RECEIPT_SCHEMA
        or receipt.get("status") != policy["status"]
        or receipt.get("repository") != v04.REPOSITORY
        or receipt.get("effective_only_after_main_merge") is not True
    ):
        raise v04.BootstrapBlocked("runtime policy receipt is invalid")
    expected = _expected_inventory(implementation, receipt)
    if v04._source_inventory(ROOT, set(expected)) != expected:
        raise v04.BootstrapBlocked("implementation source inventory changed; review required")
    if (
        expected[v04.WORKFLOW_PATH] != policy["workflow_blob_sha"]
        or expected[v04.IMPLEMENTATION_RECEIPT_PATH]
        != policy["baseline"]["implementation_receipt_git_blob_sha"]
    ):
        raise v04.BootstrapBlocked("runtime policy anchors do not match its receipt")
    return contract, policy


def _run(args: argparse.Namespace, report: dict[str, Any]) -> tuple[dict[str, Any], int]:
    # A manual run on main performs the same read-only comparison as the schedule.
    if os.environ.get("GITHUB_EVENT_NAME", "") not in {"schedule", "workflow_dispatch"}:
        return report, 0
    if (args.config, args.authority, args.runtime_policy) != (
        Path(v04.DATA_CONFIG_PATH), Path(v04.DATA_AUTHORITY_PATH), Path(POLICY_PATH)
    ):
        raise v04.BootstrapBlocked("unexpected config, authority or runtime policy path")
    checkout_sha = v04._require_live_main()
    contract, policy = _validate_policy_and_sources()
    baseline = policy["baseline"]
    data_config, _authority, _raw = v04.runner.load_authority_pair(
        ROOT / v04.DATA_CONFIG_PATH, ROOT / v04.DATA_AUTHORITY_PATH
    )
    v04.runner.require_execution_window(
        data_config, observed_at=datetime.now(UTC), operation="training"
    )
    store = v04.runner.create_store()
    report.update({
        "status": "REVIEW_REQUIRED",
        "reason": "COMPARISON_INCOMPLETE",
        "r2_access_performed": True,
        "r2_reads_performed": True,
        "source_main_sha": checkout_sha,
        "runtime_policy": policy["schema"],
        "expected_baseline_run_id": baseline["training_run_id"],
    })
    if v04.runner.current_bucket_bytes(store) >= v04.HEADROOM_LIMIT:
        report["reason"] = "FREE_ONLY_HEADROOM_HARD_STOP"
        return report, 2
    latest_key, latest, manifest = v04._load_v02_latest(store)
    report["latest_pointer_key"] = latest_key
    if latest is None or manifest is None:
        report["reason"] = "V0_2_BASELINE_NOT_ESTABLISHED"
        return report, 2
    report["previous_training_run_id"] = latest["run_id"]
    if (
        latest["run_id"] != baseline["training_run_id"]
        or manifest.get("implementation_receipt_git_blob_sha")
        != baseline["implementation_receipt_git_blob_sha"]
    ):
        report["reason"] = "BASELINE_CHANGED"
        return report, 2
    catalog, state, _records, dataset_fingerprint = v04.runner.load_dataset_index(
        store, data_config
    )
    report["dataset_fingerprint"] = dataset_fingerprint
    if not v04._dataset_is_exact(catalog, state):
        report["reason"] = "DATASET_SCOPE_OR_COMPLETENESS_MISMATCH"
        return report, 2

    blobs = v04._collect_git_blobs(contract=contract, root=ROOT, checkout_sha=checkout_sha)
    runtime = collector.collect_runtime_manifest()
    current = build_fingerprint(
        contract=contract, dataset_fingerprint=dataset_fingerprint,
        git_blobs=blobs, runtime_manifest=runtime,
    )
    report.update({
        "experiment_fingerprint": current["experiment_fingerprint"],
        "runtime_guard_fingerprint": current["runtime_guard_fingerprint"],
        "dataset_rows": state.get("total_rows"),
        "dataset_partition_objects": state.get("total_partition_objects"),
    })
    report.update(compare_with_runtime_policy(
        contract=contract, policy=policy, previous=manifest["training_fingerprint_v0_2"],
        dataset_fingerprint=dataset_fingerprint, git_blobs=blobs, runtime_manifest=runtime,
    ))
    return report, 0 if report["status"] == "NO_CHANGE" else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--authority", required=True, type=Path)
    parser.add_argument("--runtime-policy", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = require_ephemeral_output(args.output)
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise v04.BootstrapBlocked("local execution is excluded")
    report = v04._base_report(
        "SKIPPED", "UNSUPPORTED_OR_NON_EXECUTION_EVENT",
        event=os.environ.get("GITHUB_EVENT_NAME", ""),
    )
    try:
        report, exit_code = _run(args, report)
    except (
        v04.BootstrapBlocked, DetailedHistoryAuthorityError,
        SuccessorContractError, RuntimePolicyError,
    ) as exc:
        report.update({"status": "REVIEW_REQUIRED", "reason": str(exc)})
        exit_code = 2
    except Exception:
        report.update({"status": "REVIEW_REQUIRED", "reason": "UNEXPECTED_EXECUTION_FAILURE"})
        exit_code = 2
    v04._write_report(output, report)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
