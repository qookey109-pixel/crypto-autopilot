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
