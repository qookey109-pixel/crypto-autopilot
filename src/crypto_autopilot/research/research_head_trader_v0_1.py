"""Head traders: trade the strategy that fits each coin and time frame. Research only.

A head trader names the present situation of a coin with the shared rule of the trading
plans, looks up the strategy for it in the fixed table and takes only the signals of that
strategy. The strict one trades nothing where no strategy fits. The bold one then takes the
closest strategy, so that the two can be compared. Every trade keeps the situation, the
strategy and the past result behind the choice.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from crypto_autopilot.models import Candle
from crypto_autopilot.research import research_league_v0_1 as league
from crypto_autopilot.research import strategy_fit_v0_1 as fit
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.short_and_grid_windows_v0_1 import run_window
from crypto_autopilot.risk import RiskConfig

STEP_MS = shared.STEP_MS
# Bars before the 15-minute candles, by coin and time frame.
Older = Mapping[str, Mapping[str, Sequence[Candle]]]


@dataclass(frozen=True, slots=True)
class HeadTrader:
    trader_id: str
    name: str
    takes_closest: bool


def picks(table: Mapping[str, Any], period: str, takes_closest: bool) -> dict[str, str]:
    """The strategy for each situation of one time frame. A missing situation has none."""
    output = {}
    for name, row in table["periods"][period]["situations"].items():
        key = row["choice"] or (row["closest"] if takes_closest else None)
        # The closest strategy still has to have earned something after costs.
        if key and row["results"][key]["mean_r"] > 0:
            output[name] = key
    return output


def period_bars(
    candles: Sequence[Candle], older: Sequence[Candle], period: str,
) -> tuple[Candle, ...]:
    """Closed bars of one time frame. Older bars count only up to the last gap."""
    count = shared.INTERVAL_BARS[fit.INTERVALS[period]]
    first, kept = candles[0].time_ms, []
    for bar in sorted(older, key=lambda item: item.time_ms, reverse=True):
        if bar.time_ms >= first:
            continue
        if bar.time_ms != first - (len(kept) + 1) * count * STEP_MS:
            break
        kept.append(bar)
    return (*reversed(kept), *shared.aggregate(candles, count))


def account(
    head: HeadTrader, series: league.Series, older: Older, table: Mapping[str, Any], *,
    periods: Sequence[str], rules: Mapping[str, Any], order_rules: Mapping[str, Sequence[float]],
    capital: float, start_ms: int, end_ms: int, cost: Mapping[str, float], risk: RiskConfig,
    situations: Mapping[tuple[str, str], tuple[Sequence[Candle], Sequence[str | None]]],
) -> dict[str, Any]:
    """Take signals on every coin and time frame, at most one position per coin."""
    found, reasons = [], {}
    # When two time frames enter one coin together, the first listed one gets it.
    for period in periods:
        wanted = picks(table, period, head.takes_closest)
        strategies = fit.load_strategies(table, period)
        for coin, item in series.items():
            bars, names = situations[coin, period]
            last_step = shared.INTERVAL_BARS[fit.INTERVALS[period]] * STEP_MS - STEP_MS
            named = {bar.time_ms + last_step: name for bar, name in zip(bars, names, strict=True)}
            end = min(item.end_ms, end_ms)
            if end <= start_ms:
                continue
            for key in sorted(set(wanted.values())):
                plans = []
                for plan in fit.signal_plans(strategies[key], bars, period, item.symbol):
                    # The engine reads 15-minute candles, so the signal is the last of the bar.
                    at = plan.signal_time_ms + last_step
                    if at >= start_ms and wanted.get(named[at]) == key:
                        plan = replace(plan, signal_time_ms=at,
                                       plan_id=f"{coin}:{period}:{key}:{plan.plan_id}")
                        plans.append(plan)
                        past = table["periods"][period]["situations"][named[at]]["results"][key]
                        reasons[plan.plan_id] = {
                            "timeFrame": period, "situation": named[at], "strategy": key,
                            "strategyName": table["periods"][period]["strategies"][key]["name"],
                            "fits": past["status"] == "FIT", "pastTrades": past["trades"],
                            "pastMeanR": past["mean_r"]}
                if plans:
                    found.append(run_window(
                        item, plans, start_ms=start_ms, end_ms=end, cost=cost,
                        maximum_holding_minutes=strategies[key].holding_minutes,
                        risk=risk).trades)
    taken = league.choose_trades(found, capital=capital, rules=rules, order_rules=order_rules,
                                 one_position_per_coin=True)
    row = league.account_from_trades(
        {"id": head.trader_id, "name": head.name, "horizon": None,
         "candidateId": f"strategy-fit-table-{table['version']}", "maximumHoldingHours": None},
        taken, series, capital=capital, start_ms=start_ms, end_ms=end_ms,
        details=lambda trade: reasons[trade.plan_id])
    now = {}
    for period in periods:
        wanted = picks(table, period, head.takes_closest)
        last = [situations[coin, period][1][-1:] for coin in series]
        counts = Counter("SHORT_HISTORY" if not name or name[0] is None
                         else "STRATEGY" if name[0] in wanted else "NONE" for name in last)
        now[period] = dict(counts)
    return {**row, "coinsNow": now}


def simulate(
    config: Mapping[str, Any], table: Mapping[str, Any], series: league.Series, older: Older, *,
    league_config: Mapping[str, Any], start_ms: int, end_ms: int, risk: RiskConfig,
) -> list[dict[str, Any]]:
    """Both head traders, over the candles, costs and order rules of the league."""
    situations = {}
    for coin, item in series.items():
        for period in config["time_frames"]:
            bars = period_bars(item.candles, older.get(coin, {}).get(period, ()), period)
            situations[coin, period] = bars, fit.situations(bars)
    return [account(
        HeadTrader(entry["id"], entry["name"], entry["takes_closest"]), series, older, table,
        periods=config["time_frames"], rules=config["account_rules"],
        order_rules=league_config["order_rules"]["coins"],
        capital=float(league_config["virtual_equity_usd"]), start_ms=start_ms, end_ms=end_ms,
        cost=league_config["costs_bps_per_side"], risk=risk, situations=situations)
        for entry in config["head_traders"]]
