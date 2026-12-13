"""Synthetic funding and ledger checks. No provider or account input."""
from dataclasses import replace
import hashlib
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from crypto_autopilot.backtest import FundingPoint, run_long_backtest
from crypto_autopilot.strategy_research_loop import (
    build_candidate_registry,
    paper_ledger_from_backtest_result,
)
from scripts import run_synthetic_paper_batch as runner


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


class SyntheticFundingTests(unittest.TestCase):
    def test_incomplete_or_changed_calendar_stops_before_engine(self):
        points = runner._funding_fixture()
        self.assertEqual(len(points), 319)
        self.assertEqual(points[2].rate, 0)
        for label, broken in (
            ("missing zero", points[:2] + points[3:]),
            ("duplicate", points[:1] + points[:-1]),
            ("shift", (replace(points[0], time_ms=points[0].time_ms + 1), *points[1:])),
            ("symbol", (replace(points[0], symbol="OTHER"), *points[1:])),
            ("rate", (replace(points[0], rate=0.0), *points[1:])),
            ("empty", ()),
        ):
            with (
                self.subTest(label=label),
                patch.object(runner, "_funding_fixture", return_value=broken),
                patch.object(runner, "run_long_backtest") as engine,
            ):
                with self.assertRaisesRegex(ValueError, "funding inventory"):
                    runner.batch(funding_stress=True)
                engine.assert_not_called()

    def test_funding_cli_and_ledger_reconciliation(self):
        command = [sys.executable, "scripts/run_synthetic_paper_batch.py", "--funding-stress"]
        result = subprocess.run(command, cwd=runner.CONFIG.parents[1], timeout=60,
                                capture_output=True, text=True, check=True)
        report = json.loads(result.stdout)
        self.assertEqual(report["source"], "SYNTHETIC_FIXTURE")
        self.assertIs(report["eligible_for_promotion"], False)
        # Build the calendar from elapsed hours, independently of the runner.
        calendar = [(runner.SYMBOL, hour * 3_600_000, {4: 0.0003, 8: -0.0002, 0: 0.0}[hour % 12])
                    for hour in range(4, 1280, 4)]
        manifest = {"scenario": "synthetic-funding-v0.1", "events": 319,
                    "funding_sha256": digest(calendar), "initial_equity_usd": 10000.0,
                    "taker_fee_bps": 5.0, "slippage_bps": 2.0}
        self.assertEqual(report["funding_stress"], manifest)
        registry = build_candidate_registry(json.loads(runner.CONFIG.read_text(encoding="utf-8")))
        self.assertEqual(report["registry_sha256"], registry.registry_sha256)
        grid = [c for c in registry.candidates if c.family == "trend_following" and c.horizon == "INTRADAY"]
        self.assertEqual(len(grid), 8)
        rows = {(r["case"], r["candidate_id"]): r for r in report["rows"]}
        self.assertEqual(len(rows), 24)
        self.assertEqual(len(report["rows"]), 24)
        rates_seen = set()
        for case in ("flat", "triangle", "collision"):
            bars = runner._fixture(case)
            tape = runner.TAPE_SHA256[case]
            fingerprint = digest({**manifest, "tape_sha256": tape})
            for candidate in grid:
                row = rows.pop((case, candidate.candidate_id))
                self.assertEqual(row["tape_sha256"], tape)
                self.assertEqual(row["input_sha256"], fingerprint)
                self.assertNotEqual(tape, fingerprint)
                run = run_long_backtest(
                    candles_by_symbol={runner.SYMBOL: bars},
                    plans=list(runner._fixture_plans(bars, dict(candidate.parameters))),
                    funding_points=[FundingPoint(*item) for item in reversed(calendar)],
                )
                payload = paper_ledger_from_backtest_result(
                    run, provider="synthetic_fixture", candidate_id=candidate.candidate_id,
                    registry_sha256=registry.registry_sha256, edge_input_fingerprint=fingerprint,
                )
                self.assertEqual(payload["ledger_sha256"], row["ledger_sha256"])
                self.assertEqual(len(run.trades), row["trade_count"])
                fees = slip = funding = drawdown = 0.0
                cash = peak = 10000.0
                for trade in run.trades:
                    rates = [rate for _, t, rate in calendar if trade.entry_time_ms < t <= trade.exit_time_ms]
                    rates_seen.update(rates)
                    payment = trade.notional_usd * sum(rates)
                    self.assertAlmostEqual(trade.funding_usd, payment, delta=1e-7)
                    funding += payment
                    fee = trade.quantity * (trade.entry_price + trade.exit_price) * 0.0005
                    impact = trade.quantity * (trade.raw_entry_price + trade.raw_exit_price) * 0.0002
                    fees += fee
                    slip += impact
                    cash += trade.quantity * (trade.raw_exit_price - trade.raw_entry_price) - fee - impact - payment
                    peak = max(peak, cash)
                    drawdown = max(drawdown, 1 - cash / peak)
                self.assertAlmostEqual(row["total_funding_usd"], funding, delta=1e-6)
                self.assertAlmostEqual(row["total_fees_usd"], fees, delta=1e-6)
                self.assertAlmostEqual(row["total_slippage_cost_usd"], slip, delta=1e-6)
                self.assertAlmostEqual(row["actual_maximum_drawdown_fraction"], drawdown, delta=1e-8)
                self.assertAlmostEqual(run.final_equity_usd, cash, delta=1e-5)
        self.assertEqual(rates_seen, {-0.0002, 0.0, 0.0003})
        print("SYNTHETIC_FUNDING_RECONCILED", len(calendar), "events, 24 ledgers", digest(calendar))
