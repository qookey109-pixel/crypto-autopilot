"""Analysts with several methods, one for each kind of market. Paper only, research only.

A playbook is an ordered list of methods. The situation of the coin at the last closed 4-hour bar
decides which methods may act and in which direction. When several fit, the first of the list
comes first, and a coin never has more than one order or position at a time. Where no method fits,
the analyst does nothing. The numbers are assumptions of this project, not parameters that a
trader published, and none was tried on past prices.
"""
from __future__ import annotations

import statistics
from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Any

from crypto_autopilot.research import analyst_seven_v0_1 as seven
from crypto_autopilot.research.analyst_seven_v0_1 import (
    DAY_BARS, DAY_MS, FOUR_HOUR_BARS, HOUR_BARS, HOUR_MS, LONG, SHORT,
    Analyst, Coin, Part, Plan, Position, at_day, tighten,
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

    def market_order(self, coin: Coin, side: int, at: int, stop: float,
                     targets: Iterable[float], pattern_ms: int) -> Plan | None:
        """Buy at the next open when the targets still pay for the stop."""
        entry = coin.side(side, 1).open[coin.index(at)]
        targets = [coin.toward_entry(target) for target in targets]
        if stop >= entry or min(targets) <= entry:
            return None
        parts = tuple(Part(1 / len(targets), abs(stop), abs(target)) for target in targets)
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
        parts = (Part(1.0, abs(stop), abs(coin.toward_entry(high))),)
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
        before = self.rules.get("trend_days")
        if before:
            daily, first = coin.side(side, DAY_BARS), day - self.rules["box_days"]
            if first < before:
                return None
            high, low = max(daily.high[first:day]), min(daily.low[first:day])
            # The move into the box must be at least as large as the box.
            if low - min(daily.low[first - before:first]) < high - low:
                return None
        plan = super().day_plan(coin, side, day)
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
        parts = tuple(Part(1 / len(limits), abs(stop), abs(target), abs(limit))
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


class Playbook(Analyst):
    """Several methods with a fixed order of preference and the situations of each."""

    def __init__(self, rules: Mapping[str, Any], cost: float) -> None:
        super().__init__(rules, cost)
        self.plays = [seven.KINDS[play["kind"]](play["rules"], cost) for play in rules["plays"]]

    def see(self, market: Mapping[str, Coin]) -> None:
        super().see(market)
        for play in self.plays:
            play.see(market)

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
            for plan in play.plans(coin, start_ms):
                situation = coin.situation(plan.at_ms)
                if plan.side in self.allowed(about, situation):
                    yield replace(plan, order=order, play=about["name"], situation=situation)

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        self.plays[position.plan.order].manage(position, coin, at_ms)


seven.KINDS.update({
    "PLAYBOOK": Playbook, "TREND_PULLBACK": TrendPullback, "CLEAN_RECLAIM": CleanReclaim,
    "DEEP_PULLBACK": DeepPullback, "PANIC_RECLAIM": PanicReclaim, "TREND_BOX": TrendBox,
    "VALUE_LADDER": ValueLadder, "RUN_FADE": RunFade})
