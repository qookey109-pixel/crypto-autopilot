"""Reconstruct the two cash-only steps offline and replay through a write trap."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state
from crypto_autopilot.paper.run_claim_v0_1 import LivePaperRunClaimPolicy
from crypto_autopilot.paper.run_coordinator_v0_1 import (
    LivePaperRunCoordinatorPolicy,
    coordinate_live_paper_run_step,
)
from crypto_autopilot.paper.run_store_v0_1 import LocalPaperRunStore

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = ROOT / "research/receipts/2026-12-15-github-paper-once-v0-2-completion.json"

# Independent Git trees for <observation commit>:ledger in run 49439264626.
# Keep these separate from the receipt and the coordinator under test.
LEDGER_TREES = {
    "d9441987387d47bf95fe63ce2b05a7b647d8c658": "6e7c1fcad9536784a871e9f0139b7d61358e634f",
    "6dcf54a5f7f8d5faaaaf607e316a21f226820127": "19632d040e46d11a95975cae0f7468e14794b74d",
}


def ledger_tree(ledger: Path) -> str:
    """Hash the entire offline ledger through a fresh, disposable Git index."""
    with TemporaryDirectory() as git_dir:
        env = {
            "GIT_DIR": git_dir, "GIT_WORK_TREE": str(ledger), "GIT_ALLOW_PROTOCOL": "file",
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        }

        def git(*args: str) -> str:
            return subprocess.run(
                ["git", *args], cwd=ledger, env=env, capture_output=True,
                text=True, timeout=15, check=True,
            ).stdout.strip()

        git("init", "--quiet", "--object-format=sha1")
        git("add", "--force", "--all", "--", ".")
        return git("write-tree")


class ReadOnlyStore(LocalPaperRunStore):
    def put_json(self, *args, **kwargs):
        raise AssertionError("write during replay")

    put_json_if_absent = put_json


class CashReplay(unittest.TestCase):
    def test_snapshot_detects_byte_drift_and_unreferenced_objects(self) -> None:
        with TemporaryDirectory() as temp:
            ledger = Path(temp).resolve()
            head = ledger / "head.json"
            head.write_bytes(b"{}\n")
            expected = ledger_tree(ledger)
            head.write_bytes(b"{} ")
            self.assertNotEqual(ledger_tree(ledger), expected)
            head.write_bytes(b"{}\n")
            self.assertEqual(ledger_tree(ledger), expected)
            (ledger / "objects").mkdir()
            (ledger / "objects/orphan.json").write_bytes(b"{}\n")
            self.assertNotEqual(ledger_tree(ledger), expected)
            self.assertFalse((ledger / ".git").exists())

    def check_recovery(self, ledger: Path, head: dict, expected_tree: str) -> None:
        self.assertEqual(ledger_tree(ledger), expected_tree)
        result = subprocess.run(
            [sys.executable, "scripts/reconcile_live_paper_run_v0_1.py",
             "--run-id", head["run_id"], "--store-backend", "local",
             "--local-root", str(ledger / "objects")],
            cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src")},
            capture_output=True, text=True, timeout=45, check=True,
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["state"], "RUN_CONSISTENT")
        self.assertEqual(report["step_count"], head["sequence"])
        self.assertEqual(report["terminal_step_id"], head["step_id"])
        self.assertEqual(report["storage_receipts"], [])
        for key in ("provider_requests_performed", "account_state_mutations_performed",
                    "step_state_tick_rewrites_performed", "result_seal_writes_performed"):
            self.assertEqual(report[key], 0)
        self.assertEqual(ledger_tree(ledger), expected_tree)
        print(f"PAPER_OFFLINE_CHECKPOINT sequence={head['sequence']} tree={expected_tree} "
              "recovery=RUN_CONSISTENT unchanged=true")

    def test_replay_both_observed_step_ids_with_store_reopened(self) -> None:
        receipt = json.loads(RECEIPT.read_text())
        self.assertEqual([row["sequence"] for row in receipt["rounds"]], [1, 2])
        self.assertEqual([row["commit"] for row in receipt["rounds"]], list(LEDGER_TREES))
        feed = Mock(spec_set=[])
        with TemporaryDirectory() as temp:
            ledger = Path(temp).resolve() / "ledger"
            root = ledger / "objects"
            prior = None
            requests = []
            for row in receipt["rounds"]:
                args = dict(
                    run_name=receipt["branch"], tick_time_ms=row["captured_at_ms"],
                    candidate_specs=(), feed=feed, previous_step=prior,
                    initial_state=initialize_cloud_paper_state() if prior is None else None,
                    policy=LivePaperRunCoordinatorPolicy(run_slot_claim_required=True),
                    claim_policy=LivePaperRunClaimPolicy(),
                )
                store = LocalPaperRunStore(root)
                created = coordinate_live_paper_run_step(store=store, **args)
                self.assertEqual(created["state"], "LIVE_PAPER_RUN_STEP_COMMITTED")
                self.assertEqual(created["run_id"], receipt["account"])
                self.assertEqual(created["step_id"], row["step_id"])
                self.assertEqual(created["sequence"], row["sequence"])
                self.assertEqual(row["verification"], "REMOTE_ACCOUNT_VERIFIED")
                self.assertEqual((row["provider_calls"], row["remote_writes"],
                                  row["verify_provider_calls"], row["verify_remote_writes"]),
                                 (2, 2, 0, 0))
                self.assertEqual((row["decision"], row["cash_usd"], row["positions"]),
                                 ("NO_TRADE", 10000, 0))
                head = {k: created[k] for k in ("sequence", "run_id", "step_id")}
                (ledger / "head.json").write_text(json.dumps(head, sort_keys=True) + "\n")
                self.check_recovery(ledger, head, LEDGER_TREES[row["commit"]])
                prior = store.get_json("live-run-step", row["step_id"])
                self.assertEqual(prior, created["run_step"])
                requests.append((args, prior))
            final_tree = LEDGER_TREES[receipt["rounds"][-1]["commit"]]
            for args, expected in reversed(requests):
                replay = coordinate_live_paper_run_step(store=ReadOnlyStore(root), **args)
                self.assertEqual(replay["state"], "COMMITTED_STEP_REPLAYED")
                self.assertEqual(replay["run_step"], expected)
                self.assertEqual(replay["storage_receipts"], [])
                self.assertEqual(replay["persistent_objects_created"], 0)
                self.assertEqual(replay["provider_requests_performed"], 0)
                self.assertEqual(ledger_tree(ledger), final_tree)
            self.assertEqual(feed.mock_calls, [])
            print("PAPER_OFFLINE_REPLAY matched_steps=2 replay_writes=0 replay_requests=0")
