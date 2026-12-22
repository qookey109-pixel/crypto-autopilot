from __future__ import annotations

import copy
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_forecast_projection", ROOT / "scripts/build_forecast_projection.py")
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)
PLAN = json.loads((ROOT / builder.PLAN).read_text(encoding="utf-8"))


def report() -> dict:
    tests = [{"kind": kind, "model": model, "horizon_hours": hours, "failed_share": 0.1,
              "improvement": 0.02, "passed": kind == "RANGE"}
             for kind, names in (("POINT", ("timesfm-2.5", "kronos-mini")),
                                 ("RANGE", ("timesfm-2.5",)))
             for model in names for hours in (1, 6, 24)]
    scored = {str(h): {"scored": 10, "inside": 7} for h in (1, 6, 24)}
    ranged = {h: {**row, "coverage": 0.7} for h, row in scored.items()}
    return {
        "scope": "PUBLIC_HISTORY_RESEARCH_ONLY", "outcome": "FORWARD_SHADOW_REVIEW",
        "forecasts_per_model": 588, "tests": tests,
        "ensemble": {"horizons": {"1": {"decision": "NO_ENSEMBLE"}}},
        "models": {"timesfm-2.5": {"by_symbol": {"A": ranged, "B": ranged}},
                   "kronos-mini": {"by_symbol": {"A": scored}}},
        "run": {"run_id": "7", "first_forecast_ms": 1, "sources": [{"symbol": "BTCUSDT"}]},
        "charts": [{
            "model": "timesfm-2.5", "symbol": "BTCUSDT", "synthetic": False, "expired": True,
            "scored": True, "forecast_start_ms": 10, "data_until_ms": 10,
            "history": [{"time_ms": 10, "close": 100.0}],
            "forecast": [{"time_ms": 11, "mean": 1, "p10": 90.0, "p50": 101.0, "p90": 110.0},
                         {"time_ms": 12, "mean": 1, "p10": 90.0, "p50": 103.0, "p90": 110.0}],
            "actual": [{"time_ms": 11, "close": 102.0}, {"time_ms": 12, "close": 104.0}],
        }],
    }


class ForecastProjectionTests(unittest.TestCase):
    def test_checked_in_page_data_matches_the_saved_report(self) -> None:
        path = ROOT / builder.REPORT
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        shown = json.loads((ROOT / "web/data/forecasts.json").read_text(encoding="utf-8"))
        self.assertEqual(shown, builder.build(saved, PLAN))
        self.assertIs(shown["synthetic"], False)
        self.assertFalse(any(shown["safetyBoundary"].values()))

    def test_errors_and_coverage_on_known_numbers(self) -> None:
        shown = builder.build(report(), PLAN)
        times, kronos = shown["models"]
        self.assertEqual(times["horizons"][0]["errorVsUnchangedPct"], -2)
        self.assertEqual((times["horizons"][0]["passed"], times["horizons"][0]["rangePassed"]),
                         (False, True))
        self.assertAlmostEqual(times["horizons"][2]["coveragePct"], 70)
        self.assertIsNone(kronos["horizons"][0]["coveragePct"])
        self.assertIsNone(kronos["horizons"][0]["rangePassed"])
        chart = shown["charts"][0]
        self.assertAlmostEqual(chart["forecastErrorPct"], 1)
        self.assertAlmostEqual(chart["unchangedErrorPct"], 3)
        self.assertEqual(chart["forecast"][0], [11, 102.0, 101.0, 90.0, 110.0])

    def test_unfinished_synthetic_or_misaligned_forecasts_are_refused(self) -> None:
        for key, value in (("synthetic", True), ("expired", False), ("scored", False),
                           ("actual", [{"time_ms": 11, "close": 1.0}])):
            changed = copy.deepcopy(report())
            changed["charts"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                builder.build(changed, PLAN)
        with self.assertRaises(ValueError):
            builder.build({**report(), "scope": "SYNTHETIC_RESEARCH_ONLY"}, PLAN)


if __name__ == "__main__":
    unittest.main()
