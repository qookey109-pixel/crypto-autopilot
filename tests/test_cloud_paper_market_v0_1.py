import unittest
from dataclasses import replace
from datetime import UTC, datetime

from crypto_autopilot.features.regime import MarketRegimeSnapshot
from crypto_autopilot.models import BookTicker, Candle, MarketTicker
from crypto_autopilot.paper.cloud_market_v0_1 import (
    EARLIEST_CANDLE_MS, HOUR_MS, MarketInputRejected, analyze_capture,
    capture_market, validate_window, validated_candles,
)

NOW = int(datetime(2026, 9, 27, 8, 7, tzinfo=UTC).timestamp() * 1000)


def bars(now=NOW):
    end = now // HOUR_MS * HOUR_MS
    return [Candle(time_ms=end - (240 - i) * HOUR_MS,
                   open=100 + i, high=102 + i, low=99 + i,
                   close=101 + i, volume=1000) for i in range(240)]


class Client:
    def __init__(self):
        self.calls = []

    def list_perpetual_symbols(self):
        self.calls.append("symbols")
        return ["BTC_USDT_PERP", "UNKNOWNX_USDT_PERP"]

    def list_perpetual_tickers(self):
        self.calls.append("tickers")
        return [MarketTicker(symbol=s, close=340, base_volume=1000,
                             quote_amount=1000000, trade_count=100)
                for s in ["BTC_USDT_PERP", "UNKNOWNX_USDT_PERP"]]

    def list_perpetual_book_tickers(self):
        self.calls.append("books")
        return [BookTicker(symbol=s, bid_price=340, bid_size=10,
                           ask_price=340.1, ask_size=10, timestamp_ms=NOW)
                for s in ["BTC_USDT_PERP", "UNKNOWNX_USDT_PERP"]]

    def get_klines(self, symbol, interval, *, limit, end_time_ms):
        self.calls.append(symbol)
        return bars()


class ManyCoins(Client):
    """Thirty coins. C00 is the most traded one."""

    names = [f"C{i:02}_USDT_PERP" for i in range(30)]

    def __init__(self, **changed):
        super().__init__()
        self.changed = changed

    def list_perpetual_symbols(self):
        return self.names

    def list_perpetual_tickers(self):
        return [replace(super(ManyCoins, self).list_perpetual_tickers()[0], symbol=name,
                        quote_amount=1_000_000 - i) for i, name in enumerate(self.names)]

    def list_perpetual_book_tickers(self):
        return [replace(super(ManyCoins, self).list_perpetual_book_tickers()[0], symbol=name)
                for name in self.names]

    def get_klines(self, symbol, interval, *, limit, end_time_ms):
        self.calls.append(symbol)
        return self.changed.get(symbol[:3], bars())


REGIME = MarketRegimeSnapshot(
    bar_time_ms=NOW - 24 * HOUR_MS, available_at_ms=NOW, btc_return=0.1, total3_return=0.2,
    eth_btc_return=0.1, btc_dominance_delta_pct_points=-1.0, alt_breadth_above_ema20=0.9,
    alt_breadth_positive_momentum=0.9, alt_expansion_votes=5, btc_concentration_votes=0,
    broad_risk_off_votes=0, state="ALT_EXPANSION")


