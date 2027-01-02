"""Read the frozen all-coin window from injected public clients. Nothing is stored."""

from __future__ import annotations

import math
import time
from array import array
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from http.client import HTTPException
from typing import Any, Protocol
from urllib.error import HTTPError

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.binance.vision import (
    BinanceVisionArchiveKey,
    BinanceVisionEvidenceError,
    _csv_rows_from_archive,
    ingest_kline_archive,
)
from crypto_autopilot.binance_funding import (
    BinanceFundingEvidenceError,
    BinanceVisionFundingArchiveKey,
    ingest_funding_archive,
)
from crypto_autopilot.features.market import FundingRateObservation
from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.models import Candle
from crypto_autopilot.research.pionex_all_coin_evaluation_v0_1 import (
    STEP_MS,
    contiguous_series,
)
from crypto_autopilot.research.trend_family_evaluation_v0_1 import (
    SymbolSeries,
    aggregate,
    utc_ms,
)

PAGE = 500
FUNDING_STEP_MS = 8 * 60 * 60_000
QUARTER_MS = 15 * 60_000


class AllCoinSourceError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class TakerCandle(Candle):
    """A candle with its traded value and the part that takers bought, both in USDT."""

    value: float
    taker_buy_value: float


def with_taker_values(
    key: BinanceVisionArchiveKey, archive: bytes, candles: Sequence[Candle]
) -> list[Candle]:
    """Add the two columns of the same archive that a plain candle leaves out."""

    output: list[Candle] = []
    for row, c in zip(_csv_rows_from_archive(key, archive), candles, strict=True):
        try:
            value, bought = float(row[7]), float(row[10])
        except (IndexError, ValueError) as error:
            raise BinanceVisionEvidenceError("the taker columns are missing") from error
        if not 0 <= bought <= value * (1 + 1e-9):
            raise BinanceVisionEvidenceError("takers cannot buy more than was traded")
        output.append(TakerCandle(c.time_ms, c.open, c.high, c.low, c.close, c.volume,
                                  value, bought))
    return output


@dataclass(frozen=True, slots=True)
class HalfHourCandle(Candle):
    """A 4-hour candle with the opens and closes of its eight half hours."""

    opens: array[float]
    closes: array[float]


@dataclass(frozen=True, slots=True)
class HourCandle(Candle):
    """A 4-hour candle with the open, high, low, close and volume of each of its hours in turn."""

    hours: array[float]


@dataclass(frozen=True, slots=True)
class QuarterCandle(Candle):
    """A 4-hour candle with the open, high, low, close and volume of its 15-minute candles."""

    quarters: array[float]


def _whole_steps(quarters: Sequence[Candle]) -> Iterator[Sequence[Candle]]:
    """Complete runs of sixteen 15-minute candles. An incomplete one is left out."""

    size, i = STEP_MS // QUARTER_MS, 0
    while i + size <= len(quarters):
        group = quarters[i : i + size]
        if group[0].time_ms % STEP_MS or group[-1].time_ms - group[0].time_ms != (
            STEP_MS - QUARTER_MS
        ):
            i += 1
            continue
        yield group
        i += size


def with_hours(quarters: Sequence[Candle]) -> list[Candle]:
    """Merge 15-minute candles into 4-hour ones that keep their hours."""

    output = []
    for group in _whole_steps(quarters):
        hours = aggregate(group, 4)
        output.append(HourCandle(
            group[0].time_ms, group[0].open, max(c.high for c in hours),
            min(c.low for c in hours), group[-1].close, sum(c.volume for c in hours),
            array("d", [v for c in hours for v in (c.open, c.high, c.low, c.close, c.volume)]),
        ))
    return output


def with_half_hours(quarters: Sequence[Candle]) -> list[Candle]:
    """Merge 15-minute candles into 4-hour ones that keep the opens and closes of half hours."""

    return [HalfHourCandle(
        group[0].time_ms, group[0].open, max(c.high for c in group), min(c.low for c in group),
        group[-1].close, sum(c.volume for c in group),
        array("d", [c.open for c in group[::2]]), array("d", [c.close for c in group[1::2]]),
    ) for group in _whole_steps(quarters)]


def with_quarters(quarters: Sequence[Candle]) -> list[Candle]:
    """Merge 15-minute candles into 4-hour ones that keep all of them."""

    return [QuarterCandle(
        group[0].time_ms, group[0].open, max(c.high for c in group), min(c.low for c in group),
        group[-1].close, sum(c.volume for c in group),
        array("d", [v for c in group for v in (c.open, c.high, c.low, c.close, c.volume)]),
    ) for group in _whole_steps(quarters)]


