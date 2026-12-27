from __future__ import annotations

import dataclasses
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from crypto_autopilot.research.automation_health import expectation_from_config

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("start_due_checks", ROOT / "scripts/start_due_checks_v0_1.py")
assert SPEC and SPEC.loader
checks = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checks)

NOW = datetime(2026, 12, 23, 3, 0, tzinfo=timezone.utc)
ROWS = {row["workflow"]: row for row in json.loads(checks.POLICY.read_text(encoding="utf-8"))["workflows"]}


def expectation(workflow: str, counted: bool = True) -> Any:
    return dataclasses.replace(
        expectation_from_config(ROWS[workflow]), accept_workflow_started_runs=counted)


def run(hours: float, conclusion: str | None = "success", event: str = "schedule",
        actor: str = "github-actions[bot]", attempt: int = 1) -> dict[str, Any]:
    return {
        "created_at": (NOW - timedelta(hours=hours)).isoformat(), "event": event,
        "status": "completed" if conclusion else "in_progress", "conclusion": conclusion,
        "actor": {"login": actor}, "triggering_actor": {"login": actor}, "run_attempt": attempt,
    }


@pytest.mark.parametrize(("runs", "due"), [
    ([run(65, "failure")], True),
    ([run(23, "failure")], False),
    ([run(65)], False),                                                      # the week is covered
    ([run(3, "failure", "workflow_dispatch"), run(65, "failure")], False),   # retried today
    ([run(1, None, "workflow_dispatch"), run(65, "failure")], False),        # still running
    # A person's run neither passes for an automatic one nor holds it back.
    ([run(17, "success", "workflow_dispatch", "a-person"), run(65, "failure")], True),
    ([run(17, "success", "workflow_dispatch", attempt=2), run(65, "failure")], True),
    ([], False),
])
def test_core100_is_retried_once_a_day_only_after_an_automatic_failure(
    runs: list[dict[str, Any]], due: bool,
) -> None:
    assert checks.is_due(expectation(checks.CORE100), runs, NOW) is due


@pytest.mark.parametrize(("runs", "due"), [
    ([run(1.9, "failure")], True),
    ([run(1.9)], True),
    ([run(1)], False),
    ([run(0.1, None, "workflow_dispatch"), run(6)], False),
    ([run(0.1, "success", "workflow_dispatch", "a-person"), run(6)], True),
    ([], True),
])
def test_health_starts_every_two_hours(runs: list[dict[str, Any]], due: bool) -> None:
    assert checks.is_due(expectation(checks.HEALTH), runs, NOW) is due


@pytest.mark.parametrize(("runs", "due"), [
    ([run(6)], True),
    ([run(6, "failure")], True),
    ([run(5.9)], False),
    ([run(1, "success", "workflow_dispatch"), run(9)], False),
    ([run(0.1, None, "workflow_dispatch"), run(9)], False),
    ([run(1, "success", "workflow_dispatch", "a-person"), run(9)], True),
    ([], False),
])
def test_a_late_shadow_collection_is_started(runs: list[dict[str, Any]], due: bool) -> None:
    assert checks.is_due(expectation(checks.SHADOW), runs, NOW) is due


@pytest.mark.parametrize("workflow", checks.DAILY)
@pytest.mark.parametrize(("runs", "due"), [
    ([run(2, "failure"), run(26)], True),
    ([run(1.9, "failure"), run(26)], False),
    ([run(5)], False),
    ([run(3, "failure", "workflow_dispatch"), run(6, "failure")], False),    # retried already
    ([run(3, "success", "workflow_dispatch"), run(6, "failure")], False),
    ([run(0.1, None, "workflow_dispatch"), run(6, "failure")], False),       # still running
    ([run(3, "failure", "workflow_dispatch", "a-person"), run(6, "failure")], True),
    ([], False),
])
def test_a_failed_daily_job_is_retried_once(
    workflow: str, runs: list[dict[str, Any]], due: bool,
) -> None:
    assert checks.is_due(expectation(workflow), runs, NOW) is due


def test_daily_receipt_states_the_shipped_rule() -> None:
    receipt = json.loads((ROOT / "research/receipts/2026-12-27-daily-job-automatic-retry-v0-1-authority.json")
                         .read_text(encoding="utf-8"))
    assert tuple(receipt["workflows"]) == checks.DAILY
    assert checks.DAILY_RETRY_AFTER == timedelta(hours=receipt["limits"]["minimum_hours_since_the_failure"])
    assert all(ROWS[workflow]["accept_workflow_started_runs"] is True for workflow in checks.DAILY)
    assert not set(receipt["excluded"]) & set(checks.DAILY)


def test_no_shadow_collection_starts_after_its_window() -> None:
    closed = dataclasses.replace(
        expectation(checks.SHADOW), active_until_utc=NOW.isoformat())
    assert not checks.is_due(closed, [run(9)], NOW)


def test_shadow_receipt_states_the_shipped_rule() -> None:
    contract = json.loads(
        (ROOT / "config/strategy_shadow_validation_v0_1.json").read_text(encoding="utf-8"))
    receipt = json.loads(
        (ROOT / contract["source"]["accepted_runs_receipt"]).read_text(encoding="utf-8"))
    hours = receipt["limits"]["minimum_hours_since_the_newest_automatic_collection"]
    assert checks.SHADOW_AFTER == timedelta(hours=hours)
    assert ROWS[checks.SHADOW]["accept_workflow_started_runs"] is True
    # Started runs alone must fit the captures that one validation may read.
    days = contract["clock"]["window_days"] + 1
    assert days * 24 / hours < contract["source"]["maximum_captures_per_run"]


@pytest.mark.parametrize("workflow", [checks.CORE100, checks.SHADOW, checks.HEALTH, *checks.DAILY])
def test_nothing_starts_that_health_would_not_count(workflow: str) -> None:
    assert not checks.is_due(expectation(workflow, counted=False), [run(65, "failure")], NOW)


def test_refresh_starts_the_checks_outside_the_chain() -> None:
    workflow = (ROOT / ".github/workflows/coin-plans-v0-1.yml").read_text(encoding="utf-8")
    assert "run: python3 scripts/start_due_checks_v0_1.py" in workflow
    assert "needs: checks" not in workflow
    for name in (checks.CORE100, checks.SHADOW, checks.HEALTH, *checks.DAILY):
        text = (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")
        assert "  workflow_dispatch:" in text
