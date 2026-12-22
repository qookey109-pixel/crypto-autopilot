"""Offline test of two more methods from the 2140 livestreams.

The first sells short when a break above the last swing high fails. The second runs
a bounded grid inside a sideways range. Each has a control group that can never be
selected: shorts without the failed break, and plain buying inside the same range.
"""

from __future__ import annotations

import math
import statistics
from bisect import bisect_right
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from typing import Any

from crypto_autopilot.backtest import LongTradePlan
from crypto_autopilot.features.structure import _strict_pivot_high
from crypto_autopilot.research import generated_batch_evaluation_v0_1 as generated
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.short_and_grid_windows_v0_1 import (
    GridPlan,
    Plan,
    ShortTradePlan,
    run_window,
)
from crypto_autopilot.strategy_research_loop import StrategyCandidate, build_candidate_registry
from crypto_autopilot.technical import _true_ranges, _wilder

SHORT, SHORT_CONTROL = "failed_breakout_short", "failed_breakout_short_control"
GRID, GRID_CONTROL = "range_grid", "range_grid_control"
CONTROLS = {SHORT: SHORT_CONTROL, GRID: GRID_CONTROL}


def method_candidates(proposal: Mapping[str, Any]) -> tuple[StrategyCandidate, ...]:
    """Every method and its control with the same parameters, on 4H and daily bars."""

    grids = proposal["parameters"]
    families = [
        {"id": family, "horizons": ["SWING"], "parameter_grid": grids[method]}
        for method, control in CONTROLS.items()
        for family in (method, control)
    ]
    count = proposal["candidate_count"]["methods"] // len(proposal["horizons"])
    registry = build_candidate_registry(
        {
            "schema_version": "strategy_research_loop_v0_1",
            "candidate_search": {
                "hard_candidate_cap": count,
                "expected_candidate_count": count,
                "families": families,
            },
        }
    )
    daily = (
        replace(c, candidate_id=f"{c.candidate_id}-1d", horizon="POSITION")
        for c in registry.candidates
    )
    return tuple(c for c in (*registry.candidates, *daily) if c.horizon in proposal["horizons"])


def _short_plans(
    series: shared.SymbolSeries, candidate: StrategyCandidate, rules: Mapping[str, Any]
) -> tuple[ShortTradePlan, ...]:
    """Sell when price is back under the last swing high. One signal for each high.

    The method needs a close above the high first. The control takes a candle that
    only reached above it.
    """

    bars = series.bars_in(rules["horizon_intervals"][candidate.horizon])
    candles = shared.aggregate(series.candles, bars)
    atr = _wilder(_true_ranges(candles), 14)
    parameters = dict(candidate.parameters)
    side, extension = int(parameters["swing_bars"]), float(parameters["target_extension"])
    limit = int(rules["maximum_bars_above_level"])
    minimum_height = float(rules["minimum_range_atr14_multiple"])
    level_at = broken = newest = None
    plans = []
    for i in range(2 * side, len(candles)):
        # A swing high counts only now, after its right-hand bars have closed.
        if _strict_pivot_high(candles, i - side, side, side):
            newest = i - side
        if broken is None and newest is not None:
            # A broken level stays in use until the break has failed or held.
            level_at, newest = newest, None
            if any(c.close > candles[level_at].high for c in candles[level_at + 1 : i]):
                level_at = None
        if level_at is None:
            continue
        level, candle = candles[level_at].high, candles[i]
        if broken is None and candle.close > level:
            if candidate.family == SHORT:
                broken = i
            else:
                level_at = None
            continue
        if candidate.family == SHORT:
            if broken is None:
                continue
            if i - broken > limit:
                level_at = broken = None
                continue
            if candle.close >= level:
                continue
            start = broken
        elif candle.high > level > candle.close:
            start = i
        else:
            continue
        low = min(c.low for c in candles[level_at + 1 : start + 1])
        peak = max(c.high for c in candles[start : i + 1])
        level_at = broken = None
        if not atr[i] or level - low < minimum_height * atr[i]:
            continue
        plans.append(
            ShortTradePlan(
                plan_id=f"{candidate.candidate_id}:{series.symbol}:{candle.time_ms}",
                symbol=series.symbol,
                signal_time_ms=candle.time_ms + (bars - 1) * series.step_ms,
                stop_price=peak,
                target_price=level * (low / level) ** extension,
            )
        )
    return tuple(plans)


def _rolling(values: Sequence[float], size: int, pick: Callable[..., float]) -> list[float]:
    """The highest or lowest of the last `size` values. Shorter at the start."""

    kept: deque[int] = deque()
    output = []
    for i, value in enumerate(values):
        while kept and pick(values[kept[-1]], value) == value:
            kept.pop()
        kept.append(i)
        if kept[0] <= i - size:
            kept.popleft()
        output.append(values[kept[0]])
    return output


