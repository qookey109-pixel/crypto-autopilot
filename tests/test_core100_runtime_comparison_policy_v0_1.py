from __future__ import annotations

import copy
import importlib.util
import json
from argparse import Namespace
from pathlib import Path

import pytest

from crypto_autopilot.training.fingerprint_runtime_policy_v0_1 import (
    RuntimePolicyError,
    compare_with_runtime_policy,
    validate_policy,
)
from crypto_autopilot.training.fingerprint_v0_2_execution import build_fingerprint

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/compare_core100_training_baseline_v0_5.py"
spec = importlib.util.spec_from_file_location("core100_v05_under_test", SCRIPT)
assert spec is not None and spec.loader is not None
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)
v04 = script.v04

MANIFESTS = json.loads(
    (ROOT / "tests/fixtures/core100_runtime_manifests_v0_1.json").read_text()
)
POLICY = json.loads((ROOT / script.POLICY_PATH).read_text())
CONTRACT, IMPLEMENTATION = script._parent_contract()
DATASET = POLICY["baseline"]["dataset_fingerprint"]


def runtime(name):
    return copy.deepcopy(MANIFESTS[name]["runtime_manifest"])


def current_blobs():
    return v04._collect_git_blobs(contract=CONTRACT, root=ROOT, checkout_sha="a" * 40)


def baseline_blobs():
    return {**current_blobs(), v04.WORKFLOW_PATH: POLICY["baseline"]["workflow_blob_sha"]}


def baseline():
    return build_fingerprint(
        contract=CONTRACT, dataset_fingerprint=DATASET,
        git_blobs=baseline_blobs(), runtime_manifest=runtime("baseline"),
    )


def compare(observed, **overrides):
    return compare_with_runtime_policy(**{
        "contract": CONTRACT, "policy": POLICY, "previous": baseline(),
        "dataset_fingerprint": DATASET, "git_blobs": current_blobs(),
        "runtime_manifest": observed, **overrides,
    })


@pytest.mark.parametrize("name", ["baseline", "first_failure", "latest_failure"])
def test_reconstructed_manifests_reproduce_the_logged_fingerprints(name):
    evidence = build_fingerprint(
        contract=CONTRACT, dataset_fingerprint=DATASET,
        git_blobs=baseline_blobs(), runtime_manifest=runtime(name),
    )
    assert evidence["experiment_fingerprint"] == MANIFESTS[name]["experiment_fingerprint"]


def test_first_failure_was_only_an_image_rotation():
    result = compare(runtime("first_failure"))
    assert result["status"] == "NO_CHANGE"
    assert result["reason"] == "MATCH_EXCEPT_HOSTED_IMAGE_ROTATION"
    assert [row["field"] for row in result["runtime_differences"]] == ["runner_image.version"]


def test_todays_pinned_runner_matches_the_baseline():
    result = compare(runtime("pinned_runner_probe"))
    assert result["status"] == "NO_CHANGE"
    assert [row["field"] for row in result["runtime_differences"]] == [
        "release", "runner_image.version",
    ]


def test_latest_failure_still_alerts_because_python_and_libc_moved():
    result = compare(runtime("latest_failure"))
    assert (result["status"], result["reason"]) == ("REVIEW_REQUIRED", "RUNTIME_CHANGED")
    assert {row["field"] for row in result["runtime_differences"]} == {
        "distributions.pip", "install_tools.pip", "libc", "release",
        "runner_image.os", "runner_image.version", "version",
    }


def test_identical_runtime_is_an_exact_match():
    assert compare(runtime("baseline"))["reason"] == "EXACT_V0_2_FINGERPRINT_MATCH"


def _set_distribution(manifest, name, version):
    for row in manifest["distributions"]:
        if row["name"] == name:
            row["version"] = version


@pytest.mark.parametrize("mutate", [
    lambda m: m.update(version="3.13.18 (main, Oct 26 2026, 14:20:56) [GCC 13.3.0]"),
    lambda m: m.update(libc=["glibc", "2.43"]),
    lambda m: m.update(machine="aarch64"),
    lambda m: m["runner_image"].update(os="ubuntu26"),
    lambda m: m.update(runner_image=None),
    lambda m: _set_distribution(m, "pyarrow", "21.0.1"),
    lambda m: m["distributions"].append({"name": "numpy", "version": "2.4.0"}),
    lambda m: m["distributions"].pop(0),
])
def test_every_other_runtime_change_still_alerts(mutate):
    observed = runtime("pinned_runner_probe")
    mutate(observed)
    assert compare(observed)["reason"] == "RUNTIME_CHANGED"


@pytest.mark.parametrize("path", sorted(current_blobs()))
def test_every_tracked_source_change_still_alerts(path):
    result = compare(
        runtime("pinned_runner_probe"), git_blobs={**current_blobs(), path: "b" * 40}
    )
    assert result["status"] == "REVIEW_REQUIRED"
    assert result["reason"] == "SOURCE_OR_EXECUTION_CONTEXT_CHANGED"


def test_dataset_change_is_reported_even_beside_a_runtime_change():
    assert compare(runtime("baseline"), dataset_fingerprint="d" * 64)["reason"] == "DATASET_CHANGED"
    result = compare(runtime("latest_failure"), dataset_fingerprint="d" * 64)
    assert result["all_reasons"] == ["RUNTIME_CHANGED", "DATASET_CHANGED"]


