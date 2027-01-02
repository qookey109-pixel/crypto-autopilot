"""Turn the rule of one knowledge-base entry into signals and trade plans.

A rule is data, not code: conditions compare named series on closed candles. A signal on bar i
uses bars 0..i, and a plan is filled at the next open at the earliest. Nothing here sends an
order, reads a provider or claims that a rule earns money.
"""

from __future__ import annotations

import operator
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..backtest import LongTradePlan
from ..models import Candle
from .bars import NEEDS_DATA, Bars, KnowledgeError, Series
from .chart_patterns import DETECTORS, chart_events

Truth = list[bool]
COMPARISONS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}
DIRECTIONS = ("LONG", "SHORT", "NEUTRAL")


@dataclass(frozen=True, slots=True)
class Signal:
    entry_id: str
    direction: str
    index: int
    time_ms: int


@dataclass(frozen=True, slots=True)
class Plan:
    """What a rule would do. Entry is the open of the bar after signal_index."""

    entry_id: str
    direction: str
    signal_index: int
    signal_time_ms: int
    reference_close: float
    stop: float
    target: float | None
    setup: int

    def long_trade_plan(self, symbol: str) -> LongTradePlan:
        """The same plan for the project's long-only backtest engine."""

        if self.direction != "LONG" or self.target is None:
            raise KnowledgeError("the long engine needs a LONG plan with a target")
        return LongTradePlan(
            plan_id=f"{self.entry_id}:{symbol}:{self.signal_time_ms}",
            symbol=symbol,
            signal_time_ms=self.signal_time_ms,
            stop_price=self.stop,
            target_price=self.target,
        )


def operand(bars: Bars, spec: Any) -> Series:
    """A number, a price name, or a series with optional shift, multiply and plus."""

    if isinstance(spec, bool):
        raise KnowledgeError("a truth value is not a number")
    if isinstance(spec, (int, float)):
        return [float(spec)] * len(bars)
    if isinstance(spec, str):
        return bars.series(spec)
    if not isinstance(spec, Mapping):
        raise KnowledgeError(f"not an operand: {spec!r}")
    unknown = set(spec) - {"series", "talib", "output", "params", "shift", "multiply", "plus"}
    if unknown or ("series" in spec) == ("talib" in spec):
        raise KnowledgeError(f"not an operand: {spec!r}")
    params = dict(spec.get("params", {}))
    if "series" in spec:
        values = bars.series(spec["series"], **params)
    else:
        values = bars.talib(spec["talib"], int(spec.get("output", 0)), **params)
    shift = int(spec.get("shift", 0))
    if shift < 0:
        raise KnowledgeError("a negative shift would read the future")
    if shift:
        values = ([None] * shift + list(values))[: len(bars)]
    factor = float(spec.get("multiply", 1))
    if factor != 1:
        values = [None if v is None else v * factor for v in values]
    if "plus" in spec:
        other = operand(bars, spec["plus"])
        values = [None if a is None or b is None else a + b for a, b in zip(values, other)]
    return list(values)


def truth(bars: Bars, condition: Mapping[str, Any]) -> Truth:
    """Whether a condition holds on each bar. A value in warmup makes it false."""

    if not isinstance(condition, Mapping) or len(condition) != 1:
        raise KnowledgeError(f"a condition has exactly one key: {condition!r}")
    (kind, value), size = next(iter(condition.items())), len(bars)
    if kind in ("all", "any"):
        if not value:
            raise KnowledgeError("an empty list of conditions")
        join = all if kind == "all" else any
        return [join(row) for row in zip(*(truth(bars, item) for item in value))]
    if kind in COMPARISONS or kind in ("crosses_above", "crosses_below"):
        left, right = (operand(bars, item) for item in value)
        if kind in COMPARISONS:
            compare = COMPARISONS[kind]
            return [
                a is not None and b is not None and compare(a, b) for a, b in zip(left, right)
            ]
        sign = 1 if kind == "crosses_above" else -1
        gap = [None if a is None or b is None else sign * (a - b) for a, b in zip(left, right)]
        return [
            i > 0 and gap[i] is not None and gap[i - 1] is not None and gap[i] > 0 >= gap[i - 1]
            for i in range(size)
        ]
    if kind == "first":
        state = truth(bars, value)
        return [state[i] and i > 0 and not state[i - 1] for i in range(size)]
    if kind == "within":
        state, count = truth(bars, value["condition"]), int(value["bars"])
        if count < 1:
            raise KnowledgeError("within needs at least one bar")
        return [any(state[max(0, i - count + 1) : i + 1]) for i in range(size)]
    if kind == "absent":
        state, count = truth(bars, value["condition"]), int(value["bars"])
        if count < 1:
            raise KnowledgeError("absent needs at least one bar")
        return [i + 1 >= count and not any(state[i - count + 1 : i + 1]) for i in range(size)]
    if kind == "before":
        state, count = truth(bars, value["condition"]), int(value["bars"])
        if count < 1:
            raise KnowledgeError("before needs at least one bar")
        return [i >= count and state[i - count] for i in range(size)]
    if kind == "candle":
        values = bars.talib(value["function"], **value.get("params", {}))
        sign, least = int(value.get("sign", 0)), float(value.get("minimum", 1))
        return [
            v is not None and abs(v) >= least and (sign == 0 or v * sign > 0) for v in values
        ]
    if kind == "chart":
        hits = {
            event.index
            for event in chart_events(bars, value["pattern"], **value.get("params", {}))
            if event.direction == value["direction"]
        }
        return [i in hits for i in range(size)]
    raise KnowledgeError(f"unknown condition: {kind}")


