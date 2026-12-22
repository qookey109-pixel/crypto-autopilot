from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

from crypto_autopilot.research import forecast_history_trial_v0_1 as trial
from crypto_autopilot.research.forecast_model_trial_v0_1 import point_row, synthetic_candles

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_forecast_history_trial_v0_1 as runner  # noqa: E402

LAYOUT = trial.Layout(window=48, horizons=(1, 6), step=6, per_block=4, blocks=6)
ROWS = 48 + 6 * 4 * 6 + 5
MARKETS = [trial.Market(s, synthetic_candles("random_walk", i, ROWS),
                        ("UP",) * 100 + ("DOWN",) * (ROWS - 100))
           for i, s in enumerate(("AAA", "BBB", "CCC"))]
DECISION = {"point_tests": ["a", "b"], "range_tests": [], "minimum_t": 3.0,
            "every_symbol_must_improve": True, "maximum_failed_share": 0.05,
            "best_possible_outcome": "FORWARD_SHADOW_REVIEW"}
FUTURE = {(m.candles[o].close, m.candles[o - 1].close): (m, o)
          for m in MARKETS for o in range(1, ROWS)}


def knows(share):
    """Return a cheating predictor whose error is a chosen share of the real move."""
    def predict(contexts, horizons):
        replies = []
        for origin, candles in contexts:
            market, row = FUTURE[(candles[-1].close, candles[-2].close)]
            assert row == origin
            now = candles[-1].close
            replies.append((tuple(point_row(now + (1 - share) * (
                market.candles[origin + h].close - now)) for h in horizons), None))
        return replies
    return predict


def run(a, b, **changes):
    return trial.evaluate({"a": (a, False), "b": (b, False)}, MARKETS, LAYOUT,
                          {**DECISION, **changes})


class HistoryTrialTests(unittest.TestCase):
    def test_blocks_use_only_past_candles_and_never_overlap(self) -> None:
        series, _, contexts = trial.split(MARKETS, LAYOUT)
        self.assertEqual((len(series), len(contexts)), (18, 72))
        origins = [o for o, _ in contexts[:24]]
        self.assertEqual(origins, list(range(5 + 47, 5 + 47 + 24 * 6, 6)))
        for origin, candles in contexts[:24]:
            self.assertEqual(candles, MARKETS[0].candles[origin - 47:origin + 1])
        with self.assertRaises(ValueError):
            trial.Layout(48, (1, 7), 6, 4, 6).first_row(ROWS)
        with self.assertRaises(ValueError):
            LAYOUT.first_row(48 + 6 * 4 * 6 - 1)

    def test_scores_and_decision_on_known_errors(self) -> None:
        report = run(knows(0.5), knows(1.5))
        self.assertEqual(report["outcome"], "FORWARD_SHADOW_REVIEW")
        by_model = {(t["model"], t["horizon_hours"]): t for t in report["tests"]}
        self.assertTrue(by_model[("a", 6)]["passed"])
        self.assertAlmostEqual(by_model[("a", 6)]["improvement"], 0.5)
        self.assertFalse(by_model[("b", 6)]["passed"])
        self.assertAlmostEqual(by_model[("b", 6)]["improvement"], -0.5)
        score = report["models"]["a"]["by_symbol"]["AAA"]["6"]
        self.assertEqual((score["scored"], score["failed"]), (24, 0))
        self.assertAlmostEqual(score["error_vs_last_close"], -0.5)
        states = report["models"]["a"]["by_market_state"]
        self.assertEqual(sum(states[s]["6"]["scored"] for s in ("UP", "DOWN")), 72)
        self.assertEqual({r["decision"] for r in report["ensemble"]["horizons"].values()},
                         {"NO_ENSEMBLE"})

    def test_ensemble_runs_only_when_both_models_qualify(self) -> None:
        rows = run(knows(0.4), knows(-0.5))["ensemble"]["horizons"]
        self.assertEqual({r["decision"] for r in rows.values()}, {"STUDY_ENSEMBLE_FURTHER"})
        self.assertAlmostEqual(rows["6"]["ensemble_error"], 0.05)

    def test_failures_block_a_pass(self) -> None:
        def often_fails(contexts, horizons):
            good = knows(0.1)(contexts, horizons)
            return [((None,) * len(horizons), None) if i % 4 == 0 else r
                    for i, r in enumerate(good)]

        test = run(often_fails, knows(1.5))["tests"][0]
        self.assertEqual((test["failed_share"], test["passed"]), (0.25, False))
        self.assertGreater(test["improvement"], 0)

    def test_chart_example_ends_with_a_finished_forecast(self) -> None:
        def flat(contexts, horizons):
            return [(tuple(point_row(c[-1].close) for _ in horizons), None) for _, c in contexts]

        chart = trial.chart_example(MARKETS[0], flat, model="m", layout=LAYOUT, start_ms=0,
                                    shown_history=10)
        self.assertEqual(len(chart["forecast"]), 6)
        self.assertEqual([p["time_ms"] for p in chart["forecast"]],
                         [p["time_ms"] for p in chart["actual"]])
        self.assertEqual(chart["history"][-1]["time_ms"], chart["forecast_start_ms"])
        self.assertEqual(chart["actual"][-1], {"time_ms": ROWS * 3_600_000,
                                               "close": MARKETS[0].candles[-1].close})


class PlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = json.loads((ROOT / runner.PLAN).read_text())

    def test_plan_fits_its_own_period_and_avoids_the_holdout(self) -> None:
        data, rolling = self.plan["data"], self.plan["rolling_test"]
        self.assertLess(data["end_exclusive_utc"], "2026-08-28")
        months = runner.history.months(data["start_utc"], data["end_exclusive_utc"])
        self.assertEqual(len(months) * len(data["symbols"]) * 4, data["maximum_requests"])
        layout = trial.Layout(rolling["window_hours"], tuple(rolling["horizons_hours"]),
                              rolling["hours_between_origins"], rolling["origins_per_block"],
                              rolling["blocks"])
        self.assertGreaterEqual(layout.first_row(243 * 24), 0)
        self.assertEqual(rolling["blocks"] % 2, 0)

    def test_run_stops_outside_hosted_main(self) -> None:
        good = {"GITHUB_ACTIONS": "true", "GITHUB_REF": "refs/heads/main",
                "GITHUB_REPOSITORY": "qookey109-pixel/crypto-autopilot",
                "GITHUB_RUN_ATTEMPT": "1"}
        runner.history.require_authority(self.plan, good)
        for key in good:
            with self.assertRaises(runner.history.NotAuthorizedError):
                runner.history.require_authority(self.plan, {**good, key: "x"})

    def test_newer_weights_stop_the_run(self) -> None:
        item = {"repository": "r", "last_modified": "2026-01-02T00:00:00.000Z"}
        cutoff = runner.utc_ms("2026-01-02T00:00:00Z")
        runner.require_older_weights([item], cutoff + 1)
        with self.assertRaises(SystemExit):
            runner.require_older_weights([item], cutoff)

    def test_workflow_has_no_secret_schedule_or_write(self) -> None:
        text = (ROOT / ".github/workflows/forecast-history-trial-v0-1.yml").read_text()
        for word in ("secrets.", "schedule:", "write", "pull_request"):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
