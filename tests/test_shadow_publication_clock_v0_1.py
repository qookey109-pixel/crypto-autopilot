"""Check the frozen Shadow availability projection against a publication stream."""
from collections import Counter
import json
import subprocess
import sys
import unittest

from scripts import shadow_window_preflight as pre


HOUR = 3_600_000
HORIZONS = (1, 4, 12, 24)


def expected_targets(visible, horizon):
    # Select by publication clock alone, independently for each symbol.
    last_end = {}
    for published, _, run_id, _, markets in visible:
        start = published - published % HOUR + HOUR
        for symbol in sorted(markets):
            if start >= last_end.get(symbol, 0):
                last_end[symbol] = start + horizon * HOUR
                yield run_id, symbol, start, last_end[symbol]


class ShadowPublicationClockTests(unittest.TestCase):
    def test_every_scheduled_publication_boundary(self):
        rows = pre.load_rows(pre.SNAPSHOT)
        stream = sorted((pub, n, rid, capture, sorted(markets))
                        for n, rid, capture, pub, markets in rows if n < 190)
        self.assertEqual(len({event[0] for event in stream}), 70)
        visible = []
        witnesses = {}
        transitions = Counter()
        for event in stream:
            published, _, run_id, capture, symbols = event
            before = self.check_split(rows, published, visible, witnesses)
            visible.append(event)
            # Walk backwards from the most recently closed hour at capture.
            end = capture - capture % HOUR
            for symbol in symbols:
                for offset in range(1, 241):
                    witnesses.setdefault((symbol, end - offset * HOUR), (published, run_id))
            after = self.check_split(rows, published + 1, visible, witnesses)
            for h in HORIZONS:
                old = before[str(h)]["targets"]
                new = after[str(h)]["targets"]
                # One millisecond admits the publication without changing the
                # selection or replacing a gap with a more convenient target.
                self.assertGreaterEqual(len(new), len(old))
                for a, b in zip(old, new):
                    if a["status"] == "missing_evidence" and b["status"] == "complete":
                        self.assertEqual(b["known_ms"], published)
                        transitions[h] += 1
        self.assertEqual(set(transitions), set(HORIZONS))
        print("SHADOW_PUBLICATION_CLOCK", len(stream) * 2, "cutoffs",
              "missing_to_complete", json.dumps(transitions, sort_keys=True))

    def check_target(self, target, cutoff, witnesses):
        if target["end_ms"] > cutoff:
            self.assertEqual(target["status"], "crosses_cutoff")
            for key in ("known_ms", "source_spans", "source_run_ids", "missing_ranges_ms"):
                self.assertNotIn(key, target)
            return

        # Resolve every hour only against sources already fed into the stream.
        expected = {}
        missing = []
        for stamp in range(target["start_ms"], target["end_ms"], HOUR):
            source = witnesses.get((target["symbol"], stamp))
            if source is None:
                missing.append(stamp)
            else:
                expected[stamp] = source
        observed = [(stamp, (s["published_ms"], s["run_id"])) for s in target["source_spans"]
                    for stamp in range(s["start_ms"], s["end_ms"], HOUR)]
        self.assertEqual(observed, list(expected.items()))
        self.assertEqual(missing, [stamp for a, b in target.get("missing_ranges_ms", [])
                                   for stamp in range(a, b, HOUR)])
        if missing:
            self.assertEqual(target["status"], "missing_evidence")
            self.assertNotIn("known_ms", target)
            self.assertNotIn("source_run_ids", target)
        else:
            self.assertEqual(target["status"], "complete")
            self.assertEqual(target["known_ms"], max(pub for pub, _ in expected.values()))
            self.assertLess(target["known_ms"], cutoff)
            self.assertEqual(target["source_run_ids"], sorted({rid for _, rid in expected.values()}))

    def check_split(self, rows, cutoff, visible, witnesses):
        # The normal entry gets all rows, including future masks and manual run 190.
        result = pre.coverage_before(rows, cutoff)
        self.assertEqual(result["scheduled_runs"], len(visible))
        self.assertEqual(result["observations"], sum(len(row[4]) for row in visible))
        for h in HORIZONS:
            report = result["horizons"][str(h)]
            targets = report["targets"]
            self.assertEqual([(t["run_id"], t["symbol"], t["start_ms"], t["end_ms"])
                              for t in targets], list(expected_targets(visible, h)))
            self.assertEqual(report["selected"], len(targets))
            counts = Counter(t["status"] for t in targets)
            for key in ("complete", "missing_evidence", "crosses_cutoff"):
                self.assertEqual(report[key], counts[key])
            for target in targets:
                self.check_target(target, cutoff, witnesses)
        return result["horizons"]

    def test_cli_at_exact_last_scheduled_publication(self):
        rows = pre.load_rows(pre.SNAPSHOT)
        cutoff = max(r[3] for r in rows if r[0] < 190)
        result = subprocess.run([sys.executable, "scripts/shadow_window_preflight.py",
                                 "--before-ms", str(cutoff)], cwd=pre.ROOT,
                                text=True, capture_output=True, check=True, timeout=15)
        data = json.loads(result.stdout)
        self.assertEqual(data.pop("snapshot_sha256"), pre.SHA)
        self.assertEqual(data["scheduled_runs"], 69)
        self.assertEqual(data, pre.coverage_before([r for r in rows if r[3] < cutoff], cutoff))
