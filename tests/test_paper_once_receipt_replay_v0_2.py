"""Reconstruct the two cash-only steps offline and replay through a write trap."""

import json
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

RECEIPT = Path(__file__).resolve().parents[1] / "research/receipts/2026-12-15-github-paper-once-v0-2-completion.json"


class ReadOnlyStore(LocalPaperRunStore):
    def put_json(self, *args, **kwargs):
        raise AssertionError("write during replay")

    put_json_if_absent = put_json


class CashReplay(unittest.TestCase):
    def test_replay_both_observed_step_ids_with_store_reopened(self):
        receipt = json.loads(RECEIPT.read_text())
        self.assertEqual([row["sequence"] for row in receipt["rounds"]], [1, 2])
        feed = Mock(spec_set=[])
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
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
                prior = store.get_json("live-run-step", row["step_id"])
                self.assertEqual(prior, created["run_step"])
                requests.append((args, prior))
            for args, expected in reversed(requests):
                replay = coordinate_live_paper_run_step(store=ReadOnlyStore(root), **args)
                self.assertEqual(replay["state"], "COMMITTED_STEP_REPLAYED")
                self.assertEqual(replay["run_step"], expected)
                self.assertEqual(replay["storage_receipts"], [])
                self.assertEqual(replay["persistent_objects_created"], 0)
                self.assertEqual(replay["provider_requests_performed"], 0)
            self.assertEqual(feed.mock_calls, [])
            print("PAPER_OFFLINE_REPLAY matched_steps=2 replay_writes=0 replay_requests=0")
