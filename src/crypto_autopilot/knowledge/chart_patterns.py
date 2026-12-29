"""Chart patterns found on closed candles, written for this project.

The textbooks leave most limits open, so every number below is this project's own reading of
them and a parameter that a test may change. All detectors share three rules:

- A swing high or low is used only after the bars to its right have closed.
- A pattern counts when a close breaks its line, never while it is still forming.
- Tolerances are shares of the pattern's own height, so they fit any coin and timeframe.

A detector is written for one direction. The other direction runs on mirrored prices.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, replace
from functools import partial
from typing import Any

from ..research.technical_pattern_detectors_v0_1 import (
    ConfirmedPivot,
    classify_harmonic_pattern,
)
from .bars import Bars, KnowledgeError


@dataclass(frozen=True, slots=True)
class ChartEvent:
    pattern: str
    direction: str
    index: int
    level: float  # the broken line at the signal bar
    stop: float
    target: float | None
    points: tuple[tuple[int, float], ...]  # the swings that define the pattern


@dataclass(frozen=True, slots=True)
class Pivot:
    index: int
    price: float
    high: bool
    known: int  # first bar at which the pivot may be used


class _View:
    """Highs, lows and closes, either as they are or upside down."""

    def __init__(self, bars: Bars, mirrored: bool) -> None:
        self.bars, self.mirrored = bars, mirrored
        if mirrored:
            self.high = [-v for v in bars.low]
            self.low = [-v for v in bars.high]
            self.close = [-v for v in bars.close]
        else:
            self.high, self.low, self.close = bars.high, bars.low, bars.close
        self.atr = bars.atr(14)
        self.size = len(bars)

    def pivots(self, width: int) -> list[Pivot]:
        """Confirmed swings in turn: a later, more extreme swing replaces the last one."""

        found = []
        for p in range(width, self.size - width):
            window = [k for k in range(p - width, p + width + 1) if k != p]
            if all(self.high[p] > self.high[k] for k in window):
                found.append(Pivot(p, self.high[p], True, p + width))
            elif all(self.low[p] < self.low[k] for k in window):
                found.append(Pivot(p, self.low[p], False, p + width))
        return found

    def histories(self, width: int) -> Iterator[tuple[int, list[Pivot]]]:
        """After each confirmed swing: the bar, and the alternating swings known by then."""

        chain: list[Pivot] = []
        for pivot in self.pivots(width):
            if chain and chain[-1].high == pivot.high:
                better = pivot.price > chain[-1].price if pivot.high else (
                    pivot.price < chain[-1].price
                )
                if not better:
                    continue
                chain[-1] = pivot
            else:
                chain.append(pivot)
            yield pivot.known, chain

    def event(
        self,
        pattern: str,
        index: int,
        level: float,
        stop: float,
        target: float | None,
        points: Sequence[tuple[int, float]],
    ) -> ChartEvent:
        sign = -1 if self.mirrored else 1
        return ChartEvent(
            pattern,
            "SHORT" if self.mirrored else "LONG",
            index,
            sign * level,
            sign * stop,
            None if target is None else sign * target,
            tuple((i, sign * price) for i, price in points),
        )


Line = Callable[[int], float]


def _level(price: float, _index: int) -> float:
    return price


def _line(first: tuple[int, float], second: tuple[int, float]) -> Line:
    slope = (second[1] - first[1]) / (second[0] - first[0])
    return lambda i: first[1] + slope * (i - first[0])


def _fit(points: Sequence[tuple[int, float]]) -> tuple[float, float]:
    """Least-squares slope and value at bar 0."""
    mean_x = sum(p[0] for p in points) / len(points)
    mean_y = sum(p[1] for p in points) / len(points)
    spread = sum((p[0] - mean_x) ** 2 for p in points)
    slope = sum((p[0] - mean_x) * (p[1] - mean_y) for p in points) / spread
    return slope, mean_y - slope * mean_x


def _break_up(
    view: _View, start: int, last: int, line: Line, floor: float
) -> int | None:
    """First close above the line from start on, unless a close falls under floor before it."""

    for i in range(start, min(last, view.size - 1) + 1):
        if view.close[i] < floor:
            return None
        if view.close[i] > line(i):
            return i
    return None


def _pts(pivots: Sequence[Pivot]) -> list[tuple[int, float]]:
    return [(p.index, p.price) for p in pivots]


def _wide_enough(view: _View, at: int, height: float, minimum_atr: float) -> bool:
    volatility = view.atr[at]
    return volatility is not None and height >= minimum_atr * volatility


# Reversals at several swings. All are written as bottoms; tops are their mirror image.


def _bottoms(
    view: _View, name: str, width: int, minimum_atr: float, patience: float, equal: float,
    head: float,
) -> Iterator[ChartEvent]:
    count = 4 if name == "double" else 6
    for known, chain in view.histories(width):
        if len(chain) < count or chain[-1].high:
            continue
        points = chain[-count:]
        before, swings = points[0], points[1:]
        lows, highs = swings[0::2], swings[1::2]
        deepest = min(p.price for p in lows)
        top = max(p.price for p in highs)
        height = top - deepest
        # The fall into the pattern has to start above it, or there is nothing to reverse.
        if before.price <= top or not _wide_enough(view, known, height, minimum_atr):
            continue
        prices = [p.price for p in lows]
        line: Line = partial(_level, top)
        if name in ("double", "triple"):
            if max(prices) - deepest > equal * height:
                continue
            target_height = height
        elif name == "three_rising_valleys":
            if not all(b - a >= equal * height for a, b in zip(prices, prices[1:])):
                continue
            target_height = height
        else:  # head and shoulders
            left, middle, right = lows
            neck = _line(*_pts(highs))
            target_height = neck(middle.index) - middle.price
            shoulder = target_height * (1 - head)
            if (
                target_height <= 0
                or min(left.price, right.price) < neck(middle.index) - shoulder
                or abs(left.price - right.price) > equal * target_height
                or abs(highs[0].price - highs[1].price) > 0.5 * target_height
            ):
                continue
            line = neck
        span = swings[-1].index - swings[0].index
        floor = lows[-1].price if name in ("head_shoulders", "three_rising_valleys") else deepest
        i = _break_up(view, known, known + max(width, int(patience * span)), line, floor)
        if i is not None:
            volatility = view.atr[i] or 0.0
            yield view.event(
                name, i, line(i), floor - 0.1 * volatility, line(i) + target_height, _pts(swings)
            )


# Two lines around the price. The break decides the direction, so both views are run.


def _shape(points: Sequence[Pivot]) -> tuple[str, Line, Line, float] | None:
    """Name the figure between a line through the highs and one through the lows."""

    upper, lower = _fit(_pts([p for p in points if p.high])), _fit(
        _pts([p for p in points if not p.high])
    )

    def top(i: int) -> float:
        return upper[1] + upper[0] * i

    def bottom(i: int) -> float:
        return lower[1] + lower[0] * i

    first, last = points[0].index, points[-1].index
    span = last - first
    start, end = top(first) - bottom(first), top(last) - bottom(last)
    height = max(start, end)
    if min(start, end) <= 0:
        return None
    if any(abs(p.price - (top if p.high else bottom)(p.index)) > 0.15 * height for p in points):
        return None
    up, down = upper[0] * span / height, lower[0] * span / height

    def flat(value: float) -> bool:
        return abs(value) <= 0.15

    if flat(up) and flat(down):
        name = "rectangle"
    elif flat(up) and down > 0:
        name = "ascending_triangle"
    elif flat(down) and up < 0:
        name = "descending_triangle"
    elif up < 0 < down:
        name = "symmetrical_triangle"
    elif up > 0 > down:
        name = "broadening"
    elif abs(up - down) <= 0.2:
        name = "channel_up" if up > 0 else "channel_down"
    elif up > 0 and down > up:
        name = "rising_wedge"
    elif down < 0 and up < down:
        name = "falling_wedge"
    else:
        return None
    return name, top, bottom, height


TOUCHES = {
    "rectangle": 4,
    "ascending_triangle": 4,
    "descending_triangle": 4,
    "symmetrical_triangle": 4,
    "broadening": 5,
    "channel_up": 5,
    "channel_down": 5,
    "rising_wedge": 5,
    "falling_wedge": 5,
}
# The textbook direction of a shape. The others may break either way.
ONE_WAY = {
    "ascending_triangle": "LONG",
    "descending_triangle": "SHORT",
    "rising_wedge": "SHORT",
    "falling_wedge": "LONG",
    "channel_up": "SHORT",
    "channel_down": "LONG",
}


def _two_lines(
    bars: Bars, name: str, width: int, minimum_atr: float, patience: float
) -> Iterator[ChartEvent]:
    view, touches = _View(bars, False), TOUCHES[name]
    for known, chain in view.histories(width):
        points = chain[-touches:]
        if len(points) < touches:
            continue
        found = _shape(points)
        if found is None or found[0] != name:
            continue
        _, top, bottom, height = found
        if not _wide_enough(view, known, height, minimum_atr):
            continue
        last = known + max(width, int(patience * (points[-1].index - points[0].index)))
        for i in range(known, min(last, view.size - 1) + 1):
            if top(i) <= bottom(i):
                break  # past the apex
            if bottom(i) <= view.close[i] <= top(i):
                continue
            up = view.close[i] > top(i)
            direction = "LONG" if up else "SHORT"
            if ONE_WAY.get(name, direction) != direction:
                break
            volatility = view.atr[i] or 0.0
            level = top(i) if up else bottom(i)
            if name == "broadening":
                far = [p.price for p in points if p.high != up]
                stop = min(far) if up else max(far)
            else:
                stop = [p.price for p in points if p.high != up][-1]
            stop += -0.1 * volatility if up else 0.1 * volatility
            yield ChartEvent(
                name, direction, i, level, stop, level + (height if up else -height),
                tuple(_pts(points)),
            )
            break


def _diamond(
    view: _View, width: int, minimum_atr: float, patience: float
) -> Iterator[ChartEvent]:
    """Swings that widen and then narrow. Written for the upward break."""

    for known, chain in view.histories(width):
        points = chain[-6:]
        if len(points) < 6:
            continue
        highs, lows = [p for p in points if p.high], [p for p in points if not p.high]
        height = max(p.price for p in highs) - min(p.price for p in lows)
        margin = 0.05 * height
        if not (
            highs[1].price > max(highs[0].price, highs[2].price) + margin
            and lows[1].price < min(lows[0].price, lows[2].price) - margin
            and _wide_enough(view, known, height, minimum_atr)
        ):
            continue
        line = _line(*_pts(highs[1:]))
        i = _break_up(
            view,
            known,
            known + max(width, int(patience * (points[-1].index - points[0].index))),
            line,
            lows[2].price,
        )
        if i is not None:
            stop = lows[2].price - 0.1 * (view.atr[i] or 0.0)
            yield view.event("diamond", i, line(i), stop, line(i) + height, _pts(points))


# Short pauses after a sharp move.


def _pause(
    view: _View, name: str, pole_bars: int, pole_atr: float, longest: int, deepest: float,
    minimum_gain: float,
) -> Iterator[ChartEvent]:
    """A steep pole, a short pause under its top, and a close above the pause."""

    used = -1
    for top in range(pole_bars, view.size - 1):
        volatility = view.atr[top - pole_bars]
        if volatility is None or top <= used:
            continue
        if view.high[top] < max(view.high[top - pole_bars : top + 1]):
            continue
        foot = min(range(top - pole_bars, top + 1), key=lambda k: view.low[k])
        pole = view.high[top] - view.low[foot]
        if pole < pole_atr * volatility:
            continue
        if minimum_gain and pole < minimum_gain * abs(view.low[foot]):
            continue
        lowest = math.inf
        for i in range(top + 1, min(top + longest + 1, view.size)):
            pause = i - top - 1
            ceiling = max(view.high[top + 1 : i], default=math.inf)
            if pause >= 4 and view.close[i] > ceiling:
                half = pause // 2
                early = range(top + 1, top + 1 + half)
                late = range(i - half, i)
                wide = max(view.high[k] for k in early) - min(view.low[k] for k in early)
                narrow = max(view.high[k] for k in late) - min(view.low[k] for k in late)
                converges = narrow <= 0.7 * wide
                if name == "high_tight_flag" or converges == (name == "pennant"):
                    used = i
                    stop = lowest - 0.1 * (view.atr[i] or 0.0)
                    points = [(foot, view.low[foot]), (top, view.high[top])]
                    yield view.event(name, i, ceiling, stop, ceiling + pole, points)
                break
            lowest = min(lowest, view.low[i])
            if view.high[i] > view.high[top] or view.high[top] - lowest > deepest * pole:
                break


# Rounded shapes.


def _is_round(view: _View, left: int, right: int, rim: float, bottom: float) -> bool:
    """A U and not a V: the low sits near the middle and much time is spent near it."""

    lows = view.low[left : right + 1]
    place = lows.index(min(lows)) / (right - left)
    near = sum(v <= bottom + (rim - bottom) / 3 for v in view.close[left : right + 1])
    return 0.25 <= place <= 0.75 and near >= 0.4 * (right - left + 1)


def _cup(
    view: _View, width: int, shortest: int, longest: int, minimum_atr: float
) -> Iterator[ChartEvent]:
    highs = [p for p in view.pivots(width) if p.high]
    for r, right in enumerate(highs):
        best = None
        for left in reversed(highs[:r]):
            length = right.index - left.index
            if length > longest:
                break
            if left.price < _highest_between(view, left.index + 1, right.index):
                continue
            bottom = min(view.low[left.index : right.index + 1])
            rim = min(left.price, right.price)
            depth = right.price - bottom
            if (
                length >= shortest
                and abs(left.price - right.price) <= 0.15 * depth
                and _wide_enough(view, right.known, depth, minimum_atr)
                and _is_round(view, left.index, right.index, rim, bottom)
            ):
                best = left, bottom, depth
        if best is None:
            continue
        left, bottom, depth = best
        last = right.index + max(3 * width, (right.index - left.index) // 2)
        lowest = min(view.low[right.index + 1 : right.known], default=right.price)
        for i in range(right.known, min(last, view.size - 1) + 1):
            if view.close[i] > right.price and i - right.index > 3:
                points = [(left.index, left.price), (right.index, right.price)]
                stop = lowest - 0.1 * (view.atr[i] or 0.0)
                yield view.event(
                    "cup_with_handle", i, right.price, stop, right.price + depth, points
                )
                break
            lowest = min(lowest, view.low[i])
            # A handle deeper than half of the cup is no handle.
            if right.price - lowest > 0.5 * depth:
                break


def _highest_between(view: _View, start: int, stop: int) -> float:
    """Highest high strictly between two swings."""
    return max(view.high[start:stop], default=-math.inf)


def _rounding(
    view: _View, width: int, shortest: int, longest: int, minimum_atr: float
) -> Iterator[ChartEvent]:
    for left in (p for p in view.pivots(width) if p.high):
        for i in range(left.known, min(left.index + longest, view.size - 1) + 1):
            if view.close[i] <= left.price:
                continue
            bottom = min(view.low[left.index : i + 1])
            depth = left.price - bottom
            if (
                i - left.index >= shortest
                and _wide_enough(view, i, depth, minimum_atr)
                and _is_round(view, left.index, i, left.price, bottom)
            ):
                volatility = view.atr[i] or 0.0
                # The far low is often too distant, so the stop sits in the middle of the bowl.
                stop = left.price - 0.5 * depth - 0.1 * volatility
                points = [(left.index, left.price)]
                yield view.event("rounding", i, left.price, stop, left.price + depth, points)
            break


def _bump_and_run(
    view: _View, width: int, lead_in: int, longest: int, minimum_atr: float
) -> Iterator[ChartEvent]:
    """Written for the top: a rising line, a jump far above it and a close under it.

    It runs on mirrored prices for a SHORT, so the line falls and the bump goes down.
    """

    highs = [p for p in view.pivots(width) if p.high]
    done = -1
    for number, b in enumerate(highs):
        if b.known <= done:
            continue
        line = None
        for a in reversed(highs[:number]):
            if b.index - a.index > longest // 2:
                break
            if b.index - a.index < lead_in or b.price >= a.price:
                continue
            candidate = _line((a.index, a.price), (b.index, b.price))
            if all(view.high[k] <= candidate(k) for k in range(a.index + 1, b.index)):
                line = candidate
                break
        if line is None:
            continue
        lead = max(line(k) - view.low[k] for k in range(a.index, b.index + 1))
        bump = 0.0
        for i in range(b.index + 1, min(b.index + longest, view.size - 1) + 1):
            if view.close[i] > line(i):
                if (
                    i >= b.known
                    and lead > 0
                    and bump >= 2 * lead
                    and _wide_enough(view, i, bump, minimum_atr)
                ):
                    volatility = view.atr[i] or 0.0
                    recent = min(view.low[max(b.index, i - 2 * width) : i + 1])
                    done = i
                    yield view.event(
                        "bump_and_run", i, line(i), recent - 0.1 * volatility, line(i) + lead,
                        [(a.index, a.price), (b.index, b.price)],
                    )
                break
            bump = max(bump, line(i) - view.low[i])


def _measured_move(
    view: _View, width: int, minimum_atr: float, patience: float
) -> Iterator[ChartEvent]:
    for known, chain in view.histories(width):
        if len(chain) < 4 or chain[-1].high:
            continue
        before, start, top, dip = chain[-4:]
        leg = top.price - start.price
        if not (
            0.33 <= (top.price - dip.price) / leg <= 0.67
            and before.price - start.price >= 0.33 * leg  # a decline came first
            and _wide_enough(view, known, leg, minimum_atr)
        ):
            continue
        last = known + max(width, int(patience * (dip.index - start.index)))
        i = _break_up(view, known, last, partial(_level, top.price), dip.price)
        if i is not None and dip.price + leg > view.close[i]:
            stop = dip.price - 0.1 * (view.atr[i] or 0.0)
            yield view.event(
                "measured_move", i, top.price, stop, dip.price + leg, _pts([start, top, dip])
            )


def _gap(view: _View, minimum_atr: float, lookback: int, volume: float) -> Iterator[ChartEvent]:
    """A breakaway gap: the bar opens and stays above everything of the last lookback bars."""

    busy = view.bars.series("volume_ratio", period=20)
    for i in range(lookback, view.size):
        volatility, ratio = view.atr[i - 1], busy[i]
        edge = max(view.high[i - lookback : i])
        if volatility is None or ratio is None or ratio < volume:
            continue
        if view.low[i] - edge >= minimum_atr * volatility:
            stop = view.high[i - 1] - 0.1 * volatility
            points = [(i - 1, view.high[i - 1]), (i, view.low[i])]
            yield view.event("breakaway_gap", i, view.high[i - 1], stop, None, points)


def _island(view: _View, minimum_atr: float, longest: int) -> Iterator[ChartEvent]:
    """A gap down, some bars alone below it, and a gap up over the same prices."""

    for i in range(2, view.size):
        volatility = view.atr[i - 1]
        if volatility is None or view.low[i] - view.high[i - 1] < minimum_atr * volatility:
            continue
        ceiling = view.high[i - 1]
        for start in range(i - 1, max(0, i - longest - 1), -1):
            ceiling = max(ceiling, view.high[start])
            if ceiling >= view.low[i]:
                break
            if view.low[start - 1] - ceiling >= minimum_atr * volatility:
                floor = min(view.low[start:i])
                points = [(start, view.high[start]), (i, view.low[i])]
                yield view.event(
                    "island_reversal", i, ceiling, floor - 0.1 * volatility,
                    ceiling + (ceiling - floor) if ceiling + (ceiling - floor) > view.close[i]
                    else None, points,
                )
                break


def _trendline_break(
    view: _View, width: int, minimum_atr: float, patience: float
) -> Iterator[ChartEvent]:
    """A close above the line through two falling highs, while the lows fall as well."""

    for known, chain in view.histories(width):
        if len(chain) < 4:
            continue
        points = chain[-4:]
        highs, lows = [p for p in points if p.high], [p for p in points if not p.high]
        height = highs[0].price - lows[1].price
        if not (
            highs[1].price < highs[0].price
            and lows[1].price < lows[0].price
            and _wide_enough(view, known, height, minimum_atr)
        ):
            continue
        line = _line(*_pts(highs))
        last = known + max(width, int(patience * (points[-1].index - points[0].index)))
        i = _break_up(view, known, last, line, lows[1].price)
        if i is not None:
            floor = min(view.low[highs[0].index : i + 1])
            target = max(line(i), view.close[i]) + 0.5 * height
            stop = floor - 0.1 * (view.atr[i] or 0.0)
            yield view.event("trendline_break", i, line(i), stop, target, _pts(points))


def _both(bars: Bars, find: Callable[..., Iterator[ChartEvent]], *args: Any) -> list[ChartEvent]:
    return [e for mirrored in (False, True) for e in find(_View(bars, mirrored), *args)]


def _harmonic(bars: Bars, width: int, minimum_atr: float) -> Iterator[ChartEvent]:
    """X-A-B-C-D with the project's ratio bands. D is known only after its right-hand bars."""

    view = _View(bars, False)
    for known, chain in view.histories(width):
        if len(chain) < 5:
            continue
        points = chain[-5:]
        x, _a, _b, _c, d = (p.price for p in points)
        found = classify_harmonic_pattern(
            tuple(
                ConfirmedPivot(p.index, "HIGH" if p.high else "LOW", p.price) for p in points
            )
        )
        swing = abs(points[1].price - d)
        if not found or not _wide_enough(view, known, swing, minimum_atr):
            continue
        sign = -1 if points[-1].high else 1
        close, volatility = view.close[known], view.atr[known] or 0.0
        beyond = min(x, d) if sign > 0 else max(x, d)
        stop, target = beyond - sign * 0.1 * volatility, d + sign * 0.618 * swing
        if sign * (close - stop) > 0 and sign * (target - close) > 0:
            yield ChartEvent(
                "harmonic", "LONG" if sign > 0 else "SHORT", known, d, stop, target,
                tuple(_pts(points)),
            )


