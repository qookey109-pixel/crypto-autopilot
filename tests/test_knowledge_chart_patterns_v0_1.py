from __future__ import annotations

import unittest

from crypto_autopilot.knowledge.bars import Bars, KnowledgeError
from crypto_autopilot.knowledge.chart_patterns import DETECTORS, ChartEvent, chart_events
from crypto_autopilot.knowledge.rules import plans
from crypto_autopilot.models import Candle
from tests.test_knowledge_base_v0_1 import ENTRIES, HOUR, path_candles

# (bar, price) corners of a drawn shape. The leading flat part warms up the ATR.
SHAPES = {
    "double_bottom": [(0, 120), (20, 121), (40, 100), (50, 110), (60, 100.5), (80, 125)],
    "triple_bottom": [
        (0, 120), (20, 121), (40, 100), (50, 110), (60, 100.8), (70, 109.5), (80, 100.4),
        (100, 125),
    ],
    "head_shoulders_bottom": [
        (0, 125), (20, 126), (40, 105), (50, 112), (62, 96), (74, 112.5), (84, 105.5), (105, 130),
    ],
    "three_rising_valleys": [
        (0, 125), (20, 126), (40, 100), (50, 110), (60, 102), (70, 111), (80, 104.5), (100, 128),
    ],
    "ascending_triangle": [
        (0, 90), (20, 91), (40, 110), (50, 100), (60, 110), (70, 104), (90, 125),
    ],
    "symmetrical_triangle": [
        (0, 90), (20, 91), (40, 112), (52, 100), (64, 109), (74, 103.5), (90, 125),
    ],
    "rectangle": [(0, 90), (20, 91), (40, 110), (50, 100), (60, 110), (70, 100), (90, 125)],
    "broadening": [
        (0, 100), (20, 101), (30, 104), (40, 100), (50, 107), (60, 97), (70, 110), (82, 94),
        (105, 125),
    ],
    "falling_wedge": [
        (0, 125), (20, 126), (32, 104), (44, 116), (56, 101), (66, 109), (76, 98.5), (95, 125),
    ],
    "channel_down": [
        (0, 125), (20, 126), (32, 110), (42, 118), (54, 106), (64, 114), (76, 102), (95, 125),
    ],
    "diamond": [
        (0, 100), (20, 101), (30, 97), (38, 105), (46, 98), (56, 110), (68, 92), (78, 105),
        (86, 97), (105, 125),
    ],
    "cup_with_handle": [
        (0, 100), (20, 101), (30, 110), (36, 104), (42, 101), (60, 100), (66, 104), (74, 110.3),
        (80, 107), (95, 120),
    ],
    "rounding_bottom": [
        (0, 100), (20, 101), (30, 110), (38, 103), (46, 100.5), (62, 100), (70, 103), (90, 118),
    ],
    "bump_and_run_bottom": [
        (0, 115), (20, 116), (40, 110), (43, 111), (60, 107), (63, 108.5), (80, 85), (100, 112),
    ],
    "measured_move_up": [(0, 110), (20, 111), (35, 100), (50, 112), (58, 106), (75, 122)],
    "trendline_break": [(0, 125), (20, 126), (32, 110), (42, 118), (54, 100), (80, 125)],
    "flag": [(0, 100), (30, 100.5), (36, 112), (46, 109), (50, 118)],
    "pennant": [(0, 100), (30, 100.5), (36, 112), (40, 107.5), (43, 111), (46, 109), (50, 118)],
}
MIRROR = {
    "double_bottom": "double_top", "triple_bottom": "triple_top",
    "head_shoulders_bottom": "head_shoulders_top", "three_rising_valleys": "three_falling_peaks",
    "ascending_triangle": "descending_triangle", "falling_wedge": "rising_wedge",
    "channel_down": "channel_up", "cup_with_handle": "inverted_cup_with_handle",
    "rounding_bottom": "rounding_top", "bump_and_run_bottom": "bump_and_run_top",
    "measured_move_up": "measured_move_down",
}


def candles_of(name: str, upside_down: bool = False) -> list[Candle]:
    corners = SHAPES[name]
    if upside_down:
        corners = [(bar, 220 - price) for bar, price in corners]
    return path_candles(corners)


