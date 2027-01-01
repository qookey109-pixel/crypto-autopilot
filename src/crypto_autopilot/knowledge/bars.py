"""Candles as columns, plus the indicators that the knowledge-base rules may name.

Every series is causal: the value at bar i uses bars 0..i only. A value that is not warmed up
is None. The TA-Lib bridge is optional, because the shared runtime installs neither TA-Lib nor
NumPy. A rule that needs it fails closed with TalibUnavailableError.
"""

from __future__ import annotations

import math
from bisect import bisect_left
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

from ..models import Candle
from ..technical import _ema, _rsi_wilder, _wilder

Series = list[float | None]


class KnowledgeError(ValueError):
    """A rule or an entry is not valid."""


class MissingDataError(KnowledgeError):
    """The rule needs funding, open interest or taker delta, and the bars were made without it."""


class TalibUnavailableError(RuntimeError):
    """The rule needs TA-Lib, which requirements/knowledge-base.txt installs."""


def load_talib() -> Any:
    try:
        import talib
        import talib.abstract
    except ImportError as exc:
        raise TalibUnavailableError(
            "TA-Lib is missing: python -m pip install -r requirements/knowledge-base.txt"
        ) from exc
    return talib


def _on_known(values: Sequence[float | None], function: Callable[..., Any], *args: Any) -> Series:
    """Apply a warmup-aware function to a series that itself starts with None."""

    start = next((i for i, v in enumerate(values) if v is not None), len(values))
    known = tuple(values[start:])
    if any(v is None for v in known):
        raise KnowledgeError("a series has a hole after its warmup")
    return [None] * start + list(function(known, *args))


def _roll(values: Sequence[float | None], period: int, function: Callable[..., float]) -> Series:
    if period < 1:
        raise KnowledgeError("a period must be positive")
    output: Series = [None] * len(values)
    for i in range(period - 1, len(values)):
        window = values[i - period + 1 : i + 1]
        if None not in window:
            output[i] = function(window)
    return output


def _mean(window: Sequence[float]) -> float:
    return sum(window) / len(window)


def _deviation(window: Sequence[float]) -> float:
    mean = _mean(window)
    return math.sqrt(sum((v - mean) ** 2 for v in window) / len(window))


def _zip(function: Callable[..., float | None], *columns: Sequence[float | None]) -> Series:
    return [None if None in row else function(*row) for row in zip(*columns)]


