"""Smoke and leakage checks run through the same public benchmark as future adapters."""
import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from crypto_autopilot.historical import INTERVAL_MS
from crypto_autopilot.models import Candle
from crypto_autopilot.research.ai_lab_v0_1 import Sample, benchmark, compare_windows
from crypto_autopilot.technical import build_technical_series, latest_closed_snapshot


def series(*prices):
    return tuple(Sample(i * 60, i * 60 + 5, v) for i, v in enumerate(prices))


class ForecastLabTests(unittest.TestCase):
    def run_lab(self, data):
        return benchmark(data, interval_ms=60, window=3)

    def test_matched_origins_and_hand_calculated_scores(self):
        rows = series(10, 11, 12, 13, 14)
        result = self.run_lab(rows)
        self.assertEqual(result, json.loads(json.dumps(self.run_lab(rows), allow_nan=False)))
        self.assertEqual(result["scope"], "SYNTHETIC_RESEARCH_ONLY")
        self.assertEqual(set(result["models"]), {"last-close-v1", "window-mean-v1", "linear-trend-v1"})
        for model, error, accuracy in (("last-close-v1", 1, 0), ("window-mean-v1", 2, 0),
                                       ("linear-trend-v1", 0, 1)):
            score = result["models"][model]
            self.assertEqual((score["count"], score["mae"], score["rmse"],
                              score["direction_accuracy"]), (2, error, error, accuracy))
            self.assertEqual([(p["origin_ms"], p["target_ms"]) for p in score["forecasts"]],
                             [(125, 180), (185, 240)])
        print("AI_LAB_SYNTHETIC_ONLY origins=2 models=3 mae_last=1 mae_mean=2 mae_trend=0")

    def test_future_changes_leave_predictions_through_cutoff_unchanged(self):
        first = self.run_lab(series(11, 9, 13, 10, 12, 12))
        changed = self.run_lab(series(11, 9, 13, 10, 99, 100))
        self.assertNotEqual(first["input_sha256"], changed["input_sha256"])
        for model, score in first["models"].items():
            other = changed["models"][model]["forecasts"]
            self.assertEqual([p["predicted"] for p in score["forecasts"][:2]],
                             [p["predicted"] for p in other[:2]])
            self.assertNotEqual(score["forecasts"][1]["actual"], other[1]["actual"])

    def test_ties_are_a_separate_direction(self):
        scores = self.run_lab(series(10, 10, 10, 10, 9))["models"]
        self.assertEqual(scores["last-close-v1"]["direction_accuracy"], 0.5)

    def test_incomplete_or_invalid_input_stops_before_prediction(self):
        data = series(10, 11, 12, 13, 14)
        with patch("crypto_autopilot.research.ai_lab_v0_1.MODELS", (("trap", self.fail),)):
            for invalid in (data[:-2], data[:2] + data[3:], data + data[-1:],
                            data[::-1], data * 410):
                with self.assertRaises(ValueError):
                    self.run_lab(invalid)
            for field, value in (("close_ms", True), ("available_ms", 239),
                                 ("available_ms", 300), ("close", float("nan")),
                                 ("close", float("inf")), ("close", False), ("close", 0)):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    self.run_lab(data[:-1] + (replace(data[-1], **{field: value}),))


