"""GitHub-hosted paper CLI acceptance. No candidates, provider or durable account."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from crypto_autopilot.paper.cloud_candidate_adapter_v0_1 import validate_strategy_registry
from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state


def cli(script, *args):
    result = subprocess.run(
        [sys.executable, "scripts/" + script + ".py", *args],
        capture_output=True, text=True, check=False, timeout=45,
    )
    if result.returncode:
        raise RuntimeError((script, result.returncode, result.stdout[:1000], result.stderr[-500:]))
    return json.loads(result.stdout)


def snapshot(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def check_account(root):
    registry = json.loads(Path("config/cloud_paper_strategy_registry_v0_1.json").read_text())
    if validate_strategy_registry(registry) or registry["model_quality"] != "REJECT":
        raise ValueError("Empty registry acceptance requires a fresh review")
    genesis = initialize_cloud_paper_state()
    cash = genesis["checkpoint_report"]["next_account_input"]
    if cash != {"schema": "qookey-paper-account-state-input-v0.1",
                "initial_equity_usd": 10000.0, "records": [], "marks": []}:
        raise ValueError("Unexpected genesis")
    folder = root / "ledger"
    storage = ["--store-backend", "local", "--local-root", str(folder)]
    request = root / "request.json"

    def tick(number, **source):
        request.write_text(json.dumps({
            "schema": "qookey-live-paper-run-coordinator-input-v0.1",
            "run_name": "isolated-acceptance", "candidate_specs": [],
            "tick_time_ms": 1797033600000 + number * 900000, **source,
        }))
        row = cli("run_live_paper_coordinator_v0_1", "--input", str(request), *storage)
        state = row["run_step"]["tick_report"]["next_state"]
        if (row["sequence"] != number or row["provider_requests_performed"] != 0
                or state["active_session"] is not None
                or state["checkpoint_report"]["next_account_input"] != cash
                or row["authority"]["real_money_order_authorized"] is not False):
            raise ValueError("Unexpected paper activity")
        return row

    first = tick(1, initial_state=genesis)
    second = tick(2, previous_step_id=first["step_id"])
    for item in (first, second):
        if item["state"] != "LIVE_PAPER_RUN_STEP_COMMITTED" or item["persistent_objects_created"] < 1:
            raise ValueError("Missing commit")
    before = snapshot(folder)
    replay = tick(2, previous_step_id=first["step_id"])
    audit = cli("reconcile_live_paper_run_v0_1", "--run-id", first["run_id"], *storage)
    if (replay["state"] != "COMMITTED_STEP_REPLAYED" or replay["run_step"] != second["run_step"]
            or replay["operation_accounting"]["persistence_writes"]["attempted"] != 0
            or replay["persistent_objects_created"] != 0 or audit["state"] != "RUN_CONSISTENT"
            or not before or before != snapshot(folder)):
        raise ValueError("Replay or reconciliation mismatch")
    return {"scope": "EPHEMERAL_CASH_ONLY", "registry": registry["status"],
            "cash_usd": cash["initial_equity_usd"], "step_ids": [first["step_id"], second["step_id"]],
            "objects": len(before), "trades": 0, "provider_calls": 0, "replay_writes": 0,
            "audit": audit["state"]}


def check_demo():
    first = cli("run_paper_simulation_demo")
    metrics = first["metrics"]
    reasons = [row["exit_reason"] for row in first["trades"]]
    if (first != cli("run_paper_simulation_demo") or first["status"] != "PASS"
            or first["data_class"] != "SYNTHETIC_FIXTURE" or first["mode"] != "PAPER_ONLY"
            or metrics["trade_count"] != 3 or first["rejected_plans"]
            or reasons != ["target", "stop", "end_of_data"]
            or metrics["total_fees_usd"] <= 0 or metrics["total_slippage_cost_usd"] <= 0
            or metrics["total_funding_usd"] == 0):
        raise ValueError("Unexpected synthetic backtest")
    return first


if __name__ == "__main__":
    output = Path("acceptance-paper")
    output.mkdir()
    demo = check_demo()
    print("SYNTHETIC_ONLY", demo["metrics"], flush=True)
    (output / "synthetic.json").write_text(json.dumps(demo, indent=2))
    with TemporaryDirectory() as temp:
        account = check_account(Path(temp))
    print("PAPER_CASH", account)
    (output / "account.json").write_text(json.dumps(account, indent=2))
