from __future__ import annotations

import ast
import unittest
from pathlib import Path

from crypto_autopilot.research import forecast_bands_v0_1 as bands
from crypto_autopilot.research.ai_lab_v0_1 import Sample
from crypto_autopilot.research.forecast_bands_v0_1 import Candle

STEP = 60_000
DELAY = 1_000


def series(closes: list[float]) -> tuple[Sample, ...]:
    return tuple(Sample(i * STEP, i * STEP + DELAY, c) for i, c in enumerate(closes))


def row(mean: float, low: float, middle: float, high: float) -> tuple[float, ...]:
    return (mean, *[low] * 4, middle, *[high] * 4)


def evaluate(closes, forecaster, *, window=2, horizons=(1,), as_of=None, regimes=None):
    return bands.evaluate_bands(
        series(closes), forecaster, interval_ms=STEP, window=window, horizons=horizons,
        as_of_ms=len(closes) * STEP if as_of is None else as_of,
        regimes=regimes or ("ALL",) * len(closes))


class BandRowTests(unittest.TestCase):
    def test_mean_comes_before_the_nine_quantiles(self) -> None:
        band = bands.read_band((104.0, 91.0, 92.0, 93.0, 94.0, 95.0, 96.0, 97.0, 98.0, 99.0))
        self.assertEqual(band, bands.Band(mean=104.0, p10=91.0, p50=95.0, p90=99.0))

    def test_wrong_column_order_or_values_are_rejected(self) -> None:
        levels = tuple(float(v) for v in range(91, 100))
        for changed in (levels, (*levels, 95.0), (95.0, *reversed(levels)), [95.0, *levels],
                        (float("nan"), *levels), (95.0, *levels[:-1], float("inf")),
                        (95.0, -1.0, *levels[1:])):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                bands.read_band(changed)


