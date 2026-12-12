"""Keep manual outcomes separate from historical selection and natural cadence."""
import unittest
from copy import deepcopy
from unittest.mock import patch

from scripts import acceptance_history as history


class ManualSupplementTest(unittest.TestCase):
    def test_unpinned_bytes_are_rejected_before_parsing(self):
        with self.assertRaisesRegex(ValueError, "digest"):
            history.unpack_manual(b"unverified")

    def test_scheduled_or_unrelated_run_is_not_the_manual_input(self):
        for event, rid in (("schedule", history.MANUAL_RUN), ("workflow_dispatch", 100)):
            with self.subTest(event=event), self.assertRaisesRegex(ValueError, "manual report"):
                history.verify_manual({
                    "schema": "qookey-prospective-shadow-collection-execution-report-v0.1",
                    "status": "PASS", "github": {
                        "event_name": event, "ref": "refs/heads/main", "sha": history.MANUAL_SHA,
                        "run_id": str(rid), "run_attempt": "1",
                    },
                })

    def test_future_bars_add_only_missing_outcomes(self):
        hour = history.HOUR_MS

        def bar(n):
            return dict(time_ms=n*hour, open=100, high=105, low=99, close=101, volume=1)

        market = {"symbol": "A", "candles_60m": [bar(1), bar(2)]}
        sources = [({"run_id": 100, "available_ms": 3*hour+10},
                    {"collection": {"capture_timestamp_ms": 3*hour+1, "market_evidence": [market]}})]
        copy = deepcopy(sources)
        extra = [{"symbol": "A", "candles_60m": [bar(3), bar(4)]},
                 {"symbol": "B", "candles_60m": [bar(4)]}]
        with patch.object(history, "replay_60m_at_cutoff", return_value={
            "source": {"candle_count": 2, "prefix_sha256": "fixed"}
        }) as prefix:
            original = history.replay(sources)
            revised = history.replay(sources, outcome_only=extra)
            self.assertEqual(prefix.call_count, 2)
            self.assertEqual(prefix.call_args_list[0], prefix.call_args_list[1])
        self.assertEqual(sources, copy)
        self.assertEqual(len(revised["observations"]), 1)
        self.assertEqual(original["horizons"][1]["complete"], 0)
        self.assertEqual(revised["horizons"][1]["complete"], 1)
        self.assertEqual(revised["horizons"][4]["complete"], 0)
        self.assertEqual(revised["observations"][0]["sha256"], "fixed")
