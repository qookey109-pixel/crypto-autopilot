"""Bolder analysts that compete on paper with equal rules. Research only.

A signal analyst follows one fixed candidate over all coins and holds few, large positions.
A ranking analyst compares the coins with each other and holds the strongest ones, or those
with the lowest funding. Every analyst has its own virtual account, and the whole period is
calculated again in every run.
Nothing here reads or changes the Paper account, and no result qualifies a strategy.
"""
from __future__ import annotations

import math
import statistics
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, ClassVar

from crypto_autopilot.backtest import BacktestTrade
from crypto_autopilot.models import Candle
from crypto_autopilot.paper.strategy_ledgers_v0_1 import horizon
from crypto_autopilot.research import channel_2140_methods_v0_1 as channel
from crypto_autopilot.research import coin_long_short_v0_1 as pairs
from crypto_autopilot.research import coin_rotation_v0_1 as rotation
from crypto_autopilot.research import funding_rank_v0_1 as funding_rank
from crypto_autopilot.research import hedged_funding_analyst_v0_1 as hedge
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import research_traders_v0_1 as base
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.short_and_grid_windows_v0_1 import run_window
from crypto_autopilot.research.trendline_reversal_v0_1 import CONTROL, REVERSAL
from crypto_autopilot.risk import RiskConfig

STEP_MS, DAY_MS, DAY_BARS = base.STEP_MS, base.DAY_MS, panel.DAY_BARS
# The exchange closes everything before an account can owe money.
MAXIMUM_DAILY_LOSS = 0.99
Series = Mapping[str, base.RunningSeries]


def _coin(symbol: str) -> str:
    return symbol.split("_")[0]


def order_quantity(money: float, price: float, rule: Sequence[float]) -> float:
    """The size that Pionex would accept for this money, or zero when it is too small."""
    step, smallest, largest, minimum_notional = rule
    quantity = min(math.floor(money / price / step + 1e-9) * step, largest)
    return quantity if quantity >= smallest and quantity * price >= minimum_notional else 0.0


# Signal analysts -----------------------------------------------------------------------


def coin_trades(
    series: base.RunningSeries, trader: base.Trader, *, start_ms: int, end_ms: int,
    cost: Mapping[str, float], risk: RiskConfig,
) -> tuple[BacktestTrade, ...]:
    """All trades of one candidate on one coin, before the account chooses among them."""
    end = min(series.end_ms, end_ms)
    if end <= start_ms:
        return ()
    if trader.candidate.family in (REVERSAL, CONTROL):
        plans = base._plans(series, trader)
    else:
        plans = channel.build_plans(series, trader.candidate, trader.rules)
    return run_window(
        series, plans, start_ms=start_ms, end_ms=end, cost=cost,
        maximum_holding_minutes=trader.holding_minutes, risk=risk).trades


def choose_trades(
    trades: Sequence[Sequence[BacktestTrade]], *, capital: float, rules: Mapping[str, Any],
    order_rules: Mapping[str, Sequence[float]], one_position_per_coin: bool = False,
) -> list[tuple[BacktestTrade, float]]:
    """Take trades in order of entry while a place is free, and give each its size.

    ``trades`` has one row per coin. The earlier row comes first when two enter together.
    The size is a share of the money that closed trades have left at that moment.
    """
    waiting = sorted(((trade.entry_time_ms, place, trade)
                      for place, rows in enumerate(trades) for trade in rows),
                     key=lambda item: item[:2])
    taken: list[tuple[BacktestTrade, float]] = []
    running: list[tuple[BacktestTrade, float]] = []
    money, opened = capital, Counter()
    for entered, _, trade in waiting:
        still = []
        for item in running:
            other, scale = item
            if other.exit_reason != base.OPEN and other.exit_time_ms + STEP_MS <= entered:
                money += other.net_pnl_usd * scale
            else:
                still.append(item)
        running = still
        day = entered // DAY_MS
        if (len(running) >= rules["maximum_open_positions"]
                or opened[day] >= rules["maximum_new_positions_per_day"]
                or one_position_per_coin and any(
                    other.symbol == trade.symbol for other, _ in running)):
            continue
        quantity = order_quantity(max(money, 0.0) * rules["position_share_of_equity"],
                                  trade.entry_price, order_rules[_coin(trade.symbol)])
        if not quantity:
            continue
        opened[day] += 1
        item = trade, quantity / abs(trade.quantity)
        running.append(item)
        taken.append(item)
    return taken


