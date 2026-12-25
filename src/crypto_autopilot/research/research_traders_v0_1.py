"""Paper trading for strategies that have not passed validation. Research only.

Each trader is one fixed candidate of a finished or pending evaluation. It starts
at a fixed time with virtual money and trades every closed bar after that, through
the rules and the engine of the historical evaluations. The whole period is
calculated again in every run, so a late run changes when a result is seen but not
the result. Nothing here reads or changes the Paper account, and no result here
qualifies a strategy.
"""
from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import accumulate
from typing import Any

from crypto_autopilot.backtest import BacktestTrade, FundingPoint
from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.models import Candle
from crypto_autopilot.paper.strategy_ledgers_v0_1 import horizon
from crypto_autopilot.research import channel_2140_methods_v0_1 as channel
from crypto_autopilot.research import generated_batch_evaluation_v0_1 as generated
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research import trendline_reversal_v0_1 as trendline
from crypto_autopilot.risk import RiskConfig
from crypto_autopilot.strategy_research_loop import StrategyCandidate

STEP_MS, DAY_MS = shared.STEP_MS, shared.DAY_MS
ENGINE_CAPITAL = 10_000.0
OPEN = "end_of_data"
RECENT_TRADES = 30


class ResearchTraderError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class RunningSeries(shared.SymbolSeries):
    """Contiguous closed candles that may end inside the current UTC day."""

    def __post_init__(self) -> None:
        first = self.candles[0].time_ms if self.candles else 1
        if first % DAY_MS:
            raise ResearchTraderError("candles must start at a UTC day")
        if any(c.time_ms != first + i * self.step_ms for i, c in enumerate(self.candles)):
            raise ResearchTraderError("candles must be contiguous")

    @property
    def end_ms(self) -> int:
        return self.candles[-1].time_ms + self.step_ms


@dataclass(frozen=True, slots=True)
class Trader:
    trader_id: str
    name: str
    candidate: StrategyCandidate
    rules: Mapping[str, Any]
    holding_minutes: int

    @property
    def horizon(self) -> str:
        return horizon(self.holding_minutes * 60_000)


@dataclass(frozen=True, slots=True)
class CoinResult:
    trades: tuple[BacktestTrade, ...]
    # Account value at the end of each complete UTC day since the start.
    days: tuple[float, ...]
    equity: float


def load_trader(
    entry: Mapping[str, str], plan: Mapping[str, Any], registry_config: Mapping[str, Any],
) -> Trader:
    """Find the candidate by its id. The id contains the hash of its parameters."""
    if "methods" in plan.get("candidate_count", {}):
        found = list(channel.strategies(plan, registry_config).trials)
    elif "generated_batch" in plan:
        found = [c for group in generated.load_batch(plan).values() for c in group]
    elif "candidate_plan" in plan:
        found = list(trendline.reversal_candidates(plan))
    else:
        found = list(price.load_trials(plan, registry_config))
    match = [c for c in found if c.candidate_id == entry["candidate_id"]]
    if len(match) != 1:
        raise ResearchTraderError(f"unknown candidate for {entry['id']}")
    return Trader(entry["id"], entry["name"], match[0], plan["rules"],
                  price.holding_minutes(match[0], plan["rules"]))


def unbroken(candles: Sequence[Candle], first_ms: int) -> tuple[Candle, ...]:
    """Return the candles from ``first_ms`` up to the first missing one. Nothing is filled."""
    kept = []
    expected = first_ms
    for candle in sorted(candles, key=lambda item: item.time_ms):
        if candle.time_ms < first_ms:
            continue
        if candle.time_ms != expected:
            break
        kept.append(candle)
        expected += STEP_MS
    return tuple(kept)


def _plans(series: RunningSeries, trader: Trader):
    if trader.candidate.family in (trendline.REVERSAL, trendline.CONTROL):
        return trendline.build_plans(series, trader.candidate, trader.rules)
    return generated.build_plans(series, trader.candidate, trader.rules)


