from __future__ import annotations

import io
import json
import math
import random
import statistics
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import coin_long_short_v0_1 as pairs
from crypto_autopilot.research import learned_rank_v0_1 as learned
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from tests.test_coin_long_short_v0_1 import DAY, DAYS, FIRST, START, STEP, _load
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "learned-rank-earlier-years-v0-1"
PLAN = _load("config/learned_rank_plan_v0_1.json")
MODEL = PLAN["rules"]["model"]
QUICK = {**PLAN["rules"], "model": {**MODEL, "training_weeks": 8, "minimum_training_weeks": 4}}


def _coin(symbol: str, moves, seed: int, *, first_day: int = 0):
    """A coin that moves by `moves[day]` a day, with noise inside the day and in the volume."""

    rng, price, rows = random.Random(seed), 100.0, []
    for d, move in enumerate(moves):
        busy = 1e5 * math.exp(rng.gauss(0, 0.5))
        for bar in range(6):
            before = price
            price *= math.exp(move / 6 + rng.gauss(0, 0.004))
            rows.append(Candle(
                START + (first_day + d) * DAY + bar * STEP, before,
                max(before, price) * 1.001, min(before, price) * 0.999, price, busy / price,
            ))
    funding = [
        FundingPoint(symbol, START + first_day * DAY + i * 2 * STEP, 1e-5)
        for i in range(len(moves) * 3)
    ]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series


def _lane(series, *, tradable: bool = True) -> learned.Lane:
    months = {panel.month_start(START + d * DAY) for d in range(DAYS)} if tradable else ()
    return learned.Lane(panel.Coin(series, frozenset(months)))


def _trending(symbols, effect: float, seed: int, days: int = DAYS) -> list:
    """Coins that go on in the direction of their own last days by `effect` a day."""

    rng = random.Random(seed)
    market = [rng.gauss(0, 0.03) for _ in range(days)]
    series = []
    for n, symbol in enumerate(symbols):
        own, strength, moves = random.Random(1000 * seed + n), 0.0, []
        for day in range(days):
            excess = effect * max(-2.0, min(2.0, strength)) + own.gauss(0, 0.04)
            strength = 0.95 * strength + excess / 0.04 * math.sqrt(1 - 0.95**2)
            moves.append(market[day] + excess)
        series.append(_coin(symbol, moves, n))
    return series


class SignalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.series = _trending(["A"], 0.0, 3, 260)[0]
        cls.columns = dict(zip(learned.SIGNALS, learned.signals(cls.series.candles), strict=True))
        cls.close = [cls.series.candles[i].close for i in range(5, 260 * 6, 6)]

    def test_there_are_28_signals_with_one_value_for_each_day(self) -> None:
        self.assertEqual(len(learned.SIGNALS), 28)
        self.assertEqual({len(column) for column in self.columns.values()}, {260})
        for name, column in self.columns.items():
            self.assertIsNotNone(column[-1], name)
        self.assertIsNone(self.columns["price_average_200"][198])
        self.assertIsNotNone(self.columns["price_average_200"][199])

    def test_the_signals_follow_their_definitions(self) -> None:
        last, close = -1, self.close
        window = close[-20:]
        mean, spread = statistics.fmean(window), statistics.pstdev(window)
        expected = {
            "price_average_5": statistics.fmean(close[-5:]) / close[-1],
            "bollinger_low": (mean - 2 * spread) / close[-1],
            "bollinger_middle": mean / close[-1],
            "bollinger_high": (mean + 2 * spread) / close[-1],
            "bollinger_width": 4 * spread / mean,
        }
        for name, value in expected.items():
            self.assertAlmostEqual(self.columns[name][last], value)
        bars = self.series.candles[-14 * 6:]
        high, low = max(c.high for c in bars), min(c.low for c in bars)
        self.assertAlmostEqual(
            self.columns["stochastic_k_14"][last], (close[-1] - low) / (high - low))
        self.assertAlmostEqual(
            self.columns["stochastic_d_3"][last],
            statistics.fmean(self.columns["stochastic_k_14"][-3:]))
        for name in ("stochastic_k_14", "stochastic_rsi_14"):
            self.assertTrue(all(0 <= v <= 1 for v in self.columns[name] if v is not None))
        self.assertLessEqual(abs(self.columns["chaikin_money_flow_20"][last]), 1)

    def test_a_flat_market_gives_no_signal_and_no_error(self) -> None:
        flat = [replace(c, open=5.0, high=5.0, low=5.0, close=5.0) for c in self.series.candles]
        columns = dict(zip(learned.SIGNALS, learned.signals(flat), strict=True))
        for name in ("stochastic_k_14", "stochastic_rsi_14", "cci_20"):
            self.assertIsNone(columns[name][-1])
        self.assertEqual(columns["bollinger_width"][-1], 0)

    def test_only_closed_days_are_known_at_an_open(self) -> None:
        cut, day = 200, FIRST + 200
        candles = self.series.candles
        changed = [
            c if i < cut * 6 else replace(c, high=c.high * 3, close=c.close * 2, volume=9e9)
            for i, c in enumerate(candles)
        ]
        other = _lane(replace(self.series, candles=tuple(changed)))
        self.assertEqual(_lane(self.series).known(day), other.known(day))
        self.assertNotEqual(_lane(self.series).known(day + 1), other.known(day + 1))

    def test_a_week_ends_early_when_the_coin_stops(self) -> None:
        lane, opens = _lane(self.series), [c.open for c in self.series.candles[::6]]
        self.assertAlmostEqual(lane.week(FIRST + 100), opens[107] / opens[100] - 1)
        self.assertAlmostEqual(lane.week(FIRST + 257), self.close[-1] / opens[257] - 1)


