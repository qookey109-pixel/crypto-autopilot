"""Offline evaluation of one submitted batch of generated strategies.

Each idea is judged on its own neighbouring parameter sets, and every earlier trial
counts in the overfitting checks. On BTC, ETH and SOL at most one winner of the whole
batch opens the validation year. On all Pionex coins the all-coin evaluation decides.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from crypto_autopilot.backtest import LongTradePlan
from crypto_autopilot.research import fibonacci_pullback_evaluation_v0_1 as pullback
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import strategy_generator_v0_1 as generator
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research import trendline_reversal_v0_1 as trendline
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


def build_all_coin_plans(
    series: shared.SymbolSeries, candidate: StrategyCandidate, rules: Mapping[str, Any]
) -> tuple[LongTradePlan, ...]:
    if candidate.candidate_id.startswith("sg-"):
        return generator.build_plans(series, candidate, rules)
    return trendline.build_plans(series, candidate, rules)


def all_coin_strategies(
    proposal: Mapping[str, Any], registry_config: Mapping[str, Any]
) -> panel.Strategies:
    """The batch and every trial that an earlier plan fixed on this history."""

    count = proposal["candidate_count"]
    generated = tuple(c for members in load_batch(proposal).values() for c in members)
    trials = (
        *panel.panel_candidates(
            {**proposal, "candidate_count": count["registered"]}, registry_config
        ),
        *trendline.reversal_candidates(proposal["earlier_trendline_plan"]),
        *generated,
    )
    if len(trials) != count["trials_including_earlier_plans"]:
        raise panel.AllCoinEvaluationError("trial count differs from the plan")
    return panel.Strategies(
        trials, frozenset(c.family for c in generated), build_all_coin_plans
    )


def evaluate_all_coins(
    *,
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategies: Callable[..., panel.Strategies] = all_coin_strategies,
    **inputs: Any,
) -> dict[str, Any]:
    batch = proposal["generated_batch"]
    # Every generated batch may open the same validation year, so they share one allowance.
    batches = batch["config"]["limits"]["maximum_batches"]
    alpha = float(edge_policy["policy"]["alpha"]) / batches
    report = panel.evaluate(
        proposal=proposal,
        registry_config=registry_config,
        edge_policy={**edge_policy, "policy": {**edge_policy["policy"], "alpha": alpha}},
        strategies=strategies(proposal, registry_config),
        **inputs,
    )
    return {
        **report,
        "schema": "qookey-generated-pionex-batch-evaluation-report-v0.1",
        "batch_sha256": batch["batch_sha256"],
    }
