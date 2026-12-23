"""Hedged funding as one analyst of the research league. Research only.

It buys a coin on Pionex spot, shorts the same amount of its perpetual and collects the
funding. Rules, settings and slots come unchanged from the finished evaluation on earlier
years, which it failed. Only the prices are new. No result here qualifies a strategy.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from crypto_autopilot.models import Candle
from crypto_autopilot.paper.strategy_ledgers_v0_1 import horizon
from crypto_autopilot.research import funding_portfolio_v0_1 as portfolio
from crypto_autopilot.research import hedged_funding_v0_1 as hedged
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import research_traders_v0_1 as base
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

BAR_MS, DAY_MS, BARS = panel.STEP_MS, panel.DAY_MS, panel.STEP_MS // base.STEP_MS


@dataclass(frozen=True, slots=True)
class HedgedFunding:
    analyst_id: str
    name: str
    candidate_id: str
    plan: Mapping[str, Any]
    coins: tuple[str, ...]


def _to(day_end: int, bars: Sequence[Candle]) -> list[Candle]:
    """Repeat the last price until the end of the day. It only values open positions."""
    last = bars[-1]
    return [*bars, *(Candle(at, *(last.close,) * 4, 0.0)
                     for at in range(last.time_ms + BAR_MS, day_end, BAR_MS))]


def _four_hours(candles: Sequence[Candle]) -> list[Candle]:
    """Join 15-minute candles. The last bar may still be running."""
    whole = list(shared.aggregate(candles, BARS))
    rest = candles[len(whole) * BARS:]
    if rest:
        whole.append(Candle(rest[0].time_ms, rest[0].open, max(c.high for c in rest),
                            min(c.low for c in rest), rest[-1].close,
                            sum(c.volume for c in rest)))
    return whole


def _legs(
    item: base.RunningSeries, spot: Sequence[Candle], through: int,
) -> tuple[shared.SymbolSeries, dict[int, Candle]]:
    """Both legs of one coin up to the end of the running day."""
    day_end = math.ceil(through / DAY_MS) * DAY_MS
    bars = _four_hours(item.candles)
    # Without a perpetual price the spot price alone would look like a profit or a loss.
    known = [c for c in spot if c.time_ms <= bars[-1].time_ms and min(c.open, c.close) > 0]
    if known and min(known[-1].time_ms, bars[-1].time_ms) >= day_end - DAY_MS - BAR_MS:
        known = _to(day_end, known)
    series = shared.SymbolSeries(item.symbol, tuple(_to(day_end, bars)), item.funding, BAR_MS)
    return portfolio.on_the_minute(series), {c.time_ms: c for c in known}


def _rows(
    stays: Sequence[tuple[portfolio.Stay, float]], legs: Mapping[str, shared.SymbolSeries],
    *, day_end: int, cost: Mapping[str, float],
) -> list[dict[str, Any]]:
    """One row for each stay in a coin. Settings that hold it on the same days share a row."""
    fees = (cost["fee"] + cost["spot_fee"]) / sum(
        cost[key] for key in ("fee", "slippage", "spot_fee", "spot_slippage"))
    joined: dict[tuple[str, int, int], dict[str, Any]] = {}
    for stay, money in stays:
        candles = legs[stay.symbol].candles
        first = candles[0].time_ms
        row = joined.setdefault((stay.symbol, stay.first_day, stay.last_day), {
            "coin": stay.symbol.split("_")[0], "side": "HEDGED",
            "enteredAtMs": stay.first_day,
            "entryPrice": candles[(stay.first_day - first) // BAR_MS].open,
            "notionalUsd": 0.0, "feesUsd": 0.0, "fundingUsd": 0.0, "netPnlUsd": 0.0})
        scale = money / hedged.INITIAL_EQUITY_USD
        for trade in stay.result.trades:
            row["feesUsd"] += trade.costs_usd * fees * scale
            # A positive number is funding that was paid, as in the other accounts.
            row["fundingUsd"] -= trade.funding_usd * scale
            row["netPnlUsd"] += trade.net_pnl_usd * scale
        row["notionalUsd"] += money
        if stay.last_day >= day_end:
            row["markPrice"] = candles[-1].close
        else:
            lost = any(trade.liquidated for trade in stay.result.trades)
            row.update(exitedAtMs=stay.last_day, exitReason="liquidation" if lost else "funding",
                       exitPrice=candles[(stay.last_day - first) // BAR_MS].open)
    return [{**row, **{key: round(row[key], 4) for key in
                       ("notionalUsd", "feesUsd", "fundingUsd", "netPnlUsd")}}
            for row in joined.values()]


def account(
    analyst: HedgedFunding, series: Mapping[str, base.RunningSeries],
    spot: Mapping[str, Sequence[Candle]], *, capital: float, start_ms: int, end_ms: int,
    cost: Mapping[str, float],
) -> dict[str, Any]:
    """Each setting holds an equal part of the money in its own ten slots.

    A complete day is valued with both legs open. The value at this moment also includes the
    cost of leaving every position, as in the other accounts.
    """
    about = {"id": analyst.analyst_id, "name": analyst.name, "horizon": horizon(None),
             "candidateId": analyst.candidate_id, "maximumHoldingHours": None,
             "style": "HEDGED"}
    through = min(max(item.end_ms for item in series.values()), end_ms)
    if through <= start_ms:
        return base.account_row(about, (), (), capital, capital=capital, start_ms=start_ms)
    legs, prices = {}, {}
    for coin in analyst.coins:
        if coin in series and spot.get(coin):
            legs[series[coin].symbol], prices[series[coin].symbol] = _legs(
                series[coin], spot[coin], through)
    costs = {**analyst.plan["costs_bps_per_side"]["base"], **cost}
    plan = {**analyst.plan, "costs_bps_per_side": {"base": costs}}
    day_end = math.ceil(through / DAY_MS) * DAY_MS
    months = frozenset(panel.month_start(day) for day in range(start_ms, day_end, DAY_MS))
    account = portfolio.Portfolio(
        [panel.Coin(item, months) for item in legs.values()], prices, plan)
    members = hedged.settings(plan)
    slot_money = capital / len(members) / account.slots
    values, stays = [0.0] * panel._days(start_ms, day_end), []
    for member in members:
        year = account.year(member, start_ms, day_end)
        growth = []
        for slot in year.slots:
            money = [slot_money]
            for value in slot:
                money.append(money[-1] * value)
            growth.append(money)
        values = [value + sum(slot[day + 1] for slot in growth)
                  for day, value in enumerate(values)]
        stays += [(stay, growth[stay.slot][(stay.first_day - start_ms) // DAY_MS])
                  for stay in year.stays]
    whole = (through - start_ms) // DAY_MS
    return base.account_row(
        about, _rows(stays, legs, day_end=day_end, cost=costs),
        [round(value, 4) for value in values[:whole]], round(values[-1], 4),
        capital=capital, start_ms=start_ms)
