"""The daily market context with synthetic providers. No network access."""
from __future__ import annotations

import io
import json
import sys
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_github_paper_continuous_v0_1 as paper  # noqa: E402
import test_github_paper_continuous_v0_1 as runner  # noqa: E402

from crypto_autopilot.models import Candle  # noqa: E402
from crypto_autopilot.paper import daily_market_context_v0_1 as daily  # noqa: E402

HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
START = runner.START
YESTERDAY = "2026-12-21"


class ContextMarket(runner.Market):
    """The runner's market plus 1D bars that rise every day."""

    def __init__(self, now: int) -> None:
        super().__init__(now)
        self.daily_reads: list[tuple[str, int]] = []

    def get_klines(self, symbol, interval, *, limit, end_time_ms):
        if interval != "1D":
            return super().get_klines(symbol, interval, limit=limit, end_time_ms=end_time_ms)
        self.daily_reads.append((symbol, end_time_ms))
        first = end_time_ms + 1 - limit * DAY_MS
        return [Candle(time_ms=first + i * DAY_MS, open=100 + i, high=102 + i, low=99 + i,
                       close=101 + i, volume=1000) for i in range(limit)]


class DeniedMarket:
    @staticmethod
    def get_klines(*args: object, **kwargs: object):
        raise AssertionError("No provider access expected")


def denied(first_ms: int, last_ms: int) -> bytes:
    raise AssertionError("No provider access expected")


def caps(first_ms: int, last_ms: int, change=lambda rows: rows) -> bytes:
    """Coins rise 2% a day, BTC 1% and ETH 2% of their first value."""
    rows = []
    for i, day in enumerate(range(first_ms, last_ms + 1, DAY_MS)):
        for asset in daily.ASSETS:
            growth = 1 + i / 100 if asset == "btc" else 1 + i / 50
            rows.append({"asset": asset, "time": daily.day_name(day) + "T00:00:00.000000000Z",
                         "PriceUSD": str(100 * growth),
                         "CapMrktEstUSD": str((4e12 if asset == "btc" else 1e11) * growth)})
    return json.dumps({"data": change(rows)}).encode()


def read(now: int, previous: dict | None = None, *, market: object | None = None, fetch=caps):
    context = paper.context_reader(market or ContextMarket(now), clock=lambda: now)
    return context(previous or {}, fetch=fetch)


