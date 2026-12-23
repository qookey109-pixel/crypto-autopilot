#!/usr/bin/env python3
"""Evaluate registered Shadow strategies on the archives of the Shadow collection.

It reads existing GitHub archives. Public Pionex funding is read only for a
strategy whose window is complete. Without a registered strategy it checks that
the newest archives can still be read and verified.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Any

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.exchanges.pionex_public import PionexPublicClient
from crypto_autopilot.history.pionex_funding_history import collect_bounded_funding_history
from crypto_autopilot.research.automation_health import is_workflow_started_run
from crypto_autopilot.research.prospective_shadow_continuity_v0_1 import (
    inspect_shadow_batch_continuity,
)
from crypto_autopilot.research.shadow_original_zip_audit_v0_1 import (
    OriginalZipReviewRequired,
    verify_existing_original_zip,
)
from crypto_autopilot.research.strategy_shadow_v0_1 import (
    CONTRACT,
    PASSED,
    REGISTRY,
    Capture,
    ShadowStrategy,
    eligible_captures,
    evaluate_shadow,
    load_shadow_strategies,
)
from crypto_autopilot.research.trend_family_evaluation_v0_1 import risk_from_config

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "qookey109-pixel/crypto-autopilot"
ARCHIVE = "prospective-shadow-v0-1-{}-1"
RETENTION_DAYS = 90
# A workflow token may send 1,000 requests per hour. Each capture needs two.
MAXIMUM_PAGES = 90
Api = Callable[[str], bytes]


def _load(path: str) -> dict[str, Any]:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def require_authority(contract: Mapping[str, Any], environment: Mapping[str, str]) -> None:
    allowed = {
        "execution_authorized", "github_artifact_read_authorized",
        "public_pionex_funding_read_authorized", "automatic_start_authorized",
        "strategy_registration_authorized",
    }
    if any(value is not (name in allowed) for name, value in contract["authority"].items()):
        raise RuntimeError("the Shadow contract does not grant exactly this run")
    expected = {
        "GITHUB_ACTIONS": "true",
        "GITHUB_REPOSITORY": REPOSITORY,
        "GITHUB_REF": "refs/heads/main",
    }
    if any(environment.get(name) != value for name, value in expected.items()):
        raise RuntimeError("only hosted main may run")


def github(path: str) -> bytes:
    command = ["gh", "api", f"repos/{REPOSITORY}/{path}"]
    return subprocess.run(command, check=True, capture_output=True).stdout


def _pages(api: Api, path: str, key: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for page in range(1, MAXIMUM_PAGES + 1):
        found = json.loads(api(f"{path}per_page=100&page={page}"))[key]
        rows += found
        if len(found) < 100:
            return rows
    raise RuntimeError("GitHub returned more pages than this run may read")


def list_runs(api: Api, contract: Mapping[str, Any], now: datetime) -> list[dict[str, Any]]:
    """Successful automatic runs whose archives have not expired, oldest first.

    A run that a workflow started counts like a scheduled one. A person's run does not.
    """

    workflow = Path(contract["source"]["collection_workflow"]).name
    since = (now - timedelta(days=RETENTION_DAYS)).date().isoformat()
    path = f"actions/workflows/{workflow}/runs?status=success&created=%3E{since}&"
    runs = {run["id"]: run for run in _pages(api, path, "workflow_runs")}
    first = (
        run for run in runs.values()
        if run["run_attempt"] == 1
        and (run["event"] == "schedule" or is_workflow_started_run(run))
    )
    return sorted(first, key=lambda run: run["created_at"])


def read_capture(
    api: Api, run: Mapping[str, Any], artifacts: Mapping[str, Mapping[str, Any]]
) -> Capture:
    """Download one archive and verify its digest, run identity and content."""

    artifact = artifacts.get(ARCHIVE.format(run["id"]))
    if artifact is None or artifact["expired"]:
        raise OriginalZipReviewRequired("ARCHIVE_NOT_AVAILABLE")
    expected = {
        "run_id": run["id"], "run_number": run["run_number"], "artifact_id": artifact["id"],
        "created_at_utc": run["created_at"], "head_sha": run["head_sha"],
        "zip_sha256": artifact["digest"].removeprefix("sha256:"),
    }
    report = verify_existing_original_zip(
        api(f"actions/artifacts/{artifact['id']}/zip"), expected, run, artifact,
        json.loads(api(f"actions/runs/{run['id']}/jobs"))["jobs"],
        accept_workflow_started=True,
    )
    created = datetime.fromisoformat(artifact["created_at"].replace("Z", "+00:00"))
    # GitHub reports whole seconds. Count the archive from the end of that second.
    return Capture(int(created.timestamp() * 1000) + 999, report)


def read_captures(
    api: Api, runs: Sequence[Mapping[str, Any]]
) -> tuple[list[Capture], list[dict[str, Any]]]:
    captures, rejected = [], []
    artifacts = {row["name"]: row for row in _pages(api, "actions/artifacts?", "artifacts")}
    for run in runs:
        try:
            captures.append(read_capture(api, run, artifacts))
        except OriginalZipReviewRequired as error:
            rejected.append({"run_id": run["id"], "reason": str(error)})
    return captures, rejected


@cache
def registry_at(sha: str) -> dict[str, Any]:
    """The Shadow registry as it was in the commit that a capture ran on."""

    shown = subprocess.run(
        ["git", "show", f"{sha}:{REGISTRY}"], cwd=ROOT, capture_output=True, check=False
    )
    if shown.returncode:
        subprocess.run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=ROOT, check=True)
        return {}  # That commit is older than the registry.
    return json.loads(shown.stdout)


def funding_reader(contract: Mapping[str, Any]) -> Callable[[str, int, int], list[FundingPoint]]:
    protocol = _load(contract["funding"]["source"])
    client = PionexPublicClient(requests_per_second=3)

    def read(symbol: str, start_ms: int, end_ms: int) -> list[FundingPoint]:
        bounds = {
            name: datetime.fromtimestamp(value / 1000, UTC).isoformat()
            for name, value in (("start_utc", start_ms), ("end_exclusive_utc", end_ms))
        }
        source = {**protocol["source"], "symbol": symbol, **bounds}
        history = collect_bounded_funding_history({**protocol, "source": source}, client)
        return [FundingPoint(symbol, p.funding_time_ms, p.funding_rate)
                for p in history.observations]

    return read


def evaluate(
    api: Api, contract: Mapping[str, Any], strategies: Sequence[ShadowStrategy],
    history: Callable[[str], Mapping[str, Any]],
    read_funding: Callable[[str, int, int], Sequence[FundingPoint]], now: datetime,
) -> dict[str, Any]:
    source = contract["source"]
    runs = list_runs(api, contract, now)
    if not strategies:
        checked = runs[-source["captures_checked_without_a_strategy"]:]
        captures, rejected = read_captures(api, checked)
        return {
            "status": "NO_REGISTERED_STRATEGY",
            "archives_checked": len(checked),
            "archives_rejected": rejected,
            "continuity": inspect_shadow_batch_continuity(
                [c.report for c in captures], allowed_events=("schedule", "workflow_dispatch")),
            "strategies": [],
        }
    entries = [strategy.registration for strategy in strategies]
    wanted = [
        run for run in runs
        if any(entry in history(run["head_sha"]).get("strategies", []) for entry in entries)
    ]
    captures, rejected = read_captures(api, wanted[: source["maximum_captures_per_run"]])
    return {
        "status": "EVALUATED",
        "archives_checked": len(captures) + len(rejected),
        "archives_rejected": rejected,
        "strategies": [
            evaluate_shadow(
                strategy=strategy,
                captures=eligible_captures(strategy, captures, history),
                contract=contract,
                risk=risk_from_config(_load(contract["risk_config"])),
                read_funding=read_funding,
            )
            for strategy in strategies
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    contract = _load(CONTRACT)
    require_authority(contract, os.environ)
    report = evaluate(
        github, contract, load_shadow_strategies(_load(REGISTRY), ROOT), registry_at,
        funding_reader(contract), datetime.now(UTC),
    )
    report["run"] = {"main_sha": os.environ["GITHUB_SHA"], "run_id": os.environ["GITHUB_RUN_ID"]}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    shown = {
        **report,
        "strategies": [
            {key: item[key] for key in ("strategy_id", "version", "state", "reasons", "window",
                                        "decisions", "missing_hours", "report_id")}
            for item in report["strategies"]
        ],
    }
    print(json.dumps(shown, indent=2, sort_keys=True))
    passed = any(item["state"] == PASSED for item in report["strategies"])
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as result:
        result.write(f"passed={str(passed).lower()}\n")


if __name__ == "__main__":
    main()