def _grid_plans(
    series: shared.SymbolSeries, candidate: StrategyCandidate, rules: Mapping[str, Any]
) -> tuple[Plan, ...]:
    """Start when the last bars become a sideways range that is wide enough to trade."""

    bars = series.bars_in(rules["horizon_intervals"][candidate.horizon])
    candles = shared.aggregate(series.candles, bars)
    small = shared.aggregate(series.candles, series.bars_in("4h"))
    atr, opens = _wilder(_true_ranges(small), 14), [c.time_ms for c in small]
    parameters = dict(candidate.parameters)
    window, cells = int(parameters["range_bars"]), int(parameters["cells"])
    edge = float(rules["range_edge_fraction"])
    half = window // 2
    highs = _rolling([math.log(c.high) for c in candles], half, max)
    lows = _rolling([math.log(c.low) for c in candles], half, min)
    before, plans = False, []
    for i in range(2 * half - 1, len(candles)):
        # Both halves of the window must come close to its top and close to its bottom.
        tops, bottoms = (highs[i - half], highs[i]), (lows[i - half], lows[i])
        top, bottom = max(tops), min(bottoms)
        margin = edge * (top - bottom)
        now = min(tops) >= top - margin and max(bottoms) <= bottom + margin
        started, before = now and not before, now
        if not started:
            continue
        signal_ms = candles[i].time_ms + (bars - 1) * series.step_ms
        noise = atr[bisect_right(opens, signal_ms) - 1]
        step = (top - bottom) / cells
        close = candles[i].close
        smallest = max(
            math.log1p(float(rules["minimum_cell_pct"]) / 100),
            float(rules["minimum_cell_4h_atr14_multiple"]) * (noise or math.inf) / close,
        )
        if step < smallest:
            continue
        name = f"{candidate.candidate_id}:{series.symbol}:{candles[i].time_ms}"
        stop = math.exp(bottom - step)
        if candidate.family == GRID:
            lines = tuple(math.exp(bottom + n * step) for n in range(cells + 1))
            plans.append(GridPlan(name, series.symbol, signal_ms, lines, stop))
        else:
            plans.append(LongTradePlan(name, series.symbol, signal_ms, stop, math.exp(top)))
    return tuple(plans)


def build_plans(
    series: shared.SymbolSeries, candidate: StrategyCandidate, rules: Mapping[str, Any]
) -> tuple[Plan, ...]:
    """Turn one candidate into plans that use closed bars only."""

    if candidate.family in (SHORT, SHORT_CONTROL):
        return _short_plans(series, candidate, rules)
    if candidate.family in (GRID, GRID_CONTROL):
        return _grid_plans(series, candidate, rules)
    return generated.build_all_coin_plans(series, candidate, rules)


def compare_with_control(
    groups: Mapping[str, Mapping[str, Any]], method: str, horizon: str
) -> dict[str, Any]:
    """Mean yearly return of a method and of its control."""

    means = {}
    for name, family in (("method", method), ("control", CONTROLS[method])):
        rows = groups[f"{family}:{horizon}"]["candidates"].values()
        means[name] = [statistics.fmean(y) for y in zip(*(r["fold_return_pct"] for r in rows))]
    return {
        "mean_return_pct": means,
        "better_than_control": all(m > c for m, c in zip(means["method"], means["control"])),
    }


def strategies(proposal: Mapping[str, Any], registry_config: Mapping[str, Any]) -> panel.Strategies:
    """Both methods and every trial that an earlier plan fixed on this history."""

    count = proposal["candidate_count"]
    earlier = generated.all_coin_strategies(proposal, registry_config).trials
    trials = (*earlier, *method_candidates(proposal))
    if len(trials) != count["all_trials"]:
        raise panel.AllCoinEvaluationError("trial count differs from the plan")
    return panel.Strategies(trials, frozenset(CONTROLS), build_plans, run_window=run_window)


def evaluate(
    *,
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    **inputs: Any,
) -> dict[str, Any]:
    # Earlier plans may have opened the same validation year.
    share = float(proposal["acceptance"]["error_allowance_share"])
    alpha = float(edge_policy["policy"]["alpha"]) * share
    report = panel.evaluate(
        proposal=proposal,
        registry_config=registry_config,
        edge_policy={**edge_policy, "policy": {**edge_policy["policy"], "alpha": alpha}},
        strategies=strategies(proposal, registry_config),
        **inputs,
    )
    return {
        **report,
        "schema": "qookey-channel-2140-methods-evaluation-report-v0.1",
        "comparison": {
            f"{method}:{horizon}": compare_with_control(report["groups"], method, horizon)
            for method in CONTROLS
            for horizon in proposal["horizons"]
        },
    }