def signals(entry: Mapping[str, Any], candles: Sequence[Candle] | Bars) -> tuple[Signal, ...]:
    """Every bar on which the entry was recognised, before any trade context."""

    bars = candles if isinstance(candles, Bars) else Bars(candles)
    found = [
        Signal(entry["id"], item["direction"], i, bars.candles[i].time_ms)
        for item in entry["rule"]["detect"]
        for i, hit in enumerate(truth(bars, item["when"]))
        if hit
    ]
    return tuple(sorted(found, key=lambda s: (s.index, s.direction)))


def _chart_event(bars: Bars, condition: Mapping[str, Any], index: int, direction: str) -> Any:
    """The chart event behind a setup, for its own stop and target levels."""

    pending = [condition]
    while pending:
        item = pending.pop()
        (kind, value), = item.items()
        if kind in ("all", "any"):
            pending.extend(value)
        elif kind == "chart" and value["direction"] == direction:
            for event in chart_events(bars, value["pattern"], **value.get("params", {})):
                if event.index == index and event.direction == direction:
                    return event
    raise KnowledgeError("a CHART level needs a chart condition in the same setup")


def _price_level(
    bars: Bars, setup: Mapping[str, Any], spec: Mapping[str, Any], i: int, stop: float | None
) -> float | None:
    sign = 1 if setup["direction"] == "LONG" else -1
    close, kind = bars.close[i], spec["type"]
    away = -sign if stop is None else sign  # a stop lies against the trade, a target with it
    if kind == "ATR":
        volatility = bars.atr(int(spec.get("period", 14)))[i]
        return None if volatility is None else close + away * float(spec["multiple"]) * volatility
    if kind == "R_MULTIPLE" and stop is not None:
        return close + float(spec["multiple"]) * (close - stop)
    if kind == "RANGE":
        count = int(spec["bars"])
        volatility = bars.atr(14)[i]
        if i + 1 < count or volatility is None:
            return None
        window = slice(i - count + 1, i + 1)
        extreme = min(bars.low[window]) if away < 0 else max(bars.high[window])
        return extreme + away * float(spec.get("buffer_atr", 0.1)) * volatility
    if kind == "SERIES":
        return operand(bars, spec["value"])[i]
    if kind == "CHART":
        event = _chart_event(bars, setup["when"], i, setup["direction"])
        return event.stop if stop is None else event.target
    raise KnowledgeError(f"unknown price level: {kind}")


def plans(entry: Mapping[str, Any], candles: Sequence[Candle] | Bars) -> tuple[Plan, ...]:
    """Trade plans of every setup. A stop or target on the wrong side drops the plan."""

    bars = candles if isinstance(candles, Bars) else Bars(candles)
    output = []
    for number, setup in enumerate(entry["rule"]["setups"]):
        sign = {"LONG": 1, "SHORT": -1}[setup["direction"]]
        for i, hit in enumerate(truth(bars, setup["when"])):
            if not hit:
                continue
            close = bars.close[i]
            stop = _price_level(bars, setup, setup["stop"], i, None)
            if stop is None or stop <= 0 or sign * (close - stop) <= 0:
                continue
            target = None
            if setup.get("target") is not None:
                target = _price_level(bars, setup, setup["target"], i, stop)
                if target is None or target <= 0 or sign * (target - close) <= 0:
                    continue
            output.append(
                Plan(
                    entry["id"],
                    setup["direction"],
                    i,
                    bars.candles[i].time_ms,
                    close,
                    stop,
                    target,
                    number,
                )
            )
    return tuple(sorted(output, key=lambda p: (p.signal_index, p.setup)))


@dataclass(frozen=True, slots=True)
class Trade:
    """One plan followed on candles. The result is in units of the planned risk."""

    plan: Plan
    entry_index: int
    entry_price: float
    exit_index: int
    exit_price: float
    reason: str
    result_r: float