def test_replaced_or_tampered_baseline_alerts():
    replaced = build_fingerprint(
        contract=CONTRACT, dataset_fingerprint=DATASET,
        git_blobs=baseline_blobs(), runtime_manifest=runtime("latest_failure"),
    )
    assert compare(runtime("latest_failure"), previous=replaced)["reason"] == "BASELINE_CHANGED"
    tampered = {**baseline(), "experiment_fingerprint": "0" * 64}
    assert compare(runtime("baseline"), previous=tampered)["reason"] == "INVALID_V0_2_EVIDENCE"


def test_policy_cannot_be_widened():
    wider = copy.deepcopy(POLICY)
    wider["tolerated_runtime_fields"].append("version")
    with pytest.raises(RuntimePolicyError):
        validate_policy(wider)
    granted = copy.deepcopy(POLICY)
    granted["authority"]["training"] = True
    with pytest.raises(RuntimePolicyError):
        validate_policy(granted)


def test_receipt_binds_every_executable_source():
    contract, policy = script._validate_policy_and_sources()
    assert contract == CONTRACT and policy == POLICY


def test_workflow_pins_the_baseline_runtime():
    text = (ROOT / v04.WORKFLOW_PATH).read_text()
    assert f"runs-on: {POLICY['pinned_runtime']['runs_on']}\n" in text
    assert f'python-version: "{POLICY["pinned_runtime"]["python_version"]}"' in text
    source = SCRIPT.read_text()
    for forbidden in ("run_intraday_training", "_publish_baseline", "put_bytes", "put_immutable"):
        assert forbidden not in source


class ScheduledRun:
    """Wire the entrypoint to synthetic storage metadata."""

    def __init__(
        self, monkeypatch, observed, *,
        run_id=POLICY["baseline"]["training_run_id"], event="schedule",
    ):
        monkeypatch.setenv("GITHUB_EVENT_NAME", event)
        monkeypatch.setattr(v04, "_require_live_main", lambda: "a" * 40)
        monkeypatch.setattr(v04.runner, "require_execution_window", lambda *a, **k: None)
        monkeypatch.setattr(v04.runner, "create_store", lambda: object())
        monkeypatch.setattr(v04.runner, "current_bucket_bytes", lambda store: 1)
        monkeypatch.setattr(v04, "_load_v02_latest", lambda store: ("latest.json", {"run_id": run_id}, {
            "implementation_receipt_git_blob_sha":
                POLICY["baseline"]["implementation_receipt_git_blob_sha"],
            "training_fingerprint_v0_2": baseline(),
        }))
        monkeypatch.setattr(v04.runner, "load_dataset_index", lambda *a: ({}, {}, [], DATASET))
        monkeypatch.setattr(v04, "_dataset_is_exact", lambda *a: True)
        monkeypatch.setattr(script.collector, "collect_runtime_manifest", lambda: observed)

    def run(self):
        args = Namespace(
            config=Path(v04.DATA_CONFIG_PATH), authority=Path(v04.DATA_AUTHORITY_PATH),
            runtime_policy=Path(script.POLICY_PATH),
        )
        return script._run(args, v04._base_report("SKIPPED", "SYNTHETIC", event="schedule"))


def test_scheduled_entrypoint_passes_on_rotation_and_fails_on_real_change(monkeypatch):
    report, code = ScheduledRun(monkeypatch, runtime("pinned_runner_probe")).run()
    assert (report["status"], code) == ("NO_CHANGE", 0)
    assert report["training_performed"] is False and report["r2_writes_performed"] is False
    report, code = ScheduledRun(monkeypatch, runtime("latest_failure")).run()
    assert (report["reason"], code) == ("RUNTIME_CHANGED", 2)
    report, code = ScheduledRun(monkeypatch, runtime("baseline"), run_id="github-1-1").run()
    assert (report["reason"], code) == ("BASELINE_CHANGED", 2)


def test_manual_dispatch_runs_the_same_read_only_comparison(monkeypatch):
    report, code = ScheduledRun(
        monkeypatch, runtime("pinned_runner_probe"), event="workflow_dispatch"
    ).run()
    assert (report["status"], code) == ("NO_CHANGE", 0)
    assert report["training_performed"] is False and report["r2_writes_performed"] is False


def test_manual_dispatch_off_main_stops_before_storage(monkeypatch):
    run = ScheduledRun(monkeypatch, runtime("baseline"), event="workflow_dispatch")

    def off_main():
        raise v04.BootstrapBlocked("execution must use protected main")

    def no_storage():
        raise AssertionError("storage must not be opened")

    monkeypatch.setattr(v04, "_require_live_main", off_main)
    monkeypatch.setattr(v04.runner, "create_store", no_storage)
    with pytest.raises(v04.BootstrapBlocked, match="protected main"):
        run.run()


def test_push_stays_skipped_without_storage_access(monkeypatch):
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    report, code = script._run(Namespace(), v04._base_report("SKIPPED", "SYNTHETIC", event="x"))
    assert (report["status"], report["r2_access_performed"], code) == ("SKIPPED", False, 0)
