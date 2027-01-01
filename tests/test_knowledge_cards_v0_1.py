from __future__ import annotations

import copy
import json
import unittest
from datetime import timedelta

from crypto_autopilot.knowledge.bars import Bars, KnowledgeError, MissingDataError
from crypto_autopilot.knowledge.cards import card, cards
from crypto_autopilot.knowledge.rules import needs_data, plans, replay, signals
from crypto_autopilot.models import Candle
from crypto_autopilot.research.strategy_fit_v0_1 import SITUATIONS
from tests.test_knowledge_base_v0_1 import ENTRIES, ROOT, context, random_candles

TABLE = json.loads((ROOT / "config/strategy_fit_table_v0_1.json").read_text("utf-8"))
FOUR_HOURS = 4 * 3_600_000
DAY = 86_400_000
CRYPTO = {
    "strategy.funding_overheat": ["funding"],
    "strategy.leverage_flush_rebound": ["funding", "open_interest"],
    "strategy.open_interest_surge": ["open_interest"],
    "strategy.taker_volume_burst": ["taker_delta"],
}


class CryptoDataTests(unittest.TestCase):
    def test_only_four_entries_need_more_than_candles(self) -> None:
        found = {k: needs_data(e["rule"]) for k, e in ENTRIES.items() if needs_data(e["rule"])}
        self.assertEqual(found, CRYPTO)

    def test_missing_data_stops_the_rule_instead_of_finding_nothing(self) -> None:
        for name in CRYPTO:
            with self.subTest(entry=name), self.assertRaises(MissingDataError):
                signals(ENTRIES[name], random_candles(1, 300))

    def test_signals_do_not_change_when_later_data_arrives(self) -> None:
        candles = [
            Candle(i * FOUR_HOURS, c.open, c.high, c.low, c.close, c.volume)
            for i, c in enumerate(random_candles(51, 6000))
        ]
        other = context(candles)
        whole = Bars(candles, **other)
        for name in CRYPTO:
            found = plans(ENTRIES[name], whole)
            self.assertTrue(found, name)
            for cut in (found[0].signal_index + 1, 2500, 4800):
                with self.subTest(entry=name, cut=cut):
                    end = candles[cut - 1].time_ms + FOUR_HOURS
                    past = {k: [p for p in v if p[0] < end] for k, v in other.items()}
                    early = tuple(p for p in found if p.signal_index < cut)
                    self.assertEqual(plans(ENTRIES[name], Bars(candles[:cut], **past)), early)
                    self.assertEqual(plans(ENTRIES[name], Bars(candles[:cut], **other)), early)

    def test_a_payment_at_the_close_is_not_known_yet(self) -> None:
        candles = [Candle(i * DAY, 1, 1, 1, 1, 1) for i in range(3)]
        bars = Bars(candles, funding=[(0, 0.1), (DAY, 0.2), (2 * DAY, 0.4)])
        values = bars.series("funding_average", days=1)
        self.assertEqual([round(v, 9) for v in values], [0.1, 0.2, 0.4])
        self.assertEqual(
            Bars(candles, funding=[(3 * DAY, 0.1)]).series("funding_average", days=1), [None] * 3)

    def test_old_open_interest_counts_as_missing(self) -> None:
        candles = [Candle(i * DAY, 1, 1, 1, 1, 1) for i in range(3)]
        points = [(DAY - 60_000, 5.0), (2 * DAY - 2 * 3_600_000, 6.0), (3 * DAY, 7.0)]
        bars = Bars(candles, open_interest=points)
        self.assertEqual(bars.series("open_interest"), [5.0, None, None])

    def test_taker_delta_adds_up_inside_each_bar_and_may_be_missing(self) -> None:
        candles = [Candle(i * DAY, 1, 1, 1, 1, 1) for i in range(3)]
        bars = Bars(candles, taker_delta=[(0, 2.0), (DAY - 1, -5.0), (DAY, 1.0), (3 * DAY, 9.0)])
        self.assertEqual(bars.series("taker_delta"), [-3.0, 1.0, None])

    def test_the_exit_clock_starts_when_the_signal_ends_and_restarts_with_it(self) -> None:
        quarter = 900_000
        # Signal bars, and the minutes after the entry at which the trade has to be closed.
        for hits, minutes in (((40,), 60), ((40, 41), 75), ((40, 41, 45), 135),
                              ((40, 46), 60)):
            # Each burst is far larger than the one before, which is part of its average.
            volume = {i: 100.0 ** (n + 1) for n, i in enumerate(hits)}
            candles = [Candle(i * quarter, 100, 101, 99, 100, volume.get(i, 1)) for i in range(80)]
            bars = Bars(candles, taker_delta=[(c.time_ms, 1.0) for c in candles])
            trade = replay(ENTRIES["strategy.taker_volume_burst"], bars)[0]
            with self.subTest(hits=hits):
                self.assertEqual((trade.entry_index, trade.reason), (41, "exit_rule"))
                self.assertEqual((trade.exit_index - trade.entry_index) * 15, minutes)

    def test_points_must_be_in_time_order(self) -> None:
        with self.assertRaises(KnowledgeError):
            Bars(random_candles(1, 5), funding=[(5, 0.1), (5, 0.1)])


class CardTests(unittest.TestCase):
    def test_cards_repeat_the_finished_table_and_nothing_fits_yet(self) -> None:
        found = list(cards(TABLE))
        self.assertEqual({c.situation for c in found}, set(SITUATIONS))
        self.assertEqual(len(found), 30 * 6)
        self.assertFalse(any(c.verdict == "SUITABLE" for c in found))
        for item in found:
            cell = TABLE["periods"][item.period]["situations"][item.situation]["results"]
            self.assertEqual(item.trades, cell[item.strategy]["trades"])
            self.assertFalse(item.allows_research_trade(item.calculated_on))

    def test_a_strategy_without_a_test_has_no_card(self) -> None:
        for strategy, period in (("supertrend", "1D"), ("breakout", "1W")):
            with self.assertRaises(KnowledgeError):
                card(TABLE, strategy, period, "UP_QUIET")

    def test_a_card_expires_and_a_coin_can_only_lower_it(self) -> None:
        table = copy.deepcopy(TABLE)
        rows = table["periods"]["1D"]
        rows["situations"]["UP_QUIET"]["results"]["breakout"]["status"] = "FIT"
        rows["by_coin"] = {
            "BAD": {"breakout": {"UP_QUIET": [30, -1.0]}},
            "FEW": {"breakout": {"UP_QUIET": [29, -9.0]}},
            "GOOD": {"breakout": {"UP_QUIET": [50, 9.0]},
                     "trend-following": {"UP_QUIET": [50, 9.0]}},
        }
        whole = card(table, "breakout", "1D", "UP_QUIET")
        self.assertTrue(whole.allows_research_trade(whole.review_by))
        self.assertFalse(whole.allows_research_trade(whole.review_by + timedelta(days=1)))
        verdicts = {s: card(table, "breakout", "1D", "UP_QUIET", s).verdict
                    for s in ("BAD", "FEW", "GOOD", "NEW")}
        self.assertEqual(verdicts, {
            "BAD": "NOT_SUITABLE", "FEW": "SUITABLE", "GOOD": "SUITABLE", "NEW": "SUITABLE"})
        other = card(table, "trend-following", "1D", "UP_QUIET", "GOOD")
        self.assertNotEqual(other.verdict, "SUITABLE")


if __name__ == "__main__":
    unittest.main()
