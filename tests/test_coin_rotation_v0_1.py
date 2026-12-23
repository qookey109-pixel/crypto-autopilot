from __future__ import annotations

import copy
import io
import json
import math
import random
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import coin_rotation_v0_1 as rotation
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "coin-rotation-v0-1"
START, END = (shared.utc_ms(f"{year}T00:00:00Z") for year in ("2023-01-01", "2025-08-01"))
STEP, DAY = panel.STEP_MS, panel.DAY_MS
DAYS = (END - START) // DAY
FIRST = START // DAY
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


def _lanes(series) -> tuple[rotation.Lane, ...]:
    every = frozenset(panel.month_start(START + d * DAY) for d in range(DAYS))
    return rotation.lanes([panel.Coin(item, every) for item in series])


def _setting(lookback: int = 14, share: float = 0.1, average: int = 100) -> rotation.Setting:
    return rotation.Setting("x", lookback, share, average)


class LaneTests(unittest.TestCase):
    def test_gain_holds_price_change_and_funding_after_the_open(self) -> None:
        (lane,) = _lanes([_coin("X", lambda d: 0.02, 10, rate=0.001)])
        # Payments at 08:00, 16:00 and the next midnight. The one at the open is not paid.
        prices = [math.exp(0.02 * k / 6) for k in (2, 4, 6)]
        self.assertAlmostEqual(lane.gain(FIRST), math.exp(0.02) - 1 - 0.001 * sum(prices))
        self.assertTrue(lane.trades_on(FIRST + 9))
        self.assertFalse(lane.trades_on(FIRST + 10))

    def test_the_score_uses_closed_days_only(self) -> None:
        (lane,) = _lanes([_coin("X", lambda d: 0.5 if d == 20 else 0.0, 40)])
        self.assertAlmostEqual(lane.score(FIRST + 20, 14), 0.0)
        self.assertAlmostEqual(lane.score(FIRST + 21, 14), math.exp(0.5) - 1)
        self.assertIsNone(lane.score(FIRST + 14, 14))

    def test_bitcoin_rises_from_the_day_after_the_close(self) -> None:
        coin = _coin("BTC", lambda d: 0.1 if d == 30 else 0.0, 60)
        days = rotation.rising_days([coin], "BTC", 10)
        self.assertEqual(min(days), FIRST + 31)
        self.assertEqual(rotation.rising_days([coin], "ETH", 10), frozenset())


class MarketTests(unittest.TestCase):
    def _market(self, count: int = 40, **changes) -> rotation.Market:
        coins = [_coin(f"C{n:02d}", lambda d, n=n: n * 1e-4, 80) for n in range(count)]
        return rotation.Market(
            _lanes(coins), {**RULES, **changes}, range(FIRST + 40, FIRST + 80)
        )

    def test_the_strongest_coins_are_picked(self) -> None:
        market = self._market()
        names = [market.lanes[i].symbol for i in market.picks(FIRST + 40, 14, 0.2)]
        self.assertEqual(names, [f"C{n}" for n in range(39, 31, -1)])
        self.assertEqual(len(market.picks(FIRST + 40, 14, 0.01)), 5)
        self.assertEqual(self._market(9).picks(FIRST + 40, 14, 0.2), ())

    def test_nothing_is_held_while_bitcoin_falls_and_nothing_is_borrowed(self) -> None:
        market = self._market()
        rising = frozenset(range(FIRST + 50, FIRST + 80))
        rows = market.rotation(_setting(), rising)
        self.assertEqual([bool(row) for row in rows], [False] * 10 + [True] * 30)
        self.assertAlmostEqual(sum(rows[-1].values()), 1.0)
        self.assertEqual(len(rows[-1]), 5)
        control = market.every_coin(rising)
        self.assertEqual((len(control[-1]), round(sum(control[-1].values()), 9)), (40, 1.0))

    def test_one_seventh_is_replaced_each_day(self) -> None:
        # Coin 0 jumps on day 50 and is the strongest one for 14 days.
        coins = [_coin(f"C{n:02d}", lambda d, n=n: 0.9 if n == 0 and d == 50 else n * 1e-4, 80)
                 for n in range(20)]
        market = rotation.Market(_lanes(coins), RULES, range(FIRST + 45, FIRST + 80))
        rows = market.rotation(_setting(), frozenset(market.days))
        held = [row.get(0, 0.0) * 5 * 7 for row in rows]
        self.assertEqual([round(v, 6) for v in held[5:14]], [0, 1, 2, 3, 4, 5, 6, 7, 7])
        self.assertEqual([round(v, 6) for v in held[19:27]], [7, 6, 5, 4, 3, 2, 1, 0])

    def test_later_prices_change_no_earlier_weight(self) -> None:
        def world(late: float):
            return [
                _coin(f"C{n:02d}", lambda d: late if d >= 60 else 0.0, 80, swing=0.01, seed=n)
                for n in range(20)
            ]

        rows = []
        for late in (0.0, 0.05):
            coins = [replace(c) for c in world(late)]
            coins[3] = world(-late)[3]
            market = rotation.Market(_lanes(coins), RULES, range(FIRST + 40, FIRST + 80))
            rows.append(market.rotation(_setting(), frozenset(market.days)))
        self.assertEqual(rows[0][:21], rows[1][:21])
        self.assertNotEqual(rows[0], rows[1])

    def test_a_coin_that_stops_trading_leaves_cash(self) -> None:
        coins = [_coin(f"C{n:02d}", lambda d, n=n: n * 1e-4, 60 if n == 19 else 80)
                 for n in range(20)]
        market = rotation.Market(_lanes(coins), RULES, range(FIRST + 40, FIRST + 80))
        rows = market.rotation(_setting(), frozenset(market.days))
        self.assertAlmostEqual(sum(rows[19].values()), 1.0)
        self.assertAlmostEqual(sum(rows[20].values()), 1 - 6 / 7 / 5 - 0.0, places=9)
        self.assertAlmostEqual(sum(rows[26].values()), 1.0)


