"""Replay the methods of the seven analysts on Binance history. Research only.

It answers in which market situation a method earned or lost money, and whether the past holds
enough trades to say so. The rules are those of `analyst_seven_v0_1` and its plays, called and
never copied. Nothing is chosen, stopped or promoted from the result, and the live virtual
accounts do not read it. A method that lost in the past may still earn money now, so the recent
years are always shown beside the earlier ones.

Two questions need two calculations. Each method alone, one coin at a time, shows what it is
worth in each situation. Each analyst with all methods in one account shows what is left when they
compete for the same money.
"""
from __future__ import annotations

import math
import random
import re
import statistics
from array import array
from collections import OrderedDict, defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.models import Candle
from crypto_autopilot.research import analyst_seven_plays_v0_1  # noqa: F401 - adds its methods
from crypto_autopilot.research import analyst_seven_v0_1 as seven
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research.research_traders_v0_1 import RunningSeries
from crypto_autopilot.research.strategy_fit_v0_1 import SITUATIONS
from crypto_autopilot.research.trend_family_evaluation_v0_1 import SymbolSeries, utc_ms

STEP_MS, DAY_MS, HOUR_MS = seven.STEP_MS, seven.DAY_MS, seven.HOUR_MS
# 2025-08 to 2026-07 is kept for the last exam. No config can move this line.
CLOSED_FROM_MS = utc_ms("2025-08-01T00:00:00Z")
COLUMNS = 5  # open, high, low, close, volume
# Any order size is possible. Today's steps do not fit the prices of earlier years.
# Binance trades some cheap coins by the thousand, as in 1000PEPE.
THOUSANDS = re.compile(r"^10+(?=[A-Z])")
FREE_SIZES = (1e-8, 0.0, math.inf, 0.0)

EARNED, LOST, UNCLEAR, TOO_FEW = "EARNED", "LOST", "UNCLEAR", "TOO_FEW"
BETTER, WORSE, SAME = "BETTER_RECENTLY", "WORSE_RECENTLY", "NO_CLEAR_CHANGE"


class HistoryCheckError(ValueError):
    pass


def price_step(prices: Iterable[float]) -> float:
    """The smallest decimal place that the prices of a coin use."""
    digits = max((-Decimal(repr(price)).as_tuple().exponent
                  for price in prices if price != int(price)), default=0)
    return 10.0 ** -digits


