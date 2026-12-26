#!/usr/bin/env python3
"""Add the closed days to the simulated book of each qualified many-coin strategy.

Without a registered strategy it reads and writes nothing. A day is stored once. The branch
only gains files.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from run_account_shadow_validation_v0_1 import registered_ms
from run_github_paper_remote_pilot_v0_1 import check_paper_push
from run_research_traders_v0_1 import REMOTE, REPO, git, remote_head, require, write

from crypto_autopilot.exchanges.pionex_public import PionexPublicClient
from crypto_autopilot.paper import account_books_v0_1 as books
from crypto_autopilot.paper.account_risk_v0_1 import AccountRiskPolicy, load_account_risk_policy
from crypto_autopilot.research import account_shadow_v0_1 as shadow

ROOT = Path(__file__).resolve().parents[1]
README = ("Simulated books of strategies that trade many coins. Append-only. "
          "No real funds or orders.\n")
DAY_FILE = re.compile(r"[a-z0-9-]+-[0-9a-f]{12}/\d{4}-\d{2}-\d{2}\.json")
READ_DELAY_MS = 3_600_000
ALLOWED = {"virtual_books_authorized", "public_pionex_read_authorized"}


def step(
    work: Path, config: Mapping[str, Any], entry: Mapping[str, Any], plan: Mapping[str, Any],
    *, start_ms: int, now_ms: int, client: object, policy: AccountRiskPolicy,
    contract: Mapping[str, Any], provenance: Mapping[str, str],
    replays: Mapping[str, shadow.Loader] = shadow.REPLAYS,
) -> dict[str, Any]:
    """Store every closed day that this book does not have yet."""

    folder = work / books.book_name(entry)
    days = books.read_days(folder, start_ms)
    end = (now_ms - READ_DELAY_MS) // books.DAY_MS * books.DAY_MS
    missing = (end - start_ms) // books.DAY_MS - len(days)
    added: list[str] = []
    if missing > 0 and not (days and days[-1]["state"] == books.STOPPED):
        first = max(start_ms, books.quarter_start(start_ms + len(days) * books.DAY_MS))
        replay = replays[entry["strategy_id"]](
            client, shadow.plan_for_window(plan, first, end, contract))
        for _ in range(missing):
            row = books.next_day(replay, days, start_ms=start_ms,
                                 capital=float(config["virtual_equity_usd"]), policy=policy)
            row |= {"strategy_id": entry["strategy_id"], "name": entry["name"],
                    "recorded_at_ms": now_ms, "run": dict(provenance)}
            name = books.day_name(row["closes_at_ms"] - books.DAY_MS)
            write(folder / f"{name}.json", row, indent=1, sort_keys=True)
            days.append(row)
            added.append(name)
            if row["state"] == books.STOPPED:
                break
    return {"book": folder.name, "days": len(days), "added": added,
            "state": days[-1]["state"] if days else "WAITING",
            "equity_usd": days[-1]["equity_usd"] if days else config["virtual_equity_usd"]}


def run(
    config: Mapping[str, Any], entries: list[tuple[Mapping[str, Any], dict[str, Any]]],
    remote: str, work: Path, *, now_ms: int, client: object, policy: AccountRiskPolicy,
    contract: Mapping[str, Any], provenance: Mapping[str, str],
    started: Callable[[Mapping[str, Any]], int],
    replays: Mapping[str, shadow.Loader] = shadow.REPLAYS,
) -> list[dict[str, Any]]:
    """Step every book. A fault in one keeps its last complete day and never stops the others."""

    ref = "refs/heads/" + config["branch"]
    parent = remote_head(remote, ref)
    if parent is None:
        git(ROOT, "init", "--initial-branch=" + config["branch"], str(work))
        (work / "README.md").write_text(README, encoding="utf-8")
    else:
        git(ROOT, "clone", "--depth", "1", "--single-branch", "--branch", config["branch"],
            remote, str(work))
        require(git(work, "rev-parse", "HEAD").stdout.strip() == parent, "Branch moved")
    git(work, "config", "user.name", "Paper account books")
    git(work, "config", "user.email", "paper-account-books@users.noreply.github.com")
    results = []
    for entry, plan in entries:
        try:
            start, _ = shadow.window(started(entry), contract)
            results.append(step(
                work, config, entry, plan, start_ms=start, now_ms=now_ms, client=client,
                policy=policy, contract=contract, provenance=provenance, replays=replays))
        except Exception as error:  # The run log is public, so only fixed codes are repeated.
            code = str(error) if re.fullmatch(r"[A-Z_]+", str(error)) else type(error).__name__
            results.append({"book": books.book_name(entry), "state": "FAILED", "reason": code,
                            "added": []})
    if any(item["added"] for item in results):
        git(work, "add", "--", ".")
        git(work, "commit", "-m", "Record closed days of the simulated books")
        rows = git(work, "diff-tree", "--root", "-r", "--no-commit-id", "--name-status",
                   "--no-renames", "HEAD").stdout.splitlines()
        require(all(row.startswith("A\t") and (row[2:] == "README.md" or DAY_FILE.fullmatch(row[2:]))
                    for row in rows), "The books are append-only")
        size = sum(path.stat().st_size for path in work.glob("*/*.json"))
        require(size <= config["limits"]["maximum_branch_bytes"], "Size cap of the books reached")
        commit = git(work, "rev-parse", "HEAD").stdout.strip()
        require(remote_head(remote, ref) == parent, "Competing writer of the books")
        pushed = git(work, "push", "--porcelain", remote, "HEAD:" + ref)
        check_paper_push(pushed.stdout, ref=ref, creating=parent is None)
        require(remote_head(remote, ref) == commit, "Unconfirmed write of the books")
    return results


def main() -> None:
    def load(path: str) -> dict[str, Any]:
        return json.loads((ROOT / path).read_text(encoding="utf-8"))

    config = load(books.CONFIG)
    require(all(value is (name in ALLOWED) for name, value in config["authority"].items()),
            "The scope of the books changed")
    fixed = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": REPO, "GITHUB_REF": "refs/heads/main"}
    require(all(os.environ.get(key) == value for key, value in fixed.items()),
            "Only main can record")
    entries = books.load_books(config, ROOT)
    if not entries:
        print(json.dumps({"status": "NO_REGISTERED_STRATEGY", "provider_requests": 0}))
        return
    with tempfile.TemporaryDirectory() as folder:
        results = run(
            config, entries, REMOTE, Path(folder) / "books", now_ms=time.time_ns() // 1_000_000,
            client=PionexPublicClient(timeout_seconds=30, requests_per_second=3),
            policy=load_account_risk_policy(ROOT), contract=load(shadow.CONTRACT),
            provenance={"main_sha": os.environ["GITHUB_SHA"],
                        "github_run_id": os.environ["GITHUB_RUN_ID"]},
            started=lambda entry: registered_ms(dict(entry), registry=books.CONFIG))
    print(json.dumps({"status": "RECORDED", "books": results}, indent=1))
    for item in results:
        if item["state"] in {"FAILED", books.STOPPED}:
            print(f"::warning::Book {item['book']}: {item.get('reason', item['state'])}")


if __name__ == "__main__":
    main()