def _sweep(view: _View, lookback: int) -> Iterator[ChartEvent]:
    """A low under the previous range and a close back inside it."""

    for i in range(lookback, view.size):
        floor, roof = min(view.low[i - lookback : i]), max(view.high[i - lookback : i])
        volatility = view.atr[i]
        if volatility is None or not (view.low[i] < floor <= view.close[i]):
            continue
        if view.high[i] > roof and view.close[i] <= roof:
            continue  # both sides were swept: no direction
        yield view.event(
            "liquidity_sweep", i, floor, view.low[i] - 0.1 * volatility, None,
            [(i, view.low[i])],
        )


def _value_gap(view: _View, minimum_atr: float) -> Iterator[ChartEvent]:
    """Three candles whose first high lies under the third low."""

    for i in range(2, view.size):
        volatility = view.atr[i]
        if volatility is None or view.low[i] - view.high[i - 2] < minimum_atr * volatility:
            continue
        if view.low[i] <= view.high[i - 2]:
            continue
        yield view.event(
            "fair_value_gap", i, view.high[i - 2], view.low[i - 2] - 0.1 * volatility, None,
            [(i - 2, view.high[i - 2]), (i, view.low[i])],
        )


def _order_block(view: _View, lookback: int, body: float) -> Iterator[ChartEvent]:
    """The last candle against the move before a wide candle that leaves the range."""

    opened = [-v for v in view.bars.open] if view.mirrored else view.bars.open
    for i in range(lookback, view.size):
        volatility, size = view.atr[i], view.high[i] - view.low[i]
        if volatility is None or size <= 0:
            continue
        if (
            view.close[i] - opened[i] >= body * size
            and view.close[i] > max(view.high[i - lookback : i])
            and view.close[i - 1] < opened[i - 1]
        ):
            yield view.event(
                "order_block", i, view.high[i - 1], view.low[i - 1] - 0.1 * volatility, None,
                [(i - 1, view.low[i - 1]), (i - 1, view.high[i - 1])],
            )