class Bars:
    """One market and one timeframe. Series are computed once and kept.

    Funding rates, open interest and taker delta are optional (time_ms, value) points in time
    order. A bar sees only points from before its close, so later points may be passed as well.
    Taker delta is what takers bought minus what they sold, dated at the open of its period.
    That period must not be longer than a bar.
    """

    def __init__(
        self,
        candles: Sequence[Candle],
        *,
        funding: Sequence[tuple[int, float]] | None = None,
        open_interest: Sequence[tuple[int, float]] | None = None,
        taker_delta: Sequence[tuple[int, float]] | None = None,
        step_ms: int | None = None,
    ) -> None:
        previous = None
        for candle in candles:
            if previous is not None and candle.time_ms <= previous:
                raise KnowledgeError("candles must be in time order without repeats")
            previous = candle.time_ms
            if not (
                0 < candle.low <= min(candle.open, candle.close)
                and max(candle.open, candle.close) <= candle.high < math.inf
                and 0 <= candle.volume < math.inf
            ):
                raise KnowledgeError(f"invalid candle at {candle.time_ms}")
        self.candles = tuple(candles)
        # The length of one bar. A hole between candles does not make the bars longer.
        self.step_ms = step_ms or min(
            (b.time_ms - a.time_ms for a, b in zip(self.candles, self.candles[1:])), default=0
        )
        self.open = [c.open for c in candles]
        self.high = [c.high for c in candles]
        self.low = [c.low for c in candles]
        self.close = [c.close for c in candles]
        self.volume = [c.volume for c in candles]
        self.points = {"funding": funding, "open_interest": open_interest,
                       "taker_delta": taker_delta}
        for name, points in self.points.items():
            if points and any(
                b[0] <= a[0] or not math.isfinite(b[1]) for a, b in zip(points, points[1:])
            ):
                raise KnowledgeError(f"{name} must be finite and in time order without repeats")
        self.cache: dict[Any, Any] = {}

    def __len__(self) -> int:
        return len(self.candles)

    def series(self, name: str, **params: Any) -> Series:
        if name not in SERIES:
            raise KnowledgeError(f"unknown series: {name}")
        key = (name, tuple(sorted(params.items())))
        if key not in self.cache:
            try:
                self.cache[key] = SERIES[name](self, **params)
            except TypeError as exc:
                raise KnowledgeError(f"wrong parameters for {name}: {params}") from exc
        return self.cache[key]

    def known(self, name: str) -> Sequence[tuple[int, float]]:
        points = self.points[name]
        if points is None:
            raise MissingDataError(f"this rule needs {name}")
        return points

    def atr(self, period: int = 14) -> Series:
        return self.series("atr", period=period)

    def talib(self, function: str, output: int = 0, **params: Any) -> Series:
        """One output of a TA-Lib function. NaN becomes None."""

        key = ("talib", function, tuple(sorted(params.items())))
        if key not in self.cache:
            talib = load_talib()
            import numpy

            if function not in talib.get_functions():
                raise KnowledgeError(f"unknown TA-Lib function: {function}")
            inputs = {
                name: numpy.asarray(getattr(self, name), dtype=float)
                for name in ("open", "high", "low", "close", "volume")
            }
            try:
                result = talib.abstract.Function(function)(inputs, **params)
            except TypeError as exc:
                raise KnowledgeError(f"wrong parameters for {function}: {params}") from exc
            columns = result if isinstance(result, (list, tuple)) else [result]
            self.cache[key] = [
                [None if math.isnan(v) else float(v) for v in column] for column in columns
            ]
        columns = self.cache[key]
        if not 0 <= output < len(columns):
            raise KnowledgeError(f"{function} has {len(columns)} outputs, not {output + 1}")
        return columns[output]


SERIES: dict[str, Callable[..., Series]] = {}


def _register(function: Callable[..., Series]) -> Callable[..., Series]:
    SERIES[function.__name__] = function
    return function


def _column(b: Bars, source: str) -> list[float]:
    if source in ("open", "high", "low", "close", "volume"):
        return getattr(b, source)
    if source == "hl2":
        return [(h + low) / 2 for h, low in zip(b.high, b.low)]
    if source == "hlc3":
        return [(h + low + c) / 3 for h, low, c in zip(b.high, b.low, b.close)]
    raise KnowledgeError(f"unknown price: {source}")


for _name in ("open", "high", "low", "close", "volume", "hl2", "hlc3"):
    SERIES[_name] = lambda b, _source=_name: list(_column(b, _source))


@_register
def sma(b: Bars, period: int, source: str = "close") -> Series:
    return _roll(_column(b, source), period, _mean)


@_register
def ema(b: Bars, period: int, source: str = "close") -> Series:
    return list(_ema(tuple(_column(b, source)), period))


@_register
def wma(b: Bars, period: int, source: str = "close") -> Series:
    total = period * (period + 1) / 2
    return _roll(
        _column(b, source), period, lambda w: sum(k * v for k, v in enumerate(w, 1)) / total
    )


@_register
def stddev(b: Bars, period: int, source: str = "close") -> Series:
    return _roll(_column(b, source), period, _deviation)


@_register
def zscore(b: Bars, period: int, source: str = "close") -> Series:
    return _zip(
        lambda v, m, d: (v - m) / d if d > 0 else 0.0,
        _column(b, source),
        sma(b, period, source),
        stddev(b, period, source),
    )


@_register
def stretch(b: Bars, period: int = 20, window: int = 60) -> Series:
    """How unusual the distance of the close from its average is, in standard deviations."""
    away = _zip(lambda c, m: c / m - 1, b.close, sma(b, period))
    output: Series = []
    for i, value in enumerate(away):
        past = away[max(0, i - window + 1) : i + 1]
        if len(past) < window or None in past:
            output.append(None)
            continue
        spread = _deviation(past)
        output.append((value - _mean(past)) / spread if spread > 0 else 0.0)
    return output


