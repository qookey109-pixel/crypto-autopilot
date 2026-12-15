"""Smoke and leakage checks run through the same public benchmark as future adapters."""
import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from crypto_autopilot.research.ai_lab_v0_1 import Sample, benchmark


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
