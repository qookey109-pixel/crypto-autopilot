"""Say which plan fits one coin at its latest closed bar.

Where the finished strategies were compared per market situation, the plan comes from
the strategy that fits the present one. Elsewhere it is what the strategy router finds,
which was never tested. This is a display. No strategy has passed validation, so a plan
here is never an order, a Paper input or evidence about a strategy.
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from crypto_autopilot.features.regime import MarketRegimeSnapshot
from crypto_autopilot.features.structure import (
    MarketStructureSnapshot,
    build_market_structure_series,
)
from crypto_autopilot.historical import (
    INTERVAL_ALIGNMENT_OFFSET_MS,
    INTERVAL_MS,
    audit_candles,
)
from crypto_autopilot.models import Candle
from crypto_autopilot.opportunity_engine import (
    DailyOpportunityPolicy,
    rank_daily_opportunities,
)
from crypto_autopilot.strategy_router import StrategyRouterPolicy, route_strategy_families
from crypto_autopilot.technical import TechnicalSnapshot, build_technical_series
from crypto_autopilot.universe import UniverseCandidate

DAY_MS = 86_400_000
CHART_BARS = 90
RANGE_BARS = 20
RANGE_FAMILIES = frozenset({"LOW_VOLATILITY_RANGE", "MEAN_REVERSION"})


@dataclass(frozen=True, slots=True)
class PlanRules:
    minimum_closed_bars: int
    regime_max_age_ms: int
    stop_atr: float
    target_r: float
    family_order: tuple[str, ...]

    @classmethod
    def from_config(cls, config: Mapping) -> PlanRules:
        rules = config["rules"]
        return cls(
            minimum_closed_bars=int(rules["minimum_closed_bars"]),
            regime_max_age_ms=int(rules["regime_max_age_hours"]) * 3_600_000,
            stop_atr=float(rules["stop_atr14_multiple"]),
            target_r=float(rules["target_r_multiple"]),
            family_order=tuple(rules["family_order"]),
        )


def last_close_ms(interval: str, now_ms: int) -> int:
    """Return when the latest finished bar of this interval closed."""
    offset = INTERVAL_ALIGNMENT_OFFSET_MS.get(interval, 0)
    return (now_ms - offset) // INTERVAL_MS[interval] * INTERVAL_MS[interval] + offset


def weekly_from_daily(daily: Sequence[Candle]) -> tuple[Candle, ...]:
    """Join complete Monday-to-Sunday UTC weeks. A week with a missing day is left out."""
    week_ms = INTERVAL_MS["1W"]
    weeks: dict[int, list[Candle]] = {}
    for candle in daily:
        weeks.setdefault(last_close_ms("1W", candle.time_ms), []).append(candle)
    return tuple(
        Candle(
            time_ms=start,
            open=days[0].open,
            high=max(day.high for day in days),
            low=min(day.low for day in days),
            close=days[-1].close,
            volume=math.fsum(day.volume for day in days),
        )
        for start, days in sorted(weeks.items())
        if [day.time_ms for day in days] == list(range(start, start + week_ms, DAY_MS))
    )


def usable_candles(
    candles: Sequence[Candle], interval: str, *, now_ms: int, not_before_ms: int | None = None,
) -> tuple[Candle, ...]:
    """Return the latest unbroken run of valid closed candles. Nothing is filled in."""
    step = INTERVAL_MS[interval]
    closed = [
        candle for candle in sorted(candles, key=lambda item: item.time_ms)
        if candle.time_ms + step <= now_ms
        and (not_before_ms is None or candle.time_ms >= not_before_ms)
    ]
    start = len(closed)
    while start > 0 and audit_candles(closed[start - 1:start + 1], interval).ok:
        start -= 1
    return tuple(closed[start:])


def _significant(value: float | None, digits: int = 7) -> float | None:
    return None if value is None else float(f"{value:.{digits}g}")


def _levels(
    family: str, direction: str, technical: TechnicalSnapshot, rules: PlanRules,
) -> dict[str, float] | None:
    """Return the tested exit rules as prices, or nothing when a price is impossible."""
    assert technical.atr14 is not None and technical.bollinger_mid is not None
    sign = 1 if direction == "LONG" else -1
    entry = technical.close
    risk = rules.stop_atr * technical.atr14
    stop = entry - sign * risk
    target = (technical.bollinger_mid if family in RANGE_FAMILIES
              else entry + sign * rules.target_r * risk)
    reward = sign * (target - entry)
    if min(stop, target, risk, reward) <= 0:
        return None
    return {
        "entry": _significant(entry),
        "stop": _significant(stop),
        "target": _significant(target),
        "rewardRisk": round(reward / risk, 2),
    }


def _facts(
    technical: TechnicalSnapshot, structure: MarketStructureSnapshot, bias: str,
) -> dict[str, object]:
    return {
        "bias": bias,
        "ema20": _significant(technical.ema20),
        "ema50": _significant(technical.ema50),
        "ema200": _significant(technical.ema200),
        "ema20SlopeAtr": _significant(technical.ema20_slope_atr, 3),
        "macdHistogram": _significant(technical.macd_histogram, 4),
        "rsi14": _significant(technical.rsi14, 4),
        "bollingerPosition": _significant(technical.bollinger_position, 3),
        "volumeRatio": _significant(technical.volume_ratio, 3),
        "atrFraction": _significant(technical.atr14_fraction, 3),
        "structure": structure.market_structure_state,
    }


def _wait(reason: str) -> dict[str, object]:
    return {"status": "WAIT", "reason": reason}


def regime_usable(
    regime: MarketRegimeSnapshot | None, *, now_ms: int, rules: PlanRules,
) -> bool:
    return (regime is not None and regime.ready
            and 0 <= now_ms - regime.available_at_ms <= rules.regime_max_age_ms)


def _plan(
    technical: TechnicalSnapshot,
    structure: MarketStructureSnapshot,
    regime: MarketRegimeSnapshot | None,
    *,
    crypto: bool,
    quote_amount: float,
    spread_bps: float | None,
    now_ms: int,
    rules: PlanRules,
) -> tuple[dict[str, object], str]:
    if spread_bps is None or quote_amount <= 0:
        return _wait("NO_ACTIVITY"), "UNAVAILABLE"
    if crypto:
        if not regime_usable(regime, now_ms=now_ms, rules=rules):
            return _wait("REGIME_UNAVAILABLE"), "UNAVAILABLE"
    else:
        # The regime describes the crypto market, so it says nothing about a stock token.
        regime = MarketRegimeSnapshot(
            technical.bar_time_ms, technical.available_at_ms,
            None, None, None, None, None, None, 0, 0, 0, "NOT_APPLICABLE")
    symbol = "COIN"
    opportunity = rank_daily_opportunities(
        (UniverseCandidate(symbol, quote_amount, spread_bps, technical.close, 0),),
        {symbol: technical},
        regime,
        as_of_ms=now_ms,
        policy=DailyOpportunityPolicy(require_ready_regime=crypto),
    ).evaluated[0]
    if opportunity.reasons == ("liquidity_or_spread_gate_failed",):
        return _wait("SPREAD_TOO_WIDE"), "UNAVAILABLE"
    decision = route_strategy_families(
        opportunity, technical, regime, structure, as_of_ms=now_ms,
        policy=StrategyRouterPolicy(require_ready_regime=crypto),
    )
    if not decision.matches:
        return _wait("NO_SETUP"), opportunity.bias
    if len({match.direction for match in decision.matches}) > 1:
        return _wait("CONFLICTING_SETUPS"), opportunity.bias
    matches = sorted(decision.matches, key=lambda item: rules.family_order.index(item.family))
    first = matches[0]
    levels = _levels(first.family, first.direction, technical, rules)
    if levels is None:
        return _wait("LEVELS_NOT_POSSIBLE"), opportunity.bias
    return {
        "status": "PLAN",
        "family": first.family,
        "direction": first.direction,
        **levels,
        "alsoMatches": [match.family for match in matches[1:]],
        "conditions": list(first.reasons),
    }, opportunity.bias


def _fitting_plan(fit: Mapping) -> dict[str, object]:
    """Return the running trade of the strategy that fits, or the reason for waiting."""
    if fit["strategy"] is None:
        return _wait("NONE_FITS")
    signal = next((item for item in fit["signals"]
                   if item["strategy"] == fit["strategy"] and item["chosenThen"]), None)
    if signal is None:
        return {**_wait("NO_SIGNAL"), "strategy": fit["strategy"]}
    entry, stop, target = (signal[name] for name in ("entry", "stop", "target"))
    return {
        "status": "PLAN",
        "strategy": signal["strategy"],
        "direction": signal["direction"],
        "entry": _significant(entry),
        "stop": _significant(stop),
        "target": _significant(target),
        "rewardRisk": round((target - entry) / (entry - stop), 2),
        "barsAgo": signal["barsAgo"],
    }


def evaluate_period(
    candles: Sequence[Candle],
    interval: str,
    *,
    regime: MarketRegimeSnapshot | None,
    crypto: bool,
    quote_amount: float,
    spread_bps: float | None,
    now_ms: int,
    rules: PlanRules,
    fit: Mapping | None = None,
) -> dict[str, object]:
    """Describe one coin and period from candles that ``usable_candles`` returned.

    ``fit`` is the answer of ``strategy_fit_v0_1.describe`` for the same candles. It
    replaces the plan of the router, which stays in use where no comparison exists.
    """
    if not candles:
        return {"status": "NO_DATA", "bars": 0, "barCloseMs": None}
    technical = build_technical_series(candles, interval)
    structure = build_market_structure_series(candles, interval, technical_series=technical)
    last = technical[-1]
    if len(candles) < rules.minimum_closed_bars:
        result: dict[str, object] = {"status": "SHORT_HISTORY"}
    elif (not last.ready_v0_2
          or last_close_ms(interval, now_ms) - last.available_at_ms > INTERVAL_MS[interval]):
        result = _wait("NO_ACTIVITY")
    else:
        result, bias = _plan(
            last, structure[-1], regime, crypto=crypto, quote_amount=quote_amount,
            spread_bps=spread_bps, now_ms=now_ms, rules=rules)
        if (fit and fit["reason"] in ("FITS", "NONE_FITS")
                and result.get("reason") not in ("NO_ACTIVITY", "SPREAD_TOO_WIDE")):
            result = _fitting_plan(fit)
        recent = candles[-RANGE_BARS:]
        result["facts"] = _facts(last, structure[-1], bias)
        result["range"] = {
            "high": _significant(max(candle.high for candle in recent)),
            "low": _significant(min(candle.low for candle in recent)),
        }
    if fit:
        result["fit"] = fit
    result["bars"] = len(candles)
    result["barCloseMs"] = last.available_at_ms
    result["candles"] = [
        [c.time_ms, *(_significant(v) for v in (c.open, c.high, c.low, c.close))]
        for c in candles[-CHART_BARS:]
    ]
    result["ema20"] = [_significant(item.ema20) for item in technical[-CHART_BARS:]]
    result["ema50"] = [_significant(item.ema50) for item in technical[-CHART_BARS:]]
    return result


def chart_bars(candles: Sequence[Candle], interval: str) -> dict[str, object]:
    """Return the bars for the chart page. They are unbroken, so one start time is enough."""
    return {
        "startMs": candles[0].time_ms,
        "stepMs": INTERVAL_MS[interval],
        "bars": [
            [*(_significant(v) for v in (c.open, c.high, c.low, c.close)), _significant(c.volume, 4)]
            for c in candles
        ],
    }


def summary(period: Mapping[str, object]) -> dict[str, object]:
    """Keep what the coin list needs. The rest stays in the coin's own file."""
    keys = ("status", "reason", "family", "strategy", "direction", "entry", "stop", "target",
            "rewardRisk", "barsAgo", "bars", "barCloseMs", "checkedCloseMs")
    output = {key: period[key] for key in keys if key in period}
    if situation := period.get("fit", {}).get("situation"):
        output["situation"] = situation
    return output