@_register
def highest(b: Bars, period: int, source: str = "high") -> Series:
    return _roll(_column(b, source), period, max)


@_register
def lowest(b: Bars, period: int, source: str = "low") -> Series:
    return _roll(_column(b, source), period, min)


@_register
def true_range(b: Bars) -> Series:
    output: Series = []
    for i in range(len(b)):
        value = b.high[i] - b.low[i]
        if i:
            value = max(value, abs(b.high[i] - b.close[i - 1]), abs(b.low[i] - b.close[i - 1]))
        output.append(value)
    return output


@_register
def bar_range(b: Bars) -> Series:
    return [h - low for h, low in zip(b.high, b.low)]


@_register
def body(b: Bars) -> Series:
    """Close minus open: positive for a white candle."""
    return [c - o for o, c in zip(b.open, b.close)]


@_register
def atr(b: Bars, period: int = 14) -> Series:
    return list(_wilder(tuple(b.series("true_range")), period))


@_register
def atr_fraction(b: Bars, period: int = 14) -> Series:
    return _zip(lambda a, c: a / c, b.atr(period), b.close)


@_register
def rsi(b: Bars, period: int = 14) -> Series:
    return list(_rsi_wilder(tuple(b.close), period))


@_register
def macd(b: Bars, fast: int = 12, slow: int = 26) -> Series:
    return _zip(lambda f, s: f - s, ema(b, fast), ema(b, slow))


@_register
def macd_signal(b: Bars, fast: int = 12, slow: int = 26, signal: int = 9) -> Series:
    return _on_known(macd(b, fast, slow), _ema, signal)


@_register
def macd_histogram(b: Bars, fast: int = 12, slow: int = 26, signal: int = 9) -> Series:
    return _zip(lambda m, s: m - s, macd(b, fast, slow), macd_signal(b, fast, slow, signal))


@_register
def bollinger(b: Bars, period: int = 20, deviations: float = 2.0) -> Series:
    """A band. Negative deviations give the lower one."""
    return _zip(lambda m, d: m + deviations * d, sma(b, period), stddev(b, period))


@_register
def percent_b(b: Bars, period: int = 20, deviations: float = 2.0) -> Series:
    upper, lower = bollinger(b, period, deviations), bollinger(b, period, -deviations)
    return _zip(lambda c, u, d: (c - d) / (u - d) if u > d else 0.5, b.close, upper, lower)


@_register
def bandwidth(b: Bars, period: int = 20, deviations: float = 2.0) -> Series:
    return _zip(lambda m, d: 2 * deviations * d / m, sma(b, period), stddev(b, period))


@_register
def bandwidth_rank(b: Bars, period: int = 20, window: int = 100) -> Series:
    """Share of the last window bars whose band was narrower than now, 0 to 1."""
    return _roll(
        bandwidth(b, period), window, lambda w: sum(v < w[-1] for v in w[:-1]) / (len(w) - 1)
    )


@_register
def keltner(b: Bars, period: int = 20, multiple: float = 2.0, atr_period: int = 10) -> Series:
    return _zip(lambda m, a: m + multiple * a, ema(b, period), b.atr(atr_period))


@_register
def stochastic_k(b: Bars, period: int = 14, smooth: int = 3) -> Series:
    raw = _zip(
        lambda c, h, low: 100 * (c - low) / (h - low) if h > low else 50.0,
        b.close,
        highest(b, period),
        lowest(b, period),
    )
    return _roll(raw, smooth, _mean)


@_register
def stochastic_d(b: Bars, period: int = 14, smooth: int = 3, signal: int = 3) -> Series:
    return _roll(stochastic_k(b, period, smooth), signal, _mean)


@_register
def cci(b: Bars, period: int = 20) -> Series:
    def value(window: Sequence[float]) -> float:
        mean = _mean(window)
        spread = _mean([abs(v - mean) for v in window])
        return (window[-1] - mean) / (0.015 * spread) if spread > 0 else 0.0

    return _roll(_column(b, "hlc3"), period, value)


@_register
def williams_r(b: Bars, period: int = 14) -> Series:
    return _zip(
        lambda c, h, low: -100 * (h - c) / (h - low) if h > low else -50.0,
        b.close,
        highest(b, period),
        lowest(b, period),
    )


