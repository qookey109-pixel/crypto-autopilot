"""Evaluation of a later generated batch on all Pionex coins.

An earlier plan already lists every trial that was fixed on this history before the
batch, shorts and grids included. Those trials count again here and can never lead.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from crypto_autopilot.research import channel_2140_methods_v0_1 as methods
from crypto_autopilot.research import generated_batch_evaluation_v0_1 as generated
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel


def strategies(proposal: Mapping[str, Any], registry_config: Mapping[str, Any]) -> panel.Strategies:
    count = proposal["candidate_count"]
    earlier = methods.strategies(proposal["earlier_plan"], registry_config)
    batch = tuple(c for members in generated.load_batch(proposal).values() for c in members)
    trials = (*earlier.trials, *batch)
    if len({c.candidate_id for c in trials}) != count["trials_including_earlier_plans"]:
        raise panel.AllCoinEvaluationError("trial count differs from the plan")
    return replace(earlier, trials=trials, selectable=frozenset(c.family for c in batch))


def evaluate(**inputs: Any) -> dict[str, Any]:
    return generated.evaluate_all_coins(strategies=strategies, **inputs)
