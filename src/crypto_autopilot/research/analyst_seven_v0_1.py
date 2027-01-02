"""Analysts modelled on the public methods of known traders. Paper only, research only.

Each analyst has its own virtual account and its own rules, and nothing here passes from one to
another: every account is calculated alone from the same closed candles. The whole period is
calculated again in every run, so a late run changes when a result is seen but not the result.
The numbers in the rules are assumptions of this project, not parameters that a trader published.
Nothing here reads or changes the Paper account, and no result qualifies a strategy.

Every rule is written for a purchase. For a short sale the candles are turned upside down.
"""
from __future__ import annotations

import math
import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.models import Candle
from crypto_autopilot.research import research_traders_v0_1 as base
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms
from crypto_autopilot.research.strategy_fit_v0_1 import situations
from crypto_autopilot.technical import _ema, _wilder

STEP_MS, DAY_MS, HOUR_MS = base.STEP_MS, base.DAY_MS, 3_600_000
HOUR_BARS, DAY_BARS = HOUR_MS // STEP_MS, DAY_MS // STEP_MS
FOUR_HOUR_BARS = 4 * HOUR_BARS
LONG, SHORT = 1, -1
BITCOIN_FALL = 0.03
Series = Mapping[str, base.RunningSeries]


@dataclass(frozen=True, slots=True)
class Part:
    """A share of a position with its own stop and target."""

    share: float
    stop: float
    target: float
    # A share with a price of its own waits there. The stop of all shares is known beforehand.
    limit: float | None = None


@dataclass(frozen=True, slots=True)
class Plan:
    """One order as it is known at ``at_ms``, from candles that closed before."""

    at_ms: int
    coin: str
    side: int
    parts: tuple[Part, ...]
    leaves_ms: int
    rank: float
    # None buys at the open. A limit order waits until ``expires_ms``.
    limit: float | None = None
    expires_ms: int = 0
    risk_scale: float = 1.0
    # The order may not be larger than this, in units of the coin.
    most_units: float = math.inf
    # The pattern began here. After a trade in the same coin it must begin again.
    pattern_ms: int | None = None
    # An analyst with several methods takes the lowest number first.
    order: int = 0
    play: str = ""
    situation: str | None = None
    # A grid buys the same share again after it was sold, until the plan ends.
    repeat: bool = False

    @property
    def ladder(self) -> bool:
        return self.parts[0].limit is not None

    @property
    def average_limit(self) -> float:
        return sum(part.share * part.limit for part in self.parts)

    def possible(self, opened: float) -> bool:
        """Before the trade every stop is on the losing side of its entry and every target on the
        other, and no price is below zero. ``opened`` is the entry of an order without a price."""
        return all(min(part.stop, part.target) > 0 and self.side * part.stop < self.side * (
            part.limit or self.limit or opened) < self.side * part.target for part in self.parts)


class Side:
    """The bars of one coin for one direction. Short sides are turned upside down."""

    def __init__(self, candles: Sequence[Candle], side: int, bars: int) -> None:
        whole = len(candles) // bars * bars
        groups = [candles[i:i + bars] for i in range(0, whole, bars)]
        self.open = [side * group[0].open for group in groups]
        self.close = [side * group[-1].close for group in groups]
        highs = [max(c.high for c in group) for group in groups]
        lows = [min(c.low for c in group) for group in groups]
        self.high, self.low = (highs, lows) if side > 0 else (
            [-value for value in lows], [-value for value in highs])
        self._averages: dict[int, tuple[float | None, ...]] = {}

    def __len__(self) -> int:
        return len(self.close)

    @cached_property
    def atr(self) -> tuple[float | None, ...]:
        ranges = [self.high[0] - self.low[0]] if self.close else []
        ranges += [max(self.high[i], self.close[i - 1]) - min(self.low[i], self.close[i - 1])
                   for i in range(1, len(self))]
        return _wilder(tuple(ranges), 14)

    def average(self, bars: int) -> tuple[float | None, ...]:
        """The exponential average of the closes."""
        if bars not in self._averages:
            self._averages[bars] = _ema(tuple(self.close), bars)
        return self._averages[bars]

    def is_high(self, i: int) -> bool:
        """A turning point above two bars on each side. Known once the second one has closed."""
        return 2 <= i < len(self) - 2 and self.high[i] > max(
            *self.high[i - 2:i], *self.high[i + 1:i + 3])

    def is_low(self, i: int) -> bool:
        return 2 <= i < len(self) - 2 and self.low[i] < min(
            *self.low[i - 2:i], *self.low[i + 1:i + 3])

    @cached_property
    def highs(self) -> list[int]:
        return [i for i in range(len(self)) if self.is_high(i)]

    @cached_property
    def lows(self) -> list[int]:
        return [i for i in range(len(self)) if self.is_low(i)]


