from __future__ import annotations

import unittest

from crypto_autopilot.research import forecast_ensemble_v0_1 as ensemble
from crypto_autopilot.research import forecast_model_trial_v0_1 as trial

WINDOW, ROWS, SEEDS, HORIZONS = 24, 48, 4, (1, 6)
SERIES = [(process, seed, trial.synthetic_candles(process, seed, ROWS))
          for process in trial.PROCESSES for seed in range(SEEDS)]
OPTIONS = {"window": WINDOW, "horizons": HORIZONS, "interval_ms": 3_600_000}


def forecasts(error):
    """Return the true future price plus a chosen error, a function of the move and seed."""
    replies = []
    for process, seed, candles in SERIES:
        for origin in range(WINDOW - 1, ROWS):
            rows = []
            for horizon in HORIZONS:
                now = candles[origin].close
                later = candles[min(origin + horizon, ROWS - 1)].close
                rows.append(trial.point_row(later + error(later - now, seed)))
            replies.append((tuple(rows), None))
    return replies


def decide(**models):
    return ensemble.evaluate_ensemble(models, SERIES, **OPTIONS)["horizons"]


class EnsembleTests(unittest.TestCase):
    def test_average_is_equal_and_missing_members_stay_missing(self) -> None:
        a = [((trial.point_row(100.0), None), None)]
        b = [((trial.point_row(110.0), trial.point_row(90.0)), None)]
        self.assertEqual(ensemble.combine([a, b]), [((trial.point_row(105.0), None), None)])
        for wrong in ([a], [a, [*b, *b]]):
            with self.assertRaises(ValueError):
                ensemble.combine(wrong)

    def test_opposite_errors_cancel(self) -> None:
        row = decide(high=forecasts(lambda move, seed: 0.5 * move),
                     low=forecasts(lambda move, seed: -0.4 * move))["6"]
        self.assertEqual(row["members"], ["high", "low"])
        self.assertEqual(row["decision"], "STUDY_ENSEMBLE_FURTHER")
        self.assertAlmostEqual(row["ensemble_error"], 0.05, places=6)
        self.assertAlmostEqual(row["best_single_error"], 0.4, places=6)
        self.assertEqual(row["series_better_than_best_single"], row["judged_series"])

    def test_a_worse_partner_keeps_the_best_single_model(self) -> None:
        row = decide(good=forecasts(lambda move, seed: 0.1 * move),
                     weak=forecasts(lambda move, seed: 0.9 * move))["1"]
        self.assertEqual((row["best_single"], row["decision"]), ("good", "KEEP_BEST_SINGLE"))

    def test_no_ensemble_is_forced(self) -> None:
        rows = decide(good=forecasts(lambda move, seed: 0.1 * move),
                      bad=forecasts(lambda move, seed: 1.5 * move))
        for row in rows.values():
            self.assertEqual((row["members"], row["decision"]), (["good"], "NO_ENSEMBLE"))
            self.assertNotIn("ensemble_error", row)

    def test_judging_series_do_not_change_the_choice(self) -> None:
        # The second model turns bad only in the half that judges the result.
        rows = decide(good=forecasts(lambda move, seed: 0.3 * move),
                      fades=forecasts(lambda move, seed: (0.1 if seed < 2 else 3) * move))
        for row in rows.values():
            self.assertEqual(row["members"], ["fades", "good"])
            self.assertEqual((row["best_single"], row["decision"]),
                             ("fades", "KEEP_BEST_SINGLE"))
            self.assertAlmostEqual(row["selection_error"]["fades"], 0.1, places=6)

    def test_a_model_with_failures_cannot_join(self) -> None:
        broken = forecasts(lambda move, seed: 0.1 * move)
        broken[0] = ((None, None), None)
        rows = decide(good=forecasts(lambda move, seed: 0.1 * move), broken=broken)
        self.assertTrue(all(row["decision"] == "NO_ENSEMBLE" for row in rows.values()))

    def test_result_grants_no_promotion(self) -> None:
        same = forecasts(lambda move, seed: 0.1 * move)
        result = ensemble.evaluate_ensemble({"a": same, "b": same}, SERIES, **OPTIONS)
        self.assertIs(result["promotion_authorized"], False)
        self.assertEqual(result["horizons"]["1"]["decision"], "KEEP_BEST_SINGLE")


if __name__ == "__main__":
    unittest.main()