class PionexHistory(Protocol):
    def get_klines(
        self, symbol: str, interval: str, *, limit: int, end_time_ms: int | None
    ) -> list[Candle]: ...

    def get_funding_rates(
        self, symbol: str, *, limit: int, end_time_ms: int | None
    ) -> list[FundingRateObservation]: ...


def without_unknown_funding(
    candles: Sequence[Candle], funding: Sequence[FundingPoint]
) -> list[Candle]:
    """Drop candles for which the funding cost is unknown."""

    kept, i = [], 0
    times = [point.time_ms for point in funding]
    for candle in candles:
        while i < len(times) and times[i] <= candle.time_ms:
            i += 1
        # The gap between the payments around this candle.
        before = times[i - 1] if i else None
        after = times[i] if i < len(times) else None
        if before is None:
            known = after is not None and after - candle.time_ms <= FUNDING_STEP_MS
        elif after is None:
            known = candle.time_ms - before < FUNDING_STEP_MS
        else:
            known = after - before <= FUNDING_STEP_MS
        if known:
            kept.append(candle)
    return kept


def with_valid_range(
    candles: Sequence[Candle], maximum_error: float
) -> tuple[list[Candle], int, int]:
    """Repair a candle whose own open or close lies just outside its high and low.

    A larger error or an impossible price removes the candle, which leaves a gap.
    Returns the candles, the repaired count and the removed count.
    """

    kept, repaired, removed = [], 0, 0
    for c in candles:
        prices = (c.open, c.high, c.low, c.close)
        valid = all(math.isfinite(v) for v in (*prices, c.volume))
        if not valid or min(prices) <= 0 or c.volume < 0:
            removed += 1
            continue
        high, low = max(prices), min(prices)
        if (high, low) != (c.high, c.low):
            if max(high / c.high, c.low / low) - 1 > maximum_error:
                removed += 1
                continue
            repaired += 1
            c = replace(c, high=high, low=low)
        kept.append(c)
    return kept, repaired, removed


class _Reader:
    """Count requests, stop at the frozen limit and retry short failures."""

    def __init__(self, maximum: int, sleep: Callable[[float], None]):
        self.maximum = maximum
        self.requests = 0
        self.sleep = sleep

    def __call__(self, read: Callable[[], Any]) -> Any:
        for wait in (5, 70, None):
            if self.requests >= self.maximum:
                raise AllCoinSourceError("request limit reached")
            self.requests += 1
            try:
                return read()
            except HTTPError as error:
                if wait is None or error.code not in (429, 500, 502, 503, 504):
                    raise
            except (OSError, HTTPException):  # A lost or cut connection.
                if wait is None:
                    raise
            self.sleep(wait)
        raise AssertionError("unreachable")


def _pages(read: Callable[[int], list[Any]], start: int, end: int, moment: str) -> list[Any]:
    """Walk back from the end. Every page must be strictly older than the last."""

    rows: list[Any] = []
    cursor = end
    while cursor >= start:
        page = [row for row in read(cursor) if getattr(row, moment) <= cursor]
        if not page:
            break
        times = [getattr(row, moment) for row in page]
        if times != sorted(set(times)):
            raise AllCoinSourceError("provider rows are not in strict time order")
        rows = page + rows
        cursor = times[0] - 1
        if len(page) < PAGE:
            break
    return [row for row in rows if getattr(row, moment) >= start]


