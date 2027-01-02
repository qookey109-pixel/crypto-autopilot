"""The eighth analyst, named top. It hears the seven others, chooses, and has ideas of its own.

It knows what the seven ranked accounts had done before a moment and nothing later. A plan of an
analyst is taken when another independent analyst agrees with its direction, or when that method
has earned money so far. Its own two ideas open trades that no analyst asked for. Every trade
names where it came from, so the results of hearing and of its own ideas stay apart. The numbers
are assumptions of this project, and none was tried on past prices. Research only.
"""
from __future__ import annotations

import statistics
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from crypto_autopilot.research import analyst_seven_v0_1 as seven
from crypto_autopilot.research.analyst_seven_plays_v0_1 import HourPlay
from crypto_autopilot.research.analyst_seven_v0_1 import (
    DAY_BARS, DAY_MS, FOUR_HOUR_BARS, HOUR_BARS, LONG, SHORT, STEP_MS,
    Analyst, Coin, Plan, Position, at_day,
)

HEARD, OWN = "聽七位", "自己想的"
STOPS = ("stop", "stop_gap", "liquidation")


@dataclass
class Voice:
    """One analyst: its rules, the plans that it had, and the trades of its account."""

    name: str
    analyst: Analyst
    plans: Sequence[Plan]
    trades: Sequence[Mapping[str, Any]]
    by_coin: dict[str, list[Plan]] = field(init=False)

    def __post_init__(self) -> None:
        self.by_coin, self._ended = defaultdict(list), defaultdict(list)
        for plan in self.plans:
            self.by_coin[plan.coin].append(plan)
        changes: dict[int, list[tuple[str, int, int]]] = defaultdict(list)
        for trade in self.trades:
            side = LONG if trade["side"] == "LONG" else SHORT
            left = trade.get("exitedAtMs")
            # A fill is known after its candle. A trade that ended inside that candle was never seen.
            known = trade["enteredAtMs"] + STEP_MS
            if left is None or left > known:
                changes[known].append((trade["coin"], side, 1))
                if left is not None:
                    changes[left].append((trade["coin"], side, -1))
            if left is not None:
                self._ended[trade.get("play")].append((left, trade["r"]))
        count: Counter[tuple[str, int]] = Counter()
        self._times, self._held = [0], [{}]
        for at in sorted(changes):
            for coin, side, step in changes[at]:
                count[coin, side] += step
            self._times.append(at)
            self._held.append({coin: side for (coin, side), number in count.items() if number})

    def holds(self, at_ms: int) -> dict[str, int]:
        """The coins and directions held at this time."""
        return self._held[bisect_right(self._times, at_ms) - 1]

    def record(self, play: str, at_ms: int) -> list[float]:
        """What one method earned in the trades that had ended, in units of risk."""
        return [r for left, r in self._ended.get(play, ()) if left <= at_ms]


def groups(held: Sequence[Mapping[str, int]], shared: float) -> list[set[int]]:
    """Analysts that hold mostly the same positions count as one voice."""
    output: list[set[int]] = []
    for i, mine in enumerate(held):
        if not mine:
            continue
        near = [group for group in output if any(
            len(mine.items() & held[j].items()) >= shared * min(len(mine), len(held[j]))
            for j in group)]
        output = [group for group in output if group not in near] + [{i}.union(*near)]
    return output


class Majority(HourPlay):
    """When most independent analysts lean to one side, take that side in Bitcoin itself."""

    voices: Sequence[Voice] = ()

    def lean(self, at_ms: int) -> int:
        """Independent voices for rising prices minus those for falling ones."""
        held = [voice.holds(at_ms) for voice in self.voices]
        sides = [sum(sum(held[i].values()) for i in group)
                 for group in groups(held, self.rules["shared_positions"])]
        return sum((side > 0) - (side < 0) for side in sides)

    def hour_plan(self, coin: Coin, side: int, hour: int, at: int) -> Plan | None:
        if at % DAY_MS or coin.name != "BTC" or side * self.lean(at) < self.rules["voices"]:
            return None
        atr = coin.side(side, DAY_BARS).atr[at_day(coin, at) - 1]
        if not atr:
            return None
        entry = coin.side(side, 1).open[coin.index(at)]
        risk = self.rules["stop_atr"] * atr
        return self.market_order(coin, side, at, entry - risk, [
            entry + times * risk for times in self.rules["targets_r"]], at)

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        if not at_ms % DAY_MS and position.plan.side * self.lean(at_ms) < 1:
            position.marks["leave"] = "voices_gone"