def chart_candles(chart: Mapping) -> tuple[Candle, ...]:
    """Read back the bars that ``chart_bars`` stored."""
    return tuple(
        Candle(chart["startMs"] + i * chart["stepMs"], *bar) for i, bar in enumerate(chart["bars"]))


def coin_file_name(base: str) -> str:
    """Return a file name that is safe in a URL, also for names in Chinese."""
    if re.fullmatch(r"[A-Za-z0-9]+", base):
        return base
    return "-".join(["u", *(f"{ord(character):x}" for character in base)])


def due_periods(
    coins: Sequence[tuple[str, Mapping[str, Mapping]]],
    periods: Mapping[str, str],
    *,
    now_ms: int,
    hourly_coins: int,
    other_hourly_bars: int,
    missing_retry_ms: int,
    regime_ready: bool = False,
) -> list[tuple[str, str]]:
    """List (coin, period) reads that are due, the most overdue first.

    ``coins`` is ordered by turnover. The most traded coins get a new 1H plan every
    hour, the others every few hours. Equal delays go to the more traded coin. With
    ``regime_ready``, plans that were held back for want of a market state come last.
    """
    due = []
    for rank, (base, stored) in enumerate(coins):
        for period, interval in periods.items():
            expected = last_close_ms(interval, now_ms)
            previous = stored.get(period)
            if previous is None:
                due.append((-math.inf, rank, base, period))
                continue
            step = INTERVAL_MS[interval]
            if period == "1H" and rank >= hourly_coins:
                step *= other_hourly_bars
            if previous["status"] == "NO_DATA":
                step = max(step, missing_retry_ms)
            overdue = (expected - previous["checkedCloseMs"]) / step
            if overdue >= 1:
                due.append((-overdue, rank, base, period))
            elif regime_ready and previous.get("reason") == "REGIME_UNAVAILABLE":
                due.append((0, rank, base, period))
    order = {period: index for index, period in enumerate(periods)}
    due.sort(key=lambda item: (item[0], item[1], order[item[3]]))
    return [(base, period) for _, _, base, period in due]