class AccountTests(unittest.TestCase):
    def setUp(self) -> None:
        coins = [_coin("UP", lambda d: 0.01, 20), _coin("FLAT", lambda d: 0.0, 20)]
        self.market = rotation.Market(_lanes(coins), RULES, range(FIRST + 7, FIRST + 17))

    def test_costs_are_paid_on_every_traded_part(self) -> None:
        held = rotation.run_account(self.market, [{1: 1.0}] * 10, COSTS)
        self.assertAlmostEqual(sum(held.daily), -0.002, places=5)
        self.assertAlmostEqual(held.turnover, 2.0, places=2)
        self.assertAlmostEqual(sum(held.parts.values()), sum(held.daily))
        self.assertAlmostEqual(sum(held.by_coin.values()), sum(held.daily))
        swapped = rotation.run_account(self.market, [{1: 1.0}, {}] * 5, COSTS)
        self.assertAlmostEqual(sum(swapped.daily), -0.01, places=4)

    def test_weights_drift_and_are_set_back(self) -> None:
        result = rotation.run_account(self.market, [{0: 0.5, 1: 0.5}] * 10, FREE)
        gain = math.exp(0.01) - 1
        self.assertAlmostEqual(result.daily[3], gain / 2)
        drift = 0.5 * (1 + gain) / (1 + gain / 2) - 0.5
        self.assertAlmostEqual(result.turnover, 1 + 9 * 2 * drift + 1)
        self.assertAlmostEqual(result.parts["price"], sum(result.daily))
        self.assertAlmostEqual(result.by_coin["UP"], 10 * gain / 2)

    def test_a_real_ranking_beats_random_coins_and_noise_does_not(self) -> None:
        for strength, low, high in ((0.015, 0.0, 0.01), (0.0, 0.05, 1.0)):
            coins = [
                _coin(f"C{n:02d}", lambda d, n=n: strength * (n % 5 == 0), 220,
                      swing=0.01, seed=n)
                for n in range(30)
            ]
            market = rotation.Market(_lanes(coins), RULES, range(FIRST + 31, FIRST + 212))
            weights = market.rotation(_setting(28, 0.2), frozenset(market.days))
            test = rotation.ranking_test(market, weights, samples=199, seed=1)
            with self.subTest(strength=strength):
                self.assertGreaterEqual(test["p_value"], low)
                self.assertLessEqual(test["p_value"], high)
            free = rotation.run_account(market, weights, FREE)
            self.assertAlmostEqual(
                test["observed_mean_daily_return_before_costs"], sum(free.daily) / 181
            )


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.plan = cls.script.load_plan(cls.script.PLANS[NAME][0])
        cls.small = copy.deepcopy(cls.plan)
        cls.small["gates"]["minimum_held_coins_in_total"] = 10
        cls.policies = {
            "registry_config": {},
            "selection_policy": {},
            "edge_policy": {**_load(cls.plan["decision"]["edge_policy"])},
            "strategy_config": _load(cls.plan["rules"]["risk_config"]),
        }
        others = [s for s in cls.plan["data"]["symbols"] if s != "BTC_USDT_PERP"][:29]
        cls.symbols = ["BTC_USDT_PERP", *others]

    def _world(self, strength: float) -> list[shared.SymbolSeries]:
        def drift(n: int):
            if n == 0:
                return lambda d: 0.001
            # A different group is strong in every quarter.
            return lambda d: strength * (1 if (n + d // 90) % 4 == 0 else -0.3)

        return [
            _coin(s, drift(n), swing=0.008, rate=0.0001, seed=n)
            for n, s in enumerate(self.symbols)
        ]

    def _evaluate(self, series, gone=()):
        return rotation.evaluate(
            series=series, load_delisted=lambda: gone, proposal=self.small, **self.policies
        )

    def test_lasting_strength_passes_and_noise_is_rejected(self) -> None:
        good = self._evaluate(self._world(0.01))
        self.assertEqual(good["outcome"], "EARLIER_YEARS_TEST", good["result"]["checks"])
        self.assertEqual(len(good["setting_year_return_pct"]), 8)
        result = good["result"]
        self.assertAlmostEqual(
            sum(result["result_parts_pct"].values()),
            result["bootstrap"]["observed_mean_excess_return"] * 731 * 100,
        )
        self.assertEqual(len(result["year_buy_and_hold_return_pct"]), 2)
        self.assertFalse(any(good["authority"].values()))
        noise = self._evaluate(self._world(0.0))
        self.assertEqual(noise["outcome"], "REJECT")
        self.assertFalse(noise["result"]["checks"]["ranking_is_significant"])

    def test_delisted_coins_join_the_ranking(self) -> None:
        # Each one rises for some weeks and collapses on its last day.
        def drift(last: int):
            return lambda d: -3.0 if d == last else 0.015 * (d > last - 40)

        gone = [
            _coin(f"DEAD{n}USDT", drift(600 + 8 * n), 601 + 8 * n, seed=n) for n in range(20)
        ]
        report = self._evaluate(self._world(0.005), gone)
        self.assertTrue(report["result"]["checks"]["profit_in_every_year"])
        self.assertEqual(report["coverage"]["delisted_coins_read"], 20)
        self.assertFalse(report["result"]["checks"]["profit_with_delisted_coins_in_every_year"])
        self.assertEqual(report["outcome"], "REJECT")

    def test_the_closed_year_and_unknown_coins_are_refused(self) -> None:
        for bad in (_coin("BTC_USDT_PERP", lambda d: 0.0, DAYS + 1),
                    _coin("NOT_IN_THE_PLAN", lambda d: 0.0)):
            with self.assertRaises(rotation.CoinRotationError):
                self._evaluate([bad])


class _Exchange:
    """Answers like the public client."""

    def __init__(self, **_):
        self.coins = {}

    def _coin(self, symbol):
        if symbol not in self.coins:
            self.coins[symbol] = _coin(symbol, lambda d: 0.001, swing=0.01, seed=len(self.coins))
        return self.coins[symbol]

    def get_klines(self, symbol, interval, *, limit, end_time_ms):
        candles = self._coin(symbol).candles
        return candles[: max(0, (end_time_ms - START) // STEP + 1)][-limit:]

    def get_funding_rates(self, symbol, *, limit, end_time_ms):
        return [
            SimpleNamespace(funding_time_ms=p.time_ms, funding_rate=p.rate)
            for p in self._coin(symbol).funding
            if p.time_ms <= end_time_ms
        ][-limit:]


class PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.path = cls.script.PLANS[NAME][0]
        cls.plan = cls.script.load_plan(cls.path)

    def test_the_plan_grants_one_run_and_keeps_the_closed_year(self) -> None:
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        self.assertIn(f"- {NAME}\n", (ROOT / receipt["workflow"]).read_text(encoding="utf-8"))
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"}
        )
        first = _load(self.plan["shared_plan"])
        for name in ("partitions", "eligibility", "costs_bps_per_side", "delisted_check"):
            self.assertEqual(self.plan[name], first[name])
        self.assertEqual(self.plan["data"]["symbols"], first["data"]["symbols"])
        self.assertEqual(
            self.plan["data"]["end_exclusive_utc"], first["partitions"]["validation_start_utc"]
        )
        self.assertIn(self.plan["rules"]["market_symbol"], first["data"]["symbols"])
        self.assertEqual(self.plan["monthly_budget_usd"], 0)

    def test_eight_settings_are_fixed_and_counted(self) -> None:
        self.assertEqual(len({s.setting_id for s in rotation.settings(self.plan)}), 8)
        changed = copy.deepcopy(self.plan)
        changed["strategy"]["parameters"]["lookback_days"].append(7)
        with self.assertRaises(rotation.CoinRotationError):
            rotation.settings(changed)
        budget = _load(self.plan["trial_budget"]["scope"])
        trials = {a["name"]: a["trials"] for a in budget["allocations"]}
        self.assertEqual(trials["coin_rotation"], 8)
        self.assertLessEqual(sum(trials.values()), budget["maximum_trials"])

    def test_the_workflow_script_runs_the_plan(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["data"]["symbols"] = ["BTC_USDT_PERP", *plan["data"]["symbols"][:12]]
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        sources = self.script.pionex_all_coin_sources_v0_1
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(self.script, "PionexPublicClient", _Exchange),
            mock.patch.object(self.script, "load_plan", return_value=plan),
            mock.patch.object(sources, "load_delisted", return_value=([], {"coin_months": 0})),
            mock.patch.dict("os.environ", hosted),
            mock.patch("sys.argv", ["x", "--plan", NAME, "--output", f"{folder}/report.json"]),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            self.assertEqual(self.script.main(), 0)
            report = json.loads(Path(folder, "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["schema"], "qookey-coin-rotation-report-v0.1")
        self.assertEqual(len(report["run"]["sources"]), 13)
        self.assertEqual(report["outcome"], "REJECT")  # Too few coins for the gate.


if __name__ == "__main__":
    unittest.main()
