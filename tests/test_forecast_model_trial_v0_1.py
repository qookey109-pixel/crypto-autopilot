from __future__ import annotations

import ast
import json
import unittest
from pathlib import Path

from crypto_autopilot.research import forecast_model_trial_v0_1 as trial
from crypto_autopilot.research.forecast_bands_v0_1 import candle_problem

ROOT = Path(__file__).resolve().parents[1]
BOUNDS = {"processes": trial.PROCESSES, "seeds": 12, "rows": 80, "window": 48,
          "horizons": (1, 6, 24), "interval_ms": 3_600_000}


class SyntheticTrialTests(unittest.TestCase):
    def test_candles_are_repeatable_and_possible(self) -> None:
        for process in trial.PROCESSES:
            candles = trial.synthetic_candles(process, 3, 200)
            self.assertEqual(candles, trial.synthetic_candles(process, 3, 200))
            self.assertNotEqual(candles, trial.synthetic_candles(process, 4, 200))
            self.assertTrue(all(candle_problem(c) is None for c in candles))
            self.assertEqual(candles[:50], trial.synthetic_candles(process, 3, 50))

    def test_known_process_beats_last_close_only_where_a_pattern_exists(self) -> None:
        result = trial.run_trial({"last-close": (trial.last_close, True)}, **BOUNDS)
        best = result["models"]["best-possible"]["scores"]
        self.assertEqual(best["random_walk"]["24"]["error_vs_last_close"], 0)
        self.assertLess(best["mean_reverting"]["24"]["error_vs_last_close"], -0.05)
        self.assertLess(best["daily_cycle"]["6"]["error_vs_last_close"], -0.5)
        base = result["models"]["last-close"]["scores"]["daily_cycle"]["1"]
        self.assertEqual(base["error_vs_last_close"], 0)
        self.assertIn("coverage", base)
        self.assertNotIn("coverage", best["daily_cycle"]["1"])

    def test_predictor_sees_only_the_window_and_failures_are_counted(self) -> None:
        seen = []

        def broken(contexts, horizons):
            seen.extend(contexts)
            path = ((trial.Candle(100, 90, 80, 95),) * 24,)
            return [((None,) * len(horizons), path) for _ in contexts]

        result = trial.run_trial({"broken": (broken, False)}, **BOUNDS)
        first = trial.synthetic_candles("random_walk", 0, 80)
        self.assertEqual(seen[0], (47, first[:48]))
        self.assertTrue(all(len(candles) == 48 for _, candles in seen))
        score = result["models"]["broken"]["scores"]["random_walk"]["24"]
        self.assertEqual((score["scored"], score["failed"], score["mae"]), (0, 12 * 9, None))
        paths = result["models"]["broken"]["candle_paths"]
        self.assertEqual(paths["failure_reasons"], {"HIGH_BELOW_BODY": 3 * 12 * 9})
        self.assertEqual((paths["generated"], paths["not_due"], paths["valid"]),
                         (3 * 12 * 33, 3 * 12 * 24, 0))

    def test_impossible_paths_are_left_out_of_the_forecast(self) -> None:
        good = (trial.Candle(100, 111, 99, 110), trial.Candle(110, 121, 109, 120))
        bad = (trial.Candle(100, 111, 99, 110), trial.Candle(110, 115, 109, 200))
        self.assertEqual(trial.path_rows((good, bad), (1, 2)),
                         (trial.point_row(110.0), trial.point_row(120.0)))
        self.assertEqual(trial.path_rows((bad,), (1, 2)), (None, None))
        self.assertEqual(trial.path_rows((good, bad), (2,), valid_only=False),
                         (trial.point_row(160.0),))

    def test_missing_reply_stops_the_run(self) -> None:
        with self.assertRaisesRegex(ValueError, "incomplete"):
            trial.run_trial({"short": (lambda contexts, horizons: [], False)}, **BOUNDS)


class BoundaryTests(unittest.TestCase):
    def test_workflow_has_no_secret_schedule_or_storage(self) -> None:
        text = (ROOT / ".github/workflows/forecast-model-trial-v0-1.yml").read_text()
        for word in ("secrets.", "schedule:", "upload-artifact", "actions/cache", "write"):
            self.assertNotIn(word, text)

    def test_nothing_else_in_the_package_imports_the_trial(self) -> None:
        for path in (ROOT / "src").rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = ([node.module or ""] if isinstance(node, ast.ImportFrom) else
                         [a.name for a in node.names] if isinstance(node, ast.Import) else [])
                self.assertFalse(any("forecast_model_trial" in n for n in names)
                                 and path.name not in (
                                     "forecast_ensemble_v0_1.py",
                                     "forecast_history_trial_v0_1.py"), path)

    def test_weights_are_pinned(self) -> None:
        config = json.loads((ROOT / "config/forecast_model_trial_v0_1.json").read_text())
        for spec in config["models"].values():
            for item in spec["weights"]:
                self.assertRegex(item["revision"], r"^[0-9a-f]{40}$")
                self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