SWINGS = {"width": 3, "minimum_atr": 3.0, "patience": 1.0}


def _reversal(name: str, mirrored: bool) -> Callable[..., list[ChartEvent]]:
    def find(bars: Bars, *, width: int, minimum_atr: float, patience: float, equal: float,
             head: float = 0.0) -> list[ChartEvent]:
        view = _View(bars, mirrored)
        return list(_bottoms(view, name, width, minimum_atr, patience, equal, head))

    return find


def _lines(name: str) -> Callable[..., list[ChartEvent]]:
    def find(bars: Bars, *, width: int, minimum_atr: float, patience: float) -> list[ChartEvent]:
        return list(_two_lines(bars, name, width, minimum_atr, patience))

    return find


def _one(function: Callable[..., Iterator[ChartEvent]], mirrored: bool,
         *names: str) -> Callable[..., list[ChartEvent]]:
    def find(bars: Bars, **params: Any) -> list[ChartEvent]:
        return list(function(_View(bars, mirrored), *(params[n] for n in names)))

    return find


def _two(function: Callable[..., Iterator[ChartEvent]], *names: str,
         first: tuple[Any, ...] = ()) -> Callable[..., list[ChartEvent]]:
    def find(bars: Bars, **params: Any) -> list[ChartEvent]:
        return _both(bars, function, *first, *(params[n] for n in names))

    return find