class CloudMarketTests(unittest.TestCase):
    def analyze(self, client, **options):
        allowed = frozenset(name[:3] for name in client.names)
        capture = capture_market(client, as_of_ms=NOW, allowed_base_assets=allowed,
                                 before_request=lambda: None, target_size=20, **options)
        return capture, analyze_capture(capture, allowed_base_assets=allowed, regime=REGIME)

    def test_wide_capture_reads_the_strategy_coin_and_then_the_most_traded(self):
        client = ManyCoins()
        capture, report = self.analyze(client, first_symbols=frozenset({"C29_USDT_PERP"}))
        read = [name for name in client.calls if name.endswith("_PERP")]
        self.assertEqual(read, ["C29_USDT_PERP", *client.names[:19]])
        self.assertEqual(capture.requests_attempted, 23)
        self.assertEqual((report["market_status"], len(report["market_evidence"])),
                         ("CAPTURED", 20))
        # Every eligible coin is routed. The old limit of five would drop some.
        eligible = {row["symbol"] for row in report["opportunities"]["evaluated"]
                    if row["eligible"]}
        self.assertGreater(len(eligible), 5)
        self.assertEqual({route["symbol"] for route in report["routes"]}, eligible)

    def test_recently_listed_coin_is_skipped_but_a_broken_one_needs_review(self):
        _, report = self.analyze(ManyCoins(C03=bars()[-60:]))
        self.assertEqual(report["market_status"], "CAPTURED")
        self.assertEqual(report["rejected"], {"C03_USDT_PERP": "LISTED_RECENTLY"})
        self.assertEqual(len(report["market_evidence"]), 19)
        for broken in (bars()[-60:-1], bars()[-60:-30] + bars()[-29:], []):
            with self.subTest(count=len(broken)):
                _, report = self.analyze(ManyCoins(C03=broken))
                self.assertEqual(report["market_status"], "REVIEW_REQUIRED")

    def test_exact_post_holdout_boundary(self):
        self.assertEqual(EARLIEST_CANDLE_MS,
                         int(datetime(2026, 9, 4, tzinfo=UTC).timestamp() * 1000))

    def test_holdout_guard_precedes_any_request(self):
        client = Client()
        with self.assertRaisesRegex(MarketInputRejected, "HOLDOUT"):
            capture_market(client, as_of_ms=EARLIEST_CANDLE_MS,
                           allowed_base_assets=frozenset({"BTC"}),
                           before_request=lambda: None)
        self.assertEqual(client.calls, [])

    def test_capture_excludes_unknown_and_preserves_missing_context(self):
        client = Client()
        permits = []
        capture = capture_market(client, as_of_ms=NOW,
                                 allowed_base_assets=frozenset({"BTC"}),
                                 before_request=lambda: permits.append(True))
        self.assertEqual(capture.symbols, ("BTC_USDT_PERP",))
        self.assertEqual(len(permits), 4)
        report = analyze_capture(capture, allowed_base_assets=frozenset({"BTC"}))
        self.assertEqual(report["context_status"], "REGIME_UNAVAILABLE")
        self.assertEqual(report["candidate_specs"], [])
        self.assertFalse(report["execution_selection_performed"])
        self.assertEqual(report["market_evidence"]["BTC_USDT_PERP"]["bar_count"], 240)
        self.assertEqual(len(report["decision_trace"]), 1)
        trace = report["decision_trace"][0]
        self.assertEqual(trace["symbol"], "BTC_USDT_PERP")
        self.assertEqual(trace["input_status"], "ANALYZED")
        self.assertEqual(
            trace["opportunity_status"], "NOT_EVALUATED_REGIME_UNAVAILABLE",
        )
        self.assertEqual(
            trace["strategy_route_status"], "NOT_EVALUATED_REGIME_UNAVAILABLE",
        )
        self.assertEqual(
            trace["execution_selection_status"], "NOT_PERFORMED_BY_MARKET_ADAPTER",
        )
        self.assertEqual(trace["reason_codes"], ["REGIME_UNAVAILABLE"])

    def test_only_latest_hour_can_supply_paper_evidence(self) -> None:
        from test_opportunity_engine import regime

        allowed = frozenset({"BTC"})
        client = Client()
        capture = capture_market(
            client, as_of_ms=NOW, allowed_base_assets=allowed, before_request=lambda: None,
        )
        (symbol,) = capture.symbols
        rows = capture.candles[symbol]
        context = regime(available_at_ms=NOW)

        # At 19 quiet hours the ratio is zero. At 20 the denominator is zero.
        for quiet, recover in ((19, False), (20, False), (21, False), (21, True)):
            with self.subTest(quiet=quiet, recover=recover):
                changed = list(rows)
                changed[-quiet:] = [replace(c, volume=0.0) for c in rows[-quiet:]]
                if recover:
                    changed[-1] = rows[-1]
                report = analyze_capture(
                    replace(capture, candles={symbol: tuple(changed)}),
                    allowed_base_assets=allowed, regime=context,
                )
                (trace,) = report["decision_trace"]
                self.assertEqual(report["candidate_specs"], [])
                self.assertFalse(report["execution_selection_performed"])
                if quiet < 20 or recover:
                    self.assertEqual(trace["input_status"], "ANALYZED")
                    evidence = report["market_evidence"][symbol]
                    technical = evidence["technical"]
                    self.assertEqual(technical["bar_time_ms"], rows[-1].time_ms)
                    self.assertEqual(technical["available_at_ms"], NOW // HOUR_MS * HOUR_MS)
                    self.assertEqual(technical["volume_ratio"], 20.0 if recover else 0.0)
                else:
                    if symbol in report["market_evidence"]:
                        evidence = report["market_evidence"][symbol]
                        lag_ms = evidence["last_bar_ms"] - evidence["technical"]["bar_time_ms"]
                        self.fail(f"unready close published technical evidence {lag_ms} ms old")
                    self.assertEqual(trace["input_status"], "TECHNICAL_NOT_READY")
                    self.assertIn("TECHNICAL_EVIDENCE_UNAVAILABLE", trace["reason_codes"])
                    self.assertEqual(report["opportunity_status"], "NO_CANDIDATE")
                    self.assertEqual(report["routes"], [])
        self.assertEqual(client.calls, ["symbols", "tickers", "books", symbol])

    def test_fractional_volume_cannot_keep_a_quiet_hour_ready(self) -> None:
        from test_opportunity_engine import regime

        allowed = frozenset({"BTC"})
        capture = capture_market(
            Client(), as_of_ms=NOW, allowed_base_assets=allowed, before_request=lambda: None,
        )
        (symbol,) = capture.symbols
        # Repeated subtraction of 0.3 can leave a positive residual after 20 zero bars.
        for quiet, volume in ((19, 2.0**-60), (20, 0.3), (21, 0.3)):
            with self.subTest(quiet=quiet):
                rows = capture.candles[symbol]
                changed = tuple(
                    replace(c, volume=volume if i < len(rows) - quiet else 0.0)
                    for i, c in enumerate(rows)
                )
                report = analyze_capture(
                    replace(capture, candles={symbol: changed}),
                    allowed_base_assets=allowed, regime=regime(available_at_ms=NOW),
                )
                (trace,) = report["decision_trace"]
                if quiet == 19:
                    self.assertEqual(trace["input_status"], "ANALYZED")
                    evidence = report["market_evidence"][symbol]["technical"]
                    self.assertEqual(evidence["volume_ratio"], 0.0)
                else:
                    self.assertEqual(trace["input_status"], "TECHNICAL_NOT_READY")
                    self.assertNotIn(symbol, report["market_evidence"])
                    self.assertEqual(report["opportunity_status"], "NO_CANDIDATE")
                    self.assertEqual(report["candidate_specs"], [])

    def test_budget_rejection_precedes_provider(self):
        client = Client()
        def deny():
            raise RuntimeError("budget")
        with self.assertRaisesRegex(RuntimeError, "budget"):
            capture_market(client, as_of_ms=NOW,
                           allowed_base_assets=frozenset({"BTC"}), before_request=deny)
        self.assertEqual(client.calls, [])

    def test_missing_duplicate_unclosed_and_stale_bars_rejected(self):
        source = bars()
        for bad in (source[:10], source[:-1], source[:100] + source[101:],
                    source[:100] + source[99:]):
            with self.subTest(length=len(bad)):
                with self.assertRaises(MarketInputRejected):
                    validated_candles(bad, as_of_ms=NOW)
        with self.assertRaises(MarketInputRejected):
            validate_window(True)
