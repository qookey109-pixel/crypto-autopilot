"""Offline test of the reversal method shown on the 2140 livestreams.

The rules turn hand-drawn chart lines into fixed ones: a falling line through two
swing highs, a lower low with a higher RSI, and a close above the line. A control
group trades the same line without the RSI condition and can never be selected.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from crypto_autopilot.backtest import LongTradePlan
from crypto_autopilot.features.structure import _strict_pivot_high, _strict_pivot_low
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.strategy_research_loop import StrategyCandidate, build_candidate_registry
from crypto_autopilot.technical import _rsi_wilder, _true_ranges, _wilder

REVERSAL, CONTROL = "trendline_reversal", "trendline_reversal_control"


def reversal_candidates(proposal: Mapping[str, Any]) -> tuple[StrategyCandidate, ...]:
    """The same parameter sets on every horizon of the plan. POSITION uses daily bars."""

    grids = ((REVERSAL, proposal["parameters"]), (CONTROL, proposal["control_parameters"]))
    count, horizons = proposal["candidate_count"], proposal["horizons"]
    total = (count["reversal"] + count["control"]) // len(horizons)
    registry = build_candidate_registry(
        {
            "schema_version": "strategy_research_loop_v0_1",
            "candidate_search": {
                "hard_candidate_cap": total,
                "expected_candidate_count": total,
                "families": [
                    {"id": family, "horizons": ["SWING"], "parameter_grid": grid}
                    for family, grid in grids
                ],
            },
        }
    )
    daily = (
        replace(c, candidate_id=f"{c.candidate_id}-1d", horizon="POSITION")
        for c in registry.candidates
    )
    return tuple(c for c in (*registry.candidates, *daily) if c.horizon in horizons)


def build_plans(
    series: shared.SymbolSeries, candidate: StrategyCandidate, rules: Mapping[str, Any]
) -> tuple[LongTradePlan, ...]:
    """Buy above the falling line once the low is confirmed. Uses closed bars only."""

    if candidate.family not in (REVERSAL, CONTROL):
        return price.build_plans(series, candidate, rules)
    bars = series.bars_in(rules["horizon_intervals"][candidate.horizon])
    candles = shared.aggregate(series.candles, bars)
    atr = _wilder(_true_ranges(candles), 14)
    rsi = _rsi_wilder(tuple(c.close for c in candles), 14)
    parameters = dict(candidate.parameters)
    side, extension = int(parameters["swing_bars"]), float(parameters["target_extension"])
    minimum_height = float(rules["minimum_leg_atr14_multiple"])
    highs: list[int] = []
    lows: list[int] = []
    traded: tuple[int, int] | None = None
    plans = []
    for i in range(2 * side, len(candles)):
        # A pivot counts only now, after its right-hand bars have closed.
        pivot = i - side
        if _strict_pivot_high(candles, pivot, side, side):
            highs = [*highs[-1:], pivot]
        if _strict_pivot_low(candles, pivot, side, side):
            lows = [*lows[-1:], pivot]
        if len(highs) < 2 or len(lows) < 2 or not atr[i]:
            continue
        first, second = (candles[n].high for n in highs)
        before, low = (candles[n].low for n in lows)
        if second >= first or low >= before or lows[1] <= highs[1]:
            continue
        if min(c.low for c in candles[lows[1] : i + 1]) < low:
            continue
        if candidate.family == REVERSAL:
            earlier, later = (rsi[n] for n in lows)
            if earlier is None or later is None or later <= earlier:
                continue
        # The line is straight on a log chart, which is how he draws it.
        slope = math.log(second / first) / (highs[1] - highs[0])
        line_at_low, line = (second * math.exp(slope * (n - highs[1])) for n in (lows[1], i))
        close = candles[i].close
        if candles[lows[1]].close > line_at_low or close <= line or traded == tuple(highs):
            continue
        if first - low < minimum_height * atr[i]:
            continue
        traded = (highs[0], highs[1])
        plans.append(
            LongTradePlan(
                plan_id=f"{candidate.candidate_id}:{series.symbol}:{candles[i].time_ms}",
                symbol=series.symbol,
                signal_time_ms=candles[i].time_ms + (bars - 1) * series.step_ms,
                stop_price=low,
                target_price=close * (first / low) ** extension,
            )
        )
    return tuple(plans)


def compare_with_controls(groups: Mapping[str, Mapping[str, Any]], horizon: str) -> dict[str, Any]:
    """Mean yearly return with and without the RSI condition."""

    means = {
        family: [
            statistics.fmean(year)
            for year in zip(
                *(
                    row["fold_return_pct"]
                    for row in groups[f"{family}:{horizon}"]["candidates"].values()
                )
            )
        ]
        for family in (REVERSAL, CONTROL)
    }
    return {
        "mean_return_pct": means,
        "divergence_adds_value": all(r > c for r, c in zip(means[REVERSAL], means[CONTROL])),
    }


def evaluate(
    *, proposal: Mapping[str, Any], registry_config: Mapping[str, Any], **inputs: Any
) -> dict[str, Any]:
    """Run the all-coin evaluation. The earlier trials on this history count as well."""

    count = proposal["candidate_count"]
    earlier = panel.panel_candidates(
        {**proposal, "candidate_count": count["earlier_plan"]}, registry_config
    )
    trials = (*earlier, *reversal_candidates(proposal))
    if len(trials) != count["trials_including_earlier_plan"]:
        raise panel.AllCoinEvaluationError("trial count differs from the plan")
    report = panel.evaluate(
        proposal=proposal,
        registry_config=registry_config,
        strategies=panel.Strategies(trials, frozenset({REVERSAL}), build_plans),
        **inputs,
    )
    return {
        **report,
        "schema": "qookey-trendline-reversal-evaluation-report-v0.1",
        "comparison": {
            horizon: compare_with_controls(report["groups"], horizon)
            for horizon in proposal["horizons"]
        },
    }
