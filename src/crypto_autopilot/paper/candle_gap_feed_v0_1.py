"""Paper prices for irregular wake-ups, used by the recurring GitHub Paper account.

The recent-trade feed needs an unbroken tape of at most 500 trades, so it cannot
manage a position across hours without a run. This feed replays closed candles
instead. It walks them in time order and hands the existing lifecycle the first
bar that reaches the stop or the target. Doubt always resolves to the worse result:

- a new position enters at the current ask, never at an earlier price;
- the candle that spans the previous tick may trigger the stop, not the target;
- an unfilled entry remainder is never filled at past prices;
- a missing candle stops the run without publishing anything.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import astuple, dataclass
from typing import Protocol

from crypto_autopilot.features.market import OrderBookSnapshot
from crypto_autopilot.models import Candle
from crypto_autopilot.paper.cloud_loop_v0_1 import CloudLoopReviewRequired
from crypto_autopilot.paper.live_v0_1 import (
    LivePaperMarketFrame,
    _batch_status_by_proposal,
    _proposal_execution_map,
    _proposal_symbol,
)

MAX_CANDLES = 500
MAX_BOOK_SKEW_MS = 60_000
BOOK_DEPTH = 20
# Pionex interval names. "1M" is one minute. The finest one that covers the gap wins.
INTERVALS = (("1M", 60_000), ("5M", 300_000), ("15M", 900_000), ("60M", 3_600_000))


class CandleClient(Protocol):
    def get_order_book(self, symbol: str, *, limit: int) -> OrderBookSnapshot: ...
    def get_klines(
        self, symbol: str, interval: str, *, limit: int, end_time_ms: int | None,
    ) -> list[Candle]: ...


@dataclass(frozen=True, slots=True)
class HeldPosition:
    since_ms: int
    last_price: float
    stop_price: float
    target_price: float

    def __post_init__(self) -> None:
        if not 0 < self.stop_price < self.last_price < self.target_price:
            raise CloudLoopReviewRequired("HELD_POSITION_LEVELS_INVALID")


@dataclass(frozen=True, slots=True)
class PriceBar:
    time_ms: int
    open: float
    high: float
    low: float
    close: float


def held_positions(state: Mapping[str, object]) -> dict[str, HeldPosition]:
    """Read the exit levels of every open position from verified account state."""
    active = state.get("active_session")
    if active is None:
        return {}
    statuses = _batch_status_by_proposal(active["latest_batch_report"])
    evidence = _proposal_execution_map(active["session_report"])
    output: dict[str, HeldPosition] = {}
    for row in active["lifecycle_inputs"]:
        proposal = row["proposal_id"]
        if statuses.get(proposal) != "OPEN_POSITION":
            continue
        symbol = _proposal_symbol(evidence[proposal])
        if symbol in output:
            raise CloudLoopReviewRequired("HELD_SYMBOL_DUPLICATE")
        last = row["bars"][-1]
        output[symbol] = HeldPosition(
            since_ms=last["time_ms"], last_price=last["close"],
            stop_price=evidence[proposal]["decision"]["intent"]["stop_price"],
            target_price=row["target_price"],
        )
    return output


def candle_window(since_ms: int, tick_time_ms: int) -> tuple[str, int, int]:
    """Return the interval name, its width and the number of closed candles needed."""
    for name, width in INTERVALS:
        count = tick_time_ms // width - since_ms // width
        if count <= MAX_CANDLES:
            return name, width, count
    raise CloudLoopReviewRequired("CANDLE_GAP_TOO_LONG")


def checked_candles(
    candles: Sequence[Candle], *, first_ms: int, width: int, count: int,
) -> tuple[Candle, ...]:
    if [candle.time_ms for candle in candles] != [first_ms + i * width for i in range(count)]:
        raise CloudLoopReviewRequired("CANDLES_INCOMPLETE")
    for candle in candles:
        prices = (candle.open, candle.high, candle.low, candle.close)
        if (not all(math.isfinite(price) and price > 0 for price in prices)
                or candle.low != min(prices) or candle.high != max(prices)):
            raise CloudLoopReviewRequired("CANDLE_INVALID")
    return tuple(candles)


def exit_bar(held: HeldPosition, candles: Sequence[Candle], bid: float,
             tick_time_ms: int) -> tuple[PriceBar, bool]:
    """Return the first bar that reaches a level, or one quiet bar for the whole gap."""
    last = held.last_price
    bars = []
    if candles:
        # Part of this candle precedes the last tick, and maybe the entry itself.
        first = candles[0]
        bars.append(PriceBar(first.time_ms, last, last, min(first.low, last), last))
        bars += [PriceBar(c.time_ms, c.open, c.high, c.low, c.close) for c in candles[1:]]
    # Leaving a long position now would sell at the bid.
    bars.append(PriceBar(tick_time_ms, bid, bid, bid, bid))
    for bar in bars:
        if bar.low <= held.stop_price or bar.high >= held.target_price:
            return bar, True
    return PriceBar(tick_time_ms, last, max(last, *(bar.high for bar in bars)),
                    min(last, *(bar.low for bar in bars)), bid), False


class CandleGapFeed:
    """One order book, plus one candle window for a held position, per symbol."""

    def __init__(self, client: CandleClient) -> None:
        self.client = client
        self.held: dict[str, HeldPosition] = {}
        # The caller stores this list with the decision report.
        self.evidence: list[dict[str, object]] = []

    def bind(self, state: Mapping[str, object]) -> None:
        self.held = held_positions(state)

    def _book(self, symbol: str, tick_time_ms: int) -> tuple[OrderBookSnapshot, float, float]:
        book = self.client.get_order_book(symbol, limit=BOOK_DEPTH)
        levels = [value for level in (*book.bids, *book.asks) for value in level]
        if (book.symbol != symbol or not book.bids or not book.asks
                or not all(math.isfinite(value) and value > 0 for value in levels)):
            raise CloudLoopReviewRequired("ORDER_BOOK_INVALID")
        # The book is read after the decision, so it may be slightly newer than the tick.
        if abs(book.update_time_ms - tick_time_ms) > MAX_BOOK_SKEW_MS:
            raise CloudLoopReviewRequired("ORDER_BOOK_STALE")
        bid = max(price for price, _ in book.bids)
        ask = min(price for price, _ in book.asks)
        if bid > ask:
            raise CloudLoopReviewRequired("ORDER_BOOK_CROSSED")
        return book, bid, ask

    def fetch_frame(self, symbol: str, *, tick_time_ms: int,
                    since_ms: int) -> LivePaperMarketFrame:
        if tick_time_ms <= since_ms:
            raise CloudLoopReviewRequired("INVALID_MARKET_FRAME_WINDOW")
        book, bid, ask = self._book(symbol, tick_time_ms)
        held = self.held.get(symbol)
        row: dict[str, object] = {
            "symbol": symbol, "tick_ms": tick_time_ms, "bid": bid, "ask": ask,
            "book_time_ms": book.update_time_ms,
        }
        if held is None or held.since_ms != since_ms:
            bar = PriceBar(tick_time_ms, ask, ask, bid, bid)
            available = sum(price * size for price, size in book.asks)
            requests = 1
            row["use"] = "ENTRY_AT_CURRENT_ASK"
        else:
            name, width, count = candle_window(since_ms, tick_time_ms)
            candles: tuple[Candle, ...] = ()
            if count:
                candles = checked_candles(
                    self.client.get_klines(
                        symbol, name, limit=count,
                        end_time_ms=tick_time_ms // width * width - 1),
                    first_ms=since_ms // width * width, width=width, count=count,
                )
            bar, reached = exit_bar(held, candles, bid, tick_time_ms)
            available = 0.0
            requests = 1 + bool(count)
            encoded = json.dumps([astuple(candle) for candle in candles]).encode()
            row.update({
                "use": "HELD_POSITION", "since_ms": since_ms, "interval": name,
                "candle_count": count, "candles_sha256": hashlib.sha256(encoded).hexdigest(),
                "stop_price": held.stop_price, "target_price": held.target_price,
                "level_reached": reached,
                "bar": dict(zip(("time_ms", "open", "high", "low", "close"), astuple(bar))),
            })
        self.evidence.append(row)
        return LivePaperMarketFrame(
            provider="PIONEX_PUBLIC", symbol=symbol, time_ms=tick_time_ms,
            source_time_ms=min(book.update_time_ms, tick_time_ms),
            open=bar.open, high=bar.high, low=bar.low, close=bar.close,
            mark_price=(bid + ask) / 2, available_notional_usd=available,
            provider_request_count=requests, source_trade_count=0,
        )
