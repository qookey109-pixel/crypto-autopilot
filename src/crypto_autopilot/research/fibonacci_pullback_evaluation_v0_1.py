"""Offline test of whether Fibonacci levels improve an ordinary pullback strategy.

Fibonacci and ordinary retracements trade under the same rules. Only a Fibonacci
candidate can be selected. The ordinary levels are the comparison.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from typing import Any

from crypto_autopilot.backtest import LongTradePlan
from crypto_autopilot.features.structure import _strict_pivot_high, _strict_pivot_low
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.strategy_research_loop import StrategyCandidate, build_candidate_registry
from crypto_autopilot.technical import _true_ranges, _wilder

FIBONACCI, CONTROL = "fibonacci_pullback", "control_pullback"


def pullback_candidates(proposal: Mapping[str, Any]) -> tuple[StrategyCandidate, ...]:
    grid, count = proposal["parameters"], proposal["candidate_count"]
    families = [
        {
            "id": family,
            "horizons": grid["horizons"],
            "parameter_grid": {"retracement": levels, "swing_bars": grid["swing_bars"]},
        }
        for family, levels in (
            (FIBONACCI, grid["fibonacci_retracements"]),
            (CONTROL, grid["control_retracements"]),
        )
    ]
    total = count["fibonacci"] + count["control"]
    registry = build_candidate_registry(
        {
            "schema_version": "strategy_research_loop_v0_1",
            "candidate_search": {
                "hard_candidate_cap": total,
                "expected_candidate_count": total,
                "families": families,
            },
        }
    )
    return registry.candidates


def build_plans(
    series: shared.SymbolSeries, candidate: StrategyCandidate, rules: Mapping[str, Any]
) -> tuple[LongTradePlan, ...]:
    """Buy the first close back above the level. Uses closed bars only."""

    if candidate.family not in (FIBONACCI, CONTROL):
        return price.build_plans(series, candidate, rules)
    bars = shared.INTERVAL_BARS[rules["horizon_intervals"][candidate.horizon]]
    candles = shared.aggregate(series.candles, bars)
    atr = _wilder(_true_ranges(candles), 14)
    parameters = dict(candidate.parameters)
    side, retracement = int(parameters["swing_bars"]), float(parameters["retracement"])
    minimum_leg = float(rules["minimum_leg_atr14_multiple"])
    stop_multiple = float(rules["stop_atr14_multiple"])
    reward = stop_multiple * float(rules["target_r_multiple"])
    swing_low: tuple[int, float] | None = None
    leg: tuple[float, float] | None = None  # (swing low, level)
    plans = []
    for i in range(2 * side, len(candles)):
        volatility, bar = atr[i], candles[i]
        if not volatility:
            continue
        # A pivot counts only now, after its right-hand bars have closed.
        pivot = i - side
        confirmed_high = _strict_pivot_high(candles, pivot, side, side)
        if confirmed_high:
            leg = None
            if swing_low is not None and swing_low[0] < pivot:
                low, high = swing_low[1], candles[pivot].high
                held = all(c.close >= low for c in candles[pivot + 1 : i + 1])
                if held and high - low >= minimum_leg * volatility:
                    leg = (low, high - retracement * (high - low))
        if _strict_pivot_low(candles, pivot, side, side):
            swing_low = (pivot, candles[pivot].low)
        if confirmed_high or leg is None:
            continue
        low, level = leg
        if bar.close < low:
            leg = None
            continue
        if bar.low > level or bar.close <= level:
            continue
        leg = None
        stop = bar.close - stop_multiple * volatility
        if stop <= 0:
            continue
        plans.append(
            LongTradePlan(
                plan_id=f"{candidate.candidate_id}:{series.symbol}:{bar.time_ms}",
                symbol=series.symbol,
                signal_time_ms=bar.time_ms + (bars - 1) * shared.STEP_MS,
                stop_price=stop,
                target_price=bar.close + reward * volatility,
            )
        )
    return tuple(plans)


def compare_levels(
    candidates: Sequence[StrategyCandidate], summaries: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """Mean return of all Fibonacci and all ordinary candidates in each year."""

    means = {
        family: [
            statistics.fmean(year)
            for year in zip(
                *(
                    summaries[c.candidate_id]["fold_return_pct"]
                    for c in candidates
                    if c.family == family
                )
            )
        ]
        for family in (FIBONACCI, CONTROL)
    }
    return {
        "mean_return_pct": means,
        "fibonacci_adds_value": all(f > c for f, c in zip(means[FIBONACCI], means[CONTROL])),
    }


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    selection_policy: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    if [s.symbol for s in series] != proposal["data"]["symbols"]:
        raise shared.TrendEvaluationError("symbols differ from the proposal")
    risk = shared.risk_from_config(strategy_config)
    candidates = pullback_candidates(proposal)
    options = {
        "series": series,
        "proposal": proposal,
        "risk": risk,
        "plan_builder": build_plans,
        "holding": price.holding_minutes,
    }
    summaries, daily = shared.summarize_update(candidates=candidates, **options)
    fibonacci = [c for c in candidates if c.family == FIBONACCI]
    selection = shared.select_candidate(
        fibonacci, {c.candidate_id: summaries[c.candidate_id] for c in fibonacci}, selection_policy
    )
    selected = selection["selected_candidate_id"]
    report: dict[str, Any] = {
        "schema": "qookey-fibonacci-pullback-evaluation-report-v0.1",
        "provider": proposal["data"]["provider"],
        "candidates": {
            c.candidate_id: {"family": c.family, **summaries[c.candidate_id]} for c in candidates
        },
        "selection": selection,
        "comparison": compare_levels(candidates, summaries),
        "validation_opened": selected is not None,
        "validation": None,
        "outcome": "REJECT",
        "authority": {name: False for name in proposal["authority"]},
    }
    if selected is None:
        return report
    # The overfitting checks need the returns of every earlier trial as well.
    earlier = price.load_trials(proposal, registry_config)
    trials = (*earlier, *candidates)
    if len(trials) != proposal["candidate_count"]["trials_including_earlier_families"]:
        raise shared.TrendEvaluationError("trial count changed after the proposal")
    _, earlier_daily = shared.summarize_update(candidates=earlier, **options)
    report["validation"] = shared.validate_selected(
        selected=next(c for c in candidates if c.candidate_id == selected),
        trials=trials,
        daily={**earlier_daily, **daily},
        edge_policy=edge_policy,
        **options,
    )
    if all(check["passed"] for check in report["validation"].values()):
        report["outcome"] = proposal["acceptance"]["best_possible_outcome"]
    return report
