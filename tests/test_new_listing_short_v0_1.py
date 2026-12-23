from __future__ import annotations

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
from crypto_autopilot.research import new_listing_short_v0_1 as listing
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from tests.test_coin_long_short_v0_1 import DAY, FIRST, FREE, START, STEP, _load
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "new-listing-short-v0-1"
PLAN = _load("config/new_listing_short_plan_v0_1.json")
PLAN_DATA = _load("config/learned_rank_later_years_plan_v0_1.json")
RULES = {"days_to_replace_the_portfolio": 7, "minimum_ranked_coins": 10,
         "minimum_held_coins": 5, "minimum_first_day_volume_usd": 100000}
TWO_WEEKS = listing.Setting("x", 14, 10)


def _coin(symbol: str, first_day: int, moves, *, rate: float = 0.0, volume: float = 1e6):
    """A coin whose first whole day is `first_day` days after the start of the data."""

    price, rows = 100.0, []
    for d, move in enumerate(moves):
        for bar in range(6):
            before = price
            price *= (1 + move) ** (1 / 6)
            rows.append(Candle(
                START + (first_day + d) * DAY + bar * STEP, before, max(before, price),
                min(before, price), price, volume / 6 / price,
            ))
    funding = [
        FundingPoint(symbol, START + first_day * DAY + i * 2 * STEP, rate)
        for i in range(len(moves) * 3)
    ]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series


def _market(series, days: range, *, listed: dict[str, str] | None = None) -> listing.Market:
    """The coins of the first day are old. Eligibility follows the real rule."""

    lanes = [
        listing.Lane(panel.Coin(s, panel.eligible_months(s, PLAN_DATA["eligibility"])))
        for s in series
    ]
    months = {lane.symbol: listing._month(lane.first) for lane in lanes}
    return listing.Market(lanes, RULES, days, listed=listed or months, first_day=FIRST)


class PositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.old = [_coin(f"OLD{n:02d}", 0, [0.01] * 300) for n in range(12)]
        cls.days = range(FIRST + 150, FIRST + 300)

    def test_a_new_coin_is_short_for_its_days_and_balanced_by_the_older_ones(self) -> None:
        market = _market([*self.old, _coin("NEW", 200, [-0.05] * 100)], self.days)
        self.assertEqual([market.lanes[i].symbol for i in market.new], ["NEW"])
        long, short = market.sides(TWO_WEEKS)
        held = [day for day, row in zip(self.days, short) if row]
        # The first whole day is 200. The sale is at the open of the next one.
        self.assertEqual(held, list(range(FIRST + 201, FIRST + 215)))
        for bought, sold in zip(long, short):
            self.assertAlmostEqual(sum(bought.values()), -sum(sold.values()))
            if sold:
                self.assertEqual(sold, {12: -0.05})
                self.assertEqual(sorted(bought), list(range(12)))
        account = rotation.run_account(market, pairs._together(long, short), FREE)
        self.assertAlmostEqual(account.daily[51], 0.05 * 0.05 + 0.05 * 0.01)
        self.assertEqual(account.daily[50], 0)

    def test_many_new_coins_share_half_of_the_account(self) -> None:
        new = [_coin(f"NEW{n:02d}", 200, [0.0] * 60) for n in range(25)]
        _, short = _market([*self.old, *new], self.days).sides(TWO_WEEKS)
        self.assertEqual(len(short[51]), 25)
        self.assertAlmostEqual(sum(short[51].values()), -0.5)

    def test_only_true_listings_count(self) -> None:
        coins = [
            *self.old, _coin("LATE", 200, [0.0] * 60), _coin("QUIET", 200, [0.0] * 60, volume=5e4)
        ]
        listed = {s.symbol: "2020-01" for s in coins} | {"QUIET": "2020-07"}
        # LATE was listed in January, but its first months are missing.
        self.assertEqual(_market(coins, self.days, listed=listed).new, ())

    def test_a_coin_that_stops_is_closed_and_few_older_coins_mean_no_trade(self) -> None:
        market = _market([*self.old, _coin("NEW", 200, [0.0] * 6)], self.days)
        _, short = market.sides(TWO_WEEKS)
        self.assertEqual([d for d, row in zip(self.days, short) if row],
                         list(range(FIRST + 201, FIRST + 206)))
        few = _market([*self.old[:9], _coin("NEW", 200, [0.0] * 60)], self.days)
        self.assertFalse(any(few.shorts(TWO_WEEKS)))

    def test_shorts_receive_the_funding_and_pay_it_when_it_is_negative(self) -> None:
        for rate, sign in ((0.001, 1), (-0.001, -1)):
            market = _market(
                [*self.old, _coin("NEW", 200, [0.0] * 60, rate=rate)], self.days)
            account = rotation.run_account(market, market.shorts(TWO_WEEKS), FREE)
            self.assertAlmostEqual(account.parts["funding"], sign * 14 * 3 * 0.001 * 0.05)


