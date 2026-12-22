"""The once-per-day market context with synthetic providers. No network access."""
from __future__ import annotations

import json
import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_github_paper_continuous_v0_1 as paper  # noqa: E402
import test_github_paper_continuous_v0_1 as runner  # noqa: E402

from crypto_autopilot.models import Candle  # noqa: E402
from crypto_autopilot.providers.context_forward_capture import GLOBAL_URL  # noqa: E402

HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
START = runner.START


class ContextMarket(runner.Market):
    """BTC, ETH and 23 other markets that rise every day."""

    def __init__(self, now: int) -> None:
        super().__init__(now)
        self.daily_reads: list[tuple[str, int]] = []

    def get_klines(self, symbol, interval, *, limit, end_time_ms):
        if interval == "1D":
            self.daily_reads.append((symbol, end_time_ms))
            first = end_time_ms + 1 - limit * DAY_MS
            return [Candle(time_ms=first + i * DAY_MS, open=100 + i, high=102 + i, low=99 + i,
                           close=101 + i, volume=1000) for i in range(limit)]
        if limit == 1:
            day = (end_time_ms - START) / DAY_MS + 100
            price = 100 + day if symbol.startswith("BTC") else 10 + day
            return [Candle(time_ms=end_time_ms + 1 - HOUR_MS, open=price, high=price,
                           low=price, close=price, volume=1000)]
        return super().get_klines(symbol, interval, limit=limit, end_time_ms=end_time_ms)


