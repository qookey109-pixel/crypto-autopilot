"""Add the Binance spot price of each Pionex coin for the dashboard's market pages.

It reads public market data without a key: all day tickers in one request, then the
hourly bars of one week for each coin. The file is for display only. Plans, strategies
and the Paper account never read it.
"""
from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from crypto_autopilot.exchanges.pionex_usdt_pairs import CoinMarket
from crypto_autopilot.research.coin_market_v0_1 import HOUR_MS, market_row

CONFIG = "config/binance_spot_prices_v0_1.json"
SCHEMA = "qookey-binance-spot-prices-v0.1"
FILE = "binance.json"
WORKERS = 8
FOUR_HOURS_MS = 4 * HOUR_MS
# A pair that no longer trades keeps its last ticker.
OLD_TICKER_MS = HOUR_MS


class LimitReached(RuntimeError):
    """No more requests in this run."""


class BinanceSpot:
    """Public market data within our own limits, which are far below those of Binance."""

    def __init__(self, config: Mapping) -> None:
        self.base = config["market_data_base_url"]
        self.interval = 1 / config["requests_per_second"]
        self.request_limit = config["request_limit"]
        self.weight_limit = config["stop_at_weight_per_minute"]
        self.requests = 0
        self.stopped = False
        self._next = 0.0
        self._lock = Lock()

    def get(self, path: str, **params: object) -> list:
        with self._lock:
            if self.stopped or self.requests >= self.request_limit:
                raise LimitReached(path)
            self.requests += 1
            now = time.monotonic()
            wait = max(0.0, self._next - now)
            self._next = now + wait + self.interval
        time.sleep(wait)
        request = Request(f"{self.base}{path}?{urlencode(params)}", headers={"Accept": "application/json"})
        try:
            with urlopen(request, timeout=20) as response:
                if int(response.headers.get("x-mbx-used-weight-1m") or 0) >= self.weight_limit:
                    self.stopped = True
                return json.load(response)
        except HTTPError as error:
            # 429 asks to slow down and 418 is a ban. Neither gets another request.
            if error.code in (418, 429):
                self.stopped = True
            raise


def same_coins(rows: Sequence[Mapping], tickers: Sequence[Mapping], config: Mapping,
               *, now_ms: int) -> list[CoinMarket]:
    """Return the crypto coins that Binance trades at about the same price."""
    by_symbol = {ticker["symbol"]: ticker for ticker in tickers}
    coins = []
    for row in rows:
        ticker = by_symbol.get(f"{row['id']}USDT")
        if row["class"] != "crypto" or not row["price"] or ticker is None:
            continue
        price, opened = float(ticker["lastPrice"]), float(ticker["openPrice"])
        if (price <= 0 or now_ms - int(ticker["closeTime"]) > OLD_TICKER_MS or not ticker["count"]
                or abs(price / row["price"] - 1) > config["same_coin_price_tolerance"]):
            continue
        coins.append(CoinMarket(
            row["id"], ticker["symbol"], "BINANCE_SPOT", "crypto", None, price,
            opened if opened > 0 else None, float(ticker["quoteVolume"]), int(ticker["count"]), None))
    return coins


def periods_of(bars: Sequence[Sequence], *, now_ms: int) -> dict[str, dict]:
    """Return the closed hourly bars, and the last one of each full four hours, as closes."""
    closed = [(int(bar[0]), float(bar[4])) for bar in bars if int(bar[0]) + HOUR_MS <= now_ms]
    return {
        "1H": {"candles": [[start, close, close, close, close] for start, close in closed]},
        "4H": {"candles": [
            [start + HOUR_MS - FOUR_HOURS_MS, close, close, close, close]
            for start, close in closed if (start + HOUR_MS) % FOUR_HOURS_MS == 0]},
    }


def build(rows: Sequence[Mapping], config: Mapping, get: Callable[..., list], *, now_ms: int) -> dict:
    coins = same_coins(rows, get("/api/v3/ticker/24hr", type="MINI"), config, now_ms=now_ms)
    first = int(datetime.fromisoformat(config["not_before_utc"]).timestamp() * 1000)
    start = max(first, now_ms - config["hourly_bars"] * HOUR_MS)

    def bars_of(coin: CoinMarket) -> list:
        # Without its bars a coin still has a price and the change of a day.
        try:
            return get("/api/v3/klines", symbol=coin.symbol, interval="1h",
                       startTime=start, limit=config["hourly_bars"])
        except (LimitReached, OSError, ValueError):
            return []

    with ThreadPoolExecutor(WORKERS) as pool:
        bars = list(pool.map(bars_of, coins))
    return {
        "schema": SCHEMA, "authority": False, "mode": "RESEARCH_DISPLAY_ONLY", "status": "READY",
        "source": "BINANCE_SPOT_PUBLIC", "pricesAtMs": now_ms,
        "coins": [
            market_row(coin, periods_of(own, now_ms=now_ms), None, previous_at_ms=0, at_ms=now_ms)
            for coin, own in zip(coins, bars, strict=True)],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads((Path(__file__).resolve().parents[1] / CONFIG).read_text(encoding="utf-8"))
    market = json.loads((args.state / "market.json").read_text(encoding="utf-8"))
    client = BinanceSpot(config)
    prices = build(market["coins"], config, client.get, now_ms=time.time_ns() // 1_000_000)
    (args.state / FILE).write_text(
        json.dumps(prices, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n",
        encoding="utf-8")
    print(json.dumps({
        "coins": len(prices["coins"]), "withWeek": sum(bool(row["week"]) for row in prices["coins"]),
        "requests": client.requests, "stopped": client.stopped}))


if __name__ == "__main__":
    main()
