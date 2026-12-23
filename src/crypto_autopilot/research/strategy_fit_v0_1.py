"""Say which tested strategy fits the present situation of one coin and time frame.

A situation is read from the closed bars of that coin alone. The answer comes from a
fixed table of past results in the same situation, so every past bar can be answered
again with the same result. No strategy here has passed validation: a fit is a
reference for research, never a qualification or an order.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from crypto_autopilot.backtest import LongTradePlan
from crypto_autopilot.models import Candle
from crypto_autopilot.research import channel_2140_methods_v0_1 as methods
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.short_and_grid_windows_v0_1 import ShortTradePlan
from crypto_autopilot.strategy_research_loop import StrategyCandidate
from crypto_autopilot.technical import _ema, _true_ranges, _wilder

TABLE_SCHEMA = "qookey-strategy-fit-table-v0.1"
INTERVALS = {"1H": "1h", "4H": "4h", "1D": "1d"}
DIRECTIONS = ("UP", "DOWN", "MIXED")
MOVEMENTS = ("ACTIVE", "QUIET")
SITUATIONS = tuple(f"{way}_{pace}" for way in DIRECTIONS for pace in MOVEMENTS)
MOVEMENT_BARS = 100

FITS = "FITS"
NONE_FITS = "NONE_FITS"
SHORT_HISTORY = "SHORT_HISTORY"
NO_TABLE = "NO_TABLE"


def situations(candles: Sequence[Candle]) -> tuple[str | None, ...]:
    """Name the situation at every closed bar, from that bar and earlier ones only.

    The direction follows the order of EMA20, EMA50 and EMA200. The movement compares
    ATR14, as a share of the price, with its median over the previous 100 bars.
    """
    closes = tuple(candle.close for candle in candles)
    fast, middle, slow = (_ema(closes, window) for window in (20, 50, 200))
    ranges = [None if a is None else a / c
              for a, c in zip(_wilder(_true_ranges(candles), 14), closes)]
    output: list[str | None] = []
    for i, average in enumerate(slow):
        if average is None:
            output.append(None)
            continue
        if fast[i] > middle[i] > average:
            way = "UP"
        elif fast[i] < middle[i] < average:
            way = "DOWN"
        else:
            way = "MIXED"
        usual = statistics.median(ranges[i - MOVEMENT_BARS : i])
        output.append(f"{way}_{'ACTIVE' if ranges[i] > usual else 'QUIET'}")
    return tuple(output)


@dataclass(frozen=True, slots=True)
class Choice:
    """The answer for one closed bar. ``past_trades`` counts the trades behind a fit."""

    reason: str
    situation: str | None = None
    strategy: str | None = None
    candidate_id: str | None = None
    past_trades: int = 0


def choices(
    candles: Sequence[Candle], period: str, table: Mapping[str, Any]
) -> tuple[Choice, ...]:
    """Answer for every closed bar. ``candles`` are unbroken closed bars of ``period``."""
    rows = table["periods"].get(period)
    if rows is None:
        return (Choice(NO_TABLE),) * len(candles)
    answers: dict[str | None, Choice] = {None: Choice(SHORT_HISTORY)}
    for name in SITUATIONS:
        key = rows["situations"][name]["choice"]
        if key is None:
            answers[name] = Choice(NONE_FITS, name)
        else:
            answers[name] = Choice(
                FITS, name, key, rows["strategies"][key]["candidate"]["candidate_id"],
                rows["situations"][name]["results"][key]["trades"])
    return tuple(answers[name] for name in situations(candles))


def choose(candles: Sequence[Candle], period: str, table: Mapping[str, Any]) -> Choice:
    """Answer for the last closed bar."""
    return choices(candles, period, table)[-1] if candles else Choice(SHORT_HISTORY)


@dataclass(frozen=True, slots=True)
class Strategy:
    key: str
    candidate: StrategyCandidate
    rules: Mapping[str, Any]
    holding_minutes: int


def load_strategies(table: Mapping[str, Any], period: str) -> dict[str, Strategy]:
    """Rebuild the tested candidates of one time frame from the table alone."""
    rows = table["periods"].get(period, {"strategies": {}})
    output = {}
    for key, row in rows["strategies"].items():
        stored = row["candidate"]
        candidate = StrategyCandidate(
            candidate_id=stored["candidate_id"], family=stored["family"],
            horizon=stored["horizon"], parameters=tuple(stored["parameters"].items()),
            hypothesis_sha256=stored["hypothesis_sha256"])
        output[key] = Strategy(
            key, candidate, rows["rules"], price.holding_minutes(candidate, rows["rules"]))
    return output


@dataclass(frozen=True, slots=True)
class LiveSeries(shared.SymbolSeries):
    """Unbroken closed bars of one time frame that may start and end at any bar."""

    def __post_init__(self) -> None:
        if not self.candles:
            raise shared.TrendEvaluationError("candles are required")


def signal_plans(
    strategy: Strategy, candles: Sequence[Candle], period: str, symbol: str
) -> tuple[LongTradePlan | ShortTradePlan, ...]:
    """Return every signal of one strategy on closed bars of its own time frame."""
    step = shared.INTERVAL_BARS[INTERVALS[period]] * shared.STEP_MS
    series = LiveSeries(symbol, tuple(candles), (), step)
    return methods.build_plans(series, strategy.candidate, strategy.rules)


@dataclass(frozen=True, slots=True)
class Signal:
    """A signal of the last closed bar, or an earlier one whose trade would still run.

    ``bars_ago`` counts from the last closed bar. A new signal enters at the next open,
    so its entry is the last close until that price exists.
    """

    strategy: str
    direction: str
    bars_ago: int
    entry: float
    stop: float
    target: float


def _runs_on(
    plan: LongTradePlan | ShortTradePlan, candles: Sequence[Candle], entry: int, holding_ms: int
) -> int | None:
    """Return the bar in which the trade ends, or nothing while it still runs."""
    long = isinstance(plan, LongTradePlan)
    for i in range(entry, len(candles)):
        bar = candles[i]
        stopped = bar.low <= plan.stop_price if long else bar.high >= plan.stop_price
        reached = bar.high >= plan.target_price if long else bar.low <= plan.target_price
        if stopped or reached or bar.time_ms - candles[entry].time_ms >= holding_ms:
            return i
    return None


def current_signal(
    strategy: Strategy, candles: Sequence[Candle], period: str, symbol: str
) -> Signal | None:
    """Follow one strategy with one position at a time, like the evaluation does."""
    if not candles:
        return None
    step = shared.INTERVAL_BARS[INTERVALS[period]] * shared.STEP_MS
    free = 0
    for plan in signal_plans(strategy, candles, period, symbol):
        signal = (plan.signal_time_ms - candles[0].time_ms) // step
        if signal < free:
            continue
        long = isinstance(plan, LongTradePlan)
        new = signal == len(candles) - 1
        entry = candles[signal].close if new else candles[signal + 1].open
        if (plan.target_price - entry) * (1 if long else -1) <= 0:
            continue
        end = None if new else _runs_on(plan, candles, signal + 1, strategy.holding_minutes * 60_000)
        if end is None:
            return Signal(strategy.key, "LONG" if long else "SHORT", len(candles) - 1 - signal,
                          entry, plan.stop_price, plan.target_price)
        free = end
    return None


def describe(
    candles: Sequence[Candle], period: str, table: Mapping[str, Any], symbol: str,
    *, strategies: Mapping[str, Strategy] | None = None,
) -> dict[str, Any]:
    """Return what the website and the traders read for the last closed bar.

    ``chosenThen`` says that the table named this strategy at the bar of its signal. A
    trade that follows the table enters at such a signal only. The situation is named for
    a time frame without a comparison too.
    """
    answers = choices(candles, period, table) or (Choice(SHORT_HISTORY),)
    answer = answers[-1]
    output: dict[str, Any] = {"reason": answer.reason, "version": table["version"]}
    if answer.reason == NO_TABLE:
        now = situations(candles)[-1]
        return {**output, "situation": now} if now else {**output, "reason": SHORT_HISTORY}
    if answer.situation is None:
        return output
    if strategies is None:
        strategies = load_strategies(table, period)
    signals = (current_signal(item, candles, period, symbol) for item in strategies.values())
    by_coin = table["periods"][period]["by_coin"]
    # The 1H results come from Binance, which writes BTC_USDT_PERP as BTCUSDT.
    own = by_coin.get(symbol) or by_coin.get(symbol.removesuffix("_PERP").replace("_", ""), {})
    return {
        **output,
        "situation": answer.situation,
        "strategy": answer.strategy,
        "signals": [
            {"strategy": s.strategy, "direction": s.direction, "barsAgo": s.bars_ago,
             "entry": s.entry, "stop": s.stop, "target": s.target,
             "chosenThen": answers[-1 - s.bars_ago].strategy == s.strategy}
            for s in signals if s is not None
        ],
        "ownTrades": {
            key: [cell[0], round(cell[1] / cell[0], 4)]
            for key, cells in own.items() if (cell := cells.get(answer.situation))
        },
    }


def public_table(table: Mapping[str, Any]) -> dict[str, Any]:
    """Return the part of the table that the website shows. Results of single coins stay out."""
    return {
        **{key: value for key, value in table.items() if key != "periods"},
        "periods": {
            period: {
                **{key: value for key, value in row.items() if key not in ("by_coin", "rules")},
                "strategies": {
                    key: {name: value for name, value in item.items() if name != "candidate"}
                    for key, item in row["strategies"].items()
                },
            }
            for period, row in table["periods"].items()
        },
    }