_CUP = {"width": 3, "shortest": 20, "longest": 150, "minimum_atr": 4.0}
_BARR = {"width": 3, "lead_in": 15, "longest": 120, "minimum_atr": 4.0}
_MOVE = {"width": 3, "minimum_atr": 4.0, "patience": 1.0}
_FLAG = {"pole_bars": 8, "pole_atr": 4.0, "longest": 20, "deepest": 0.5, "minimum_gain": 0.0}
_PAUSE_KEYS = ("pole_bars", "pole_atr", "longest", "deepest", "minimum_gain")

# Name: the function and its default parameters. An entry's rule may override a parameter.
DETECTORS: dict[str, tuple[Callable[..., list[ChartEvent]], dict[str, Any]]] = {
    "double_bottom": (_reversal("double", False), {**SWINGS, "equal": 0.2}),
    "double_top": (_reversal("double", True), {**SWINGS, "equal": 0.2}),
    "triple_bottom": (_reversal("triple", False), {**SWINGS, "equal": 0.2}),
    "triple_top": (_reversal("triple", True), {**SWINGS, "equal": 0.2}),
    "head_shoulders_bottom": (
        _reversal("head_shoulders", False), {**SWINGS, "equal": 0.3, "head": 0.2}),
    "head_shoulders_top": (
        _reversal("head_shoulders", True), {**SWINGS, "equal": 0.3, "head": 0.2}),
    "three_rising_valleys": (
        _reversal("three_rising_valleys", False), {**SWINGS, "equal": 0.05}),
    "three_falling_peaks": (
        _reversal("three_rising_valleys", True), {**SWINGS, "equal": 0.05}),
    **{name: (_lines(name), dict(SWINGS)) for name in TOUCHES},
    "diamond": (_two(_diamond, "width", "minimum_atr", "patience"), dict(SWINGS)),
    "flag": (_two(_pause, *_PAUSE_KEYS, first=("flag",)), dict(_FLAG)),
    "pennant": (_two(_pause, *_PAUSE_KEYS, first=("pennant",)), dict(_FLAG)),
    "high_tight_flag": (
        lambda bars, **p: list(
            _pause(_View(bars, False), "high_tight_flag", *(p[k] for k in _PAUSE_KEYS))
        ),
        {"pole_bars": 60, "pole_atr": 4.0, "longest": 35, "deepest": 0.35, "minimum_gain": 0.9},
    ),
    "cup_with_handle": (
        _one(_cup, False, "width", "shortest", "longest", "minimum_atr"), dict(_CUP)),
    "inverted_cup_with_handle": (
        _one(_cup, True, "width", "shortest", "longest", "minimum_atr"), dict(_CUP)),
    "rounding_bottom": (
        _one(_rounding, False, "width", "shortest", "longest", "minimum_atr"), dict(_CUP)),
    "rounding_top": (
        _one(_rounding, True, "width", "shortest", "longest", "minimum_atr"), dict(_CUP)),
    "bump_and_run_top": (
        _one(_bump_and_run, True, "width", "lead_in", "longest", "minimum_atr"), dict(_BARR)),
    "bump_and_run_bottom": (
        _one(_bump_and_run, False, "width", "lead_in", "longest", "minimum_atr"), dict(_BARR)),
    "measured_move_up": (
        _one(_measured_move, False, "width", "minimum_atr", "patience"), dict(_MOVE)),
    "measured_move_down": (
        _one(_measured_move, True, "width", "minimum_atr", "patience"), dict(_MOVE)),
    "breakaway_gap": (
        _two(_gap, "minimum_atr", "lookback", "volume"),
        {"minimum_atr": 0.25, "lookback": 20, "volume": 1.5}),
    "island_reversal": (
        _two(_island, "minimum_atr", "longest"), {"minimum_atr": 0.5, "longest": 15}),
    "trendline_break": (_two(_trendline_break, "width", "minimum_atr", "patience"), dict(SWINGS)),
    "harmonic": (
        lambda bars, **p: list(_harmonic(bars, p["width"], p["minimum_atr"])),
        {"width": 3, "minimum_atr": 3.0}),
    "liquidity_sweep": (_two(_sweep, "lookback"), {"lookback": 20}),
    "fair_value_gap": (_two(_value_gap, "minimum_atr"), {"minimum_atr": 0.25}),
    "order_block": (_two(_order_block, "lookback", "body"), {"lookback": 10, "body": 0.6}),
}


def chart_events(bars: Bars, pattern: str, **params: Any) -> tuple[ChartEvent, ...]:
    """Every completed pattern in time order, at most one for each bar and direction."""

    if pattern not in DETECTORS:
        raise KnowledgeError(f"unknown chart pattern: {pattern}")
    function, defaults = DETECTORS[pattern]
    unknown = set(params) - set(defaults)
    if unknown:
        raise KnowledgeError(f"unknown parameters for {pattern}: {sorted(unknown)}")
    key = ("chart", pattern, tuple(sorted(params.items())))
    if key not in bars.cache:
        kept: list[ChartEvent] = []
        last: dict[str, ChartEvent] = {}
        found = function(bars, **{**defaults, **params})
        for event in sorted(found, key=lambda e: (e.index, e.direction)):
            before = last.get(event.direction)
            if before is not None:
                # The same shape drawn from one swing later breaks its line a few bars later.
                shared = len(set(before.points) & set(event.points))
                if event.index == before.index or (shared >= 2 and event.index - before.index < 6):
                    continue
            last[event.direction] = event
            kept.append(replace(event, pattern=pattern))
        bars.cache[key] = tuple(kept)
    return bars.cache[key]
