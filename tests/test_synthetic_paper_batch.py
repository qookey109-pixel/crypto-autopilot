import json
import subprocess
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from scripts import run_synthetic_paper_batch as runner
from scripts.run_synthetic_paper_batch import _fixture, _fixture_plans

ROOT = Path(__file__).resolve().parents[1]


class SyntheticBatchTests(unittest.TestCase):
    def test_synthetic_batch_cli(self):
        command = [sys.executable, "scripts/run_synthetic_paper_batch.py"]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=40)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["source"], "SYNTHETIC_FIXTURE")
        self.assertIs(report["eligible_for_promotion"], False)
        rows = report["rows"]
        self.assertEqual(len(rows), 24)
        self.assertEqual(len({r["ledger_sha256"] for r in rows}), 24)
        self.assertEqual(len({r["input_sha256"] for r in rows}), 3)
        self.assertEqual(len({r["candidate_id"] for r in rows}), 8)
        print("SYNTHETIC_TAPE_DIGESTS", json.dumps(
            {r["case"]: r["input_sha256"] for r in rows}, sort_keys=True))
        for case, state in (
            ("flat", "INSUFFICIENT_SAMPLE"),
            ("triangle", "ACCEPTABLE_FOR_CONTINUED_PAPER_RESEARCH"),
            ("collision", "FRAGILE_REVIEW_REQUIRED"),
        ):
            group = [r for r in rows if r["case"] == case]
            self.assertEqual(len(group), 8)
            for row in group:
                self.assertEqual(row["state"], state, row)
                if case == "flat":
                    self.assertEqual(row["trade_count"], 0)
                else:
                    self.assertGreaterEqual(row["trade_count"], 30)
                if case == "collision":
                    self.assertIn("expectancy_r_not_positive", row["reasons"])
        invalid = subprocess.run([*command, "--live"], cwd=ROOT, capture_output=True, timeout=10)
        self.assertEqual(invalid.returncode, 2)
        self.assertFalse(invalid.stdout)

    def test_signal_prefix_and_confirmation(self):
        bars = _fixture("triangle")
        params = dict(fast_window=10, slow_window=50, confirmation_bars=1)
        plans = list(_fixture_plans(bars, params))
        prefix = list(_fixture_plans(bars[:400], params))
        self.assertTrue(prefix)
        self.assertEqual(prefix, [p for p in plans if p.signal_time_ms <= bars[399].time_ms])
        later = next(_fixture_plans(bars, dict(params, confirmation_bars=2)))
        self.assertEqual(later.signal_time_ms, plans[0].signal_time_ms + 900_000)

    def test_missing_bar_stops_batch_before_any_candidate(self):
        def damaged(case):
            bars = _fixture(case)
            if case == "collision":
                del bars[100]
            return bars

        with (
            patch.object(runner, "_fixture", side_effect=damaged),
            patch.object(runner, "run_long_backtest", wraps=runner.run_long_backtest) as engine,
        ):
            with self.assertRaisesRegex(ValueError, "collision"):
                runner.batch()
            engine.assert_not_called()

    def test_same_length_damage_rejected_before_signal_generation(self):
        bars = _fixture("flat")
        for label, changed, reason in (
            ("duplicate", bars[99], "15-minute grid"),
            ("shifted", replace(bars[100], time_ms=bars[100].time_ms + 1), "15-minute grid"),
            ("volume", replace(bars[100], volume=101.0), "tape digest"),
            ("price", replace(bars[100], high=121.0), "tape digest"),
        ):
            damaged = bars.copy()
            damaged[100] = changed
            with (
                self.subTest(label=label),
                patch.object(runner, "_fixture", return_value=damaged),
                patch.object(runner, "_fixture_plans") as plans,
            ):
                with self.assertRaisesRegex(ValueError, reason):
                    runner.batch()
                plans.assert_not_called()
