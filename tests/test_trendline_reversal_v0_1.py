from __future__ import annotations

import dataclasses
import importlib.util
import json
import math
import random
import unittest
from pathlib import Path

from crypto_autopilot.models import Candle
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research import trendline_reversal_v0_1 as reversal

ROOT = Path(__file__).resolve().parents[1]
START = shared.utc_ms("2024-01-01T00:00:00Z")
PLAN = "config/trendline_reversal_research_plan_v0_1.json"
RUN = "trendline-reversal-v0-1"


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"scripts/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _series(closes) -> shared.SymbolSeries:
    closes = closes + [closes[-1]] * (-len(closes) % 96)
    candles = (
        Candle(START + i * shared.STEP_MS, close, close + 0.05, close - 0.05, close, 1.0)
        for i, close in enumerate(closes)
    )
    return shared.SymbolSeries("BTCUSDT", tuple(candles), ())


def _noise(days: int) -> shared.SymbolSeries:
    rng, level, closes = random.Random(7), 0.0, []
    for _ in range(days * 96):
        level += rng.gauss(0, 0.004)
        closes.append(100 * math.exp(level))
    return _series(closes)


def _days(seed: int, days: int = 400) -> shared.SymbolSeries:
    """4H candles, as the all-coin plan supplies them."""

    rng, price, candles = random.Random(seed), 100.0, []
    for i in range(days * 6):
        before, price = price, price * math.exp(rng.gauss(0, 0.02))
        # Wicks differ in length, because equal highs or lows are no swing points.
        high = max(before, price) * (1 + 0.008 * rng.random())
        low = min(before, price) * (1 - 0.008 * rng.random())
        candles.append(Candle(START + i * panel.STEP_MS, before, high, low, price, 1_000.0))
    return shared.SymbolSeries(f"C{seed}", tuple(candles), (), panel.STEP_MS)


def _steps(start: float, *moves: tuple[float, int]) -> list[float]:
    closes = [start]
    for move, count in moves:
        closes += [closes[-1] + move * n for n in range(1, count + 1)]
    return closes


def _choppy(start: float, end: float) -> list[float]:
    """Two down, one up, until the end price is the lowest."""

    closes, last = [], start
    while last - 2 > end:
        closes += [last - 2, last - 1]
        last -= 1
    return [*closes, end]


class TrendlineReversalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = _script("run_trend_family_evaluation_v0_1").load_plan(PLAN)
        self.rules = self.plan["rules"]
        self.candidates = reversal.reversal_candidates(self.plan)

    def _candidate(self, family: str, extension: float):
        """The candidate with three swing bars, on 15M bars to keep the examples short."""

        found = next(
            c
            for c in self.candidates
            if c.family == family
            and dict(c.parameters) == {"swing_bars": 3, "target_extension": extension}
        )
        return dataclasses.replace(found, horizon="INTRADAY")

    def _falling(self, *after, second_high: float = 98.0, second_low: float = 78.0):
        """Highs at 110 and second_high, lows at 80 and second_low, then a recovery."""

        first = _steps(125, (-1, 20), (1, 5), (-3, 10), ((second_high - 80) / 9, 9))
        # The second decline is choppy, so RSI ends higher than after the first one.
        return _series([*first, *_choppy(first[-1], second_low), *after])

    def _plans(self, series, family: str = reversal.REVERSAL, extension: float = 1.0):
        return reversal.build_plans(series, self._candidate(family, extension), self.rules)

    def test_a_close_above_the_line_buys_with_the_low_as_stop(self) -> None:
        series = self._falling(*[78.0 + 1.5 * n for n in range(1, 21)])
        (plan,) = self._plans(series)
        bar = next(c for c in series.candles if c.time_ms == plan.signal_time_ms)
        # The low counts from the third bar after it.
        self.assertAlmostEqual(bar.close, 82.5)
        self.assertAlmostEqual(plan.stop_price, 77.95)
        self.assertAlmostEqual(plan.target_price, bar.close * 110.05 / 77.95)
        (near,) = self._plans(series, extension=0.786)
        self.assertLess(near.target_price, plan.target_price)
        self.assertEqual(near.stop_price, plan.stop_price)

    def test_the_line_must_be_broken(self) -> None:
        recovery = [78.0 + 1.5 * n for n in range(1, 21)]
        under = self._falling(*recovery[:10], second_high=108.0)
        self.assertEqual(self._plans(under, reversal.CONTROL), ())
        above = self._falling(*recovery, second_high=108.0)
        self.assertEqual(len(self._plans(above, reversal.CONTROL)), 1)

    def test_only_the_control_trades_without_divergence(self) -> None:
        # A choppy first decline and a steep second one: a lower low with a lower RSI.
        first = _steps(125, (-1, 20), (1, 5))
        first += _choppy(110, 95)
        series = _series([*first, *_steps(95, (1, 5), (-3, 12), (3, 12))[1:]])
        self.assertEqual(self._plans(series), ())
        self.assertEqual(len(self._plans(series, reversal.CONTROL)), 1)

    def test_a_higher_low_is_not_a_setup(self) -> None:
        series = self._falling(*[84.0 + 1.5 * n for n in range(1, 21)], second_low=84.0)
        self.assertEqual(self._plans(series, reversal.CONTROL), ())

    def test_the_last_low_must_follow_the_second_high(self) -> None:
        # Price is back above the line before a new low has formed after the high at 98.
        series = _series(_steps(125, (-1, 20), (1, 5), (-3, 10), (2, 9), (-0.5, 4), (0.5, 20)))
        self.assertEqual(self._plans(series, reversal.CONTROL), ())

    def test_later_prices_never_change_earlier_plans(self) -> None:
        full = _noise(60)
        early = shared._until(full, START + 30 * shared.DAY_MS)
        seen = 0
        for candidate in self.candidates:
            for horizon in ("INTRADAY", "SWING"):
                item = dataclasses.replace(candidate, horizon=horizon)
                before = reversal.build_plans(early, item, self.rules)
                after = reversal.build_plans(full, item, self.rules)
                seen += len(before)
                self.assertEqual(before, after[: len(before)])
                later = [p.signal_time_ms for p in after[len(before) :]]
                self.assertTrue(all(time >= early.candles[-1].time_ms for time in later))
        self.assertGreater(seen, 0)

    def test_4h_candles_give_the_same_4h_plans_and_whole_day_signals(self) -> None:
        series = _noise(120)
        coarse = shared.SymbolSeries(
            series.symbol, shared.aggregate(series.candles, 16), (), panel.STEP_MS
        )
        rules = {**self.rules, "horizon_intervals": {"SWING": "4h", "POSITION": "1d"}}
        candidate = next(c for c in self.candidates if c.family == reversal.CONTROL)
        fine, same = (reversal.build_plans(s, candidate, rules) for s in (series, coarse))
        self.assertTrue(fine)
        self.assertEqual(
            [(p.plan_id, p.stop_price, p.target_price) for p in fine],
            [(p.plan_id, p.stop_price, p.target_price) for p in same],
        )
        # Both signals end at the same moment: the close of the 4H bar.
        self.assertEqual(
            [p.signal_time_ms + shared.STEP_MS for p in fine],
            [p.signal_time_ms + panel.STEP_MS for p in same],
        )
        daily = dataclasses.replace(candidate, horizon="POSITION")
        found = [p for n in range(20) for p in reversal.build_plans(_days(n), daily, rules)]
        self.assertTrue(found)
        self.assertEqual({(p.signal_time_ms + panel.STEP_MS) % shared.DAY_MS for p in found}, {0})

    def test_every_candidate_has_a_control_and_two_neighbors(self) -> None:
        groups = {
            family: [c for c in self.candidates if c.family == family]
            for family in (reversal.REVERSAL, reversal.CONTROL)
        }
        self.assertEqual(
            *([(c.horizon, c.parameters) for c in members] for members in groups.values())
        )
        for candidate in groups[reversal.REVERSAL]:
            self.assertEqual(len(shared._neighbors(groups[reversal.REVERSAL], candidate)), 2)


class PlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = _load(PLAN)

    def test_the_plan_cannot_run_yet(self) -> None:
        script = _script("run_trend_family_evaluation_v0_1")
        self.assertFalse(any(self.plan["authority"].values()))
        self.assertNotIn(PLAN, [path for path, _ in script.PLANS.values()])
        with self.assertRaises(script.NotAuthorizedError):
            script.require_authority(self.plan, {})

    def test_enough_symbols_for_thirty_trades_a_year(self) -> None:
        rates = self.plan["synthetic_check"]["trades_per_symbol_and_year"]
        policy = _load(_load(self.plan["shared_plan"])["selection"]["policy"])
        needed = policy["eligibility"]["minimum_realized_trades_per_fold"]
        self.assertEqual([int(n) for n in rates], self.plan["parameters"]["swing_bars"])
        symbols = self.plan["data_requirements"]["minimum_symbols"]
        self.assertGreater(min(rates.values()) * symbols, needed)
        self.assertLess(max(rates.values()) * 3, needed)

    def test_the_video_analysis_meets_the_intake_contract(self) -> None:
        analysis = _load(self.plan["source_analysis"])
        _script("build_video_strategy_candidate_v0_1").validate_analysis(analysis)
        self.assertFalse(analysis["reading_method"]["notebooklm_used"])
        self.assertEqual(analysis["claimed_metrics"], [])
        for item in analysis["evidence"]:
            self.assertTrue(item["source_locator"].startswith("https://www.youtube.com/watch?v="))


class AllCoinRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script("run_trend_family_evaluation_v0_1")
        cls.path, evaluate = cls.script.PLANS[RUN]
        assert evaluate is reversal.evaluate
        cls.plan = cls.script.load_plan(cls.path)
        cls.shared = _load(cls.plan["shared_plan"])

    def _evaluate(self, coins: int = 2, days: int = 420):
        plan, series = self.plan, []
        start = shared.utc_ms("2023-01-01T00:00:00Z") - START
        for n, symbol in enumerate(plan["data"]["symbols"][:coins]):
            item = _days(n, days)
            moved = (
                dataclasses.replace(c, time_ms=c.time_ms + start, volume=1e6) for c in item.candles
            )
            series.append(shared.SymbolSeries(symbol, tuple(moved), (), panel.STEP_MS))
        return reversal.evaluate(
            series=series,
            load_delisted=lambda: [],
            proposal=plan,
            registry_config=_load("config/strategy_research_loop_v0_1.json"),
            selection_policy=_load(plan["selection"]["policy"]),
            edge_policy=_load(plan["decision"]["edge_policy"]),
            strategy_config=_load(plan["rules"]["risk_config"]),
        )

    def test_the_rules_are_those_of_the_strategy_plan(self) -> None:
        strategy, own = _load(self.plan["strategy_plan"]), _load(self.path)
        for name in ("parameters", "control_parameters"):
            self.assertEqual(own[name], strategy[name])
        for name, value in own["rules"].items():
            self.assertEqual(value, strategy["rules"][name])

    def test_data_costs_and_gates_come_from_the_all_coin_plan(self) -> None:
        names = ("data", "partitions", "eligibility", "costs_bps_per_side", "breadth_gate")
        for name in (*names, "delisted_check", "selection", "decision", "trial_registry"):
            self.assertEqual(self.plan[name], self.shared[name])
        for name, value in self.shared["rules"].items():
            self.assertEqual(self.plan["rules"][name], value)

    def test_every_trial_on_this_history_is_counted(self) -> None:
        count = self.plan["candidate_count"]
        own = reversal.reversal_candidates(self.plan)
        self.assertEqual(len({c.candidate_id for c in own}), count["reversal"] + count["control"])
        self.assertEqual({c.horizon for c in own}, set(self.plan["horizons"]))
        self.assertEqual(count["earlier_plan"], self.shared["candidate_count"])
        self.assertEqual(count["earlier_plan"] + len(own), count["trials_including_earlier_plan"])
        self.assertLessEqual(
            count["trials_including_earlier_plan"], self.shared["trial_budget"]["maximum_trials"]
        )

    def test_controls_and_earlier_families_are_never_selected(self) -> None:
        report = self._evaluate()
        self.assertEqual(report["trial_count"], 80)
        self.assertEqual(set(report["comparison"]), {"SWING", "POSITION"})
        for name, group in report["groups"].items():
            compared = group["selection"]["status"] == "COMPARISON_ONLY"
            self.assertEqual(compared, not name.startswith("trendline_reversal:"))
            if name.startswith(reversal.REVERSAL):
                self.assertGreater(max(c["total_trades"] for c in group["candidates"].values()), 0)
        self.assertEqual(report["schema"], "qookey-trendline-reversal-evaluation-report-v0.1")
        self.assertFalse(any(report["authority"].values()))

    def test_divergence_must_help_in_every_year(self) -> None:
        def groups(returns):
            return {
                f"{family}:SWING": {"candidates": {"a": {"fold_return_pct": values}}}
                for family, values in ((reversal.REVERSAL, returns), (reversal.CONTROL, [1.0, 1.0]))
            }

        better = reversal.compare_with_controls(groups([2.0, 1.5]), "SWING")
        mixed = reversal.compare_with_controls(groups([9.0, 0.5]), "SWING")
        self.assertTrue(better["divergence_adds_value"])
        self.assertFalse(mixed["divergence_adds_value"])

    def test_the_receipt_approves_one_paper_free_run(self) -> None:
        allowed = {"execution_authorized", "provider_access_authorized", "workflow_created"}
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(granted, allowed)
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        self.assertIn("real_money_order", receipt["not_authorized"])
        workflow = (ROOT / receipt["workflow"]).read_text(encoding="utf-8")
        self.assertIn(f"- {RUN}\n", workflow)


if __name__ == "__main__":
    unittest.main()
