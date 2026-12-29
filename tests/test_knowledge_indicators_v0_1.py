from __future__ import annotations

import unittest

from crypto_autopilot.knowledge.bars import Bars
from crypto_autopilot.knowledge.rules import needs_talib, signals
from crypto_autopilot.models import Candle
from tests.test_knowledge_base_v0_1 import ENTRIES, HAS_TALIB, HOUR, random_candles

INDICATORS = {k: e for k, e in ENTRIES.items() if e["kind"] == "INDICATOR"}

# Our series, TA-Lib's function with its output, and the bars until both start alike.
SAME_AS_TALIB = [
    ("sma", {"period": 20}, "SMA", 0, {"timeperiod": 20}, 0),
    ("ema", {"period": 20}, "EMA", 0, {"timeperiod": 20}, 0),
    ("wma", {"period": 20}, "WMA", 0, {"timeperiod": 20}, 0),
    ("stddev", {"period": 20}, "STDDEV", 0, {"timeperiod": 20}, 0),
    ("highest", {"period": 20}, "DONCHIAN", 0, {"timeperiod": 20}, 0),
    ("lowest", {"period": 20}, "DONCHIAN", 2, {"timeperiod": 20}, 0),
    ("midpoint", {"period": 14}, "MIDPRICE", 0, {"timeperiod": 14}, 0),
    ("true_range", {}, "TRANGE", 0, {}, 1),
    ("atr", {"period": 14}, "ATR", 0, {"timeperiod": 14}, 300),
    ("rsi", {"period": 14}, "RSI", 0, {"timeperiod": 14}, 0),
    ("macd", {}, "MACD", 0, {}, 300),
    ("macd_signal", {}, "MACD", 1, {}, 300),
    ("macd_histogram", {}, "MACD", 2, {}, 300),
    ("bollinger", {"deviations": 2.0}, "BBANDS", 0, {"timeperiod": 20}, 0),
    ("bollinger", {"deviations": -2.0}, "BBANDS", 2, {"timeperiod": 20}, 0),
    ("percent_b", {}, "PERCENTB", 0, {"timeperiod": 20}, 0),
    ("stochastic_k", {}, "STOCH", 0, {"fastk_period": 14}, 0),
    ("stochastic_d", {}, "STOCH", 1, {"fastk_period": 14}, 0),
    ("cci", {"period": 20}, "CCI", 0, {"timeperiod": 20}, 0),
    ("williams_r", {}, "WILLR", 0, {}, 0),
    ("adx", {}, "ADX", 0, {}, 400),
    ("plus_di", {}, "PLUS_DI", 0, {}, 300),
    ("minus_di", {}, "MINUS_DI", 0, {}, 300),
    ("momentum", {}, "MOM", 0, {}, 0),
    ("rate_of_change", {}, "ROC", 0, {}, 0),
    ("mfi", {}, "MFI", 0, {}, 0),
    ("chaikin_money_flow", {}, "CMF", 0, {}, 0),
    ("linear_slope", {"period": 14}, "LINEARREG_SLOPE", 0, {}, 0),
    ("parabolic_sar", {}, "SAR", 0, {}, 60),
    ("supertrend", {}, "SUPERTREND", 0, {}, 400),
    ("supertrend_side", {}, "SUPERTREND", 1, {}, 400),
]


class IndicatorTests(unittest.TestCase):
    def test_every_indicator_gives_a_reading(self) -> None:
        bars = Bars(random_candles(41, 9000))
        for name, entry in INDICATORS.items():
            if name == "indicator.mass_index":
                continue  # needs a swell of the range, see the next test
            if HAS_TALIB or not needs_talib(entry["rule"]):
                with self.subTest(indicator=name):
                    found = {s.direction for s in signals(entry, bars)}
                    self.assertEqual(found, {d["direction"] for d in entry["rule"]["detect"]})

    @unittest.skipUnless(HAS_TALIB, "requirements/knowledge-base.txt is not installed")
    def test_mass_index_marks_a_range_that_swells_and_shrinks(self) -> None:
        sizes = [1.0] * 60 + [1.08**k for k in range(30)] + [1.08**30 * 0.9**k for k in range(40)]
        candles = [Candle(i * HOUR, 100, 100 + v, 100 - v, 100, 1) for i, v in enumerate(sizes)]
        found = signals(INDICATORS["indicator.mass_index"], candles)
        self.assertEqual(len(found), 1)
        self.assertGreater(found[0].index, 90)

    def test_an_indicator_has_no_trade_setup(self) -> None:
        self.assertEqual([k for k, e in INDICATORS.items() if e["rule"]["setups"]], [])

    @unittest.skipUnless(HAS_TALIB, "requirements/knowledge-base.txt is not installed")
    def test_our_series_agree_with_talib(self) -> None:
        bars = Bars(random_candles(42, 1500))
        for name, params, function, output, theirs, settle in SAME_AS_TALIB:
            with self.subTest(series=name, talib=function, output=output):
                ours = bars.series(name, **params)
                other = bars.talib(function, output, **theirs)
                compared = 0
                for i in range(settle, len(bars)):
                    if ours[i] is None or other[i] is None:
                        self.assertLess(i, 60, "one of them stays without a value")
                        continue
                    self.assertAlmostEqual(ours[i], other[i], delta=1e-6 * max(1, abs(other[i])))
                    compared += 1
                self.assertGreater(compared, 1000)

    def test_volume_profile_finds_the_busy_price(self) -> None:
        rows = [(100, 101, 99, 100, 1000)] * 60 + [(110, 111, 109, 110, 100)] * 40
        bars = Bars([Candle(i * HOUR, *row) for i, row in enumerate(rows)])
        self.assertAlmostEqual(bars.series("volume_profile", level="POC")[-1], 100, delta=0.5)
        self.assertLess(bars.series("volume_profile", level="VAH")[-1], 102)

    def test_daily_pivots_come_from_the_previous_full_day(self) -> None:
        day = [(100, 110, 90, 105, 1)] * 24 + [(105, 106, 104, 105, 1)] * 24
        bars = Bars([Candle(i * HOUR, *row) for i, row in enumerate(day)])
        pivot = bars.series("daily_pivot")
        self.assertEqual(pivot[:24], [None] * 24)
        self.assertAlmostEqual(pivot[24], (110 + 90 + 105) / 3)
        self.assertAlmostEqual(bars.series("daily_pivot", level="R1")[30], 2 * pivot[24] - 90)


if __name__ == "__main__":
    unittest.main()
