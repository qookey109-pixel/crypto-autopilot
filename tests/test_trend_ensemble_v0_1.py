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

from crypto_autopilot.models import Candle
from crypto_autopilot.research import coin_rotation_v0_1 as rotation
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_ensemble_v0_1 as trends
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from tests.test_coin_long_short_v0_1 import DAYS, FIRST, FREE, _coin, _load
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "trend-ensemble-v0-1"
RULES = {
    "coins": 2,
    "lookback_days": [5],
    "volatility_days": 90,
    "target_yearly_volatility": 0.25,
    "maximum_share": 1.0,
}


def _wavy(seed: int, days: int, spread: float = 0.03) -> list[float]:
    rng, price, output = random.Random(seed), 100.0, []
    for _ in range(days):
        price *= math.exp(rng.gauss(0, spread))
        output.append(price)
    return output


def _lane(series: shared.SymbolSeries, rules: dict = RULES) -> trends.Lane:
    limits = {"minimum_history_days": 90, "volume_median_days": 30,
              "minimum_median_daily_volume_usd": 1}
    return trends.Lane(panel.Coin(series, panel.eligible_months(series, limits)), rules, 30)


class TrendTests(unittest.TestCase):
    def test_a_new_highest_close_is_held_until_the_stop_breaks(self) -> None:
        closes = [10, 11, 12, 11, 13, 16, 14, 13, 12]
        # Day 4 closes at 13, above 10, 11, 12 and 11. The stop starts at (11 + 13) / 2 = 12.
        # Day 5 lifts it to 13.5 and day 6 to 14.5. Day 7 closes below that, so day 8 is free.
        self.assertEqual(trends.trend_days(closes, 3), [False] * 5 + [True] * 3 + [False] * 2)

    def test_the_stop_never_falls(self) -> None:
        # The stop is 19.5 after day 4. The middle of day 5 is 19.25, below the last close
        # too, but the stop stays.
        held = trends.trend_days([10, 10, 10, 20, 19, 19.5, 19.3], 2)
        self.assertEqual(held, [False] * 4 + [True] * 3 + [False])

    def test_no_day_knows_its_own_close_or_a_later_one(self) -> None:
        closes = _wavy(3, 200)
        whole = trends.trend_days(closes, 20)
        spread = trends.sizes(closes, RULES)
        for day in (30, 95, 150, 199):
            self.assertEqual(trends.trend_days(closes[:day], 20), whole[: day + 1])
            self.assertEqual(trends.sizes(closes[:day], RULES), spread[: day + 1])
        self.assertFalse(any(whole[:21]))

    def test_the_size_gives_the_target_volatility_and_never_borrows(self) -> None:
        closes = _wavy(4, 120)
        found = trends.sizes(closes, RULES)
        self.assertEqual(found[:91], [0.0] * 91)
        moves = [b / a - 1 for a, b in zip(closes[9:], closes[10:100])]
        self.assertEqual(len(moves), 90)
        expected = 0.25 / (statistics.stdev(moves) * math.sqrt(365))
        self.assertAlmostEqual(found[100], expected)
        self.assertLess(found[100], 1)
        self.assertEqual(trends.sizes(_wavy(4, 120, 0.001), RULES)[-1], 1.0)
        self.assertEqual(trends.sizes([1.0] * 120, RULES)[-1], 1.0)


