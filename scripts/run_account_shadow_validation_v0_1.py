#!/usr/bin/env python3
"""Judge registered many-coin strategies as one account after their Shadow window.

Public Pionex data are read only for a strategy whose window is over. Without a registered
strategy it reads nothing.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from crypto_autopilot.exchanges.pionex_public import PionexPublicClient
from crypto_autopilot.research import account_shadow_v0_1 as account

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = {"execution_authorized", "public_pionex_read_authorized", "automatic_start_authorized",
           "strategy_registration_authorized"}


def _load(path: str) -> dict[str, Any]:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _git(root: Path, *arguments: str) -> str:
    return subprocess.run(["git", *arguments], cwd=root, check=True, capture_output=True,
                          text=True).stdout


def registered_ms(
    entry: dict[str, Any], root: Path = ROOT, registry: str = account.REGISTRY
) -> int:
    """When main first held this exact entry, without a break until now."""

    found = None
    log = _git(root, "log", "--first-parent", "--format=%H %cI", "--", registry)
    for line in log.splitlines():
        sha, moment = line.split()
        shown = json.loads(_git(root, "show", f"{sha}:{registry}"))
        if entry not in shown["strategies"]:
            break
        found = int(datetime.fromisoformat(moment).timestamp() * 1000)
    if found is None:
        raise RuntimeError("the registration is not on main")
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    contract = _load(account.CONTRACT)
    if any(value is not (name in ALLOWED) for name, value in contract["authority"].items()):
        raise RuntimeError("the contract does not grant exactly this run")
    if os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise RuntimeError("only hosted main may run")
    strategies = account.load_registered(_load(account.REGISTRY), ROOT)
    client = PionexPublicClient(timeout_seconds=30, requests_per_second=3)
    reports = [
        account.evaluate(entry, plan, registered_ms(dict(entry)),
                         now_ms=time.time_ns() // 1_000_000, contract=contract, client=client)
        for entry, plan in strategies
    ]
    report = {"status": "EVALUATED" if reports else "NO_REGISTERED_STRATEGY",
              "run": {"main_sha": os.environ["GITHUB_SHA"], "run_id": os.environ["GITHUB_RUN_ID"]},
              "strategies": reports}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    passed = any(item["state"] == account.PASSED for item in reports)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as result:
        result.write(f"passed={str(passed).lower()}\n")


if __name__ == "__main__":
    main()
