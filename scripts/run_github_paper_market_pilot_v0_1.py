"""Two bounded public-market observations and cash-only ledger heartbeats."""
from __future__ import annotations

import argparse
import json
import math
import os
import time
from pathlib import Path

from run_github_paper_remote_pilot_v0_1 import REMOTE, REPO, SHA, git

from crypto_autopilot.paper.cloud_candidate_adapter_v0_1 import validate_strategy_registry
from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state
from crypto_autopilot.paper.cloud_pionex_client_v0_1 import CloudPaperPionexPublicClient
from crypto_autopilot.paper.run_claim_v0_1 import LivePaperRunClaimPolicy
from crypto_autopilot.paper.run_coordinator_v0_1 import (
    LivePaperRunCoordinatorPolicy,
    coordinate_live_paper_run_step,
)
from crypto_autopilot.paper.run_recovery_v0_1 import reconcile_live_paper_run
from crypto_autopilot.paper.run_store_v0_1 import LocalPaperRunStore
from crypto_autopilot.research.paper_pilot_status import WINDOWS, WINDOW_MS

ROOT = Path(__file__).resolve().parents[1]
BRANCH = "paper-market-pilot-v0-1"
REF = "refs/heads/" + BRANCH
SLOTS = tuple(WINDOWS.values())
SYMBOL = "BTC_USDT_PERP"
LATE_MS = WINDOW_MS
AGE_MS = 60_000
MAX_BYTES = 1_048_576


class DeniedFeed:
    def fetch_frame(self, *args, **kwargs):
        raise ValueError("Empty registry; execution feed denied")


def clock_ms():
    return time.time_ns() // 1_000_000


def require_window(slot, now):
    if slot not in SLOTS or not slot <= now < slot + LATE_MS:
        raise ValueError("Outside authorized windows")


def registry_gate():
    registry = json.loads((ROOT / "config/cloud_paper_strategy_registry_v0_1.json").read_text())
    if validate_strategy_registry(registry) or registry["model_quality"] != "REJECT":
        raise ValueError("Registry change requires review")


def remote_head(root, remote):
    result = git(root, "ls-remote", "--exit-code", remote, REF, check=False)
    if result.returncode == 2 and not result.stdout:
        return None
    fields = result.stdout.strip().split()
    if (result.returncode or len(fields) != 2 or fields[1] != REF
            or not SHA.fullmatch(fields[0])):
        raise ValueError("Remote ref not verified")
    return fields[0]


def load(path):
    row = json.loads(path.read_text())
    if not isinstance(row, dict):
        raise ValueError("Invalid evidence")
    return row