def _directional(b: Bars, period: int) -> tuple[Series, Series, Series]:
    key = ("directional", period)
    if key not in b.cache:
        plus, minus = [0.0], [0.0]
        for i in range(1, len(b)):
            up, down = b.high[i] - b.high[i - 1], b.low[i - 1] - b.low[i]
            plus.append(up if up > down and up > 0 else 0.0)
            minus.append(down if down > up and down > 0 else 0.0)

        # The first bar has no predecessor, so Wilder's averages start at the second one.
        def smooth(values: Sequence[float]) -> Series:
            return [None, *_wilder(tuple(values[1:]), period)][: len(b)]

        ranges = smooth(b.series("true_range"))
        plus_di = _zip(lambda p, r: 100 * p / r if r > 0 else 0.0, smooth(plus), ranges)
        minus_di = _zip(lambda m, r: 100 * m / r if r > 0 else 0.0, smooth(minus), ranges)
        dx = _zip(
            lambda p, m: 100 * abs(p - m) / (p + m) if p + m > 0 else 0.0, plus_di, minus_di
        )
        b.cache[key] = (plus_di, minus_di, _on_known(dx, _wilder, period))
    return b.cache[key]


@_register
def plus_di(b: Bars, period: int = 14) -> Series:
    return _directional(b, period)[0]


@_register
def minus_di(b: Bars, period: int = 14) -> Series:
    return _directional(b, period)[1]


@_register
def adx(b: Bars, period: int = 14) -> Series:
    return _directional(b, period)[2]


@_register
def momentum(b: Bars, period: int = 10) -> Series:
    return [None if i < period else b.close[i] - b.close[i - period] for i in range(len(b))]


@_register
def rate_of_change(b: Bars, period: int = 10) -> Series:
    return [
        None if i < period else 100 * (b.close[i] / b.close[i - period] - 1) for i in range(len(b))
    ]


@_register
def mfi(b: Bars, period: int = 14) -> Series:
    typical = _column(b, "hlc3")
    flow = [0.0] + [
        (typical[i] > typical[i - 1]) * typical[i] * b.volume[i]
        - (typical[i] < typical[i - 1]) * typical[i] * b.volume[i]
        for i in range(1, len(b))
    ]

    def value(window: Sequence[float]) -> float:
        up, total = sum(v for v in window if v > 0), sum(abs(v) for v in window)
        return 100 * up / total if total > 0 else 50.0

    output = _roll(flow, period, value)
    if len(output) >= period:
        output[period - 1] = None  # its first bar has no predecessor
    return output


@_register
def on_balance_volume(b: Bars) -> Series:
    total, output = 0.0, []
    for i in range(len(b)):
        if i and b.close[i] != b.close[i - 1]:
            total += b.volume[i] if b.close[i] > b.close[i - 1] else -b.volume[i]
        output.append(total)
    return output


@_register
def chaikin_money_flow(b: Bars, period: int = 20) -> Series:
    flow = [
        v * ((c - low) - (h - c)) / (h - low) if h > low else 0.0
        for h, low, c, v in zip(b.high, b.low, b.close, b.volume)
    ]
    return _zip(
        lambda f, v: f / v if v > 0 else 0.0,
        _roll(flow, period, _mean),
        sma(b, period, "volume"),
    )


@_register
def volume_ratio(b: Bars, period: int = 20) -> Series:
    """Volume over the average of the bars before it."""
    average = [None, *sma(b, period, "volume")][: len(b)]
    return _zip(lambda v, a: v / a if a > 0 else 0.0, b.volume, average)


@_register
def rolling_vwap(b: Bars, period: int = 20) -> Series:
    paid = [p * v for p, v in zip(_column(b, "hlc3"), b.volume)]
    return _zip(
        lambda p, v, c: p / v if v > 0 else c,
        _roll(paid, period, sum),
        _roll(b.volume, period, sum),
        b.close,
    )


@_register
def linear_slope(b: Bars, period: int = 20) -> Series:
    """Least-squares slope of the close, in price per bar."""
    middle = (period - 1) / 2
    spread = sum((k - middle) ** 2 for k in range(period))
    return _roll(
        b.close, period, lambda w: sum((k - middle) * v for k, v in enumerate(w)) / spread
    )