class MarketTests(unittest.TestCase):
    def _volume(self, series: shared.SymbolSeries, volume) -> shared.SymbolSeries:
        rows = [
            Candle(c.time_ms, c.open, c.high, c.low, c.close, volume(i // 6) / c.close)
            for i, c in enumerate(series.candles)
        ]
        (item,) = panel.contiguous_series(series.symbol, rows, series.funding)
        return item

    def test_the_busiest_coins_of_earlier_days_are_chosen_each_month(self) -> None:
        # Days 91 and 121 begin April and May 2020. C jumps in April, so it enters in May.
        volumes = {
            "A": lambda d: 3000, "B": lambda d: 2000, "C": lambda d: 9000 if d >= 91 else 1000,
        }
        lanes = [
            _lane(self._volume(_coin(name, lambda d: 0.01, 160, swing=0.01, seed=n), volume))
            for n, (name, volume) in enumerate(volumes.items())
        ]
        market = trends.Market(lanes, RULES, range(FIRST + 80, FIRST + 160))
        self.assertEqual(market.open[FIRST + 90], [])  # No coin has 90 days yet.
        self.assertEqual(sorted(market.open[FIRST + 91]), [0, 1])
        self.assertEqual(sorted(market.open[FIRST + 120]), [0, 1])
        self.assertEqual(sorted(market.open[FIRST + 121]), [0, 2])

    def test_weights_are_the_share_of_trends_times_the_size(self) -> None:
        rules = {**RULES, "lookback_days": [5, 20, 110]}
        lane = _lane(_coin("UP", lambda d: 0.02, 160, swing=0.002), rules)
        market = trends.Market([lane], rules, range(FIRST + 100, FIRST + 160))
        rows, control = market.trend([5, 20, 110]), market.always()
        size = lane.sizes[100]
        self.assertAlmostEqual(control[0][0], size / 2)
        self.assertAlmostEqual(rows[0][0], size / 2 * 2 / 3)  # 110 closes are still missing.
        self.assertAlmostEqual(rows[-1][0], control[-1][0])
        self.assertLessEqual(max(trends._exposure(rows)), 1.0)

    def test_small_changes_are_not_traded_and_an_exit_always_is(self) -> None:
        lane = _lane(_coin("FLAT", lambda d: 0.0, 100))
        market = trends.Market([lane], RULES, range(FIRST + 91, FIRST + 96))
        targets = [{0: 0.50}, {0: 0.45}, {0: 0.40}, {0: 0.55}, {}]
        self.assertAlmostEqual(
            rotation.run_account(market, targets, FREE, band=0.2).turnover,
            0.5 + 0.1 + 0.15 + 0.55,
        )
        self.assertAlmostEqual(
            rotation.run_account(market, targets, FREE).turnover, 0.5 + 0.05 + 0.05 + 0.15 + 0.55
        )


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.plan = cls.script.load_plan(cls.script.PLANS[NAME][0])
        cls.symbols = [c["symbol"] for c in cls.plan["data"]["coins"]][:36]
        cls.policies = {
            "registry_config": {},
            "edge_policy": _load(cls.plan["decision"]["edge_policy"]),
            "strategy_config": _load(cls.plan["rules"]["risk_config"]),
        }

    def _world(self, strength: float) -> list[shared.SymbolSeries]:
        """Every coin has long rises and falls of its own."""

        def drift(n: int):
            length = 60 + 7 * (n % 9)
            return lambda d: strength if ((d + 37 * n) // length) % 2 else -strength

        return [_coin(s, drift(n), swing=0.012, seed=n) for n, s in enumerate(self.symbols)]

    def _evaluate(self, series):
        return trends.evaluate(series=series, proposal=self.plan, **self.policies)

    def test_long_trends_pass_and_noise_does_not(self) -> None:
        good = self._evaluate(self._world(0.012))
        result = good["result"]
        self.assertEqual(good["outcome"], "PIONEX_CLOSED_YEAR_TEST", result["checks"])
        self.assertAlmostEqual(result["alpha_used"], 0.05 / 7)
        self.assertEqual(len(good["setting_year_return_pct"]), 9)
        self.assertLessEqual(result["largest_exposure"], 1.0)
        self.assertEqual(good["coverage"]["coins_with_candles"], 36)
        self.assertAlmostEqual(
            sum(result["result_parts_pct"].values()),
            result["bootstrap"]["observed_mean_excess_return"] * 1095 * 100,
        )
        self.assertFalse(any(good["authority"].values()))
        noise = self._evaluate(self._world(0.0))["result"]
        self.assertEqual(noise["outcome"], "REJECT")
        self.assertFalse(noise["checks"]["timing_is_significant"])

    def test_a_rising_market_alone_is_not_timing(self) -> None:
        # Every coin rises steadily with its own noise, so any long account earns money.
        series = [
            _coin(s, lambda d: 0.004, swing=0.012, seed=n) for n, s in enumerate(self.symbols)
        ]
        result = self._evaluate(series)["result"]
        self.assertTrue(result["checks"]["profit_in_every_year"])
        self.assertTrue(result["checks"]["mean_return_is_significant"])
        self.assertFalse(result["checks"]["better_sharpe_than_always_held"])
        self.assertFalse(result["checks"]["timing_is_significant"])
        self.assertEqual(result["outcome"], "REJECT")

    def test_later_years_and_unknown_coins_are_refused(self) -> None:
        for bad in (
            _coin(self.symbols[0], lambda d: 0.0, DAYS + 1),
            _coin("NOT_IN_THE_PLAN", lambda d: 0.0),
        ):
            with self.assertRaises(trends.TrendEnsembleError):
                self._evaluate([bad])


class PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.path = cls.script.PLANS[NAME][0]
        cls.plan = cls.script.load_plan(cls.path)

    def test_the_plan_grants_one_run_on_the_shared_years(self) -> None:
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        self.assertIn(f"- {NAME}\n", (ROOT / receipt["workflow"]).read_text(encoding="utf-8"))
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"}
        )
        first = _load(self.plan["shared_plan"])
        for name in ("data", "partitions", "eligibility", "costs_bps_per_side", "gates"):
            self.assertEqual(self.plan[name], first[name])
        self.assertFalse(self.plan["partitions"]["pionex_validation_year_opened"])
        self.assertEqual(self.plan["monthly_budget_usd"], 0)

    def test_every_earlier_version_on_these_years_is_counted(self) -> None:
        versions = 0
        for name in ("daily_breakout", "trendline_break", "volume_thrust"):
            versions += len(
                _load(f"config/{name}_earlier_years_plan_v0_1.json")["strategy"]["versions"]
            )
        for name in ("coin_long_short", "funding_portfolio_earlier_years"):
            earlier = _load(f"config/{name}_plan_v0_1.json")
            versions += earlier["trial_budget"]["used_by_this_plan"]
        self.assertEqual(self.plan["trial_budget"]["used_before"], versions)
        self.assertEqual(self.plan["strategy"]["versions_on_these_years"], versions + 1)

    def test_the_workflow_script_runs_the_plan(self) -> None:
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        symbols = [c["symbol"] for c in self.plan["data"]["coins"]][:6]
        coins = [_coin(s, lambda d: 0.0, swing=0.01, seed=n) for n, s in enumerate(symbols)]
        sources = self.script.pionex_all_coin_sources_v0_1
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(sources, "load_delisted", return_value=(coins, {})),
            mock.patch.dict("os.environ", hosted),
            mock.patch("sys.argv", ["x", "--plan", NAME, "--output", f"{folder}/report.json"]),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            self.assertEqual(self.script.main(), 0)
            report = json.loads(Path(folder, "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["schema"], "qookey-trend-ensemble-report-v0.1")
        self.assertEqual(report["outcome"], "REJECT")  # Too few coins for the limit.
        self.assertFalse(report["relabeled_as_pionex"])


if __name__ == "__main__":
    unittest.main()
