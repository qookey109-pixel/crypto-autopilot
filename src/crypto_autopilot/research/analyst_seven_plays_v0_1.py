"""Analysts with several methods, one for each kind of market. Paper only, research only.

A playbook is an ordered list of methods. The situation of the coin at the last closed 4-hour bar
decides which methods may act and in which direction. When several fit, the first of the list
comes first, and a coin never has more than one order or position at a time. Where no method fits,
the analyst does nothing. The numbers are assumptions of this project, not parameters that a
trader published, and none was tried on past prices.
"""
from __future__ import annotations

import statistics
import math
from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Any

from crypto_autopilot.research import analyst_seven_model_v0_1  # noqa: F401 - adds its methods
from crypto_autopilot.research import analyst_seven_v0_1 as seven
from crypto_autopilot.research.analyst_seven_v0_1 import (
    DAY_BARS, DAY_MS, FOUR_HOUR_BARS, HOUR_BARS, HOUR_MS, LONG, SHORT,
    Analyst, Coin, Plan, Position, at_day, tighten,
)

WAYS = {"LONG": (LONG,), "SHORT": (SHORT,), "BOTH": (LONG, SHORT)}
SATURDAY = 2  # 1970-01-03 was a Saturday.


class HourPlay(Analyst):
    """A method that looks once after every closed hour."""

    def plans(self, coin: Coin, start_ms: int) -> Iterable[Plan]:
        for hour in range(max(0, (start_ms - coin.first) // HOUR_MS - 1),
                          len(coin.candles) // HOUR_BARS):
            at = coin.first + (hour + 1) * HOUR_MS
            if at < start_ms or at >= coin.end:
                continue
            for side in (LONG, SHORT):
                plan = self.hour_plan(coin, side, hour, at)
                if plan:
                    yield plan

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        raise NotImplementedError

    def too_far(self, entry: float, stop: float) -> bool:
        """An analyst may leave a trade alone when its stop would be too far away."""
        return abs(entry - stop) > self.rules.get("furthest_stop", math.inf) * abs(entry)

    def market_order(self, coin: Coin, side: int, at: int, stop: float,
                     targets: Iterable[float], pattern_ms: int) -> Plan | None:
        """Buy at the next open when the targets still pay for the stop."""
        entry = coin.side(side, 1).open[coin.index(at)]
        targets = [coin.toward_entry(target) for target in targets]
        if stop >= entry or min(targets) <= entry or self.too_far(entry, stop):
            return None
        parts = tuple(coin.part(side, 1 / len(targets), stop, target) for target in targets)
        reward = self.net_reward(abs(entry), parts)
        if reward < self.rules["minimum_net_reward"]:
            return None
        return Plan(at, coin.name, side, parts, rank=reward, pattern_ms=pattern_ms,
                    leaves_ms=at + self.rules["maximum_hours"] * HOUR_MS)


class TrendPullback(HourPlay):
    """In a strong trend a shallow pullback to the fast average is bought when it turns."""

    def stronger(self, coin: Coin, side: int, hour: int, at: int) -> bool:
        """The coin moved further than Bitcoin. Bitcoin itself needs no comparison."""
        if coin.name == "BTC":
            return True
        bitcoin, hours = self.market.get("BTC"), self.rules["compare_hours"]
        if bitcoin is None or at > bitcoin.end or hour < hours:
            return False
        own, other = coin.side(1, HOUR_BARS).close, bitcoin.side(1, HOUR_BARS).close
        last = (at - bitcoin.first) // HOUR_MS - 1
        return last >= hours and side * own[hour] / own[hour - hours] > (
            side * other[last] / other[last - hours])

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        rules, hours = self.rules, coin.side(side, HOUR_BARS)
        fast, slow = hours.average(rules["fast_hours"]), hours.average(rules["slow_hours"])
        since = hour - rules["pullback_hours"]
        if since < 1 or slow[since] is None or not (
                hours.close[hour] > max(fast[hour], hours.high[hour - 1]) and fast[hour] > slow[hour]):
            return None
        touched = [i for i in range(since, hour) if hours.low[i] <= fast[i]]
        if not touched or any(hours.close[i] < slow[i] for i in range(since, hour + 1)) or (
                not self.stronger(coin, side, hour, at)):
            return None
        entry = coin.side(side, 1).open[coin.index(at)]
        stop = min(min(hours.low[touched[0]:hour + 1]) - coin.tick, entry - hours.atr[hour])
        return self.market_order(
            coin, side, at, stop, [entry + times * (entry - stop) for times in rules["targets_r"]],
            coin.first + touched[0] * HOUR_MS)

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        """After one unit of risk the stops follow the confirmed lows of the hours."""
        if at_ms % HOUR_MS:
            return
        side, hours = position.plan.side, coin.side(position.plan.side, HOUR_BARS)
        now, entered = (at_ms - coin.first) // HOUR_MS, (position.at_ms - coin.first) // HOUR_MS
        if not position.marks.get("moved"):
            if now <= entered or hours.high[now - 1] < side * position.entry + abs(
                    position.entry - position.first_stop):
                return
            position.marks["moved"] = True
        if now - 3 > entered and hours.is_low(now - 3):
            for part in range(len(position.stops)):
                tighten(position, part, side * (hours.low[now - 3] - coin.tick))


class CleanReclaim(HourPlay):
    """A daily turning point is lost and regained within a few hours, with no retest between."""

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        hours, daily, day = coin.side(side, HOUR_BARS), coin.side(side, DAY_BARS), at_day(coin, at - 1)
        lows = [i for i in daily.lows if i + 2 < day]
        if not lows:
            return None
        level = daily.low[lows[-1]]
        if hours.close[hour] <= level:
            return None
        lost = hour
        while lost and hours.close[lost - 1] < level:
            lost -= 1
        if not 0 < hour - lost <= self.rules["reclaim_hours"] or lost == 0 or any(
                hours.high[i] >= level for i in range(lost + 1, hour)):
            return None
        above = [daily.high[i] for i in daily.highs if i + 2 < day and daily.high[i] > hours.close[hour]]
        if not above:
            return None
        return self.market_order(coin, side, at, min(hours.low[lost:hour + 1]) - coin.tick,
                                 [min(above)], coin.first + lost * HOUR_MS)


class DeepPullback(HourPlay):
    """After a close beyond the last 4-hour high, wait in the deep part of the pullback."""

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        if (hour + 1) % 4:
            return None
        rules, bars, last = self.rules, coin.side(side, FOUR_HOUR_BARS), (hour + 1) // 4 - 1
        highs = [i for i in bars.highs if i + 2 < last]
        if not highs or not bars.close[last] > bars.high[highs[-1]] >= bars.close[last - 1]:
            return None
        lows = [i for i in bars.lows if highs[-1] <= i and i + 2 < last]
        if not lows:
            return None
        low, high = bars.low[lows[-1]], bars.high[last]
        limit = coin.toward_entry(high - rules["retracement"] * (high - low))
        stop, entry = low - coin.tick, coin.side(side, 1).open[coin.index(at)]
        if not stop < limit < entry:
            return None
        parts = (coin.part(side, 1.0, stop, coin.toward_entry(high)),)
        reward = self.net_reward(abs(limit), parts)
        if reward < rules["minimum_net_reward"]:
            return None
        return Plan(at, coin.name, side, parts, rank=reward, limit=abs(limit),
                    leaves_ms=at + rules["maximum_hours"] * HOUR_MS,
                    expires_ms=at + rules["order_hours"] * HOUR_MS,
                    pattern_ms=coin.first + lows[-1] * 4 * HOUR_MS)


class PanicReclaim(HourPlay):
    """After a crash nothing is bought until a 4-hour close regains the high of the day before."""

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        rules, day = self.rules, at_day(coin, at - 1)
        if side != LONG or (hour + 1) % 4 or day < rules["high_days"]:
            return None
        hours, daily = coin.side(LONG, HOUR_BARS), coin.side(LONG, DAY_BARS)
        level, first = daily.high[day - 1], (day - rules["low_days"]) * 24
        if not (hours.close[hour] > level and hours.close[hour - 4] <= level):
            return None
        bottom = min(range(first, hour + 1), key=hours.low.__getitem__)
        low = hours.low[bottom]
        before = max(hours.high[max(0, bottom - rules["high_days"] * 24):bottom + 1])
        if low > before * (1 - rules["minimum_fall"]):
            return None
        return self.market_order(coin, side, at, low - coin.tick,
                                 [(hours.close[hour] + before) / 2, before],
                                 coin.first + bottom * HOUR_MS)


class TrendBox(seven.LongBox):
    """The 70-day box with the exits for trades that do not work, and optionally a prior trend."""

    def day_plan(self, coin: Coin, side: int, day: int) -> Plan | None:
        """The shortest box that ends today. Without other lengths there is one."""
        for days in self.rules.get("box_lengths", (self.rules["box_days"],)):
            plan = self.box_plan(coin, side, day, days) if day >= days else None
            if plan:
                return plan
        return None

    def box_plan(self, coin: Coin, side: int, day: int, days: int) -> Plan | None:
        before, daily, first = self.rules.get("trend_days"), coin.side(side, DAY_BARS), day - days
        high, low = max(daily.high[first:day]), min(daily.low[first:day])
        # The move before the box must be at least as large as the box, so the box gives back no
        # more than half of the whole move.
        if before and (first < before or low - min(daily.low[first - before:first]) < high - low):
            return None
        # A close just beyond the box does not count yet.
        if daily.close[day] < high + self.rules["breakout_atr"] * daily.atr[day]:
            return None
        plan = self.box(coin, side, day, days)
        return plan and replace(plan, pattern_ms=plan.at_ms)

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        super().manage(position, coin, at_ms)
        if at_ms % DAY_MS or at_ms == position.at_ms:
            return
        side, day = position.plan.side, at_day(coin, at_ms) - 1
        closes, entry = coin.side(side, DAY_BARS).close, side * position.entry
        entered, losing = at_day(coin, position.at_ms), self.rules["losing_days"]
        if day - entered + 1 >= losing and all(
                closes[i] < entry for i in range(day - losing + 1, day + 1)):
            position.marks["leave"] = "losing_days"
        elif at_ms // DAY_MS % 7 == SATURDAY and closes[day] < entry:
            position.marks["leave"] = "losing_week"


class ValueLadder(HourPlay):
    """Far below its average price, three equal limit orders wait with one stop below them all.

    The number of orders, the sizes and the loss at the stop are fixed before the first fill.
    """

    def ladder(self, coin: Coin, side: int, at: int, close: float, unit: float,
               targets: list[float], pattern_ms: int, scale: float = 1.0) -> Plan | None:
        rules = self.rules
        stop = close - rules["stop_atr"] * unit
        limits = [coin.toward_entry(close - step * unit) for step in rules["steps_atr"]]
        targets = [coin.toward_entry(target) for target in targets]
        if stop >= min(limits) or min(targets) <= max(limits) or side < 0 and stop >= 0 or (
                side > 0 and stop <= 0):
            return None
        parts = tuple(coin.part(side, 1 / len(limits), stop, target, limit)
                      for limit, target in zip(limits, targets, strict=True))
        plan = Plan(at, coin.name, side, parts, rank=coin.turnover(at_day(coin, at) - 1),
                    leaves_ms=at + rules["maximum_hours"] * HOUR_MS, limit=abs(limits[0]),
                    expires_ms=at + rules["order_hours"] * HOUR_MS, pattern_ms=pattern_ms,
                    risk_scale=scale)
        return plan if self.net_reward(plan.average_limit, parts) >= (
            rules["minimum_net_reward"]) else None

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        rules, hours = self.rules, coin.side(side, HOUR_BARS)
        window = rules["average_hours"]
        if hour < window + 14:
            return None

        def far(i: int) -> bool:
            return hours.close[i] < statistics.fmean(hours.close[i - window + 1:i + 1]) - (
                rules["distance_atr"] * hours.atr[i])
        if not far(hour):
            return None
        first = hour
        while first > window + 14 and far(first - 1):
            first -= 1
        close, average = hours.close[hour], statistics.fmean(hours.close[hour - window + 1:hour + 1])
        return self.ladder(coin, side, at, close, hours.atr[hour],
                           [(close + average) / 2, average, average], coin.first + first * HOUR_MS)


class RunFade(ValueLadder):
    """After three closes in a row in one direction, the same three orders wait against it."""

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        if at % DAY_MS:
            return None
        rules, daily, day = self.rules, coin.side(side, DAY_BARS), at_day(coin, at) - 1
        run = rules["run_days"]
        if day < max(run, 14) or daily.atr[day] is None or any(
                daily.close[i] >= daily.close[i - 1] for i in range(day - run + 1, day + 1)):
            return None
        close, began = daily.close[day], daily.close[day - run]
        if began - close < rules["minimum_run_atr"] * daily.atr[day]:
            return None
        return self.ladder(
            coin, side, at, close, daily.atr[day],
            [close + share * (began - close) for share in rules["targets_of_run"]],
            at, rules["risk_scale"])


class Grid(HourPlay):
    """In a range between confirmed turning points, buy each level and sell it one level higher.

    It starts near the middle, ends below the range and waits no longer once a trend begins.
    """

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        rules, last = self.rules, (hour + 1) // 4 - 1
        if side != LONG or (hour + 1) % 4 or last < rules["range_bars"]:
            return None
        bars, first = coin.side(LONG, FOUR_HOUR_BARS), last - rules["range_bars"]
        highs = [bars.high[i] for i in bars.highs if first <= i and i + 2 < last]
        lows = [bars.low[i] for i in bars.lows if first <= i and i + 2 < last]
        if not highs or not lows:
            return None
        high, low, close = max(highs), min(lows), bars.close[last]
        width = high - low
        if width <= 0 or abs((close - low) / width - 0.5) > rules["middle_band"]:
            return None
        # A coin that moves more gets fewer and wider steps.
        count = min(rules["most_steps"], int(width / (rules["step_atr"] * bars.atr[last])))
        if count < rules["fewest_steps"] or width / count < rules["step_costs"] * self.cost * close:
            return None
        step, began = width / count, coin.first + first * 4 * HOUR_MS
        stop = low - step / 2 - coin.tick
        if stop <= 0:
            return None
        if rules.get("once"):
            return self.market_order(coin, side, at, stop, [high], began)
        levels = [coin.toward_entry(low + k * step) for k in range(count)]
        levels = [level for level in levels if level < close - step / 4][::-1]
        parts = tuple(coin.part(side, 1 / len(levels), stop, coin.toward_entry(level + step), level)
                      for level in levels)
        ends = at + rules["maximum_hours"] * HOUR_MS
        return Plan(at, coin.name, side, parts, rank=coin.turnover(at_day(coin, at) - 1),
                    limit=levels[0], leaves_ms=ends, expires_ms=ends, pattern_ms=at, repeat=True)

    def keeps_waiting(self, plan: Plan, coin: Coin, at_ms: int) -> bool:
        return (coin.situation(at_ms) or "").startswith("MIXED")

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        if (coin.situation(at_ms) or "").startswith("DOWN"):
            position.marks["leave"] = "trend_ended"


class TrendHold(HourPlay):
    """Hold a coin while its 4-hour averages rise, and sell some of it on the way up."""

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        if side != LONG or (hour + 1) % 4 or not self.rising(coin, at):
            return None
        atr = coin.side(LONG, DAY_BARS).atr[at_day(coin, at) - 1]
        if not atr:
            return None
        began = at
        while self.rising(coin, began - 4 * HOUR_MS):
            began -= 4 * HOUR_MS
        entry = coin.side(LONG, 1).open[coin.index(at)]
        risk = self.rules["stop_atr"] * atr
        return self.market_order(coin, side, at, entry - risk,
                                 [entry + times * risk for times in self.rules["targets_r"]], began)

    @staticmethod
    def rising(coin: Coin, at_ms: int) -> bool:
        return (coin.situation(at_ms) or "").startswith("UP")

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        if self.rules.get("leave_when_down", True) and (
                coin.situation(at_ms) or "").startswith("DOWN"):
            position.marks["leave"] = "trend_ended"


class PumpFade(HourPlay):
    """A coin that soared is sold short only after it closed below the low of the day before."""

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        rules, day = self.rules, at_day(coin, at - 1)
        if side != SHORT or (hour + 1) % 4 or day < max(rules["pump_days"] + 1, 7):
            return None
        hours, daily = coin.side(LONG, HOUR_BARS), coin.side(LONG, DAY_BARS)
        level = daily.low[day - 1]
        if not (hours.close[hour] < level <= hours.close[hour - 4]):
            return None
        base, first = daily.close[day - rules["pump_days"] - 1], (day - rules["pump_days"]) * 24
        top = max(range(first, hour + 1), key=hours.high.__getitem__)
        peak = hours.high[top]
        if peak < base * (1 + rules["minimum_rise"]) or not self.traded_enough(coin, at):
            return None
        return self.market_order(coin, side, at, -peak - coin.tick, [
            -(peak - share * (peak - base)) for share in rules["targets_of_rise"]],
            coin.first + top * HOUR_MS)

    def traded_enough(self, coin: Coin, at: int) -> bool:
        """Small coins are left alone, because a squeeze in them has no ceiling."""
        def week(item: Coin) -> float:
            day = at_day(item, at)
            return sum(item.turnover(i) for i in range(max(0, day - 7), day))
        own = week(coin)
        return sum(week(item) > own for item in self.market.values()) < self.rules["largest_coins"]


class StrongCoin(HourPlay):
    """When most coins rise with Bitcoin, buy a new high of one of the strongest coins."""

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        rules, day = self.rules, at_day(coin, at) - 1
        bitcoin = self.market.get("BTC")
        if side != LONG or at % DAY_MS or bitcoin is None or day < rules["strength_days"]:
            return None
        daily = coin.side(LONG, DAY_BARS)
        if daily.close[day] <= max(daily.high[day - rules["high_days"]:day]) or (
                not TrendHold.rising(bitcoin, at)):
            return None
        known = [item.situation(at) for item in self.market.values() if at <= item.end]
        known = [name for name in known if name]
        if sum(name.startswith("UP") for name in known) < rules["rising_share"] * len(known):
            return None
        own = self.strength(coin, at)
        ahead = [other for item in self.market.values()
                 if (other := self.strength(item, at)) is not None and other > own]
        if len(ahead) >= rules["strongest"]:
            return None
        entry = coin.side(LONG, 1).open[coin.index(at)]
        risk = rules["stop_atr"] * daily.atr[day]
        plan = self.market_order(coin, side, at, entry - risk,
                                 [entry + times * risk for times in rules["targets_r"]], at)
        return plan and replace(plan, rank=own)

    def strength(self, coin: Coin, at: int) -> float | None:
        day, days = at_day(coin, at) - 1, self.rules["strength_days"]
        if at > coin.end or day < days:
            return None
        closes = coin.side(LONG, DAY_BARS).close
        return closes[day] / closes[day - days] - 1

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        """The stop follows the lowest price of the last days."""
        if at_ms % DAY_MS or at_ms == position.at_ms:
            return
        day = at_day(coin, at_ms)
        low = min(coin.side(LONG, DAY_BARS).low[day - self.rules["trail_days"]:day])
        for part in range(len(position.stops)):
            tighten(position, part, low - coin.tick)


class Playbook(Analyst):
    """Several methods with a fixed order of preference and the situations of each."""

    def __init__(self, rules: Mapping[str, Any], cost: float) -> None:
        super().__init__(rules, cost)
        self.plays = [seven.KINDS[play["kind"]](play["rules"], cost) for play in rules["plays"]]
        self.renews = any(play.renews for play in self.plays)

    def see(self, market: Mapping[str, Coin], facts: Mapping[str, Any] | None = None) -> None:
        super().see(market, facts)
        for play in self.plays:
            play.see(market, facts)

    @staticmethod
    def allowed(play: Mapping[str, Any], situation: str | None) -> tuple[int, ...]:
        """The directions of one method now. Without a list it does not depend on the situation."""
        if "sides" not in play:
            return WAYS["BOTH"]
        if situation is None:
            return ()
        sides = play["sides"]
        return WAYS.get(sides.get(situation, sides.get(situation.split("_")[0])), ())

    def plans(self, coin: Coin, start_ms: int) -> Iterable[Plan]:
        for order, (about, play) in enumerate(zip(self.rules["plays"], self.plays, strict=True)):
            if coin.name not in about.get("coins", (coin.name,)):
                continue
            for plan in play.plans(coin, start_ms):
                situation = coin.situation(plan.at_ms)
                if plan.side in self.allowed(about, situation):
                    yield replace(plan, order=order, play=about["name"], situation=situation)

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        self.plays[position.plan.order].manage(position, coin, at_ms)

    def keeps_waiting(self, plan: Plan, coin: Coin, at_ms: int) -> bool:
        return self.plays[plan.order].keeps_waiting(plan, coin, at_ms)


class SecondLow(HourPlay):
    """After a fall, buy only when a second daily low held near the first one."""

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        if side != LONG or at % DAY_MS:
            return None
        rules, daily, day = self.rules, coin.side(LONG, DAY_BARS), at_day(coin, at) - 1
        # The second low is confirmed today, by two closed days after it.
        second = day - 2
        if not daily.is_low(second):
            return None
        firsts = [i for i in daily.lows
                  if rules["fewest_days"] <= second - i <= rules["most_days"]]
        if not firsts:
            return None
        first = min(firsts, key=daily.low.__getitem__)
        floor, began = daily.low[first], first - rules["high_days"]
        if began < 0 or abs(daily.low[second] / floor - 1) > rules["distance"]:
            return None
        before = max(daily.high[began:first + 1])
        between = max(daily.high[first:second + 1])
        if floor > before * (1 - rules["minimum_fall"]) or (
                floor > min(daily.low[began:first + 1])):
            return None
        return self.market_order(
            coin, side, at, min(daily.low[first:day + 1]) - coin.tick,
            [between, max(between, (between + before) / 2)], coin.first + first * DAY_MS)


class RatioLadder(HourPlay):
    """Buy a cheap coin near the bottom of its long range and sell it at fixed shares of it.

    The first purchase is made below the lowest line. With ``after_touch`` the price must first
    reach the second line and come back. The two are separate methods.
    """

    def levels(self, coin: Coin, day: int) -> tuple[float, float] | None:
        """The low after the highest price of the range, and that highest price."""
        daily, first = coin.side(LONG, DAY_BARS), day + 1 - self.rules["range_days"]
        if first < 0:
            return None
        top = max(range(first, day + 1), key=daily.high.__getitem__)
        if top == day:
            return None
        low = min(daily.low[top + 1:day + 1])
        return (low, daily.high[top]) if 0 < low < daily.high[top] else None

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        rules, day = self.rules, at_day(coin, at) - 1
        if side != LONG or at % DAY_MS or coin.name in rules["leave_out"]:
            return None
        found = self.levels(coin, day)
        if found is None:
            return None
        (low, high), daily = found, coin.side(LONG, DAY_BARS)
        width, close = high - low, daily.close[day]
        # A range that is small beside the daily noise, or a dear coin, is another game.
        if close >= rules["highest_price"] or high < low * rules["minimum_range_ratio"]:
            return None
        line = [low + share * width for share in rules["lines"]]
        bottom = max(i for i in range(day + 1 - rules["range_days"], day + 1) if daily.low[i] == low)
        if close >= line[0] or day - bottom < rules["days_after_low"]:
            return None
        touched = any(daily.high[i] >= line[1] for i in range(bottom, day + 1))
        if touched != rules["after_touch"]:
            return None
        stop = low + rules["stop_share"] * (line[0] - low) - coin.tick
        plan = self.market_order(coin, side, at, stop, line[3:6], coin.first + bottom * DAY_MS)
        return plan and replace(plan, risk_scale=rules["risk_scale"])

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        """Leave after two closes in a row that each lost a line which the price had reached."""
        if at_ms % DAY_MS or at_ms == position.at_ms:
            return
        day, entered = at_day(coin, at_ms) - 1, at_day(coin, position.at_ms)
        found = self.levels(coin, entered - 1)
        if day - entered < 2 or found is None:
            return
        daily, (low, high) = coin.side(LONG, DAY_BARS), found
        lines = [low + share * (high - low) for share in self.rules["lines"]]

        def place(i: int) -> int:
            return sum(daily.close[i] >= line for line in lines)
        if place(day) < place(day - 1) < place(day - 2):
            position.marks["leave"] = "lost_two_lines"


class SecondBreak(HourPlay):
    """After a fall, the first close above a line is ignored and the second one is bought."""

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        rules, daily, day = self.rules, coin.side(LONG, DAY_BARS), at_day(coin, at) - 1
        first = day + 1 - rules["range_days"]
        if side != LONG or at % DAY_MS or first < 0:
            return None
        bottom = min(range(first, day + 1), key=daily.low.__getitem__)
        highs = [i for i in daily.highs if first <= i < bottom]
        # The last steep part of the fall starts at the turning point before the low.
        tall = [i for i in highs if daily.high[i] >= daily.low[bottom] * (1 + rules["minimum_fall"])]
        if not tall:
            return None
        low, high = daily.low[bottom], daily.high[tall[-1]]
        line, stop = (low + rules[name] * (high - low) for name in ("break_line", "stop_line"))
        breaks = [i for i in range(bottom + 1, day + 1)
                  if daily.close[i] > line >= daily.close[i - 1]]
        if len(breaks) != 2 or breaks[1] != day:
            return None
        return self.market_order(
            coin, side, at, stop - coin.tick,
            [low + share * (high - low) for share in rules["targets"]], coin.first + bottom * DAY_MS)


class SplitShort(HourPlay):
    """After a bounce, a new close below the earlier low is sold short and bought back in parts."""

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        rules, daily, day = self.rules, coin.side(LONG, DAY_BARS), at_day(coin, at) - 1
        if side != SHORT or at % DAY_MS or day < 1:
            return None
        lows = [i for i in daily.lows if day - rules["most_days"] <= i < day - 2]
        if not lows:
            return None
        neck, bounce = lows[-1], [i for i in daily.highs if lows[-1] < i < day - 1]
        if not bounce:
            return None
        level, top = daily.low[neck], max(daily.high[i] for i in bounce)
        if not daily.close[day] < level <= daily.close[day - 1] or (
                top - level < rules["bounce_atr"] * daily.atr[day]):
            return None
        # The height of the bounce is measured down from the line, and most leaves before its end.
        height, whole = top - level, level - (top - level)
        near = level - rules["near"] * height
        if whole <= 0:
            return None
        entry = coin.side(LONG, 1).open[coin.index(at)]
        stop = top + coin.tick
        parts = (coin.part(SHORT, rules["near_share"], -stop, coin.toward_entry(-near)),
                 coin.part(SHORT, 1 - rules["near_share"], -stop, coin.toward_entry(-whole)))
        if not near < entry < stop or self.too_far(entry, stop):
            return None
        reward = self.net_reward(entry, parts)
        if reward < rules["minimum_net_reward"]:
            return None
        return Plan(at, coin.name, SHORT, parts, rank=reward, pattern_ms=coin.first + neck * DAY_MS,
                    leaves_ms=at + rules["maximum_hours"] * HOUR_MS)

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        """A close back above the line proves the break wrong."""
        if at_ms % DAY_MS or at_ms == position.at_ms:
            return
        day = at_day(coin, at_ms) - 1
        level = coin.side(LONG, DAY_BARS).low[at_day(coin, position.plan.pattern_ms)]
        if coin.side(LONG, DAY_BARS).close[day] > level:
            position.marks["leave"] = "break_failed"


class LiquidityPlaybook(Playbook):
    """Dollar liquidity decides whether anything may be bought, and sells everything when it falls.

    Each method names the states that allow it. Missing or old numbers allow no purchase and
    sell nothing.
    """

    def liquidity(self, at_ms: int) -> str | None:
        source = self.facts.get("liquidity")
        return source.state(at_ms, **self.rules["liquidity"]) if source else None

    def plans(self, coin: Coin, start_ms: int) -> Iterable[Plan]:
        for plan in super().plans(coin, start_ms):
            if self.liquidity(plan.at_ms) in self.rules["plays"][plan.order]["liquidity"]:
                yield plan

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        if self.liquidity(at_ms) == "FALLING":
            position.marks["leave"] = "liquidity_fell"
        else:
            super().manage(position, coin, at_ms)


seven.KINDS.update({
    "PLAYBOOK": Playbook, "TREND_PULLBACK": TrendPullback, "CLEAN_RECLAIM": CleanReclaim,
    "DEEP_PULLBACK": DeepPullback, "PANIC_RECLAIM": PanicReclaim, "TREND_BOX": TrendBox,
    "VALUE_LADDER": ValueLadder, "RUN_FADE": RunFade, "GRID": Grid,
    "TREND_HOLD": TrendHold, "PUMP_FADE": PumpFade, "STRONG_COIN": StrongCoin,
    "SECOND_LOW": SecondLow, "RATIO_LADDER": RatioLadder, "SECOND_BREAK": SecondBreak,
    "SPLIT_SHORT": SplitShort, "LIQUIDITY_PLAYBOOK": LiquidityPlaybook})