def _supertrend(b: Bars, period: int, multiple: float) -> tuple[Series, Series]:
    key = ("supertrend", period, multiple)
    if key not in b.cache:
        ranges, line, side = b.atr(period), [], []
        upper = lower = 0.0
        direction = 0
        for i, volatility in enumerate(ranges):
            if volatility is None:
                line.append(None)
                side.append(None)
                continue
            middle = (b.high[i] + b.low[i]) / 2
            new_upper, new_lower = middle + multiple * volatility, middle - multiple * volatility
            if direction:
                new_upper = min(new_upper, upper) if b.close[i - 1] <= upper else new_upper
                new_lower = max(new_lower, lower) if b.close[i - 1] >= lower else new_lower
                if direction < 0 and b.close[i] > new_upper:
                    direction = 1
                elif direction > 0 and b.close[i] < new_lower:
                    direction = -1
            else:
                direction = 1 if b.close[i] >= middle else -1
            upper, lower = new_upper, new_lower
            line.append(lower if direction > 0 else upper)
            side.append(float(direction))
        b.cache[key] = (line, side)
    return b.cache[key]


@_register
def supertrend(b: Bars, period: int = 10, multiple: float = 3.0) -> Series:
    return _supertrend(b, period, multiple)[0]


@_register
def supertrend_side(b: Bars, period: int = 10, multiple: float = 3.0) -> Series:
    """1 while the line is under the price, -1 while it is above."""
    return _supertrend(b, period, multiple)[1]


@_register
def parabolic_sar(b: Bars, step: float = 0.02, maximum: float = 0.2) -> Series:
    output: Series = [None] * len(b)
    if len(b) < 2:
        return output
    long = b.close[1] >= b.close[0]
    sar = b.low[0] if long else b.high[0]
    extreme = b.high[1] if long else b.low[1]
    speed = step
    for i in range(1, len(b)):
        if i > 1:
            sar += speed * (extreme - sar)
            if long:
                sar = min(sar, b.low[i - 1], b.low[i - 2])
            else:
                sar = max(sar, b.high[i - 1], b.high[i - 2])
        if (long and b.low[i] < sar) or (not long and b.high[i] > sar):
            long, sar, speed = not long, extreme, step
            extreme = b.high[i] if long else b.low[i]
            sar = min(sar, b.low[i]) if long else max(sar, b.high[i])
        elif (long and b.high[i] > extreme) or (not long and b.low[i] < extreme):
            extreme = b.high[i] if long else b.low[i]
            speed = min(speed + step, maximum)
        output[i] = sar
    return output


@_register
def midpoint(b: Bars, period: int) -> Series:
    """Middle of the high-low range. Ichimoku's lines use 9, 26 and 52 bars."""
    return _zip(lambda h, low: (h + low) / 2, highest(b, period), lowest(b, period))


@_register
def cloud(b: Bars, edge: str, fast: int = 9, base: int = 26, span: int = 52) -> Series:
    """The Ichimoku cloud over the current bar, which was drawn base bars ago."""
    first = _zip(lambda f, s: (f + s) / 2, midpoint(b, fast), midpoint(b, base))
    pairs = _zip(max if edge == "top" else min, first, midpoint(b, span))
    if edge not in ("top", "bottom"):
        raise KnowledgeError("a cloud edge is top or bottom")
    return ([None] * (base - 1) + pairs)[: len(b)]


@_register
def up_streak(b: Bars) -> Series:
    """Closes in a row above the previous close."""
    output: Series = [0.0] * len(b)
    for i in range(1, len(b)):
        output[i] = output[i - 1] + 1 if b.close[i] > b.close[i - 1] else 0.0
    return output


@_register
def down_streak(b: Bars) -> Series:
    output: Series = [0.0] * len(b)
    for i in range(1, len(b)):
        output[i] = output[i - 1] + 1 if b.close[i] < b.close[i - 1] else 0.0
    return output