def only(events: tuple[ChartEvent, ...], direction: str) -> list[ChartEvent]:
    return [e for e in events if e.direction == direction]


class DrawnShapeTests(unittest.TestCase):
    def test_each_drawn_shape_is_found_when_its_line_breaks(self) -> None:
        for name, corners in SHAPES.items():
            with self.subTest(pattern=name):
                bars = Bars(candles_of(name))
                (event,) = only(chart_events(bars, name), "LONG")
                # The break belongs to the last leg, and the bar before it was still inside.
                self.assertGreater(event.index, corners[-2][0])
                self.assertGreater(bars.close[event.index], event.level)
                self.assertLess(event.stop, bars.close[event.index])
                self.assertGreater(event.target, bars.close[event.index])

    def test_the_mirrored_shape_gives_the_mirrored_signal(self) -> None:
        for name in SHAPES:
            with self.subTest(pattern=name):
                (up,) = only(chart_events(Bars(candles_of(name)), name), "LONG")
                other = MIRROR.get(name, name)
                (down,) = only(chart_events(Bars(candles_of(name, True)), other), "SHORT")
                self.assertEqual(up.index, down.index)
                for ours, theirs in ((up.level, down.level), (up.stop, down.stop),
                                     (up.target, down.target)):
                    self.assertAlmostEqual(ours, 220 - theirs, places=6)

    def test_head_and_shoulders_levels(self) -> None:
        bars = Bars(candles_of("head_shoulders_bottom"))
        (event,) = chart_events(bars, "head_shoulders_bottom")
        prices = [price for _, price in event.points]
        self.assertEqual([round(p) for p in prices], [105, 112, 96, 113, 105])
        # The neckline rises slightly, and the target is the depth of the head above it.
        self.assertAlmostEqual(event.level, 113.4, delta=0.3)
        self.assertAlmostEqual(event.target - event.level, 112.55 - 95.7, delta=0.3)
        self.assertLess(event.stop, prices[-1])


class RejectionTests(unittest.TestCase):
    def found(self, name: str, corners: list[tuple[int, float]]) -> list[ChartEvent]:
        return list(chart_events(Bars(path_candles(corners)), name))

    def test_no_signal_before_the_neckline_breaks(self) -> None:
        for name, corners in SHAPES.items():
            with self.subTest(pattern=name):
                unfinished = [*corners[:-1], (corners[-2][0] + 4, corners[-2][1] + 0.5)]
                self.assertEqual(
                    [e for e in self.found(name, unfinished) if e.direction == "LONG"], []
                )

    def test_double_bottom_needs_equal_lows_a_prior_fall_and_no_new_low(self) -> None:
        good = SHAPES["double_bottom"]
        self.assertEqual(len(self.found("double_bottom", good)), 1)
        unequal = [*good[:4], (60, 104), good[-1]]
        self.assertEqual(self.found("double_bottom", unequal), [])
        no_fall = [(0, 104), (20, 105), *good[2:]]
        self.assertEqual(self.found("double_bottom", no_fall), [])
        broken = [*good[:5], (66, 104), (76, 95), (100, 125)]
        self.assertEqual(
            [e for e in self.found("double_bottom", broken) if e.index < 76], []
        )

    def test_head_and_shoulders_needs_a_head(self) -> None:
        corners = list(SHAPES["head_shoulders_bottom"])
        corners[4] = (62, 104.5)
        self.assertEqual(self.found("head_shoulders_bottom", corners), [])

    def test_a_v_shape_is_no_cup_and_no_bowl(self) -> None:
        corners = [(0, 100), (20, 101), (30, 110), (52, 100), (74, 110.3), (80, 107), (95, 120)]
        self.assertEqual(self.found("cup_with_handle", corners), [])
        self.assertEqual(self.found("rounding_bottom", corners), [])

    def test_a_deep_pullback_is_no_flag(self) -> None:
        corners = [(0, 100), (30, 100.5), (36, 112), (46, 104), (50, 118)]
        self.assertEqual(self.found("flag", corners), [])

    def test_unknown_names_and_parameters_are_refused(self) -> None:
        bars = Bars(candles_of("flag"))
        with self.assertRaises(KnowledgeError):
            chart_events(bars, "elephant")
        with self.assertRaises(KnowledgeError):
            chart_events(bars, "flag", pole=3)