def trade_coin(
    series: RunningSeries, trader: Trader, *, start_ms: int, end_ms: int,
    cost: Mapping[str, float], risk: RiskConfig,
) -> CoinResult:
    end = min(series.end_ms, end_ms)
    if end <= start_ms:
        return CoinResult((), (), ENGINE_CAPITAL)
    window = shared.run_window(
        series, _plans(series, trader), start_ms=start_ms, end_ms=end, cost=cost,
        maximum_holding_minutes=trader.holding_minutes, risk=risk)
    growth = accumulate((1 + value for value in window.daily_returns), lambda a, b: a * b)
    return CoinResult(window.trades, tuple(ENGINE_CAPITAL * value for value in growth),
                      ENGINE_CAPITAL * (1 + window.return_pct / 100))


def _trade(row: BacktestTrade, share: float) -> dict[str, Any]:
    # A bar is named by its start. The exit happened before the bar ended.
    output = {
        "coin": row.symbol.split("_")[0], "enteredAtMs": row.entry_time_ms,
        "entryPrice": row.entry_price, "notionalUsd": round(row.notional_usd * share, 2),
        "feesUsd": round(row.fees_usd * share, 4),
        "fundingUsd": round(row.funding_usd * share, 4),
        "netPnlUsd": round(row.net_pnl_usd * share, 4), "r": round(row.r_multiple, 2),
    }
    if row.exit_reason == OPEN:
        return {**output, "markPrice": row.raw_exit_price}
    return {**output, "exitedAtMs": row.exit_time_ms + STEP_MS, "exitPrice": row.exit_price,
            "exitReason": row.exit_reason}


def summarize(
    trader: Trader, results: Mapping[str, CoinResult], *, capital: float, start_ms: int,
) -> dict[str, Any]:
    """Join the coins of one trader. Its money is split equally between all coins."""
    share = capital / ENGINE_CAPITAL / len(results)
    length = max(len(result.days) for result in results.values())
    # A coin without newer candles keeps its last value.
    days = [
        round(share * sum(
            (result.days[min(day, len(result.days) - 1)] if result.days else ENGINE_CAPITAL)
            for result in results.values()), 4)
        for day in range(length)
    ]
    equity = round(share * sum(result.equity for result in results.values()), 4)
    rows = [_trade(row, share) for result in results.values() for row in result.trades]
    return account_row({
        "id": trader.trader_id, "name": trader.name, "horizon": trader.horizon,
        "candidateId": trader.candidate.candidate_id,
        "maximumHoldingHours": round(trader.holding_minutes / 60, 2),
    }, rows, days, equity, capital=capital, start_ms=start_ms)


def account_row(
    about: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], days: Sequence[float],
    equity: float, *, capital: float, start_ms: int,
) -> dict[str, Any]:
    """Describe one virtual account from its trades and its value at each day's end."""
    closed = sorted((row for row in rows if "exitedAtMs" in row),
                    key=lambda row: (row["exitedAtMs"], row["coin"]))
    wins = sum(row["netPnlUsd"] > 0 for row in closed)
    multiples = [row["r"] for row in closed if "r" in row]
    peak, drawdown = capital, 0.0
    for value in (*days, equity):
        peak = max(peak, value)
        drawdown = max(drawdown, 1 - value / peak)
    return {
        **about,
        "equityUsd": equity, "returnPct": round((equity / capital - 1) * 100, 4),
        "maxDrawdownPct": round(drawdown * 100, 4),
        "closedCount": len(closed), "winCount": wins,
        "averageR": round(statistics.fmean(multiples), 3) if multiples else None,
        "feesUsd": round(sum(row["feesUsd"] for row in rows), 2),
        "fundingUsd": round(sum(row["fundingUsd"] for row in rows), 2),
        "open": sorted((row for row in rows if "exitedAtMs" not in row),
                       key=lambda row: row["coin"]),
        "closed": closed,
        "days": [{"atMs": start_ms + (day + 1) * DAY_MS, "equityUsd": value}
                 for day, value in enumerate(days)],
    }