def replay(
    entry: Mapping[str, Any],
    candles: Sequence[Candle] | Bars,
    *,
    cost_fraction_per_side: float = 0.0007,
    minimum_risk_fraction: float = 0.0,
) -> tuple[Trade, ...]:
    """Follow the plans one at a time, so that a rule can be tested on any candles.

    Same conventions as the project's backtest: entry at the next open, a gap through the stop
    fills at the open, and a bar that touches both stop and target counts as a loss. The default
    cost is the project's 5 bps fee and 2 bps slippage. Funding is not included. A plan whose
    stop is closer than minimum_risk_fraction of the entry is skipped, because costs would eat it.
    """

    if cost_fraction_per_side < 0:
        raise KnowledgeError("a cost cannot be negative")
    bars = candles if isinstance(candles, Bars) else Bars(candles)
    setups = entry["rule"]["setups"]
    leave = [truth(bars, s["exit_when"]) if s.get("exit_when") else None for s in setups]
    trades: list[Trade] = []
    free_from = 0
    for plan in plans(entry, bars):
        start = plan.signal_index + 1
        if start >= len(bars) or start < free_from:
            continue
        setup, sign = setups[plan.setup], 1 if plan.direction == "LONG" else -1
        price, stop = bars.open[start], plan.stop
        if sign * (price - stop) <= 0:
            continue
        if plan.target is not None and sign * (plan.target - price) <= 0:
            continue
        if abs(price - stop) < minimum_risk_fraction * price:
            continue
        risk, limit, trail = abs(price - stop), setup.get("max_hold_bars"), setup.get("trail")
        best = price
        result = None
        for i in range(start, len(bars)):
            opened = bars.open[i]
            worst = bars.low[i] if sign > 0 else bars.high[i]
            finest = bars.high[i] if sign > 0 else bars.low[i]
            if sign * (opened - stop) <= 0:
                result = i, opened, "stop_gap"
            elif sign * (worst - stop) <= 0:
                result = i, stop, "stop"
            elif plan.target is not None and sign * (finest - plan.target) >= 0:
                result = i, plan.target, "target"
            elif limit is not None and i - start + 1 >= limit:
                result = i, bars.close[i], "max_hold_bars"
            elif leave[plan.setup] is not None and leave[plan.setup][i]:
                # The rule is known at this close, so the exit is the next open.
                if i + 1 < len(bars):
                    result = i + 1, bars.open[i + 1], "exit_rule"
            if result:
                break
            best = max(best, finest) if sign > 0 else min(best, finest)
            volatility = bars.atr(14)[i]
            if trail and volatility is not None:
                if sign * (best - price) >= float(trail["activate_atr"]) * volatility:
                    moved = best - sign * float(trail["distance_atr"]) * volatility
                    stop = max(stop, moved) if sign > 0 else min(stop, moved)
        if result is None:
            result = len(bars) - 1, bars.close[-1], "end_of_data"
        last, paid, reason = result
        cost = cost_fraction_per_side * (price + paid)
        trades.append(
            Trade(plan, start, price, last, paid, reason, (sign * (paid - price) - cost) / risk)
        )
        free_from = last + 1
    return tuple(trades)


def check_rule(rule: Mapping[str, Any]) -> None:
    """Reject a rule that the functions above could not run."""

    if set(rule) != {"detect", "setups"} or not rule["detect"]:
        raise KnowledgeError("a rule has detect and setups")
    for item in rule["detect"]:
        if set(item) != {"direction", "when"} or item["direction"] not in DIRECTIONS:
            raise KnowledgeError(f"invalid detection: {item!r}")
    allowed = {
        "direction", "when", "stop", "target", "exit_when", "max_hold_bars", "trail", "added_by_us",
    }
    for setup in rule["setups"]:
        if not {"direction", "when", "stop"} <= set(setup) <= allowed:
            raise KnowledgeError(f"invalid setup: {sorted(setup)}")
        if setup["direction"] not in ("LONG", "SHORT"):
            raise KnowledgeError("a setup is LONG or SHORT")
        if not any(setup.get(k) for k in ("target", "exit_when", "max_hold_bars", "trail")):
            raise KnowledgeError("a setup needs a way out besides its stop")
        limit = setup.get("max_hold_bars")
        if limit is not None and (not isinstance(limit, int) or limit < 1):
            raise KnowledgeError("max_hold_bars must be a positive whole number")


def needs_talib(rule: Any) -> bool:
    """Whether the rule can only run where TA-Lib is installed."""

    if isinstance(rule, Mapping):
        return "candle" in rule or "talib" in rule or any(needs_talib(v) for v in rule.values())
    return isinstance(rule, (list, tuple)) and any(needs_talib(v) for v in rule)


def needs_data(rule: Any) -> list[str]:
    """What the rule reads besides candles: funding, open_interest, taker_delta or nothing."""

    if isinstance(rule, Mapping):
        own = {NEEDS_DATA[rule["series"]]} if rule.get("series") in NEEDS_DATA else set()
        return sorted(own.union(*(needs_data(v) for v in rule.values())))
    if isinstance(rule, (list, tuple)):
        return sorted(set().union(*(needs_data(v) for v in rule)))
    return []


__all__ = [
    "DETECTORS", "Plan", "Signal", "Trade", "check_rule", "needs_data", "needs_talib", "plans",
    "replay", "signals", "truth",
]
