"""Assemble against an exact synthetic ref and the real coordinator, never Cloudflare."""
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

REPO = "qookey109-pixel/crypto-autopilot"
BRANCH = "refs/heads/isolated/paper-hosted-composition-20261210"
LEDGER = "refs/heads/isolated/paper-hosted-composition-ledger-20261210"
SEED = "1e424474d41234712ed3e4950b8772650002dfa9"
ZERO = {"d1": 0, "writes": 0, "market": 0}


def git(*args):
    return subprocess.check_output(["git", "-C", ".ledger", *args], text=True, timeout=45).strip()


def receipt(run, parent, slot, tick):
    return {"kind": "synthetic-paper-predebit-v1", "account": "fixture-account",
            "database": "fixture-data", "slot": slot, "tick": tick,
            "run": run, "attempt": "1", "parent": parent, "d1": 20,
            "market": 2, "state": "PENDING"}


def snapshot(path, result):
    with sqlite3.connect(Path(path)/"paper.sqlite") as db:
        row = db.execute("select body from paper_objects_v1 where kind='live-state' and object_id=?",
                         (result["state_id"],)).fetchone()
        counts = dict(db.execute("select kind,count(*) from paper_objects_v1 group by kind"))
    return json.loads(row[0])["checkpoint_report"], counts


def call(path, run, slot, tick, seq, *, remote=None, ack="", parent="", attempt="1"):
    head, filename = ("", "") if remote is None else remote
    output = subprocess.check_output(
        [sys.executable, "hosted_entry.py", path, filename, ack, head, parent, run,
         attempt, slot, str(tick), str(seq)], text=True, timeout=35)
    return json.loads(output)


def reject(result, status):
    assert result == {"status": status, "events": ZERO}, result


def advance(run, parent, slot, tick):
    assert git("rev-parse", "HEAD") == parent
    assert git("ls-remote", "origin", LEDGER).split() == [parent, LEDGER]
    p = Path(".ledger/receipt.json")
    p.write_text(json.dumps(receipt(run, parent, slot, tick), sort_keys=True) + "\n")
    git("add", "--", "receipt.json")
    git("commit", "-m", "Store isolated PAPER synthetic debit " + slot)
    ack = git("rev-parse", "HEAD")
    git("push", "origin", "HEAD:" + LEDGER)
    assert git("ls-remote", "origin", LEDGER).split() == [ack, LEDGER]
    git("fetch", "--no-tags", "origin", LEDGER)
    head = git("rev-parse", "FETCH_HEAD")
    assert head == ack and git("rev-parse", head + "^") == parent
    remote = Path(os.environ["RUNNER_TEMP"])/("canonical-" + slot + ".json")
    remote.write_text(git("show", head + ":receipt.json") + "\n")
    return ack, (head, str(remote))


def run_suite():
    run = os.environ["GITHUB_RUN_ID"]
    assert re.fullmatch(r"[0-9]+", run)
    assert os.environ["GITHUB_RUN_ATTEMPT"] == "1"
    assert os.environ["GITHUB_REPOSITORY"] == REPO and os.environ["GITHUB_REF"] == BRANCH
    assert git("rev-parse","HEAD") == SEED
    git("config","user.name","github-actions[bot]")
    git("config","user.email","41898282+github-actions[bot]@users.noreply.github.com")
    with TemporaryDirectory() as path:
        reject(call(path, run, "start", 5000, 0), "BUDGET_BLOCKED")
        assert not list(Path(path).iterdir())
        first_ack, first_remote = advance(run, SEED, "start", 5000)
        reject(call(path, run, "start", 5000, 0, remote=first_remote, parent=SEED), "HOLD_PENDING")
        reject(call(path, run, "start", 5000, 0, remote=first_remote, ack=first_ack,
                    parent=SEED, attempt="2"), "RECEIPT_MISMATCH")
        reject(call(path, run, "start", 5000, 0, remote=first_remote, ack=first_ack,
                    parent=first_ack), "RECEIPT_MISMATCH")
        reject(call(path, run, "next", 6000, 1, remote=first_remote, ack=first_ack,
                    parent=SEED), "RECEIPT_MISMATCH")
        assert not list(Path(path).iterdir())
        first = call(path, run, "start", 5000, 0, remote=first_remote, ack=first_ack, parent=SEED)
        a, initial_counts = snapshot(path, first)
        assert first["status"] == "LIVE_PAPER_RUN_STEP_COMMITTED" and first["sequence"] == 1
        assert first["events"]["market"] == 2 and 0 < first["events"]["d1"] <= 20
        assert a["next_account_input"]["initial_equity_usd"] == 10000.
        assert a["account_snapshot"]["open_position_count"] == 1 and initial_counts["live-run"] == 1

        second_ack, second_remote = advance(run, first_ack, "next", 6000)
        reject(call(path, run, "start", 5000, 0, remote=second_remote, ack=first_ack,
                    parent=SEED), "RECEIPT_MISMATCH")
        second = call(path, run, "next", 6000, 1, remote=second_remote, ack=second_ack, parent=first_ack)
        b, final_counts = snapshot(path, second)
        assert second["status"] == "LIVE_PAPER_RUN_STEP_COMMITTED" and second["sequence"] == 2
        assert first["run_id"] == second["run_id"] and second["previous_step_id"] == first["step_id"]
        assert second["events"]["market"] == 2 and 0 < second["events"]["d1"] <= 20
        assert b["next_account_input"]["initial_equity_usd"] == 10000.
        assert len(b["next_account_input"]["records"]) == 1
        assert b["account_snapshot"]["open_position_count"] == 0
        assert b["account_snapshot"]["closed_position_count"] == 1
        assert final_counts["live-run"] == 1 and final_counts["live-run-result"] == 2
        reject(call(path, run, "next", 6000, 1, remote=second_remote, ack=second_ack,
                    parent=first_ack), "DUPLICATE_SLOT")

        third_ack, third_remote = advance(run, second_ack, "lost", 7000)
        reject(call(path, run, "lost", 7000, 2, remote=third_remote, parent=second_ack),
               "HOLD_PENDING")
        assert snapshot(path, second) == (b, final_counts)
        assert git("rev-list","--count",SEED + ".." + third_ack) == "3"
        assert git("ls-remote", "origin", LEDGER).split() == [third_ack, LEDGER]
        print(json.dumps({"fixture_only":True, "durable_predebits":3, "confirmed_steps":2,
            "virtual_accounts":1, "initial_usd":10000, "settlements":1,
            "denied_paths":8, "denied_d1_calls":0, "denied_market_calls":0,
            "lost_ack":"HOLD_PENDING", "refunds":0, "cloudflare_calls":0,
            "pionex_calls":0}, sort_keys=True))


if __name__ == "__main__":
    run_suite()
