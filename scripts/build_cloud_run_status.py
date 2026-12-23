"""Project current GitHub schedule metadata into a non-authoritative Pages view.

Only GitHub Actions run metadata plus versioned Repository schedule/health policy
is read. Artifacts, logs, provider data, R2 objects, secrets and business-result
payloads are deliberately not read. Workflow success is never promoted into a
business-result claim.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen

from crypto_autopilot.research.automation_health import (
    WorkflowExpectation,
    expectation_from_config,
    is_automatic_run,
)
from crypto_autopilot.research.paper_pilot_status import WORKFLOW, pilot_slots

REPOSITORY = "qookey109-pixel/crypto-autopilot"
API = f"https://api.github.com/repos/{REPOSITORY}"
ROOT = Path(__file__).resolve().parents[1]
AUTOMATIC_OPERATIONS = ROOT / "config/github_automatic_research_operations_v0_5.json"
HEALTH_POLICY = ROOT / "config/research_automation_health_v0_2.json"
SCHEDULE_PROJECTION = ROOT / "config/automation_schedule_projection_v0_1.json"
EXPIRED_AUTHORITY_LINKS = {
    "provider-equivalence-v0-12-successor-metadata-capture.yml":
        "config/provider_equivalence_v0_12_successor_metadata_window_v0_1.json",
}
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
DIAGNOSTIC_WORKFLOWS = {
    "cloud-paper-billing-history-v0-1.yml": "Cloud Paper Billing History V0.1",
    "cloud-paper-billing-history-v0-2.yml": "Cloud Paper Billing History V0.2 Diagnostic",
}
# Research that is started by hand or by a pull request, so it has no schedule.
RESEARCH_RUNS = (
    {"id": "trend-evaluation", "title": "趨勢跟隨：歷史驗證",
     "workflow": "trend-family-evaluation-v0-1.yml", "event": "workflow_dispatch",
     "runTitle": "Family evaluation trend-v0-1"},
    {"id": "breakout-reversion-evaluation", "title": "突破與均值回歸：歷史驗證",
     "workflow": "trend-family-evaluation-v0-1.yml", "event": "workflow_dispatch",
     "runTitle": "Family evaluation breakout-reversion-v0-2"},
    {"id": "forecast-model-trial", "title": "AI 預測模型：合成資料試驗",
     "workflow": "forecast-model-trial-v0-1.yml", "event": "pull_request",
     "runTitle": None},
)
# A check that ends red when it finds trouble elsewhere. The first step looks at the
# other jobs. The second passes only when the first wrote a complete report.
CHECK_STEPS = {
    "research-automation-health-v0-2.yml": (
        "Check every current scheduled research automation",
        "Assert complete schedule coverage and zero execution authority",
    ),
}
RECENT_RUN_LIMIT = 12
RUNS_PER_PAGE = 20
FAILED_STATES = {"WORKFLOW_FAILED", "TIMED_OUT"}


def _load(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError(f"expected JSON object: {path}")
    return payload


def load_expectations() -> dict[str, WorkflowExpectation]:
    """Return which runs of each monitored workflow count as automatic."""
    return {row["workflow"]: expectation_from_config(row)
            for row in _load(HEALTH_POLICY)["workflows"]}


def load_monitor_definitions() -> list[dict]:
    automatic = _load(AUTOMATIC_OPERATIONS)
    health = _load(HEALTH_POLICY)
    projection = _load(SCHEDULE_PROJECTION)
    if automatic.get("schema") != "github-automatic-research-operations-v0.5":
        raise RuntimeError("automatic operations V0.5 required")
    if health.get("schema") != "research-automation-health-v0.2":
        raise RuntimeError("research automation health V0.2 required")
    if projection.get("schema") != "qookey-automation-schedule-projection-policy-v0.1":
        raise RuntimeError("automation schedule projection V0.1 required")

    health_rows = {
        row["workflow"]: row
        for row in health.get("workflows", [])
        if isinstance(row, dict) and isinstance(row.get("workflow"), str)
    }
    projected_rows = {}
    for row in projection.get("jobs", []):
        workflow = row.get("workflow") if isinstance(row, dict) else None
        expected = row.get("expected_crons") if isinstance(row, dict) else None
        if isinstance(workflow, str) and isinstance(expected, list) and expected:
            projected_rows[Path(workflow).name] = row

    definitions: list[dict] = []
    automatic_rows = automatic.get("scheduled_workflows")
    if not isinstance(automatic_rows, list):
        raise RuntimeError("automatic operations scheduled_workflows missing")
    for row in automatic_rows:
        if not isinstance(row, dict) or not isinstance(row.get("workflow"), str):
            raise RuntimeError("automatic operations workflow row invalid")
        workflow = row["workflow"]
        health_row = health_rows.get(workflow)
        if health_row is None:
            raise RuntimeError(f"health inventory missing workflow: {workflow}")
        projected = projected_rows.get(workflow)
        lifecycle = str(row.get("lifecycle_state") or "")
        if lifecycle not in {
            "CURRENT_EFFECTIVE",
            "EXPIRED_BOUNDED_FROZEN_CRON_DECLARATION",
        }:
            raise RuntimeError(f"unknown schedule lifecycle: {workflow}: {lifecycle}")
        authority_link = (
            projected.get("authority_link")
            if projected is not None
            else EXPIRED_AUTHORITY_LINKS.get(workflow)
        )
        if not isinstance(authority_link, str) or not authority_link:
            raise RuntimeError(f"authority link missing: {workflow}")
        operation_id = (
            str(projected.get("id"))
            if projected is not None
            else workflow.removesuffix(".yml")
        )
        title = (
            str(projected.get("title"))
            if projected is not None
            else str(health_row.get("label") or workflow)
        )
        authority_state = (
            str(projected.get("status"))
            if projected is not None
            else "HISTORICAL_WINDOW_ENDED"
        )
        definitions.append({
            "operationId": operation_id,
            "title": title,
            "workflow": workflow,
            "lifecycleState": lifecycle,
            "authorityState": authority_state,
            "authorityPath": authority_link,
            "authorityUrl": f"https://github.com/{REPOSITORY}/blob/main/{authority_link}",
            "maxAgeSeconds": health_row.get("max_age_seconds"),
            "activeFromUtc": health_row.get("active_from_utc"),
            "activeUntilUtc": health_row.get("active_until_utc"),
        })

    if set(health_rows) != {row["workflow"] for row in definitions}:
        raise RuntimeError("health and automatic-operations workflow inventories diverged")
    semantics = automatic["schedule_semantics"]
    effective = {
        row["workflow"]: row["cron_utc"] for row in automatic_rows
        if row["lifecycle_state"] == "CURRENT_EFFECTIVE"
    }
    if (len(definitions) != len(health_rows)
            or len(health_rows) != len(health["workflows"])
            or len(definitions) != semantics["repository_cron_declaration_count"]
            or len(health_rows) != semantics["monitored_cron_declaration_count"]
            or len(effective) != semantics["current_effective_schedule_count"]
            or len(effective) + 1 != len(definitions)
            or effective != {key: row["expected_crons"] for key, row in projected_rows.items()}):
        raise RuntimeError("schedule policies disagree on live inventory or cron expressions")
    if sum(
        row["lifecycleState"] == "EXPIRED_BOUNDED_FROZEN_CRON_DECLARATION"
        for row in definitions
    ) != 1:
        raise RuntimeError("expected one expired frozen cron declaration")
    return definitions


def run_state(run: dict) -> str:
    if run.get("status") == "completed":
        return {
            "success": "WORKFLOW_SUCCESS",
            "failure": "WORKFLOW_FAILED",
            "cancelled": "CANCELLED",
            "timed_out": "TIMED_OUT",
            "skipped": "SKIPPED",
        }.get(run.get("conclusion"), "UNVERIFIED")
    if run.get("status") in {
        "queued", "in_progress", "waiting", "requested", "pending"
    }:
        return "RUNNING"
    return "UNVERIFIED"


def automatic_runs(
    runs: list[dict], workflow: str, expectation: WorkflowExpectation | None = None,
) -> list[dict]:
    """Runs of this workflow on main that no person started, newest first.

    A run that waits for the hourly timer has not started, so it is not listed yet.
    """
    candidates = [
        run for run in runs
        if run.get("head_branch") == "main"
        and (is_automatic_run(expectation, run) if expectation
             else run.get("event") == "schedule")
        and run.get("status") != "waiting"
        and run.get("path") == f".github/workflows/{workflow}"
        and run.get("head_repository", {}).get("full_name") == REPOSITORY
        and type(run.get("id")) is int
        and SHA_RE.fullmatch(str(run.get("head_sha", "")))
    ]
    return sorted(candidates, key=lambda row: row["id"], reverse=True)


def project_recent_runs(
    runs: list[dict], workflow: str, expectation: WorkflowExpectation | None = None,
) -> list[dict]:
    return [
        {
            "runId": run["id"],
            "state": run_state(run),
            "startedAtUtc": run.get("run_started_at") or run.get("created_at"),
        }
        for run in automatic_runs(runs, workflow, expectation)[:RECENT_RUN_LIMIT]
    ]


def failure_streak(
    runs: list[dict], workflow: str, expectation: WorkflowExpectation | None = None,
) -> dict | None:
    """Count the automatic runs that failed since the last one that succeeded."""
    ended = [run for run in automatic_runs(runs, workflow, expectation)
             if run_state(run) in FAILED_STATES | {"WORKFLOW_SUCCESS"}]
    failed = []
    for run in ended:
        if run_state(run) not in FAILED_STATES:
            break
        failed.append(run)
    if not failed:
        return None
    return {
        "count": len(failed),
        "sinceUtc": failed[-1].get("run_started_at") or failed[-1].get("created_at"),
        "latestUtc": failed[0].get("run_started_at") or failed[0].get("created_at"),
        # Without a success on the page, still older runs may have failed too.
        "mayBeLonger": len(failed) == len(ended) and len(runs) >= RUNS_PER_PAGE,
        "latestRunId": failed[0]["id"],
        "laterManualSuccessUtc": None,
        "foundTroubleElsewhere": None,
    }


def found_trouble_elsewhere(jobs: list[dict], workflow: str) -> bool:
    """Tell a check that worked and found trouble from a check that broke."""
    ended = {step.get("name"): step.get("conclusion")
             for job in jobs for step in job.get("steps") or []}
    check, report = CHECK_STEPS[workflow]
    failed = [name for name, conclusion in ended.items()
              if conclusion not in {"success", "skipped"}]
    return failed == [check] and ended.get(report) == "success"


def project_run(
    runs: list[dict], workflow: str, expectation: WorkflowExpectation | None = None,
) -> dict:
    candidates = automatic_runs(runs, workflow, expectation)
    if not candidates:
        return {
            "state": "UNVERIFIED",
            "runId": None,
            "headSha": None,
            "evidenceTimeUtc": None,
            "workflowConclusion": None,
            "sourceUrl": None,
        }

    run = candidates[0]
    evidence_time = run.get("run_started_at") or run.get("created_at")
    if not isinstance(evidence_time, str):
        evidence_time = None
    return {
        "state": run_state(run),
        "runId": run["id"],
        "headSha": run["head_sha"],
        "evidenceTimeUtc": evidence_time,
        "workflowConclusion": run.get("conclusion"),
        "sourceUrl": f"https://github.com/{REPOSITORY}/actions/runs/{run['id']}",
    }


def project_diagnostic_run(
    runs: list[dict],
    workflow: str,
    *,
    event: str = "workflow_dispatch",
    run_title: str | None = None,
) -> dict:
    candidates = [
        run for run in runs
        if (event == "pull_request" or run.get("head_branch") == "main")
        and run.get("event") == event
        and (run_title is None or run.get("display_title") == run_title)
        and run.get("path") == f".github/workflows/{workflow}"
        and run.get("head_repository", {}).get("full_name") == REPOSITORY
        and type(run.get("id")) is int
        and type(run.get("run_attempt")) is int
        and SHA_RE.fullmatch(str(run.get("head_sha", "")))
    ]
    if not candidates:
        return {
            "state": "NO_RUN",
            "runId": None,
            "runAttempt": None,
            "event": None,
            "headSha": None,
            "createdAtUtc": None,
            "workflowConclusion": None,
            "sourceUrl": None,
        }

    run = max(candidates, key=lambda row: row["id"])
    created = run.get("created_at")
    if not isinstance(created, str):
        created = None
    return {
        "state": run_state(run),
        "runId": run["id"],
        "runAttempt": run["run_attempt"],
        "event": run["event"],
        "headSha": run["head_sha"],
        "createdAtUtc": created,
        "workflowConclusion": run.get("conclusion"),
        "sourceUrl": f"https://github.com/{REPOSITORY}/actions/runs/{run['id']}",
    }


def _parse_utc(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def freshness_state(definition: dict, latest: dict, *, now: datetime) -> str:
    if definition["lifecycleState"] == "EXPIRED_BOUNDED_FROZEN_CRON_DECLARATION":
        return "EXPIRED_WINDOW"

    active_until = _parse_utc(definition.get("activeUntilUtc"))
    if active_until is not None and now >= active_until:
        return "EXPIRED_WINDOW"
    if latest.get("state") == "QUERY_FAILED":
        return "QUERY_FAILED"

    evidence = _parse_utc(latest.get("evidenceTimeUtc"))
    max_age = definition.get("maxAgeSeconds")
    active_from = _parse_utc(definition.get("activeFromUtc"))
    if evidence is None:
        if isinstance(max_age, int) and active_from is not None:
            if now <= active_from + timedelta(seconds=max_age):
                return "WAITING_FIRST_SCHEDULE"
        return "NO_AUTOMATIC_RUN"

    if latest.get("state") == "RUNNING":
        if not isinstance(max_age, int):
            return "RUNNING"
        age_seconds = (now - evidence).total_seconds()
        if age_seconds < 0:
            return "UNVERIFIED"
        return "RUNNING" if age_seconds <= max_age else "STALLED"

    if not isinstance(max_age, int):
        return "NOT_APPLICABLE"
    age_seconds = (now - evidence).total_seconds()
    if age_seconds < 0:
        return "UNVERIFIED"
    return "FRESH" if age_seconds <= max_age else "STALE"


def schedule_window_state(definition: dict, *, now: datetime) -> str:
    if definition["lifecycleState"] == "EXPIRED_BOUNDED_FROZEN_CRON_DECLARATION":
        return "EXPIRED"

    active_from = _parse_utc(definition.get("activeFromUtc"))
    if active_from is not None and now < active_from:
        return "PENDING"

    active_until = _parse_utc(definition.get("activeUntilUtc"))
    if active_until is not None and now >= active_until:
        return "EXPIRED"
    return "EFFECTIVE"


def collect(fetch_json, *, now: datetime | None = None) -> dict:
    observed = now or datetime.now(timezone.utc)
    definitions = load_monitor_definitions()
    expectations = load_expectations()
    items: list[dict] = []

    def history_of(workflow: str, event: str) -> list[dict]:
        return fetch_json(
            f"{API}/actions/workflows/{workflow}/runs"
            f"?branch=main&event={event}&per_page={RUNS_PER_PAGE}")["workflow_runs"]

    def manual_success_after(workflow: str, failed_utc: str | None) -> str | None:
        """A repaired job stays red until its next schedule, so say that it works again."""
        try:
            run = project_diagnostic_run(history_of(workflow, "workflow_dispatch"), workflow)
        except Exception:
            return None
        created, failed = _parse_utc(run["createdAtUtc"]), _parse_utc(failed_utc)
        if run["state"] != "WORKFLOW_SUCCESS" or created is None or failed is None:
            return None
        return run["createdAtUtc"] if created > failed else None

    def check_result(workflow: str, run_id: int) -> bool | None:
        if workflow not in CHECK_STEPS:
            return None
        try:
            jobs = fetch_json(f"{API}/actions/runs/{run_id}/jobs?per_page=100")["jobs"]
            return found_trouble_elsewhere(jobs, workflow)
        except Exception:
            return None

    for definition in definitions:
        workflow = definition["workflow"]
        expectation = expectations[workflow]
        history = None
        recent: list[dict] = []
        streak = None
        try:
            history = [run for event in expectation.fetch_events
                       for run in history_of(workflow, event)]
            latest = project_run(history, workflow, expectation)
            recent = project_recent_runs(history, workflow, expectation)
            streak = failure_streak(history, workflow, expectation)
        except Exception:
            latest = {
                "state": "QUERY_FAILED",
                "runId": None,
                "headSha": None,
                "evidenceTimeUtc": None,
                "workflowConclusion": None,
                "sourceUrl": None,
            }
        item = dict(definition)
        item["latestAutomaticRun"] = latest
        item["recentAutomaticRuns"] = recent
        item["freshnessState"] = freshness_state(item, latest, now=observed)
        if streak and item["freshnessState"] != "EXPIRED_WINDOW":
            streak["laterManualSuccessUtc"] = manual_success_after(workflow, streak["latestUtc"])
            streak["foundTroubleElsewhere"] = check_result(workflow, streak["latestRunId"])
        item["failureStreak"] = streak
        item["businessResult"] = {
            "status": "UNKNOWN_FROM_GITHUB_RUN_METADATA",
            "reason": "WORKFLOW_CONCLUSION_IS_NOT_BUSINESS_RESULT",
        }
        if workflow == WORKFLOW:
            item["pilotSlots"] = pilot_slots(history, observed, fetch_json)
        items.append(item)

    def latest_run(
        workflow: str, *, event: str = "workflow_dispatch", run_title: str | None = None
    ) -> dict:
        branch = "" if event == "pull_request" else "branch=main&"
        try:
            payload = fetch_json(
                f"{API}/actions/workflows/{workflow}/runs"
                f"?{branch}event={event}&per_page=20"
            )
            return project_diagnostic_run(
                payload.get("workflow_runs", []), workflow, event=event, run_title=run_title)
        except Exception:
            return {
                "state": "QUERY_FAILED",
                "runId": None,
                "runAttempt": None,
                "event": None,
                "headSha": None,
                "createdAtUtc": None,
                "workflowConclusion": None,
                "sourceUrl": None,
            }

    diagnostic_runs = [
        {"workflow": workflow, "title": title, "latestRun": latest_run(workflow)}
        for workflow, title in DIAGNOSTIC_WORKFLOWS.items()
    ]
    research_runs = [
        {
            "id": row["id"],
            "title": row["title"],
            "workflow": row["workflow"],
            "latestRun": latest_run(
                row["workflow"], event=row["event"], run_title=row["runTitle"]),
        }
        for row in RESEARCH_RUNS
    ]

    window_states = [schedule_window_state(row, now=observed) for row in items]
    current = sum(state == "EFFECTIVE" for state in window_states)
    expired = sum(state == "EXPIRED" for state in window_states)
    pending = sum(state == "PENDING" for state in window_states)
    frozen_expired = sum(
        row["lifecycleState"] == "EXPIRED_BOUNDED_FROZEN_CRON_DECLARATION"
        for row in items
    )
    return {
        "schema": "qookey-cloud-run-status-v0.2",
        "authority": False,
        "mode": "GITHUB_ACTIONS_METADATA_ONLY",
        "observedAtUtc": observed.isoformat(),
        "summary": {
            "repositoryCronDeclarationCount": len(items),
            "monitoredCronDeclarationCount": len(items),
            "currentEffectiveScheduleCount": current,
            "expiredScheduleCount": expired,
            "pendingScheduleCount": pending,
            "expiredFrozenCronDeclarationCount": frozen_expired,
        },
        "items": items,
        "diagnosticRuns": diagnostic_runs,
        "researchRuns": research_runs,
        "safetyBoundary": {
            "providerReadsPerformed": False,
            "r2ReadsPerformed": False,
            "r2WritesPerformed": False,
            "artifactReadsPerformed": False,
            "logReadsPerformed": False,
            "holdoutAccessed": False,
            "sourceSwitchAuthorized": False,
            "tradePlanAuthorized": False,
            "realMoneyOrderAuthorized": False,
            "liveTradingAuthorized": False,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    token = os.environ.get("GITHUB_TOKEN")
    if not token or os.environ.get("GITHUB_ACTIONS") != "true":
        raise SystemExit("GitHub-hosted execution with scoped token required")

    def fetch_json(url):
        request = Request(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        with urlopen(request, timeout=15) as response:  # noqa: S310 - fixed GitHub API
            return json.load(response)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(collect(fetch_json), indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
