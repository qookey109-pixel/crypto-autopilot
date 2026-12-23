from __future__ import annotations

import json
import copy
import unittest
from unittest import mock
from datetime import datetime, timezone

from crypto_autopilot.research.automation_health import (
    ResearchAutomationHealthError,
    WorkflowExpectation,
    evaluate_automation_health,
    evaluate_workflow,
    expectation_from_config,
    fetch_workflow_runs,
    scheduled_workflow_crons,
    validate_schedule_coverage,
)


NOW = datetime(2026, 8, 24, 6, 0, tzinfo=timezone.utc)


def _run(
    *,
    event: str = "schedule",
    status: str = "completed",
    conclusion: str | None = "success",
    started: str = "2026-08-24T05:30:00Z",
) -> dict[str, object]:
    return {
        "id": 42,
        "event": event,
        "status": status,
        "conclusion": conclusion,
        "run_started_at": started,
        "html_url": "https://github.com/example/repo/actions/runs/42",
    }


def _policy_row(workflow: str) -> dict[str, object]:
    with open("config/research_automation_health_v0_2.json", encoding="utf-8") as stream:
        rows = json.load(stream)["workflows"]
    return next(row for row in rows if row["workflow"] == workflow)


def _pilot_run(run_id: int, cron: str, started: str) -> dict[str, object]:
    return {
        "id": run_id, "event": "schedule", "head_branch": "main", "run_attempt": 1,
        "path": ".github/workflows/github-paper-market-pilot-v0-1.yml",
        "head_repository": {"full_name": "qookey109-pixel/crypto-autopilot"},
        "display_title": f"Paper pilot / {cron}", "workflow_id": 451308819,
        "head_sha": "4" * 40, "status": "completed", "conclusion": "failure",
        "created_at": started, "run_started_at": started,
    }


def _chain_run(run_id: int, started: str, *, login: str = "github-actions[bot]",
               attempt: int = 1, **values) -> dict[str, object]:
    return {**_run(event="workflow_dispatch", started=started, **values), "id": run_id,
            "actor": {"login": login}, "triggering_actor": {"login": login},
            "run_attempt": attempt}


