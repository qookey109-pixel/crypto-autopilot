"""Trade plans for the reversal method shown on the 2140 livestreams.

The rules turn hand-drawn chart lines into fixed ones: a falling line through two
swing highs, a lower low with a higher RSI, and a close above the line. One control
trades the same line without the RSI condition. The control can never be selected.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from crypto_autopilot.backtest import LongTradePlan
from crypto_autopilot.features.structure import _strict_pivot_high, _strict_pivot_low
from crypto_autopilot.research import fibonacci_pullback_evaluation_v0_1 as fibonacci
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.strategy_research_loop import StrategyCandidate, build_candidate_registry
from crypto_autopilot.technical import _rsi_wilder, _true_ranges, _wilder

REVERSAL, CONTROL = "trendline_reversal", "trendline_reversal_control"


def reversal_candidates(proposal: Mapping[str, Any]) -> tuple[StrategyCandidate, ...]:
    count = proposal["candidate_count"]
    total = count["reversal"] + count["control"]
    registry = build_candidate_registry(
        {
            "schema_version": "strategy_research_loop_v0_1",
            "candidate_search": {
                "hard_candidate_cap": total,
                "expected_candidate_count": total,
                "families": [
                    {"id": family, "horizons": proposal["horizons"], "parameter_grid": grid}
                    for family, grid in (
                        (REVERSAL, proposal["parameters"]),
                        (CONTROL, proposal["control_parameters"]),
                    )
                ],
            },
        }
    )
    return registry.candidates


def build_plans(
    series: shared.SymbolSeries, candidate: StrategyCandidate, rules: Mapping[str, Any]
) -> tuple[LongTradePlan, ...]:
    """Buy above the falling line once the low is confirmed. Uses closed bars only."""

    if candidate.family not in (REVERSAL, CONTROL):
        return fibonacci.build_plans(series, candidate, rules)
    bars = shared.INTERVAL_BARS[rules["horizon_intervals"][candidate.horizon]]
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
                signal_time_ms=candles[i].time_ms + (bars - 1) * shared.STEP_MS,
                stop_price=low,
                target_price=close * (first / low) ** extension,
            )
        )
    return tuple(plans)
