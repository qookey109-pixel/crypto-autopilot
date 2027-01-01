from __future__ import annotations

import unittest

from crypto_autopilot.knowledge.bars import Bars
from crypto_autopilot.knowledge.rules import plans, replay, signals
from crypto_autopilot.models import Candle
from tests.test_knowledge_base_v0_1 import ENTRIES, HOUR, context, path_candles, random_candles

STRATEGIES = {k: e for k, e in ENTRIES.items() if e["kind"] == "STRATEGY"}
OPPOSITE = {"LONG": "SHORT", "SHORT": "LONG"}


def shifted(candles: list[Candle], upside_down: bool) -> list[Candle]:
    """The same moves around a very high price, so that ratios hardly change when mirrored."""

    base = 1_000_000.0
    if not upside_down:
        return [
            Candle(c.time_ms, base + c.open, base + c.high, base + c.low, base + c.close, c.volume)
            for c in candles
        ]
    return [
        Candle(c.time_ms, base - c.open, base - c.low, base - c.high, base - c.close, c.volume)
        for c in candles
    ]


def quiet(count: int) -> list[tuple[float, float, float, float]]:
    return [(100, 101, 99, 100.1 if i % 2 else 99.9) for i in range(count)]


def run(name: str, rows: list[tuple[float, float, float, float]]) -> list[tuple[int, str]]:
    candles = [Candle(i * HOUR, *row, 100.0) for i, row in enumerate(rows)]
    return [(p.signal_index, p.direction) for p in plans(STRATEGIES[name], candles)]


class EveryStrategyTests(unittest.TestCase):
    def test_every_strategy_gives_plans_in_both_directions(self) -> None:
        candles = random_candles(31, 9000)
        bars = Bars(candles, **context(candles))
        for name, entry in STRATEGIES.items():
            with self.subTest(strategy=name):
                self.assertEqual({p.direction for p in plans(entry, bars)}, {"LONG", "SHORT"})

    def test_the_short_side_is_the_long_side_upside_down(self) -> None:
        candles = random_candles(32, 5000)
        up = Bars(shifted(candles, False), **context(candles))
        down = Bars(shifted(candles, True), **context(candles, upside_down=True))
        for name, entry in STRATEGIES.items():
            with self.subTest(strategy=name):
                ours = {(s.index, s.direction) for s in signals(entry, up)}
                mirror = {(s.index, OPPOSITE[s.direction]) for s in signals(entry, down)}
                self.assertGreater(len(ours), 5)
                # Money flow and band width divide by the price, which a mirror changes a little.
                self.assertLessEqual(len(ours ^ mirror), 0.01 * len(ours) + 1)

    def test_a_rejected_strategy_says_which_direction_was_tested(self) -> None:
        for name, entry in STRATEGIES.items():
            if entry["evidence"]["crypto_history"] == "REJECTED":
                with self.subTest(strategy=name):
                    self.assertIn("不合格", entry["suited_market"]["tested"])
                    self.assertTrue(entry["evidence"]["note"])


class ExampleTests(unittest.TestCase):
    def test_inside_bar_waits_for_the_close_outside(self) -> None:
        rows = [*quiet(20), (100, 100.5, 99.5, 100.2), (100.2, 101.5, 100, 101.2)]
        self.assertEqual(run("strategy.inside_bar", rows), [(21, "LONG")])
        rows[-1] = (100.2, 101.5, 100, 100.4)  # only the shadow left the inside bar
        self.assertEqual(run("strategy.inside_bar", rows), [])

    def test_channel_breakout_uses_only_earlier_bars(self) -> None:
        rows = [*quiet(25), (100, 102, 99.5, 101.5), (101.5, 102.5, 101, 101.8)]
        self.assertEqual(run("strategy.channel_breakout", rows), [(25, "LONG")])

    def test_nr7_needs_the_narrowest_range_of_seven(self) -> None:
        rows = [*quiet(20), (100, 100.3, 99.8, 100.1), (100.1, 101.2, 100, 101)]
        self.assertEqual(run("strategy.nr7_breakout", rows), [(21, "LONG")])
        rows[15] = (100, 100.2, 99.9, 100.1)  # a narrower bar inside the seven
        self.assertEqual(run("strategy.nr7_breakout", rows), [])

    def test_outside_bar_and_consecutive_closes(self) -> None:
        rows = [*quiet(20), (100, 102, 98, 101.5)]
        self.assertEqual(run("strategy.outside_bar", rows), [(20, "LONG")])
        rows = [*quiet(20), (100, 101, 99, 100.3), (100.3, 101, 99, 100.6), (100.6, 101, 99, 100.9)]
        self.assertEqual(run("strategy.consecutive_closes", rows), [(21, "LONG")])

    def test_golden_cross_after_a_fall_and_a_rise(self) -> None:
        candles = path_candles([(0, 200), (260, 100), (460, 220)])
        found = plans(STRATEGIES["strategy.golden_cross"], candles)
        self.assertEqual([p.direction for p in found], ["LONG"])
        self.assertGreater(found[0].signal_index, 260)

    def test_rsi2_buys_a_dip_above_the_long_average_only(self) -> None:
        rising = path_candles([(0, 100), (240, 200), (246, 190)])
        falling = path_candles([(0, 200), (240, 100), (246, 90)])
        entry = STRATEGIES["strategy.rsi2_pullback"]
        self.assertIn("LONG", {p.direction for p in plans(entry, rising)})
        self.assertNotIn("LONG", {p.direction for p in plans(entry, falling)})

    def test_failed_breakout_sells_the_return_under_the_swing_high(self) -> None:
        corners = [(0, 100), (20, 101), (30, 110), (40, 104), (52, 112), (58, 105)]
        found = plans(STRATEGIES["strategy.failed_breakout"], path_candles(corners))
        shorts = [p for p in found if p.direction == "SHORT"]
        self.assertEqual(len(shorts), 1)
        self.assertGreater(shorts[0].stop, 112)

    def test_the_trailing_stop_of_the_rating_locks_in_a_profit(self) -> None:
        candles = path_candles([(0, 100), (230, 101), (290, 170), (320, 120)], noise=0.4)
        trades = replay(STRATEGIES["strategy.technical_rating"], candles)
        best = max(trades, key=lambda t: t.result_r)
        self.assertEqual((best.plan.direction, best.reason), ("LONG", "stop"))
        self.assertGreater(best.exit_price, best.entry_price)


if __name__ == "__main__":
    unittest.main()
