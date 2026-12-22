from __future__ import annotations

import ast
import unittest
from pathlib import Path

from crypto_autopilot.paper.lifecycle_v0_1 import (
    PaperLifecyclePlan,
    PaperLifecyclePolicy,
    PaperLiquidityBar,
)
from crypto_autopilot.research import stress_comparison_v0_1 as stress
from crypto_autopilot.risk import PositionSizingPolicy, plan_position_size

FREE = PaperLifecyclePolicy(taker_fee_bps=0, entry_slippage_bps=0, exit_slippage_bps=0)
QUIET = (100, 101, 99, 100)


def bars(*prices, notional=1_000_000.0):
    return tuple(PaperLiquidityBar(i, *(float(p) for p in row), notional)
                 for i, row in enumerate(prices, start=1))


def compare(rows, *, policy=FREE, multiple=5.0, liquidity=0.5, outage=(3, 4)):
    plan = PaperLifecyclePlan("synthetic", "synthetic", "TEST_USDT_PERP", "LONG", 0,
                              1_000.0, 95.0, 110.0)
    result = stress.compare_stress(
        plan, rows, policy=policy, equity_usd=10_000.0,
        settings=stress.StressSettings(
            slippage_multiple=multiple, liquidity_fraction=liquidity,
            outage_start_ms=outage[0], outage_end_ms=outage[1]))
    return result, {row["scenario"]: row for row in result["scenarios"]}