class DailyContextTests(unittest.TestCase):
    def test_one_read_gives_the_regime_and_its_evidence(self) -> None:
        market = ContextMarket(START)
        record, regime = read(START, market=market)
        self.assertEqual((record["status"], regime.state), ("READY", "ALT_EXPANSION"))
        self.assertEqual(regime.available_at_ms, START)
        self.assertEqual(record["regime"]["state"], regime.state)
        days = record["days"]
        self.assertEqual((len(days), days[0]["day"], days[-1]["day"]),
                         (21, "2026-12-01", YESTERDAY))
        self.assertEqual(days[0]["total3_value"], 4e12)
        self.assertAlmostEqual(days[0]["btc_dominance_pct"], 100 * 4 / 8.1)
        self.assertAlmostEqual(regime.btc_return, 0.2)
        self.assertIn("CC BY-NC 4.0", record["attribution"])
        # Breadth reads the fixed 23 markets and only days that have closed.
        self.assertEqual(len({symbol for symbol, _ in market.daily_reads}), 23)
        self.assertEqual({end for _, end in market.daily_reads}, {START // DAY_MS * DAY_MS - 1})

    def test_each_day_is_used_once_and_only_before_noon(self) -> None:
        used = {"last_regime_day": YESTERDAY}
        noon = START // DAY_MS * DAY_MS + 12 * HOUR_MS
        for now, previous, status in ((START, used, "ALREADY_USED_TODAY"),
                                      (noon + 1, {}, "TOO_LATE_TODAY")):
            with self.subTest(status=status):
                record, regime = read(now, previous, market=DeniedMarket(), fetch=denied)
                self.assertEqual((record["status"], regime), (status, None))
        self.assertEqual(read(noon)[0]["status"], "READY")
        self.assertEqual(read(START + DAY_MS, used)[0]["last_regime_day"], "2026-12-22")

    def test_a_regime_is_repeated_for_24_hours_without_becoming_younger(self) -> None:
        stored, regime = read(START)

        def down(first_ms: int, last_ms: int) -> bytes:
            raise RuntimeError("COINMETRICS_REQUEST_FAILED")

        later, repeated = read(START + 2 * HOUR_MS, stored, market=DeniedMarket(), fetch=denied)
        self.assertEqual(repeated, regime)
        self.assertEqual(later, {"status": "ALREADY_USED_TODAY", "last_regime_day": YESTERDAY,
                                 "regime": asdict(regime)})
        # The next day could not be read. The stored regime ends 24 hours after its read.
        for age, expected in ((DAY_MS, regime), (DAY_MS + 1, None)):
            with self.subTest(age=age):
                record, repeated = read(START + age, json.loads(json.dumps(later)), fetch=down)
                self.assertEqual((record["status"], repeated), ("FAILED", expected))
                self.assertEqual("regime" in record, expected is not None)
        # A new read replaces it.
        _, newer = read(START + DAY_MS, later)
        self.assertEqual(newer.available_at_ms, START + DAY_MS)

    def test_incomplete_or_invalid_data_gives_no_regime(self) -> None:
        def changed(change):
            return lambda first, last: caps(first, last, change)

        def fails(error: Exception):
            def fetch(first_ms: int, last_ms: int) -> bytes:
                raise error
            return fetch

        class Gap(ContextMarket):
            def get_klines(self, symbol, interval, **kwargs):
                bars = super().get_klines(symbol, interval, **kwargs)
                return bars[1:] if symbol == "XRP_USDT_PERP" else bars

        previous = {"last_regime_day": "2026-12-20"}
        for case, changes, reason in (
            ("one coin short", {"fetch": changed(lambda rows: rows[:-1])},
             "COINMETRICS_DAYS_INCOMPLETE"),
            ("zero cap", {"fetch": changed(lambda rows: [*rows[:-1],
                                                         {**rows[-1], "CapMrktEstUSD": "0"}])},
             "COINMETRICS_VALUE_INVALID"),
            ("field missing", {"fetch": changed(lambda rows: [{"asset": "btc"}])},
             "CONTEXT_DATA_INVALID"),
            ("provider text", {"fetch": fails(ValueError("private provider text"))},
             "CONTEXT_DATA_INVALID"),
            ("down", {"fetch": fails(RuntimeError("COINMETRICS_REQUEST_FAILED"))},
             "COINMETRICS_REQUEST_FAILED"),
            ("one candle short", {"market": Gap(START)}, "CANDLES_INCOMPLETE"),
        ):
            with self.subTest(case=case):
                record, regime = read(START, previous, **changes)
                self.assertIsNone(regime)
                self.assertEqual(record, {"status": "FAILED", "reason": reason, **previous})

    def test_request_is_one_public_get_without_credentials(self) -> None:
        with patch.object(daily, "build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(b"{}")
            self.assertEqual(daily.fetch_market_caps(START - 20 * DAY_MS, START), b"{}")
            request = opener.return_value.open.call_args.args[0]
            opener.return_value.open.side_effect = URLError("private network text")
            with self.assertRaisesRegex(RuntimeError, "^COINMETRICS_REQUEST_FAILED$"):
                daily.fetch_market_caps(START, START)
        self.assertEqual(request.get_method(), "GET")
        self.assertTrue(request.full_url.startswith(daily.ENDPOINT + "?assets=btc,eth,usdt,"))
        self.assertIn("&start_time=2026-12-02&end_time=2026-12-22&", request.full_url)
        self.assertEqual({name.lower() for name in request.headers}, {"accept", "user-agent"})
        self.assertEqual(len(set(daily.ASSETS)), 42)


class RunnerContextTests(unittest.TestCase):
    """Whole cycles that read the daily context, against a disposable remote."""

    setUp = runner.ContinuousPaperTests.setUp
    work = runner.ContinuousPaperTests.work
    report = runner.ContinuousPaperTests.report

    def cycle(self, now: int, fetch=caps) -> dict:
        result = paper.run_cycle(
            self.remote, self.work(), client=ContextMarket(now), registry=runner.REGISTRY,
            pairs=runner.PAIRS, provenance=runner.PROVENANCE, clock=lambda: now,
            daily_context=lambda previous: read(now, previous, fetch=fetch),
        )
        return {**result, "report": self.report(result["commit"], result["slot"])}

    def test_regime_serves_the_later_decisions_of_the_day(self) -> None:
        first = self.cycle(START)
        self.assertEqual((first["decision"], first["market_context"]), ("NO_TRADE", "READY"))
        self.assertNotIn("REGIME_UNAVAILABLE", first["report"]["reason_codes"])
        self.assertIn("NO_ELIGIBLE_STRATEGY", first["report"]["reason_codes"])
        self.assertEqual(first["provider_requests"], 4)
        self.assertEqual(len(first["report"]["market"]["daily_context"]["days"]), 21)

        second = self.cycle(START + 2 * HOUR_MS, denied)
        self.assertEqual(second["market_context"], "ALREADY_USED_TODAY")
        self.assertNotIn("REGIME_UNAVAILABLE", second["report"]["reason_codes"])
        # The third cycle reads it from the second one.
        third = self.cycle(START + 4 * HOUR_MS, denied)
        for result in (second, third):
            market = result["report"]["market"]
            self.assertEqual(market["context_status"], "AVAILABLE")
            self.assertEqual(market["daily_context"]["regime"]["available_at_ms"], START)
            self.assertNotIn("days", market["daily_context"])

    def test_failure_is_recorded_and_the_next_cycle_may_read_again(self) -> None:
        def down(first_ms: int, last_ms: int) -> bytes:
            raise RuntimeError("COINMETRICS_REQUEST_FAILED")

        failed = self.cycle(START, down)
        self.assertEqual((failed["decision"], failed["market_context"]), ("NO_TRADE", "FAILED"))
        self.assertIn("REGIME_UNAVAILABLE", failed["report"]["reason_codes"])
        self.assertEqual(self.cycle(START + 2 * HOUR_MS)["market_context"], "READY")

    def test_slow_context_waits_for_the_next_slot(self) -> None:
        slot = paper.scheduled_at(START)
        now = [slot]

        def slow(previous):
            now[0] += 700_000
            return read(now[0], previous)

        result = paper.run_cycle(
            self.remote, self.work(), client=ContextMarket(slot + 900_000),
            registry=runner.REGISTRY, pairs=runner.PAIRS, provenance=runner.PROVENANCE,
            clock=lambda: now[0], daily_context=slow,
            sleep=lambda seconds: now.__setitem__(0, now[0] + round(seconds * 1000)),
        )
        self.assertEqual(result["slot"], paper.slot_id(slot + 900_000))


if __name__ == "__main__":
    unittest.main()