class Coin:
    """The candles of one coin in every period that an analyst reads."""

    def __init__(self, name: str, series: base.RunningSeries, tick: float, end_ms: int) -> None:
        self.name, self.tick = name, tick
        self.candles = tuple(c for c in series.candles if c.time_ms < end_ms)
        self.first = self.candles[0].time_ms
        self.end = self.first + len(self.candles) * STEP_MS
        self.payments: dict[int, float] = {}
        for point in series.funding:
            at = point.time_ms // STEP_MS * STEP_MS
            self.payments[at] = self.payments.get(at, 0.0) + point.rate
        self._sides: dict[tuple[int, int], Side] = {}

    def side(self, side: int, bars: int) -> Side:
        key = side, bars
        if key not in self._sides:
            self._sides[key] = Side(self.candles, side, bars)
        return self._sides[key]

    def index(self, at_ms: int) -> int:
        return (at_ms - self.first) // STEP_MS

    @cached_property
    def _situations(self) -> tuple[str | None, ...]:
        whole = len(self.candles) // FOUR_HOUR_BARS * FOUR_HOUR_BARS
        groups = [self.candles[i:i + FOUR_HOUR_BARS] for i in range(0, whole, FOUR_HOUR_BARS)]
        return situations([Candle(
            group[0].time_ms, group[0].open, max(c.high for c in group), min(c.low for c in group),
            group[-1].close, sum(c.volume for c in group)) for group in groups])

    def situation(self, at_ms: int) -> str | None:
        """One of the six situations at the last closed 4-hour bar, or None without the history."""
        last = self.index(at_ms) // FOUR_HOUR_BARS - 1
        return self._situations[last] if last >= 0 else None

    def turnover(self, day: int) -> float:
        """The money that changed hands on one complete day."""
        return sum(c.close * c.volume
                   for c in self.candles[day * DAY_BARS:(day + 1) * DAY_BARS])

    def toward_entry(self, price: float) -> float:
        """A target in upside-up prices of its side, rounded so that it is reached sooner."""
        return round(math.floor(price / self.tick + 1e-9) * self.tick, 12)

    def part(self, side: int, share: float, stop: float, target: float,
             limit: float | None = None) -> Part:
        """A share of a plan, from prices that are upside up for its side.

        A rule can measure a price below zero: the target of a short, or the far stop of a long.
        No trade happens there, so that price becomes the smallest one and is not reached.
        """
        def real(price: float) -> float:
            return max(side * price, self.tick)
        return Part(share, real(stop), real(target), None if limit is None else real(limit))


@dataclass(slots=True)
class Order:
    """A plan that the account accepted."""

    plan: Plan
    quantities: list[float]
    entry: float
    risk_usd: float
    started: bool = False
    # The size of every share, so that a grid can place it again.
    sizes: tuple[float, ...] = ()
    # The size of the plan as a multiple of its own money. The rest is borrowed.
    times: float = 1.0


@dataclass(slots=True)
class Position:
    plan: Plan
    at_ms: int
    entry: float
    quantity: float
    left: list[float]
    stops: list[float]
    risk_usd: float
    first_stop: float
    fees: float = 0.0
    funding: float = 0.0
    gained: float = 0.0
    price: float = 0.0
    exits: list[dict[str, Any]] = field(default_factory=list)
    marks: dict[str, Any] = field(default_factory=dict)
    times: float = 1.0

    @property
    def size(self) -> float:
        return sum(self.left)


class Analyst:
    """The rules of one analyst. A subclass reads closed bars and never an account."""

    # Whether an order that just ended makes room for the next one at the same moment.
    renews = False

    def __init__(self, rules: Mapping[str, Any], cost: float) -> None:
        self.rules, self.cost = rules, cost
        self.market: Mapping[str, Coin] = {}
        self.facts: Mapping[str, Any] = {}

    def see(self, market: Mapping[str, Coin], facts: Mapping[str, Any] | None = None) -> None:
        """Every analyst may compare the coins. It still sees no account.

        ``facts`` holds public numbers from outside the market, each with its publication time.
        """
        self.market, self.facts = market, facts or {}

    def plans(self, coin: Coin, start_ms: int) -> Iterable[Plan]:
        raise NotImplementedError

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        """Move the stops with bars that closed before ``at_ms``, never beyond the first stop."""

    def keeps_waiting(self, plan: Plan, coin: Coin, at_ms: int) -> bool:
        """Whether the orders of a ladder may still wait."""
        return True

    def net_reward(self, entry: float, parts: Sequence[Part]) -> float:
        """What the targets earn for each unit that the stops lose, both after costs."""
        wins = sum(p.share * (abs(p.target - (p.limit or entry))
                              - self.cost * ((p.limit or entry) + p.target)) for p in parts)
        return wins / self.unit_risk(entry, parts)

    def unit_risk(self, entry: float, parts: Sequence[Part]) -> float:
        return sum(p.share * (abs((p.limit or entry) - p.stop)
                              + self.cost * ((p.limit or entry) + p.stop)) for p in parts)


def tighten(position: Position, part: int, stop: float) -> None:
    """``stop`` is a price. A stop only moves towards the market."""
    side = position.plan.side
    if side * stop > side * position.stops[part]:
        position.stops[part] = stop


