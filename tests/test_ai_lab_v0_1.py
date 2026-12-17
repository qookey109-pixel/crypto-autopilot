"""Smoke and leakage checks run through the same public benchmark as future adapters."""
import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from crypto_autopilot.historical import INTERVAL_MS
from crypto_autopilot.models import Candle
from crypto_autopilot.research.ai_lab_v0_1 import (
    Sample,
    SubmittedPoint,
    benchmark,
    compare_submissions,
    compare_windows,
    prepare_request,
)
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


class SubmissionTests(unittest.TestCase):
    """The stand-in sees only past prices. This does not exercise a third-party model."""

    experiment = "ab" * 32

    def setUp(self) -> None:
        self.data = series(10, 11, 12, 12, 10, 13)
        self.requests = tuple(self.request(self.data[i - 3:i]) for i in range(3, len(self.data)))
        self.points = tuple(SubmittedPoint(r.request_sha256, r.origin_ms, r.target_ms, r.values[-1])
                            for r in self.requests)

    def request(self, history):
        return prepare_request(history, interval_ms=60, experiment_sha256=self.experiment)

    def compare(self, points):
        return compare_submissions(self.data, interval_ms=60, window=3,
                                   experiment_sha256=self.experiment, points=points)

    def test_synthetic_submission_round_trip_on_identical_targets(self) -> None:
        saved = json.dumps([vars(p) for p in self.points], allow_nan=False)
        report = self.compare(tuple(SubmittedPoint(**row) for row in json.loads(saved)))
        self.assertEqual(report, json.loads(json.dumps(self.compare(self.points), allow_nan=False)))
        self.assertEqual(report["scope"], "SYNTHETIC_RESEARCH_ONLY")
        self.assertFalse(report["execution_verified"])
        self.assertEqual(report["baseline"], benchmark(self.data, interval_ms=60, window=3))
        score = report["submitted"]
        expected = report["baseline"]["models"]["last-close-v1"]
        for field in ("count", "mae", "rmse", "direction_accuracy"):
            self.assertEqual(score[field], expected[field])
        self.assertEqual(score["count"], 3)
        self.assertAlmostEqual(score["mae"], 5 / 3)
        self.assertAlmostEqual(score["rmse"], (13 / 3) ** 0.5)
        self.assertAlmostEqual(score["direction_accuracy"], 1 / 3)
        self.assertEqual([p["actual"] for p in score["forecasts"]], [12, 10, 13])
        self.assertEqual(report["request_sha256s"], [p.request_sha256 for p in self.points])
        # A different submitted price changes only the supplied model's metrics.
        altered = self.points[:2] + (replace(self.points[-1], predicted=11.0),)
        other = self.compare(altered)
        self.assertEqual(report["baseline"], other["baseline"])
        self.assertAlmostEqual(other["submitted"]["mae"], 4 / 3)
        self.assertAlmostEqual(other["submitted"]["direction_accuracy"], 2 / 3)
        print("AI_LAB_SUBMISSION_SYNTHETIC_ONLY targets=3 matches_last_close=true external_runs=0")

    def test_request_binding_excludes_labels_and_includes_publication_times(self) -> None:
        first = self.requests[0]
        self.assertEqual(set(vars(first)), {"request_sha256", "origin_ms", "target_ms",
                                            "interval_ms", "values"})
        self.assertEqual((first.values, first.origin_ms, first.target_ms), ((10, 11, 12), 125, 180))
        baseline = self.compare(self.points)
        self.data = self.data[:-1] + (replace(self.data[-1], close=18),)
        changed = self.compare(self.points)
        self.assertEqual(changed["request_sha256s"], baseline["request_sha256s"])
        self.assertNotEqual(changed["submitted"]["mae"], baseline["submitted"]["mae"])
        # The same price history at a different publication time is a different input.
        self.data = (replace(self.data[0], available_ms=6),) + self.data[1:]
        with self.assertRaisesRegex(ValueError, "unmatched submission"):
            self.compare(self.points)

    def test_incomplete_duplicate_shifted_and_mixed_experiments_fail_closed(self) -> None:
        a, b, c = self.points
        other = prepare_request(self.data[:3], interval_ms=60, experiment_sha256="cd" * 32)
        for invalid in ((), (a, b), (a, b, c, c), (a, a, c), (b, a, c), (a, b, None)):
            with self.assertRaises(ValueError):
                self.compare(invalid)
        for change in (dict(origin_ms=125.0), dict(target_ms=181), dict(request_sha256=None),
                       dict(request_sha256=other.request_sha256), dict(predicted=True),
                       dict(predicted=0), dict(predicted=float("inf")),
                       dict(predicted=float("nan"))):
            with self.assertRaises(ValueError):
                self.compare((replace(a, **change), b, c))

    def test_corrupted_history_or_late_reply_stops_before_any_scoring(self) -> None:
        with patch("crypto_autopilot.research.ai_lab_v0_1._score", side_effect=self.fail):
            late = replace(self.points[-1], origin_ms=self.points[-1].origin_ms + 1)
            with self.assertRaisesRegex(ValueError, "unmatched submission"):
                self.compare(self.points[:-1] + (late,))
            self.data = (replace(self.data[0], close=8),) + self.data[1:]
            with self.assertRaisesRegex(ValueError, "unmatched submission"):
                self.compare(self.points)

    def test_request_limits_and_contiguous_history(self) -> None:
        for history in (self.data[:1], self.data[::2], series(*([10] * 513)),
                        self.data[:2] + (replace(self.data[2], available_ms=180),)):
            with self.assertRaises(ValueError):
                self.request(history)
        for invalid in ("main", "g" * 64, True, "ab" * 31):
            with self.assertRaises(ValueError):
                prepare_request(self.data[:3], interval_ms=60, experiment_sha256=invalid)
        self.assertEqual(len(self.request(series(*([10] * 512))).values), 512)
