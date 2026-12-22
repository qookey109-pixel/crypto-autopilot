"""Simulated positions across irregular wake-ups, through the real Paper loop."""
from __future__ import annotations

import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path

from crypto_autopilot.features.market import OrderBookSnapshot
from crypto_autopilot.models import Candle
from crypto_autopilot.paper.candle_gap_feed_v0_1 import CandleGapFeed, candle_window
from crypto_autopilot.paper.cloud_loop_v0_1 import CloudLoopReviewRequired
from crypto_autopilot.paper.cloud_loop_v0_3 import run_cloud_step
from crypto_autopilot.paper.run_store_v0_1 import LocalPaperRunStore
from crypto_autopilot.risk import plan_position_size

SYMBOL = "BTC_USDT_PERP"
STRATEGY = "synthetic-ci-only"
SLOT_MS = 900_000
ENTRY = 420_000
NEXT = ENTRY + 8 * SLOT_MS  # Two hours later: one-minute candles.
MINUTE = 60_000
REGISTRY = {
    "schema": "qookey-cloud-paper-strategy-registry-v0.1",
    "status": "SYNTHETIC_TEST_ONLY",
    "strategies": [{"strategy_id": STRATEGY}],
}
CLOSED_AUTHORITY = dict.fromkeys((
    "family_registry_mutated", "strategy_edge_claimed", "provider_requests_performed",
    "r2_accessed", "holdout_accessed", "position_sizing_authorized",
    "paper_execution_authorized", "trade_plan_authorized", "real_money_order_authorized",
    "live_trading_authorized",
), False)
SPEC = {
    "strategy_id": STRATEGY,
    "target_price": 105.0,
    "candidate": {
        "symbol": SYMBOL, "strategy_family": "TREND_FOLLOWING", "as_of_ms": ENTRY - 1000,
        "family_validation_report": {
            "schema": "qookey-strategy-family-validation-report-v0.1",
            "family": "TREND_FOLLOWING", "category": "fixture",
            "state": "FAMILY_EVIDENCE_READY_FOR_HUMAN_REVIEW",
            "reasons": ["synthetic_ci_fixture"], "coverage": {}, "policy": {}, "lineage": {},
            "authority": {**CLOSED_AUTHORITY, "research_evidence_only": True,
                          "promotion_authority": 0},
            "limitations": [],
        },
        "position_sizing_plan": asdict(plan_position_size(
            direction="LONG", equity_usd=10000.0, entry_price=100.0, stop_price=99.0)),
    },
}


class Client:
    """Flat candles at 100.5 except for the bars a test overrides by open time."""

    def __init__(self, tick: int, *, bid: float = 100.5, bars: dict | None = None,
                 missing: int | None = None) -> None:
        self.tick, self.bid, self.bars, self.missing = tick, bid, bars or {}, missing
        self.windows: list[tuple[str, int]] = []

    def get_order_book(self, symbol, *, limit):
        return OrderBookSnapshot(symbol=symbol, bids=((self.bid, 1000.0),),
                                 asks=((self.bid + 0.1, 1000.0),),
                                 update_time_ms=self.tick + 500)

    def get_klines(self, symbol, interval, *, limit, end_time_ms):
        self.windows.append((interval, limit))
        width = {"1M": MINUTE, "5M": 5 * MINUTE}[interval]
        times = (end_time_ms + 1 - (limit - i) * width for i in range(limit))
        return [Candle(t, *self.bars.get(t, (100.5, 100.6, 100.4, 100.5)), 10.0)
                for t in times if t != self.missing]


class CandleGapTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = LocalPaperRunStore(Path(folder.name).resolve())

    def step(self, client: Client, previous: str | None, specs: tuple = ()) -> dict:
        feed = CandleGapFeed(client)

        def supply(market, state):
            feed.bind(state)
            return specs

        return run_cloud_step(
            tick_ms=client.tick, previous_slot=previous, store=self.store, feed=feed,
            market_supplier=lambda: {"provider_requests_performed": 0,
                                     "position_price_evidence": feed.evidence},
            candidate_supplier=supply, strategy_registry=REGISTRY,
            before_external=lambda: None,
        )

    def enter(self) -> dict:
        report = self.step(Client(ENTRY, bid=100.0), None, (SPEC,))
        self.assertEqual(report["account"]["open_position_count"], 1)
        return report

    def after(self, **market) -> dict:
        self.enter()
        return self.step(Client(NEXT, **market), "0")

    def pnl(self, report: dict) -> float:
        self.assertEqual(report["account"]["open_position_count"], 0)
        return report["account"]["realized_closed_net_pnl_usd"]

    def test_entry_uses_the_ask_at_the_decision(self) -> None:
        row = self.enter()["market"]["position_price_evidence"][0]
        self.assertEqual((row["use"], row["ask"]), ("ENTRY_AT_CURRENT_ASK", 100.1))

    def test_target_reached_before_a_later_stop_is_a_win(self) -> None:
        report = self.after(bars={30 * MINUTE: (104, 106, 103, 105),
                                  60 * MINUTE: (99, 99, 95, 96)}, bid=96.0)
        self.assertGreater(self.pnl(report), 0)
        row = report["market"]["position_price_evidence"][0]
        self.assertEqual((row["interval"], row["candle_count"]), ("1M", 120))
        self.assertTrue(row["level_reached"])
        self.assertEqual(row["bar"]["time_ms"], 30 * MINUTE)

    def test_stop_reached_before_a_later_target_is_a_loss(self) -> None:
        report = self.after(bars={30 * MINUTE: (100, 100, 98.5, 99.5),
                                  60 * MINUTE: (104, 106, 103, 105)}, bid=105.5)
        self.assertLess(self.pnl(report), 0)

    def test_one_candle_reaching_both_levels_is_a_loss(self) -> None:
        self.assertLess(self.pnl(self.after(bars={30 * MINUTE: (100, 106, 98, 104)})), 0)

    def test_gap_through_the_stop_loses_more_than_the_stop(self) -> None:
        gap = self.pnl(self.after(bars={30 * MINUTE: (97, 98, 96, 97)}))
        self.setUp()
        touch = self.pnl(self.after(bars={30 * MINUTE: (100, 100, 98.5, 99.5)}))
        self.assertLess(gap, touch)

    def test_candle_spanning_the_entry_cannot_create_a_win(self) -> None:
        report = self.after(bars={7 * MINUTE: (104, 106, 100, 100.5)})
        self.assertEqual(report["account"]["open_position_count"], 1)
        self.assertFalse(report["market"]["position_price_evidence"][0]["level_reached"])

    def test_candle_spanning_the_entry_can_stop_the_position(self) -> None:
        self.assertLess(self.pnl(self.after(bars={7 * MINUTE: (100, 100, 98, 100)})), 0)

    def test_current_bid_decides_the_unfinished_candle(self) -> None:
        self.assertGreater(self.pnl(self.after(bid=105.2)), 0)

    def test_open_position_survives_several_gaps(self) -> None:
        self.enter()
        quiet = self.step(Client(NEXT), "0")
        self.assertEqual(quiet["account"]["open_position_count"], 1)
        late = NEXT + 58 * SLOT_MS
        client = Client(late, bars={late // (5 * MINUTE) * 5 * MINUTE - 5 * MINUTE:
                                    (104, 106, 103, 105)})
        final = self.step(client, "8")
        self.assertGreater(self.pnl(final), 0)
        self.assertEqual(client.windows, [("5M", 174)])
        self.assertEqual(final["coordinator"]["sequence"], 3)

    def test_missing_candle_stops_without_a_result(self) -> None:
        with self.assertRaisesRegex(CloudLoopReviewRequired, "CANDLES_INCOMPLETE"):
            self.after(missing=30 * MINUTE)
        self.assertIsNone(self.store.get_json("cloud-result", "8"))

    def test_stale_book_stops(self) -> None:
        self.enter()
        client = Client(NEXT)
        client.get_order_book = Client(ENTRY).get_order_book
        with self.assertRaisesRegex(CloudLoopReviewRequired, "ORDER_BOOK_STALE"):
            self.step(client, "0")

    def test_window_uses_the_finest_interval_that_covers_the_gap(self) -> None:
        self.assertEqual(candle_window(0, 500 * MINUTE), ("1M", MINUTE, 500))
        self.assertEqual(candle_window(0, 501 * MINUTE), ("5M", 5 * MINUTE, 100))
        self.assertEqual(candle_window(0, 500 * 60 * MINUTE)[0], "60M")
        with self.assertRaisesRegex(CloudLoopReviewRequired, "GAP_TOO_LONG"):
            candle_window(0, 501 * 60 * MINUTE)


if __name__ == "__main__":
    unittest.main()
