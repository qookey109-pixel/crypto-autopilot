from __future__ import annotations

import io
import json
import math
import random
import statistics
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import dynamic_grid_v0_1 as dynamic
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "dynamic-grid-v0-1"
BAR, DAY = dynamic.BAR_MS, dynamic.DAY_MS
START = shared.utc_ms("2020-08-01T00:00:00Z")
FREE, COSTS = {"fee": 0.0, "slippage": 0.0}, {"fee": 5.0, "slippage": 5.0}
SETTING = dynamic.Setting("x", 0.1, 2)


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _series(closes, symbol: str = "BTCUSDT", rate: float = 0.0) -> shared.SymbolSeries:
    """Candles that go straight from one close to the next."""

    rows, before = [], closes[0]
    for i, price in enumerate(closes):
        rows.append(Candle(
            START + i * BAR, before, max(before, price), min(before, price), price, 1.0))
        before = price
    funding = tuple(
        FundingPoint(symbol, START + i * DAY // 3 + 7, rate) for i in range(len(closes) * 3 // 96))
    return shared.SymbolSeries(symbol, tuple(rows), funding)


def _walk(days: int, swing: float, seed: int, *, pull: float = 0.0, drift: float = 0.0):
    rng, level, output = random.Random(seed), 0.0, []
    for _ in range(days * 96):
        level += rng.gauss(drift, swing) - pull * level
        output.append(100 * math.exp(level))
    return output


class GridTests(unittest.TestCase):
    def test_a_grid_sells_equal_parts_on_the_way_up_and_restarts_at_the_top(self) -> None:
        account = dynamic.Account(100.0, SETTING, FREE, 0.01)
        (grid,) = account.grids
        self.assertEqual([round(x, 2) for x in grid.lines], [82.64, 90.91, 100, 110, 121])
        self.assertAlmostEqual(grid.coins, 0.005)
        account.move(109.9)
        self.assertAlmostEqual(grid.coins, 0.005)
        account.move(110.1)
        self.assertAlmostEqual(grid.coins, 0.0025)
        account.move(125.0)  # The rest is sold at 121, where the same capital starts again.
        (again,) = account.grids
        profit = 0.0025 * (110 + 121) - 0.5
        self.assertAlmostEqual(account.wallet, profit)
        self.assertAlmostEqual(again.lines[2], 121)
        self.assertAlmostEqual(again.money, 1.0)
        self.assertAlmostEqual(again.coins, 0.5 / 121)
        self.assertAlmostEqual(account.equity(121.0), 1 + profit)
        self.assertEqual((account.finished, account.fell_out), (1, 0))

    def test_below_the_bottom_it_keeps_its_coins_and_the_profits_open_a_new_grid(self) -> None:
        account = dynamic.Account(100.0, SETTING, FREE, 0.01)
        account.move(121.01)
        profit = account.wallet
        account.move(121 / 1.21 - 0.01)  # The second grid is all in coins now.
        self.assertEqual((account.fell_out, len(account.grids), account.wallet), (1, 2, 0.0))
        old, new = account.grids
        self.assertAlmostEqual(old.cash, 0.0)
        self.assertAlmostEqual(old.coins, 0.5 / 121 + 0.25 / 110 + 0.25 / 100)
        self.assertAlmostEqual(new.money, profit)
        self.assertAlmostEqual(new.lines[2], 100.0)
        coins = old.coins
        account.move(60.0)
        self.assertEqual(old.coins, coins)  # It waits. Nothing is left to buy with.
        account.move(110.1)
        self.assertAlmostEqual(old.coins, coins * 3 / 4)

    def test_small_profits_open_no_grid(self) -> None:
        account = dynamic.Account(100.0, SETTING, FREE, 0.5)
        account.move(121.01)
        account.move(50.0)
        self.assertEqual(len(account.grids), 1)
        self.assertGreater(account.wallet, 0)

    def test_a_price_that_shakes_around_one_line_trades_once(self) -> None:
        account = dynamic.Account(100.0, SETTING, FREE, 0.01)
        for price in (110.5, 109.5, 110.5, 109.5, 110.5):
            account.move(price)
        self.assertAlmostEqual(account.traded, 0.5 + 0.0025 * 110)

    def test_every_trade_pays_costs_and_the_parts_add_up(self) -> None:
        series = _series(_walk(40, 0.004, 3), rate=1e-4)
        setting = dynamic.Setting("x", 0.01, 5)
        for account in (
            dynamic.Account(series.candles[0].open, setting, COSTS, 0.01),
            dynamic.Holding(series.candles[0].open, COSTS),
        ):
            result = dynamic.run(series, account)
            total = math.prod(1 + v for v in result.daily) - 1
            self.assertAlmostEqual(sum(result.parts.values()), total)
            self.assertAlmostEqual(result.parts["fees"], -result.turnover * 5e-4)
            self.assertLess(result.parts["funding"], 0)
            self.assertAlmostEqual(account.coins(), 0.0)
            self.assertEqual(len(result.daily), 40)

    def test_holding_earns_the_price_change(self) -> None:
        series = _series([100.0] * 96 + [150.0] * 96)
        result = dynamic.run(series, dynamic.Holding(100.0, FREE))
        self.assertAlmostEqual(result.daily[0], 0.0)
        self.assertAlmostEqual(result.daily[1], 0.5)
        self.assertAlmostEqual(result.average_exposure, 1.0)

    def test_funding_is_paid_with_own_money_only(self) -> None:
        # A price that rises tenfold and falls back again, while longs pay much funding.
        up = [100 * 10 ** (i / (300 * 96)) for i in range(300 * 96)]
        series, rate = _series(up + up[::-1], rate=4e-4), 4e-4
        holding = dynamic.run(series, dynamic.Holding(100.0, FREE))
        total = math.prod(1 + v for v in holding.daily)
        self.assertAlmostEqual(total, (1 - rate) ** (600 * 3 - 1), delta=0.002)
        for lines in (5, 10):
            account = dynamic.Account(100.0, dynamic.Setting("x", 0.02, lines), COSTS, 0.01)
            pay, lowest = account.pay, []
            account.pay = lambda *a: (pay(*a), lowest.append(account.wallet))
            result = dynamic.run(series, account)
            self.assertGreaterEqual(min(lowest), 0.0)
            self.assertAlmostEqual(
                sum(result.parts.values()), math.prod(1 + v for v in result.daily) - 1)
        for account in (
            dynamic.Holding(100.0, COSTS), dynamic.Account(100.0, SETTING, COSTS, 0.01)
        ):
            coins = account.coins()
            account.pay(0.01, 100.0)
            self.assertAlmostEqual(account.coins(), coins * (1 - 0.01 / 0.999))
        account = dynamic.Holding(100.0, FREE)
        account.pay(-0.01, 100.0)
        self.assertAlmostEqual(account.coins(), 0.0101)

    def test_a_grid_earns_nothing_on_average_when_the_price_has_no_direction(self) -> None:
        swing, setting = 0.004, dynamic.Setting("x", 0.01, 5)
        gains = []
        for seed in range(150):
            # The mean of the price itself does not move.
            series = _series(_walk(10, swing, seed, drift=-swing**2 / 2))
            start = series.candles[0].open
            daily = dynamic.run(series, dynamic.Account(start, setting, FREE, 0.01)).daily
            gains.append(math.prod(1 + v for v in daily) - 1)
        error = statistics.stdev(gains) / math.sqrt(len(gains))
        self.assertLess(abs(statistics.fmean(gains)), 3 * error)


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.path = cls.script.PLANS[NAME][0]
        cls.plan = cls.script.load_plan(cls.path)
        cls.policy = _load(cls.plan["decision"]["edge_policy"])
        cls.days = (shared.utc_ms("2025-08-01T00:00:00Z") - START) // DAY

    def _evaluate(self, **walk) -> dict:
        series = [
            _series(_walk(self.days, 0.003, seed, **walk), symbol)
            for seed, symbol in enumerate(self.plan["data"]["symbols"])
        ]
        return dynamic.evaluate(
            series=series, proposal=self.plan, registry_config={}, edge_policy=self.policy,
            strategy_config={},
        )

    def test_a_price_that_always_returns_passes(self) -> None:
        report = self._evaluate(pull=0.002)
        result = report["result"]
        self.assertEqual(report["outcome"], "PLAN_FOR_ALL_COINS", result["checks"])
        self.assertEqual(report["schema"], "qookey-dynamic-grid-report-v0.1")
        self.assertAlmostEqual(result["alpha_used"], 0.05 / 15)
        self.assertEqual(len(result["year_return_pct"]), 5)
        self.assertEqual((len(report["settings"]), len(result["grids"])), (4, 8))
        self.assertFalse(any(report["authority"].values()))
        self.assertFalse(report["relabeled_as_pionex"])

    def test_a_rising_market_is_worth_more_to_a_holder(self) -> None:
        result = self._evaluate(drift=1e-5)["result"]
        self.assertFalse(result["checks"]["more_profit_than_holding"])
        self.assertEqual(result["outcome"], "REJECT")

    def test_missing_candles_stop_the_run(self) -> None:
        whole = [_series([100.0] * 96 * self.days, s) for s in self.plan["data"]["symbols"]]
        candles = whole[1].candles
        short = shared.SymbolSeries("ETHUSDT", candles[:-96], ())
        for series in (whole[:1], [whole[0], short]):
            with self.assertRaises(dynamic.DynamicGridError):
                dynamic.evaluate(
                    series=series, proposal=self.plan, registry_config={},
                    edge_policy=self.policy, strategy_config={},
                )

    def test_the_plan_grants_one_run_and_counts_every_earlier_test(self) -> None:
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        self.assertIn(f"- {NAME}\n", (ROOT / receipt["workflow"]).read_text(encoding="utf-8"))
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"}
        )
        usual = _load("config/learned_rank_later_years_plan_v0_1.json")
        self.assertEqual(self.plan["costs_bps_per_side"], usual["costs_bps_per_side"])
        self.assertEqual(self.plan["decision"]["edge_policy"], usual["decision"]["edge_policy"])
        for name, value in self.plan["partitions"].items():
            self.assertEqual(value, usual["partitions"][name])
        before = _load("config/low_volume_reversal_plan_v0_1.json")["trial_budget"]
        used = before["used_before"] + before["used_by_this_plan"]
        self.assertEqual(self.plan["trial_budget"]["used_before"], used)
        self.assertEqual(self.plan["strategy"]["versions_on_these_years"], used + 1)
        self.assertEqual(self.plan["strategy"]["role"], "CONTROL")
        self.assertEqual(
            [(s.line_distance, s.lines_each_side) for s in dynamic.settings(self.plan)],
            [(0.01, 5), (0.01, 10), (0.02, 5), (0.02, 10)],
        )
        self.assertEqual(self.plan["monthly_budget_usd"], 0)

    def test_the_workflow_script_reads_both_coins_and_writes_the_report(self) -> None:
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        flat = [_series([100.0] * 96 * self.days, s) for s in self.plan["data"]["symbols"]]
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(self.script, "load_series", return_value=(flat, [], 480)) as load,
            mock.patch.dict("os.environ", hosted),
            mock.patch("sys.argv", ["x", "--plan", NAME, "--output", f"{folder}/report.json"]),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            self.assertEqual(self.script.main(), 0)
            report = json.loads(Path(folder, "report.json").read_text(encoding="utf-8"))
        self.assertEqual(load.call_args.args[0]["source_interval"], "15m")
        self.assertEqual(report["outcome"], "REJECT")
        self.assertEqual(report["run"]["provider_requests"], 480)


if __name__ == "__main__":
    unittest.main()
