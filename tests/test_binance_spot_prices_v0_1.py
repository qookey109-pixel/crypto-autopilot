from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError

import pytest

from scripts import read_binance_spot_prices_v0_1 as reader

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / reader.CONFIG).read_text(encoding="utf-8"))
HOUR = reader.HOUR_MS
FULL_HOUR = int(datetime(2026, 12, 25, 8, tzinfo=UTC).timestamp() * 1000)
NOW = FULL_HOUR + 12 * 60_000


def ticker(symbol: str, price: str, **values: object) -> dict:
    return {"symbol": symbol, "lastPrice": price, "openPrice": "100", "quoteVolume": "5000",
            "closeTime": NOW - 1_000, "count": 9} | values


def coin(coin_id: str, price: float | None = 100.0, kind: str = "crypto") -> dict:
    return {"id": coin_id, "price": price, "class": kind}


def test_only_the_same_crypto_coin_with_a_current_price_is_taken() -> None:
    rows = [coin("BTC"), coin("OTHER"), coin("OLD"), coin("IDLE"), coin("NONE"), coin("GOLD", kind="stock"),
            coin("BLANK", None)]
    tickers = [
        ticker("BTCUSDT", "104.5"), ticker("BTCUSDC", "104.5"),
        # The same name at another price is another coin.
        ticker("OTHERUSDT", "120"),
        ticker("OLDUSDT", "100", closeTime=NOW - reader.OLD_TICKER_MS - 1),
        ticker("IDLEUSDT", "100", count=0), ticker("GOLDUSDT", "100"), ticker("BLANKUSDT", "100"),
    ]
    found = reader.same_coins(rows, tickers, CONFIG, now_ms=NOW)
    assert [(item.base, item.symbol, item.market, item.price) for item in found] == [
        ("BTC", "BTCUSDT", "BINANCE_SPOT", 104.5)]


def test_the_file_names_its_source_and_leaves_out_the_open_bar() -> None:
    asked = []

    def get(path: str, **params: object) -> list:
        asked.append((path, params))
        if path.endswith("24hr"):
            return [ticker("BTCUSDT", "104.5"), ticker("ETHUSDT", "100")]
        if params["symbol"] == "ETHUSDT":
            raise reader.LimitReached(path)
        return [[FULL_HOUR - left * HOUR, "1", "1", "1", str(200 - left)] for left in range(172, -1, -1)]

    prices = reader.build([coin("BTC"), coin("ETH")], CONFIG, get, now_ms=NOW)
    assert (prices["source"], prices["authority"], prices["mode"]) == (
        "BINANCE_SPOT_PUBLIC", False, "RESEARCH_DISPLAY_ONLY")
    btc, eth = prices["coins"]
    assert (btc["symbol"], btc["market"], btc["price"], btc["amount24h"]) == ("BTCUSDT", "BINANCE_SPOT", 104.5, 5000.0)
    # 200 is the close of the bar that is still open.
    assert btc["week"][-1] == 199.0
    assert btc["weekEndMs"] == FULL_HOUR
    # Without its bars a coin keeps its price.
    assert (eth["price"], eth["week"]) == (100.0, [])
    assert len(asked) == 3


@pytest.mark.parametrize("day", [4, 6])
def test_bars_before_the_first_allowed_day_are_never_requested(day: int) -> None:
    starts = []

    def get(path: str, **params: object) -> list:
        if path.endswith("24hr"):
            return [ticker("BTCUSDT", "100", closeTime=now)]
        starts.append(params["startTime"])
        return []

    now = int(datetime(2026, 9, day, 9, tzinfo=UTC).timestamp() * 1000)
    reader.build([coin("BTC")], CONFIG, get, now_ms=now)
    assert starts == [int(datetime(2026, 9, 4, tzinfo=UTC).timestamp() * 1000)]


class Answer:
    def __init__(self, weight: int) -> None:
        self.headers = {"x-mbx-used-weight-1m": str(weight)}

    def __enter__(self) -> Answer:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read(self, *_: object) -> bytes:
        return b"[]"


def test_reading_stops_well_below_the_limits_of_binance(monkeypatch: pytest.MonkeyPatch) -> None:
    assert CONFIG["stop_at_weight_per_minute"] <= CONFIG["weight_per_minute_limit"] / 2
    fast = CONFIG | {"requests_per_second": 1e6}
    weights = iter([100, CONFIG["stop_at_weight_per_minute"]])
    monkeypatch.setattr(reader, "urlopen", lambda *_, **__: Answer(next(weights)))
    client = reader.BinanceSpot(fast)
    client.get("/a")
    client.get("/b")
    with pytest.raises(reader.LimitReached):
        client.get("/c")

    monkeypatch.setattr(reader, "urlopen", lambda *_, **__: Answer(1))
    client = reader.BinanceSpot(fast | {"request_limit": 1})
    client.get("/a")
    with pytest.raises(reader.LimitReached):
        client.get("/b")


@pytest.mark.parametrize("code", [418, 429])
def test_a_refusal_gets_no_second_request(monkeypatch: pytest.MonkeyPatch, code: int) -> None:
    def refuse(*_: object, **__: object) -> None:
        raise HTTPError("https://example.test", code, "slow down", None, None)

    monkeypatch.setattr(reader, "urlopen", refuse)
    client = reader.BinanceSpot(CONFIG)
    with pytest.raises(HTTPError):
        client.get("/a")
    with pytest.raises(reader.LimitReached):
        client.get("/b")
    assert client.requests == 1
