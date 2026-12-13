"""Synthetic accounting contract V0.1. No external or historical inputs."""
import hashlib
import json
import unittest
from decimal import Decimal
from pathlib import Path

from crypto_autopilot.backtest import BacktestConfig, FundingPoint, LongTradePlan, run_long_backtest
from crypto_autopilot.models import Candle
from crypto_autopilot.strategy_research_loop import (
    StrategyResearchLoopError,
    audit_paper_performance,
    build_candidate_registry,
    paper_ledger_from_backtest_result,
    paper_ledger_from_dict,
    policy_from_config,
)

POLICY = Path(__file__).resolve().parents[1] / "config/strategy_research_loop_v0_1.json"
MARKET = "SYNTHETIC_FIXTURE"
STEP = 900_000
# At entry, inside, at exit, just after exit, then a different market.
EVENTS = (
    (MARKET, STEP, 0.01),
    (MARKET, STEP + 1, 0.0003),
    (MARKET, 2 * STEP, 0.0001),
    (MARKET, 2 * STEP + 1, 0.02),
    ("OTHER", 2 * STEP, 0.03),
    (MARKET, 4 * STEP, 0.04),
    (MARKET, 5 * STEP, -0.0002),
)


def fixture(events=EVENTS):
    # This exact inventory applies only to this test. Missing is never zero.
    if sorted(events) != sorted(EVENTS):
        raise ValueError("Unexpected synthetic funding inventory")
    bars = [Candle(i * STEP, 100.0, high, low, 100.0, 100.0)
            for i, (high, low) in enumerate(((101, 99), (101, 99), (111, 99),
                                             (101, 99), (101, 99), (101, 94)))]
    plans = [LongTradePlan(str(i), MARKET, i * STEP, 95.0, 110.0) for i in (0, 3)]
    return run_long_backtest(
        candles_by_symbol={MARKET: bars}, plans=plans,
        funding_points=[FundingPoint(*item) for item in events],
        config=BacktestConfig(initial_equity_usd=10000.0, taker_fee_bps=5, slippage_bps=2),
    )


class SyntheticCostContractTests(unittest.TestCase):
    def setUp(self):
        self.policy = json.loads(POLICY.read_text(encoding="utf-8"))
        self.assertIs(self.policy["execution"]["repository_validation_and_synthetic_fixtures_authorized"], True)

    def test_synthetic_costs_and_realized_drawdown_round_trip(self):
        result = fixture()
        self.assertEqual(result, fixture(EVENTS[::-1]))
        self.assertEqual(result.rejected_plans, ())
        self.assertEqual([t.exit_reason for t in result.trades], ["target", "stop"])
        # Derive expected fills and cash independently in decimal arithmetic.
        cash = Decimal("10000")
        curve = [cash]
        entry = Decimal("100.02")
        for trade, start, raw_exit, rate in zip(
            result.trades, (1, 4), (110, 95), ("0.0004", "-0.0002"), strict=True
        ):
            self.assertEqual((trade.entry_time_ms, trade.exit_time_ms),
                             (start * STEP, (start + 1) * STEP))
            qty = cash / 100 / (entry - 95)
            exit_fill = raw_exit * Decimal("0.9998")
            fees = qty * (entry + exit_fill) / 2000
            funding = qty * entry * Decimal(rate)
            slip = qty * (100 + raw_exit) / 5000
            gross = qty * (raw_exit - 100) - slip
            net = gross - fees - funding
            for field, expected in (
                ("entry_price", entry), ("exit_price", exit_fill), ("quantity", qty),
                ("fees_usd", fees), ("funding_usd", funding), ("slippage_cost_usd", slip),
                ("gross_pnl_usd", gross), ("net_pnl_usd", net),
            ):
                self.assertAlmostEqual(getattr(trade, field), float(expected), delta=1e-7, msg=field)
            cash += net
            curve.append(cash)
        for actual, expected in zip(result.equity_curve, curve, strict=True):
            self.assertAlmostEqual(actual, float(expected), delta=1e-7)
        self.assertGreater(curve[1], curve[0])
        self.assertLess(curve[2], curve[1])
        drawdown = float((curve[1] - curve[2]) / curve[1])
        self.assertAlmostEqual(result.metrics.max_drawdown_pct, 100 * drawdown, delta=1e-7)

        payload = paper_ledger_from_backtest_result(
            result, provider="synthetic_fixture", candidate_id="accounting-control-v0.1",
            registry_sha256=build_candidate_registry(self.policy).registry_sha256,
            edge_input_fingerprint=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        )
        ledger = paper_ledger_from_dict(json.loads(json.dumps(payload, allow_nan=False)))
        audit = audit_paper_performance(ledger, policy_from_config(self.policy))
        self.assertEqual(audit["state"], "INSUFFICIENT_SAMPLE")
        self.assertEqual(audit["ledger_sha256"], payload["ledger_sha256"])
        metrics = audit["metrics"]
        self.assertAlmostEqual(metrics["final_equity_usd"], float(cash), delta=1e-7)
        self.assertAlmostEqual(metrics["actual_maximum_drawdown_fraction"], drawdown, delta=1e-9)
        for key in ("total_fees_usd", "total_funding_usd", "total_slippage_cost_usd"):
            self.assertAlmostEqual(metrics[key], getattr(result.metrics, key), delta=1e-7)

        first = payload["trades"][0]
        first["net_pnl_usd"] -= first["slippage_cost_usd"]
        with self.assertRaisesRegex(StrategyResearchLoopError, "does not reconcile"):
            paper_ledger_from_dict(payload)

    def test_fixture_rejects_missing_duplicate_or_changed_funding(self):
        for events in (EVENTS[:-1], EVENTS + EVENTS[:1], EVENTS[:-1] + ((MARKET, 5 * STEP, 0.0),)):
            with self.assertRaisesRegex(ValueError, "funding inventory"):
                fixture(events)