class ResearchAutomationHealthTests(unittest.TestCase):
    def test_only_the_exact_reviewed_pilot_misses_stop_alerting(self) -> None:
        expectation = expectation_from_config(_policy_row("github-paper-market-pilot-v0-1.yml"))
        now = datetime(2026, 12, 22, 16, tzinfo=timezone.utc)
        first = _pilot_run(49134911366, "32 2 13 12 *", "2026-12-13T16:34:33Z")
        second = _pilot_run(49145795349, "32 3 13 12 *", "2026-12-13T18:16:58Z")
        row = evaluate_workflow(expectation, [first, second], now=now)
        self.assertEqual((row["status"], row["alert"]), ("REVIEWED_MISS", False))
        self.assertEqual([slot["status"] for slot in row["pilot_slots"]], ["MISSED", "MISSED"])

        another = {**second, "id": 49145795350}
        in_window = {**second, "created_at": "2026-12-13T03:33:00Z",
                     "run_started_at": "2026-12-13T03:33:00Z"}
        for runs in ([], [first], [first, another], [first, second, another], [first, in_window]):
            with self.subTest(runs=[run["id"] for run in runs]):
                self.assertTrue(evaluate_workflow(expectation, runs, now=now)["alert"])

        other = copy.deepcopy(_policy_row("coin-plans-v0-1.yml"))
        other["reviewed_missed_runs"] = [{"slot_ms": 1, "run_id": 2, "evidence": "x"}]
        with self.assertRaises(ResearchAutomationHealthError):
            expectation_from_config(other)

    def test_chain_runs_count_but_manual_runs_do_not(self) -> None:
        expectation = expectation_from_config(_policy_row("coin-plans-v0-1.yml"))
        self.assertEqual(expectation.allowed_events, ("schedule",))
        now = datetime(2026, 12, 23, 6, tzinfo=timezone.utc)
        good = _chain_run(1, "2026-12-23T04:00:00Z")
        waiting = _chain_run(3, "2026-12-23T05:30:00Z", status="waiting", conclusion=None)
        failed = _chain_run(2, "2026-12-23T05:00:00Z", conclusion="failure")
        manual = _chain_run(4, "2026-12-23T05:45:00Z", login="qookey109-pixel")
        rerun = _chain_run(5, "2026-12-23T05:50:00Z", attempt=2)
        for name, runs, status in (
            ("chain", [good], "HEALTHY"),
            ("a waiting run does not hide a failure", [good, failed, waiting], "FAILED"),
            ("manual success does not hide a failure", [good, failed, manual, rerun], "FAILED"),
            ("manual only", [manual, rerun], "STALE_NO_RUN"),
            ("stopped chain", [_chain_run(6, "2026-12-22T12:30:00Z"), waiting], "STALE"),
        ):
            with self.subTest(name):
                row = evaluate_workflow(expectation, runs, now=now)
                self.assertEqual(row["status"], status)
                self.assertEqual(row["alert"], status != "HEALTHY")

        # Health must not read its own previous alert as a new failure.
        health = expectation_from_config(_policy_row("research-automation-health-v0-2.yml"))
        running = _chain_run(7, "2026-12-23T05:59:00Z", status="in_progress", conclusion=None)
        row = evaluate_workflow(health, [failed, running], now=now)
        self.assertEqual((row["status"], row["alert"]), ("IN_PROGRESS", False))
        self.assertTrue(evaluate_workflow(health, [failed], now=now)["alert"])

        # A failed comparison stays an alert until a later automatic run passes.
        core100 = expectation_from_config(_policy_row("binance-usdm-detailed-training-v0-1.yml"))
        for runs, status in (
            ([failed, running], "FAILED"),
            ([failed, manual], "FAILED"),
            ([failed, _chain_run(8, "2026-12-23T05:40:00Z")], "HEALTHY_CONDITIONAL"),
        ):
            self.assertEqual(evaluate_workflow(core100, runs, now=now)["status"], status)

        strict = expectation_from_config(_policy_row("research-signal-layer-v0-2.yml"))
        self.assertEqual(strict.fetch_events, ("schedule",))
        self.assertEqual(evaluate_workflow(strict, [good], now=now)["status"], "STALE_NO_RUN")

    def test_paper_missing_first_slot_alerts_despite_grace_or_expected_stop(self) -> None:
        expectation = WorkflowExpectation(
            workflow="github-paper-market-pilot-v0-1.yml", mode="bounded", label="Paper",
            active_from_utc="2026-12-13T02:32:00Z", active_until_utc="2026-12-13T04:02:00Z",
            allowed_events=("schedule",), max_age_seconds=5400,
        )
        for instant in ("2026-12-13T03:02:00+00:00", "2026-12-13T04:02:00+00:00"):
            with self.subTest(instant=instant):
                result = evaluate_workflow(expectation, [_run(event="workflow_dispatch")],
                                           now=datetime.fromisoformat(instant))
                self.assertTrue(result["alert"])
                self.assertEqual(result["pilot_slots"][0]["status"], "MISSED")

    def test_future_bounded_workflow_waits_without_alert(self) -> None:
        expectation = WorkflowExpectation(
            workflow="future.yml",
            label="Future",
            mode="bounded",
            max_age_seconds=3600,
            active_from_utc="2026-08-27T00:00:00Z",
            active_until_utc="2026-09-04T02:00:00Z",
        )
        row = evaluate_workflow(expectation, (), now=NOW)
        self.assertEqual(row["status"], "WAITING_WINDOW")
        self.assertFalse(row["alert"])

    def test_pr_run_cannot_mask_missing_scheduled_run(self) -> None:
        expectation = WorkflowExpectation(
            workflow="capture.yml",
            label="Capture",
            mode="bounded",
            max_age_seconds=3600,
            active_from_utc="2026-08-24T00:00:00Z",
            active_until_utc="2026-08-25T00:00:00Z",
            allowed_events=("schedule",),
        )
        row = evaluate_workflow(expectation, [_run(event="pull_request")], now=NOW)
        self.assertEqual(row["status"], "STALE_NO_RUN")
        self.assertTrue(row["alert"])

    def test_recent_scheduled_success_is_healthy(self) -> None:
        expectation = WorkflowExpectation(
            workflow="daily.yml",
            label="Daily",
            mode="continuous",
            max_age_seconds=7200,
            active_from_utc="2026-08-24T00:00:00Z",
        )
        row = evaluate_workflow(expectation, [_run()], now=NOW)
        self.assertEqual(row["status"], "HEALTHY")
        self.assertFalse(row["alert"])

    def test_latest_failed_run_is_an_alert(self) -> None:
        expectation = WorkflowExpectation(
            workflow="daily.yml",
            label="Daily",
            mode="continuous",
            max_age_seconds=7200,
            active_from_utc="2026-08-24T00:00:00Z",
        )
        row = evaluate_workflow(expectation, [_run(conclusion="failure")], now=NOW)
        self.assertEqual(row["status"], "FAILED")
        self.assertTrue(row["alert"])

    def test_conditional_workflow_waits_for_dependency_during_grace(self) -> None:
        expectation = WorkflowExpectation(
            workflow="conditional.yml",
            label="Conditional",
            mode="conditional",
            max_age_seconds=7200,
            active_from_utc="2026-08-24T05:00:00Z",
        )
        row = evaluate_workflow(expectation, (), now=NOW)
        self.assertEqual(row["status"], "WAITING_DEPENDENCY")
        self.assertFalse(row["alert"])

    def test_conditional_workflow_without_run_becomes_stale(self) -> None:
        expectation = WorkflowExpectation(
            workflow="conditional.yml",
            label="Conditional",
            mode="conditional",
            max_age_seconds=7200,
            active_from_utc="2026-08-24T00:00:00Z",
        )
        row = evaluate_workflow(expectation, (), now=NOW)
        self.assertEqual(row["status"], "STALE_NO_RUN")
        self.assertTrue(row["alert"])

    def test_conditional_old_success_cannot_hide_staleness(self) -> None:
        expectation = WorkflowExpectation(
            workflow="conditional.yml",
            label="Conditional",
            mode="conditional",
            max_age_seconds=7200,
            active_from_utc="2026-08-24T00:00:00Z",
        )
        row = evaluate_workflow(
            expectation,
            [_run(started="2026-08-24T01:00:00Z")],
            now=NOW,
        )
        self.assertEqual(row["status"], "STALE")
        self.assertTrue(row["alert"])

    def test_aggregate_report_preserves_zero_runtime_authority(self) -> None:
        expectation = WorkflowExpectation(
            workflow="daily.yml",
            label="Daily",
            mode="continuous",
            max_age_seconds=7200,
            active_from_utc="2026-08-24T00:00:00Z",
        )
        report = evaluate_automation_health(
            [expectation],
            {"daily.yml": [_run()]},
            now=NOW,
        )
        self.assertEqual(report["status"], "PASS")
        self.assertFalse(report["authority"]["provider_access"])
        self.assertFalse(report["authority"]["r2_access"])
        self.assertFalse(report["authority"]["live_trading"])

    def test_aggregate_report_separates_execution_dependency_and_business_result(self) -> None:
        expectation = WorkflowExpectation(
            workflow="daily.yml",
            label="Daily",
            mode="continuous",
            max_age_seconds=7200,
            active_from_utc="2026-08-24T00:00:00Z",
        )
        report = evaluate_automation_health(
            [expectation],
            {"daily.yml": [_run()]},
            now=NOW,
            schema="research-automation-health-v0.2",
        )
        row = report["workflows"][0]
        self.assertEqual(row["execution"]["status"], "HEALTHY")
        self.assertEqual(
            row["dependency"]["status"],
            "UNKNOWN_FROM_GITHUB_RUN_METADATA",
        )
        self.assertEqual(
            row["business_result"]["status"],
            "UNKNOWN_FROM_GITHUB_RUN_METADATA",
        )
        self.assertEqual(row["business_result"]["workflow_conclusion"], "success")

    def test_fetch_workflow_runs_filters_main_schedule_and_pages(self) -> None:
        calls: list[str] = []

        class _Response:
            def __init__(self, payload: dict[str, object]) -> None:
                self.payload = payload

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb) -> None:
                return None

            def read(self) -> bytes:
                return json.dumps(self.payload).encode("utf-8")

        payloads = [
            {"workflow_runs": [_run(started="2026-08-24T05:30:00Z")]},
            {"workflow_runs": []},
        ]

        def fake_urlopen(request, timeout):
            self.assertEqual(timeout, 20)
            calls.append(request.full_url)
            return _Response(payloads.pop(0))

        with mock.patch(
            "crypto_autopilot.research.automation_health.urlopen",
            side_effect=fake_urlopen,
        ):
            rows = fetch_workflow_runs(
                repository="example/repo",
                workflow="daily.yml",
                token="token",
                branch="main",
                allowed_events=("schedule",),
                per_page=1,
                max_pages=3,
            )

        self.assertEqual(len(rows), 1)
        self.assertEqual(len(calls), 2)
        self.assertTrue(all("branch=main" in url for url in calls))
        self.assertTrue(all("event=schedule" in url for url in calls))
        self.assertTrue(all("per_page=1" in url for url in calls))
        self.assertIn("page=1", calls[0])
        self.assertIn("page=2", calls[1])

    def test_v0_2_report_schema_is_explicit(self) -> None:
        expectation = WorkflowExpectation(
            workflow="daily.yml",
            label="Daily",
            mode="continuous",
            max_age_seconds=7200,
        )
        report = evaluate_automation_health(
            [expectation],
            {"daily.yml": [_run()]},
            now=NOW,
            schema="research-automation-health-v0.2",
        )
        self.assertEqual(report["schema"], "research-automation-health-v0.2")

    def test_schedule_coverage_rejects_manual_event_as_health(self) -> None:
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as directory:
            workflow_dir = Path(directory)
            (workflow_dir / "daily.yml").write_text(
                'name: Daily\non:\n  schedule:\n    - cron: "17 2 * * *"\n',
                encoding="utf-8",
            )
            expectation = WorkflowExpectation(
                workflow="daily.yml",
                label="Daily",
                mode="continuous",
                max_age_seconds=7200,
                allowed_events=("schedule", "workflow_dispatch"),
            )
            with self.assertRaisesRegex(ValueError, "manual events"):
                validate_schedule_coverage([expectation], workflow_dir)

    def test_schedule_coverage_matches_exact_cron_inventory(self) -> None:
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as directory:
            workflow_dir = Path(directory)
            (workflow_dir / "daily.yml").write_text(
                'name: Daily\non:\n  schedule:\n    - cron: "17 2 * * *"\n',
                encoding="utf-8",
            )
            expectation = WorkflowExpectation(
                workflow="daily.yml",
                label="Daily",
                mode="continuous",
                max_age_seconds=7200,
                allowed_events=("schedule",),
            )
            self.assertEqual(
                scheduled_workflow_crons(workflow_dir),
                {"daily.yml": ["17 2 * * *"]},
            )
            coverage = validate_schedule_coverage([expectation], workflow_dir)
            self.assertTrue(coverage["complete"])
            self.assertFalse(coverage["manual_events_count_as_health"])
            self.assertEqual(coverage["unmonitored_scheduled_workflows"], [])
            self.assertEqual(coverage["duplicate_monitored_workflows"], [])


if __name__ == "__main__":
    unittest.main()