class LearningTests(unittest.TestCase):
    def test_ranks_are_even_and_a_missing_value_gets_the_middle(self) -> None:
        self.assertEqual(learned.ranks([3.0, 1.0, 2.0]), [0.5, -0.5, 0.0])
        self.assertEqual(learned.ranks([1.0, None, 9.0, 9.0]), [-0.5, 0.0, 0.25, 0.25])
        self.assertEqual(learned.ranks([None, 4.0]), [0.0, 0.0])
        self.assertEqual(learned.ranks([7.0] * 4), [0.0] * 4)

    def test_extreme_returns_are_cut_for_the_learning(self) -> None:
        values = [n / 1000 for n in range(-100, 100)] + [50.0]
        cut = learned.truncated(values, 0.005)
        self.assertEqual(cut[1:-1], values[1:-1])
        self.assertAlmostEqual(cut[-1], 0.099)
        self.assertAlmostEqual(cut[0], -0.099)
        self.assertEqual(learned.truncated(values, 0.0), values)

    def _problem(self, seed: int, size: int = 12):
        rng = random.Random(seed)
        rows = []
        for _ in range(400):
            base = [rng.gauss(0, 1) for _ in range(3)]
            row = [base[j % 3] + rng.gauss(0, 0.4) for j in range(size)]
            rows.append([*row[:-1], row[0]])  # Two signals are the same, as in the paper.
        returns = [0.15 * row[1] - 0.1 * row[2] + rng.gauss(0, 1) for row in rows]
        columns = list(zip(*rows, strict=True))
        scale = [math.sqrt(statistics.fmean(v * v for v in c)) for c in columns]
        together = [
            [statistics.fmean(a * b for a, b in zip(x, y)) / s / t for y, t in zip(columns, scale)]
            for x, s in zip(columns, scale)
        ]
        target = [
            statistics.fmean(a * r for a, r in zip(c, returns)) / s
            for c, s in zip(columns, scale)
        ]
        return together, target, statistics.fmean(r * r for r in returns)

    def test_the_weights_meet_the_conditions_of_an_exact_solution(self) -> None:
        for seed in range(8):
            together, target, _ = self._problem(seed)
            weights = [0.0] * len(target)
            for penalty in (0.2, 0.05, 0.01, 0.001):
                weights = learned._weights(together, target, penalty / 2, penalty / 2, weights)
                for j, weight in enumerate(weights):
                    slope = (
                        target[j] - penalty / 2 * (1 + weight)
                        - sum(a * w for a, w in zip(together[j], weights))
                    )
                    self.assertGreaterEqual(weight, 0)
                    # No change of a held weight helps, and no other weight wants to rise.
                    self.assertLess(abs(slope) if weight else slope, 1e-9)

    def test_the_net_keeps_useful_forecasts_only(self) -> None:
        together, target, variance = self._problem(1)
        weights = learned.elastic_net(together, target, variance, 400, MODEL)
        self.assertGreater(sum(weights[1::3]), 0)
        self.assertEqual(sum(weights[2::3]), 0)  # They would need a weight below zero.
        nothing = learned.elastic_net(together, [-1.0] * 12, variance, 400, MODEL)
        self.assertEqual(nothing, [0.0] * 12)
        weak = [1e-4 * abs(t) for t in target]
        self.assertEqual(sum(learned.elastic_net(together, weak, variance, 400, MODEL)), 0)

    def test_the_model_finds_the_signal_and_its_direction(self) -> None:
        rng, lessons = random.Random(4), []
        for _ in range(30):
            columns = [learned.ranks([rng.random() for _ in range(40)]) for _ in range(5)]
            returns = [-0.1 * a + rng.gauss(0, 0.05) for a in columns[2]]
            lessons.append(learned.lesson(columns, returns))
        model = learned.learn(lessons, MODEL)
        self.assertLess(model[2], 0)
        self.assertAlmostEqual(model[2] * len(model), -0.1, delta=0.02)
        self.assertGreater(abs(model[2]), 5 * max((abs(w) for j, w in model.items() if j != 2),
                                                  default=0.0))
        # A signal needs enough weeks. Without them it is not used.
        self.assertEqual(learned.learn(lessons[:25], MODEL), {})


class MarketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.series = _trending([f"C{n:02d}" for n in range(24)], 0.008, 7, 160)
        cls.days = range(FIRST + 110, FIRST + 160)

    def _market(self, series, days=None) -> learned.Market:
        return learned.Market([_lane(s) for s in series], QUICK, days or self.days)

    def test_later_prices_change_no_earlier_ranking(self) -> None:
        cut = 135
        changed = [
            replace(s, candles=tuple(
                c if i < cut * 6 else replace(
                    c, open=c.open * f, high=c.high * f, low=c.low * f, close=c.close * f)
                for i, c in enumerate(s.candles)))
            for f, s in zip((1 + n % 3 / 4 for n in range(24)), self.series)
        ]
        first, second = self._market(self.series), self._market(changed)
        for day in range(self.days.start, FIRST + cut):
            self.assertEqual(first.scores[day], second.scores[day])
        self.assertNotEqual(first.scores[FIRST + cut + 1], second.scores[FIRST + cut + 1])

    def test_a_later_start_gives_the_same_ranking(self) -> None:
        late = range(FIRST + 140, FIRST + 160)
        first, second = self._market(self.series), self._market(self.series, late)
        for day in late:
            self.assertEqual(first.ranked(day, 56), second.ranked(day, 56))

    def test_new_coins_teach_but_are_never_ranked(self) -> None:
        lanes = [_lane(s, tradable=n >= 4) for n, s in enumerate(self.series)]
        market = learned.Market(lanes, QUICK, self.days)
        day = self.days.stop - 1
        self.assertEqual(sorted(market.ranked(day, 56)), list(range(4, 24)))
        alone = learned.Market(lanes[4:], QUICK, self.days)
        self.assertNotEqual(market.models[day], alone.models[day])

    def test_there_is_no_position_before_the_model_has_learned(self) -> None:
        early = range(FIRST + 60, FIRST + 100)
        market = self._market(self.series, early)
        # Fifty days of history, then four weeks that are over.
        self.assertEqual(min(market.models), FIRST + 50 + 28)
        long, short = market.sides(pairs.Setting("x", 56, 0.2))
        self.assertEqual((long[17], short[17]), ({}, {}))
        self.assertAlmostEqual(sum(long[-1].values()), 0.5)
        self.assertAlmostEqual(sum(short[-1].values()), -0.5)
        self.assertEqual(market.summary()["days_before_enough_training"], 18)
        with self.assertRaises(pairs.CoinLongShortError):
            market.ranked(early.start, 364)


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.plan = _script().load_plan("config/learned_rank_plan_v0_1.json")
        cls.symbols = [c["symbol"] for c in cls.plan["data"]["coins"]][:36]

    def _evaluate(self, effect: float):
        return learned.evaluate(
            series=_trending(self.symbols, effect, 5),
            proposal=self.plan,
            registry_config={},
            edge_policy=_load(self.plan["decision"]["edge_policy"]),
            strategy_config={},
        )

    def test_a_lasting_pattern_passes_and_noise_does_not(self) -> None:
        good = self._evaluate(0.006)
        result = good["result"]
        self.assertEqual(good["outcome"], "PIONEX_CLOSED_YEAR_TEST", result["checks"])
        self.assertEqual(good["schema"], "qookey-learned-rank-report-v0.1")
        self.assertAlmostEqual(result["alpha_used"], 0.05 / 9)
        self.assertLess(abs(result["market_beta"]), 0.1)
        self.assertLessEqual(result["average_exposure"]["both_sides"], 1.0)
        self.assertFalse(any(good["authority"].values()))
        self.assertEqual(set(good["model"]["share_of_days_kept"]), set(learned.SIGNALS))
        self.assertGreater(good["model"]["average_number_of_kept_signals"], 0)
        self.assertEqual(self._evaluate(0.0)["outcome"], "REJECT")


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
        (setting,) = learned.settings(self.plan)
        self.assertEqual((setting.lookback_days, setting.side_share), (364, 0.2))
        self.assertEqual(setting.lookback_days, 7 * MODEL["training_weeks"])
        earlier = _load("config/coin_long_short_plan_v0_1.json")
        self.assertEqual(PLAN["limits"], earlier["limits"])
        self.assertEqual({k: v for k, v in PLAN["rules"].items() if k != "model"},
                         earlier["rules"])

    def test_every_earlier_version_on_these_years_is_counted(self) -> None:
        before = _load("config/funding_rank_plan_v0_1.json")["trial_budget"]
        used = before["used_before"] + before["used_by_this_plan"]
        self.assertEqual(self.plan["trial_budget"]["used_before"], used)
        self.assertEqual(self.plan["strategy"]["versions_on_these_years"], used + 1)

    def test_the_workflow_script_runs_the_plan(self) -> None:
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        coins = _trending([c["symbol"] for c in self.plan["data"]["coins"]][:12], 0.0, 2)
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
