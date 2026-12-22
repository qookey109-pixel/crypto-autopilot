"""Offline evaluation of one submitted batch of generated strategies.

Each idea is judged on its own neighbouring parameter sets. At most one winner of
the whole batch opens the validation year, and every earlier trial counts in the
overfitting checks.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from crypto_autopilot.backtest import LongTradePlan
from crypto_autopilot.research import fibonacci_pullback_evaluation_v0_1 as pullback
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import strategy_generator_v0_1 as generator
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.strategy_research_loop import StrategyCandidate


def load_batch(proposal: Mapping[str, Any]) -> dict[str, tuple[StrategyCandidate, ...]]:
    batch = proposal["generated_batch"]
    number = batch["batch"]
    recorded = batch["ledger"]["batches"]
    if len(recorded) < number or recorded[number - 1]["batch_sha256"] != batch["batch_sha256"]:
        raise shared.TrendEvaluationError("the generated batch changed after the proposal")
    generator.verify_ledger(batch["ledger"], batch["config"], batch["budget"])
    groups = generator.submitted_candidates(batch["ledger"], batch["config"], number)
    if sum(map(len, groups.values())) != proposal["candidate_count"]["generated"]:
        raise shared.TrendEvaluationError("candidate count changed after the proposal")
    return groups


def build_plans(
    series: shared.SymbolSeries, candidate: StrategyCandidate, rules: Mapping[str, Any]
) -> tuple[LongTradePlan, ...]:
    if candidate.candidate_id.startswith("sg-"):
        return generator.build_plans(series, candidate, rules)
    return pullback.build_plans(series, candidate, rules)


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
    groups = load_batch(proposal)
    candidates = tuple(c for members in groups.values() for c in members)
    earlier = (
        *price.load_trials(proposal, registry_config),
        *pullback.pullback_candidates(proposal["earlier_pullback_plan"]),
    )
    trials = (*earlier, *candidates)
    if len(trials) != proposal["candidate_count"]["trials_including_earlier_families"]:
        raise shared.TrendEvaluationError("trial count changed after the proposal")
    options = {
        "series": series,
        "proposal": proposal,
        "risk": shared.risk_from_config(strategy_config),
        "plan_builder": build_plans,
        "holding": price.holding_minutes,
    }
    summaries, daily = shared.summarize_update(candidates=candidates, **options)
    ideas = {}
    for idea, members in groups.items():
        rows = {c.candidate_id: summaries[c.candidate_id] for c in members}
        ideas[idea] = {
            "candidates": rows,
            "selection": shared.select_candidate(members, rows, selection_policy),
        }
    winners = [
        idea["selection"]["selected_candidate_id"]
        for idea in ideas.values()
        if idea["selection"]["selected_candidate_id"] is not None
    ]
    chosen = max(winners, key=lambda i: (summaries[i]["worst_fold_return_pct"], i), default=None)
    report: dict[str, Any] = {
        "schema": "qookey-generated-batch-evaluation-report-v0.1",
        "provider": proposal["data"]["provider"],
        "batch_sha256": proposal["generated_batch"]["batch_sha256"],
        "trial_count": len(trials),
        "ideas": ideas,
        "idea_winner_ids": winners,
        "selected_candidate_id": chosen,
        "validation_opened": chosen is not None,
        "validation": None,
        "outcome": "REJECT",
        "authority": {name: False for name in proposal["authority"]},
    }
    if chosen is None:
        return report
    # The overfitting checks need the returns of every earlier trial as well.
    _, earlier_daily = shared.summarize_update(candidates=earlier, **options)
    report["validation"] = shared.validate_selected(
        selected=next(c for c in candidates if c.candidate_id == chosen),
        trials=trials,
        daily={**earlier_daily, **daily},
        edge_policy=edge_policy,
        **options,
    )
    if all(check["passed"] for check in report["validation"].values()):
        report["outcome"] = proposal["acceptance"]["best_possible_outcome"]
    return report