class SmallPatternTests(unittest.TestCase):
    """Patterns of a few candles, with the last candles written out."""

    def events(self, name: str, rows: list[tuple[float, ...]]) -> list[ChartEvent]:
        quiet = [(100, 100.6, 99.4, 100.1 if i % 2 else 99.9, 100) for i in range(30)]
        candles = [Candle(i * HOUR, *row) for i, row in enumerate([*quiet, *rows])]
        return list(chart_events(Bars(candles), name))

    def test_breakaway_gap_needs_volume(self) -> None:
        row = (102, 103, 101.8, 102.8)
        (event,) = self.events("breakaway_gap", [(*row, 300)])
        self.assertEqual((event.index, event.direction), (30, "LONG"))
        self.assertEqual(self.events("breakaway_gap", [(*row, 100)]), [])

    def test_island(self) -> None:
        rows = [(97, 97.5, 96.5, 97, 100), (97, 97.4, 96, 97.2, 100), (99, 99.8, 98.8, 99.5, 100)]
        (event,) = self.events("island_reversal", rows)
        self.assertEqual((event.index, event.direction), (32, "LONG"))

    def test_sweep_needs_a_close_back_inside(self) -> None:
        (event,) = self.events("liquidity_sweep", [(100, 100.2, 98, 99.8, 100)])
        self.assertEqual(event.direction, "LONG")
        self.assertEqual(self.events("liquidity_sweep", [(100, 100.2, 98, 98.5, 100)]), [])
        self.assertEqual(self.events("liquidity_sweep", [(100, 102, 98, 100, 100)]), [])

    def test_value_gap_and_order_block(self) -> None:
        rows = [(100, 100.2, 99.4, 99.6, 100), (99.6, 103, 99.5, 102.9, 100),
                (102.9, 104, 102.5, 103.8, 100)]
        found = self.events("fair_value_gap", rows)
        self.assertEqual([(e.index, e.direction) for e in found], [(32, "LONG")])
        found = self.events("order_block", rows)
        self.assertEqual([(e.index, e.direction, e.level) for e in found], [(31, "LONG", 100.2)])

    def test_high_tight_flag(self) -> None:
        corners = [(0, 100), (50, 100.5), (80, 200), (95, 190), (102, 215)]
        found = chart_events(Bars(path_candles(corners)), "high_tight_flag")
        self.assertEqual([e.direction for e in found], ["LONG"])
        slow = [(0, 100), (50, 100.5), (80, 150), (95, 143), (102, 170)]
        self.assertEqual(chart_events(Bars(path_candles(slow)), "high_tight_flag"), ())

    def test_harmonic_uses_the_ratio_table_of_the_project(self) -> None:
        # A bullish Gartley: AB 0.618 of XA, BC 0.6 of AB, D at 0.786 of XA.
        corners = [(0, 112), (20, 113), (35, 100), (50, 120), (62, 107.64), (72, 115.1),
                   (84, 104.3), (95, 112)]
        found = chart_events(Bars(path_candles(corners, noise=0.02)), "harmonic")
        self.assertEqual([(e.index, e.direction) for e in found], [(86, "LONG")])


class ChartEntryTests(unittest.TestCase):
    def test_every_detector_has_an_entry_and_every_entry_a_detector(self) -> None:
        names = {e["id"].split(".")[1] for e in ENTRIES.values() if e["kind"] == "CHART_PATTERN"}
        self.assertEqual(names, set(DETECTORS))

    def test_a_plan_carries_the_levels_of_its_pattern(self) -> None:
        bars = Bars(candles_of("double_bottom"))
        (event,) = chart_events(bars, "double_bottom")
        (plan,) = plans(ENTRIES["chart_pattern.double_bottom"], bars)
        self.assertEqual(
            (plan.signal_index, plan.stop, plan.target), (event.index, event.stop, event.target)
        )


if __name__ == "__main__":
    unittest.main()