@dataclass(frozen=True)
class Piece:
    """One unbroken stretch of one coin. The name has no USDT, as in the rules."""

    name: str
    first_ms: int
    bars: array[float]
    funding: tuple[FundingPoint, ...]
    tick: float
    # The months in which it may be traded, with the usual daily turnover before each of them.
    turnover: Mapping[int, float]

    @property
    def end_ms(self) -> int:
        return self.first_ms + len(self.bars) // COLUMNS * STEP_MS

    def price(self, at_ms: int) -> float:
        """The open at this time, or the last close when nothing follows."""
        i = (at_ms - self.first_ms) // STEP_MS * COLUMNS
        return self.bars[i] if i < len(self.bars) else self.bars[-2]

    def coin(self, start_ms: int = 0, end_ms: int = CLOSED_FROM_MS) -> seven.Coin:
        """The coin as the rules read it. Nothing at or after ``end_ms`` exists in it."""
        start, end = max(self.first_ms, start_ms // DAY_MS * DAY_MS), min(self.end_ms, end_ms)
        first = (start - self.first_ms) // STEP_MS * COLUMNS
        last = (end - self.first_ms) // STEP_MS * COLUMNS
        bars = self.bars[first:last]
        candles = tuple(Candle(start + i * STEP_MS, *row)
                        for i, row in enumerate(zip(*[iter(bars)] * COLUMNS, strict=True)))
        funding = tuple(p for p in self.funding if start <= p.time_ms < end)
        return seven.Coin(self.name, RunningSeries(self.name, candles, funding, STEP_MS),
                          self.tick, end)


def piece_of(series: SymbolSeries, eligibility: Mapping[str, Any]) -> Piece:
    """Keep the 15-minute candles of a coin, and its turnover at the start of eligible months."""
    candles, days = series.candles, int(eligibility["volume_median_days"])
    first = candles[0].time_ms
    if candles[-1].time_ms >= CLOSED_FROM_MS:
        raise HistoryCheckError("the closed year may not be read")
    bars = array("d")
    for candle in candles:
        bars.extend(candle.quarters)
    daily = [sum(c.close * c.volume for c in candles[i:i + panel.DAY_BARS])
             for i in range(0, len(candles), panel.DAY_BARS)]
    turnover = {month: statistics.median(daily[(month - first) // DAY_MS - days:
                                               (month - first) // DAY_MS])
                for month in panel.eligible_months(series, eligibility)}
    return Piece(THOUSANDS.sub("", series.symbol.removesuffix("USDT")), first, bars, series.funding,
                 price_step(v for c in candles for v in (c.high, c.low, c.close)), turnover)


def next_month(month: int) -> int:
    return panel.month_start(month + 32 * DAY_MS)


def months_between(start_ms: int, end_ms: int) -> list[int]:
    output = [start_ms]
    while next_month(output[-1]) < end_ms:
        output.append(next_month(output[-1]))
    return output


def universe(pieces: Sequence[Piece], month: int, size: int) -> list[int]:
    """The coins with the largest turnover in the days before this month, gone ones included."""
    able = [i for i, piece in enumerate(pieces) if month in piece.turnover]
    return sorted(able, key=lambda i: (-pieces[i].turnover[month], pieces[i].name))[:size]


# Methods


def playbook(entry: Mapping[str, Any]) -> dict[str, Any]:
    """An analyst with one method becomes a list of one, so its trades name their situation."""
    if "plays" in entry["rules"]:
        return dict(entry)
    rules = entry["rules"]
    play = {"name": entry["name"], "kind": entry["kind"], "rules": rules}
    return {**entry, "kind": "PLAYBOOK", "rules": {
        **({"coins": rules["coins"]} if "coins" in rules else {}), "plays": [play]}}


def methods(entry: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every method of an analyst with the fingerprint that decides whether it is a new try."""
    rules = playbook(entry)["rules"]
    return [{"analystId": entry["id"], "inspiredBy": entry["inspired_by"], "order": order,
             "name": play["name"], "ruleId": sha256_json([
                 play["kind"], play["rules"], play.get("sides"),
                 sorted(play.get("coins", rules.get("coins", ()))),
                 # What a method needs to know from outside the market is part of its rule.
                 *([play["liquidity"], rules["liquidity"]] if "liquidity" in play else ())])[:16]}
            for order, play in enumerate(rules["plays"])]


def single_methods(entries: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Every different rule once, as an analyst of its own. Accounts that share it are named.

    It has the common sizes, because the sizes of an account do not change what a method earns
    for each unit of risk.
    """
    found: dict[str, dict[str, Any]] = {}
    for entry in entries:
        book = playbook(entry)
        for method in methods(entry):
            single = found.setdefault(method["ruleId"], {
                "id": method["ruleId"], "name": method["name"], "kind": book["kind"],
                "inspired_by": entry["inspired_by"], "accounts": [],
                "rules": {**book["rules"], "plays": [book["rules"]["plays"][method["order"]]]}})
            single["accounts"].append(entry["id"])
    return found


def month_plans(
    entries: Sequence[Mapping[str, Any]], pieces: Sequence[Piece], month: int, *,
    cost: float, lookback_days: int, coins: int, facts: Mapping[str, Any] | None = None,
) -> dict[str, list[tuple[int, seven.Plan]]]:
    """All orders that the rules want in one month, before any account decides.

    The rules see only the coins of that month and no candle after it.
    """
    end, market = min(next_month(month), CLOSED_FROM_MS), {}
    for index in universe(pieces, month, coins):
        coin = pieces[index].coin(month - lookback_days * DAY_MS, end)
        if coin.name in market:
            raise HistoryCheckError(f"two coins are called {coin.name}")
        market[coin.name] = index, coin
    output = {}
    for entry in map(playbook, entries):
        chosen = entry["rules"].get("coins", market)
        seen = {name: coin for name, (_, coin) in market.items() if name in chosen}
        analyst = seven.KINDS[entry["kind"]](entry["rules"], cost)
        analyst.see(seen, facts)
        output[entry["id"]] = [
            (market[name][0], plan) for name, coin in seen.items()
            for plan in analyst.plans(coin, month) if month <= plan.at_ms < coin.end]
    return output


# Accounts


class Lanes(Mapping[str, seven.Coin]):
    """The coins of an account. Each name points at the stretch in which it trades now."""

    def __init__(self, load: Callable[[int, int], seven.Coin], keep: int) -> None:
        self.load, self.keep = load, keep
        self.now: dict[str, tuple[int, int]] = {}
        self._loaded: OrderedDict[tuple[int, int], seven.Coin] = OrderedDict()

    def __getitem__(self, name: str) -> seven.Coin:
        key = self.now[name]
        if key not in self._loaded:
            self._loaded[key] = self.load(*key)
            if len(self._loaded) > self.keep:
                self._loaded.popitem(last=False)
        self._loaded.move_to_end(key)
        return self._loaded[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self.now)

    def __len__(self) -> int:
        return len(self.now)


class HistoryAccount(seven.Account):
    """The same account. It also closes what an exchange stopped trading."""

    def add(self, order: seven.Order, part: int, size: float, at_ms: int) -> None:
        """Remember what the whole plan could lose. A small win of one share and a loss of all
        shares would otherwise count the same in an average."""
        super().add(order, part, size, at_ms)
        self.held[self.key(order.plan)].marks["whole_risk"] = sum(
            size * self.analyst.unit_risk(share.limit, [share]) / share.share
            for size, share in zip(order.sizes, order.plan.parts, strict=True))

    def row(self, position: seven.Position) -> dict[str, Any]:
        return {**super().row(position), "order": position.plan.order,
                "riskUsd": position.marks.get("whole_risk", position.risk_usd)}

    def leave_gone(self, at_ms: int, last: int) -> None:
        for name in sorted({*self.held, *self.orders}):
            coin = (self.held.get(name) or self.orders[name]).plan.coin
            if at_ms < min(self.coins[coin].end, last):
                continue
            if name in self.orders:
                self.cancel(name)
            if name in self.held:
                position = self.held[name]
                reason = "end_of_history" if at_ms >= last else "no_longer_traded"
                for part, left in enumerate(list(position.left)):
                    if left:
                        self.leave(name, part, position.price, at_ms, reason)


Orders = Callable[[int], Sequence[tuple[int, seven.Plan]]]


def replay(
    entry: Mapping[str, Any], orders: Orders, lanes: Lanes, *, config: Mapping[str, Any],
    cost: float, start_ms: int, end_ms: int, facts: Mapping[str, Any] | None = None,
    sink: Callable[[list[dict[str, Any]]], None] | None = None,
) -> tuple[HistoryAccount, list[float]]:
    """Trade candle by candle. Days without an order or position are skipped.

    ``orders`` gives the plans of one month, so that only one month of them is in memory. With a
    ``sink`` the finished trades leave the account once a month.
    """
    entry = playbook(entry)
    analyst = seven.KINDS[entry["kind"]](entry["rules"], cost)
    analyst.see({}, facts)  # The orders are known, so only the facts still matter.
    account = HistoryAccount(
        analyst, lanes, {**config["limits_per_account"], **entry.get("limits", {})},
        defaultdict(lambda: FREE_SIZES), float(config["virtual_equity_usd"]))

    def hand_over() -> None:
        if sink and account.closed:
            sink(list(account.closed))
            account.closed.clear()
    days: list[float] = []
    at, loaded_until = start_ms, start_ms
    waiting: dict[int, list[tuple[int, seven.Plan]]] = {}
    times: list[int] = []
    following = 0
    while at < end_ms:
        if at >= loaded_until:
            hand_over()
            month = panel.month_start(at)
            loaded_until, waiting, following = next_month(month), defaultdict(list), 0
            for index, plan in orders(month):
                waiting[plan.at_ms].append((index, plan))
            times = sorted(waiting)
        while following < len(times) and times[following] < at:
            following += 1
        if not account.held and not account.orders and not at % DAY_MS:
            upcoming = times[following] if following < len(times) else loaded_until
            quiet = (min(upcoming, end_ms) - at) // DAY_MS
            if quiet:
                days += [account.cash] * quiet
                at += quiet * DAY_MS
                continue
        account.leave_gone(at, end_ms)
        now = waiting.get(at, ())
        for index, plan in now:
            # The newest stretch also holds the days since the entry of an open position.
            lanes.now[plan.coin] = index, panel.month_start(at)
        value = account.step(at, [plan for _, plan in now])
        at += STEP_MS
        if not at % DAY_MS:
            days.append(value)
    account.leave_gone(end_ms, end_ms)
    hand_over()
    return account, days


def trade_row(trade: Mapping[str, Any], piece: Piece, bitcoin: Piece) -> dict[str, Any]:
    """What the summary needs, with the move of Bitcoin during the same time."""
    entered, left, risk = trade["enteredAtMs"], trade["exitedAtMs"], trade["riskUsd"]
    return {
        "coin": piece.name, "side": trade["side"], "situation": trade["situation"],
        "enteredAtMs": entered, "exitedAtMs": left, "reason": trade["exitReason"],
        "r": trade["netPnlUsd"] / risk,
        "costR": (trade["feesUsd"] + trade["fundingUsd"]) / risk,
        "bitcoinPct": (bitcoin.price(left) / bitcoin.price(entered) - 1) * 100}


# Summary


def mean_range(
    groups: Sequence[Sequence[float]], resamples: int, seed: str, tails: Sequence[float],
) -> list[float]:
    """Quantiles of the average when whole months are drawn again, as trades of a month move
    together."""
    sums, draw = [(sum(group), len(group)) for group in groups], random.Random(seed)
    means = []
    for _ in range(resamples):
        picked = draw.choices(sums, k=len(sums))
        means.append(sum(total for total, _ in picked) / sum(count for _, count in picked))
    means.sort()
    return [means[min(resamples - 1, max(0, int(tail * resamples)))] for tail in tails]


def by_month(trades: Sequence[Mapping[str, Any]]) -> list[list[float]]:
    groups: dict[int, list[float]] = defaultdict(list)
    for trade in trades:
        groups[panel.month_start(trade["enteredAtMs"])].append(trade["r"])
    return [groups[month] for month in sorted(groups)]


def enough(trades: Sequence[Mapping[str, Any]], rules: Mapping[str, Any]) -> bool:
    return len(trades) >= rules["minimum_trades"] and len(by_month(trades)) >= (
        rules["minimum_months"])


def summarize(
    trades: Sequence[Mapping[str, Any]], rules: Mapping[str, Any], *, tries: int, seed: str,
) -> dict[str, Any]:
    """One method in one situation. Every average is in units of the money risked."""
    row: dict[str, Any] = {"trades": len(trades), "months": len(by_month(trades))}
    if not trades:
        return {**row, "verdict": TOO_FEW}
    results = [trade["r"] for trade in trades]
    row.update(
        coins=len({trade["coin"] for trade in trades}),
        averageR=round(statistics.fmean(results), 3),
        averageCostR=round(statistics.fmean(trade["costR"] for trade in trades), 3),
        winPct=round(100 * sum(value > 0 for value in results) / len(results), 1),
        averageBitcoinPct=round(statistics.fmean(t["bitcoinPct"] for t in trades), 2))
    if not enough(trades, rules):
        return {**row, "verdict": TOO_FEW}
    tail, strict = rules["tail"], rules["tail"] / tries
    low, high, strict_low = mean_range(
        by_month(trades), rules["resamples"], seed, (tail, 1 - tail, strict))
    total: dict[str, float] = defaultdict(float)
    for trade in trades:
        total[trade["coin"]] += trade["r"]
    best = set(sorted(total, key=total.__getitem__)[-rules["best_coins_removed"]:])
    others = [trade["r"] for trade in trades if trade["coin"] not in best]
    return {**row, "verdict": EARNED if low > 0 else LOST if high < 0 else UNCLEAR,
            "rangeR": [round(low, 3), round(high, 3)],
            # The same question with the number of tries counted against the result.
            "earnedAfterCountingTries": strict_low > 0,
            "averageRWithoutBestCoins": round(statistics.fmean(others), 3) if others else None}


def recent_change(
    trades: Sequence[Mapping[str, Any]], rules: Mapping[str, Any], recent_ms: int, seed: str,
) -> dict[str, Any]:
    """Whether the recent years differ from the earlier ones by more than chance."""
    old = [trade for trade in trades if trade["enteredAtMs"] < recent_ms]
    new = [trade for trade in trades if trade["enteredAtMs"] >= recent_ms]
    row = {name: {"trades": len(part), "averageR": round(statistics.fmean(
        trade["r"] for trade in part), 3) if part else None}
        for name, part in (("earlier", old), ("recent", new))}
    if not enough(old, {**rules, "minimum_months": rules["minimum_months_per_part"]}) or (
            not enough(new, {**rules, "minimum_months": rules["minimum_months_per_part"]})):
        return {**row, "change": TOO_FEW}
    draw, parts = random.Random(seed), [
        [(sum(group), len(group)) for group in by_month(part)] for part in (new, old)]
    gaps = []
    for _ in range(rules["resamples"]):
        means = []
        for sums in parts:
            picked = draw.choices(sums, k=len(sums))
            means.append(sum(t for t, _ in picked) / sum(c for _, c in picked))
        gaps.append(means[0] - means[1])
    gaps.sort()
    low, high = (gaps[int(tail * len(gaps))] for tail in (rules["tail"], 1 - rules["tail"]))
    return {**row, "change": BETTER if low > 0 else WORSE if high < 0 else SAME}


def method_report(
    method: Mapping[str, Any], trades: Sequence[Mapping[str, Any]], rules: Mapping[str, Any],
    boundaries: Sequence[int], *, recent_ms: int, tries: int,
) -> dict[str, Any]:
    """Every situation and every year of one method."""
    def cell(part: Sequence[Mapping[str, Any]], name: str) -> dict[str, Any]:
        seed = f"{method['ruleId']}:{name}"
        return {**summarize(part, rules, tries=tries, seed=seed),
                **recent_change(part, rules, recent_ms, seed + ":change")}

    def year(part: Sequence[Mapping[str, Any]], first: int, last: int) -> dict[str, Any]:
        found = [trade["r"] for trade in part if first <= trade["enteredAtMs"] < last]
        return {"fromMs": first, "trades": len(found),
                "averageR": round(statistics.fmean(found), 3) if found else None}

    years = list(zip(boundaries, boundaries[1:], strict=False))
    return {
        **method, "all": {**cell(trades, "all"), "years": [year(trades, *y) for y in years]},
        "situations": {name: {**cell(part, name), "years": [year(part, *y) for y in years]}
                       for name in SITUATIONS
                       if (part := [t for t in trades if t["situation"] == name])}}


def account_report(
    days: Sequence[float], capital: float, start_ms: int, boundaries: Sequence[int],
) -> dict[str, Any]:
    """Return of every year and the deepest fall of one account, from its daily values."""
    values, top, fall = [capital, *days], capital, 0.0
    for value in values:
        top = max(top, value)
        fall = max(fall, 1 - value / top)
    marks = [max(values[(at - start_ms) // DAY_MS], 0.01) for at in boundaries]
    return {"returnPct": round((values[-1] / capital - 1) * 100, 2),
            "maxDrawdownPct": round(fall * 100, 2),
            "yearReturnPct": [round((b / a - 1) * 100, 2)
                              for a, b in zip(marks, marks[1:], strict=False)]}


def overlap(days: Mapping[str, Sequence[float]], capital: float) -> dict[str, dict[str, float]]:
    """How much the accounts move together from week to week. 1 is the same, 0 is unrelated."""
    def weekly(values: Sequence[float]) -> list[float]:
        marks = [max(value, 0.01) for value in [capital, *values][::7]]
        return [b / a - 1 for a, b in zip(marks, marks[1:], strict=False)]
    moves = {name: weekly(values) for name, values in days.items()}
    moving = {name: row for name, row in moves.items() if len(set(row)) > 1}
    return {a: {b: round(statistics.correlation(x, y), 2) for b, y in moving.items() if b != a}
            for a, x in moving.items()}
