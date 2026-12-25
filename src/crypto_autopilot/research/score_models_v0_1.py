"""Many versions of one 100-point entry score that compete on paper. Research only.

Six parts of a score are calculated once for each coin and bar. A model weighs them,
buys when the sum first reaches its minimum and, if it may, sells short on the mirror
image. Each model has a twin that makes the same trades later in another coin, which
shows how far luck alone gets. The accounts, order sizes and costs are those of the
research league. Nothing here reads or changes the Paper account.
"""
from __future__ import annotations

import bisect
import itertools
import statistics
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from crypto_autopilot.backtest import BacktestTrade, LongTradePlan
from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.paper.strategy_ledgers_v0_1 import horizon
from crypto_autopilot.research import research_league_v0_1 as league
from crypto_autopilot.research import research_traders_v0_1 as base
from crypto_autopilot.research.short_and_grid_windows_v0_1 import ShortTradePlan, run_window
from crypto_autopilot.research.strategy_generator_v0_1 import Bars
from crypto_autopilot.risk import RiskConfig

HOUR_MS, DAY_MS = 3_600_000, base.DAY_MS
PARTS = ("trend", "momentum", "entry", "volume", "strength", "funding")
SIDES = {"LONG": (1,), "BOTH": (1, -1)}
STRENGTH_DAYS, FUNDING_DAYS = 7, 3
Parts = tuple[float, ...] | None


@dataclass(frozen=True, slots=True)
class Model:
    weight_set: str
    weights: tuple[float, ...]
    minimum: float
    period: str
    sides: str

    @property
    def model_id(self) -> str:
        return f"{self.weight_set}-{self.minimum:g}-{self.period}-{self.sides}".lower()


@dataclass(frozen=True, slots=True)
class Signal:
    """The score of one coin reached the minimum at the close of bar ``bar``."""

    coin: int
    bar: int
    side: int
    score: float


def models(config: Mapping[str, Any]) -> tuple[Model, ...]:
    output = []
    for (name, weights), minimum, period, sides in itertools.product(
            config["weight_sets"].items(), config["minimum_scores"], config["periods"],
            config["sides"]):
        values = tuple(float(weights[part]) for part in PARTS)
        if sum(values) != 100:
            raise ValueError(f"the weights of {name} must add up to 100")
        output.append(Model(name, values, float(minimum), period, sides))
    return tuple(output)


def _limited(value: float) -> float:
    return min(1.0, max(0.0, value))


def score_parts(
    bars: Bars, market: Bars, funding: Sequence[Any], side: int,
) -> list[Parts]:
    """The six parts at every closed bar, or None while one of them is unknown."""
    size_ms = bars.size * bars.step_ms
    week = STRENGTH_DAYS * DAY_MS // size_ms
    closes, atr, volume = bars.closes, bars.atr(), bars.volume_z()
    fast, middle, slow = bars.ema(20), bars.ema(50), bars.ema(200)
    times = [point.time_ms for point in funding]
    paid = [0.0, *itertools.accumulate(point.rate for point in funding)]
    output: list[Parts] = [None] * len(closes)
    for i in range(week, min(len(closes), len(market.closes))):
        candle, closed = bars.candles[i], bars.candles[i].time_ms + size_ms
        since = closed - FUNDING_DAYS * DAY_MS
        if slow[i] is None or not atr[i] or volume[i] is None or not times or times[0] > since:
            continue
        average, previous = fast[i], bars.candles[i - 1]
        away = side * (closes[i] - average)
        touched = any(
            (c.low <= e) if side > 0 else (c.high >= e)
            for c, e in zip(bars.candles[i - 4:i + 1], fast[i - 4:i + 1], strict=True))
        beyond = closes[i] > previous.high if side > 0 else closes[i] < previous.low
        stronger = closes[i] / closes[i - week] - market.closes[i] / market.closes[i - week]
        daily = (paid[bisect.bisect_left(times, closed)]
                 - paid[bisect.bisect_left(times, since)]) / FUNDING_DAYS
        output[i] = (
            ((side * (average - middle[i]) > 0) + (side * (middle[i] - slow[i]) > 0)
             + (side * (average - fast[i - 5]) > 0) + (away > 0)) / 4,
            _limited(side * (closes[i] - closes[i - 20]) / (4 * atr[i])),
            (touched + (away > 0) + beyond + (abs(away) <= 2 * atr[i])) / 4,
            _limited(volume[i] / 3) if side * (candle.close - candle.open) > 0 else 0.0,
            _limited(0.5 + side * stronger / 0.20),
            _limited(0.5 - side * daily / 0.002),
        )
    return output


