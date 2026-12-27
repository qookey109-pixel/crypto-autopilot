"""Start the Core100 check, the Shadow collection and the Health check when GitHub's schedule is late.

A read-only daily job whose scheduled run failed is started once more.

The hourly coin plan refresh runs this. Its workflow token starts the runs, so Health can
tell them from runs that a person starts.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from crypto_autopilot.research.automation_health import (  # noqa: E402
    WorkflowExpectation,
    expectation_from_config,
    fetch_workflow_runs,
    is_automatic_run,
    parse_utc,
)

POLICY = ROOT / "config/research_automation_health_v0_2.json"
CORE100 = "binance-usdm-detailed-training-v0-1.yml"
SHADOW = "prospective-shadow-collection-v0-1.yml"
HEALTH = "research-automation-health-v0-2.yml"
# These only read. The daily signal collection writes to R2 and is never repeated here.
DAILY = ("resource-hub-supply-chain-v0-2.yml", "research-signal-quality-v0-1.yml")
# Long enough for a short outage to end, and early enough to matter before the next day.
DAILY_RETRY_AFTER = timedelta(hours=2)
CORE100_RETRY_AFTER = timedelta(hours=24)
# The refresh comes about once an hour, a few minutes early or late. A full two hours would
# often leave Health to the third one.
HEALTH_AFTER = timedelta(minutes=110)
# The continuity check calls more than six hours a gap, and Health alerts after eight. Starting
# earlier could give a 60-day window more captures than the validation may read.
SHADOW_AFTER = timedelta(hours=6)


def is_due(expectation: WorkflowExpectation, runs: Sequence[Mapping[str, Any]], now: datetime) -> bool:
    """Judge the newest automatic run. One that has not ended is never doubled."""

    if not expectation.accept_workflow_started_runs:
        return False  # Health would not count the run, so it would be started again and again.
    if expectation.active_until_utc and now >= parse_utc(expectation.active_until_utc):
        return False
    automatic = [run for run in runs if is_automatic_run(expectation, run)]
    if any(run.get("status") != "completed" for run in automatic):
        return False
    if not automatic:
        return expectation.workflow == HEALTH
    newest = max(automatic, key=lambda run: parse_utc(str(run["created_at"])))
    age = now - parse_utc(str(newest["created_at"]))
    if expectation.workflow == HEALTH:
        return age >= HEALTH_AFTER
    if expectation.workflow == SHADOW:
        return age >= SHADOW_AFTER
    if expectation.workflow in DAILY:
        # Only a scheduled run gets a retry, so a retry that fails is not repeated.
        return (newest.get("event") == "schedule" and age >= DAILY_RETRY_AFTER
                and newest.get("conclusion") not in expectation.allowed_conclusions)
    # After a success the weekly schedule is enough.
    return newest.get("conclusion") not in expectation.allowed_conclusions and age >= CORE100_RETRY_AFTER


def start(repository: str, workflow: str, token: str) -> None:
    request = Request(
        f"https://api.github.com/repos/{repository}/actions/workflows/{workflow}/dispatches",
        data=json.dumps({"ref": "main"}).encode(),
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "crypto-autopilot-due-checks-v0.1",
        },
        method="POST",
    )
    with urlopen(request, timeout=20):
        pass


def main() -> int:
    repository, token = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
    rows = {row["workflow"]: row for row in json.loads(POLICY.read_text(encoding="utf-8"))["workflows"]}
    for workflow in (CORE100, SHADOW, HEALTH, *DAILY):
        expectation = expectation_from_config(rows[workflow])
        runs = fetch_workflow_runs(
            repository=repository, workflow=workflow, token=token,
            allowed_events=expectation.fetch_events, max_pages=1)
        due = is_due(expectation, runs, datetime.now(timezone.utc))
        if due:
            start(repository, workflow, token)
        print(f"{workflow}: {'started' if due else 'not due'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