def load_pionex(
    client: PionexHistory,
    data: Mapping[str, Any],
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[list[SymbolSeries], list[dict[str, Any]], int]:
    start, end = utc_ms(data["start_utc"]), utc_ms(data["end_exclusive_utc"])
    reader = _Reader(int(data["maximum_requests"]), sleep)
    series, sources = [], []
    for symbol in data["symbols"]:
        candles = _pages(
            lambda cursor, s=symbol: reader(
                lambda: client.get_klines(s, data["source_interval"], limit=PAGE, end_time_ms=cursor)
            ),
            start,
            end - STEP_MS,
            "time_ms",
        )
        rates = _pages(
            lambda cursor, s=symbol: reader(
                lambda: client.get_funding_rates(s, limit=PAGE, end_time_ms=cursor)
            ),
            start,
            end - 1,
            "funding_time_ms",
        )
        funding = [FundingPoint(symbol, r.funding_time_ms, r.funding_rate) for r in rates]
        valid, repaired, removed = with_valid_range(
            candles, float(data["maximum_candle_range_error"])
        )
        usable = without_unknown_funding(valid, funding)
        parts = contiguous_series(symbol, usable, funding)
        series.extend(parts)
        sources.append(
            {
                "symbol": symbol,
                "candles": len(candles),
                "candles_range_repaired": repaired,
                "candles_removed_as_invalid": removed,
                "candles_without_funding": len(valid) - len(usable),
                "funding_rows": len(funding),
                "contiguous_parts": len(parts),
                "first_time_ms": candles[0].time_ms if candles else None,
                "rows_sha256": sha256_json(
                    [
                        [[c.time_ms, c.open, c.high, c.low, c.close, c.volume] for c in candles],
                        [[p.time_ms, p.rate] for p in funding],
                    ]
                ),
            }
        )
    return series, sources, reader.requests


def _month_range(first: str, last: str) -> list[str]:
    year, month = int(first[:4]), int(first[5:7])
    output = []
    while f"{year:04d}-{month:02d}" <= last:
        output.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return output


def load_delisted(
    read: Callable[[str], bytes | None],
    check: Mapping[str, Any],
    data: Mapping[str, Any],
    workers: int = 8,
) -> tuple[list[SymbolSeries], dict[str, Any]]:
    """Read delisted coins from Binance archives, up to their last traded candle.

    A missing or rejected month becomes a gap. Too many of them stop the run.
    `daily_files` names the days that a coin's monthly files miss. They are read
    from the daily files, and a missing daily file stops the run. `taker_values` keeps how
    much of the traded value takers bought. `half_hours` reads 15-minute files and keeps the
    half hours of each 4-hour candle. `hours` and `quarters` keep its hours and its 15-minute
    candles in the same way.
    """

    start = data["start_utc"][:7]
    stop = _month_range(start, data["end_exclusive_utc"][:7])[-2]

    def candles_of(key: BinanceVisionArchiveKey, archive: bytes, checksum: bytes) -> list[Candle]:
        bars = ingest_kline_archive(key, archive_bytes=archive, checksum_payload=checksum)
        if check.get("taker_values"):
            return with_taker_values(key, archive, bars.candles)
        if check.get("half_hours"):
            return with_half_hours(bars.candles)
        if check.get("hours"):
            return with_hours(bars.candles)
        if check.get("quarters"):
            return with_quarters(bars.candles)
        return list(bars.candles)

    def one(coin: Mapping[str, str]) -> tuple[tuple[SymbolSeries, ...], int, list[str]]:
        symbol = coin["symbol"]
        periods = _month_range(max(coin["first_month"], start), min(coin["last_month"], stop))
        candles: list[Candle] = []
        funding: list[FundingPoint] = []
        missing = []
        for period in periods:
            key = BinanceVisionArchiveKey(
                "klines", "monthly", symbol, check["source_interval"], period
            )
            rate_key = BinanceVisionFundingArchiveKey(symbol, period)
            files = [read(u) for u in (key.url, key.checksum_url, rate_key.url, rate_key.checksum_url)]
            if any(payload is None for payload in files):
                missing.append(f"{symbol} {period}: not published")
                continue
            try:
                bars = candles_of(key, files[0], files[1])
                rates = ingest_funding_archive(
                    rate_key,
                    archive_bytes=files[2],
                    checksum_payload=files[3],
                    cadence_jitter_tolerance_ms=check["funding_timestamp_tolerance_ms"],
                )
            except (BinanceVisionEvidenceError, BinanceFundingEvidenceError) as error:
                missing.append(f"{symbol} {period}: {type(error).__name__}")
                continue
            candles.extend(bars)
            funding.extend(
                FundingPoint(symbol, p.funding_time_ms, p.rate) for p in rates.observations
            )
        for item in check.get("daily_files", ()):
            for day in item["days"] if symbol in item["symbols"] else ():
                key = BinanceVisionArchiveKey(
                    "klines", "daily", symbol, check["source_interval"], day
                )
                archive, checksum = read(key.url), read(key.checksum_url)
                if archive is None or checksum is None:
                    raise AllCoinSourceError(f"daily file missing: {symbol} {day}")
                candles.extend(candles_of(key, archive, checksum))
        candles.sort(key=lambda c: c.time_ms)
        while candles and candles[-1].volume <= 0:
            candles.pop()
        return contiguous_series(symbol, candles, funding), len(periods), missing

    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(one, check["coins"]))
    months = sum(count for _, count, _ in results)
    missing = [line for _, _, lines in results for line in lines]
    if len(missing) > months * float(check["maximum_missing_month_share"]):
        raise AllCoinSourceError(
            f"{len(missing)} of {months} delisted coin months are missing:\n" + "\n".join(missing)
        )
    return [item for parts, _, _ in results for item in parts], {
        "coin_months": months,
        "missing_months": missing,
    }
