import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from scripts import shadow_window_preflight as pre
from scripts.project_shadow_coverage import extract


class ShadowWindowPreflightTests(unittest.TestCase):
    def test_cli_and_exact_coverage(self):
        command = [sys.executable, "scripts/shadow_window_preflight.py"]
        run = subprocess.run(command, cwd=pre.ROOT, text=True, capture_output=True, timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertIs(result["backtest_executed"], False)
        self.assertIs(result["automatic_promotion"], False)
        data = result["coverage"]
        self.assertEqual((data["scheduled_runs"], data["observations"], data["gaps_over_6h"]), (70, 350, 65))
        self.assertEqual(data["manual_input_observations"], 0)
        for label, size, expected in (
            ("scheduled", 9762, [331, 331, 323, 314]),
            ("with_supplement", 9929, [336, 336, 328, 319]),
        ):
            stage = data[label]
            self.assertEqual(stage["distinct_symbol_hours"], size)
            for h, count in zip(pre.HORIZONS, expected, strict=True):
                row = stage["horizons"][str(h)]
                self.assertEqual(row["complete"], count)
                self.assertEqual(count + row.get("internal_gap", 0) + row.get("past_symbol_end", 0), 350)
                self.assertEqual(sum(x["observations"] for x in row["markets"].values()), 350)
                self.assertLessEqual(row["nonoverlap_complete"], row["nonoverlap_selected"])
                self.assertLessEqual(row["nonoverlap_complete"], count)
                self.assertEqual(row["nonoverlap_selected"],
                                 data["scheduled"]["horizons"][str(h)]["nonoverlap_selected"])
        screen = result["screen"]
        self.assertEqual(screen["by_family"], {"trend_following": 24, "mean_reversion": 36,
                                               "breakout": 36, "volume_flow": 24})
        self.assertEqual(screen["by_missing_input"],
                         {"CLOSE": 60, "OHLC_VOLUME": 36, "SIGNED_FLOW_AND_TAKER_RATIO": 24})
        self.assertEqual(len({c["id"] for c in screen["candidates"]}), 120)
        self.assertTrue(all(c["execution_authorized"] is False for c in screen["candidates"]))
        brief = subprocess.run([*command, "--summary"], cwd=pre.ROOT, text=True, capture_output=True, timeout=15)
        self.assertEqual(brief.returncode, 0, brief.stderr)
        self.assertNotIn("candidates", json.loads(brief.stdout)["screen"])
        self.assertNotIn("price_change_pct", run.stdout)
        print("SHADOW_PREFLIGHT", brief.stdout.strip())

    def test_no_future_selection_or_partial_labels(self):
        hour = pre.HOUR
        # Publication exactly at 3h means first admissible open is 4h.
        # The first 4h target lacks hour 4. Do not substitute a later event.
        events = [(3 * hour, "X", 1, 0), (4 * hour, "X", 2, 0), (7 * hour, "X", 3, 0)]
        index = {"X": set(range(5, 12))}
        row = pre._summarize(events, index, 4, check_mask=False)
        self.assertEqual(row["internal_gap"], 1)
        self.assertEqual(row["missing_symbol_hours"], 1)
        self.assertEqual(row["missing_ranges_ms"], {"X": [[4 * hour, 5 * hour]]})
        self.assertEqual(row["complete"], 2)
        self.assertEqual(row["nonoverlap_selected"], 2)
        self.assertEqual(row["nonoverlap_complete"], 1)
        with self.assertRaisesRegex(ValueError, "mask mismatch"):
            pre._summarize(events, index, 4, check_mask=True)

    def test_shared_missing_hours_count_once_per_symbol(self):
        hour = pre.HOUR
        events = [(3 * hour, "X", 1, 0), (4 * hour, "X", 2, 0), (3 * hour, "Y", 1, 0)]
        row = pre._summarize(events, {"X": {4, 7}, "Y": {4, 6, 7}}, 4, check_mask=False)
        self.assertEqual(row["missing_symbol_hours"], 4)
        self.assertEqual(row["missing_ranges_ms"], {
            "X": [[5 * hour, 7 * hour], [8 * hour, 9 * hour]], "Y": [[5 * hour, 6 * hour]],
        })
        self.assertEqual(row["internal_gap"], 2)
        self.assertEqual(row["past_symbol_end"], 1)

    def test_reject_corruption_replays_and_candidate_authority(self):
        with self.assertRaisesRegex(ValueError, "Wrong #969 ZIP"):
            extract(b"x" * 42485)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "receipt.json"
            path.write_text(pre.SNAPSHOT.read_text().replace("42817748641", "42817748642"))
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                pre.load_rows(path)
        rows = pre.load_rows(pre.SNAPSHOT)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            pre.audit_coverage([rows[0], *rows])
        with self.assertRaisesRegex(ValueError, "Manual"):
            pre.audit_coverage([rows[-1], *rows])
        rows[0][3] = rows[0][2] - 1
        with self.assertRaisesRegex(ValueError, "publication"):
            pre.audit_coverage(rows)
        policy = json.loads(pre.POLICY.read_text())
        policy["candidate_search"]["execution_authorized"] = True
        with self.assertRaisesRegex(ValueError, "policy changed"):
            pre.screen(policy)

    def test_cutoff_requires_published_witnesses_and_ignores_final_masks(self):
        h = pre.HOUR
        # Target [4,8) is closed at 8h but the source arrives only at 9h.
        first = [119, 10, 3*h, 3*h, {"X": 15}]
        late = [120, 20, 8*h, 9*h, {"X": 0}]
        manual = [190, 30, 10*h, 11*h, {"X": 0}]
        before = pre.coverage_before([first], 9*h)
        self.assertEqual(before, pre.coverage_before([first, late], 9*h))
        self.assertEqual(before["horizons"]["4"]["missing_evidence"], 1)
        self.assertEqual(before["horizons"]["12"]["crosses_cutoff"], 1)
        first[4]["X"] = 0
        self.assertEqual(before, pre.coverage_before([first], 9*h))
        after = pre.coverage_before([late, first], 12*h)
        self.assertEqual(after, pre.coverage_before([first, late, manual], 12*h))
        target = after["horizons"]["4"]["targets"][0]
        self.assertEqual((target["known_ms"], target["source_run_ids"]), (9*h, [20]))
        self.assertEqual(pre.coverage_before([first], 3*h)["observations"], 0)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            pre.coverage_before([first, first], 9*h)
        with self.assertRaisesRegex(ValueError, "publication"):
            pre.coverage_before([[119, 10, 4*h, 3*h, {"X": 0}]], 9*h)
        with self.assertRaisesRegex(ValueError, "cutoff"):
            pre.coverage_before([first], 0)

    def test_scheduled_cutoff_cli_reconciles_with_frozen_cohort(self):
        command = [sys.executable, "scripts/shadow_window_preflight.py", "--before-ms", "1797052711001"]
        full = subprocess.run(command, cwd=pre.ROOT, text=True, capture_output=True, timeout=15, check=True)
        audit = json.loads(full.stdout)
        self.assertEqual((audit["scheduled_runs"], audit["observations"]), (70, 350))
        self.assertFalse(audit["backtest_executed"])
        day = audit["horizons"]["24"]
        self.assertEqual((day["selected"], day["complete"]), (142, 123))
        rows = pre.load_rows(pre.SNAPSHOT)
        for horizon, row in audit["horizons"].items():
            hours = int(horizon) * (row["selected"] - row["crosses_cutoff"])
            self.assertEqual(hours, row["witnessed_hours"] + row["internal_gap_hours"]
                             + row["past_symbol_end_hours"])
            self.assertEqual(row["selected"], row["complete"] + row["missing_evidence"] + row["crosses_cutoff"])
            for target in row.pop("targets"):
                if target["status"] == "crosses_cutoff":
                    self.assertNotIn("source_spans", target)
                    continue
                # Independently scan original capture intervals for each UTC hour.
                witnesses = {}
                for span in target["source_spans"]:
                    self.assertLess(span["start_ms"], span["end_ms"])
                    for stamp in range(span["start_ms"], span["end_ms"], pre.HOUR):
                        self.assertNotIn(stamp, witnesses)
                        witnesses[stamp] = (span["published_ms"], span["run_id"])
                expected = {}
                missing = []
                for stamp in range(target["start_ms"], target["end_ms"], pre.HOUR):
                    matches = [(published, number, run_id)
                               for number, run_id, capture, published, markets in rows
                               if number < 190 and published < audit["before_ms"]
                               and target["symbol"] in markets
                               and stamp + pre.HOUR <= capture < stamp + 241 * pre.HOUR]
                    if matches:
                        published, _, run_id = min(matches)
                        expected[stamp] = (published, run_id)
                    else:
                        missing.append(stamp)
                self.assertEqual(witnesses, expected)
                self.assertEqual(missing, [stamp for a, b in target.get("missing_ranges_ms", [])
                                           for stamp in range(a, b, pre.HOUR)])
                self.assertEqual(target["status"] == "complete", not missing)
                if target["status"] == "complete":
                    self.assertLessEqual(target["end_ms"], target["known_ms"])
                    self.assertLess(target["known_ms"], audit["before_ms"])
                    self.assertNotIn(48935461798, target["source_run_ids"])
        brief = subprocess.run([*command, "--summary"], cwd=pre.ROOT, text=True,
                               capture_output=True, timeout=15, check=True)
        self.assertEqual(audit, json.loads(brief.stdout))
        print("SHADOW_CUTOFF_HOURS", brief.stdout.strip())

    def test_partial_witness_spans_and_gap_boundaries(self):
        h = pre.HOUR
        # X has two early hours and two from a later prefix. Y has no later prefix.
        rows = [
            [119, 10, 3*h, 3*h, {"X": 0, "Y": 0}],
            [120, 20, 6*h, 6*h, {"X": 0, "Y": 0}],
            [121, 30, 254*h, 254*h, {"X": 0}],
        ]
        report = pre.coverage_before(rows, 255*h)["horizons"]["12"]
        x, y, crossing = report["targets"]
        self.assertEqual(x["missing_ranges_ms"], [[6*h, 14*h]])
        self.assertEqual(x["source_spans"], [
            {"start_ms": 4*h, "end_ms": 6*h, "run_id": 20, "published_ms": 6*h},
            {"start_ms": 14*h, "end_ms": 16*h, "run_id": 30, "published_ms": 254*h},
        ])
        self.assertEqual(y["missing_ranges_ms"], [[6*h, 16*h]])
        self.assertNotIn("known_ms", x)
        self.assertEqual(crossing["status"], "crosses_cutoff")
        self.assertEqual((report["witnessed_hours"], report["internal_gap_hours"],
                          report["past_symbol_end_hours"]), (6, 8, 10))

    def test_gap_inventory_publication_boundary_and_overlapping_horizons(self):
        h = pre.HOUR
        first = [119, 10, 3*h, 3*h, {"X": 15, "Y": 0}]
        late = [120, 20, 8*h, 9*h, {"X": 0}]
        manual = [190, 30, 8*h, 8*h, {"Y": 15}]
        before = pre.gap_inventory([first, late, manual], 9*h)
        self.assertEqual(before, pre.gap_inventory([first], 9*h))
        self.assertEqual(before["missing_symbol_hours"], 8)
        self.assertEqual(before["range_count"], 4)
        self.assertEqual(before["ranges"][0], {
            "symbol": "X", "start_ms": 4*h, "end_ms": 5*h, "kind": "trailing",
            "target_run_ids": {"1": 10, "4": 10},
        })
        after = pre.gap_inventory([late, manual, first], 9*h + 1)
        self.assertEqual(after["missing_symbol_hours"], 4)
        self.assertEqual({span["symbol"] for span in after["ranges"]}, {"Y"})
        self.assertEqual(pre.gap_inventory([first], 3*h)["ranges"], [])

    def test_gap_reports_share_one_publication_stream(self):
        h = pre.HOUR
        rows = [
            [119, 10, 3*h, 3*h, {"X": 0}],
            [120, 20, 5*h, 5*h, {"Y": 0}],
            [121, 30, 248*h, 249*h, {"X": 0}],
            [190, 40, 8*h, 9*h, {"X": 0}],
        ]
        # Run 30 first bounds an internal hole one millisecond after publication.
        # Run 40 would cover that hole but is a manual supplement.
        for cutoff, internal, trailing in ((249*h, 0, 48), (249*h + 1, 4, 24)):
            visible = [row for row in rows if row[0] < 190 and row[3] < cutoff]
            expected = pre.gap_inventory(visible, cutoff)
            self.assertEqual((expected["internal_hours"], expected["trailing_hours"]),
                             (internal, trailing))
            for report in (pre.gap_inventory, pre.internal_context, pre.trailing_context):
                with self.subTest(cutoff=cutoff, report=report.__name__):
                    self.assertEqual(report(reversed(rows), cutoff), report(visible, cutoff))

    def test_gap_inventory_cli_matches_independent_symbol_hour_index(self):
        cutoff = 1797052711001
        command = [sys.executable, "scripts/shadow_window_preflight.py", "--gap-inventory"]

        def invoke(*args):
            return subprocess.run([*command, *args], cwd=pre.ROOT, text=True, capture_output=True,
                                  timeout=15)

        invalid = invoke()
        self.assertEqual(invalid.returncode, 2)
        self.assertIn("requires --before-ms", invalid.stderr)
        command.extend(["--before-ms", str(cutoff)])
        full = invoke()
        self.assertEqual(full.returncode, 0, full.stderr)
        data = json.loads(full.stdout)
        self.assertEqual(data["snapshot_sha256"], pre.SHA)
        self.assertFalse(data["backtest_executed"] or data["automatic_promotion"])
        self.assertEqual(data["status"], "REVIEW_REQUIRED")
        snapshot = pre.load_rows(pre.SNAPSHOT)
        streamed = pre.gap_inventory(reversed(snapshot), cutoff)
        self.assertEqual(data, {**streamed, "snapshot_sha256": pre.SHA})
        ranges = data.pop("ranges")
        self.assertEqual(data["range_count"], len(ranges))
        actual = {}
        for span in ranges:
            self.assertLess(span["start_ms"], span["end_ms"])
            self.assertEqual(span["start_ms"] % pre.HOUR, 0)
            self.assertEqual(span["end_ms"] % pre.HOUR, 0)
            for stamp in range(span["start_ms"], span["end_ms"], pre.HOUR):
                key = (span["symbol"], stamp)
                self.assertNotIn(key, actual)
                actual[key] = (span["kind"], span["target_run_ids"])

        # Select targets independently from the published schedule. Do not use
        # availability masks, the cutoff report, or the manual supplement.
        rows = [r for r in snapshot if r[0] < 190 and r[3] < cutoff]
        expected = {}
        for symbol in sorted({s for row in rows for s in row[4]}):
            market = sorted((pub, n, rid, cap) for n, rid, cap, pub, symbols in rows if symbol in symbols)
            witnessed = {hour for _, _, _, cap in market
                         for hour in range(cap // pre.HOUR - 240, cap // pre.HOUR)}
            for horizon in (1, 4, 12, 24):
                end = 0
                for pub, _, rid, _ in market:
                    start = pub // pre.HOUR + 1
                    if start < end:
                        continue
                    end = start + horizon
                    if end * pre.HOUR > cutoff:
                        break
                    for hour in set(range(start, end)) - witnessed:
                        kind = "trailing" if hour > max(witnessed) else "internal"
                        expected.setdefault((symbol, hour * pre.HOUR), (kind, {}))[1][str(horizon)] = rid
        self.assertEqual(actual, expected)
        self.assertEqual(data["missing_symbol_hours"], len(expected))
        self.assertEqual(data["affected_symbols"], len({key[0] for key in expected}))
        for kind in ("internal", "trailing"):
            self.assertEqual(data[kind + "_hours"], sum(v[0] == kind for v in expected.values()))
        summary = invoke("--summary")
        self.assertEqual(summary.returncode, 0, summary.stderr)
        self.assertEqual(data, json.loads(summary.stdout))
        print("SHADOW_GAP_INVENTORY", summary.stdout.strip())

    def test_internal_context_respects_publication_and_window_edges(self):
        h = pre.HOUR
        rows = [
            [119, 10, 3*h, 3*h, {"X": 0}],
            [120, 20, 5*h, 5*h, {"Y": 0}],
            [121, 30, 248*h, 249*h, {"X": 0}],
            [190, 40, 8*h, 9*h, {"X": 0}],
        ]
        self.assertEqual(pre.internal_context(rows, 249*h)["groups"], [])
        report = pre.internal_context(rows[::-1], 249*h + 1)
        group, = report["groups"]
        self.assertEqual((group["previous_run_id"], group["next_run_id"]), (10, 30))
        self.assertEqual([r["start_ms"] for r in group["hours"]], [4*h, 5*h, 6*h, 7*h])
        self.assertEqual([r["other_market_run_ids"] for r in group["hours"]], [[20], [], [], []])
        self.assertEqual((group["other_market_only_hours"], group["no_window_hours"]), (1, 3))

    def test_internal_context_cli_reconciles_frozen_hours(self):
        cutoff = 1797052711001
        command = [sys.executable, "scripts/shadow_window_preflight.py", "--internal-context"]

        def invoke(*args):
            return subprocess.run([*command, *args], cwd=pre.ROOT, text=True, capture_output=True,
                                  timeout=15)

        self.assertEqual(invoke().returncode, 2)
        command.extend(["--before-ms", str(cutoff)])
        self.assertEqual(invoke("--gap-inventory").returncode, 2)
        result = invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["snapshot_sha256"], pre.SHA)
        self.assertFalse(data["automatic_promotion"] or data["backtest_executed"])
        rows = pre.load_rows(pre.SNAPSHOT)
        streamed = pre.internal_context(reversed(rows), cutoff)
        self.assertEqual(data, {**streamed, "snapshot_sha256": pre.SHA})
        expected = {(r["symbol"], t): r["target_run_ids"]
                    for r in pre.gap_inventory(rows, cutoff)["ranges"] if r["kind"] == "internal"
                    for t in range(r["start_ms"], r["end_ms"], pre.HOUR)}
        self.assertEqual(len(expected), 38)
        self.assertEqual(data["internal_hours"], len(expected))
        # Expand each original prefix independently, including both interval edges.
        coverage = {}
        for number, rid, cap, pub, markets in rows:
            if number < 190 and pub < cutoff:
                end = cap - cap % pre.HOUR
                coverage[rid] = (set(range(end - 240*pre.HOUR, end, pre.HOUR)), markets)
        for group in data["groups"]:
            symbol = group["symbol"]
            same = {rid: times for rid, (times, markets) in coverage.items() if symbol in markets}
            visible = set().union(*same.values())
            hours = group.pop("hours")
            self.assertTrue(hours)
            self.assertEqual(group["other_market_only_hours"] + group["no_window_hours"], len(hours))
            self.assertEqual(group["no_window_hours"], sum(not r["other_market_run_ids"] for r in hours))
            for row in hours:
                t = row["start_ms"]
                self.assertEqual(expected.pop((symbol, t)), row["target_run_ids"])
                self.assertNotIn(t, visible)
                left = max(hour for hour in visible if hour < t)
                right = min(hour for hour in visible if hour > t)
                self.assertIn(left, same[group["previous_run_id"]])
                self.assertIn(right, same[group["next_run_id"]])
                self.assertEqual((group["previous_end_ms"], group["next_start_ms"]), (left + pre.HOUR, right))
                self.assertCountEqual(row["other_market_run_ids"],
                                      [rid for rid, (times, _) in coverage.items() if t in times])
        self.assertFalse(expected)
        summary = invoke("--summary")
        self.assertEqual(summary.returncode, 0, summary.stderr)
        self.assertEqual(json.loads(summary.stdout), data)
        print("SHADOW_INTERNAL_CONTEXT", summary.stdout.strip())

    def test_trailing_context_respects_cutoff_and_final_prefix_hour(self):
        h = pre.HOUR
        rows = [
            [119, 10, 3*h, 3*h, {"X": 0}],
            [120, 20, 5*h, 5*h, {"Y": 0}],
            [121, 30, 7*h, 245*h, {"X": 0}],
            [190, 40, 8*h, 9*h, {"X": 0}],
        ]

        def first(cutoff):
            return next(r for r in pre.trailing_context(rows[::-1], cutoff)["hours"]
                        if r["symbol"] == "X")

        self.assertEqual(pre.trailing_context(rows, 3*h)["hours"], [])
        row = first(245*h - 1)
        self.assertEqual((row["start_ms"], row["previous_run_id"]), (4*h, 10))
        self.assertEqual(row["other_market_run_ids"], [20])
        self.assertFalse(row["outside_prefix_at_cutoff"])
        self.assertTrue(first(245*h)["outside_prefix_at_cutoff"])
        self.assertEqual(first(245*h + 1)["start_ms"], 7*h)
        self.assertEqual(first(245*h + 1)["other_market_run_ids"], [])

    def test_trailing_context_cli_reconciles_frozen_hours(self):
        cutoff = 1797052711001
        command = [sys.executable, "scripts/shadow_window_preflight.py", "--trailing-context"]

        def invoke(*args):
            return subprocess.run([*command, *args], cwd=pre.ROOT, text=True, capture_output=True,
                                  timeout=15)

        self.assertEqual(invoke().returncode, 2)
        command.extend(["--before-ms", str(cutoff)])
        self.assertEqual(invoke("--internal-context").returncode, 2)
        result = invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["snapshot_sha256"], pre.SHA)
        self.assertEqual(data["status"], "REVIEW_REQUIRED")
        self.assertFalse(data["automatic_promotion"] or data["backtest_executed"])
        rows = pre.load_rows(pre.SNAPSHOT)
        streamed = pre.trailing_context(reversed(rows), cutoff)
        self.assertEqual(data, {**streamed, "snapshot_sha256": pre.SHA})
        expected = {(r["symbol"], t): r["target_run_ids"]
                    for r in pre.gap_inventory(rows, cutoff)["ranges"] if r["kind"] == "trailing"
                    for t in range(r["start_ms"], r["end_ms"], pre.HOUR)}
        self.assertEqual(data["trailing_hours"], 278)
        self.assertEqual(data["affected_symbols"], len({symbol for symbol, _ in expected}))

        def prefix(stamp):
            end = stamp - stamp % pre.HOUR
            return range(end - 240*pre.HOUR, end, pre.HOUR)

        windows = [(prefix(cap), pub, n, rid, markets) for n, rid, cap, pub, markets in rows
                   if n < 190 and pub < cutoff]
        hours = data.pop("hours")
        self.assertEqual(len(hours), data["trailing_hours"])
        for row in hours:
            symbol, t = row["symbol"], row["start_ms"]
            self.assertEqual(expected.pop((symbol, t)), row["target_run_ids"])
            last = min((-times.stop, pub, n, rid) for times, pub, n, rid, markets in windows
                       if symbol in markets)
            self.assertLessEqual(-last[0], t)
            self.assertEqual((row["previous_run_id"], row["previous_end_ms"]), (last[3], -last[0]))
            self.assertCountEqual(row["other_market_run_ids"],
                                  [rid for times, _, _, rid, _ in windows if t in times])
            self.assertEqual(row["outside_prefix_at_cutoff"], t not in prefix(cutoff))
        self.assertFalse(expected)
        other = sum(bool(r["other_market_run_ids"]) for r in hours)
        outside = sum(r["outside_prefix_at_cutoff"] for r in hours)
        self.assertEqual((data["other_market_only_hours"], data["no_window_hours"]),
                         (other, len(hours) - other))
        self.assertEqual((data["outside_prefix_hours"], data["within_prefix_hours"]),
                         (outside, len(hours) - outside))
        summary = invoke("--summary")
        self.assertEqual(summary.returncode, 0, summary.stderr)
        self.assertEqual(json.loads(summary.stdout), data)
        print("SHADOW_TRAILING_CONTEXT", summary.stdout.strip())
