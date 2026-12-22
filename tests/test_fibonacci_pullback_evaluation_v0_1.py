from __future__ import annotations

import importlib.util
import json
import math
import random
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from crypto_autopilot.models import Candle
from crypto_autopilot.research import fibonacci_pullback_evaluation_v0_1 as pullback
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

ROOT = Path(__file__).resolve().parents[1]
START = shared.utc_ms("2024-01-01T00:00:00Z")


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _script():
    path = ROOT / "scripts/run_trend_family_evaluation_v0_1.py"
    spec = importlib.util.spec_from_file_location("run_trend_family_evaluation_v0_1", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _series(closes, symbol="BTCUSDT") -> shared.SymbolSeries:
    closes = closes + [closes[-1]] * (-len(closes) % 96)
    candles, before = [], closes[0]
    for i, close in enumerate(closes):
        high, low = max(before, close) + 0.05, min(before, close) - 0.05
        candles.append(Candle(START + i * shared.STEP_MS, before, high, low, close, 1.0))
        before = close
    return shared.SymbolSeries(symbol, tuple(candles), ())


def _noise(days: int, seed: int = 1, symbol: str = "BTCUSDT") -> shared.SymbolSeries:
    rng = random.Random(seed)
    return _series(
        [100 * math.exp(0.08 * math.sin(i / 150) + rng.gauss(0, 0.002)) for i in range(days * 96)],
        symbol,
    )


class FibonacciPullbackTests(unittest.TestCase):
    def setUp(self) -> None:
        script = _script()
        self.plan = script.load_plan(script.PLANS["fibonacci-pullback-v0-1"][0])
        self.rules = self.plan["rules"]
        self.candidates = pullback.pullback_candidates(self.plan)

    def _candidate(self, retracement: float, horizon: str = "INTRADAY"):
        return next(
            c
            for c in self.candidates
            if c.horizon == horizon
            and dict(c.parameters) == {"retracement": retracement, "swing_bars": 3}
        )

    def _leg(self, *after):
        """A swing low near 100, a swing high near 110, then (low, close) bars."""

        closes = [103 - 0.1 * i for i in range(30)] + [100 + 1.0 * i for i in range(11)]
        bars = [(close - 0.05, close) for close in closes] + list(after)
        bars += [bars[-1]] * (-len(bars) % 96)
        return shared.SymbolSeries(
            "BTCUSDT",
            tuple(
                Candle(START + i * shared.STEP_MS, close, close + 0.05, low, close, 1.0)
                for i, (low, close) in enumerate(bars)
            ),
            (),
        )

    def test_the_plan_has_a_control_for_every_shape(self) -> None:
        families = [c.family for c in self.candidates]
        self.assertEqual(families.count(pullback.FIBONACCI), 18)
        self.assertEqual(families.count(pullback.CONTROL), 24)
        self.assertEqual(len({c.candidate_id for c in self.candidates}), 42)

    def test_a_pullback_buys_the_first_close_back_above_the_level(self) -> None:
        # The high at bar 40 counts from bar 43. Bar 44 closes below the 50% level
        # at 105, so bar 45 is the first close back above it. The leg trades once.
        falling = [(108.5, 109), (107.5, 108), (106.5, 107)]
        series = self._leg(*falling, (104.5, 104.8), (104.5, 106), (104.5, 107))
        (plan,) = pullback.build_plans(series, self._candidate(0.5), self.rules)
        self.assertEqual(plan.signal_time_ms, START + 45 * shared.STEP_MS)
        self.assertAlmostEqual(plan.target_price - 106, 2 * (106 - plan.stop_price))
        # The deeper level was never reached.
        self.assertEqual(pullback.build_plans(series, self._candidate(0.7), self.rules), ())

    def test_a_leg_ends_below_its_swing_low(self) -> None:
        falling = [(108.5, 109), (107.5, 108), (106.5, 107)]
        broken = self._leg(*falling, (99, 99.5), (104.5, 106))
        self.assertEqual(pullback.build_plans(broken, self._candidate(0.5), self.rules), ())

    def test_later_prices_never_change_earlier_plans(self) -> None:
        full = _noise(60)
        early = shared._until(full, START + 30 * shared.DAY_MS)
        seen = 0
        for candidate in self.candidates[::5]:
            before = pullback.build_plans(early, candidate, self.rules)
            after = pullback.build_plans(full, candidate, self.rules)
            seen += len(before)
            self.assertEqual(before, after[: len(before)])
            self.assertTrue(
                all(p.signal_time_ms >= early.candles[-1].time_ms for p in after[len(before) :])
            )
        self.assertGreater(seen, 0)

    def test_fibonacci_must_win_every_year(self) -> None:
        def summaries(fibonacci):
            return {
                c.candidate_id: {
                    "fold_return_pct": fibonacci
                    if c.family == pullback.FIBONACCI
                    else [1.0, 1.0, 1.0]
                }
                for c in self.candidates
            }

        better = pullback.compare_levels(self.candidates, summaries([2.0, 2.0, 2.0]))
        mixed = pullback.compare_levels(self.candidates, summaries([9.0, 9.0, 0.5]))
        self.assertTrue(better["fibonacci_adds_value"])
        self.assertFalse(mixed["fibonacci_adds_value"])

    def _evaluate(self, select):
        stamps = [
            datetime.fromtimestamp((START + n * shared.DAY_MS) / 1000, timezone.utc)
            .isoformat()
            .replace("+00:00", "Z")
            for n in (0, 20, 40, 60, 95)
        ]
        self.plan["partitions"] = {
            "update_fold_boundaries_utc": stamps[:4],
            "update_end_exclusive_utc": stamps[3],
            "validation_start_utc": stamps[3],
            "validation_end_exclusive_utc": stamps[4],
        }
        self.plan["candidate_count"]["trials_including_earlier_families"] = 6
        few = [c for c in self.candidates if c.family == pullback.FIBONACCI][:2]
        few += [c for c in self.candidates if c.family == pullback.CONTROL][:2]
        registry = _load("config/strategy_research_loop_v0_1.json")
        earlier = pullback.price.load_trials(self.plan, registry)[:2]
        with (
            mock.patch.object(pullback, "pullback_candidates", return_value=few),
            mock.patch.object(pullback.price, "load_trials", return_value=earlier) as load,
            mock.patch.object(shared, "select_candidate", side_effect=select),
        ):
            report = pullback.evaluate(
                series=[_noise(95, n, s) for n, s in enumerate(self.plan["data"]["symbols"])],
                proposal=self.plan,
                registry_config=registry,
                selection_policy={},
                edge_policy=_load("config/strategy_edge_validation_v0_1.json"),
                strategy_config=_load("config/strategy_v0_1.json"),
            )
        return report, load

    def test_only_fibonacci_candidates_can_be_selected(self) -> None:
        def select(members, rows, policy):
            self.assertEqual({c.family for c in members}, {pullback.FIBONACCI})
            return {"selected_candidate_id": None}

        report, load = self._evaluate(select)
        load.assert_not_called()
        self.assertFalse(report["validation_opened"])
        self.assertEqual(report["outcome"], "REJECT")

    def test_validation_counts_every_earlier_trial(self) -> None:
        def select(members, rows, policy):
            return {"selected_candidate_id": members[0].candidate_id}

        with mock.patch.object(
            shared, "validate_strategy_edge", return_value={"verdict": "REJECT"}
        ) as edge:
            report, _ = self._evaluate(select)
        self.assertEqual(len(edge.call_args.args[0].candidate_ids), 6)
        self.assertEqual(set(report["validation"]), set(self.plan["data"]["symbols"]))
        self.assertEqual(report["outcome"], "REJECT")
        self.assertFalse(any(report["authority"].values()))


if __name__ == "__main__":
    unittest.main()
