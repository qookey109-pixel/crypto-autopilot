"""One fixed test of a generated idea on years that did not shape it.

An idea that earned money on Pionex without passing every check is only a lead. This
test trades all of its settings with equal shares on the earlier Binance years, with
the data, costs and checks of the daily breakout test of the same years.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from crypto_autopilot.research import daily_breakout_earlier_years_v0_1 as early
from crypto_autopilot.research import generated_batch_evaluation_v0_1 as generated
from crypto_autopilot.research import strategy_generator_v0_1 as generator
from crypto_autopilot.strategy_research_loop import StrategyCandidate


def members(proposal: Mapping[str, Any]) -> tuple[StrategyCandidate, ...]:
    """The settings of the idea, exactly as the Pionex evaluation traded them."""

    strategy = proposal["strategy"]
    found = generated.load_batch(proposal).get(strategy["idea"], ())
    if len(found) != strategy["settings"]:
        raise early.EarlierYearsError("the settings of the idea changed after the plan")
    return found


def evaluate(*, proposal: Mapping[str, Any], **inputs: Any) -> dict[str, Any]:
    """Run the test once. Nothing is selected from the result."""

    report = early.evaluate(
        proposal=proposal,
        settings=members(proposal),
        build_plans=generator.build_plans,
        **inputs,
    )
    return {
        **report,
        "schema": "qookey-generated-idea-earlier-years-report-v0.1",
        "idea": proposal["strategy"]["idea"],
    }
