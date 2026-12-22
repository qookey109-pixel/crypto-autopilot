from __future__ import annotations

import dataclasses
import importlib.util
import json
import math
import random
import unittest
from pathlib import Path

from crypto_autopilot.models import Candle
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research import trendline_reversal_v0_1 as reversal

ROOT = Path(__file__).resolve().parents[1]
START = shared.utc_ms("2024-01-01T00:00:00Z")
PLAN = "config/trendline_reversal_research_plan_v0_1.json"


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


if __name__ == "__main__":
    unittest.main()