class StressComparisonTests(unittest.TestCase):
    def test_hand_calculated_slippage_on_a_winning_trade(self) -> None:
        policy = PaperLifecyclePolicy(taker_fee_bps=0, entry_slippage_bps=10,
                                      exit_slippage_bps=10)
        result, rows = compare(bars(QUIET, QUIET, QUIET, (105, 112, 104, 111)), policy=policy)
        self.assertEqual([row["scenario"] for row in result["scenarios"]], [
            "BASELINE", "HIGHER_SLIPPAGE", "LOWER_LIQUIDITY", "MARKET_DATA_OUTAGE"])
        self.assertAlmostEqual(rows["BASELINE"]["net_pnl_usd"],
                               (109.89 - 100.1) * 1_000 / 100.1, places=5)
        self.assertAlmostEqual(rows["HIGHER_SLIPPAGE"]["net_pnl_usd"],
                               (109.45 - 100.5) * 1_000 / 100.5, places=5)
        self.assertEqual({row["reason"] for row in result["scenarios"]}, {"TARGET"})
        self.assertEqual((result["rejected"], result["failed"]), (0, 0))

    def test_outage_turns_a_stop_into_a_larger_gap_loss(self) -> None:
        _, rows = compare(bars(QUIET, QUIET, (99, 99, 94, 94), (92, 93, 91, 92)))
        base, outage = rows["BASELINE"], rows["MARKET_DATA_OUTAGE"]
        self.assertEqual((base["reason"], outage["reason"]), ("STOP", "STOP_GAP"))
        self.assertAlmostEqual(base["net_pnl_usd"], -50.0)
        self.assertAlmostEqual(outage["net_pnl_usd"], -80.0)
        self.assertAlmostEqual(base["max_drawdown_pct"], 0.5)
        self.assertAlmostEqual(outage["max_drawdown_pct"], 0.8)
        self.assertAlmostEqual(outage["net_return_pct"], -0.8)

    def test_stop_crossed_unseen_is_unknown_even_if_the_target_follows(self) -> None:
        result, rows = compare(
            bars(QUIET, QUIET, (99, 99, 94, 96), (100, 112, 99, 111)))
        self.assertAlmostEqual(rows["BASELINE"]["net_pnl_usd"], -50.0)
        outage = rows["MARKET_DATA_OUTAGE"]
        self.assertEqual((outage["status"], outage["failure"]), ("UNKNOWN", stress.UNSEEN_STOP))
        self.assertIsNone(outage["net_pnl_usd"])
        self.assertIsNone(outage["max_drawdown_pct"])
        self.assertEqual((result["rejected"], result["failed"]), (0, 1))

    def test_missing_entry_data_rejects_the_trade(self) -> None:
        result, rows = compare(bars(QUIET, QUIET, (105, 112, 104, 111)), outage=(1, 2))
        outage = rows["MARKET_DATA_OUTAGE"]
        self.assertEqual((outage["status"], outage["reason"]), ("REJECTED", stress.NO_ENTRY_DATA))
        self.assertEqual((outage["net_pnl_usd"], outage["fill_fraction"]), (0.0, 0.0))
        self.assertEqual(result["rejected"], 1)

    def test_thin_liquidity_keeps_the_partial_fill(self) -> None:
        # Five percent of 2,000 is 100 per bar, for at most three bars.
        _, rows = compare(bars(QUIET, QUIET, QUIET, QUIET, (105, 112, 104, 111)),
                          liquidity=0.002, outage=(4, 5))
        thin = rows["LOWER_LIQUIDITY"]
        self.assertEqual((rows["BASELINE"]["fill_fraction"], thin["fill_fraction"]), (1.0, 0.3))
        self.assertAlmostEqual(thin["net_pnl_usd"], 30.0)
        self.assertAlmostEqual(rows["BASELINE"]["net_pnl_usd"], 100.0)
        _, rows = compare(bars(QUIET, QUIET, QUIET, QUIET, notional=0.0), outage=(4, 5))
        self.assertEqual(rows["BASELINE"]["reason"], "entry_window_expired")
        self.assertEqual(rows["BASELINE"]["status"], "REJECTED")

    def test_open_trade_closes_at_the_last_bar(self) -> None:
        _, rows = compare(bars(QUIET, QUIET, QUIET, (100, 104, 99, 103)))
        self.assertEqual(rows["BASELINE"]["reason"], "END_OF_DATA")
        self.assertAlmostEqual(rows["BASELINE"]["net_pnl_usd"], 30.0)

    def test_settings_must_be_worse_than_the_baseline(self) -> None:
        good = {"slippage_multiple": 2.0, "liquidity_fraction": 0.5,
                "outage_start_ms": 1, "outage_end_ms": 2}
        for change in ({"slippage_multiple": 1.0}, {"slippage_multiple": float("nan")},
                       {"slippage_multiple": True}, {"liquidity_fraction": 1.0},
                       {"liquidity_fraction": 0.0}, {"outage_end_ms": 1},
                       {"outage_start_ms": 1.0}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                stress.StressSettings(**{**good, **change})
        with self.assertRaisesRegex(ValueError, "hides no bar"):
            compare(bars(QUIET, QUIET), outage=(50, 60))


class SyntheticRiskTests(unittest.TestCase):
    def test_sizing_contract_inside_at_and_beyond_its_limits(self) -> None:
        policy = PositionSizingPolicy()

        def size(stop, **changes):
            return plan_position_size(**{
                "direction": "LONG", "equity_usd": 10_000.0, "entry_price": 300.0,
                "stop_price": stop, "policy": policy, **changes})

        self.assertAlmostEqual(size(285.0).approved_notional_usd, 2_000.0)
        self.assertAlmostEqual(size(299.0).approved_notional_usd, 30_000.0)
        beyond = size(299.7)
        self.assertEqual((beyond.approved_notional_usd, beyond.clipped_by),
                         (30_000.0, ("max_leverage",)))
        self.assertEqual(size(285.0, realized_daily_r=-2.99).status, "SIZING_READY")
        for changes, reason in (
            ({"realized_daily_r": -3.0}, "daily_loss_gate"),
            ({"new_positions_today": 3}, "daily_position_count_gate"),
            ({"equity_usd": float("nan")}, "non_finite_risk_input"),
            ({"stop_price": 300.0}, "invalid_long_stop"),
        ):
            with self.subTest(reason=reason):
                rejected = size(285.0, **changes)
                self.assertEqual((rejected.status, rejected.reason), ("NO_TRADE", reason))
                self.assertEqual(rejected.approved_notional_usd, 0.0)

    def test_module_only_reuses_the_fill_simulation(self) -> None:
        tree = ast.parse(Path(stress.__file__).read_text(encoding="utf-8"))
        imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import)
                    for alias in node.names}
        imported |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        self.assertEqual(imported, {"__future__", "math", "collections.abc", "dataclasses",
                                    "crypto_autopilot.paper.lifecycle_v0_1"})


if __name__ == "__main__":
    unittest.main()
