"""Test publication-time capacity without prices, returns or a chosen split."""
from bisect import bisect_right
from collections import Counter
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from crypto_autopilot.strategy_edge_validation import (
    EdgeValidationError,
    probability_of_backtest_overfitting,
)
from scripts import shadow_window_preflight as pre


CUTOFF = 1797052711001
CLI = [sys.executable, "scripts/shadow_window_preflight.py", "--split-capacity"]


def clock_reference(targets):
    # Dynamic programming over all rows, including simultaneous markets.
    # Each optimum either skips the next row or adds it to a compatible prefix.
    best = [0]
    ends = []
    for target in sorted(targets, key=lambda t: t["end_ms"]):
        prefix = bisect_right(ends, target["start_ms"])
        best.append(max(best[-1], best[prefix] + 1))
        ends.append(target["end_ms"])
    return best[-1]


def delay_reference(prefixes, horizon, complete, published, splits):
    # Only a new publication can complete a target. The next strict prefix
    # includes the ties at this boundary and no later witnesses.
    after = [len(prefix[horizon]) for prefix in prefixes[1:]] + [len(complete)]
    closed = [sum(t["end_ms"] <= s for t in complete) for s in splits]
    before = [len(prefix[horizon]) for prefix in prefixes]
    right_counts = [sum(published[t["run_id"]] >= s for t in complete) for s in splits]

    def meeting_minima(left_counts):
        pairs = zip(left_counts, right_counts, strict=True)
        return sum(a >= 120 and b >= 60 for a, b in pairs)

    missing = [a - b for a, b in zip(closed, before, strict=True)]
    delay = {
        "boundaries_with_unavailable_rows": sum(n > 0 for n in missing),
        "max_closed_unavailable_rows": max(missing),
        "false_passes_by_close": meeting_minima(closed) - meeting_minima(before),
        "false_passes_by_inclusive_cutoff": meeting_minima(after) - meeting_minima(before),
    }
    return delay, missing, after, right_counts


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

    def test_equal_blocks_keep_all_rows_and_trace_shared_publications(self):
        def boundaries(markets):
            # At each publication the previous hour target is first known.
            rows = []
            for i, number in enumerate(n for n in range(119, 159) if n != 133):
                time = (300 + 6 * i) * pre.HOUR
                rows.append([number, i + 1, time, time, {f"S{j}": 0 for j in range(markets)}])
            return pre.split_capacity(rows, 540 * pre.HOUR)["horizons"]["1"]["boundaries"]

        five = boundaries(5)
        self.assertIsNone(five[24]["cscv"])  # Below the UPDATE minimum.
        self.assertEqual((five[25]["update_rows"], five[25]["validation_rows"]), (120, 65))
        self.assertEqual(five[25]["cscv"], {"rows_per_partition": 15, "remainder_rows": 0,
                                            "overlapping_cuts": []})
        self.assertEqual((five[26]["update_rows"], five[26]["validation_rows"]), (125, 60))
        self.assertEqual(five[26]["cscv"], {"rows_per_partition": None, "remainder_rows": 5,
                                            "overlapping_cuts": None})
        self.assertIsNone(five[27]["cscv"])  # Below the VALIDATION minimum.
        # Counting at the split would incorrectly lift 115 known rows to 120.
        self.assertEqual(five[24]["update_rows"], 115)
        self.assertEqual(five[24]["witness_at_split_rows"], 5)
        self.assertEqual(five[24]["closed_unavailable_rows"], 5)
        # The actual edge routine rejects this shape before scoring any trial.
        with self.assertRaisesRegex(EdgeValidationError, "divide evenly"):
            probability_of_backtest_overfitting([(0.0,) * 5] * 125, partitions=8)

        ten = boundaries(10)[13]
        cuts = ten["cscv"]["overlapping_cuts"]
        self.assertEqual([c["after_partition"] for c in cuts], [1, 3, 5, 7])
        self.assertTrue(all(c["same_publication"] for c in cuts))
        self.assertEqual(cuts[0]["left"], [2, "S4"])
        self.assertEqual(cuts[0]["right"], [2, "S5"])
        self.assertEqual(cuts[0]["shared_range_ms"], [307 * pre.HOUR, 308 * pre.HOUR])

    def test_distinct_origins_can_overlap_but_touching_hours_do_not(self):
        starts = [1, 3, 7, 11, 15, 19, 23, 27]
        update = [{"start_ms": start * pre.HOUR, "end_ms": (start + 4) * pre.HOUR,
                   "run_id": index, "symbol": f"S{index}"} for index, start in enumerate(starts)]
        times = {i: (start - 1) * pre.HOUR for i, start in enumerate(starts)}
        layout = pre._cscv_layout(update, times, 8)
        self.assertEqual(layout["overlapping_cuts"], [
            {"after_partition": 1, "shared_range_ms": [3 * pre.HOUR, 5 * pre.HOUR],
             "same_publication": False, "left": [0, "S0"], "right": [1, "S1"]}])

    def test_disjoint_clock_counts_shared_hours_once_without_filling_gaps(self):
        h = pre.HOUR
        rows = [
            [119, 1, 10*h, 10*h, {"A": 0, "B": 15}],
            [120, 2, 10*h, 10*h + 1, {"C": 0}],
            [121, 3, 12*h, 12*h, {"D": 0}],
            [122, 4, 14*h, 14*h, {"E": 15}],
            [123, 5, 18*h, 18*h, {"A": 0, "C": 0, "D": 0}],
            [124, 6, 19*h, 20*h, {"E": 0}],
            [190, 7, 19*h, 19*h, {"E": 15}],
        ]

        def clock(cutoff):
            return pre.split_capacity(rows[::-1], cutoff)["horizons"]["4"]["disjoint_clock"]

        # A and C share [11,15). D spans [13,17). E starts at 15 but
        # its only scheduled witness is unavailable until after hour 20.
        self.assertEqual(clock(10*h), {"closed_upper_bound": 0, "complete_upper_bound": 0,
                                       "shortfall_even_ignoring_gaps": 180})
        self.assertEqual(clock(19*h - 1)["closed_upper_bound"], 1)
        self.assertEqual(clock(19*h), {"closed_upper_bound": 2, "complete_upper_bound": 1,
                                       "shortfall_even_ignoring_gaps": 178})
        self.assertEqual(clock(20*h)["complete_upper_bound"], 1)
        self.assertEqual(clock(20*h + 1)["complete_upper_bound"], 2)

    def test_origins_and_witnesses_share_one_input_pass(self):
        h = pre.HOUR
        rows = [[119, 1, 10*h, 10*h, {"A": 0}], [120, 2, 12*h, 12*h, {"A": 0}]]
        for cutoff in (11*h, 13*h):
            with self.subTest(cutoff=cutoff):
                expected = pre.split_capacity(rows, cutoff)
                self.assertEqual(pre.split_capacity(iter(rows), cutoff), expected)

    def test_closed_targets_need_a_strictly_earlier_final_witness(self):
        h = pre.HOUR
        rows = [
            [119, 1, 10*h, 10*h, {"A": 0, "B": 0, "C": 15}],
            [120, 2, 11*h, 11*h, {"D": 0}],
            [121, 3, 12*h, 12*h, {"A": 0}],
            [122, 4, 12*h, 14*h, {"B": 0}],
            [123, 5, 15*h, 15*h, {"A": 0, "B": 0}],
            [190, 6, 16*h, 16*h, {"C": 15}],
        ]
        # A and B both close at 12. C has no scheduled witness at any cutoff.
        report = pre.split_capacity(rows[::-1], 17*h)["horizons"]["1"]
        self.assertEqual(report["complete"], 3)
        self.assertEqual(
            [(s["split_ms"] // h, s["update_rows"], s["closed_unavailable_rows"],
              s["witness_at_split_rows"]) for s in report["boundaries"]],
            [(10, 0, 0, 0), (11, 0, 0, 0), (12, 0, 2, 1), (14, 1, 2, 1), (15, 2, 1, 1)],
        )
        # A later witness outside the outer cutoff must not enter the retrospective count.
        early = pre.split_capacity(rows, 14*h)["horizons"]["1"]
        self.assertEqual(early["boundaries"][-1]["closed_unavailable_rows"], 1)
        self.assertEqual(early["publication_delay"]["max_closed_unavailable_rows"], 1)
        empty = pre.split_capacity([], 10*h)["horizons"]["1"]
        self.assertEqual(empty["publication_delay"]["max_closed_unavailable_rows"], 0)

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
        self.assertEqual(report["cscv_partitions"], 8)
        rows = [r for r in pre.load_rows(pre.SNAPSHOT) if r[0] < 190 and r[3] < CUTOFF]
        published = {r[1]: r[3] for r in rows}
        splits = sorted(set(published.values()))
        self.assertEqual(report["publication_boundaries"], len(splits))
        self.assertEqual(len(splits), 70)
        # Physically remove future rows. This reference never tests known_ms.
        prefixes = []
        for s in splits:
            prefix = pre.coverage_before([r for r in rows if r[3] < s], s)
            prefixes.append({h: [t for t in v["targets"] if t["status"] == "complete"]
                             for h, v in prefix["horizons"].items()})
        full = pre.coverage_before(rows, CUTOFF)
        for horizon, item in report["horizons"].items():
            targets = full["horizons"][horizon]["targets"]
            complete = [t for t in targets if t["status"] == "complete"]
            ceiling = clock_reference(t for t in targets if t["status"] != "crosses_cutoff")
            self.assertEqual(item["disjoint_clock"], {
                "closed_upper_bound": ceiling, "complete_upper_bound": clock_reference(complete),
                "shortfall_even_ignoring_gaps": max(0, 180 - ceiling),
            })
            self.assertLessEqual(ceiling, len(splits))
            self.assertEqual(item["selected"], len(targets))
            self.assertEqual(item["complete"], len(complete))
            self.assertEqual(item.pop("complete_by_symbol"), Counter(t["symbol"] for t in complete))
            self.assertEqual(item["distinct_complete_origins"],
                             len({published[t["run_id"]] for t in complete}))
            possible = []
            divisible = separated = 0
            delay, missing, after, right_counts = delay_reference(
                prefixes, horizon, complete, published, splits)
            print("SHADOW_PUBLICATION_DELAY", horizon, json.dumps(delay, sort_keys=True))
            self.assertEqual(item.get("publication_delay"), delay)
            boundaries = item.pop("boundaries")
            for i, values in enumerate(zip(splits, prefixes, boundaries, strict=True)):
                split, prefix, counts = values
                update = prefix[horizon]
                left = len(update)
                layout = counts.pop("cscv")
                right = right_counts[i]
                self.assertEqual(counts, {"split_ms": split, "update_rows": left,
                                          "validation_rows": right,
                                          "excluded_complete_rows": len(complete) - left - right,
                                          "closed_unavailable_rows": missing[i],
                                          "witness_at_split_rows": after[i] - left})
                self.assertLessEqual(0, after[i] - left)
                self.assertLessEqual(after[i] - left, missing[i])
                self.assertLessEqual(missing[i], counts["excluded_complete_rows"])
                self.assertLessEqual(left + right, len(complete))
                if left >= 120:
                    possible.append(right)
                if left < 120 or right < 60:
                    self.assertIsNone(layout)
                    continue
                self.assertEqual(layout["remainder_rows"], left % 8)
                if left % 8:
                    self.assertIsNone(layout["rows_per_partition"])
                    self.assertIsNone(layout["overlapping_cuts"])
                    continue
                divisible += 1
                width = left // 8
                self.assertEqual(layout["rows_per_partition"], width)
                # Independent reference uses every target hour in each block.
                blocks = [{hour for t in update[i:i + width]
                           for hour in range(t["start_ms"], t["end_ms"], pre.HOUR)}
                          for i in range(0, left, width)]
                shared = {k: blocks[k - 1] & blocks[k] for k in range(1, 8)}
                expected = {k: hours for k, hours in shared.items() if hours}
                cuts = layout["overlapping_cuts"]
                self.assertEqual(len(cuts), len(expected))
                self.assertEqual({c["after_partition"]: set(range(*c["shared_range_ms"], pre.HOUR))
                                  for c in cuts}, expected)
                separated += int(not expected)
            self.assertEqual(item["pooled_equal_blocks"], divisible)
            self.assertEqual(item["pooled_equal_blocks_without_shared_hours"], separated)
            self.assertEqual(item["max_validation_rows_after_min_update"], max(possible, default=None))
            self.assertEqual(item["pooled_boundaries_meeting_counts"], sum(n >= 60 for n in possible))
        self.assertEqual(report, invoke("--summary"))
        self.assertEqual(report["horizons"]["24"]["complete"], 123)
        self.assertEqual(report["horizons"]["24"]["pooled_boundaries_meeting_counts"], 0)
        for h, item in report["horizons"].items():
            print("SHADOW_SPLIT_CAPACITY", h, json.dumps(item, sort_keys=True))
