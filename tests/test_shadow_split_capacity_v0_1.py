"""Test publication-time capacity without prices, returns or a chosen split."""
from collections import Counter
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from scripts import shadow_window_preflight as pre


CUTOFF = 1797052711001
CLI = [sys.executable, "scripts/shadow_window_preflight.py", "--split-capacity"]


class SplitCapacityTests(unittest.TestCase):
    def test_late_witness_ties_and_exclusive_outer_cutoff(self):
        h = pre.HOUR
        rows = [
            [119, 1, 10*h, 10*h, {"A": 0}],
            [120, 2, 12*h, 14*h, {"A": 0}],
            [121, 3, 14*h, 14*h, {"B": 0}],
            [122, 4, 15*h, 15*h, {"A": 0}],
            [123, 5, 17*h, 17*h, {"A": 0, "B": 0}],
            [190, 6, 19*h, 20*h, {"A": 15, "B": 15}],
        ]
        early = pre.split_capacity(rows, 17*h)
        self.assertEqual(early["publication_boundaries"], 3)
        self.assertEqual(early["horizons"]["1"]["complete"], 1)
        late = pre.split_capacity(rows[::-1], 21*h)["horizons"]["1"]
        self.assertEqual(late["complete_by_symbol"], {"A": 3, "B": 1})
        self.assertEqual(late["distinct_complete_origins"], 3)
        self.assertIsNone(late["max_validation_rows_after_min_update"])
        self.assertEqual([(s["split_ms"], s["update_rows"], s["validation_rows"],
                           s["excluded_complete_rows"]) for s in late["boundaries"]],
                         [(10*h, 0, 4, 0), (14*h, 0, 3, 1), (15*h, 1, 1, 2), (17*h, 1, 0, 3)])
        empty = pre.split_capacity(rows, 10*h)
        self.assertEqual(empty["publication_boundaries"], 0)
        self.assertEqual(empty["horizons"]["1"]["boundaries"], [])

    def test_policy_drift_and_missing_cutoff(self):
        with patch.object(pre, "EDGE_POLICY") as policy:
            policy.read_bytes.return_value = pre.POLICY.read_bytes()
            with self.assertRaisesRegex(ValueError, "Edge policy digest mismatch"):
                pre.split_capacity([], CUTOFF)
        result = subprocess.run(CLI, cwd=pre.ROOT, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 2)
        self.assertIn("requires --before-ms", result.stderr)

    def test_cli_matches_truncated_publications_at_every_split(self):
        def invoke(*args):
            result = subprocess.run([*CLI, "--before-ms", str(CUTOFF), *args], cwd=pre.ROOT,
                                    capture_output=True, text=True, timeout=15, check=True)
            return json.loads(result.stdout)

        report = invoke()
        self.assertEqual(report["snapshot_sha256"], pre.SHA)
        self.assertEqual(report["status"], "REVIEW_REQUIRED")
        self.assertIs(report["counts_only"], True)
        for key in ("split_selected", "backtest_executed", "automatic_promotion"):
            self.assertIs(report[key], False)
        self.assertEqual((report["minimum_update_rows"], report["minimum_validation_rows"]), (120, 60))
        rows = [r for r in pre.load_rows(pre.SNAPSHOT) if r[0] < 190 and r[3] < CUTOFF]
        published = {r[1]: r[3] for r in rows}
        splits = sorted(set(published.values()))
        self.assertEqual(report["publication_boundaries"], len(splits))
        self.assertEqual(len(splits), 70)
        # Physically remove future rows. This reference never tests known_ms.
        prefixes = []
        for s in splits:
            prefix = pre.coverage_before([r for r in rows if r[3] < s], s)
            prefixes.append({h: v["complete"] for h, v in prefix["horizons"].items()})
        full = pre.coverage_before(rows, CUTOFF)
        for horizon, item in report["horizons"].items():
            targets = full["horizons"][horizon]["targets"]
            complete = [t for t in targets if t["status"] == "complete"]
            self.assertEqual(item["selected"], len(targets))
            self.assertEqual(item["complete"], len(complete))
            self.assertEqual(item.pop("complete_by_symbol"), Counter(t["symbol"] for t in complete))
            self.assertEqual(item["distinct_complete_origins"],
                             len({published[t["run_id"]] for t in complete}))
            possible = []
            for split, prefix, counts in zip(splits, prefixes, item.pop("boundaries"), strict=True):
                left = prefix[horizon]
                right = len([t for t in complete if published[t["run_id"]] >= split])
                self.assertEqual(counts, {"split_ms": split, "update_rows": left,
                                          "validation_rows": right,
                                          "excluded_complete_rows": len(complete) - left - right})
                self.assertLessEqual(left + right, len(complete))
                if left >= 120:
                    possible.append(right)
            self.assertEqual(item["max_validation_rows_after_min_update"], max(possible, default=None))
            self.assertEqual(item["pooled_boundaries_meeting_counts"], sum(n >= 60 for n in possible))
        self.assertEqual(report, invoke("--summary"))
        self.assertEqual(report["horizons"]["24"]["complete"], 123)
        self.assertEqual(report["horizons"]["24"]["pooled_boundaries_meeting_counts"], 0)
        for h, item in report["horizons"].items():
            print("SHADOW_SPLIT_CAPACITY", h, json.dumps(item, sort_keys=True))
