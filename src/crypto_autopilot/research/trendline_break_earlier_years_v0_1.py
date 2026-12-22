"""One fixed test of the daily trendline break on years that did not shape the idea.

The 2140 method buys above a falling trendline when the RSI is diverging. On Pionex
its control group, the same trade without the RSI condition, did better than the
method. That was seen only afterwards, so it counts as an idea and not as evidence.
This test trades all four daily settings of the control group with equal shares, on
the data, costs and checks of the daily breakout test of the same years.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from crypto_autopilot.research import daily_breakout_earlier_years_v0_1 as early
from crypto_autopilot.research import trendline_reversal_v0_1 as trendline
from crypto_autopilot.strategy_research_loop import StrategyCandidate


def members(proposal: Mapping[str, Any]) -> tuple[StrategyCandidate, ...]:
    """The daily control settings, exactly as the Pionex evaluation traded them."""

    strategy = proposal["strategy"]
    candidates = trendline.reversal_candidates(proposal["earlier_trendline_plan"])
    group = strategy["family"], strategy["horizon"]
    found = tuple(c for c in candidates if (c.family, c.horizon) == group)
    if len(found) != strategy["settings"]:
        raise early.EarlierYearsError("the number of trendline settings changed after the plan")
    return found


def evaluate(*, proposal: Mapping[str, Any], **inputs: Any) -> dict[str, Any]:
    """Run the test once. Nothing is selected from the result."""

    report = early.evaluate(
        proposal=proposal, settings=members(proposal), build_plans=trendline.build_plans, **inputs
    )
    return {**report, "schema": "qookey-trendline-break-earlier-years-report-v0.1"}
