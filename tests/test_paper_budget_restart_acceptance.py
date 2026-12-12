"""Offline PAPER-only contracts: funding admission and durable settlement replay."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import test_live_paper_v0_1 as market
import test_prepaid_live_coordinator_v0_1 as prepaid
from test_shared_paper_writer_restart import configured

from crypto_autopilot.paper.cloud_budget_v0_1 import BudgetBlocked, CloudBudgetPolicy
from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state
from crypto_autopilot.paper.cloud_r2_store_v0_1 import BudgetedR2Store
from crypto_autopilot.paper.prepaid_live_coordinator_v0_2 import run_prepaid_live_coordinator
from crypto_autopilot.paper.run_coordinator_v0_3 import (
    LivePaperRunCoordinatorPolicy,
    coordinate_live_paper_run_step,
)
from crypto_autopilot.paper.run_store_v0_1 import LocalPaperRunStore


class PaperBudgetRestartAcceptanceTests(unittest.TestCase):
    def setUp(self):
        for target in ("socket.getaddrinfo", "socket.socket.connect", "socket.socket.connect_ex"):
            self.enterContext(patch(target, side_effect=AssertionError("unexpected network access")))

    def test_unfunded_coordinator_stops_before_transport_even_if_invoked_again(self):
        policy = CloudBudgetPolicy()
        module = "crypto_autopilot.paper.prepaid_live_coordinator_v0_2"
        cases = (
            ("unknown inventory", {"reservation_coverage_complete": False},
             "BLOCKED_BUDGET_EVIDENCE_INCOMPLETE"),
            ("unknown usage", {"class_a_month": -1}, "BLOCKED_BUDGET_USAGE_UNKNOWN"),
            ("stale measurement", {"measured_through_ms": -(policy.max_evidence_age_ms + 1)},
             "BLOCKED_BUDGET_EVIDENCE_STALE"),
            ("insufficient storage headroom",
             {"storage_bytes": policy.r2_hard_stop_bytes - policy.r2_new_bytes_per_run},
             "BLOCKED_BUDGET_STORAGE_HARD_STOP"),
        )
        for label, overrides, reason in cases:
            with self.subTest(case=label), configured(prepaid.SharedLiveCoordinatorTests()) as fixture:
                args = fixture.args()
                updates = dict(overrides)
                if label == "stale measurement":
                    updates["measured_through_ms"] += fixture.f.now
                args["r2_snapshot"] = replace(args["r2_snapshot"], **updates)
                with (
                    patch.object(BudgetedR2Store, "from_credentials") as r2,
                    patch(module + ".CloudPaperPionexPublicClient") as provider,
                ):
                    for _ in range(2):
                        with self.assertRaisesRegex(BudgetBlocked, f"^{reason}$"):
                            run_prepaid_live_coordinator(**args)
                    r2.assert_not_called()
                    provider.assert_not_called()
                fixture.opener.open.assert_not_called()
                self.assertEqual(fixture.statements, [])
                self.assertEqual(fixture.f.sdk.calls, [])
                self.assertEqual(fixture.f.meter.report()["query_attempts_charged"], 0)

    def test_one_ten_thousand_dollar_paper_account_settles_once_after_reopen(self):
        run_name = "funded-paper-restart-fixture"
        initial = initialize_cloud_paper_state()
        checkpoint = initial["checkpoint_report"]
        self.assertEqual(checkpoint["next_account_input"]["initial_equity_usd"], 10_000.0)
        self.assertEqual(checkpoint["account_snapshot"]["equity_usd"], 10_000.0)
        self.assertEqual(checkpoint["next_account_input"]["records"], [])

        symbol = "BTC_USDT_PERP"
        spec = {
            "candidate": market.candidate(
                symbol=symbol, family="TREND_FOLLOWING", equity_usd=10_000.0, as_of_ms=4_000,
            ),
            "target_price": 105.0,
        }
        entry = replace(market.frame(
            symbol=symbol, tick=5_000, open_=100.0, high=101.0, low=99.5,
            close=100.5, mark=100.5,
        ), available_notional_usd=100_000.0)
        exit_frame = replace(market.frame(
            symbol=symbol, tick=6_000, open_=100.5, high=106.0, low=100.0,
            close=105.0, mark=105.0,
        ), available_notional_usd=100_000.0)
        policy = LivePaperRunCoordinatorPolicy(compact_tick_reference=True)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            first = coordinate_live_paper_run_step(
                run_name=run_name, tick_time_ms=5_000, candidate_specs=(spec,),
                feed=market.SequenceFeed({(symbol, 5_000): entry}), store=LocalPaperRunStore(root),
                initial_state=initial, policy=policy,
            )
            self.assertEqual(first["state"], "LIVE_PAPER_RUN_STEP_COMMITTED")

            reopened = LocalPaperRunStore(root)
            step = reopened.get_json("live-run-step", first["step_id"])
            self.assertIsNotNone(step)
            entry_state = reopened.get_json("live-state", step["next_state_id"])
            self.assertIsNotNone(entry_state["active_session"])
            self.assertEqual(
                entry_state["checkpoint_report"]["account_snapshot"]["open_position_count"], 1,
            )
            second = coordinate_live_paper_run_step(
                run_name=run_name, tick_time_ms=6_000, candidate_specs=(),
                feed=market.SequenceFeed({(symbol, 6_000): exit_frame}), store=reopened,
                previous_step=step, policy=policy,
            )
            self.assertEqual(second["state"], "LIVE_PAPER_RUN_STEP_COMMITTED")
            self.assertEqual(second["run_id"], first["run_id"])
            second_step = second["run_step"]
            self.assertEqual(second_step["previous_state_id"], step["next_state_id"])

            reopened_again = LocalPaperRunStore(root)
            settled = reopened_again.get_json("live-state", second_step["next_state_id"])
            account = settled["checkpoint_report"]
            self.assertIsNone(settled["active_session"])
            self.assertEqual(account["next_account_input"]["initial_equity_usd"], 10_000.0)
            self.assertEqual(len(account["next_account_input"]["records"]), 1)
            self.assertEqual(account["account_snapshot"]["open_position_count"], 0)
            self.assertEqual(account["account_snapshot"]["closed_position_count"], 1)
            self.assertGreater(account["account_snapshot"]["equity_usd"], 10_000.0)

            before = {file.relative_to(root): file.read_bytes() for file in root.rglob("*.json")}
            denied_feed = market.SequenceFeed({})
            replay = coordinate_live_paper_run_step(
                run_name=run_name, tick_time_ms=6_000, candidate_specs=(),
                feed=denied_feed, store=reopened_again,
                previous_step=reopened_again.get_json("live-run-step", first["step_id"]),
                policy=policy,
            )
            self.assertEqual(replay["state"], "COMMITTED_STEP_REPLAYED")
            self.assertEqual(replay["run_id"], second["run_id"])
            self.assertEqual(replay["request_id"], second["request_id"])
            self.assertEqual(replay["step_id"], second["step_id"])
            self.assertEqual(replay["provider_requests_performed"], 0)
            self.assertEqual(replay["persistent_objects_created"], 0)
            self.assertEqual(denied_feed.calls, [])
            after = {file.relative_to(root): file.read_bytes() for file in root.rglob("*.json")}
            self.assertEqual(after, before)
