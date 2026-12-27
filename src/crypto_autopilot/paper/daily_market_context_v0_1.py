"""Daily market regime from Coin Metrics Community data. The Paper runner keeps this off.

One keyless request returns the last 21 closed days for a fixed list of coins:
BTC and ETH prices, plus market caps for TOTAL3 and BTC dominance. Breadth comes
from closed Pionex 1D bars of the fixed 23-market universe. The existing regime
rules then compare the newest day with the day 20 bars earlier.

The window is an indicator lookback, like the candles of any other indicator. All
of it counts as known only from the moment it was read. A regime then serves the
decisions of the next 24 hours, until a newer one replaces it. Missing data gives no
new regime. Nothing is filled in, and no past decision is changed.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, astuple
from datetime import UTC, datetime
from http.client import HTTPException
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from crypto_autopilot.features.regime import (
    MarketRegimeObservation,
    MarketRegimeSnapshot,
    build_alt_breadth_series,
    build_market_regime_series,
)
from crypto_autopilot.models import Candle
from crypto_autopilot.paper.candle_gap_feed_v0_1 import checked_candles
from crypto_autopilot.paper.cloud_market_v0_1 import (
    EARLIEST_CANDLE_MS, HOUR_MS, REGIME_VALID_HOURS,
)

DAY_MS = 86_400_000
REGIME_DAYS = 21
BREADTH_BARS = 40
LATEST_READ_MS = 12 * HOUR_MS
MAX_BYTES = 1_048_576
# The 40 largest coins after BTC and ETH on 2026-12-21, without wrapped or staked
# versions of another coin. The list is fixed: a missing coin gives no regime.
BASKET = tuple(
    "usdt usdc bnb xrp sol trx hype zec leo usds doge xmr link usde ada dai xlm bch ltc cc "
    "rlusd xaut near uni usdg avax pyusd usdy sui gram hbar usd1 tao_bittensor shib "
    "u_unitedstables cro qnt ena okb pepe".split()
)
ASSETS = ("btc", "eth", *BASKET)
ENDPOINT = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
ATTRIBUTION = ("Coin Metrics Community data, CC BY-NC 4.0 "
               "(https://creativecommons.org/licenses/by-nc/4.0/). TOTAL3 and BTC dominance "
               "are sums over a fixed list of coins.")
FIXED_CODE = re.compile(r"[A-Z][A-Z0-9_]+")
CONTEXT_ERRORS = (RuntimeError, ValueError, TypeError, KeyError, OverflowError)

Klines = Callable[..., Sequence[Candle]]


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def day_name(day_ms: int) -> str:
    return datetime.fromtimestamp(day_ms / 1000, UTC).strftime("%Y-%m-%d")


def fetch_market_caps(first_ms: int, last_ms: int) -> bytes:
    """One public GET without key, retry or redirect."""
    query = urlencode({
        "assets": ",".join(ASSETS), "metrics": "PriceUSD,CapMrktEstUSD", "frequency": "1d",
        "start_time": day_name(first_ms), "end_time": day_name(last_ms), "page_size": 1000,
    }, safe=",")
    request = Request(f"{ENDPOINT}?{query}", headers={
        "Accept": "application/json", "User-Agent": "public-data-reader/0.1"})
    try:
        with build_opener(_NoRedirect).open(request, timeout=20) as response:
            body = response.read(MAX_BYTES + 1)
    except (URLError, HTTPException, OSError):
        raise RuntimeError("COINMETRICS_REQUEST_FAILED") from None
    if len(body) > MAX_BYTES:
        raise RuntimeError("COINMETRICS_RESPONSE_TOO_LARGE")
    return body


def _reason(error: Exception) -> str:
    # Only fixed reason codes reach the public ledger, never provider text.
    return str(error) if FIXED_CODE.fullmatch(str(error)) else "CONTEXT_DATA_INVALID"


def market_days(body: bytes, days: Sequence[int]) -> list[dict[str, object]]:
    values = {(row["asset"], row["time"]): (float(row["PriceUSD"]), float(row["CapMrktEstUSD"]))
              for row in json.loads(body)["data"]}
    names = {day: day_name(day) + "T00:00:00.000000000Z" for day in days}
    if values.keys() != {(asset, name) for asset in ASSETS for name in names.values()}:
        raise ValueError("COINMETRICS_DAYS_INCOMPLETE")
    if not all(math.isfinite(value) and value > 0 for pair in values.values() for value in pair):
        raise ValueError("COINMETRICS_VALUE_INVALID")
    rows = []
    for day, name in names.items():
        btc, eth = values["btc", name], values["eth", name]
        total3 = math.fsum(values[coin, name][1] for coin in BASKET)
        rows.append({
            "day": day_name(day), "btc_close": btc[0], "eth_close": eth[0],
            "total3_value": total3,
            "btc_dominance_pct": 100 * btc[1] / (btc[1] + eth[1] + total3),
        })
    return rows


def breadth_bars(day: int, get_klines: Klines, members: Sequence[str]) -> dict[str, tuple]:
    first = day - (BREADTH_BARS - 1) * DAY_MS
    if first < EARLIEST_CANDLE_MS:
        raise ValueError("HOLDOUT_OR_PRE_AUTHORITY_WINDOW")
    return {
        symbol: checked_candles(
            get_klines(symbol, "1D", limit=BREADTH_BARS, end_time_ms=day + DAY_MS - 1),
            first_ms=first, width=DAY_MS, count=BREADTH_BARS,
        )
        for symbol in members
    }


def _still_valid(previous: Mapping[str, object], now: int) -> MarketRegimeSnapshot | None:
    """Return the regime that the previous decision stored, unless it is too old."""
    stored = previous.get("regime")
    if stored is None:
        return None
    regime = MarketRegimeSnapshot(**stored)
    return regime if 0 <= now - regime.available_at_ms <= REGIME_VALID_HOURS * HOUR_MS else None


def update_daily_context(
    previous: Mapping[str, object], *, clock: Callable[[], int], get_klines: Klines,
    members: Sequence[str], fetch: Callable[[int, int], bytes] = fetch_market_caps,
) -> tuple[dict[str, object], MarketRegimeSnapshot | None]:
    """Return the record to store, and the newest regime that is still valid.

    One cycle a day reads a new regime. The others repeat it from the previous
    decision with the time of that read, so repeating never makes it younger.
    """
    now = clock()
    valid = _still_valid(previous, now)
    kept = {"last_regime_day": previous.get("last_regime_day"),
            **({"regime": asdict(valid)} if valid else {})}
    today = now // DAY_MS * DAY_MS
    day = today - DAY_MS
    if kept["last_regime_day"] == day_name(day):
        return {"status": "ALREADY_USED_TODAY", **kept}, valid
    if now - today > LATEST_READ_MS:
        return {"status": "TOO_LATE_TODAY", **kept}, valid
    days = [day - (REGIME_DAYS - 1 - i) * DAY_MS for i in range(REGIME_DAYS)]
    try:
        body = fetch(days[0], day)
        rows = market_days(body, days)
        bars = breadth_bars(day, get_klines, members)
        breadth = build_alt_breadth_series(bars, "1D")[-REGIME_DAYS:]
        known = clock()
        regime = build_market_regime_series([
            MarketRegimeObservation(
                time_ms=time_ms, available_at_ms=known, btc_close=row["btc_close"],
                eth_close=row["eth_close"], total3_value=row["total3_value"],
                btc_dominance_pct=row["btc_dominance_pct"],
                alt_breadth_above_ema20=ratio.above_ema20_ratio,
                alt_breadth_positive_momentum=ratio.positive_momentum_ratio,
            )
            for time_ms, row, ratio in zip(days, rows, breadth, strict=True)
        ], "1D")[-1]
    except CONTEXT_ERRORS as error:
        return {"status": "FAILED", "reason": _reason(error), **kept}, valid
    encoded = json.dumps({symbol: [astuple(bar) for bar in bars[symbol]]
                          for symbol in sorted(bars)}).encode()
    return {
        "status": "READY", "last_regime_day": day_name(day), "regime": asdict(regime),
        "days": rows, "coins": list(ASSETS), "attribution": ATTRIBUTION,
        "response_sha256": hashlib.sha256(body).hexdigest(),
        "breadth_sha256": hashlib.sha256(encoded).hexdigest(),
    }, regime
