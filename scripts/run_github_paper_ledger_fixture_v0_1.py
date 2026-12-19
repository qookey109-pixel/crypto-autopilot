"""GitHub-only Paper ledger preparation; no remote push or market access."""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from crypto_autopilot.paper.cloud_candidate_adapter_v0_1 import validate_strategy_registry
from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state
from crypto_autopilot.paper.run_claim_v0_1 import LivePaperRunClaimPolicy
from crypto_autopilot.paper.run_coordinator_v0_1 import (
    LivePaperRunCoordinatorPolicy,
    coordinate_live_paper_run_step,
)
from crypto_autopilot.paper.run_recovery_v0_1 import reconcile_live_paper_run
from crypto_autopilot.paper.run_store_v0_1 import LocalPaperRunStore

ROOT = Path(__file__).resolve().parents[1]
BRANCH = "paper-ledger-fixture-v0-1"
RUN_NAME = "github-paper-ledger-fixture-v0-1"
SLOT_MS = 900_000
MAX_STEPS = 96


class NoMarketFeed:
    def fetch_frame(self, *args, **kwargs):
        raise ValueError("Fixture cannot fetch market data")


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True,
        text=True, timeout=20,
    ).stdout.strip()


def audit(store, head):
    report = reconcile_live_paper_run(run_id=head["run_id"], store=store)
    if (report["state"] != "RUN_CONSISTENT"
            or report["terminal_step_id"] != head["step_id"]
            or report["step_count"] != head["sequence"]):
        raise ValueError("Ledger lineage requires review")
    step = store.get_json("live-run-step", head["step_id"])
    if (step is None or step["tick_time_ms"] != head["slot_ms"]
            or step["run_name"] != RUN_NAME or step["sequence"] != head["sequence"]):
        raise ValueError("Ledger head does not match its verified step")
    state = step["tick_report"]["next_state"]
    account = state["checkpoint_report"]["account_snapshot"]
    if (state["active_session"] is not None or account["equity_usd"] != 10_000
            or account["open_position_count"] or account["closed_position_count"]):
        raise ValueError("Fixture must remain cash-only")
    return step


def _read_checkout(checkout: Path, slot_ms: int) -> tuple[Path, LocalPaperRunStore, dict | None]:
    root = checkout.resolve()
    if (git(root, "rev-parse", "--show-toplevel") != str(root)
            or git(root, "branch", "--show-current") != BRANCH
            or git(root, "status", "--porcelain", "--untracked-files=all")):
        raise ValueError("Expected clean dedicated fixture checkout")
    if type(slot_ms) is not int or slot_ms < 0 or slot_ms % SLOT_MS:
        raise ValueError("Expected aligned slot")
    if {p.name for p in root.iterdir()} - {".git", "README.md", "ledger"}:
        raise ValueError("Unexpected fixture checkout contents")
    registry = json.loads((ROOT / "config/cloud_paper_strategy_registry_v0_1.json").read_text())
    if validate_strategy_registry(registry) or registry["model_quality"] != "REJECT":
        raise ValueError("Registry change requires new review")

    ledger = root / "ledger"
    if ledger.is_symlink() or any(p.is_symlink() for p in ledger.rglob("*")):
        raise ValueError("Symlink in ledger")
    head_path = ledger / "head.json"
    store = LocalPaperRunStore(ledger / "objects")
    previous = None
    if head_path.exists():
        head = json.loads(head_path.read_text())
        if (set(head) != {"run_id", "step_id", "sequence", "slot_ms"}
                or type(head["sequence"]) is not int or not 1 <= head["sequence"] <= MAX_STEPS
                or type(head["slot_ms"]) is not int or head["slot_ms"] % SLOT_MS):
            raise ValueError("Invalid ledger head")
        previous = audit(store, head)
    elif ledger.exists():
        raise ValueError("Missing head on existing ledger; no automatic reset")
    return root, store, previous


def _replay_result(root: Path, step: dict) -> dict:
    return {"status": "FIXTURE_REPLAY_NO_CHANGE", "sequence": step["sequence"],
            "commit": git(root, "rev-parse", "HEAD"), "provider_calls": 0}


def verify_replay(checkout: Path, slot_ms: int) -> dict:
    """Read the requested slot without any path to genesis or the coordinator."""
    root, _, step = _read_checkout(checkout, slot_ms)
    if step is None or step["tick_time_ms"] != slot_ms:
        raise ValueError("Expected an existing fixture slot for readback")
    return _replay_result(root, step)


def advance(
    checkout: Path, slot_ms: int, *, expected_previous: tuple[int, int] | None = None,
) -> dict:
    """Optionally pin the required (sequence, slot_ms) before any write."""
    root, store, previous = _read_checkout(checkout, slot_ms)
    if expected_previous is not None and (
        previous is None or (previous["sequence"], previous["tick_time_ms"]) != expected_previous
    ):
        raise ValueError("Unexpected fixture predecessor")
    if previous is not None:
        if slot_ms == previous["tick_time_ms"]:
            return _replay_result(root, previous)
        if slot_ms < previous["tick_time_ms"] or previous["sequence"] >= MAX_STEPS:
            raise ValueError("Stale slot or fixture limit")

    report = coordinate_live_paper_run_step(
        run_name=RUN_NAME, tick_time_ms=slot_ms, candidate_specs=(),
        feed=NoMarketFeed(), store=store,
        initial_state=initialize_cloud_paper_state() if previous is None else None,
        previous_step=previous,
        policy=LivePaperRunCoordinatorPolicy(run_slot_claim_required=True),
        claim_policy=LivePaperRunClaimPolicy(),
    )
    if (report["state"] != "LIVE_PAPER_RUN_STEP_COMMITTED"
            or report["provider_requests_performed"] != 0):
        raise ValueError("Unexpected coordinator result")
    head = {"run_id": report["run_id"], "step_id": report["step_id"],
            "sequence": report["sequence"], "slot_ms": slot_ms}
    audit(store, head)
    (root / "ledger/head.json").write_text(json.dumps(head, sort_keys=True) + "\n")
    git(root, "add", "--", "ledger")
    git(root, "commit", "-m", "Record isolated Paper fixture slot " + str(slot_ms))
    return {"status": "FIXTURE_COMMITTED_LOCALLY", "sequence": head["sequence"],
            "commit": git(root, "rev-parse", "HEAD"), "provider_calls": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--slot-ms", type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(advance(args.checkout, args.slot_ms), sort_keys=True))


if __name__ == "__main__":
    main()