class HistoryLengthTests(unittest.TestCase):
    def test_scores_exclude_unmatched_targets(self) -> None:
        data = series(12, 10, 10, 10, 10)
        unpaired = benchmark(data, interval_ms=60, window=2)["models"]["window-mean-v1"]
        self.assertEqual(unpaired["count"], 3)
        self.assertAlmostEqual(unpaired["mae"], 1 / 3)

        result = compare_windows(data, interval_ms=60, short_window=2, long_window=3)
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))
        self.assertEqual(result["scope"], "SYNTHETIC_RESEARCH_ONLY")
        self.assertEqual(result["matched_targets"], 2)
        for side in ("short", "long"):
            for score in result[side]["models"].values():
                self.assertEqual(score["count"], 2)
                self.assertEqual([(p["origin_ms"], p["target_ms"]) for p in score["forecasts"]],
                                 [(125, 180), (185, 240)])
        self.assertEqual(result["short"]["models"]["window-mean-v1"]["mae"], 0)
        self.assertAlmostEqual(result["long"]["models"]["window-mean-v1"]["mae"], 1 / 3)
        for name, delta, flips in (("last-close-v1", 0, 0), ("window-mean-v1", 2 / 3, 1),
                                   ("linear-trend-v1", 4 / 3, 1)):
            change = result["changes"][name]
            self.assertAlmostEqual(change["max_abs_prediction_delta"], delta)
            self.assertEqual(change["direction_changes"], flips)
        print("AI_LAB_WINDOW_SYNTHETIC_ONLY windows=2,3 matched_targets=2 models=3")

    def test_invalid_pair_or_discarded_prefix_rejected_before_forecasting(self) -> None:
        data = series(12, 10, 10, 10, 10)
        with patch("crypto_autopilot.research.ai_lab_v0_1.MODELS", (("trap", self.fail),)):
            for a, b in ((True, 3), (2, 3.0), (2, 2), (3, 2), (1, 3), (2, 5), (2, 513)):
                with self.assertRaises(ValueError):
                    compare_windows(data, interval_ms=60, short_window=a, long_window=b)
            late = (replace(data[0], available_ms=60),) + data[1:]
            with self.assertRaises(ValueError):
                compare_windows(late, interval_ms=60, short_window=2, long_window=3)

    def test_truncated_or_shifted_output_cannot_be_scored_as_matched(self) -> None:
        data = series(12, 10, 10, 10, 10)
        for fault in ("model", "missing", "shifted", "both_shifted"):
            longer = benchmark(data, interval_ms=60, window=3)
            shorter = benchmark(data[1:], interval_ms=60, window=2)
            points = shorter["models"]["last-close-v1"]["forecasts"]
            if fault == "model":
                del shorter["models"]["last-close-v1"]
            elif fault == "missing":
                points.pop()
            else:
                points[0]["origin_ms"] += 1
                if fault == "both_shifted":
                    longer["models"]["last-close-v1"]["forecasts"][0]["origin_ms"] += 1
            with patch("crypto_autopilot.research.ai_lab_v0_1.benchmark",
                       side_effect=[longer, shorter]), self.assertRaises(ValueError):
                compare_windows(data, interval_ms=60, short_window=2, long_window=3)

    def test_same_cutoff_distinguishes_recursive_and_rolling_history(self) -> None:
        step = INTERVAL_MS["15M"]
        candles = [Candle(i * step, v, v + 1, v - 1, v, 10.0)
                   for i, v in enumerate([120.0] + [100.0] * 20 + [150.0])]
        cutoff = 21 * step
        full = build_technical_series(candles, "15M")
        short = build_technical_series(candles[1:], "15M")
        a = latest_closed_snapshot(full, cutoff)
        b = latest_closed_snapshot(short, cutoff)
        self.assertIsNotNone(a)
        self.assertIsNotNone(b)
        self.assertEqual(a, build_technical_series(candles[:-1], "15M")[-1])
        self.assertEqual((a.available_at_ms, b.available_at_ms), (cutoff, cutoff))
        self.assertIsNone(latest_closed_snapshot(short, cutoff - 1).ema20)
        self.assertEqual((a.bollinger_mid, b.bollinger_mid), (100, 100))
        # The first 20 closes seed the longer EMA at 101. One update follows.
        self.assertAlmostEqual(a.ema20, 101 - 2 / 21)
        self.assertEqual(b.ema20, 100)
        print("AI_LAB_EMA_SYNTHETIC_ONLY histories=20,21 same_cutoff=true recursive_delta=true")