@_register
def swing(b: Bars, side: str, left: int = 4, right: int = 2) -> Series:
    """The last confirmed swing high or low. A pivot is known only right bars later."""
    if side not in ("high", "low"):
        raise KnowledgeError("a swing side is high or low")
    values = b.high if side == "high" else [-v for v in b.low]
    output: Series = [None] * len(b)
    last = None
    for i in range(len(b)):
        p = i - right
        if p >= left and all(
            values[p] > values[k] for k in range(p - left, i + 1) if k != p
        ):
            last = values[p] if side == "high" else -values[p]
        output[i] = last
    return output


@_register
def swing_age(b: Bars, side: str, left: int = 4, right: int = 2) -> Series:
    """Bars since the last swing was confirmed: 0 on the confirming bar."""
    values = b.high if side == "high" else [-v for v in b.low]
    output: Series = [None] * len(b)
    age = None
    for i in range(len(b)):
        age = None if age is None else age + 1.0
        p = i - right
        if p >= left and all(values[p] > values[k] for k in range(p - left, i + 1) if k != p):
            age = 0.0
        output[i] = age
    return output


@_register
def daily_pivot(b: Bars, level: str = "P") -> Series:
    """Floor-trader pivots of the previous UTC day, for candles shorter than a day."""
    levels: Mapping[str, Callable[[float, float, float], float]] = {
        "P": lambda h, low, p: p,
        "R1": lambda h, low, p: 2 * p - low,
        "S1": lambda h, low, p: 2 * p - h,
        "R2": lambda h, low, p: p + h - low,
        "S2": lambda h, low, p: p - h + low,
    }
    if level not in levels:
        raise KnowledgeError(f"unknown pivot level: {level}")
    output: Series = []
    day = high = low = close = value = None
    complete = False
    for c in b.candles:
        today = datetime.fromtimestamp(c.time_ms / 1000, timezone.utc).date()
        if today != day:
            # The first day may have started before the first candle.
            if day is not None:
                pivot = (high + low + close) / 3
                value = levels[level](high, low, pivot) if complete else None
                complete = True
            else:
                complete = c.time_ms % 86_400_000 == 0
            day, high, low = today, c.high, c.low
        high, low, close = max(high, c.high), min(low, c.low), c.close
        output.append(value)
    return output


@_register
def volume_profile(
    b: Bars, level: str = "POC", period: int = 100, bins: int = 24, share: float = 0.7
) -> Series:
    """Busiest price (POC) and the edges of the value area over the last bars.

    Each candle's volume is booked at its typical price, because trades inside a candle are not
    known. This is an estimate and not the profile that a venue draws from its trades.
    """

    if level not in ("POC", "VAH", "VAL"):
        raise KnowledgeError(f"unknown profile level: {level}")
    typical = _column(b, "hlc3")
    output: Series = [None] * len(b)
    for i in range(period - 1, len(b)):
        span = range(i - period + 1, i + 1)
        floor, roof = min(b.low[k] for k in span), max(b.high[k] for k in span)
        width = (roof - floor) / bins
        if width <= 0:
            output[i] = b.close[i]
            continue
        booked = [0.0] * bins
        for k in span:
            booked[min(int((typical[k] - floor) / width), bins - 1)] += b.volume[k]
        low = high = booked.index(max(booked))
        if level == "POC":
            output[i] = floor + (low + 0.5) * width
            continue
        held, wanted = booked[low], share * sum(booked)
        while held < wanted and (low > 0 or high < bins - 1):
            below = booked[low - 1] if low > 0 else -1.0
            above = booked[high + 1] if high < bins - 1 else -1.0
            if above >= below:
                high += 1
                held += above
            else:
                low -= 1
                held += below
        output[i] = floor + (high + 1) * width if level == "VAH" else floor + low * width
    return output


