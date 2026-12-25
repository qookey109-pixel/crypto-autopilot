"""Keep what the dashboard's coin table needs: a price, earlier prices and a week's line.

Everything comes from the tickers and bars the hourly coin refresh already reads, so
the table costs no extra request. This is a display, never an input to a strategy.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace

from crypto_autopilot.exchanges.pionex_usdt_pairs import CoinMarket
from crypto_autopilot.historical import INTERVAL_MS
from crypto_autopilot.models import Candle

MINUTE_MS = 60_000
HOUR_MS = INTERVAL_MS["60M"]
# The page asks for the price four hours before a trade that can be newer than this list.
RECENT_MS = 6 * HOUR_MS
# Most coins get new 1H bars only every fourth hour. The hourly ticker prices fill the gap.
SAME_PRICE_MINUTES = 20
# Seven days of 4H closes need one more close to start from.
WEEK_CLOSES = 7 * 6 + 1


def _closes(period: Mapping | None, step_ms: int) -> list[tuple[int, float]]:
    return [(bar[0] + step_ms, bar[4]) for bar in (period or {}).get("candles", ())]


def recent_prices(
    hourly: Mapping | None, seen: Sequence[Sequence[float]], *, at_ms: int,
) -> list[list[float]]:
    """Join the 1H closes and earlier ticker prices as [minute, price], oldest first."""
    first, last = (at_ms - RECENT_MS) // MINUTE_MS, at_ms // MINUTE_MS
    closes = {time_ms // MINUTE_MS: close for time_ms, close in _closes(hourly, HOUR_MS)}
    points = {
        int(minute): price for minute, price in seen
        if all(abs(minute - known) > SAME_PRICE_MINUTES for known in closes)
    } | closes
    return [[minute, points[minute]] for minute in sorted(points) if first <= minute <= last]


def spot_view(
    coin: CoinMarket, spot_bars: Callable[[str, str], Sequence[Candle]],
) -> tuple[CoinMarket, dict[str, dict]] | None:
    """Return the spot market of a coin and its bars, when the coin has both markets.

    The owner asked for spot prices on 2026-12-25. Until the spot bars have been read, the
    perpetual stays, so that a price and its changes always come from one market.
    """
    if coin.market != "PERP" or not coin.spot_symbol or coin.spot_price is None:
        return None
    periods = {
        name: {"candles": [[bar.time_ms, bar.open, bar.high, bar.low, bar.close]
                           for bar in spot_bars(coin.base, name)]}
        for name in ("1H", "4H")}
    if not all(period["candles"] for period in periods.values()):
        return None
    return replace(
        coin, symbol=coin.spot_symbol, market="SPOT", price=coin.spot_price,
        open_24h=coin.spot_open_24h, quote_amount_24h=coin.spot_quote_amount_24h), periods


def market_row(
    coin: CoinMarket, periods: Mapping[str, Mapping], previous: Mapping | None,
    *, previous_at_ms: int, at_ms: int,
) -> dict[str, object]:
    seen: list[Sequence[float]] = []
    # An earlier price of the other market would show a change that never happened.
    if previous and previous["symbol"] == coin.symbol:
        seen = [*previous["recent"], [previous_at_ms // MINUTE_MS, previous["price"]]]
    week = _closes(periods.get("4H"), INTERVAL_MS["4H"])[-WEEK_CLOSES:]
    # A coin that stopped trading keeps its old bars. They are not the last seven days.
    if week and at_ms - week[-1][0] > 2 * INTERVAL_MS["4H"]:
        week = []
    return {
        "id": coin.base,
        "symbol": coin.symbol,
        "market": coin.market,
        "class": coin.asset_class,
        "price": coin.price,
        "open24h": coin.open_24h,
        "amount24h": round(coin.quote_amount_24h),
        "recent": recent_prices(periods.get("1H"), seen, at_ms=at_ms),
        "weekEndMs": week[-1][0] if week else None,
        "week": [float(f"{close:.5g}") for _, close in week],
    }


def market_rows(
    coins: Sequence[CoinMarket], stored: Mapping[str, Mapping[str, Mapping]],
    previous: Mapping | None, *, at_ms: int,
    spot_bars: Callable[[str, str], Sequence[Candle]] = lambda base, period: (),
) -> list[dict[str, object]]:
    """Return a row for each coin that has a price, in the given order.

    A row shows the spot market where there is one. ``turnover24h`` adds the perpetual.
    """
    known = {row["id"]: row for row in (previous or {}).get("coins", ())}
    rows = []
    for coin in coins:
        shown, periods = spot_view(coin, spot_bars) or (coin, stored.get(coin.base, {}))
        if shown.price is not None:
            rows.append({
                **market_row(shown, periods, known.get(coin.base),
                             previous_at_ms=(previous or {}).get("pricesAtMs", 0), at_ms=at_ms),
                "turnover24h": round(coin.quote_amount_24h + coin.spot_quote_amount_24h)})
    return rows