def write_new(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as file:
        json.dump(row, file, sort_keys=True, allow_nan=False)
        file.write("\n")


def _check_market_time(value, now):
    if type(value) is not int or not 0 <= now - value <= AGE_MS:
        raise ValueError("Market timestamp stale or future")


def _check_spread(bid, ask):
    if bid > ask:
        raise ValueError("Crossed market")


def check_observation(row, slot):
    if (row.get("provider") != "PIONEX_PUBLIC" or row.get("symbol") != SYMBOL
            or row.get("provider_calls") != 2 or row.get("slot_ms") != slot):
        raise ValueError("Market observation scope mismatch")
    now = row["captured_at_ms"]
    if type(now) is not int:
        raise ValueError("Market time invalid")
    require_window(slot, now)
    for field in ("book_time_ms", "trade_time_ms"):
        _check_market_time(row[field], now)
    for field in ("bid", "ask", "trade_price"):
        value = row[field]
        if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
            raise ValueError("Market price invalid")
    _check_spread(row["bid"], row["ask"])


def capture_market(slot, clock, before_send):
    book = None

    def check_send():
        before_send()
        # Pacing and the remote claim lookup can age an initially usable book.
        if book is not None:
            now = clock()
            require_window(slot, now)
            _check_market_time(book.update_time_ms, now)

    client = CloudPaperPionexPublicClient(before_send=check_send)
    book = client.get_order_book(SYMBOL, limit=20)
    if book.symbol != SYMBOL or not book.bids or not book.asks:
        raise ValueError("Market data missing or mismatched")
    if any(not math.isfinite(p) or not math.isfinite(q) or p <= 0 or q <= 0
           for p, q in (*book.bids, *book.asks)):
        raise ValueError("Invalid order book")
    bid = max(p for p, _ in book.bids)
    ask = min(p for p, _ in book.asks)
    _check_spread(bid, ask)
    _check_market_time(book.update_time_ms, clock())
    trades = client.get_recent_trades(SYMBOL, limit=100)
    if not trades or any(t.symbol != SYMBOL for t in trades):
        raise ValueError("Market data missing or mismatched")
    latest = max(trades, key=lambda item: item.time_ms)
    row = {
        "provider": "PIONEX_PUBLIC", "symbol": SYMBOL, "slot_ms": slot,
        "captured_at_ms": clock(), "book_time_ms": book.update_time_ms,
        "trade_time_ms": latest.time_ms, "bid": bid, "ask": ask, "trade_price": latest.price,
        "provider_calls": 2,
    }
    check_observation(row, slot)
    return row


def bounded(root):
    entries = git(root, "ls-files", "-z").stdout.split("\0")
    total = 0
    for name in filter(None, entries):
        path = root / name
        if (name != "README.md" and not name.startswith(("ledger/", "claims/", "observations/"))):
            raise ValueError("Unexpected pilot file")
        if path.is_symlink() or not path.is_file():
            raise ValueError("Invalid pilot file")
        total += path.stat().st_size
    if total > MAX_BYTES:
        raise ValueError("Pilot byte cap")


def _slot_owner(value):
    # GitHub run IDs have one canonical decimal spelling in persisted evidence.
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal() or value.startswith("0"):
        raise ValueError("Invalid slot owner identity")
    return value


def audit(root):
    bounded(root)
    for folder in ("ledger", "claims", "observations"):
        p = root / folder
        if p.is_symlink() or any(x.is_symlink() for x in p.rglob("*")):
            raise ValueError("Unexpected symlink")
    head = load(root / "ledger/head.json")
    seq = head["sequence"]
    if type(seq) is not int or seq not in (1, 2) or head["slot_ms"] != SLOTS[seq - 1]:
        raise ValueError("Unexpected pilot lineage")
    expected = {str(slot) + ".json" for slot in SLOTS[:seq]}
    if any({p.name for p in (root / d).iterdir()} != expected for d in ("claims", "observations")):
        raise ValueError("Incomplete or unexpected claim/observation; no retry")
    store = LocalPaperRunStore((root / "ledger/objects").resolve())
    report = reconcile_live_paper_run(run_id=head["run_id"], store=store)
    if (report["state"] != "RUN_CONSISTENT" or report["step_count"] != seq
            or report["terminal_step_id"] != head["step_id"]):
        raise ValueError("Account audit mismatch")
    step_id = head["step_id"]
    latest = None
    owners = set()
    for slot in reversed(SLOTS[:seq]):
        step = store.get_json("live-run-step", step_id)
        obs = load(root / "observations" / (str(slot) + ".json"))
        claim = load(root / "claims" / (str(slot) + ".json"))
        owner = _slot_owner(claim["job_run_id"])
        if owner in owners:
            raise ValueError("Duplicate slot owner")
        owners.add(owner)
        check_observation(obs, slot)
        if (step is None or step["run_name"] != BRANCH or step["candidate_specs"]
                or obs["step_id"] != step_id or obs["run_id"] != head["run_id"]
                or claim["slot_ms"] != slot or obs["job_run_id"] != claim["job_run_id"]
                or step["tick_time_ms"] != obs["captured_at_ms"]
                or obs["decision"] != "NO_TRADE_NO_ELIGIBLE_STRATEGY"):
            raise ValueError("Market evidence not bound to ledger")
        state = step["tick_report"]["next_state"]
        account = state["checkpoint_report"]["account_snapshot"]
        if (state["active_session"] is not None or account["equity_usd"] != 10000
                or account["cash_usd"] != 10000 or account["open_position_count"]
                or account["closed_position_count"] or step["tick_report"]["provider_requests_performed"]):
            raise ValueError("Cash-only account invariant failed")
        latest = latest or step
        step_id = step["previous_step_id"]
    return head, latest


def _publish(root, remote, expected, *, check_reservation):
    if remote_head(root, remote) != expected:
        raise ValueError("Competing writer")
    bounded(root)
    commit = git(root, "rev-parse", "HEAD").stdout.strip()
    if check_reservation is not None:
        check_reservation()
    git(root, "push", remote, "HEAD:" + REF)
    if remote_head(root, remote) != commit:
        raise ValueError("Push readback mismatch; no retry")
    return commit


def push(root, remote, expected):
    """Publish a prepared commit without reserving a new market slot."""
    return _publish(root, remote, expected, check_reservation=None)


def clone(remote, work, expected):
    git(work.parent, "clone", "--single-branch", "--branch", BRANCH, remote, str(work))
    if git(work, "rev-parse", "HEAD").stdout.strip() != expected:
        raise ValueError("Remote parent drift")


def run_slot(remote, work, slot, run_id, clock=clock_ms, capture=capture_market):
    require_window(slot, clock())
    registry_gate()
    owner = _slot_owner(str(run_id) if type(run_id) is int else run_id)
    if work.exists():
        raise ValueError("Invalid workspace or run identity")
    before = remote_head(work.parent, remote)
    previous = None
    if before is None:
        if slot != SLOTS[0]:
            raise ValueError("First slot missing; no backfill")
        git(work.parent, "init", "--initial-branch=" + BRANCH, str(work))
        (work / "README.md").write_text("Public market observation and virtual cash-only pilot.\n")
    else:
        clone(remote, work, before)
        head, previous = audit(work)
        if head["slot_ms"] == slot:
            return {"status": "REPLAY_NO_CHANGE", "commit": before, "slot_ms": slot,
                    "provider_calls": 0, "remote_writes": 0}
        if slot != SLOTS[1] or head["slot_ms"] != SLOTS[0]:
            raise ValueError("Unexpected previous slot")
        prior = load(work / "claims" / (str(SLOTS[0]) + ".json"))
        if prior["job_run_id"] == owner:
            raise ValueError("Duplicate slot owner")
    git(work, "config", "user.name", "GitHub Paper pilot")
    git(work, "config", "user.email", "github-paper-pilot@users.noreply.github.com")
    claim = {"slot_ms": slot, "job_run_id": owner}
    write_new(work / "claims" / (str(slot) + ".json"), claim)
    git(work, "add", "--", ".")
    git(work, "commit", "-m", "Reserve bounded public observation slot")
    claim_commit = _publish(
        work, remote, before, check_reservation=lambda: require_window(slot, clock()),
    )
    attempts = 0

    def before_send():
        nonlocal attempts
        require_window(slot, clock())
        if attempts >= 2 or remote_head(work, remote) != claim_commit:
            raise ValueError("Market request budget or claim rejected")
        # Checking ownership involves a remote round trip that can cross the deadline.
        require_window(slot, clock())
        attempts += 1

    obs = capture(slot, clock, before_send)
    check_observation(obs, slot)
    if attempts != 2:
        raise ValueError("Unexpected request count")
    store = LocalPaperRunStore((work / "ledger/objects").resolve())
    report = coordinate_live_paper_run_step(
        run_name=BRANCH, tick_time_ms=obs["captured_at_ms"], candidate_specs=(),
        feed=DeniedFeed(), store=store,
        initial_state=initialize_cloud_paper_state() if previous is None else None,
        previous_step=previous,
        policy=LivePaperRunCoordinatorPolicy(run_slot_claim_required=True),
        claim_policy=LivePaperRunClaimPolicy(),
    )
    if report["state"] != "LIVE_PAPER_RUN_STEP_COMMITTED" or report["provider_requests_performed"] != 0:
        raise ValueError("Unexpected paper result")
    head = {"run_id": report["run_id"], "step_id": report["step_id"],
            "sequence": report["sequence"], "slot_ms": slot}
    obs.update({"run_id": head["run_id"], "step_id": head["step_id"],
                "job_run_id": owner, "decision": "NO_TRADE_NO_ELIGIBLE_STRATEGY"})
    write_new(work / "observations" / (str(slot) + ".json"), obs)
    (work / "ledger/head.json").write_text(json.dumps(head, sort_keys=True) + "\n")
    git(work, "add", "--", "ledger", "observations")
    git(work, "commit", "-m", "Commit audited observation and Paper heartbeat")
    audit(work)
    commit = push(work, remote, claim_commit)
    return {"status": "NO_TRADE_NO_ELIGIBLE_STRATEGY", "commit": commit,
            "slot_ms": slot, "sequence": head["sequence"], "cash_usd": 10000,
            "provider_calls": attempts, "remote_writes": 2}


def readback(remote, work, expected, slot):
    if work.exists() or not SHA.fullmatch(expected) or remote_head(work.parent, remote) != expected:
        raise ValueError("Readback parent mismatch")
    clone(remote, work, expected)
    head, _ = audit(work)
    if (head["slot_ms"] != slot or git(work, "status", "--porcelain").stdout
            or remote_head(work, remote) != expected):
        raise ValueError("Readback mismatch")
    return {"status": "REMOTE_ACCOUNT_VERIFIED", "commit": expected,
            "slot_ms": slot, "sequence": head["sequence"], "cash_usd": 10000,
            "provider_calls": 0, "remote_writes": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--expected")
    parser.add_argument("--slot", type=int)
    args = parser.parse_args()
    if (os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("GITHUB_REPOSITORY") != REPO
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") != "schedule"
            or os.environ.get("GITHUB_RUN_ATTEMPT") != "1"):
        raise ValueError("Scheduled main first attempt only")
    slot = WINDOWS.get(os.environ.get("PILOT_CRON", ""))
    if slot is None:
        raise ValueError("Unknown schedule, no access")
    if args.expected is not None or args.slot is not None:
        if not args.expected or args.slot != slot:
            raise ValueError("Missing or mismatched readback target")
        work = args.work.resolve()
        result = readback(REMOTE, work, args.expected, slot)
        claim = load(work / "claims" / (str(slot) + ".json"))
        if (claim["job_run_id"] != os.environ["GITHUB_RUN_ID"]
                or result["status"] != "REMOTE_ACCOUNT_VERIFIED"
                or result["cash_usd"] != 10000 or result["sequence"] != SLOTS.index(slot) + 1):
            raise ValueError("Readback not bound to this scheduled attempt")
    else:
        if not slot <= clock_ms() < slot + LATE_MS:
            print("::error::MISSED_SLOT_NO_ACCESS")
            raise ValueError("MISSED_SLOT_NO_ACCESS")
        result = run_slot(REMOTE, args.work.resolve(), slot, os.environ["GITHUB_RUN_ID"])
        if result["status"] != "NO_TRADE_NO_ELIGIBLE_STRATEGY":
            raise ValueError("Existing slot is not a fresh observation")
    print(json.dumps(result, sort_keys=True))
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        if args.expected:
            output.write(f"verified_cash={result['cash_usd']}\n")
        output.write("commit=" + result["commit"] + "\n")
        output.write("slot=" + str(result["slot_ms"]) + "\n")


if __name__ == "__main__":
    main()