@_register
def rating(b: Bars) -> Series:
    """Votes of twelve averages and six oscillators, -1 to 1. Our reduced technical rating."""
    average_votes = [
        _zip(lambda c, m: (c > m) - (c < m), b.close, function(b, period))
        for function in (sma, ema)
        for period in (10, 20, 30, 50, 100, 200)
    ]

    def previous(values: Series) -> Series:
        return [None, *values][: len(b)]

    r, k, d, c20 = rsi(b, 14), stochastic_k(b), stochastic_d(b), cci(b, 20)
    wr, m = williams_r(b), momentum(b, 10)
    oscillators = [
        _zip(lambda v, p: (v < 30 and v > p) - (v > 70 and v < p), r, previous(r)),
        _zip(lambda x, y: (x < 20 and x > y) - (x > 80 and x < y), k, d),
        _zip(lambda v, p: (v < -100 and v > p) - (v > 100 and v < p), c20, previous(c20)),
        _zip(lambda v, p: (v < -80 and v > p) - (v > -20 and v < p), wr, previous(wr)),
        _zip(lambda v, p: (v > p) - (v < p), m, previous(m)),
        _zip(lambda h: (h > 0) - (h < 0), macd_histogram(b)),
    ]
    return _zip(lambda *v: (_mean(v[:12]) + _mean(v[12:])) / 2, *average_votes, *oscillators)


DAY_MS = 86_400_000


def _bars_in(b: Bars, days: float) -> int:
    count = round(days * DAY_MS / b.step_ms) if b.step_ms else 0
    return max(count, 1)


@_register
def funding_average(b: Bars, days: float = 3) -> Series:
    """Funding per day over the last days. Positive means that longs pay."""
    points = b.known("funding")
    times, total = [t for t, _ in points], [0.0]
    for _, rate in points:
        total.append(total[-1] + rate)
    output: Series = []
    for candle in b.candles:
        close = candle.time_ms + b.step_ms
        first, last = bisect_left(times, close - days * DAY_MS), bisect_left(times, close)
        # The first window may have started before the first known payment.
        whole = first > 0 or (times and times[0] - (close - days * DAY_MS) < DAY_MS / 3)
        output.append((total[last] - total[first]) / days if whole and last > first else None)
    return output


@_register
def funding_rank(b: Bars, days: float = 3, window_days: float = 90) -> Series:
    """Share of the earlier bars in the window whose funding was lower than now, 0 to 1."""
    values, size = funding_average(b, days), _bars_in(b, window_days)
    output: Series = [None] * len(b)
    for i in range(size, len(b)):
        before = [v for v in values[i - size : i] if v is not None]
        if values[i] is not None and len(before) >= 0.8 * size:
            output[i] = sum(v < values[i] for v in before) / len(before)
    return output


@_register
def open_interest(b: Bars) -> Series:
    """The last value before the close. A value older than an hour counts as missing."""
    points = b.known("open_interest")
    times = [t for t, _ in points]
    output: Series = []
    for candle in b.candles:
        close = candle.time_ms + b.step_ms
        i = bisect_left(times, close) - 1
        fresh = i >= 0 and close - times[i] <= 3_600_000 and points[i][1] > 0
        output.append(points[i][1] if fresh else None)
    return output


@_register
def open_interest_shock(b: Bars, days: float = 1, window_days: float = 90) -> Series:
    """Change of open interest in standard deviations of its earlier changes."""
    values, back, size = open_interest(b), _bars_in(b, days), _bars_in(b, window_days)
    change: Series = [None] * len(b)
    for i in range(back, len(b)):
        if values[i] is not None and values[i - back] is not None:
            change[i] = math.log(values[i] / values[i - back])
    output: Series = [None] * len(b)
    for i in range(size, len(b)):
        before = [v for v in change[i - size : i] if v is not None]
        if change[i] is not None and len(before) >= 0.8 * size:
            spread = _deviation(before)
            output[i] = (change[i] - _mean(before)) / spread if spread > 0 else 0.0
    return output


@_register
def taker_delta(b: Bars) -> Series:
    """What takers bought minus what they sold inside the bar. No trade record means missing."""
    points = b.known("taker_delta")
    times = [t for t, _ in points]
    output: Series = []
    for candle in b.candles:
        first = bisect_left(times, candle.time_ms)
        last = bisect_left(times, candle.time_ms + b.step_ms)
        output.append(math.fsum(v for _, v in points[first:last]) if last > first else None)
    return output


# Series that read something other than candles.
NEEDS_DATA = {
    "funding_average": "funding",
    "funding_rank": "funding",
    "open_interest": "open_interest",
    "open_interest_shock": "open_interest",
    "taker_delta": "taker_delta",
}
