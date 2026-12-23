from __future__ import annotations

import copy
import io
import json
import math
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import coin_long_short_v0_1 as pairs
from crypto_autopilot.research import coin_rotation_v0_1 as rotation
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "coin-long-short-v0-1"
STEP, DAY = panel.STEP_MS, panel.DAY_MS
START, END = (shared.utc_ms(f"{day}T00:00:00Z") for day in ("2020-01-01", "2023-08-01"))
DAYS, FIRST = (END - START) // DAY, START // DAY
RULES = {"days_to_replace_the_portfolio": 7, "minimum_ranked_coins": 10, "minimum_held_coins": 5}
FREE, COSTS = {"fee": 0.0, "slippage": 0.0}, {"fee": 5.0, "slippage": 5.0}


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _coin(symbol: str, drift, days: int = DAYS, *, swing: float = 0.0, rate: float = 0.0,
          seed: int = 0) -> shared.SymbolSeries:
    """A coin that moves by `drift(day)` a day, plus noise."""

    rng, price, rows = random.Random(seed), 100.0, []
    for i in range(days * 6):
        before = price
        price *= math.exp(drift(i // 6) / 6 + rng.gauss(0, swing))
        rows.append(
            Candle(START + i * STEP, before, max(before, price), min(before, price), price, 1e5)
        )
    funding = [FundingPoint(symbol, START + i * 2 * STEP, rate) for i in range(days * 3)]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series


def _market(series, days: range) -> pairs.Market:
    every = frozenset(panel.month_start(START + d * DAY) for d in range(DAYS))
    return pairs.Market(rotation.lanes([panel.Coin(s, every) for s in series]), RULES, days)


class SidesTests(unittest.TestCase):
    def test_the_strongest_are_bought_and_the_weakest_are_sold_short(self) -> None:
        coins = [_coin(f"C{n:02d}", lambda d, n=n: n * 1e-4, 80) for n in range(40)]
        market = _market(coins, range(FIRST + 40, FIRST + 80))
        strong, weak = market.sides(pairs.Setting("x", 14, 0.2))
        bought, sold = (sorted(market.lanes[i].symbol for i in side[0]) for side in (strong, weak))
        self.assertEqual(bought, [f"C{n}" for n in range(32, 40)])
        self.assertEqual(sold, [f"C0{n}" for n in range(8)])
        for long, short in zip(strong, weak):
            self.assertAlmostEqual(sum(long.values()), 0.5)
            self.assertAlmostEqual(sum(short.values()), -0.5)

    def test_few_coins_are_never_on_both_sides(self) -> None:
        coins = [_coin(f"C{n}", lambda d, n=n: n * 1e-4, 80) for n in range(10)]
        market = _market(coins, range(FIRST + 40, FIRST + 80))
        strong, weak = market.sides(pairs.Setting("x", 14, 0.2))
        self.assertEqual((len(strong[0]), len(weak[0])), (5, 5))
        self.assertFalse(strong[0].keys() & weak[0].keys())
        fewer = _market(coins[:9], range(FIRST + 40, FIRST + 80))
        self.assertEqual(fewer.sides(pairs.Setting("x", 14, 0.2)), ([{}] * 40, [{}] * 40))

    def test_a_coin_that_changes_sides_holds_the_difference(self) -> None:
        rows = pairs._together([{1: 0.25, 2: 0.25}], [{2: -0.25, 3: -0.25}])
        self.assertEqual(rows, [{1: 0.25, 3: -0.25}])


class ShortAccountTests(unittest.TestCase):
    def test_a_short_earns_the_fall_and_the_funding_and_pays_costs(self) -> None:
        market = _market([_coin("DOWN", lambda d: -0.02, 20, rate=0.001)],
                         range(FIRST + 7, FIRST + 8))
        free = rotation.run_account(market, [{0: -1.0}], FREE)
        prices = [math.exp(-0.02 * k / 6) for k in (2, 4, 6)]
        self.assertAlmostEqual(free.daily[0], 1 - math.exp(-0.02) + 0.001 * sum(prices))
        self.assertGreater(free.parts["funding"], 0)
        paid = rotation.run_account(market, [{0: -1.0}], COSTS)
        closing = (1 - (1 - math.exp(-0.02)) - 0.001 * sum(prices)) / (1 + free.daily[0] - 0.001)
        self.assertAlmostEqual(paid.turnover, 1 + closing, places=6)
        self.assertAlmostEqual(sum(paid.parts.values()), sum(paid.daily))
        self.assertAlmostEqual(sum(paid.by_coin.values()), sum(paid.daily))

    def test_a_rising_short_grows_and_is_set_back(self) -> None:
        market = _market([_coin("UP", lambda d: 0.05, 20)], range(FIRST + 7, FIRST + 9))
        result = rotation.run_account(market, [{0: -0.5}] * 2, FREE)
        gain = math.exp(0.05) - 1
        self.assertAlmostEqual(result.daily[0], -gain / 2)
        grown = 0.5 * (1 + gain) / (1 - gain / 2)
        self.assertAlmostEqual(result.turnover, 0.5 + (grown - 0.5) + grown)

    def test_a_market_move_hits_both_sides(self) -> None:
        crash = [_coin(f"C{n:02d}", lambda d, n=n: n * 1e-4 - 0.3 * (d == 50), 80)
                 for n in range(20)]
        market = _market(crash, range(FIRST + 40, FIRST + 80))
        strong, weak = market.sides(pairs.Setting("x", 14, 0.2))
        both = rotation.run_account(market, pairs._together(strong, weak), FREE).daily
        alone = rotation.run_account(market, strong, FREE).daily
        self.assertLess(min(alone), -0.12)
        self.assertGreater(min(both), -0.001)
        every = rotation._every_coin_all_the_time(market)
        self.assertAlmostEqual(pairs.market_beta(alone, every), 0.5, places=1)
        self.assertAlmostEqual(pairs.market_beta(both, every), 0.0, places=1)
        self.assertIsNone(pairs.market_beta([0.0, 0.1], [0.0, 0.0]))


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.plan = cls.script.load_plan(cls.script.PLANS[NAME][0])
        cls.symbols = [c["symbol"] for c in cls.plan["data"]["coins"]][:30]
        cls.policies = {
            "registry_config": {},
            "edge_policy": _load(cls.plan["decision"]["edge_policy"]),
            "strategy_config": _load(cls.plan["rules"]["risk_config"]),
        }

    def _world(self, strength: float, market: float = 0.0) -> list[shared.SymbolSeries]:
        """All coins fall together by `market`. A different group is strong in every quarter."""

        def drift(n: int):
            return lambda d: strength * (1 if (n + d // 90) % 4 == 0 else -0.3) + market

        return [_coin(s, drift(n), swing=0.008, seed=n) for n, s in enumerate(self.symbols)]

    def _evaluate(self, series):
        return pairs.evaluate(series=series, proposal=self.plan, **self.policies)

    def test_lasting_strength_passes_in_a_falling_market_and_noise_does_not(self) -> None:
        good = self._evaluate(self._world(0.01, market=-0.002))
        result = good["result"]
        self.assertEqual(good["outcome"], "PIONEX_CLOSED_YEAR_TEST", result["checks"])
        self.assertLess(max(result["year_buy_and_hold_return_pct"]), 0)
        self.assertEqual((len(good["setting_year_return_pct"]), result["coins_held"]), (4, 30))
        self.assertAlmostEqual(result["alpha_used"], 0.01)
        self.assertLess(abs(result["average_exposure"]["long_minus_short"]), 0.01)
        self.assertLessEqual(result["average_exposure"]["both_sides"], 1.0)
        self.assertAlmostEqual(
            sum(result["result_parts_pct"].values()),
            result["bootstrap"]["observed_mean_excess_return"] * 1095 * 100,
        )
        self.assertFalse(any(good["authority"].values()))
        noise = self._evaluate(self._world(0.0))
        self.assertEqual(noise["outcome"], "REJECT")
        self.assertFalse(noise["result"]["checks"]["ranking_is_significant"])

    def test_an_account_that_follows_the_market_is_rejected(self) -> None:
        # Strong coins also move twice as much as weak ones, so the hedge is too small.
        rng = random.Random(8)
        shocks = [rng.gauss(0, 0.03) for _ in range(DAYS)]
        series = [
            _coin(s, lambda d, n=n: 0.012 * (n % 3 == 0) + shocks[d] * (2 if n % 3 == 0 else 0.5),
                  swing=0.004, seed=n)
            for n, s in enumerate(self.symbols)
        ]
        result = self._evaluate(series)["result"]
        self.assertTrue(result["checks"]["ranking_is_significant"])
        self.assertGreater(result["market_beta"], 0.2)
        self.assertFalse(result["checks"]["little_market_risk"])
        self.assertEqual(result["outcome"], "REJECT")

    def test_later_years_and_unknown_coins_are_refused(self) -> None:
        for bad in (_coin(self.symbols[0], lambda d: 0.0, DAYS + 1),
                    _coin("NOT_IN_THE_PLAN", lambda d: 0.0)):
            with self.assertRaises(pairs.CoinLongShortError):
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

    def test_the_settings_are_those_of_the_rejected_rotation(self) -> None:
        earlier = _load("config/coin_rotation_plan_v0_1.json")["strategy"]["parameters"]
        grid = self.plan["strategy"]["parameters"]
        self.assertEqual(grid["lookback_days"], earlier["lookback_days"])
        self.assertEqual(grid["side_share"], earlier["top_share"])
        self.assertEqual(len({s.setting_id for s in pairs.settings(self.plan)}), 4)
        changed = copy.deepcopy(self.plan)
        changed["strategy"]["parameters"]["lookback_days"].append(7)
        with self.assertRaises(pairs.CoinLongShortError):
            pairs.settings(changed)

    def test_every_earlier_version_on_these_years_is_counted(self) -> None:
        versions = 0
        for name in ("daily_breakout", "trendline_break", "volume_thrust"):
            versions += len(_load(f"config/{name}_earlier_years_plan_v0_1.json")
                            ["strategy"]["versions"])
        budget = self.plan["trial_budget"]
        self.assertEqual(budget["used_before"], versions)
        self.assertEqual(self.plan["strategy"]["versions_on_these_years"], versions + 1)

    def test_the_workflow_script_runs_the_plan(self) -> None:
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        symbols = [c["symbol"] for c in self.plan["data"]["coins"]][:12]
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
        self.assertEqual(report["schema"], "qookey-coin-long-short-report-v0.1")
        self.assertEqual(report["outcome"], "REJECT")  # Too few coins for the limit.
        self.assertFalse(report["relabeled_as_pionex"])


if __name__ == "__main__":
    unittest.main()
