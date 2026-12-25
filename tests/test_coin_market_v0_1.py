from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from crypto_autopilot.exchanges.pionex_usdt_pairs import CoinMarket
from crypto_autopilot.models import Candle
from crypto_autopilot.research.coin_market_v0_1 import WEEK_CLOSES, market_row, market_rows
from scripts import run_coin_plans_v0_1 as runner

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / runner.CONFIG).read_text(encoding="utf-8"))
MINUTE = 60_000
HOUR = 60 * MINUTE
FULL_HOUR = int(datetime(2026, 12, 22, 12, tzinfo=UTC).timestamp() * 1000)
NOW = FULL_HOUR + 12 * MINUTE
COIN = CoinMarket("BTC", "BTC_USDT_PERP", "PERP", "crypto", None, 110.0, 99.0, 1e6, 5, 2.0)


def bars(count: int, step_ms: int, last_close_ms: int = FULL_HOUR) -> dict:
    """Bars whose close is the number of bars that follow it."""
    return {"candles": [
        [last_close_ms - (left + 1) * step_ms, 1, 1, 1, float(left)]
        for left in reversed(range(count))]}


def row(periods: dict, previous: dict | None = None, previous_at_ms: int = 0) -> dict:
    return market_row(COIN, periods, previous, previous_at_ms=previous_at_ms, at_ms=NOW)


def hours_ago(points: list) -> list[tuple[int, float]]:
    return [(round((NOW // MINUTE - minute) / 60), price) for minute, price in points]


def test_recent_prices_are_the_closes_of_the_last_six_hours() -> None:
    recent = row({"1H": bars(90, HOUR)})["recent"]
    assert hours_ago(recent) == [(5, 5.0), (4, 4.0), (3, 3.0), (2, 2.0), (1, 1.0), (0, 0.0)]
    assert recent[-1][0] * MINUTE == FULL_HOUR


def test_hourly_ticker_prices_fill_the_hours_without_a_new_bar() -> None:
    periods = {"1H": bars(90, HOUR, FULL_HOUR - 3 * HOUR)}
    previous = {"symbol": COIN.symbol, "price": 107.0, "recent": [
        [(NOW - 5 * HOUR) // MINUTE, 105.0], [(NOW - 2 * HOUR) // MINUTE, 106.0]]}
    recent = row(periods, previous, NOW - HOUR)["recent"]
    # The bar that closed five hours ago replaces the ticker price of the same time.
    assert hours_ago(recent) == [(5, 2.0), (4, 1.0), (3, 0.0), (2, 106.0), (1, 107.0)]


def test_week_line_has_seven_days_and_names_its_last_close() -> None:
    full = row({"4H": bars(90, 4 * HOUR)})
    assert len(full["week"]) == WEEK_CLOSES
    assert (full["week"][0], full["week"][-1]) == (42.0, 0.0)
    assert full["weekEndMs"] == FULL_HOUR
    assert (row({})["week"], row({})["weekEndMs"], row({})["recent"]) == ([], None, [])


def test_coin_that_stopped_trading_has_no_week_line() -> None:
    assert row({"4H": bars(90, 4 * HOUR, FULL_HOUR - 24 * HOUR)})["week"] == []


def test_coin_without_a_price_is_left_out_and_counted(tmp_path: Path) -> None:
    quiet = replace(COIN, base="AEVO", symbol="AEVO_USDT", market="SPOT", price=None, open_24h=None)
    assert [item["id"] for item in market_rows([COIN, quiet], {}, None, at_ms=NOW)] == ["BTC"]

    def publish(price: float, at_ms: int) -> dict:
        runner.publish(
            tmp_path, config=CONFIG, coins=[replace(COIN, price=price), quiet], regime=None,
            stored={}, charts={}, run={}, prices_at_ms=at_ms, now_ms=at_ms)
        return json.loads((tmp_path / "market.json").read_text(encoding="utf-8"))

    first = publish(100.0, NOW - HOUR)
    assert (first["authority"], first["withoutPrice"], first["coins"][0]["recent"]) == (False, 1, [])
    second = publish(110.0, NOW)
    assert second["coins"][0]["recent"] == [[(NOW - HOUR) // MINUTE, 100.0]]
    assert second["pricesAtMs"] == NOW

    (tmp_path / "market.json").write_text('{"schema": "other"}', encoding="utf-8")
    assert publish(120.0, NOW)["coins"][0]["recent"] == []


def test_spot_replaces_the_perpetual_once_its_bars_are_known() -> None:
    both = replace(COIN, spot_symbol="BTC_USDT", spot_price=112.0, spot_open_24h=100.0,
                   spot_quote_amount_24h=5e5)
    plans = {"BTC": {"1H": bars(90, HOUR), "4H": bars(90, 4 * HOUR)}}
    before = {"pricesAtMs": NOW - 2 * HOUR, "coins": [
        {"id": "BTC", "symbol": "BTC_USDT_PERP", "price": 7.0, "recent": []}]}

    def table(spot: dict) -> dict:
        return market_rows([both], plans, before, at_ms=NOW,
                           spot_bars=lambda base, period: spot.get(period, ()))[0]

    def candles(step: int) -> list[Candle]:
        return [Candle(FULL_HOUR - (left + 1) * step, 1, 1, 1, 500.0 + left, 1)
                for left in reversed(range(60))]

    waiting = table({"1H": candles(HOUR)})
    assert (waiting["symbol"], waiting["market"], waiting["price"]) == ("BTC_USDT_PERP", "PERP", 110.0)
    shown = table({"1H": candles(HOUR), "4H": candles(4 * HOUR)})
    assert (shown["symbol"], shown["market"], shown["price"], shown["open24h"]) == (
        "BTC_USDT", "SPOT", 112.0, 100.0)
    assert (shown["amount24h"], shown["turnover24h"], waiting["turnover24h"]) == (
        500_000, 1_500_000, 1_500_000)
    # Every earlier price is one of the spot market too.
    assert min([*shown["week"], *(price for _, price in shown["recent"])]) >= 500