def provider(now: int, *, age_ms: int = 60_000):
    """CoinPaprika totals: TOTAL3 rises and BTC dominance falls every day."""
    day = (now - START) / DAY_MS
    updated = (now - age_ms) // 1000

    def fetch(url: str) -> bytes:
        if url == GLOBAL_URL:
            return json.dumps({
                "market_cap_usd": 3e12 * (1 + day / 100), "last_updated": updated,
                "bitcoin_dominance_percentage": 50 - day / 10,
            }).encode()
        return json.dumps({
            "id": "eth-ethereum", "symbol": "ETH", "quotes": {"USD": {"market_cap": 4e11}},
            "last_updated": datetime.fromtimestamp(updated, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }).encode()

    return fetch


def denied(*args: object, **kwargs: object):
    raise AssertionError("No provider access expected")


class DeniedMarket:
    get_klines = staticmethod(denied)


def observe(rows, now: int, *, market: object | None = None, fetch=None):
    read = paper.context_reader(market or ContextMarket(now), fetch=fetch or provider(now),
                                clock=lambda: now)
    return read(rows)


def collect(days: int, *, last: int = START) -> list[dict]:
    rows: list[dict] = []
    for day in range(days):
        record, _ = observe(rows, last - (days - 1 - day) * DAY_MS)
        rows = record["observations"]
    return rows


class DailyContextTests(unittest.TestCase):
    def test_regime_starts_on_the_twenty_first_day_in_a_row(self) -> None:
        rows = collect(20, last=START - DAY_MS)
        self.assertEqual(len(rows), 20)
        self.assertEqual(rows[-1]["available_at_ms"], START - DAY_MS)
        market = ContextMarket(START)
        record, regime = observe(rows, START, market=market)
        self.assertEqual(record["status"], "READY")
        self.assertEqual(regime.state, "ALT_EXPANSION")
        self.assertEqual(regime.available_at_ms, START)
        self.assertEqual(record["requests"], {"pionex": 25, "coinpaprika": 2})
        self.assertEqual(record["regime"]["state"], regime.state)
        # Breadth reads the fixed 23 markets and only days that have closed.
        self.assertEqual(len({symbol for symbol, _ in market.daily_reads}), 23)
        self.assertEqual({end for _, end in market.daily_reads}, {START // DAY_MS * DAY_MS - 1})

        following, regime = observe(record["observations"], START + DAY_MS)
        self.assertEqual((following["status"], len(following["observations"])), ("READY", 21))
        self.assertEqual(following["observations"][0], record["observations"][1])
        self.assertTrue(regime.ready)

    def test_collecting_days_read_only_four_public_endpoints(self) -> None:
        record, regime = observe([], START)
        self.assertEqual((record["status"], regime), ("COLLECTING", None))
        self.assertEqual(record["requests"], {"pionex": 2, "coinpaprika": 2})
        self.assertIn("CoinPaprika", record["attribution"])

    def test_one_observation_per_day_and_none_after_noon(self) -> None:
        rows = collect(2)
        noon = START // DAY_MS * DAY_MS + 12 * HOUR_MS
        for stored, now, status in (
            (rows, START + HOUR_MS, "ALREADY_OBSERVED_TODAY"),
            (rows, noon + DAY_MS + 1, "TOO_LATE_TODAY"),
        ):
            with self.subTest(status=status):
                record, regime = observe(stored, now, market=DeniedMarket(), fetch=denied)
                self.assertEqual((record["status"], regime), (status, None))
                self.assertEqual(record["observations"], rows)
        self.assertEqual(observe(rows, noon + DAY_MS)[0]["status"], "COLLECTING")

    def test_missed_day_restarts_the_count(self) -> None:
        rows = collect(20, last=START - 2 * DAY_MS)
        record, regime = observe(rows, START)
        self.assertEqual((record["status"], regime), ("COLLECTING", None))
        self.assertEqual([row["day_ms"] for row in record["observations"]],
                         [START // DAY_MS * DAY_MS])

    def test_bad_provider_data_adds_no_observation(self) -> None:
        def leaky(url: str) -> bytes:
            raise ValueError("private provider text")

        def blocked(url: str) -> bytes:
            raise RuntimeError("COINPAPRIKA_REQUEST_FAILED")

        class Gap(ContextMarket):
            def get_klines(self, *args, **kwargs):
                return []

        rows = collect(3, last=START - DAY_MS)
        for case, changes, reason in (
            ("stale", {"fetch": provider(START, age_ms=3 * HOUR_MS)}, "CONTEXT_DATA_INVALID"),
            ("text", {"fetch": leaky}, "CONTEXT_DATA_INVALID"),
            ("blocked", {"fetch": blocked}, "COINPAPRIKA_REQUEST_FAILED"),
            ("no candle", {"market": Gap(START)}, "CANDLES_INCOMPLETE"),
        ):
            with self.subTest(case=case):
                record, regime = observe(rows, START, **changes)
                self.assertEqual((record["status"], record["reason"], regime),
                                 ("CAPTURE_FAILED", reason, None))
                self.assertEqual(record["observations"], rows)

    def test_one_incomplete_breadth_market_gives_no_regime(self) -> None:
        class Gap(ContextMarket):
            def get_klines(self, symbol, interval, **kwargs):
                bars = super().get_klines(symbol, interval, **kwargs)
                return bars[1:] if symbol == "XRP_USDT_PERP" else bars

        record, regime = observe(collect(20, last=START - DAY_MS), START, market=Gap(START))
        self.assertEqual((record["status"], record["reason"], regime),
                         ("BREADTH_FAILED", "CANDLES_INCOMPLETE", None))
        self.assertEqual(len(record["observations"]), 21)


class RunnerContextTests(unittest.TestCase):
    """Whole cycles that read the daily context, against a disposable remote."""

    setUp = runner.ContinuousPaperTests.setUp
    work = runner.ContinuousPaperTests.work
    report = runner.ContinuousPaperTests.report

    def context_cycle(self, now: int, read) -> dict:
        result = paper.run_cycle(
            self.remote, self.work(), client=ContextMarket(now), registry=runner.REGISTRY,
            allowed=frozenset({"BTC"}), provenance=runner.PROVENANCE, clock=lambda: now,
            daily_context=read,
        )
        return {**result, "report": self.report(result["commit"], result["slot"])}

    def test_ledger_carries_the_window_and_the_regime_reaches_the_decision(self) -> None:
        rows = collect(20, last=START - DAY_MS)
        first = self.context_cycle(START, lambda stored: observe(stored or rows, START))
        self.assertEqual((first["decision"], first["market_context"]), ("NO_TRADE", "READY"))
        self.assertNotIn("REGIME_UNAVAILABLE", first["report"]["reason_codes"])
        self.assertIn("NO_ELIGIBLE_STRATEGY", first["report"]["reason_codes"])
        self.assertEqual(first["provider_requests"], 4)

        # The next cycle reads the window from the ledger. An old regime is not reused.
        later = START + 2 * HOUR_MS
        second = self.context_cycle(later, lambda stored: observe(stored, later))
        self.assertEqual(second["market_context"], "ALREADY_OBSERVED_TODAY")
        self.assertEqual(second["report"]["market"]["daily_context"]["observations"],
                         first["report"]["market"]["daily_context"]["observations"])
        self.assertIn("REGIME_UNAVAILABLE", second["report"]["reason_codes"])

    def test_context_failure_still_records_the_decision(self) -> None:
        def blocked(url: str) -> bytes:
            raise RuntimeError("COINPAPRIKA_REQUEST_FAILED")

        result = self.context_cycle(START, lambda stored: observe(stored, START, fetch=blocked))
        self.assertEqual((result["decision"], result["market_context"]),
                         ("NO_TRADE", "CAPTURE_FAILED"))
        self.assertIn("REGIME_UNAVAILABLE", result["report"]["reason_codes"])

    def test_slow_context_waits_for_the_next_slot(self) -> None:
        slot = paper.scheduled_at(START)
        now = [slot]

        def slow(stored):
            now[0] += 700_000
            return observe(stored, now[0])

        result = paper.run_cycle(
            self.remote, self.work(), client=ContextMarket(slot + 900_000),
            registry=runner.REGISTRY, allowed=frozenset({"BTC"}), provenance=runner.PROVENANCE,
            clock=lambda: now[0], daily_context=slow,
            sleep=lambda seconds: now.__setitem__(0, now[0] + round(seconds * 1000)),
        )
        self.assertEqual(result["slot"], paper.slot_id(slot + 900_000))


if __name__ == "__main__":
    unittest.main()