class ScoreMarket:
    """Bars and score parts of all coins, shared by all models."""

    def __init__(self, series: league.Series, config: Mapping[str, Any]):
        self.coins, self.series = tuple(series), tuple(series.values())
        self.exits = config["exits"]
        rules = {"horizon_intervals": {
            name: item["interval"] for name, item in config["periods"].items()}}
        self.bars = {name: [Bars(item, name, rules) for item in self.series]
                     for name in config["periods"]}
        reference = self.coins.index("BTC")
        self.parts = {
            (name, side): [score_parts(item, rows[reference], coin.funding, side)
                           for item, coin in zip(rows, self.series, strict=True)]
            for name, rows in self.bars.items() for side in (1, -1)}

    def signals(self, model: Model) -> Iterator[Signal]:
        for side in SIDES[model.sides]:
            for coin, rows in enumerate(self.parts[model.period, side]):
                before = None
                for bar, parts in enumerate(rows):
                    score = None if parts is None else sum(
                        weight * part for weight, part in zip(model.weights, parts, strict=True))
                    if (score is not None and before is not None
                            and before < model.minimum <= score):
                        yield Signal(coin, bar, side, score)
                    before = score

    def twins(self, model: Model, rule: Mapping[str, Any]) -> Iterator[Signal]:
        """The same signals later in another coin. They use nothing that is not yet known."""
        first = self.bars[model.period][0]
        delay = int(rule["delay_hours"]) * HOUR_MS // (first.size * first.step_ms)
        for item in self.signals(model):
            yield Signal((item.coin + int(rule["coin_offset"])) % len(self.coins),
                         item.bar + delay, item.side, item.score)

    def plan(self, model: Model, signal: Signal) -> LongTradePlan | ShortTradePlan | None:
        """Stop and target from the bar of the signal. None when the coin has no such bar."""
        bars = self.bars[model.period][signal.coin]
        if signal.bar >= len(bars.closes) or not (volatility := bars.atr()[signal.bar]):
            return None
        close, opened = bars.closes[signal.bar], bars.candles[signal.bar].time_ms
        risk = signal.side * float(self.exits["stop_atr14_multiple"]) * volatility
        stop, target = close - risk, close + float(self.exits["target_r_multiple"]) * risk
        if min(stop, target) <= 0:
            return None
        kind = LongTradePlan if signal.side > 0 else ShortTradePlan
        return kind(f"{model.model_id}:{bars.symbol}:{opened}:{signal.side}", bars.symbol,
                    opened + (bars.size - 1) * bars.step_ms, stop, target)


