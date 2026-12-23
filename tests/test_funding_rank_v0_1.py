from __future__ import annotations

import io
import json
import math
import random
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import coin_long_short_v0_1 as pairs
from crypto_autopilot.research import funding_rank_v0_1 as ranks
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from tests.test_coin_long_short_v0_1 import DAY, DAYS, FIRST, RULES, START, STEP, _load
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "funding-rank-earlier-years-v0-1"
WEEK = pairs.Setting("x", 7, 0.3333)


def _coin(symbol: str, rate, drift=lambda d: 0.0, days: int = DAYS, *, swing: float = 0.0,
          seed: int = 0):
    """A coin that pays `rate(day)` at 00:00, 08:00 and 16:00 and moves by `drift(day)` a day."""

    rng, price, rows = random.Random(seed), 100.0, []
    for i in range(days * 6):
        before = price
        price *= math.exp(drift(i // 6) / 6 + rng.gauss(0, swing))
        rows.append(
            Candle(START + i * STEP, before, max(before, price), min(before, price), price, 1e5)
        )
    funding = [FundingPoint(symbol, START + i * 2 * STEP, rate(i // 3)) for i in range(days * 3)]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series


def _lane(series) -> ranks.Lane:
    every = frozenset(panel.month_start(START + d * DAY) for d in range(DAYS))
    return ranks.Lane(panel.Coin(series, every))


class RankingTests(unittest.TestCase):
    def test_the_score_uses_only_payments_before_the_open(self) -> None:
        lane = _lane(_coin("A", lambda d: 0.001 if d >= 10 else 0.0, days=30))
        self.assertIsNone(lane.score(FIRST + 6, 7))
        self.assertEqual(lane.score(FIRST + 7, 7), 0.0)
        # Day 10 pays its first rate at its own open, so only day 11 can know it.
        self.assertEqual(lane.score(FIRST + 10, 7), 0.0)
        self.assertAlmostEqual(lane.score(FIRST + 11, 7), -0.003 / 7)
        self.assertAlmostEqual(lane.score(FIRST + 17, 7), -0.003)

    def test_a_late_time_stamp_does_not_move_a_payment(self) -> None:
        exact = _coin("A", lambda d: 0.001 * (d % 5), days=30)
        shifted = replace(
            exact, funding=tuple(replace(p, time_ms=p.time_ms + 7) for p in exact.funding))
        first, second = _lane(exact), _lane(shifted)
        self.assertEqual(first.funding, second.funding)
        for day in range(FIRST + 7, FIRST + 30):
            self.assertEqual(first.score(day, 7), second.score(day, 7))

    def test_equal_scores_divide_the_places_that_are_left(self) -> None:
        found = ranks.shares({0: 5.0, 1: 1.0, 2: 1.0, 3: 1.0, 4: 0.0}, 2)
        self.assertEqual(set(found), {0, 1, 2, 3})
        self.assertAlmostEqual(found[0], 1 / 2)
        for i in (1, 2, 3):
            self.assertAlmostEqual(found[i], 1 / 6)
        self.assertAlmostEqual(sum(ranks.shares(dict.fromkeys(range(9), 0.0), 3).values()), 1)

    def test_low_funding_is_bought_and_high_funding_is_sold(self) -> None:
        coins = [_coin(f"C{n:02d}", lambda d, n=n: (n - 6) * 1e-5, days=80) for n in range(12)]
        market = ranks.Market([_lane(c) for c in coins], RULES, range(FIRST + 40, FIRST + 80))
        low, high = market.sides(pairs.Setting("x", 7, 0.5))
        self.assertEqual(sorted(low[0]), list(range(6)))
        self.assertEqual(sorted(high[0]), list(range(6, 12)))
        self.assertAlmostEqual(sum(low[0].values()), 0.5)
        self.assertAlmostEqual(sum(high[0].values()), -0.5)

    def test_coins_without_a_difference_are_not_traded(self) -> None:
        coins = [_coin(f"C{n:02d}", lambda d: 1e-4, days=80) for n in range(12)]
        market = ranks.Market([_lane(c) for c in coins], RULES, range(FIRST + 40, FIRST + 80))
        for row in pairs._together(*market.sides(WEEK)):
            self.assertLess(sum(map(abs, row.values())), 1e-12)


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

    def _world(self, effect: float) -> list:
        """A third of the coins is crowded in every quarter. It pays more and falls by `effect`."""

        rng = random.Random(5)
        market = [rng.gauss(0, 0.03) for _ in range(DAYS)]

        def coin(n: int, symbol: str):
            def crowded(d: int) -> bool:
                return (n + d // 90) % 3 == 0

            return _coin(
                symbol,
                lambda d: 2e-4 if crowded(d) else 1e-5 * (n % 5),
                lambda d: market[d] - (effect if crowded(d) else 0.0),
                swing=0.01,
                seed=n,
            )

        return [coin(n, symbol) for n, symbol in enumerate(self.symbols)]

    def _evaluate(self, series):
        return ranks.evaluate(series=series, proposal=self.plan, **self.policies)

    def test_crowded_coins_that_fall_pass_and_noise_does_not(self) -> None:
        good = self._evaluate(self._world(0.006))
        result = good["result"]
        self.assertEqual(good["outcome"], "PIONEX_CLOSED_YEAR_TEST", result["checks"])
        self.assertEqual(good["schema"], "qookey-funding-rank-report-v0.1")
        self.assertAlmostEqual(result["alpha_used"], 0.05 / 8)
        self.assertEqual(len(good["setting_year_return_pct"]), 1)
        self.assertGreater(result["result_parts_pct"]["funding"], 0)
        self.assertLess(abs(result["market_beta"]), 0.05)
        self.assertLessEqual(result["average_exposure"]["both_sides"], 1.0)
        self.assertAlmostEqual(
            sum(result["result_parts_pct"].values()),
            result["bootstrap"]["observed_mean_excess_return"] * 1095 * 100,
        )
        self.assertFalse(any(good["authority"].values()))
        # Without falling prices the funding alone does not pay for the risk.
        weak = self._evaluate(self._world(0.0))["result"]
        self.assertGreater(weak["result_parts_pct"]["funding"], 0)
        self.assertEqual(weak["outcome"], "REJECT")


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

    def test_only_the_published_setting_is_tested_with_the_earlier_limits(self) -> None:
        (setting,) = ranks.settings(self.plan)
        self.assertEqual((setting.lookback_days, setting.side_share), (7, 0.3333))
        earlier = _load("config/coin_long_short_plan_v0_1.json")
        for name in ("rules", "limits"):
            self.assertEqual(_load(self.path)[name], earlier[name])

    def test_every_earlier_version_on_these_years_is_counted(self) -> None:
        before = _load("config/trend_ensemble_plan_v0_1.json")["trial_budget"]
        used = before["used_before"] + before["used_by_this_plan"]
        self.assertEqual(self.plan["trial_budget"]["used_before"], used)
        self.assertEqual(self.plan["strategy"]["versions_on_these_years"], used + 1)

    def test_the_workflow_script_runs_the_plan(self) -> None:
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        symbols = [c["symbol"] for c in self.plan["data"]["coins"]][:12]
        coins = [
            _coin(s, lambda d, n=n: n * 1e-5, swing=0.01, seed=n) for n, s in enumerate(symbols)
        ]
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
        self.assertEqual(report["outcome"], "REJECT")  # Too few coins for the limit.
        self.assertFalse(report["relabeled_as_pionex"])


if __name__ == "__main__":
    unittest.main()
