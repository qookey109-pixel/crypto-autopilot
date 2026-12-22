"""Web view of the recurring Paper account, built from disposable ledgers."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import test_github_paper_continuous_v0_1 as cycles
import test_paper_account_state_v0_1 as accounts

import build_paper_account_projection as projection  # scripts/ is on the path through cycles
from crypto_autopilot.paper.account_v0_1 import PaperMark, materialize_paper_account

NUMBERS = ("account", "performance", "positions", "trades", "equity", "decisions", "latestMarkets",
           "marketHistory", "marketContext")


class LedgerProjectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ledger = cycles.ContinuousPaperTests()
        self.ledger.setUp()
        self.addCleanup(self.ledger.doCleanups)

    def checkout(self, commit: str) -> Path:
        work = self.ledger.work()
        cycles.paper.clone(self.ledger.remote, work, commit)
        return work

    def run_main(self, checkout: Path) -> tuple[dict, str]:
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "paper-account.json"
            log = io.StringIO()
            with (patch.object(sys, "argv", ["build", "--checkout", str(checkout),
                                             "--output", str(output)]),
                  contextlib.redirect_stdout(log)):
                projection.main()
            return json.loads(output.read_text(encoding="utf-8")), log.getvalue()

    def test_account_without_trades_has_no_invented_performance(self) -> None:
        self.ledger.cycle(cycles.START)
        later = cycles.START + 2 * cycles.HOUR_MS
        commit = self.ledger.cycle(later)["commit"]
        view, _ = self.run_main(self.checkout(commit))

        self.assertEqual((view["status"], view["authority"]), ("READY", False))
        self.assertEqual(view["source"]["commit"], commit)
        self.assertEqual(view["account"]["equityUsd"], 10_000)
        performance = view["performance"]
        self.assertFalse(performance["hasTraded"])
        for ratio in ("winRatePct", "profitFactor", "maxDrawdownPct"):
            self.assertIsNone(performance[ratio])
        decisions = view["decisions"]
        self.assertEqual((decisions["total"], decisions["byState"]), (2, {"NO_TRADE": 2}))
        self.assertEqual([row["decidedAtMs"] for row in decisions["recent"]],
                         [later, cycles.START])
        self.assertIn("NO_ELIGIBLE_STRATEGY", decisions["recent"][0]["reasonCodes"])
        self.assertIsNone(decisions["recent"][0]["regime"])
        self.assertEqual([row["symbol"] for row in view["latestMarkets"]], [cycles.SYMBOL])
        self.assertEqual(view["latestMarkets"][0]["opportunityStatus"],
                         "NOT_EVALUATED_REGIME_UNAVAILABLE")
        history, = view["marketHistory"]
        self.assertEqual((history["symbol"], len(history["points"])), (cycles.SYMBOL, 2))
        self.assertEqual(history["points"][-1]["close"], view["latestMarkets"][0]["close"])
        self.assertIsNone(view["marketContext"])

    def test_daily_market_days_join_across_decisions(self) -> None:
        def report(*days: tuple[str, float]) -> dict:
            return {"market": {"daily_context": {"attribution": "source", "days": [
                {"day": day, "btc_close": btc, "eth_close": 1.0, "total3_value": 2.0,
                 "btc_dominance_pct": 50.0} for day, btc in days]}}}

        context = projection.project_market_context([
            report(("2026-12-01", 10.0), ("2026-12-02", 11.0)), {"market": {}},
            report(("2026-12-02", 12.0), ("2026-12-03", 13.0))])
        self.assertEqual([(row["day"], row["btcClose"]) for row in context["days"]],
                         [("2026-12-01", 10.0), ("2026-12-02", 12.0), ("2026-12-03", 13.0)])
        self.assertEqual(context["attribution"], "source")
        self.assertIsNone(projection.project_market_context([{"market": {}}]))

    def test_market_outage_stays_visible(self) -> None:
        class Down(cycles.Market):
            def list_perpetual_tickers(self):
                raise cycles.CloudPaperTransportBlocked("PIONEX_REQUEST_FAILED")

        commit = self.ledger.cycle(cycles.START, Down(cycles.START))["commit"]
        view, _ = self.run_main(self.checkout(commit))
        decision = view["decisions"]["recent"][0]
        self.assertEqual((decision["state"], decision["marketFailure"]),
                         ("REVIEW_REQUIRED", "PIONEX_REQUEST_FAILED"))
        self.assertEqual(view["latestMarkets"], [])

    def test_changed_or_missing_evidence_hides_every_number(self) -> None:
        self.ledger.cycle(cycles.START)
        commit = self.ledger.cycle(cycles.START + 2 * cycles.HOUR_MS)["commit"]

        edited = self.checkout(commit)
        report = next((edited / "ledger/cloud-report").glob("*.json"))
        report.write_text(report.read_text().replace('"equity_usd":10000.0', '"equity_usd":99999.0'))
        removed = self.checkout(commit)
        min((removed / "ledger/cloud-result").glob("*.json")).unlink()
        empty = self.checkout(commit)
        for path in (empty / "ledger").rglob("*.json"):
            path.unlink()

        for checkout in (edited, removed, empty):
            view, log = self.run_main(checkout)
            self.assertEqual(view["status"], "UNVERIFIED")
            self.assertFalse(any(view[key] for key in NUMBERS))
            self.assertIn("::warning::", log)


class TradeProjectionTests(unittest.TestCase):
    """Trades come from the real lifecycle engine, stored as JSON like the ledger does."""

    def setUp(self) -> None:
        bar = accounts.bar
        win = accounts.lifecycle_record(symbol="BTC_USDT_PERP", bars=(
            bar(2_000), bar(3_000, high=106.0, low=100.0, close=105.5)))
        loss = accounts.lifecycle_record(symbol="SOL_USDT_PERP", bars=(
            bar(2_000), bar(4_000, high=100.5, low=98.0, close=98.5)))
        held = accounts.lifecycle_record(symbol="ETH_USDT_PERP", bars=(bar(2_000),))
        records = [win, loss, held]
        self.account = json.loads(json.dumps(asdict(materialize_paper_account(
            initial_equity_usd=100.0, records=records,
            marks=(PaperMark(symbol="ETH_USDT_PERP", time_ms=5_000, price=101.0),)))))
        self.results = projection.lifecycle_results(json.loads(json.dumps(records)))

    def test_trades_and_positions_match_the_account(self) -> None:
        trades = projection.project_trades(self.results)
        self.assertEqual([row["symbol"] for row in trades], ["SOL_USDT_PERP", "BTC_USDT_PERP"])
        self.assertEqual([row["exitReason"] for row in trades], ["STOP", "TARGET"])
        self.assertLess(trades[0]["netPnlUsd"], 0)
        self.assertGreater(trades[0]["feesUsd"], 0)

        position, = projection.project_positions(self.account, self.results)
        self.assertEqual((position["symbol"], position["enteredAtMs"], position["markPrice"]),
                         ("ETH_USDT_PERP", 2_000, 101.0))
        self.assertGreater(position["unrealizedPnlUsd"], 0)

        equity = [104.0, 98.8, self.account["equity_usd"]]
        performance = projection.project_performance(self.account, trades, equity)
        self.assertTrue(performance["hasTraded"])
        self.assertEqual((performance["closedTradeCount"], performance["winCount"]), (2, 1))
        self.assertEqual(performance["winRatePct"], 50)
        self.assertAlmostEqual(performance["maxDrawdownPct"], 5)
        self.assertAlmostEqual(performance["profitFactor"],
                               trades[1]["netPnlUsd"] / -trades[0]["netPnlUsd"], places=5)
        self.assertAlmostEqual(performance["totalPnlUsd"], self.account["equity_usd"] - 100)

    def test_trades_that_do_not_add_up_are_rejected(self) -> None:
        trades = projection.project_trades(self.results)
        with self.assertRaisesRegex(ValueError, "PAPER_TRADES_DO_NOT_MATCH_ACCOUNT"):
            projection.project_performance(self.account, trades[:1], [100.0])


if __name__ == "__main__":
    unittest.main()