def simulate(
    traders: Sequence[Trader], series: Mapping[str, RunningSeries], *, start_ms: int,
    end_ms: int, capital: float, cost: Mapping[str, float], risk: RiskConfig,
) -> list[dict[str, Any]]:
    """Run every trader over the same candles. Coins and traders do not affect each other."""
    return [
        summarize(trader, {
            coin: trade_coin(item, trader, start_ms=start_ms, end_ms=end_ms, cost=cost, risk=risk)
            for coin, item in series.items()}, capital=capital, start_ms=start_ms)
        for trader in traders
    ]


def overview(rows: Sequence[Mapping[str, Any]], capital: float) -> dict[str, Any]:
    """Say how far the traders depend on the same coins. Every position is a purchase."""
    held = Counter(position["coin"] for row in rows for position in row["open"])
    notional = sum(position["notionalUsd"] for row in rows for position in row["open"])
    coin, count = held.most_common(1)[0] if held else (None, 0)
    return {
        "openPositions": sum(held.values()),
        "tradersWithPosition": sum(bool(row["open"]) for row in rows),
        "exposurePct": round(notional / (capital * len(rows)) * 100, 2),
        "mostHeldCoin": coin, "mostHeldBy": count,
    }


def day_record(
    rows: Sequence[Mapping[str, Any]], day_ms: int, sources: Mapping[str, str],
    twins: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """What all traders had done by the end of one UTC day, and that day's exits.

    Of random twins only the value is kept, because it is all that a review compares.
    """
    closes = day_ms + DAY_MS

    def equity(row: Mapping[str, Any]) -> float:
        return next(day["equityUsd"] for day in row["days"] if day["atMs"] == closes)

    return {
        "schema": "qookey-research-traders-day-v0.1", "closesAtMs": closes,
        "validated": False, "candlesSha256": dict(sources),
        "traders": {row["id"]: {
            "candidateId": row["candidateId"],
            "equityUsd": equity(row),
            "closed": [trade for trade in row["closed"]
                       if day_ms < trade["exitedAtMs"] <= closes],
        } for row in rows},
        **({"twins": {row["id"]: equity(row) for row in twins}} if twins else {}),
    }


def candles_sha256(series: RunningSeries, day_ms: int) -> str:
    return sha256_json([[c.time_ms, c.open, c.high, c.low, c.close, c.volume]
                        for c in series.candles if day_ms <= c.time_ms < day_ms + DAY_MS])


ROUNDING_USD = 0.01


def differences(record: Mapping[str, Any], again: Mapping[str, Any]) -> list[str]:
    """Name the traders and twins whose stored day differs from the one calculated now.

    An open position is valued with its share of rounded fees, which moves with the newest
    price. That changes an account by less than a cent, so it is no difference.
    """
    old, new = ({
        **day["traders"],
        # A twin is stored as its value alone.
        **{name: {"equityUsd": value} for name, value in day.get("twins", {}).items()},
    } for day in (record, again))

    def same(one: Mapping[str, Any], other: Mapping[str, Any]) -> bool:
        return (abs(one["equityUsd"] - other["equityUsd"]) < ROUNDING_USD
                and {**one, "equityUsd": 0} == {**other, "equityUsd": 0})

    return sorted(name for name in {*old, *new}
                  if name not in old or name not in new or not same(old[name], new[name]))


def changed_accounts(record: Mapping[str, Any], again: Mapping[str, Any]) -> list[dict[str, Any]]:
    """How far the money at the end of a stored day is from the one calculated now.

    An account that only one of them holds joined or left later, which is no contradiction.
    """
    old, new = record["traders"], again["traders"]
    return [{"id": name, "changeUsd": round(new[name]["equityUsd"] - old[name]["equityUsd"], 4)}
            for name in differences(record, again) if name in old and name in new]


def funding_points(symbol: str, rows: Sequence[Sequence[float]]) -> tuple[FundingPoint, ...]:
    return tuple(FundingPoint(symbol, int(time_ms), float(rate)) for time_ms, rate in rows)