class WashedOut(HourPlay):
    """An analyst was stopped out, and soon after the price proves that its direction was right."""

    voices: Sequence[Voice] = ()

    def plans(self, coin: Coin, start_ms: int) -> Iterable[Plan]:
        rules, found = self.rules, {}
        for voice in self.voices:
            for trade in voice.trades:
                if trade["coin"] != coin.name or trade.get("exitReason") not in STOPS or (
                        abs(trade["exitPrice"] / trade["entryPrice"] - 1) < rules["least_loss"]):
                    continue
                side = LONG if trade["side"] == "LONG" else SHORT
                plan = self.back(coin, side, trade["entryPrice"], trade["exitedAtMs"])
                if plan and plan.at_ms >= start_ms:
                    found.setdefault((plan.at_ms, side), plan)
        return [found[key] for key in sorted(found)]

    def back(self, coin: Coin, side: int, price: float, left_ms: int) -> Plan | None:
        """The first 4-hour close beyond the entry that was lost, within a few days."""
        bars, size = coin.side(side, FOUR_HOUR_BARS), FOUR_HOUR_BARS * STEP_MS
        first = -((coin.first - left_ms) // size)  # the first bar that opens after the exit
        for i in range(max(first, 0), min(first + self.rules["days"] * 6, len(bars.close))):
            if bars.close[i] <= side * price:
                continue
            at = coin.first + (i + 1) * size
            if at >= coin.end:
                return None
            low = min(coin.side(side, 1).low[max(0, coin.index(left_ms) - HOUR_BARS):coin.index(at)])
            entry = coin.side(side, 1).open[coin.index(at)]
            stop = low - coin.tick
            return self.market_order(coin, side, at, stop, [
                entry + times * (entry - stop) for times in self.rules["targets_r"]], left_ms)
        return None


class Top(Analyst):
    """Hear the seven, take the best plans, and add two ideas of its own."""

    def __init__(self, rules: Mapping[str, Any], cost: float) -> None:
        super().__init__(rules, cost)
        self.own = [{"MAJORITY": Majority, "WASHED_OUT": WashedOut}[play["kind"]](play["rules"], cost)
                    for play in rules["own"]]
        self.voices: Sequence[Voice] = ()
        self.source: dict[tuple[int, str, int, str], tuple[Analyst, Plan]] = {}

    def see(self, market: Mapping[str, Coin], facts: Mapping[str, Any] | None = None) -> None:
        super().see(market, facts)
        self.voices = self.facts.get("voices", ())
        if len(self.voices) != self.rules["voices"]:
            raise ValueError("top needs all seven analysts")
        self.renews = any(voice.analyst.renews for voice in self.voices)
        for play in self.own:
            play.see(market, facts)
            play.voices = self.voices

    def score(self, number: int, plan: Plan) -> float | None:
        """How good a plan looks now, or None when top leaves it alone.

        The average result of the method so far is pulled towards zero while it has few trades.
        """
        rules, voice = self.rules["hear"], self.voices[number]
        held = [voice.holds(plan.at_ms) for voice in self.voices]
        if any(held[i].get(plan.coin, 0) == -plan.side for i in range(len(held)) if i != number):
            return None  # Somebody holds the opposite position.
        # An analyst that mostly repeats this one is no second opinion, and neither are two alike.
        agree = sum(any(held[i].get(plan.coin, held[i].get("BTC", 0)) == plan.side for i in group)
                    for group in groups(held, rules["shared_positions"]) if number not in group)
        record = voice.record(plan.play, plan.at_ms)
        average = sum(record) / (len(record) + rules["doubt"])
        if len(record) >= rules["minimum_record"]:
            return average + agree * 0.001 if average > 0 else None
        return average + agree * 0.001 if agree else None

    def plans(self, coin: Coin, start_ms: int) -> Iterable[Plan]:
        for number, voice in enumerate(self.voices):
            for plan in voice.by_coin.get(coin.name, ()):
                score = self.score(number, plan) if plan.at_ms >= start_ms else None
                if score is not None:
                    yield self.remember(voice.analyst, plan, replace(
                        plan, order=0, rank=score, play=f"{HEARD}：{voice.name}，{plan.play}"))
        for order, (about, play) in enumerate(zip(self.rules["own"], self.own, strict=True), 1):
            for plan in play.plans(coin, start_ms):
                yield self.remember(play, plan, replace(
                    plan, order=order, play=f"{OWN}：{about['name']}",
                    situation=coin.situation(plan.at_ms)))

    def remember(self, analyst: Analyst, plan: Plan, mine: Plan) -> Plan:
        self.source[mine.at_ms, mine.coin, mine.side, mine.play] = analyst, plan
        return mine

    def origin(self, plan: Plan) -> tuple[Analyst, Plan]:
        return self.source[plan.at_ms, plan.coin, plan.side, plan.play]

    def manage(self, position: Position, coin: Coin, at_ms: int) -> None:
        """A trade keeps the exits of the method that it came from."""
        mine = position.plan
        analyst, position.plan = self.origin(mine)
        try:
            analyst.manage(position, coin, at_ms)
        finally:
            position.plan = mine

    def keeps_waiting(self, plan: Plan, coin: Coin, at_ms: int) -> bool:
        analyst, original = self.origin(plan)
        return analyst.keeps_waiting(original, coin, at_ms)


def parts(row: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The results of hearing and of the own ideas apart. Both share one account."""
    output = []
    for name in (HEARD, OWN):
        trades = [t for t in (*row["closed"], *row["open"]) if t["play"].startswith(name)]
        closed = [t["r"] for t in trades if "exitedAtMs" in t]
        output.append({"name": name, "tradeCount": len(trades), "closedCount": len(closed),
                       "netPnlUsd": round(sum(t["netPnlUsd"] for t in trades), 2),
                       "averageR": round(statistics.fmean(closed), 3) if closed else None})
    return output


seven.KINDS["TOP"] = Top