def _value_at(trade: BacktestTrade, series: base.RunningSeries, closes_ms: int) -> float:
    """Profit of one position at a day's end, before the cost of leaving it."""
    if trade.exit_reason != base.OPEN and trade.exit_time_ms < closes_ms:
        return trade.net_pnl_usd
    last = min((closes_ms - series.candles[0].time_ms) // STEP_MS, len(series.candles)) - 1
    paid = sum(point.rate for point in series.funding
               if trade.entry_time_ms < point.time_ms < closes_ms)
    # A short position has a negative quantity, so it earns what longs pay.
    side = 1 if trade.quantity > 0 else -1
    fee = trade.fees_usd / (trade.entry_price + trade.exit_price) * trade.entry_price
    return (trade.quantity * (series.candles[last].close - trade.entry_price)
            - fee - side * trade.notional_usd * paid)


def signal_account(
    trader: base.Trader, series: Series, *, rules: Mapping[str, Any], capital: float,
    start_ms: int, end_ms: int, cost: Mapping[str, float], risk: RiskConfig,
    order_rules: Mapping[str, Sequence[float]],
) -> dict[str, Any]:
    found = [coin_trades(item, trader, start_ms=start_ms, end_ms=end_ms, cost=cost, risk=risk)
             for item in series.values()]
    taken = choose_trades(found, capital=capital, rules=rules, order_rules=order_rules)
    return account_from_trades({
        "id": trader.trader_id, "name": trader.name, "horizon": trader.horizon,
        "candidateId": trader.candidate.candidate_id,
        "maximumHoldingHours": round(trader.holding_minutes / 60, 2),
    }, taken, series, capital=capital, start_ms=start_ms, end_ms=end_ms)


def account_from_trades(
    about: Mapping[str, Any], taken: Sequence[tuple[BacktestTrade, float]], series: Series, *,
    capital: float, start_ms: int, end_ms: int,
    details: Callable[[BacktestTrade], Mapping[str, Any]] = lambda trade: {},
) -> dict[str, Any]:
    """Value the chosen trades at each day's end and describe the account."""
    through = min(max(item.end_ms for item in series.values()), end_ms)
    days = [0.0] * max(0, (through - start_ms) // DAY_MS)
    for trade, scale in taken:
        item = series[_coin(trade.symbol)]
        for day in range((trade.entry_time_ms - start_ms) // DAY_MS, len(days)):
            days[day] += scale * _value_at(trade, item, start_ms + (day + 1) * DAY_MS)
    equity = capital + sum(trade.net_pnl_usd * scale for trade, scale in taken)
    rows = [{**base._trade(trade, scale), "side": "LONG" if trade.quantity > 0 else "SHORT",
             **details(trade)} for trade, scale in taken]
    return base.account_row(about, rows, [round(capital + value, 4) for value in days],
                            round(equity, 4), capital=capital, start_ms=start_ms)


# Ranking analysts ----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Ranking:
    analyst_id: str
    name: str
    lookback_days: int
    coins: int
    leverage: float
    short_weakest: bool
    market_average_days: int | None
    exit_reason: ClassVar[str] = "ranking"
    style: ClassVar[str | None] = None

    @property
    def candidate_id(self) -> str:
        return f"ranking-{self.lookback_days}d-{self.coins}"


@dataclass(frozen=True, slots=True)
class FundingRanking:
    """The finished evaluation on earlier years, which it failed, with new prices only."""

    analyst_id: str
    name: str
    candidate_id: str
    plan: Mapping[str, Any]
    exit_reason: ClassVar[str] = "funding_ranking"
    style: ClassVar[str | None] = "FUNDING_RANKING"


class FundingLane(funding_rank.Lane):
    """A coin is ranked once its payments are known for the whole lookback."""

    def score(self, day: int, lookback: int) -> float | None:
        times = self.payment_times
        if not times or times[0] > (day - lookback) * DAY_MS:
            return None
        return super().score(day, lookback)


def _whole_days(series: base.RunningSeries) -> base.RunningSeries:
    """Four-hour candles, with the last price repeated until midnight to value today.

    The rotation study counts days in four-hour candles. The added candles are only used to value open positions. A day counts for a decision
    after it has ended, and a stored day needs a real candle after it.
    """
    missing = -len(series.candles) % (DAY_MS // STEP_MS)
    last = series.candles[-1]
    added = tuple(Candle(last.time_ms + (i + 1) * STEP_MS, *(last.close,) * 4, 0.0)
                  for i in range(missing))
    return replace(
        series, step_ms=panel.STEP_MS,
        candles=shared.aggregate(series.candles + added, panel.STEP_MS // STEP_MS))


class RankingMarket:
    """The daily numbers of all coins, shared by the ranking analysts."""

    def __init__(self, series: Series, *, rules: Mapping[str, Any], start_ms: int, end_ms: int):
        whole = [_whole_days(item) for item in series.values()]
        through = min(max(item.end_ms for item in series.values()), end_ms)
        self.whole_days = max(0, (through - start_ms) // DAY_MS)
        first = start_ms // DAY_MS
        self.days = range(first, first + max(0, -((start_ms - through) // DAY_MS)))
        months = frozenset(
            panel.month_start(day * DAY_MS)
            for day in range(whole[0].candles[0].time_ms // DAY_MS, first + len(self.days) + 1))
        self.series, self.rules = whole, rules
        self.coins = [panel.Coin(item, months) for item in whole]
        self.market = rotation.Market(
            rotation.lanes(self.coins), {**rules, "minimum_held_coins": 1}, self.days)

    def picks(self, day: int, analyst: Ranking, *, strongest: bool) -> tuple[int, ...]:
        """The coins that rose most, or least, over the last closed days."""
        lanes = self.market.lanes
        ranked = sorted(
            (-score if strongest else score, lanes[i].symbol, i) for i in self.market.open[day]
            if (score := lanes[i].score(day, analyst.lookback_days)) is not None)
        if len(ranked) < int(self.market.rules["minimum_ranked_coins"]):
            return ()
        return tuple(i for _, _, i in ranked[:analyst.coins])

    def funding_targets(self, analyst: FundingRanking) -> list[dict[int, float]]:
        """Half of the account in the lowest funding and half short in the highest.

        One seventh is added each day, so the account is complete after a week.
        """
        (setting,) = funding_rank.settings(analyst.plan)
        rules = {**self.rules, "minimum_held_coins": analyst.plan["rules"]["minimum_held_coins"]}
        market = funding_rank.Market([FundingLane(coin) for coin in self.coins], rules, self.days)
        # Coins with equal funding can be on both sides. What cancels out is no position.
        return [{i: weight for i, weight in row.items() if abs(weight) > 1e-12}
                for row in pairs._together(*market.sides(setting))]

    def targets(self, analyst: Ranking | FundingRanking) -> list[dict[int, float]]:
        """The share of the account in each coin on each day. Shorts are negative."""
        if isinstance(analyst, FundingRanking):
            return self.funding_targets(analyst)
        rising = frozenset(self.days)
        if analyst.market_average_days is not None:
            rising = rotation.rising_days(self.series, "BTC_USDT_PERP", analyst.market_average_days)

        def part(strongest: bool) -> list[rotation.Weights]:
            return self.market._spread(
                lambda day: self.picks(day, analyst, strongest=strongest), rising)

        output = [{i: weight * analyst.leverage for i, weight in row.items()}
                  for row in part(True)]
        if analyst.short_weakest:
            for row, weak in zip(output, part(False), strict=True):
                for i in row:
                    row[i] /= 2
                for i, weight in weak.items():
                    row[i] = row.get(i, 0.0) - weight * analyst.leverage / 2
        return [{i: weight for i, weight in row.items() if abs(weight) > 1e-12} for row in output]


def ranking_account(
    analyst: Ranking | FundingRanking, market: RankingMarket, *, capital: float, start_ms: int,
    cost: Mapping[str, float], order_rules: Mapping[str, Sequence[float]],
    minimum_change_usd: float,
) -> dict[str, Any]:
    """Trade to the target shares at every midnight and pay costs on each change.

    One position lasts from the first day a coin is held until its share returns to zero.
    """
    fee, slippage = cost["fee"] / 10_000, cost["slippage"] / 10_000
    lanes, equity = market.market.lanes, capital
    held: dict[int, float] = {}
    books: dict[int, dict[str, Any]] = {}
    rows, values = [], []

    def price(i: int, day: int) -> float:
        return market.series[i].candles[(day - lanes[i].first) * DAY_BARS].open

    def possible(i: int, day: int, before: float, wanted: float) -> float:
        """The share after rounding the order. A small change is not worth an order."""
        if before * wanted > 0 and abs(wanted - before) * equity < minimum_change_usd:
            return before
        at = price(i, day)
        size = order_quantity(abs(wanted) * equity, at, order_rules[_coin(lanes[i].symbol)])
        return math.copysign(size * at / equity, wanted)

    def pay(i: int, traded: float) -> float:
        books[i]["feesUsd"] += equity * traded * fee
        books[i]["netPnlUsd"] -= equity * traded * (fee + slippage)
        return -traded * (fee + slippage)

    def leave(i: int, day: int) -> float:
        paid = pay(i, abs(held[i]))
        at = (price(i, day) if day < lanes[i].after else lanes[i].closes[-1])
        rows.append({**books.pop(i), "exitedAtMs": day * DAY_MS, "exitPrice": at,
                     "exitReason": analyst.exit_reason})
        return paid

    for day, target in zip(market.days, market.targets(analyst), strict=True):
        total, target = 0.0, {
            i: share for i, wanted in target.items()
            if (share := possible(i, day, held.get(i, 0.0), wanted))}
        for i in sorted(held.keys() | target.keys()):
            before, after = held.get(i, 0.0), target.get(i, 0.0)
            if before and before * after <= 0:
                total += leave(i, day)
                before = 0.0
            if not after:
                continue
            if not before:
                books[i] = {
                    "coin": _coin(lanes[i].symbol), "side": "LONG" if after > 0 else "SHORT",
                    "enteredAtMs": day * DAY_MS, "entryPrice": price(i, day),
                    "feesUsd": 0.0, "fundingUsd": 0.0, "netPnlUsd": 0.0}
            total += pay(i, abs(after - before))
            total += after * lanes[i].gain(day)
            books[i]["notionalUsd"] = equity * abs(after)
            books[i]["netPnlUsd"] += equity * after * lanes[i].gain(day)
            books[i]["fundingUsd"] -= equity * after * lanes[i].funding[day - lanes[i].first]
        total = max(total, -MAXIMUM_DAILY_LOSS)
        held = {i: weight * (1 + lanes[i].gain(day)) / (1 + total)
                for i, weight in target.items()}
        equity *= 1 + total
        values.append(round(equity, 4))
    # Like the engine, the value now includes the cost of leaving every position.
    leaving = sum(pay(i, abs(weight)) for i, weight in held.items())
    equity *= 1 + leaving
    for i, book in books.items():
        rows.append({**book, "markPrice": lanes[i].closes[-1]})
    rounded = [{**row, **{key: round(row[key], 4) for key in
                          ("feesUsd", "fundingUsd", "netPnlUsd", "notionalUsd")}} for row in rows]
    return base.account_row({
        "id": analyst.analyst_id, "name": analyst.name, "horizon": horizon(None),
        "candidateId": analyst.candidate_id, "maximumHoldingHours": None,
        **({"style": analyst.style} if analyst.style else {}),
    }, rounded, values[:market.whole_days], round(equity, 4), capital=capital, start_ms=start_ms)


# The league ----------------------------------------------------------------------------


Analyst = base.Trader | Ranking | FundingRanking | hedge.HedgedFunding

def equal_split(
    control: Mapping[str, str], rows: Sequence[Mapping[str, Any]], *, capital: float,
    start_ms: int,
) -> dict[str, Any]:
    """The control account: the same money in every analyst, never moved."""
    days = [round(statistics.fmean(values), 4) for values in zip(
        *([day["equityUsd"] for day in row["days"]] for row in rows), strict=True)]
    return base.account_row({
        "id": control["id"], "name": control["name"], "horizon": None,
        "candidateId": control["id"], "maximumHoldingHours": None,
    }, (), days, round(statistics.fmean(row["equityUsd"] for row in rows), 4),
        capital=capital, start_ms=start_ms)


def simulate(
    analysts: Sequence[Analyst], series: Series, *,
    config: Mapping[str, Any], start_ms: int, end_ms: int, risk: RiskConfig,
    spot: Mapping[str, Sequence[Candle]] | None = None,
) -> list[dict[str, Any]]:
    """All analysts over the same candles, then the control account as the last row."""
    capital, cost = float(config["virtual_equity_usd"]), config["costs_bps_per_side"]
    rules, order_rules = config["account_rules"], config["order_rules"]["coins"]
    market = RankingMarket(series, rules=rules["ranking"], start_ms=start_ms, end_ms=end_ms)

    def trade(analyst: Analyst) -> dict[str, Any]:
        if isinstance(analyst, Ranking | FundingRanking):
            return ranking_account(
                analyst, market, capital=capital, start_ms=start_ms, cost=cost,
                order_rules=order_rules,
                minimum_change_usd=rules["ranking"]["minimum_change_usd"])
        if isinstance(analyst, hedge.HedgedFunding):
            return hedge.account(analyst, series, spot or {}, capital=capital,
                                 start_ms=start_ms, end_ms=end_ms, cost=cost)
        return signal_account(analyst, series, rules=rules["signals"], capital=capital,
                              start_ms=start_ms, end_ms=end_ms, cost=cost, risk=risk,
                              order_rules=order_rules)

    rows = [trade(analyst) for analyst in analysts]
    return [*rows, equal_split(config["control"], rows, capital=capital, start_ms=start_ms)]