class BandEvaluationTests(unittest.TestCase):
    def test_hand_calculated_scores(self) -> None:
        # Targets 100, 120 and 100 from origins 100, 100 and 120.
        result = evaluate([100.0, 100.0, 100.0, 120.0, 100.0],
                          lambda history, horizons: (row(110.0, 90.0, 100.0, 110.0),))
        score = result["horizons"][1]["all"]
        self.assertEqual((result["origins"], score["scored"], score["not_due"]), (4, 3, 1))
        self.assertEqual((score["inside"], score["failed"]), (2, 0))
        self.assertAlmostEqual(score["coverage"], 2 / 3)
        self.assertAlmostEqual(score["mae"], 10.0)
        self.assertAlmostEqual(score["last_close_mae"], 40 / 3)
        self.assertAlmostEqual(score["direction_accuracy"], 2 / 3)
        self.assertAlmostEqual(score["mean_width"], 20.0)
        self.assertAlmostEqual(score["quantile_loss"]["p10"], (1 + 3 + 1) / 3)
        self.assertAlmostEqual(score["quantile_loss"]["p50"], 10 / 3)
        self.assertAlmostEqual(score["quantile_loss"]["p90"], (1 + 9 + 1) / 3)

    def test_later_prices_never_reach_the_forecaster(self) -> None:
        def record(calls):
            def forecaster(history, horizons):
                calls.append(history)
                return bands.last_close_band(history, horizons)
            return forecaster

        first, second = [], []
        closes = [100.0 + i % 7 for i in range(40)]
        evaluate(closes, record(first), window=20, horizons=(1, 4))
        evaluate([*closes[:30], *[900.0] * 10], record(second), window=20, horizons=(1, 4))
        # The first eleven origins end at sample 29, before the first change.
        self.assertEqual(first[:11], second[:11])
        self.assertNotEqual(first[11], second[11])
        self.assertTrue(all(len(history) == 20 for history in first))

    def test_target_published_after_the_cutoff_is_not_scored(self) -> None:
        closes = [100.0, 101.0, 102.0, 103.0]
        flat = lambda history, horizons: (row(100.0, 90.0, 100.0, 110.0),)  # noqa: E731
        published = 3 * STEP + DELAY
        before = evaluate(closes, flat, as_of=published - 1)
        after = evaluate(closes, flat, as_of=published)
        self.assertEqual((before["origins"], before["horizons"][1]["all"]["scored"]), (2, 1))
        self.assertEqual((after["origins"], after["horizons"][1]["all"]["scored"]), (3, 2))
        self.assertEqual(before["horizons"][1]["all"]["not_due"], 1)

    def test_failures_stay_in_the_result(self) -> None:
        replies = iter([None, (1.0, 2.0), row(100.0, 110.0, 100.0, 90.0),
                        row(100.0, 90.0, 100.0, 110.0), None])
        result = evaluate([100.0] * 6, lambda history, horizons: (next(replies),))
        score = result["horizons"][1]["all"]
        self.assertEqual((score["scored"], score["failed"], score["not_due"]), (1, 3, 1))
        self.assertEqual(result["failure_reasons"], {
            "expected the mean and nine quantiles": 1, "no forecast": 1,
            "quantiles out of order": 1})
        empty = evaluate([100.0] * 4, lambda history, horizons: (None,))["horizons"][1]["all"]
        self.assertEqual((empty["scored"], empty["failed"]), (0, 2))
        self.assertIsNone(empty["coverage"])
        self.assertIsNone(empty["mae"])

    def test_horizons_and_regimes_are_reported_separately(self) -> None:
        regimes = ("A", "A", "A", "B", "B", "B")
        result = evaluate([100.0, 100.0, 100.0, 100.0, 150.0, 150.0],
                          lambda history, horizons: (row(100.0, 90.0, 100.0, 110.0),) * 2,
                          horizons=(1, 2), regimes=regimes)
        near, far = result["horizons"][1], result["horizons"][2]
        self.assertEqual(near["by_regime"]["A"]["coverage"], 1.0)
        self.assertEqual(near["by_regime"]["B"]["coverage"], 0.0)
        self.assertEqual(near["all"]["coverage"], 0.5)
        self.assertEqual((far["all"]["scored"], far["all"]["not_due"]), (3, 2))
        self.assertEqual(far["by_regime"]["A"]["inside"], 1)

    def test_last_close_baseline_on_a_known_trend(self) -> None:
        result = evaluate([100.0 + i for i in range(40)], bands.last_close_band,
                          window=20, horizons=(1, 5, 12))
        for horizon in (1, 5):
            score = result["horizons"][horizon]["all"]
            self.assertEqual((score["coverage"], score["mean_width"]), (1.0, 0.0))
            self.assertEqual((score["mae"], score["last_close_mae"]), (horizon, horizon))
            self.assertEqual(score["quantile_loss"], {"p10": 0.0, "p50": 0.0, "p90": 0.0})
        # Twenty closes hold only eight moves of twelve bars.
        self.assertEqual(result["horizons"][12]["all"]["scored"], 0)
        self.assertEqual(result["failure_reasons"], {"no forecast": 9})

    def test_incomplete_input_stops_the_run(self) -> None:
        good = [100.0] * 6
        flat = lambda history, horizons: (row(100.0, 90.0, 100.0, 110.0),)  # noqa: E731
        for changes in ({"horizons": ()}, {"horizons": (2, 1)}, {"horizons": (0,)},
                        {"horizons": (97,)}, {"window": 1}, {"window": 6},
                        {"regimes": ("A",)}, {"as_of": 0}, {"horizons": (1, 2)}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                evaluate(good, flat, **changes)
        gap = (*series(good)[:3], *series(good)[4:])
        with self.assertRaises(ValueError):
            bands.evaluate_bands(gap, flat, interval_ms=STEP, window=2, horizons=(1,),
                                 as_of_ms=6 * STEP, regimes=("A",) * 5)


class CandlePathTests(unittest.TestCase):
    def test_impossible_candles_are_named(self) -> None:
        for candle, problem in (
            (Candle(10, 12, 9, 11), None),
            (Candle(10, 12, 9, 11, 0.0), None),
            (Candle(10, 10.5, 9, 11), "HIGH_BELOW_BODY"),
            (Candle(10, 12, 10.5, 11), "LOW_ABOVE_BODY"),
            (Candle(10, float("inf"), 9, 11), "INVALID_PRICE"),
            (Candle(10, 12, 9, 11, -1.0), "INVALID_VOLUME"),
            (Candle(10, 12, 9, 11, float("nan")), "INVALID_VOLUME"),
        ):
            with self.subTest(candle=candle):
                self.assertEqual(bands.candle_problem(candle), problem)

    def test_missing_volume_is_not_zero_volume(self) -> None:
        history = bands.candle_history((Candle(10, 12, 9, 11, 0.0), Candle(11, 12, 10, 11)))
        self.assertEqual(history["missing_volume"], (1,))
        self.assertIs(history["volume_complete"], False)
        self.assertIsNone(history["candles"][1].volume)
        self.assertEqual(history["candles"][0].volume, 0.0)
        with self.assertRaisesRegex(ValueError, "candle 0: HIGH_BELOW_BODY"):
            bands.candle_history((Candle(10, 10, 9, 11),))

    def test_invalid_paths_are_counted_and_never_called_an_interval(self) -> None:
        actual = (Candle(100, 111, 99, 110), Candle(110, 121, 109, 120))
        up = (Candle(100, 106, 99, 105), Candle(105, 126, 104, 125))
        down = (Candle(100, 101, 89, 90), Candle(90, 96, 89, 95))
        broken = (Candle(100, 90, 89, 95), Candle(95, 96, 94, 95))
        result = bands.evaluate_paths((up, down, broken, up[:1]), actual, origin_close=100.0)
        self.assertEqual((result["generated_paths"], result["valid_paths"],
                          result["failed_paths"]), (4, 2, 2))
        self.assertEqual(result["failure_reasons"], {"HIGH_BELOW_BODY": 1, "WRONG_LENGTH": 1})
        self.assertEqual([step["mae"] for step in result["steps"]], [12.5, 15.0])
        self.assertEqual([step["last_close_mae"] for step in result["steps"]], [10.0, 20.0])
        self.assertEqual([step["direction_accuracy"] for step in result["steps"]], [0.5, 0.5])
        self.assertIsNone(result["probability_interval"])
        self.assertEqual(result["independent_market_samples"], 1)
        none = bands.evaluate_paths((broken,), actual, origin_close=100.0)
        self.assertEqual((none["valid_paths"], none["steps"][0]["mae"]), (0, None))


class IsolationTests(unittest.TestCase):
    def test_module_has_no_provider_file_or_account_access(self) -> None:
        tree = ast.parse(Path(bands.__file__).read_text(encoding="utf-8"))
        imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import)
                    for alias in node.names}
        imported |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        self.assertEqual(imported, {
            "__future__", "math", "collections", "collections.abc", "dataclasses", "statistics",
            "crypto_autopilot.research.ai_lab_v0_1"})
        result = evaluate([100.0] * 4, lambda history, horizons: (None,))
        self.assertEqual(result["scope"], "SYNTHETIC_RESEARCH_ONLY")
        self.assertIs(result["execution_verified"], False)


if __name__ == "__main__":
    unittest.main()
