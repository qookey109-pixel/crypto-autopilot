from __future__ import annotations

import json
from pathlib import Path

from crypto_autopilot.research.automation_health import (
    expectation_from_config,
    validate_schedule_coverage,
)


ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "config/github_automatic_research_operations_v0_5.json"
HEALTH = ROOT / "config/research_automation_health_v0_2.json"
RECEIPT = (
    ROOT
    / "research/receipts/2026-09-01-github-automatic-research-operations-v0-1-authority.json"
)


def _load(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_policy_matches_every_repository_cron_exactly() -> None:
    policy = _load(POLICY)
    scheduled = {
        row["workflow"]: row["cron_utc"] for row in policy["scheduled_workflows"]
    }
    health = _load(HEALTH)
    expectations = [expectation_from_config(row) for row in health["workflows"]]
    coverage = validate_schedule_coverage(expectations, ROOT / ".github/workflows")
    assert coverage["complete"] is True
    assert coverage["scheduled_workflow_count"] == 11
    assert coverage["workflows"] == scheduled
    assert "provider-equivalence-v0-12-successor-metadata-capture.yml" in scheduled
    assert len(scheduled) == 11
    effective = {
        row["workflow"]
        for row in policy["scheduled_workflows"]
        if row["lifecycle_state"] == "CURRENT_EFFECTIVE"
    }
    expired = {
        row["workflow"]
        for row in policy["scheduled_workflows"]
        if row["lifecycle_state"] == "EXPIRED_BOUNDED_FROZEN_CRON_DECLARATION"
    }
    assert len(effective) == 10
    assert "github-paper-continuous-v0-1.yml" in effective
    assert "github-paper-market-pilot-v0-1.yml" in effective
    assert expired == {"provider-equivalence-v0-12-successor-metadata-capture.yml"}
    semantics = policy["schedule_semantics"]
    assert semantics["repository_cron_declaration_count"] == 11
    assert semantics["monitored_cron_declaration_count"] == 11
    assert semantics["current_effective_schedule_count"] == 10
    assert semantics["expired_frozen_cron_declaration_count"] == 1
    assert semantics["workflow_file_mutation_required"] is False
    assert semantics["outside_window_execution_effective"] is False
    assert semantics["replay_or_backfill_authorized"] is False
    health_by_workflow = {row["workflow"]: row for row in health["workflows"]}
    v012_health = health_by_workflow[
        "provider-equivalence-v0-12-successor-metadata-capture.yml"
    ]
    pilot = health_by_workflow["github-paper-market-pilot-v0-1.yml"]
    assert pilot["mode"] == "bounded"
    assert pilot["active_from_utc"] == "2026-12-13T02:32:00Z"
    assert pilot["active_until_utc"] == "2026-12-13T04:02:00Z"
    assert v012_health["mode"] == "bounded"
    assert v012_health["active_until_utc"] == "2026-09-12T04:00:00Z"
    assert v012_health["allowed_events"] == ["schedule"]


def test_manual_runs_are_not_normal_operations_or_health_evidence() -> None:
    policy = _load(POLICY)
    normal = policy["normal_operation"]
    assert normal["manual_dispatch_required"] is False
    assert normal["manual_dispatch_counts_as_automation_health"] is False
    health = _load(HEALTH)
    assert all(row["allowed_events"] == ["schedule"] for row in health["workflows"])


def test_automation_adds_no_holdout_model_or_trading_authority() -> None:
    policy = _load(POLICY)
    assert policy["authority"]["github_actions_metadata_read_only"] is True
    for key, value in policy["authority"].items():
        if key != "github_actions_metadata_read_only":
            assert value is False, key
    health = _load(HEALTH)
    assert health["authority"]["github_actions_metadata_read_only"] is True
    for key, value in health["authority"].items():
        if key != "github_actions_metadata_read_only":
            assert value is False, key


def test_historical_authority_receipt_preserves_frozen_boundary() -> None:
    receipt = _load(RECEIPT)
    assert receipt["schema"] == "github-automatic-research-operations-authority-v0.1"
    assert receipt["status"] == "AUTHORIZED_ON_PROTECTED_MAIN_MERGE"
    assert receipt["bound_files"]
    for row in receipt["bound_files"]:
        assert (ROOT / row["path"]).exists()
        assert len(row["sha256"]) == 64
        assert all(character in "0123456789abcdef" for character in row["sha256"])
    assert _load(POLICY)["schema"] == "github-automatic-research-operations-v0.5"
    assert all(value is False for value in receipt["explicitly_not_authorized"].values())
