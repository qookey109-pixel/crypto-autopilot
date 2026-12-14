"""Projected publication times and funding scope must remain distinct from price evidence."""
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from crypto_autopilot.paper.cloud_candidate_adapter_v0_1 import validate_strategy_registry
from crypto_autopilot.paper.simulation_funding_v0_1 import END_MS, START_MS, SYMBOL
from scripts import shadow_window_preflight as pre

CUTOFF = 1797052711001


class FundingContextTests(unittest.TestCase):
    def test_prefix_boundaries_visibility_and_first_witness(self):
        h = pre.HOUR
        early = START_MS + h
        late = END_MS + h
        rows = [
            [119, 11, early, early + 3, {SYMBOL: 0}],
            [120, 12, early, early + 2, {SYMBOL: 15}],
            [121, 13, late, late + 1, {SYMBOL: 0}],
            [122, 14, START_MS + 2*h, early + 2*h, {"ETH_USDT_PERP": 15}],
            [190, 15, early + 20*h, early + 21*h, {SYMBOL: 15}],
        ]
        empty = pre.funding_context(rows, early + 2)
        self.assertEqual((empty["symbol_windows"], empty["distinct_symbol_hours"]), (0, 0))
        at_cutoff = pre.funding_context(rows, late + 1)
        self.assertEqual(at_cutoff["symbol_windows"], 2)
        self.assertEqual(at_cutoff["distinct_symbol_hours"], 240)
        self.assertEqual(at_cutoff["inside_ranges_ms"], [[START_MS, early]])
        self.assertEqual([span["run_id"] for span in at_cutoff["source_spans"]], [12])
        after = pre.funding_context(rows, late + 2)
        self.assertEqual(after["inside_ranges_ms"], [[START_MS, early], [END_MS - 239*h, END_MS]])
        self.assertEqual(after["outside_ranges_ms"], [[early - 240*h, START_MS], [END_MS, late]])
        self.assertEqual(after["hours_inside_funding_window"], 240)
        self.assertEqual(after["hours_outside_funding_window"], 240)
        self.assertFalse(after["backtest_executed"])
        self.assertFalse(after["funding_observations_read"])

    def test_scope_drift_and_unsafe_publications_are_rejected(self):
        with patch.object(pre, "FUNDING_POLICY") as policy:
            policy.read_bytes.return_value = pre.POLICY.read_bytes()
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                pre.funding_context([], CUTOFF)
        for rows in ([[133, 1, 1, 2, {}]], [[119, 1, 2, 1, {}]],
                     [[119, 1, 1, 2, {}], [120, 1, 1, 2, {}]]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                pre.funding_context(rows, CUTOFF)

    def test_pinned_snapshot_cli_and_registry(self):
        cmd = [sys.executable, "scripts/shadow_window_preflight.py", "--funding-context"]
        missing = subprocess.run(cmd, cwd=pre.ROOT, capture_output=True, text=True, timeout=15)
        self.assertEqual(missing.returncode, 2)
        self.assertIn("requires --before-ms", missing.stderr)
        cmd.extend(["--before-ms", str(CUTOFF)])

        def run(*flags):
            proc = subprocess.run([*cmd, *flags], cwd=pre.ROOT, capture_output=True,
                                  check=True, text=True, timeout=15)
            return json.loads(proc.stdout)

        data = run()
        spans = data.pop("source_spans")
        self.assertEqual(run("--summary"), data)
        self.assertEqual(data["snapshot_sha256"], pre.SHA)
        self.assertEqual(data["funding_window_ms"], [START_MS, END_MS])
        self.assertEqual((data["scheduled_runs"], data["observations"]), (70, 350))
        self.assertEqual((data["symbol"], data["symbol_windows"]), (SYMBOL, 70))
        self.assertEqual(data["distinct_symbol_hours"], 982)
        self.assertEqual(data["hours_inside_funding_window"], 0)
        self.assertEqual(data["outside_ranges_ms"], [[1793448000000, 1796983200000]])
        self.assertEqual(data["inside_ranges_ms"], [])
        self.assertEqual(data["status"], "REVIEW_REQUIRED")
        self.assertEqual((data["screened_parameters"], data["by_family"]["trend_following"]), (120, 24))
        for key in ("backtest_executed", "automatic_promotion", "price_inputs_present",
                    "funding_observations_read"):
            self.assertIs(data[key], False)

        rows = pre.load_rows(pre.SNAPSHOT)
        evidence = {}
        for number, rid, captured, published, markets in rows:
            if number == 190 or published >= CUTOFF or SYMBOL not in markets:
                continue
            end = captured - captured % pre.HOUR
            for stamp in range(end - 240 * pre.HOUR, end, pre.HOUR):
                event = (published, rid)
                evidence[stamp] = min(event, evidence.get(stamp, event))
        observed = {}
        for span in spans:
            for stamp in range(span["start_ms"], span["end_ms"], pre.HOUR):
                self.assertNotIn(stamp, observed)
                observed[stamp] = (span["published_ms"], span["run_id"])
        self.assertEqual(observed, evidence)
        gaps = pre.gap_inventory(rows, CUTOFF)
        self.assertEqual((gaps["internal_hours"], gaps["trailing_hours"]), (38, 278))
        registry = pre.ROOT / "config/cloud_paper_strategy_registry_v0_1.json"
        eligible = validate_strategy_registry(json.loads(registry.read_text(encoding="utf-8")))
        self.assertEqual(eligible, {})
        print("SHADOW_FUNDING_CONTEXT", data["distinct_symbol_hours"], "BTC hours,",
              data["hours_inside_funding_window"], "inside scope,", gaps["missing_symbol_hours"],
              "missing symbol-hours,", data["screened_parameters"], "configurations,",
              len(eligible), "registered strategies, no returns evaluated")