class DailySweep(Analyst):
    """Price breaks yesterday's extreme, returns above today's open, and is bought on the retest."""

    def trend_level(self, daily: Side, day: int) -> tuple[list[int], list[int]] | None:
        """The confirmed turning points before ``day`` when both kinds rise."""
        highs = [i for i in daily.highs if i + 2 < day]
        lows = [i for i in daily.lows if i + 2 < day]
        if (len(highs) < 2 or len(lows) < 2 or daily.high[highs[-1]] <= daily.high[highs[-2]]
                or daily.low[lows[-1]] <= daily.low[lows[-2]]):
            return None
        return highs, lows

    def plans(self, coin: Coin, start_ms: int) -> Iterable[Plan]:
        for day in range(max(1, (start_ms - coin.first) // DAY_MS),
                         math.ceil(len(coin.candles) / DAY_BARS)):
            for side in (LONG, SHORT):
                plan = self.day_plan(coin, side, day, start_ms)
                if plan:
                    yield plan

    def day_plan(self, coin: Coin, side: int, day: int, start_ms: int) -> Plan | None:
        rules, daily, bars = self.rules, coin.side(side, DAY_BARS), coin.side(side, 1)
        points, atr = self.trend_level(daily, day), daily.atr[day - 1]
        if points is None or not atr:
            return None
        highs, lows = points
        before, first = daily.low[day - 1], day * DAY_BARS
        if min(abs(before - daily.low[i]) for i in lows) > rules["support_distance_atr"] * atr:
            return None
        opened, last = bars.open[first], min(first + DAY_BARS, len(bars)) - 1
        for bar in range(first, last):
            window = bars.low[max(first, bar - rules["reclaim_bars"] + 1):bar + 1]
            if min(window) >= before or bars.close[bar] <= max(before, opened):
                continue
            # The first confirmation of the day decides. There is no second try.
            at = coin.first + (bar + 1) * STEP_MS
            stop = min(bars.low[first:bar + 1]) - coin.tick
            above = [daily.high[i] for i in highs if daily.high[i] > opened]
            if at < start_ms or not above or min(above) <= bars.close[bar] or stop >= opened:
                return None
            parts = (coin.part(side, 1.0, stop, min(above)),)
            reward = self.net_reward(abs(opened), parts)
            if reward < rules["minimum_net_reward"]:
                return None
            midnight = coin.first + (day + 1) * DAY_MS
            return Plan(at, coin.name, side, parts, leaves_ms=midnight, rank=reward,
                        limit=abs(opened), pattern_ms=coin.first + day * DAY_MS,
                        expires_ms=min(at + rules["order_bars"] * STEP_MS, midnight))
        return None

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        side, now = position.plan.side, coin.index(at_ms)
        bars, entered = coin.side(side, 1), coin.index(position.at_ms)
        entry = side * position.entry
        if not position.marks.get("moved"):
            # The bar of the fill is left out: its high may have come before the fill.
            if now - 1 <= entered or bars.high[now - 1] < entry + abs(
                    position.entry - position.first_stop):
                return
            position.marks["moved"] = True
        pivot = now - 3
        if pivot > entered and bars.is_low(pivot):
            tighten(position, 0, side * (bars.low[pivot] - coin.tick))


class VolumeBox(Analyst):
    """A box edge is pierced on high volume and closes back inside. Out at the middle and far edge."""

    def edge_tests(self, hours: Side, first: int, last: int, limit: float, upper: bool,
                   middle: tuple[float, float]) -> int:
        """Tests of one edge. Between two of them an hour must close in the middle."""
        tests, left = 0, True
        for i in range(first, last):
            if hours.high[i] >= limit if upper else hours.low[i] <= limit:
                tests, left = tests + left, False
            elif middle[0] <= hours.close[i] <= middle[1]:
                left = True
        return tests

    def plans(self, coin: Coin, start_ms: int) -> Iterable[Plan]:
        rules, hour_volumes = self.rules, [
            sum(c.volume for c in coin.candles[i:i + HOUR_BARS])
            for i in range(0, len(coin.candles) // HOUR_BARS * HOUR_BARS, HOUR_BARS)]
        box = rules["box_hours"]
        for hour in range(max(box, (start_ms - coin.first) // HOUR_MS - 1), len(hour_volumes)):
            usual = statistics.median(hour_volumes[hour - box:hour])
            if not usual or hour_volumes[hour] < rules["minimum_volume_ratio"] * usual:
                continue
            for side in (LONG, SHORT):
                plan = self.hour_plan(coin, side, hour)
                if plan and plan.at_ms >= start_ms:
                    yield plan

    def hour_plan(self, coin: Coin, side: int, hour: int) -> Plan | None:
        rules, hours, bars = self.rules, coin.side(side, HOUR_BARS), coin.side(side, 1)
        box, first = rules["box_hours"], hour - rules["box_hours"]
        high, low = max(hours.high[first:hour]), min(hours.low[first:hour])
        width, band = high - low, rules["edge_band"] * (high - low)
        if not (hours.low[hour] < low < hours.close[hour] < high and hours.high[hour] <= high):
            return None
        middle = low + band, high - band
        if min(self.edge_tests(hours, first, hour, low + band, False, middle),
               self.edge_tests(hours, first, hour, high - band, True, middle)) < rules["edge_tests"]:
            return None
        stop = hours.low[hour] - coin.tick
        for bar in range((hour + 1) * HOUR_BARS, (hour + 1) * HOUR_BARS + rules["confirm_bars"]):
            if bar + 1 >= len(bars) or bars.low[bar] <= stop:
                return None
            if bars.close[bar] > bars.high[bar - 1]:
                break
        else:
            return None
        entry, at = bars.open[bar + 1], coin.first + (bar + 1) * STEP_MS
        if not low <= entry <= low + band:
            return None
        targets = (coin.toward_entry((low + high) / 2),
                   coin.toward_entry(high - width / rules["far_edge_divisor"]))
        recent = hours.atr[max(0, hour - box):hour]
        wild = None not in (*recent, hours.atr[hour]) and (
            hours.atr[hour] > rules["wild_atr_ratio"] * statistics.median(recent))
        usual = statistics.median(c.close * c.volume for c in coin.candles[
            bar + 1 - rules["size_bars"]:bar + 1])
        return Plan(
            at, coin.name, side, tuple(coin.part(side, 0.5, stop, target) for target in targets),
            leaves_ms=at + rules["maximum_hours"] * HOUR_MS,
            rank=coin.turnover(at_day(coin, at) - 1),
            risk_scale=rules["wild_risk_scale"] if wild else 1.0,
            most_units=rules["size_share_of_turnover"] * usual / abs(entry),
            pattern_ms=coin.first + first * HOUR_MS)


def at_day(coin: Coin, at_ms: int) -> int:
    return (at_ms - coin.first) // DAY_MS


class LongBox(Analyst):
    """A daily close outside a box of 70 days. One half leaves early and one follows the trend."""

    def plans(self, coin: Coin, start_ms: int) -> Iterable[Plan]:
        for day in range(max(self.rules["box_days"], (start_ms - coin.first) // DAY_MS - 1),
                         len(coin.candles) // DAY_BARS):
            if (day + 1) * DAY_BARS >= len(coin.candles):
                return
            for side in (LONG, SHORT):
                plan = self.day_plan(coin, side, day)
                if plan:
                    yield plan

    def edge_held(self, points: Sequence[int]) -> bool:
        return len(points) > 1 and points[-1] - points[0] >= self.rules["days_between_tests"]

    def day_plan(self, coin: Coin, side: int, day: int) -> Plan | None:
        return self.box(coin, side, day, self.rules["box_days"])

    def box(self, coin: Coin, side: int, day: int, days: int) -> Plan | None:
        rules, daily = self.rules, coin.side(side, DAY_BARS)
        first = day - days
        high, low = max(daily.high[first:day]), min(daily.low[first:day])
        width = high - low
        if daily.close[day] <= high or width <= 0:
            return None
        band = rules["edge_band"] * width
        # A turning point needs two closed days after it, still before the day of the breakout.
        if not (self.edge_held([i for i in daily.highs
                                if first <= i < day - 2 and daily.high[i] >= high - band])
                and self.edge_held([i for i in daily.lows
                                    if first <= i < day - 2 and daily.low[i] <= low + band])):
            return None
        at = coin.first + (day + 1) * DAY_MS
        entry, measured = coin.side(side, 1).open[(day + 1) * DAY_BARS], high + width
        above = [daily.high[i] for i in daily.highs if i < day - 2 and daily.high[i] > entry]
        near = coin.toward_entry(min([measured, *above]))
        far = coin.toward_entry(measured)
        if not high < entry < near:
            return None
        whole = daily.high[day] - daily.low[day]
        inside = min(high, daily.high[day]) - max(low, daily.low[day])
        slow = daily.low[day - 1]
        fast = daily.low[day] if whole and inside / whole > rules["last_day_share"] else slow
        parts = coin.part(side, 0.5, fast, near), coin.part(side, 0.5, slow, far)
        if (max(fast, slow) >= entry
                or self.net_reward(abs(entry), parts) < rules["minimum_net_reward"]):
            return None
        return Plan(at, coin.name, side, parts, rank=coin.turnover(day),
                    leaves_ms=at + rules["maximum_days"] * DAY_MS)

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        if at_ms % DAY_MS or at_ms == position.at_ms:
            return
        side, marks, day = position.plan.side, position.marks, at_day(coin, at_ms) - 1
        daily = coin.side(side, DAY_BARS)
        # Three-day rule: a new high, later a close below the low of that day, then a break.
        if not marks:
            entered = at_day(coin, position.at_ms)
            marks.update(high=daily.high[entered - 1], low=daily.low[entered - 1], setup=None)
        if daily.high[day] > marks["high"]:
            marks.update(high=daily.high[day], low=daily.low[day], setup=None)
            position.stops[0] = position.plan.parts[0].stop
        elif marks["setup"] is None and daily.close[day] < marks["low"]:
            marks["setup"] = daily.low[day]
            tighten(position, 0, side * (daily.low[day] - coin.tick))
        days = self.rules["average_days"]
        average, before = (statistics.fmean(daily.close[i - days + 1:i + 1]) for i in (day, day - 1))
        if average < before and daily.high[day] < average:
            tighten(position, 1, side * (daily.low[day] - coin.tick))


KINDS: dict[str, type[Analyst]] = {
    "DAILY_SWEEP": DailySweep, "VOLUME_BOX": VolumeBox, "LONG_BOX": LongBox}


class Account:
    """The virtual money of one analyst, one 15-minute candle at a time."""

    def __init__(self, analyst: Analyst, coins: Mapping[str, Coin], limits: Mapping[str, float],
                 order_rules: Mapping[str, Sequence[float]], capital: float) -> None:
        self.analyst, self.coins, self.limits = analyst, coins, limits
        self.order_rules, self.cash, self.cost = order_rules, capital, analyst.cost
        self.orders: dict[str, Order] = {}
        self.held: dict[str, Position] = {}
        self.ended: dict[str, int] = {}
        self.behind: dict[str, int] = {}
        self.closed: list[dict[str, Any]] = []
        self.placed = self.unfilled = 0
        self.opening, self.halted, self.start = capital, False, capital

    # Values

    def open_value(self, position: Position) -> float:
        """Profit of what is left, after the cost of leaving it now."""
        size, price = position.size, position.price
        return size * (position.plan.side * (price - position.entry) - self.cost * price)

    def equity(self) -> float:
        return self.cash + sum(self.open_value(p) for p in self.held.values())

    def used(self) -> tuple[float, float]:
        """The money and the risk that positions and waiting orders already take."""
        money = sum(p.size * p.price / p.times for p in self.held.values())
        risk = sum(
            sum(left * max(0.0, p.plan.side * (p.entry - stop) + self.cost * (p.entry + stop))
                for left, stop in zip(p.left, p.stops, strict=True))
            for p in self.held.values())
        return (money + sum(sum(o.quantities) * o.entry / o.times for o in self.orders.values()),
                risk + sum(o.risk_usd for o in self.orders.values()))

    # Orders

    def split(self, quantity: float, plan: Plan, price: float) -> list[float] | None:
        """Whole order steps for every part, or None when a part is too small to trade."""
        step, smallest, largest, minimum_usd = self.order_rules[plan.coin]
        least = max(smallest, self.limits["minimum_order_usd"] / price, minimum_usd / price)
        total = math.floor(min(quantity, largest) / step + 1e-9)
        counts = [math.floor(total * part.share + 1e-9) for part in plan.parts[:-1]]
        counts.append(total - sum(counts))
        quantities = [round(count * step, 12) for count in counts]
        return quantities if min(quantities) >= least else None

    def share_now(self, plan: Plan) -> float:
        """The part of the usual size, smaller after losses for an analyst that works that way."""
        rule = self.limits.get("after_losses")
        if not rule:
            return 1.0
        behind = self.behind.get(plan.play if rule["for_each_play"] else "", 0)
        return rule["shares"][min(behind, len(rule["shares"]) - 1)]

    def learn(self, plan: Plan, earned: float) -> None:
        """One step down after a loss and one step up after a gain. It never goes above the start."""
        rule = self.limits.get("after_losses")
        if rule:
            key = plan.play if rule["for_each_play"] else ""
            behind = self.behind.get(key, 0) + (1 if earned < 0 else -1)
            self.behind[key] = min(max(behind, 0), len(rule["shares"]) - 1)

    def money_for(self, plan: Plan) -> float:
        """The largest part of the account that one plan may use."""
        limits = self.limits
        most = limits.get("money_of_coin", {}).get(plan.coin) or limits.get(
            "money_of_play", {}).get(plan.play) or limits["money_per_plan"]
        # Where the money and not the stop decides the size, half a plan uses half the money.
        return most * (plan.risk_scale * self.share_now(plan) if limits.get("scale_money") else 1)

    def times_for(self, plan: Plan, entry: float) -> float:
        """How many times its own money a plan may use. The stop must come well before the price at
        which an exchange would take the position away, so a far stop borrows less or nothing."""
        rule = self.limits.get("borrow")
        rate = rule["rates"].get(plan.coin) if rule and plan.play in rule.get("plays", (plan.play,)) else None
        if rate is None:
            return 1.0
        away = max(abs(p.stop / (p.limit or entry) - 1) for p in plan.parts) / rule["stop_within"]
        own = 1 - (1 - rate) * (1 - away) if plan.side > 0 else (1 + rate) * (1 + away) - 1
        equity, most = self.equity(), rule["times"]
        # Some borrow more only with money that the account has earned.
        if equity - self.start >= self.money_for(plan) * equity:
            most = rule.get("times_with_gains", most)
        return max(1.0, min(most, math.floor(10 / own) / 10))

    def free_money(self) -> float:
        """Money that is in no position and no order. A profit that is still open is not free."""
        return (self.cash - sum(p.size * p.entry / p.times for p in self.held.values())
                - sum(sum(o.quantities) * o.entry / o.times for o in self.orders.values()))

    def taken_at(self, position: Position) -> tuple[float, float] | None:
        """The price at which the exchange takes a borrowed position, and the price at which its own
        money is gone. Funding is paid from that money."""
        if position.times <= 1 or not position.size:
            return None
        side, rate = position.plan.side, self.limits["borrow"]["rates"][position.plan.coin]
        own = position.entry / position.times - max(0.0, position.funding) / position.size
        gone = position.entry - side * own
        return gone / (1 - side * rate), gone

    def accept(self, plan: Plan, entry: float) -> Order | None:
        """Size the plan by what its stops would lose. Too little room means no order."""
        limits, equity = self.limits, self.equity()
        money, risk = self.used()
        unit, times = self.analyst.unit_risk(entry, plan.parts), self.times_for(plan, entry)
        quantity = min(
            limits["risk_per_plan"] * plan.risk_scale * self.share_now(plan) * equity / unit,
            (limits["risk_of_all_plans"] * equity - risk) / unit,
            self.money_for(plan) * equity * times / entry,
            (limits["money_of_all_plans"] * equity - money) * times / entry, plan.most_units,
            self.free_money() * times / entry if "borrow" in limits else math.inf)
        quantities = self.split(quantity, plan, entry) if quantity > 0 else None
        return Order(plan, quantities, entry, sum(quantities) * unit,
                     sizes=tuple(quantities), times=times) if quantities else None

    def key(self, plan: Plan) -> str:
        """One position for each coin, or one for each method of a coin."""
        return f"{plan.coin}|{plan.play}" if self.limits.get("plays_share_a_coin") else plan.coin

    def is_free(self, plan: Plan) -> bool:
        """A coin never has positions in both directions."""
        taken = [item.plan for item in (*self.held.values(), *self.orders.values())
                 if item.plan.coin == plan.coin]
        return all(other.side == plan.side and self.key(other) != self.key(plan)
                   for other in taken)

    def choose(self, plans: Sequence[Plan]) -> None:
        """One new plan at a time, or a few for an analyst that spreads its money."""
        for _ in range(self.limits.get("new_plans_at_once", 1)):
            self.choose_one(plans)

    def choose_one(self, plans: Sequence[Plan]) -> None:
        """The first choice of the analyst, or none."""
        free = [plan for plan in plans if self.is_free(plan)
                and (plan.pattern_ms is None
                     or plan.pattern_ms >= self.ended.get(self.key(plan), 0))]
        if self.halted or not free or (
                len(self.held) + len(self.orders) >= self.limits["maximum_plans"]):
            return
        plan = min(free, key=lambda item: (item.order, -item.rank, item.coin))
        bar = self.bar(plan.coin, plan.at_ms)
        order = self.accept(plan, plan.average_limit if plan.ladder else plan.limit or bar.open)
        if order is None:
            return
        self.placed += 1
        if plan.limit is None:
            self.enter(order, plan.at_ms, bar.open, order.quantities)
        else:
            self.orders[self.key(plan)] = order

    def enter(self, order: Order, at_ms: int, price: float, quantities: list[float]) -> None:
        plan, size = order.plan, sum(quantities)
        fee = size * price * self.cost
        self.cash -= fee
        self.held[self.key(plan)] = Position(
            plan, at_ms, price, size, list(quantities), [part.stop for part in plan.parts],
            self.analyst.unit_risk(price, plan.parts) * size, plan.parts[0].stop,
            fees=fee, price=price, times=order.times)

    def leave(self, coin: str, part: int, price: float, at_ms: int, reason: str) -> None:
        position = self.held[coin]
        size, position.left[part] = position.left[part], 0.0
        fee, gain = size * price * self.cost, position.plan.side * size * (price - position.entry)
        self.cash += gain - fee
        position.fees += fee
        position.gained += gain
        position.price = price
        position.exits.append({"atMs": at_ms, "price": price, "reason": reason,
                               "share": round(size / position.quantity, 4)})
        if not position.size:
            self.closed.append({**self.row(position), "exitedAtMs": at_ms, "exitPrice": price,
                                "exitReason": reason})
            self.ended[coin] = at_ms
            self.learn(position.plan, self.closed[-1]["netPnlUsd"])
            del self.held[coin]

    def row(self, position: Position) -> dict[str, Any]:
        net = (position.gained - position.fees - position.funding
               + (self.open_value(position) if position.size else 0.0))
        return {
            "coin": position.plan.coin, "side": "LONG" if position.plan.side > 0 else "SHORT",
            "enteredAtMs": position.at_ms, "entryPrice": position.entry,
            "notionalUsd": round(position.quantity * position.entry, 2),
            "feesUsd": round(position.fees, 4), "fundingUsd": round(position.funding, 4),
            "netPnlUsd": round(net, 4), "r": round(net / position.risk_usd, 2),
            "exits": list(position.exits),
            **({"play": position.plan.play, "situation": position.plan.situation}
               if position.plan.play else {}),
            **({"leverage": position.times, "ownMoneyUsd": round(
                position.quantity * position.entry / position.times, 2)}
               if position.times > 1 else {})}

    # One candle

    def bar(self, coin: str, at_ms: int) -> Candle | None:
        item = self.coins[coin]
        return item.candles[item.index(at_ms)] if at_ms < item.end else None

    def at_open(self, at_ms: int) -> None:
        """Funding, tighter stops and every exit that the first price already decides."""
        for name in list(self.held):
            position = self.held[name]
            bar = self.bar(position.plan.coin, at_ms)
            if bar is None:
                continue
            side, coin = position.plan.side, self.coins[position.plan.coin]
            paid = side * coin.payments.get(at_ms, 0.0) * position.size * bar.open
            self.cash -= paid
            position.funding += paid
            self.analyst.manage(position, coin, at_ms)
            late, taken = at_ms >= position.plan.leaves_ms, self.taken_at(position)
            for part, left in enumerate(list(position.left)):
                if not left:
                    continue
                if taken and side * bar.open <= side * taken[0]:
                    self.leave(name, part, taken[1], at_ms, "liquidation")
                elif position.marks.get("leave"):
                    self.leave(name, part, bar.open, at_ms, position.marks["leave"])
                elif side * bar.open <= side * position.stops[part]:
                    self.leave(name, part, bar.open, at_ms, self.stop_reason(position, part, True))
                elif late:
                    self.leave(name, part, bar.open, at_ms, "max_holding_time")

    @staticmethod
    def stop_reason(position: Position, part: int, gap: bool = False) -> str:
        if position.stops[part] != position.plan.parts[part].stop:
            return "trailing_stop"
        return "stop_gap" if gap else "stop"

    def fill_orders(self, at_ms: int) -> None:
        """A limit order needs a price beyond it. A touch is no trade."""
        for name in list(self.orders):
            order = self.orders[name]
            bar = self.bar(order.plan.coin, at_ms)
            plan, part = order.plan, order.plan.parts[0]
            if bar is None:
                continue
            if plan.ladder:
                self.fill_ladder(order, bar)
                continue
            side = plan.side
            low, high = (bar.low, bar.high) if side > 0 else (-bar.high, -bar.low)
            if at_ms >= plan.expires_ms or side * bar.open <= side * part.stop:
                self.cancel(name)
                continue
            filled, stopped = low < side * plan.limit, low <= side * part.stop
            # The order of events inside a candle is unknown, so the worse one counts.
            if high >= side * part.target and not stopped:
                self.cancel(name)
                continue
            quantities = self.split(min(
                sum(order.quantities), self.limits["share_of_bar_volume"] * bar.volume,
            ), plan, plan.limit) if filled else None
            if quantities is None:
                continue
            del self.orders[name]
            self.enter(order, at_ms, plan.limit, quantities)
            if stopped:
                self.leave(name, 0, part.stop, at_ms + STEP_MS, "stop")
            else:
                self.held[name].price = bar.close
                self.held[name].marks["filled_ms"] = at_ms

    def fill_ladder(self, order: Order, bar: Candle) -> None:
        """Every share waits at its own price. The first exit withdraws the shares still waiting."""
        plan, name, side = order.plan, self.key(order.plan), order.plan.side
        held, stop = self.held.get(name), side * plan.parts[0].stop
        low, high = (bar.low, bar.high) if side > 0 else (-bar.high, -bar.low)
        stopped = low <= stop
        if plan.repeat and order.started:
            order.quantities = [0.0 if held and held.left[i] else size
                                for i, size in enumerate(order.sizes)]
        if (bar.time_ms >= plan.expires_ms or side * bar.open <= stop
                or not self.analyst.keeps_waiting(plan, self.coins[plan.coin], bar.time_ms)
                or order.started and not plan.repeat and (held is None or held.exits)
                or not order.started and not plan.repeat and not stopped and high >= side * plan.parts[0].target):
            self.cancel(name)
            return
        step, smallest, _, minimum_usd = self.order_rules[plan.coin]
        room = self.limits["share_of_bar_volume"] * bar.volume
        for i, part in enumerate(plan.parts):
            if not order.quantities[i] or low >= side * part.limit:
                continue
            # A grid order is placed again only after the price was above it.
            if plan.repeat and side * bar.open <= side * part.limit:
                continue
            size = round(math.floor(min(order.quantities[i], room) / step + 1e-9) * step, 12)
            if size < max(smallest, self.limits["minimum_order_usd"] / part.limit,
                          minimum_usd / part.limit):
                continue
            room, order.quantities[i], order.started = room - size, 0.0, True
            self.add(order, i, size, bar.time_ms)
        if name in self.held and order.started:
            position = self.held[name]
            position.price = bar.close
            if position.marks.get("filled_ms") == bar.time_ms and stopped:
                for i, left in enumerate(list(position.left)):
                    if left:
                        self.leave(name, i, plan.parts[i].stop, bar.time_ms + STEP_MS, "stop")
        order.risk_usd = sum(
            size * self.analyst.unit_risk(part.limit, [part]) / part.share
            for size, part in zip(order.quantities, plan.parts, strict=True))
        if stopped or not plan.repeat and (
                name not in self.held and order.started or not any(order.quantities)):
            del self.orders[name]

    def add(self, order: Order, part: int, size: float, at_ms: int) -> None:
        """Put one share of a ladder into the position. Its price is the average of the shares."""
        plan, price, name = order.plan, order.plan.parts[part].limit, self.key(order.plan)
        fee = size * price * self.cost
        self.cash -= fee
        if name not in self.held:
            # A result is measured against the whole plan. Against the filled shares alone, a gain
            # that only one share caught would look larger than a loss that hit them all.
            whole = sum(planned * self.analyst.unit_risk(share.limit, [share]) / share.share
                        for planned, share in zip(order.sizes, plan.parts, strict=True))
            self.held[name] = Position(
                plan, at_ms, price, 0.0, [0.0] * len(plan.parts), [p.stop for p in plan.parts],
                whole, plan.parts[0].stop, price=price, times=order.times)
        held = self.held[name]
        held.entry = (held.entry * held.size + price * size) / (held.size + size)
        held.quantity += size
        held.left[part] += size
        held.fees += fee
        held.marks["filled_ms"] = at_ms

    def cancel(self, coin: str) -> None:
        self.unfilled += not self.orders.pop(coin).started

    def during(self, at_ms: int) -> None:
        """Stops before targets, because a candle does not tell which came first."""
        for name in list(self.held):
            position = self.held[name]
            bar = self.bar(position.plan.coin, at_ms)
            if bar is None or position.marks.get("filled_ms") == at_ms:
                continue
            side, ends = position.plan.side, at_ms + STEP_MS
            low, high = (bar.low, bar.high) if side > 0 else (-bar.high, -bar.low)
            position.price, taken = bar.close, self.taken_at(position)
            for part, left in enumerate(list(position.left)):
                target = position.plan.parts[part].target
                if left and taken and side * position.stops[part] <= side * taken[0] and (
                        low <= side * taken[0]):
                    self.leave(name, part, taken[1], ends, "liquidation")
                elif left and low <= side * position.stops[part]:
                    self.leave(name, part, position.stops[part], ends,
                               self.stop_reason(position, part))
                elif left and high > side * target:
                    self.leave(name, part, target, ends, "target")
            if name in self.held:
                position.price = bar.close

    def step(self, at_ms: int, plans: Sequence[Plan]) -> float:
        if not at_ms % DAY_MS:
            self.opening, self.halted = self.equity(), False
        self.at_open(at_ms)
        if self.analyst.renews:
            for name in [n for n, o in self.orders.items() if at_ms >= o.plan.expires_ms]:
                self.cancel(name)
        self.choose(plans)
        self.fill_orders(at_ms)
        self.during(at_ms)
        value = self.equity()
        if value <= self.opening * (1 - self.limits["daily_loss"]):
            self.halted = True
            for name in list(self.orders):
                self.cancel(name)
        return value


def load_analyst(entry: Mapping[str, Any], config: Mapping[str, Any]) -> Analyst:
    cost = sum(config["costs_bps_per_side"].values()) / 10_000
    return KINDS[entry["kind"]](entry["rules"], cost)


def candidate_id(entry: Mapping[str, Any]) -> str:
    """Changed rules are another version, and so are the changed sizes of a main account."""
    sizes = [entry["limits"]] if "follows" in entry or entry["kind"] == "TOP" else []
    return f"{entry['id']}-{sha256_json([entry['kind'], entry['rules'], *sizes])[:12]}"


def bitcoin_fell(series: Series, at_ms: int) -> bool:
    """Whether Bitcoin lost 3 percent in the last closed hour. Only noted, never a filter."""
    if "BTC" not in series:
        return False
    candles = series["BTC"].candles
    last = (at_ms // HOUR_MS * HOUR_MS - candles[0].time_ms) // STEP_MS
    return HOUR_BARS <= last <= len(candles) and (
        candles[last - 1].close <= candles[last - HOUR_BARS].open * (1 - BITCOIN_FALL))


def horizon_hours(entry: Mapping[str, Any]) -> int:
    def hours(rules: Mapping[str, Any]) -> int:
        return rules.get("maximum_hours") or rules.get("maximum_days", 1) * 24
    if "maximum_hours" in entry["rules"]:
        return entry["rules"]["maximum_hours"]
    return max(map(hours, (play["rules"] for play in entry["rules"]["plays"])), default=24) if (
        "plays" in entry["rules"]) else hours(entry["rules"])


def simulate(entry: Mapping[str, Any], series: Series, config: Mapping[str, Any],
             facts: Mapping[str, Any] | None = None,
             keep: dict[str, Any] | None = None) -> dict[str, Any]:
    """The account of one analyst. It gets no other analyst, so it cannot depend on one. Only the
    eighth, top, hears the others through ``facts``. ``keep`` receives the rules and plans."""
    start, end = utc_ms(config["start_utc"]), utc_ms(config["end_utc"])
    capital = float(config["virtual_equity_usd"])
    chosen = entry["rules"].get("coins", series)
    coins = {name: Coin(name, item, config["price_steps"][name], end)
             for name, item in series.items() if name in chosen}
    analyst = load_analyst(entry, config)
    analyst.see(coins, facts)
    waiting: dict[int, list[Plan]] = {}
    for coin in coins.values():
        opens = coin.side(LONG, 1).open
        for plan in analyst.plans(coin, start):
            if plan.at_ms < coin.end and not plan.possible(opens[coin.index(plan.at_ms)]):
                raise ValueError(f"{plan.play or entry['id']} {coin.name}: a stop or target is "
                                 "on the wrong side of the entry")
            waiting.setdefault(plan.at_ms, []).append(plan)
    if keep is not None:
        keep |= {"analyst": analyst, "plans": [plan for at in sorted(waiting) for plan in waiting[at]]}
    account = Account(analyst, coins, {**config["limits_per_account"], **entry.get("limits", {})},
                      config["order_rules"]["coins"], capital)
    days: list[float] = []
    for at in range(start, max(coin.end for coin in coins.values()), STEP_MS):
        # A plan needs a candle to trade in, which the newest coins may not have yet.
        plans = [plan for plan in waiting.get(at, ()) if at < coins[plan.coin].end]
        value = account.step(at, plans)
        if not (at + STEP_MS) % DAY_MS:
            days.append(round(value, 4))
    still = [{**account.row(p), "markPrice": p.price, "stopPrice": max(
        (stop for stop, left in zip(p.stops, p.left, strict=True) if left),
        key=lambda value, side=p.plan.side: side * value),
        **({"liquidationPrice": taken[0]} if (taken := account.taken_at(p)) else {})}
        for p in account.held.values()]
    hours = horizon_hours(entry)
    trades = [{**trade, **({"bitcoinFell": True} if bitcoin_fell(series, trade["enteredAtMs"])
                           else {})} for trade in (*account.closed, *still)]
    row = base.account_row({
        "id": entry["id"], "name": entry["name"], "candidateId": candidate_id(entry),
        "horizon": base.horizon(hours * HOUR_MS), "maximumHoldingHours": hours,
    }, trades, days, round(account.equity(), 4), capital=capital, start_ms=start)
    return {
        **row, "inspiredBy": entry["inspired_by"],
        "ordersPlaced": account.placed, "ordersUnfilled": account.unfilled,
        "waiting": [{"coin": o.plan.coin, "side": "LONG" if o.plan.side > 0 else "SHORT",
                     "limitPrice": o.plan.limit, "stopPrice": o.plan.parts[0].stop,
                     "targetPrice": o.plan.parts[0].target, "expiresAtMs": o.plan.expires_ms}
                    for o in account.orders.values()]}
