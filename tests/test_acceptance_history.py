import unittest

from crypto_autopilot.models import Candle
from scripts.acceptance_history import HOUR_MS, RUN_IDS, add_bar, forward_change


class HistoryCoverageTest(unittest.TestCase):
    def test_source_budget(self):
        self.assertEqual(len(RUN_IDS), 71)
        self.assertEqual(len(set(RUN_IDS)), 71)
        self.assertEqual(RUN_IDS[133 - 119], 43686123060)

    def test_strictly_future_open_and_missing_hours(self):
        index = {}
        for hour in (1, 2, 4):
            add_bar(index, "A", Candle(time_ms=hour * HOUR_MS, open=100, high=110, low=90,
                                       close=100 + hour, volume=10))
        self.assertAlmostEqual(forward_change(index, "A", HOUR_MS, 1), 2)
        self.assertAlmostEqual(forward_change(index, "A", HOUR_MS + 100, 1), 2)
        self.assertIsNone(forward_change(index, "A", HOUR_MS, 3))
        self.assertIsNone(forward_change(index, "B", HOUR_MS, 1))

    def test_conflict_stays_quarantined(self):
        index = {}
        bar = Candle(time_ms=HOUR_MS, open=100, high=110, low=90, close=102, volume=10)
        revised = Candle(time_ms=HOUR_MS, open=100, high=110, low=90, close=103, volume=10)
        for item in (bar, bar):
            add_bar(index, "A", item)
        self.assertAlmostEqual(forward_change(index, "A", 0, 1), 2)
        for item in (revised, bar):
            add_bar(index, "A", item)
        self.assertIsNone(forward_change(index, "A", 0, 1))