class OlderCoinsTestTests(unittest.TestCase):
    def _p(self, drift: float, swing: float, seed: int) -> float:
        rng = random.Random(seed)
        old = [
            _coin(f"OLD{n:02d}", 0, [rng.gauss(0, 0.03) for _ in range(900)]) for n in range(20)
        ]
        new = [
            _coin(f"NEW{n:02d}", 130 + 18 * n, [rng.gauss(drift, swing) for _ in range(20)])
            for n in range(40)
        ]
        market = _market([*old, *new], range(FIRST + 125, FIRST + 900))
        weights = pairs._together(*market.sides(TWO_WEEKS))
        return listing.older_coins_test(market, weights, samples=199, seed=1)["p_value"]

    def test_falling_new_coins_are_found_and_a_wide_spread_alone_is_not(self) -> None:
        self.assertLessEqual(self._p(-0.02, 0.06, 1), 0.01)
        wide = [self._p(0.0, 0.12, seed) for seed in range(2, 12)]
        self.assertGreater(min(wide), 0.01)
        self.assertGreater(sum(wide) / len(wide), 0.3)
        self.assertGreater(self._p(0.02, 0.06, 1), 0.9)


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.path = cls.script.PLANS[NAME][0]
        cls.plan = cls.script.load_plan(cls.path)

    def _world(self, change: float) -> list:
        """The planned coins. New ones change by `change` a day in their first two weeks."""

        end = (shared.utc_ms("2025-08-01T00:00:00Z") - START) // DAY
        rng = random.Random(8)
        market = [rng.gauss(0, 0.03) for _ in range(end)]
        coins = self.plan["data"]["coins"]
        chosen = [c for c in coins if c["first_month"] == "2020-01"][:14]
        chosen += [c for c in coins if c["first_month"] > "2020-08"][::3]
        series = []
        for c in chosen:
            first = (shared.utc_ms(f"{c['first_month']}-01T00:00:00Z") - START) // DAY
            days = min(end - first, 60 if first else end)
            moves = [
                market[first + d] + rng.gauss(change if first and 1 <= d <= 14 else 0.0, 0.03)
                for d in range(days)
            ]
            series.append(_coin(c["symbol"], first, moves, rate=1e-5))
        return series

    def _evaluate(self, change: float) -> dict:
        return listing.evaluate(
            series=self._world(change), proposal=self.plan, registry_config={},
            edge_policy=_load(self.plan["decision"]["edge_policy"]), strategy_config={},
        )

    def test_new_coins_that_fall_pass_and_noise_does_not(self) -> None:
        good = self._evaluate(-0.015)
        result, new = good["result"], good["new_coins"]
        self.assertEqual(good["outcome"], "PIONEX_CLOSED_YEAR_TEST", result["checks"])
        self.assertEqual(good["schema"], "qookey-new-listing-short-report-v0.1")
        self.assertEqual(len(result["year_return_pct"]), 5)
        self.assertAlmostEqual(result["alpha_used"], 0.05 / 11)
        self.assertLess(abs(result["market_beta"]), 0.1)
        self.assertLessEqual(result["average_exposure"]["both_sides"], 1.0)
        self.assertEqual(list(good["settings"].values()), [{"holding_days": 14, "places": 10}])
        self.assertEqual(sum(y["coins"] for y in new["years"]), new["coins_sold_short"])
        self.assertTrue(all(y["average_price_change_pct"] < 0 for y in new["years"]))
        self.assertFalse(any(good["authority"].values()))
        self.assertEqual(self._evaluate(0.0)["outcome"], "REJECT")

    def test_the_plan_grants_one_run_on_all_five_years(self) -> None:
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        self.assertIn(f"- {NAME}\n", (ROOT / receipt["workflow"]).read_text(encoding="utf-8"))
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"}
        )
        for name in ("data", "partitions", "eligibility", "costs_bps_per_side", "gates"):
            self.assertEqual(self.plan[name], PLAN_DATA[name])
        self.assertEqual(len(self.plan["partitions"]["year_boundaries_utc"]), 6)
        self.assertFalse(self.plan["partitions"]["pionex_validation_year_opened"])
        self.assertNotIn("model", self.plan["rules"])
        self.assertEqual(PLAN["limits"], _load("config/coin_long_short_plan_v0_1.json")["limits"])
        self.assertEqual(self.plan["monthly_budget_usd"], 0)

    def test_there_is_one_setting_and_every_earlier_test_is_counted(self) -> None:
        (setting,) = listing.settings(self.plan)
        self.assertEqual((setting.holding_days, setting.places), (14, 10))
        more = {**self.plan, "strategy": {
            **self.plan["strategy"], "parameters": {"holding_days": [7, 14], "places": [10]}}}
        with self.assertRaises(pairs.CoinLongShortError):
            listing.settings(more)
        before = PLAN_DATA["trial_budget"]
        used = before["used_before"] + before["used_by_this_plan"]
        self.assertEqual(self.plan["trial_budget"]["used_before"], used)
        self.assertEqual(self.plan["strategy"]["versions_on_these_years"], used + 1)

    def test_the_workflow_script_runs_the_plan(self) -> None:
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        coins = self._world(0.0)[:40]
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
        self.assertEqual(report["outcome"], "REJECT")
        self.assertFalse(report["relabeled_as_pionex"])
        self.assertTrue(math.isfinite(report["result"]["ranking"]["observed_certainty"]))


if __name__ == "__main__":
    unittest.main()
