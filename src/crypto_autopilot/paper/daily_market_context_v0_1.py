"""One market-context observation per UTC day. The Paper runner keeps this off.

The regime rules need 21 evenly spaced observations. GitHub wakes the runner too
irregularly for 4H bars, so this uses the supported 1D grid: the first wake-up in
the first 12 hours of a UTC day records that day. Its values belong to one moment:
the CoinPaprika market totals and the last closed Pionex 60M bar of BTC and ETH.
Breadth comes from closed 1D bars of the fixed 23-market universe.

A missed day restarts the count. Nothing is filled in, carried over or back-dated.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, astuple

from crypto_autopilot.features.regime import (
    MarketRegimeObservation,
    MarketRegimeSnapshot,
    build_alt_breadth_series,
    build_market_regime_series,
)
from crypto_autopilot.models import Candle
from crypto_autopilot.paper.candle_gap_feed_v0_1 import checked_candles
from crypto_autopilot.paper.cloud_market_v0_1 import EARLIEST_CANDLE_MS, HOUR_MS
from crypto_autopilot.providers.context_forward_capture import (
    ETH_TICKER_URL,
    GLOBAL_URL,
    build_context_forward_snapshot,
)

DAY_MS = 86_400_000
DAYS_NEEDED = 21
BREADTH_BARS = 40
LATEST_CAPTURE_MS = 12 * HOUR_MS
REFERENCES = ("BTC_USDT_PERP", "ETH_USDT_PERP")
ATTRIBUTION = "Powered by CoinPaprika (https://coinpaprika.com)"
FIXED_CODE = re.compile(r"[A-Z][A-Z0-9_]+")
CONTEXT_ERRORS = (RuntimeError, ValueError, TypeError, KeyError, OverflowError)

Klines = Callable[..., Sequence[Candle]]


def _reason(error: Exception) -> str:
    # Only fixed reason codes reach the public ledger, never provider text.
    return str(error) if FIXED_CODE.fullmatch(str(error)) else "CONTEXT_DATA_INVALID"


def _observe(
    today: int, *, clock: Callable[[], int], get_klines: Klines, fetch: Callable[[str], bytes],
    contract: Mapping[str, object], lineage: bytes,
) -> dict[str, object]:
    bar_ms = clock() // HOUR_MS * HOUR_MS - HOUR_MS
    closes = [
        checked_candles(
            get_klines(symbol, "60M", limit=1, end_time_ms=bar_ms + HOUR_MS - 1),
            first_ms=bar_ms, width=HOUR_MS, count=1,
        )[0].close
        for symbol in REFERENCES
    ]
    totals, eth = fetch(GLOBAL_URL), fetch(ETH_TICKER_URL)
    # The existing contract rejects stale, future, mismatched or negative values.
    snapshot = build_context_forward_snapshot(
        config=contract, source_lineage_bytes=lineage, global_payload=totals,
        eth_payload=eth, capture_timestamp_ms=clock(),
    )
    return {
        "day_ms": today, "available_at_ms": snapshot.capture_timestamp_ms,
        "price_bar_ms": bar_ms, "btc_close": closes[0], "eth_close": closes[1],
        "total3_value": snapshot.total3_value,
        "btc_dominance_pct": snapshot.btc_dominance_pct,
        "provider_time_ms": min(snapshot.global_provider_timestamp_ms,
                                snapshot.eth_provider_timestamp_ms),
        "payload_sha256": [snapshot.global_raw_payload_sha256, snapshot.eth_raw_payload_sha256],
    }


def _regime(
    rows: Sequence[Mapping[str, object]], today: int, *, get_klines: Klines,
    members: Sequence[str],
) -> tuple[MarketRegimeSnapshot, str]:
    first = today - BREADTH_BARS * DAY_MS
    if first < EARLIEST_CANDLE_MS:
        raise ValueError("HOLDOUT_OR_PRE_AUTHORITY_WINDOW")
    markets = {
        symbol: checked_candles(
            get_klines(symbol, "1D", limit=BREADTH_BARS, end_time_ms=today - 1),
            first_ms=first, width=DAY_MS, count=BREADTH_BARS,
        )
        for symbol in members
    }
    breadth = build_alt_breadth_series(markets, "1D", excluded_symbols=REFERENCES)
    observations = [
        MarketRegimeObservation(
            time_ms=row["day_ms"], available_at_ms=row["available_at_ms"],
            btc_close=row["btc_close"], eth_close=row["eth_close"],
            total3_value=row["total3_value"], btc_dominance_pct=row["btc_dominance_pct"],
            alt_breadth_above_ema20=bars.above_ema20_ratio,
            alt_breadth_positive_momentum=bars.positive_momentum_ratio,
        )
        for row, bars in zip(rows, breadth[-DAYS_NEEDED:], strict=True)
    ]
    regime = build_market_regime_series(observations, "1D")[-1]
    encoded = json.dumps({symbol: [astuple(bar) for bar in bars]
                          for symbol, bars in sorted(markets.items())}).encode()
    return regime, hashlib.sha256(encoded).hexdigest()


def update_daily_context(
    history: Sequence[Mapping[str, object]], *, clock: Callable[[], int], get_klines: Klines,
    fetch: Callable[[str], bytes], contract: Mapping[str, object], lineage: bytes,
    members: Sequence[str],
) -> tuple[dict[str, object], MarketRegimeSnapshot | None]:
    """Return the record to store and today's regime, when the evidence supports one."""
    rows = [dict(row) for row in history]
    now = clock()
    today = now // DAY_MS * DAY_MS
    requests = {"pionex": 0, "coinpaprika": 0}

    def klines(*args: object, **kwargs: object) -> Sequence[Candle]:
        requests["pionex"] += 1
        return get_klines(*args, **kwargs)

    def macro(url: str) -> bytes:
        requests["coinpaprika"] += 1
        return fetch(url)

    def record(status: str, **extra: object) -> dict[str, object]:
        return {"status": status, "observations": rows, "days_needed": DAYS_NEEDED,
                "requests": requests, "attribution": ATTRIBUTION, **extra}

    if rows and rows[-1]["day_ms"] >= today:
        return record("ALREADY_OBSERVED_TODAY"), None
    if now - today > LATEST_CAPTURE_MS:
        return record("TOO_LATE_TODAY"), None
    try:
        row = _observe(today, clock=clock, get_klines=klines, fetch=macro,
                       contract=contract, lineage=lineage)
    except CONTEXT_ERRORS as error:
        return record("CAPTURE_FAILED", reason=_reason(error)), None
    if rows and rows[-1]["day_ms"] != today - DAY_MS:
        rows = []
    rows = [*rows, row][-DAYS_NEEDED:]
    if len(rows) < DAYS_NEEDED:
        return record("COLLECTING"), None
    try:
        regime, breadth_sha256 = _regime(rows, today, get_klines=klines, members=members)
    except CONTEXT_ERRORS as error:
        return record("BREADTH_FAILED", reason=_reason(error)), None
    return record("READY", regime=asdict(regime), breadth_sha256=breadth_sha256), regime