def account(
    market: ScoreMarket, model: Model, signals: Iterator[Signal], about: Mapping[str, Any], *,
    config: Mapping[str, Any], start_ms: int, end_ms: int, risk: RiskConfig,
) -> dict[str, Any]:
    """One virtual account. The higher score gets the place when several coins want it."""
    plans: dict[tuple[int, int], list[Any]] = {}
    scores: dict[str, float] = {}
    for signal in signals:
        if (plan := market.plan(model, signal)) and plan.signal_time_ms >= start_ms:
            plans.setdefault((signal.coin, signal.side), []).append(plan)
            scores[plan.plan_id] = signal.score
    found: list[tuple[float, int, BacktestTrade]] = []
    hours = config["periods"][model.period]["maximum_holding_hours"]
    for (coin, _), rows in sorted(plans.items()):
        series = market.series[coin]
        # Nothing happens before the first signal, so the engine starts at that day.
        first = min(plan.signal_time_ms for plan in rows) // DAY_MS * DAY_MS
        window = run_window(
            series, rows, start_ms=first, end_ms=min(series.end_ms, end_ms),
            cost=config["costs_bps_per_side"], maximum_holding_minutes=hours * 60, risk=risk)
        found += [(-scores[trade.plan_id], coin, trade) for trade in window.trades]
    # choose_trades prefers the earlier row, so each trade is a row and the best comes first.
    found.sort(key=lambda item: item[:2])
    capital = float(config["virtual_equity_usd"])
    taken = league.choose_trades(
        [[trade] for *_, trade in found], capital=capital,
        rules=config["account_rules"]["signals"], order_rules=config["order_rules"]["coins"],
        one_position_per_coin=True)
    return league.account_from_trades(
        {**about, "horizon": horizon(hours * HOUR_MS), "maximumHoldingHours": hours},
        taken, dict(zip(market.coins, market.series, strict=True)), capital=capital,
        start_ms=start_ms, end_ms=end_ms,
        details=lambda trade: {"score": round(scores[trade.plan_id], 1)})


def simulate(
    series: league.Series, config: Mapping[str, Any], *, start_ms: int, end_ms: int,
    risk: RiskConfig,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The accounts of all models, and of their random twins in the same order."""
    market, rows, twins = ScoreMarket(series, config), [], []
    options = {"config": config, "start_ms": start_ms, "end_ms": end_ms, "risk": risk}
    for model in models(config):
        rule = [model.weights, model.minimum, model.period, model.sides, config["exits"]]
        weights = config["weight_sets"][model.weight_set]
        about = {
            "id": model.model_id,
            "name": f"{weights['name']} · {model.minimum:g} 分 · {model.period} · "
                    f"{'多空' if model.sides == 'BOTH' else '只做多'}",
            "candidateId": f"score-{sha256_json(rule)[:12]}",
            "style": "SCORE", "weightSet": model.weight_set, "minimumScore": model.minimum,
            "period": model.period, "sides": model.sides}
        rows.append(account(market, model, market.signals(model), about, **options))
        twins.append(account(market, model, market.twins(model, config["random_twins"]),
                             {**about, "id": f"{model.model_id}-twin"}, **options))
    return rows, twins


def luck(rows: Sequence[Mapping[str, Any]], twins: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """What the random twins reached, and how many models are above all of them."""
    returns = [row["returnPct"] for row in twins]
    best = max(returns)
    return {"twins": len(returns), "bestReturnPct": best,
            "medianReturnPct": round(statistics.median(returns), 4),
            "modelsAboveBest": sum(row["returnPct"] > best for row in rows)}


def review(
    rows: Sequence[Mapping[str, Any]], twins: Sequence[Mapping[str, Any]], *, at_ms: int,
    capital: float, minimum_closed: int,
) -> list[str] | None:
    """The models worth a formal test, judged once at ``at_ms``. None before that time."""
    def value(row: Mapping[str, Any]) -> float | None:
        return next((day["equityUsd"] for day in row["days"] if day["atMs"] == at_ms), None)

    values = {row["id"]: value(row) for row in rows}
    lucky = [value(row) for row in twins]
    if None in values.values() or None in lucky:
        return None
    limit = max(capital, *lucky)

    def related(row: Mapping[str, Any]) -> list[float]:
        same = ("weightSet", "period", "sides")
        return [values[other["id"]] for other in rows
                if other["id"] != row["id"] and all(other[key] == row[key] for key in same)]

    return [row["id"] for row in rows
            if values[row["id"]] > limit
            and sum(trade["exitedAtMs"] <= at_ms for trade in row["closed"]) >= minimum_closed
            and all(other > capital for other in related(row))]
