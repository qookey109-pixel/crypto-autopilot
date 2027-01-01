"""Feedback from synthetic results against disposable Git remotes. No network access."""
from __future__ import annotations

import copy
import json
import statistics
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_strategy_feedback_v0_1 as runner  # noqa: E402
import test_market_state_selection_v0_1 as market_state_path  # noqa: E402
import test_paper_risk_entries_v0_1 as paper_path  # noqa: E402
import test_research_traders_v0_1 as trader_path  # noqa: E402

from crypto_autopilot.lineage import sha256_bytes  # noqa: E402
from crypto_autopilot.research import channel_2140_methods_v0_1 as channel  # noqa: E402
from crypto_autopilot.research import coin_rotation_v0_1 as rotation  # noqa: E402
from crypto_autopilot.research import daily_breakout_earlier_years_v0_1 as earlier  # noqa: E402
from crypto_autopilot.research import fibonacci_pullback_evaluation_v0_1 as pullback  # noqa: E402
from crypto_autopilot.research import generated_batch_evaluation_v0_1 as batches  # noqa: E402
from crypto_autopilot.research import generated_idea_earlier_years_v0_1 as idea_years  # noqa: E402
from crypto_autopilot.research import hedged_funding_v0_1 as hedged  # noqa: E402
from crypto_autopilot.research import later_generated_batch_evaluation_v0_1 as later  # noqa: E402
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as all_coins  # noqa: E402
from crypto_autopilot.research import fixed_risk_pullback_v0_1 as small_risk  # noqa: E402
from crypto_autopilot.research import high_risk_contracts_v0_1 as high_risk  # noqa: E402
from crypto_autopilot.research import score_models_v0_1 as score_models  # noqa: E402
from crypto_autopilot.research import strategy_feedback_v0_1 as feedback  # noqa: E402
from crypto_autopilot.research import strategy_generator_v0_1 as generator  # noqa: E402
from crypto_autopilot.research import trend_family_evaluation_v0_1 as trend  # noqa: E402
from crypto_autopilot.research import venue_funding_gap_v0_1 as venue_gap  # noqa: E402
from crypto_autopilot.research import (  # noqa: E402
    trendline_break_earlier_years_v0_1 as trendline_break,
)
from crypto_autopilot.research import trendline_reversal_v0_1 as reversal  # noqa: E402
from crypto_autopilot.strategy_research_loop import build_candidate_registry  # noqa: E402

TREND_PLAN = "config/trend_family_historical_evaluation_proposal_v0_1.json"
FAMILIES_PLAN = "config/price_family_historical_evaluation_v0_2.json"
PULLBACK_PLAN = "config/fibonacci_pullback_research_plan_v0_1.json"
COIN_PLAN = "config/pionex_all_coin_evaluation_plan_v0_1.json"
REVERSAL_PLAN = "config/trendline_reversal_evaluation_plan_v0_1.json"
COIN_BATCH_PLAN = "config/generated_pionex_batch_1_evaluation_v0_1.json"
SECOND_BATCH_PLAN = "config/generated_pionex_batch_2_evaluation_v0_1.json"
EARLIER_PLAN = "config/daily_breakout_earlier_years_plan_v0_1.json"
BREAK_PLAN = "config/trendline_break_earlier_years_plan_v0_1.json"
THRUST_PLAN = "config/volume_thrust_earlier_years_plan_v0_1.json"
ROTATION_PLAN = "config/coin_rotation_plan_v0_1.json"
LONG_SHORT_PLAN = "config/coin_long_short_plan_v0_1.json"
FUNDING_RANK_PLAN = "config/funding_rank_plan_v0_1.json"
LEARNED_RANK_PLAN = "config/learned_rank_plan_v0_1.json"
LATER_YEARS_PLAN = "config/learned_rank_later_years_plan_v0_1.json"
NEW_LISTING_PLAN = "config/new_listing_short_plan_v0_1.json"
ORDER_FLOW_PLAN = "config/order_flow_rank_plan_v0_1.json"
CRASH_REBOUND_PLAN = "config/crash_rebound_plan_v0_1.json"
SCORE_HISTORY_PLAN = "config/score_models_history_plan_v0_1.json"
LOW_VOLUME_PLAN = "config/low_volume_reversal_plan_v0_1.json"
DYNAMIC_GRID_PLAN = "config/dynamic_grid_plan_v0_1.json"
TREND_ENSEMBLE_PLAN = "config/trend_ensemble_plan_v0_1.json"
HEDGED_PLAN = "config/hedged_funding_plan_v0_1.json"
FUNDING_PORTFOLIO_PLAN = "config/funding_portfolio_earlier_years_plan_v0_1.json"
HEDGED_FORWARD_PLAN = "config/hedged_funding_forward_plan_v0_1.json"
VENUE_GAP_PLAN = "config/venue_funding_gap_plan_v0_1.json"
CHANNEL_PLAN = "config/channel_2140_methods_evaluation_plan_v0_1.json"
STATE_PLAN = "config/market_state_strategy_selection_plan_v0_1.json"
SETTINGS = runner.load(runner.CONFIG)
POLICY = runner.load("config/zec_strategy_v0_3_selection_policy_v0_1.json")
PAPER_POLICY = runner.load("config/strategy_research_loop_v0_1.json")["paper_performance_audit"]
REGISTRY = build_candidate_registry(runner.load("config/strategy_research_loop_v0_1.json"))
SHA = "a" * 40
LOSING, FLAT = [-30.0, -20.0, -25.0], [-5.0, 2.0, -1.0]


def members(family: str) -> list:
    return [c for c in REGISTRY.candidates if c.family == family]


def family_result(family: str, returns, *, trades=(40, 40, 40), validation=None,
                  candidates=None) -> dict:
    """A consistent result for one family. `returns` gives three yearly returns."""

    rows, candidates = {}, candidates or members(family)
    for candidate in candidates:
        years = list(returns(candidate))
        rows[candidate.candidate_id] = {
            "horizon": candidate.horizon, "parameters": dict(candidate.parameters),
            "fold_return_pct": years, "worst_fold_return_pct": min(years),
            "median_fold_return_pct": statistics.median(years), "worst_fold_drawdown_pct": 5.0,
            "fold_trades": list(trades)[:len(years)], "total_trades": sum(trades),
            "rejected_plans": {},
        }
    selection = trend.select_candidate(candidates, rows, POLICY)
    opened = selection["selected_candidate_id"] is not None
    passed = opened and all(c["passed"] for c in validation.values())
    return {"candidates": rows, "selection": selection, "validation_opened": opened,
            "validation": validation if opened else None,
            "outcome": "STAGE_TWO_REVIEW" if passed else "REJECT"}


def report(result: dict, *, run_id: str = "1", plan: str = TREND_PLAN) -> dict:
    head = ({"schema": feedback.TREND_REPORT, **result} if plan == TREND_PLAN
            else {"schema": feedback.FAMILIES_REPORT, "families": result})
    return {**head, "run": {"run_id": run_id, "main_sha": SHA, "plan": plan}}


def like_the_first_run(candidate) -> list[float]:
    """Intraday always loses. One 4h candidate stands out and its neighbours do not."""

    if candidate.horizon == "INTRADAY":
        return LOSING
    if candidate.horizon == "MULTIDAY":
        return FLAT
    peak = {"confirmation_bars": 2, "fast_window": 10, "slow_window": 50}
    return [4.0, 3.3, 3.7] if dict(candidate.parameters) == peak else [0.2, 3.0, 2.5]


def check(verdict: str, stress: float) -> dict:
    passed = verdict == "PASS" and stress > 0
    return {"edge": {"verdict": verdict, "reasons": ["pbo_above_maximum"]},
            "base_return_pct": stress + 1, "stress_return_pct": stress, "passed": passed}


def costs(before: float, after: float) -> dict:
    return {"result_before_costs_usd": before, "net_result_usd": after}


def pullback_report(fibonacci: list[float], ordinary: list[float]) -> dict:
    tested = pullback.pullback_candidates(runner.load(PULLBACK_PLAN))
    own, other = (
        family_result(name, lambda c, years=years: years,
                      candidates=[c for c in tested if c.family == name])
        for name, years in ((pullback.FIBONACCI, fibonacci), (pullback.CONTROL, ordinary)))
    rows = {**own["candidates"], **other["candidates"]}
    return {**own, "schema": feedback.PULLBACK_REPORT, "candidates": rows,
            "comparison": pullback.compare_levels(tested, rows),
            "run": {"run_id": "5", "main_sha": SHA, "plan": PULLBACK_PLAN}}


def state_report(returns=(-3.0, 1.0), *, single=0.5, percentile=40.0, choice="some-candidate",
                 cost=lambda c: costs(-5.0, -9.0), up=(2.0, 2.0, 2.0), validation=None) -> dict:
    """A result of the method that picks a strategy by market state."""

    rows = {c.candidate_id: {
        "family": c.family, "horizon": c.horizon, "parameters": dict(c.parameters),
        "cost_breakdown": cost(c),
        "by_market_state": {"UP": {"return_pct": list(up), "trades": [40, 40, 40]},
                            "DOWN": {"return_pct": LOSING, "trades": [40, 40, 40]}},
    } for c in REGISTRY.candidates if c.family in ("trend_following", "breakout")}
    steps = [{"choice": {"UP": choice, "DOWN": None}, "return_pct": value,
              "best_single_return_pct": single} for value in returns]
    gates = {"beats_cash": sum(returns) > 0,
             "beats_best_single_candidate": sum(returns) > single * len(returns),
             "beats_shifted_labels": percentile >= 95}
    passed = all(gates.values()) and all(c["passed"] for c in (validation or {}).values())
    return {"schema": feedback.SELECTION_REPORT, "candidates": rows, "walk_forward": steps,
            "shift_percentile": percentile, "gates": gates,
            "validation_opened": all(gates.values()), "validation": validation,
            "outcome": "FORWARD_SHADOW_REVIEW" if passed else "REJECT",
            "run": {"run_id": "4", "main_sha": SHA, "plan": STATE_PLAN}}


def coin_report(returns: dict[str, list[float]], *, share=0.6, gone=1.0, edge="PASS",
                validation_share=0.6, more=(), selectable=()) -> dict:
    """Groups on all coins. Groups without returns lose in both years."""

    plan = runner.load(COIN_PLAN)
    registry = runner.load(plan["trial_registry"]["registry_config"])
    tested = [*all_coins.panel_candidates(plan, registry), *more]
    groups = {}
    for name in dict.fromkeys(f"{c.family}:{c.horizon}" for c in tested):
        result = family_result(name, lambda c, name=name: returns.get(name, LOSING[:2]),
                               candidates=[c for c in tested if f"{c.family}:{c.horizon}" == name],
                               validation={})
        if selectable and name.split(":")[0] not in selectable:
            result["selection"] = {"status": "COMPARISON_ONLY", "selected_candidate_id": None}
        screen = validation = None
        if result["selection"]["selected_candidate_id"]:
            checks = {"enough_coins": True, "most_coins_profit": share >= 0.55,
                      "profit_without_best_coins": True, "profit_with_delisted_coins": gone > 0}
            screen = {"passed": all(checks.values()), "checks": checks,
                      "breadth": {"coins_judged": 200, "share": share},
                      "return_without_best_coins_pct": 1.0,
                      "fold_return_with_delisted_coins_pct": [3.0, gone]}
        opened = bool(screen and screen["passed"])
        if opened:
            validation = {**check(edge, 1.0), "breadth": {"share": validation_share},
                          "return_with_delisted_coins_pct": 1.0}
        passed = opened and edge == "PASS" and validation_share >= 0.55
        groups[name] = {**result, "screen": screen, "validation_opened": opened,
                        "validation": validation,
                        "outcome": "FORWARD_SHADOW_REVIEW" if passed else "REJECT"}
    return {"schema": feedback.ALL_COIN_REPORT, "groups": groups,
            "coverage": {"delisted_coins_read": 100 if any(
                g["screen"] for g in groups.values()) else 0},
            "run": {"run_id": "8", "main_sha": SHA, "plan": COIN_PLAN}}


def reversal_report(returns: dict[str, list[float]], **values) -> dict:
    """The all-coin report with the reversal, its controls and the earlier trials."""

    plan = runner.load(REVERSAL_PLAN)
    value = coin_report(returns, more=reversal.reversal_candidates(plan),
                        selectable={reversal.REVERSAL}, **values)
    return {**value, "schema": feedback.REVERSAL_REPORT,
            "comparison": {h: reversal.compare_with_controls(value["groups"], h)
                           for h in plan["horizons"]},
            "run": {"run_id": "9", "main_sha": SHA, "plan": REVERSAL_PLAN}}


def coin_batch_report(
    returns: dict[str, list[float]], path: str = COIN_BATCH_PLAN,
    strategies=batches.all_coin_strategies, **values,
) -> dict:
    """The all-coin report with a generated batch and every earlier trial."""

    plan = runner.load_plan(path)
    tested = strategies(plan, runner.load(plan["trial_registry"]["registry_config"]))
    value = coin_report(returns, more=tested.trials[64:], selectable=tested.selectable, **values)
    return {**value, "schema": feedback.COIN_BATCH_REPORT,
            "batch_sha256": plan["generated_batch"]["batch_sha256"],
            "run": {"run_id": "10", "main_sha": SHA, "plan": path}}


def channel_report(returns: dict[str, list[float]], **values) -> dict:
    """The all-coin report with two more methods, their controls and every earlier trial."""

    plan = runner.load_plan(CHANNEL_PLAN)
    tested = channel.strategies(plan, runner.load(plan["trial_registry"]["registry_config"]))
    value = coin_report(returns, more=tested.trials[64:], selectable=tested.selectable, **values)
    return {**value, "schema": feedback.CHANNEL_REPORT,
            "comparison": {f"{m}:{h}": channel.compare_with_control(value["groups"], m, h)
                           for m in channel.CONTROLS for h in plan["horizons"]},
            "run": {"run_id": "11", "main_sha": SHA, "plan": CHANNEL_PLAN}}


def earlier_years_report(path: str = EARLIER_PLAN, *, alpha: float = 0.025, **changes) -> dict:
    """Fixed versions. `changes` gives new figures for the version of that name."""

    plan = runner.load_plan(path)
    if path == EARLIER_PLAN:
        schema, members = feedback.EARLIER_YEARS_REPORT, earlier.members(
            plan, runner.load(plan["trial_registry"]["registry_config"]))
    elif path == BREAK_PLAN:
        schema, members = feedback.TRENDLINE_BREAK_REPORT, trendline_break.members(plan)
    else:
        schema, members = feedback.IDEA_YEARS_REPORT, idea_years.members(plan)
    settings = {c.candidate_id: dict(c.parameters) for c in members}
    versions = {}
    for name in plan["strategy"]["versions"]:
        row = {"worst": 1.0, "trades": 40.0, "coins": 90, "share": 0.6, "trimmed": 1.0,
               "stress": 1.0, "chance": 0.01, "timing": 0.01, **changes.get(name, {})}
        checks = dict(zip(
            ("profit_in_every_year", "enough_trades_in_every_year", "enough_coins",
             "most_coins_profit", "profit_without_best_coins", "profit_after_stress_costs",
             "mean_return_is_significant", "timing_is_significant"),
            (row["worst"] > 0, row["trades"] >= 30, row["coins"] >= 30, row["share"] >= 0.55,
             row["trimmed"] > 0, row["stress"] > 0, row["chance"] <= alpha,
             row["timing"] <= alpha)))
        versions[name] = {
            "outcome": "FORWARD_SHADOW_REVIEW" if all(checks.values()) else "REJECT",
            "checks": checks, "year_return_pct": [3.0, row["worst"], 2.0],
            "year_trades_per_setting": [50.0, row["trades"], 60.0],
            "year_buy_and_hold_return_pct": [90.0, -60.0, 10.0],
            "total_return_pct": row["worst"] + 5, "annualized_sharpe": 0.8,
            "daily_drawdown_pct": 4.0, "average_exposure": 0.1,
            "breadth": {"coins_judged": row["coins"], "share": row["share"]},
            "total_return_without_best_coins_pct": row["trimmed"],
            "total_return_with_stress_costs_pct": row["stress"],
            "bootstrap": {"p_value": row["chance"]}, "timing": {"p_value": row["timing"]},
            "by_coin": {"BTCUSDT": {"trades": 5.0, "net_result_usd": 9.0}},
        }
    outcomes = {v["outcome"] for v in versions.values()}
    return {"schema": schema, "settings": settings, "versions": versions,
            "idea": plan["strategy"].get("idea"),
            "setting_year_return_pct": {
                name: {key: [1.0, 2.0, 3.0] for key in settings} for name in versions},
            "outcome": "REJECT" if outcomes == {"REJECT"} else "FORWARD_SHADOW_REVIEW",
            "run": {"run_id": "11", "main_sha": SHA, "plan": path}}


def hedged_report(
    *, years=(4.0, 1.0), chance=0.01, always=2.0, drawdown=3.0, funding=800.0, gap=-50.0,
    costs=250.0,
) -> dict:
    """The one hedged version. Every other check passes."""

    settings = {c.candidate_id: dict(c.parameters)
                for c in hedged.settings(runner.load(HEDGED_PLAN))}
    total = sum(years)
    checks = dict.fromkeys((
        "enough_trades_in_every_year", "enough_coins", "most_coins_profit",
        "profit_without_best_coins", "profit_after_stress_costs"), True) | {
        "profit_in_every_year": min(years) > 0, "mean_return_is_significant": chance <= 0.025,
        "better_than_always_hedged": total > always, "profit_exceeds_drawdown": total > drawdown}
    outcome = "EARLIER_YEARS_TEST" if all(checks.values()) else "REJECT"
    result = {
        "outcome": outcome, "checks": checks, "alpha_used": 0.025,
        "year_return_pct": list(years), "year_trades_per_setting": [60.0, 90.0],
        "total_return_pct": total, "total_return_without_best_coins_pct": 1.0,
        "total_return_with_stress_costs_pct": 1.0, "always_hedged_total_return_pct": always,
        "annualized_sharpe": 1.2, "daily_drawdown_pct": drawdown, "average_exposure": 0.1,
        "breadth": {"coins_judged": 80, "share": 0.7}, "bootstrap": {"p_value": chance},
        "result_parts": {"funding_usd": funding, "price_gap_usd": gap, "costs_usd": costs,
                         "liquidations": 0.0},
        "by_coin": {"BTC_USDT_PERP": {"trades": 5.0, "net_result_usd": 9.0}},
    }
    return {"schema": feedback.HEDGED_REPORT, "settings": settings, "result": result,
            "setting_year_return_pct": dict.fromkeys(settings, list(years)), "outcome": outcome,
            "run": {"run_id": "12", "main_sha": SHA, "plan": HEDGED_PLAN}}


def funding_portfolio_report(*, years=(9.0, 0.5, 1.0), chance=0.008, idle=5.3, **change) -> dict:
    """The same version in one account, on three earlier years of another market."""

    value = hedged_report(years=years, chance=chance, **change)
    result = value["result"]
    result.update(year_trades_per_setting=[60.0, 90.0, 70.0], alpha_used=0.05 / 6,
                  always_hedged_year_return_pct=[1.5, 0.2, 0.3], worst_day_pct=-0.2,
                  dollar_interest_total_return_pct=idle)
    result["checks"].update(mean_return_is_significant=chance <= 0.05 / 6,
                            better_than_dollar_interest=result["total_return_pct"] > idle)
    result["outcome"] = value["outcome"] = (
        "PIONEX_CLOSED_YEAR_TEST" if all(result["checks"].values()) else "REJECT")
    return {**value, "schema": feedback.FUNDING_PORTFOLIO_REPORT,
            "run": {"run_id": "16", "main_sha": SHA, "plan": FUNDING_PORTFOLIO_PLAN}}


def hedged_forward_report(*, left=(), quarters=(2.0, 1.5), chance=0.012, idle=2.17, **change) -> dict:
    """The same version once more, on two quarters that started after its plan."""

    value = funding_portfolio_report(
        years=quarters, chance=chance, idle=idle, **{"drawdown": 1.0, **change})
    result = value["result"]
    charge = 0.1 * len(left)  # One percent of one of ten slots for each coin.
    result.update(year_trades_per_setting=[9.0, 8.0], alpha_used=0.05 / 4,
                  always_hedged_year_return_pct=[1.0, 1.0], coins_that_left=list(left),
                  charge_for_coins_that_left_pct=charge)
    result["checks"].update(
        mean_return_is_significant=chance <= 0.05 / 4,
        profit_covers_coins_that_left=result["total_return_pct"] - charge > idle)
    result["outcome"] = value["outcome"] = (
        "SHADOW_WITH_BOTH_LEGS" if all(result["checks"].values()) else "REJECT")
    return {**value, "schema": feedback.HEDGED_FORWARD_REPORT,
            "run": {"run_id": "26", "main_sha": SHA, "plan": HEDGED_FORWARD_PLAN}}


def venue_gap_report(*, years=(9.0, 1.0), chance=0.007, idle=9.4, **change) -> dict:
    """One coin on two exchanges, short on the one with the higher funding."""

    value = funding_portfolio_report(years=years, chance=chance, idle=idle, **change)
    plan, result = runner.load_plan(VENUE_GAP_PLAN), value["result"]
    settings = {s.setting_id: {k: getattr(s, k) for k in plan["strategy"]["parameters"]}
                for s in venue_gap.settings(plan)}
    result.update(alpha_used=0.05 / 7, average_days_held=6.0,
                  share_of_trades_short_on_the_second_exchange=0.7)
    result["checks"]["mean_return_is_significant"] = chance <= 0.05 / 7
    result["outcome"] = value["outcome"] = (
        "PIONEX_CLOSED_YEAR_TEST" if all(result["checks"].values()) else "REJECT")
    return {**value, "schema": feedback.VENUE_GAP_REPORT, "settings": settings,
            "setting_year_return_pct": dict.fromkeys(settings, list(years)),
            "second_provider": "hyperliquid_public_info",
            "run": {"run_id": "27", "main_sha": SHA, "plan": VENUE_GAP_PLAN}}


def rotation_report(
    *, years=(30.0, 10.0), market=(50.0, 20.0), chance=0.01, ranking=0.01, control=(20.0, 0.5),
    price=60.0, costs=-5.0,
) -> dict:
    """The portfolio of the strongest coins. Every other check passes."""

    plan = runner.load_plan(ROTATION_PLAN)
    settings = {s.setting_id: {k: getattr(s, k) for k in plan["strategy"]["parameters"]}
                for s in rotation.settings(plan)}
    total, sharpe = sum(years), 0.9
    checks = dict.fromkeys((
        "profit_with_delisted_coins_in_every_year", "enough_coins", "profit_without_best_coins",
        "profit_after_stress_costs"), True) | {
        "profit_in_every_year": min(years) > 0, "mean_return_is_significant": chance <= 0.025,
        "ranking_is_significant": ranking <= 0.025, "profit_exceeds_drawdown": total > 15.0,
        "better_than_every_coin": total > control[0] and sharpe > control[1]}
    outcome = "EARLIER_YEARS_TEST" if all(checks.values()) else "REJECT"
    result = {
        "outcome": outcome, "checks": checks, "year_return_pct": list(years),
        "year_buy_and_hold_return_pct": list(market),
        "year_return_with_delisted_coins_pct": [9.0, 1.0], "total_return_pct": total,
        "total_return_without_best_coins_pct": 1.0, "total_return_with_stress_costs_pct": 1.0,
        "every_coin": {"total_return_pct": control[0], "annualized_sharpe": control[1]},
        "annualized_sharpe": sharpe, "daily_drawdown_pct": 15.0, "average_exposure": 0.6,
        "average_yearly_turnover": 40.0, "bootstrap": {"p_value": chance},
        "ranking": {"p_value": ranking}, "coins_held": 90,
        "result_parts_pct": {"price": price, "funding": -4.0, "fees": costs, "slippage": costs},
        "contribution_by_coin": {"BTC_USDT_PERP": 0.1},
    }
    return {"schema": feedback.ROTATION_REPORT, "settings": settings, "result": result,
            "setting_year_return_pct": dict.fromkeys(settings, list(years)), "outcome": outcome,
            "run": {"run_id": "14", "main_sha": SHA, "plan": ROTATION_PLAN}}


def long_short_report(
    *, years=(30.0, 10.0, 5.0), market=(500.0, -40.0, -30.0), chance=0.001, ranking=0.001,
    beta=0.1, price=60.0, long=(40.0, -5.0, -5.0), short=(-5.0, 9.0, 8.0),
    kind=(feedback.LONG_SHORT_REPORT, LONG_SHORT_PLAN), versions=None,
) -> dict:
    """Coins at one end of a ranking against those at the other. Every other check passes."""

    schema, path = kind
    plan = runner.load_plan(path)
    alpha = 0.05 / (versions or plan["strategy"]["versions_on_these_years"])
    settings = {s.setting_id: {k: getattr(s, k) for k in plan["strategy"]["parameters"]}
                for s in feedback.PORTFOLIOS[schema].settings(plan)}
    total = sum(years)
    checks = dict.fromkeys((
        "enough_coins", "profit_without_best_coins", "profit_after_stress_costs"), True) | {
        "profit_in_every_year": min(years) > 0, "mean_return_is_significant": chance <= alpha,
        "ranking_is_significant": ranking <= alpha, "little_market_risk": abs(beta) <= 0.2,
        "profit_exceeds_drawdown": total > 15.0}
    outcome = "PIONEX_CLOSED_YEAR_TEST" if all(checks.values()) else "REJECT"
    result = {
        "outcome": outcome, "checks": checks, "year_return_pct": list(years),
        "year_buy_and_hold_return_pct": list(market), "total_return_pct": total,
        "total_return_without_best_coins_pct": 1.0, "total_return_with_stress_costs_pct": 1.0,
        "annualized_sharpe": 0.9, "daily_drawdown_pct": 15.0, "worst_day_pct": -4.0,
        "market_beta": beta, "year_return_long_side_pct": list(long),
        "year_return_short_side_pct": list(short), "average_yearly_turnover": 40.0,
        "average_exposure": {"both_sides": 1.0, "long_minus_short": 0.0},
        "bootstrap": {"p_value": chance}, "ranking": {"p_value": ranking}, "coins_held": 90,
        "result_parts_pct": {"price": price, "funding": 4.0, "fees": -5.0, "slippage": -5.0},
        "contribution_by_coin": {"BTCUSDT": 0.1},
    }
    return {"schema": schema, "settings": settings, "result": result,
            "setting_year_return_pct": dict.fromkeys(settings, list(years)), "outcome": outcome,
            "run": {"run_id": "15", "main_sha": SHA, "plan": path}}


def funding_rank_report(**change) -> dict:
    """The coins with the lowest funding against those with the highest."""

    return long_short_report(
        kind=(feedback.FUNDING_RANK_REPORT, FUNDING_RANK_PLAN), **change)


def learned_rank_report(*, untrained=100, no_signal=50, **change) -> dict:
    """Coins ranked by a model that learns every day which signals work."""

    report = long_short_report(
        **{"kind": (feedback.LEARNED_RANK_REPORT, LEARNED_RANK_PLAN), **change})
    return {**report, "model": {
        "days": 1095, "days_before_enough_training": untrained,
        "days_without_a_useful_signal": no_signal, "average_number_of_kept_signals": 6.0,
        "share_of_days_kept": {"rsi_14": {"high_is_bought": 0.4, "low_is_bought": 0.1}}}}


def new_listing_report(*, years=(30.0, 10.0, 5.0, 4.0, 3.0), moves=(-9.0, -14.0), **change) -> dict:
    """Every new coin sold short. `moves` is the average and the median price change."""

    report = long_short_report(
        kind=(feedback.NEW_LISTING_REPORT, NEW_LISTING_PLAN), years=years,
        **{"market": (500.0, -40.0, -30.0, 50.0, -30.0), **change})
    return {**report, "new_coins": {
        "coins_sold_short": 300, "average_held": 2.0, "most_held": 9,
        "share_of_days_without_a_position": 0.3,
        "years": [{"coins": 60, "average_price_change_pct": moves[0],
                   "median_price_change_pct": moves[1]} for _ in years]}}


def order_flow_report(*, years=(30.0, 10.0, 5.0, 4.0, 3.0), **change) -> dict:
    """The coins that takers bought most against those that they sold most."""

    return long_short_report(
        kind=(feedback.ORDER_FLOW_REPORT, ORDER_FLOW_PLAN), years=years,
        **{"market": (500.0, -40.0, -30.0, 50.0, -30.0), **change})


def low_volume_report(*, years=(30.0, 10.0, 5.0, 4.0, 3.0), **change) -> dict:
    """Quiet coins that fell yesterday against quiet coins that rose."""

    return long_short_report(
        kind=(feedback.LOW_VOLUME_REPORT, LOW_VOLUME_PLAN), years=years,
        **{"market": (500.0, -40.0, -30.0, 50.0, -30.0), **change})


def dynamic_grid_report(
    *, years=(30.0, 10.0, 5.0, 4.0, 3.0), market=(20.0, -4.0, -3.0, 9.0, -3.0), chance=0.001,
    holding=(18.0, 0.4), price=60.0, costs=-5.0,
) -> dict:
    """Grids that restart on two coins. `holding` is the control's return and Sharpe ratio."""

    plan, total, sharpe = runner.load_plan(DYNAMIC_GRID_PLAN), sum(years), 0.9
    settings = {s.setting_id: {k: getattr(s, k) for k in plan["strategy"]["parameters"]}
                for s in feedback.PORTFOLIOS[feedback.DYNAMIC_GRID_REPORT].settings(plan)}
    checks = {
        "profit_in_every_year": min(years) > 0, "profit_after_stress_costs": True,
        "mean_return_is_significant": chance <= 0.05 / 15,
        "more_profit_than_holding": total > holding[0],
        "better_sharpe_than_holding": sharpe > holding[1], "profit_exceeds_drawdown": total > 15.0}
    outcome = "PLAN_FOR_ALL_COINS" if all(checks.values()) else "REJECT"
    by_coin = {symbol: list(years) for symbol in plan["data"]["symbols"]}
    result = {
        "outcome": outcome, "checks": checks, "year_return_pct": list(years),
        "year_buy_and_hold_return_pct": list(market), "total_return_pct": total,
        "total_return_with_stress_costs_pct": 1.0, "annualized_sharpe": sharpe,
        "daily_drawdown_pct": 15.0, "worst_day_pct": -4.0, "average_exposure": 0.5,
        "holding": {"total_return_pct": holding[0], "annualized_sharpe": holding[1],
                    "daily_drawdown_pct": 70.0, "coin_year_return_pct": by_coin},
        "average_yearly_turnover": 40.0, "bootstrap": {"p_value": chance},
        "result_parts_pct": {"price": price, "funding": -4.0, "fees": costs, "slippage": costs},
        "grids": {f"BTCUSDT {name}": {"reached_the_top": 9, "fell_below_the_bottom": 8,
                                      "open_at_the_end": 3, "year_return_pct": list(years)}
                  for name in settings}}
    return {"schema": feedback.DYNAMIC_GRID_REPORT, "settings": settings, "result": result,
            "setting_year_return_pct": dict.fromkeys(settings, list(years)),
            "coin_year_return_pct": by_coin, "outcome": outcome,
            "run": {"run_id": "28", "main_sha": SHA, "plan": DYNAMIC_GRID_PLAN}}


def later_years_report(*, new=None, every=None, shift=0.0) -> dict:
    """The learned ranking again, on two new years alone and on all five years."""

    kind = (feedback.LEARNED_RANK_REPORT, LATER_YEARS_PLAN)
    before = runner.load_plan(LATER_YEARS_PLAN)["finished_version"]["year_return_pct"]
    new = {"years": (20.0, 10.0), "market": (30.0, -20.0), **(new or {})}
    now = [before[0] + shift, *before[1:]]
    every = {"market": (500.0, -40.0, -30.0, *new["market"]), **(every or {}),
             "years": (*now, *new["years"])}
    first, second = (learned_rank_report(kind=kind, versions=versions, **change)
                     for versions, change in ((1, new), (10, every)))
    passed = {first["outcome"], second["outcome"]} == {"PIONEX_CLOSED_YEAR_TEST"} and shift <= 1
    return {**first, "schema": feedback.LATER_YEARS_REPORT,
            "outcome": first["outcome"] if passed else "REJECT",
            "all_years": {k: second[k] for k in ("model", "result", "setting_year_return_pct")},
            "known_years": {"first_test_year_return_pct": before,
                            "this_test_year_return_pct": now,
                            "version_is_unchanged": shift <= 1}}


def trend_ensemble_report(
    *, years=(30.0, 10.0, 5.0), market=(500.0, -40.0, -30.0), chance=0.001, timing=0.001,
    control=0.4, price=60.0,
) -> dict:
    """The joined account of nine trend lengths. Every other check passes."""

    lengths = runner.load_plan(TREND_ENSEMBLE_PLAN)["strategy"]["parameters"]["lookback_days"]
    settings = {f"trend-{days}d": {"lookback_days": days} for days in lengths}
    total, sharpe = sum(years), 0.9
    checks = dict.fromkeys((
        "enough_coins", "profit_without_best_coins", "profit_after_stress_costs"), True) | {
        "profit_in_every_year": min(years) > 0, "mean_return_is_significant": chance <= 0.05 / 7,
        "timing_is_significant": timing <= 0.05 / 7,
        "better_sharpe_than_always_held": sharpe > control, "profit_exceeds_drawdown": total > 15.0}
    outcome = "PIONEX_CLOSED_YEAR_TEST" if all(checks.values()) else "REJECT"
    result = {
        "outcome": outcome, "checks": checks, "year_return_pct": list(years),
        "year_buy_and_hold_return_pct": list(market), "total_return_pct": total,
        "total_return_without_best_coins_pct": 1.0, "total_return_with_stress_costs_pct": 1.0,
        "annualized_sharpe": sharpe, "daily_drawdown_pct": 15.0, "worst_day_pct": -4.0,
        "always_held": {"year_return_pct": [40.0, -9.0, -7.0], "total_return_pct": 18.0,
                        "annualized_sharpe": control, "daily_drawdown_pct": 30.0},
        "average_exposure": 0.1, "largest_exposure": 0.3, "average_yearly_turnover": 4.0,
        "bootstrap": {"p_value": chance},
        "timing": {"share_of_the_control": 0.4, "p_value": timing}, "coins_held": 60,
        "result_parts_pct": {"price": price, "funding": -4.0, "fees": -5.0, "slippage": -5.0},
        "contribution_by_coin": {"BTCUSDT": 0.1},
    }
    return {"schema": feedback.TREND_ENSEMBLE_REPORT, "settings": settings, "result": result,
            "setting_year_return_pct": dict.fromkeys(settings, list(years)), "outcome": outcome,
            "run": {"run_id": "17", "main_sha": SHA, "plan": TREND_ENSEMBLE_PLAN}}


def crash_rebound_report(
    *, years=(30.0, 10.0, 5.0, 4.0, 3.0), market=(500.0, -40.0, -30.0, 50.0, -30.0),
    chance=0.001, moment=0.001, control=0.4, price=60.0,
) -> dict:
    """Coins bought after a sudden fall. Every other check passes."""

    plan, alpha = runner.load_plan(CRASH_REBOUND_PLAN), 0.05 / 13
    settings = {s.setting_id: {k: getattr(s, k) for k in plan["strategy"]["parameters"]}
                for s in feedback.PORTFOLIOS[feedback.CRASH_REBOUND_REPORT].settings(plan)}
    result = trend_ensemble_report(
        years=years, market=market, chance=chance, control=control, price=price)["result"]
    for name in ("always_held", "timing", "largest_exposure"):
        del result[name]
    checks = {k: v for k, v in result["checks"].items() if k != "timing_is_significant"} | {
        "mean_return_is_significant": chance <= alpha, "moment_is_significant": moment <= alpha}
    outcome = "PIONEX_CLOSED_YEAR_TEST" if all(checks.values()) else "REJECT"
    result |= {
        "outcome": outcome, "checks": checks, "always_held_sharpe": control,
        "moment": {"observed_certainty": 3.0, "p_value": moment},
        "half_hour_drawdown_pct": 19.0, "largest_daily_exposure": 0.9,
        "share_of_days_without_a_position": 0.4,
        "year_trades": [{"trades": 200, "average_result_pct": 1.5, "median_result_pct": 0.2,
                         "share_with_profit": 0.52} for _ in years],
    }
    return {"schema": feedback.CRASH_REBOUND_REPORT, "settings": settings, "result": result,
            "setting_year_return_pct": dict.fromkeys(settings, list(years)), "outcome": outcome,
            "run": {"run_id": "22", "main_sha": SHA, "plan": CRASH_REBOUND_PLAN}}


def score_history_report(
    *, good=(), years=(-20.0, -30.0, -25.0), market=(500.0, -40.0, -30.0), price=-10.0,
    twin=-70.0, later=(16.0, 18.0), later_price=60.0, chance=0.001, choice=0.001,
) -> dict:
    """The 48 score models on past prices. Only the models in `good` earn every year."""

    def row(model) -> dict:
        found = (10.0, 5.0, 8.0) if model.model_id in good else years
        return {
            "model": model.model_id, "weight_set": model.weight_set, "minimum": model.minimum,
            "period": model.period, "sides": model.sides, "year_return_pct": list(found),
            "year_trades": [40, 50, 60], "total_return_pct": all_coins._compound_pct([v / 100 for v in found]),
            "annualized_sharpe": 0.01 * model.minimum, "daily_drawdown_pct": 60.0,
            "twin_return_pct": twin, "result_parts_pct": {
                "price": price, "funding": -1.0, "fees": -3.0, "slippage": -3.0}}

    plan, alpha = runner.load_plan(SCORE_HISTORY_PLAN), 0.05 / 7
    rows = [row(model) for model in score_models.models(plan)]
    chosen, result = max(good, key=lambda name: name.split("-")[1], default=None), None
    if chosen:
        result = crash_rebound_report(
            years=later, market=(50.0, -30.0), chance=chance, price=later_price)["result"]
        for name in ("moment", "half_hour_drawdown_pct", "largest_daily_exposure",
                     "share_of_days_without_a_position"):
            del result[name]
        checks = {k: v for k, v in result["checks"].items() if k != "moment_is_significant"} | {
            "enough_trades_in_every_year": True, "mean_return_is_significant": chance <= alpha,
            "choice_of_coins_is_significant": choice <= alpha}
        result |= {"checks": checks, "random_coins": {"p_value": choice}, "year_trades": [45, 55],
                   "outcome": "PIONEX_CLOSED_YEAR_TEST" if all(checks.values()) else "REJECT"}
    return {
        "schema": feedback.SCORE_HISTORY_REPORT, "learning_years": {
            "models": rows, "every_coin_year_return_pct": list(market)},
        "selected_model": chosen, "later_years_opened": bool(chosen), "result": result,
        "outcome": result["outcome"] if result else "REJECT",
        "run": {"run_id": "23", "main_sha": SHA, "plan": SCORE_HISTORY_PLAN}}


def read_batch_plan(path: str) -> dict:
    if path != "batch-plan":
        return runner.load(path)
    return {"shared_plan": TREND_PLAN, "generated_batch": {
        "batch": 1, "config": SETTINGS["proposals"]["generator"],
        "ledger": "research/generated_strategies/ledger-v0-1.json"}}


def batch_report(returns: dict[str, list[float]], validation=None) -> dict:
    """The recorded batch 1. Ideas without returns lose every year."""

    batch = read_batch_plan("batch-plan")["generated_batch"]
    ledger = runner.load(batch["ledger"])
    ideas = {}
    for key, members_ in generator.submitted_candidates(
            ledger, runner.load(batch["config"]), 1).items():
        result = family_result(key, lambda c, key=key: returns.get(key, LOSING),
                               candidates=members_, validation=validation or {})
        ideas[key] = {name: result[name] for name in ("candidates", "selection")}
    winners = [(min(returns[key]), result["selection"]["selected_candidate_id"])
               for key, result in ideas.items() if result["selection"]["selected_candidate_id"]]
    passed = winners and all(c["passed"] for c in validation.values())
    return {"schema": feedback.BATCH_REPORT, "ideas": ideas,
            "batch_sha256": ledger["batches"][0]["batch_sha256"],
            "idea_winner_ids": [name for _, name in winners],
            "selected_candidate_id": max(winners)[1] if winners else None,
            "validation_opened": bool(winners), "validation": validation if winners else None,
            "outcome": "FORWARD_SHADOW_REVIEW" if passed else "REJECT",
            "run": {"run_id": "6", "main_sha": SHA, "plan": "batch-plan"}}


def explain(value: dict, *, earlier=(), read=runner.load) -> list[dict]:
    return feedback.evaluation_records(
        value, report_sha256="b" * 64, read=read, load_plan=runner.load_plan,
        settings=SETTINGS, earlier=earlier)


class EvaluationFeedbackTests(unittest.TestCase):
    def test_an_isolated_peak_is_explained_and_leads_to_one_rule_change(self) -> None:
        [record] = explain(report(family_result("trend_following", like_the_first_run)))
        self.assertEqual(record["failed_gates"], ["NEIGHBOURING_PARAMETERS_HOLD_UP"])
        self.assertEqual(record["gates"][1]["measured"]["neighbours_holding_up"], 0)
        self.assertEqual(
            [(c["horizon"], c["reason"]) for c in record["closed_combinations"]],
            [("INTRADAY", "EVERY_CANDIDATE_LOSES_EVERY_YEAR")])
        [request] = record["change_requests"]
        self.assertEqual((request["change"]["rule"], request["change"]["setting"]),
                         ("MARKET_STATE_GATE", "UP"))
        # The whole grid stays, so the neighbour check is as hard as before.
        swing = [c.candidate_id for c in members("trend_following") if c.horizon == "SWING"]
        self.assertEqual(request["parent"]["candidate_ids"], swing)
        self.assertEqual(request["trials_if_tested"], len(swing))
        self.assertEqual([row["role"] for row in record["data_used"]],
                         ["DEVELOPMENT", "NOT_OPENED_BY_A_RECORDED_RUN"])
        self.assertFalse(any(record["authority"].values()))

    def test_the_same_result_always_gives_the_same_record(self) -> None:
        value = report(family_result("trend_following", like_the_first_run))
        self.assertEqual(explain(value), explain(json.loads(json.dumps(value))))

    def test_numbers_that_do_not_support_the_verdict_are_rejected(self) -> None:
        value = report(family_result("trend_following", like_the_first_run))
        leader = value["selection"]["diagnostic_leader_id"]
        edits = (
            lambda v: v["candidates"][leader].update(worst_fold_return_pct=-1.0),
            lambda v: v["candidates"].pop(leader),
            lambda v: v.update(outcome="STAGE_TWO_REVIEW"),
            lambda v: v.update(validation_opened=True),
            lambda v: v.update(schema="another-report"),
        )
        for edit in edits:
            changed = copy.deepcopy(value)
            edit(changed)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                explain(changed)

    def test_a_failed_validation_closes_the_direction_without_a_request(self) -> None:
        def returns(candidate):
            return [3.0, 3.0, 3.0] if candidate.horizon == "SWING" else FLAT

        checks = {"BTCUSDT": check("PASS", 1.0), "ETHUSDT": check("REJECT", -2.0),
                  "SOLUSDT": check("REJECT", -1.0)}
        [record] = explain(report(family_result("trend_following", returns, validation=checks)))
        self.assertEqual(record["failed_gates"],
                         ["OVERFITTING_CHECKS", "PROFIT_AFTER_STRESS_COSTS"])
        self.assertEqual([c["horizon"] for c in record["closed_combinations"]], ["SWING"])
        self.assertEqual(record["change_requests"], [])
        self.assertEqual([row["role"] for row in record["data_used"]], ["DEVELOPMENT"] * 2)

        # The opened year is spent for later families as well.
        families = {name: family_result(name, lambda c: LOSING)
                    for name in ("breakout", "mean_reversion")}
        later = explain(report(families, run_id="2", plan=FAMILIES_PLAN), earlier=[record])
        self.assertEqual({r["data_used"][1]["role"] for r in later}, {"DEVELOPMENT"})
        summary = feedback.summarize([record, *later])
        self.assertEqual(summary["repeated_findings"], {"EVERY_CANDIDATE_LOSES_EVERY_YEAR": 2})
        self.assertEqual(len(summary["development_data"]), 2)
        self.assertEqual(summary["trials_spent"], {"binance_usdm": 96})

    def test_a_passing_family_gets_no_request_and_no_promotion(self) -> None:
        checks = {"BTCUSDT": check("PASS", 1.0)}
        [record] = explain(report(family_result(
            "trend_following", lambda c: [3.0, 3.0, 3.0], validation=checks)))
        self.assertEqual((record["outcome"], record["failed_gates"]), ("STAGE_TWO_REVIEW", []))
        self.assertEqual((record["change_requests"], record["closed_combinations"]), ([], []))
        self.assertFalse(record["authority"]["promotion"])

    def test_too_few_trades_ask_for_markets_and_not_for_parameters(self) -> None:
        def returns(candidate):
            return [3.0, 3.0, 3.0] if candidate.horizon == "SWING" else LOSING

        [record] = explain(report(family_result(
            "trend_following", returns, trades=(29, 40, 40))))
        rules = {r["change"]["rule"] for r in record["change_requests"]}
        self.assertIn("MORE_MARKETS", rules)
        self.assertLessEqual(len(record["change_requests"]),
                             SETTINGS["change_requests"]["maximum_per_family"])

    def test_a_tested_request_is_compared_with_its_parent_and_leaves_the_list(self) -> None:
        [first] = explain(report(family_result("trend_following", like_the_first_run)))
        name = first["change_requests"][0]["request_id"]

        def answering(ids, **costs):
            def read(path):
                value = runner.load(path)
                if path == TREND_PLAN:
                    value["answers_change_requests"] = ids
                    value["costs_bps_per_side"]["base"].update(costs)
                return value
            return read

        value = report(family_result("trend_following", lambda c: LOSING), run_id="2")
        [second] = explain(value, earlier=[first], read=answering([name]))
        [tested] = second["tested_requests"]
        self.assertTrue(tested["comparable"])
        self.assertGreater(tested["before"]["median_worst_year_return_pct"],
                           tested["after"]["median_worst_year_return_pct"])
        self.assertEqual(feedback.summarize([first])["open_requests"], first["change_requests"])
        self.assertEqual(feedback.summarize([first, second])["open_requests"], [])
        [cheaper] = explain(value, earlier=[first], read=answering([name], fee=1.0))
        self.assertFalse(cheaper["tested_requests"][0]["comparable"])
        with self.assertRaisesRegex(ValueError, "unknown change request"):
            explain(value, earlier=[first], read=answering(["fr-v0-1-unknown"]))


    def test_costs_are_blamed_only_when_they_were_measured(self) -> None:
        for before, after, code in ((-5.0, -9.0, "NO_PROFIT_BEFORE_COSTS"),
                                    (5.0, -1.0, "COSTS_LARGER_THAN_PROFIT"), (5.0, 1.0, None),
                                    (0.0, 0.0, None)):  # It never traded.
            value = report(family_result("trend_following", like_the_first_run))
            for row in value["candidates"].values():
                row["cost_breakdown"] = costs(before, after)
            [record] = explain(value)
            found = {f["horizon"]: f["code"] for f in record["findings"] if "COSTS" in f["code"]}
            expected = dict.fromkeys(("INTRADAY", "MULTIDAY", "SWING"), code) if code else {}
            with self.subTest(code=code):
                self.assertEqual(found, expected)
                self.assertNotIn("cost_breakdown", record["evidence_not_recorded"])

    def test_fibonacci_levels_must_beat_ordinary_levels(self) -> None:
        [record] = explain(pullback_report(LOSING, FLAT))
        self.assertEqual(record["family"], pullback.FIBONACCI)
        self.assertIn("LEVELS_NOT_BETTER_THAN_ORDINARY_ONES",
                      [f["code"] for f in record["findings"]])
        # The ordinary levels were tested as well, but only Fibonacci is closed.
        self.assertEqual(len(record["trials"]), 42)
        self.assertEqual({(c["family"], c["horizon"]) for c in record["closed_combinations"]},
                         {(pullback.FIBONACCI, h) for h in ("INTRADAY", "MULTIDAY", "SWING")})
        self.assertEqual(record["change_requests"], [])
        [better] = explain(pullback_report(FLAT, LOSING))
        self.assertNotIn("LEVELS_NOT_BETTER_THAN_ORDINARY_ONES",
                         [f["code"] for f in better["findings"]])
        changed = pullback_report(LOSING, FLAT)
        changed["comparison"]["fibonacci_adds_value"] = True
        with self.assertRaisesRegex(ValueError, "comparison"):
            explain(changed)


class MarketStateFeedbackTests(unittest.TestCase):
    def codes(self, **values) -> list[str]:
        [record] = explain(state_report(**values))
        self.assertEqual(record["change_requests"], [])
        self.assertEqual(len(record["closed_combinations"]), int(record["outcome"] == "REJECT"))
        return [f["code"] for f in record["findings"]]

    def test_each_failed_comparison_has_its_own_reason(self) -> None:
        self.assertEqual(self.codes(), [
            "SELECTION_LOSES_AFTER_COSTS", "SELECTION_NOT_BETTER_THAN_ONE_CANDIDATE",
            "MARKET_STATE_ADDS_NOTHING"])
        self.assertEqual(self.codes(returns=(3.0, 1.0)), ["MARKET_STATE_ADDS_NOTHING"])
        self.assertEqual(self.codes(returns=(0.0, 0.0), choice=None),
                         ["SELECTION_STAYED_IN_CASH"])
        good = {"returns": (3.0, 1.0), "percentile": 95.0}
        self.assertEqual(self.codes(**good, validation={"BTCUSDT": check("REJECT", -1.0)}),
                         ["VALIDATION_FAILED"])
        self.assertEqual(self.codes(**good, validation={"BTCUSDT": check("PASS", 1.0)}), [])

    def test_gates_that_do_not_follow_from_the_numbers_are_rejected(self) -> None:
        for change in ({"gates": dict.fromkeys(state_report()["gates"], True)},
                       {"validation_opened": True}, {"outcome": "FORWARD_SHADOW_REVIEW"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                explain({**state_report(), **change})

    def test_it_measures_earlier_families_and_the_open_request(self) -> None:
        [first] = explain(report(family_result("trend_following", like_the_first_run)))

        def cost(candidate):
            return costs(5.0 if candidate.horizon == "INTRADAY" else -5.0, -9.0)

        [record] = explain(state_report(cost=cost), earlier=[first])
        self.assertEqual(
            {f["horizon"]: f["code"] for f in record["earlier_families"]["trend_following"]},
            {"INTRADAY": "COSTS_LARGER_THAN_PROFIT", "MULTIDAY": "NO_PROFIT_BEFORE_COSTS",
             "SWING": "NO_PROFIT_BEFORE_COSTS"})
        [evidence] = record["request_evidence"]
        self.assertEqual((evidence["request_id"], evidence["state"]),
                         (first["change_requests"][0]["request_id"], "UP"))
        self.assertEqual(evidence["profitable_every_year_with_enough_trades"], 8)
        [weak] = explain(state_report(up=(2.0, -1.0, 2.0)), earlier=[first])
        self.assertEqual(
            weak["request_evidence"][0]["profitable_every_year_with_enough_trades"], 0)
        # An estimate on used data does not answer the request.
        summary = feedback.summarize([first, record])
        self.assertEqual(summary["open_requests"], first["change_requests"])
        self.assertEqual(summary["request_evidence"], [evidence])
        self.assertEqual(summary["withdrawn_requests"], [])
        self.assertEqual(summary["trials_spent"], {"binance_usdm": len(record["trials"])})

    def test_a_request_that_could_never_trade_is_withdrawn(self) -> None:
        [first] = explain(report(family_result("trend_following", like_the_first_run)))
        value = state_report(up=(0.0, 0.0, 0.0))
        for row in value["candidates"].values():
            row["by_market_state"]["UP"]["trades"] = [0, 0, 0]
        [record] = explain(value, earlier=[first])
        self.assertEqual(record["request_evidence"][0]["candidates_that_never_trade"], 8)
        summary = feedback.summarize([first, record])
        self.assertEqual(summary["open_requests"], [])
        self.assertEqual([w["request_id"] for w in summary["withdrawn_requests"]],
                         [first["change_requests"][0]["request_id"]])
        self.assertEqual(
            feedback.proposals([first, record], SETTINGS["proposals"], "https://example.test/"), [])

    def test_a_report_of_the_real_evaluation_can_be_read(self) -> None:
        case = market_state_path.MarketStateSelectionTests()
        case.setUp()
        value = case._evaluate(94.9, True)
        value["run"] = {"run_id": "4", "main_sha": SHA, "plan": STATE_PLAN}
        [record] = explain(json.loads(json.dumps(value)))
        self.assertIn("BEATS_SHIFTED_LABELS", record["failed_gates"])
        self.assertEqual(record["evidence_not_recorded"], [])


class GeneratedBatchFeedbackTests(unittest.TestCase):
    FIRST, SECOND = "momentum/long_trend/SWING/quick", "range_bounce/none/SWING/quick"

    def explain(self, value: dict) -> dict[str, dict]:
        return {r["idea"]: r for r in explain(value, read=read_batch_plan)}

    def test_only_the_opened_winner_is_judged_by_validation(self) -> None:
        returns = {self.FIRST: [5.0, 6.0, 7.0], self.SECOND: [3.0, 6.0, 7.0]}
        records = self.explain(batch_report(returns, {"BTCUSDT": check("REJECT", -1.0)}))
        first, second = records.pop(self.FIRST), records.pop(self.SECOND)
        self.assertEqual(first["family"], "momentum/long_trend/quick")
        self.assertEqual([(c["family"], c["horizon"], c["reason"])
                          for c in first["closed_combinations"]],
                         [("momentum/long_trend/quick", "SWING", "VALIDATION_FAILED")])
        self.assertEqual((second["outcome"], second["findings"][-1]["code"]),
                         ("WINNER_NOT_OPENED", "WINNER_NOT_OPENED"))
        self.assertEqual(second["failed_gates"], [])
        self.assertEqual((second["closed_combinations"], second["change_requests"]), ([], []))
        self.assertEqual(len(records), 4)
        for record in (first, second, *records.values()):
            # The year was opened once, so it is spent for every idea of the batch.
            self.assertEqual([row["role"] for row in record["data_used"]], ["DEVELOPMENT"] * 2)
        for record in records.values():
            self.assertEqual(record["closed_combinations"][0]["reason"],
                             "EVERY_CANDIDATE_LOSES_EVERY_YEAR")

    def test_a_batch_without_a_winner_opens_nothing(self) -> None:
        records = self.explain(batch_report({}))
        self.assertEqual({r["outcome"] for r in records.values()}, {"REJECT"})
        self.assertEqual({r["data_used"][1]["role"] for r in records.values()},
                         {"NOT_OPENED_BY_A_RECORDED_RUN"})
        self.assertEqual(feedback.summarize(list(records.values()))["trials_spent"],
                         {"binance_usdm": 24})
        self.assertEqual(len(feedback.summarize(list(records.values()))["outcomes"]), 6)

    def test_another_winner_or_another_batch_is_rejected(self) -> None:
        returns = {self.FIRST: [5.0, 6.0, 7.0], self.SECOND: [3.0, 6.0, 7.0]}
        value = batch_report(returns, {"BTCUSDT": check("PASS", 1.0)})
        self.assertEqual(self.explain(value)[self.FIRST]["outcome"], "FORWARD_SHADOW_REVIEW")
        [other] = set(value["idea_winner_ids"]) - {value["selected_candidate_id"]}
        for change in ({"selected_candidate_id": other}, {"batch_sha256": "0" * 64},
                       {"validation_opened": False}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.explain({**value, **change})

    def test_each_idea_gets_its_own_files_and_the_generator_reads_them(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runner.record_evaluation(root, runner.Evaluation("6", SHA),
                                     json.dumps(batch_report({})).encode(),
                                     lambda sha: read_batch_plan, SETTINGS)
            names = [str(p.relative_to(root)) for p in root.rglob("*.json")]
            self.assertEqual(len(names), 1 + 6 + 6)
            self.assertTrue(all(runner.PATHS.fullmatch(name) for name in names), names)
            closed = [json.loads(p.read_text()) for p in root.glob("closed/*.json")]
        config = runner.load(SETTINGS["proposals"]["generator"])
        for shut, drawn in (((), True), (closed, False)):
            ideas = {idea.key for idea, _ in generator.draw_ideas(config, set(), (), shut)}
            self.assertEqual(self.FIRST in ideas, drawn)


class AllCoinFeedbackTests(unittest.TestCase):
    NAME, GOOD = "breakout:SWING", {"breakout:SWING": [3.0, 4.0]}

    def explain(self, **values) -> dict[str, dict]:
        return {r["group"]: r for r in explain(coin_report(self.GOOD, **values))}

    def test_a_leader_must_also_pass_the_coin_checks(self) -> None:
        for values, gate, code, closed in (
            ({"share": 0.5}, "MOST_COINS_PROFIT", "LEADER_FAILS_THE_COIN_CHECKS", 0),
            ({"gone": -1.0}, "PROFIT_WITH_DELISTED_COINS", "LEADER_FAILS_THE_COIN_CHECKS", 0),
            ({"edge": "REJECT"}, "OVERFITTING_CHECKS", "VALIDATION_FAILED", 1),
            ({"validation_share": 0.5}, "MOST_COINS_PROFIT_IN_VALIDATION", "VALIDATION_FAILED", 1),
        ):
            with self.subTest(gate=gate):
                record = self.explain(**values)[self.NAME]
                self.assertEqual(record["failed_gates"], [gate])
                self.assertEqual([f["code"] for f in record["findings"]], [code])
                self.assertEqual(len(record["closed_combinations"]), closed)
        passed = self.explain()[self.NAME]
        self.assertEqual((passed["outcome"], passed["failed_gates"], passed["findings"]),
                         ("FORWARD_SHADOW_REVIEW", [], []))

    def test_the_data_of_both_exchanges_is_listed_as_used(self) -> None:
        def used(records):
            return {tuple((row["provider"], row["end_exclusive_utc"][:4], row["role"])
                          for row in r["data_used"]) for r in records.values()}

        pionex, binance = "pionex_public_futures", "binance_usdm"
        self.assertEqual(used(self.explain()), {(
            (pionex, "2025", "DEVELOPMENT"), (pionex, "2026", "DEVELOPMENT"),
            (binance, "2026", "DEVELOPMENT"))})
        self.assertEqual(used(self.explain(share=0.5)), {(
            (pionex, "2025", "DEVELOPMENT"), (pionex, "2026", "NOT_OPENED_BY_A_RECORDED_RUN"),
            (binance, "2025", "DEVELOPMENT"))})
        [old] = explain(report(family_result("trend_following", like_the_first_run)))
        summary = feedback.summarize([old, *self.explain().values()])
        self.assertEqual(summary["trials_spent"], {binance: 24, pionex: 64})
        self.assertEqual(len(summary["outcomes"]), 7)

    def test_two_years_or_all_coins_lead_to_no_request(self) -> None:
        value = coin_report({"trend_following:SWING": [-1.0, 5.0]})
        for row in value["groups"]["trend_following:POSITION"]["candidates"].values():
            row.update(fold_return_pct=[3.0, 4.0], worst_fold_return_pct=3.0, fold_trades=[9, 40])
        tested = [c for c in all_coins.panel_candidates(
            runner.load(COIN_PLAN), runner.load("config/strategy_research_loop_v0_1.json"))
            if (c.family, c.horizon) == ("trend_following", "POSITION")]
        group = value["groups"]["trend_following:POSITION"]
        group["selection"] = trend.select_candidate(tested, group["candidates"], POLICY)
        records = {r["group"]: r for r in explain(value)}
        self.assertIn("TOO_FEW_TRADES",
                      [f["code"] for f in records["trend_following:POSITION"]["findings"]])
        self.assertEqual([f["code"] for f in records["trend_following:SWING"]["findings"]],
                         ["NO_ELIGIBLE_CANDIDATE"])
        self.assertEqual([r["change_requests"] for r in records.values()], [[]] * 6)

    def test_checks_that_do_not_follow_from_the_numbers_are_rejected(self) -> None:
        for path, new in (("share", 0.1), ("coins_judged", 3)):
            value = coin_report(self.GOOD)
            value["groups"][self.NAME]["screen"]["breadth"][path] = new
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "coin checks"):
                explain(value)
        value = coin_report(self.GOOD)
        del value["groups"]["breakout:POSITION"]
        with self.assertRaisesRegex(ValueError, "groups"):
            explain(value)

    def test_each_group_gets_its_own_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runner.record_evaluation(root, runner.Evaluation("8", SHA),
                                     json.dumps(coin_report({})).encode(),
                                     lambda sha: runner.load, SETTINGS)
            names = [str(p.relative_to(root)) for p in root.rglob("*.json")]
        self.assertEqual(len(names), 1 + 6 + 6)
        self.assertTrue(all(runner.PATHS.fullmatch(name) for name in names), names)


class ReversalFeedbackTests(unittest.TestCase):
    NAME, CONTROL = "trendline_reversal:SWING", "trendline_reversal_control:SWING"
    # The earlier family and the control earn enough to win, but they are only compared.
    OTHERS = {"breakout:SWING": [5.0, 6.0], CONTROL: [2.0, 5.0]}

    def explain(self, own: list[float], **values) -> dict[str, dict]:
        value = reversal_report({**self.OTHERS, self.NAME: own}, **values)
        return {r["group"]: r for r in explain(value)}

    def test_only_the_reversal_gets_records_but_every_trial_counts(self) -> None:
        records = self.explain([3.0, 6.0])
        self.assertEqual(set(records), {self.NAME, "trendline_reversal:POSITION"})
        passed, lost = records[self.NAME], records["trendline_reversal:POSITION"]
        self.assertEqual((passed["outcome"], passed["findings"]), ("FORWARD_SHADOW_REVIEW", []))
        self.assertEqual([c["reason"] for c in lost["closed_combinations"]],
                         ["EVERY_CANDIDATE_LOSES_EVERY_YEAR"])
        self.assertEqual({len(r["trials"]) for r in records.values()}, {80})
        self.assertEqual([r["change_requests"] for r in records.values()], [[], []])
        # The earlier trials ran on the same history, so they are not counted twice.
        summary = feedback.summarize([*explain(coin_report({})), *records.values()])
        self.assertEqual(summary["trials_spent"], {"pionex_public_futures": 80})

    def test_the_rsi_condition_must_help_in_both_years(self) -> None:
        record = self.explain([9.0, 4.0], share=0.5)[self.NAME]
        self.assertEqual([f["code"] for f in record["findings"]],
                         ["LEADER_FAILS_THE_COIN_CHECKS", "RSI_CONDITION_ADDS_NOTHING"])
        self.assertEqual(record["findings"][1]["measured"],
                         {"trendline_reversal": [9.0, 4.0],
                          "trendline_reversal_control": [2.0, 5.0]})
        self.assertEqual(record["closed_combinations"], [])

    def test_a_selected_control_or_a_changed_comparison_is_rejected(self) -> None:
        def change(message, edit):
            value = reversal_report({**self.OTHERS, self.NAME: [3.0, 6.0]})
            edit(value)
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                explain(value)

        change("only a comparison", lambda v: v["groups"][self.CONTROL].update(
            outcome="FORWARD_SHADOW_REVIEW"))
        change("comparison does not follow", lambda v: v["comparison"]["SWING"].update(
            divergence_adds_value=False))
        change("groups", lambda v: v["groups"][self.CONTROL]["candidates"].popitem())


class CoinBatchFeedbackTests(unittest.TestCase):
    LEADER, IDEA = "macd_turn/none/balanced:POSITION", "macd_turn/none/POSITION/balanced"

    def test_a_later_batch_counts_every_trial_before_it(self) -> None:
        leader = "trend_pullback/none/quick:SWING"
        records = {r["group"]: r for r in explain(coin_batch_report(
            {leader: [3.0, 4.0], self.LEADER: [5.0, 6.0]}, SECOND_BATCH_PLAN, later.strategies))}
        self.assertEqual(len(records), 6)
        self.assertEqual(records[leader]["outcome"], "FORWARD_SHADOW_REVIEW")
        # An idea of the first batch is not judged again.
        self.assertNotIn(self.LEADER, records)
        self.assertEqual({len(r["trials"]) for r in records.values()}, {160})
        summary = feedback.summarize(
            [*explain(coin_batch_report({})), *explain(channel_report({})), *records.values()])
        self.assertEqual(summary["trials_spent"], {"pionex_public_futures": 160})

    def test_only_generated_ideas_get_records_but_every_trial_counts(self) -> None:
        # The reversal and a registered family would win, but they are only compared.
        others = {"trendline_reversal:SWING": [5.0, 6.0], "breakout:SWING": [5.0, 6.0]}
        records = {r["group"]: r for r in explain(
            coin_batch_report({**others, self.LEADER: [3.0, 4.0]}))}
        self.assertEqual(len(records), 6)
        self.assertEqual(records[self.LEADER]["outcome"], "FORWARD_SHADOW_REVIEW")
        # The plan names its own policy, and the shared plan names the older one.
        [source] = {g["threshold_source"] for g in records[self.LEADER]["gates"]
                    if g["gate"] == "OVERFITTING_CHECKS"}
        self.assertEqual(source, runner.load_plan(COIN_BATCH_PLAN)["decision"]["edge_policy"])
        self.assertEqual({len(r["trials"]) for r in records.values()}, {104})
        self.assertFalse(any(r["change_requests"] for r in records.values()))
        summary = feedback.summarize([*explain(reversal_report({})), *records.values()])
        self.assertEqual(summary["trials_spent"], {"pionex_public_futures": 104})

    def test_each_idea_gets_its_own_files_and_the_generator_reads_them(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            runner.record_evaluation(root, runner.Evaluation("10", SHA),
                                     json.dumps(coin_batch_report({})).encode(),
                                     lambda sha: runner.load, SETTINGS)
            names = [str(p.relative_to(root)) for p in root.rglob("*.json")]
            closed = [json.loads(p.read_text()) for p in root.glob("closed/*.json")]
        self.assertEqual(len(names), 1 + 6 + 6)
        self.assertTrue(all(runner.PATHS.fullmatch(name) for name in names), names)
        # The generator only skips what was closed on the history of its own budget.
        config = runner.load("config/strategy_generation_v0_2.json")
        self.assertEqual({c["data_window"]["provider"] for c in closed},
                         {runner.load(config["trial_budget"])["data"]["provider"]})
        for shut, drawn in (((), True), (closed, False)):
            ideas = {idea.key for idea, _ in generator.draw_ideas(config, set(), (), shut)}
            self.assertEqual(self.IDEA in ideas, drawn)

    def test_another_batch_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "recorded batch"):
            explain({**coin_batch_report({}), "batch_sha256": "0" * 64})


class ChannelMethodsFeedbackTests(unittest.TestCase):
    SHORT = "failed_breakout_short:SWING"

    def explain(self, control: list[float]) -> dict[str, dict]:
        value = channel_report({self.SHORT: [3.0, 6.0], "failed_breakout_short_control:SWING":
                                control, "trendline_reversal:SWING": [9.0, 9.0]})
        return {r["group"]: r for r in explain(value)}

    def test_each_method_is_judged_and_compared_with_its_own_control(self) -> None:
        records = self.explain([2.0, 5.0])
        self.assertEqual(set(records), {f"{m}:{h}" for m in channel.CONTROLS
                                        for h in ("SWING", "POSITION")})
        self.assertEqual({len(r["trials"]) for r in records.values()}, {136})
        short = records[self.SHORT]
        self.assertEqual((short["outcome"], short["findings"]), ("FORWARD_SHADOW_REVIEW", []))
        # A method and a control that lose the same leave no advantage.
        self.assertEqual([f["code"] for f in records["range_grid:SWING"]["findings"]],
                         ["EVERY_CANDIDATE_LOSES_EVERY_YEAR", "METHOD_NOT_BETTER_THAN_ITS_CONTROL"])
        [finding] = self.explain([4.0, 5.0])[self.SHORT]["findings"]
        self.assertEqual(finding, {
            "code": "METHOD_NOT_BETTER_THAN_ITS_CONTROL", "horizon": "SWING",
            "measured": {"method": [3.0, 6.0], "control": [4.0, 5.0]}})

    def test_a_changed_comparison_is_rejected(self) -> None:
        value = channel_report({})
        value["comparison"][self.SHORT]["better_than_control"] = True
        with self.assertRaisesRegex(ValueError, "comparison does not follow"):
            explain(value)


class EarlierYearsFeedbackTests(unittest.TestCase):
    def test_the_idea_closes_only_when_no_version_passed(self) -> None:
        value = earlier_years_report(
            EVERY_SIGNAL={"chance": 0.03, "timing": 0.2},
            ONLY_WHILE_BITCOIN_RISES={"worst": -6.0, "chance": 0.9})
        every, rising = explain(value)
        self.assertEqual([f["code"] for f in every["findings"]], [
            "PROFIT_COULD_BE_CHANCE", "TIMING_COULD_BE_CHANCE", "EVERY_FIXED_VERSION_FAILED"])
        # A loss needs no test against chance. This one came in the year when the coins fell.
        self.assertEqual([f["code"] for f in rising["findings"]],
                         ["PROFIT_ONLY_WHILE_THE_COINS_ROSE", "EVERY_FIXED_VERSION_FAILED"])
        self.assertEqual(rising["failed_gates"],
                         ["PROFIT_IN_EVERY_YEAR", "MEAN_RETURN_IS_SIGNIFICANT"])
        for record in (every, rising):
            self.assertEqual(
                [(c["family"], c["horizon"]) for c in record["closed_combinations"]],
                [("breakout", "POSITION")])
            self.assertIn("Close daily breakouts", record["plan_says_next"])
            self.assertEqual(record["change_requests"], [])

        every, rising = explain(earlier_years_report(EVERY_SIGNAL={"timing": 0.2}))
        self.assertEqual((every["outcome"], rising["outcome"]),
                         ("REJECT", "FORWARD_SHADOW_REVIEW"))
        self.assertEqual(every["closed_combinations"] + rising["closed_combinations"], [])
        self.assertIn("Ask the owner", rising["plan_says_next"])
        self.assertFalse(any(rising["authority"].values()))

    def test_the_years_count_as_used_and_each_version_as_one_trial(self) -> None:
        records = explain(earlier_years_report())
        summary = feedback.summarize(records)
        self.assertEqual(summary["trials_spent"], {"binance_usdm": 2})
        (used,) = summary["development_data"]
        self.assertEqual((used["start_utc"], used["end_exclusive_utc"], len(used["symbols"])),
                         ("2020-08-01T00:00:00Z", "2023-08-01T00:00:00Z", 192))
        self.assertEqual(records[0]["horizons"]["POSITION"]["settings_with_profit_every_year"], 12)
        self.assertNotIn("by_symbol", records[0]["evidence_not_recorded"])

    def test_a_later_version_on_the_same_years_has_a_stricter_test(self) -> None:
        strict = 0.05 / 3
        for chance, codes in ((0.02, ["PROFIT_COULD_BE_CHANCE", "EVERY_FIXED_VERSION_FAILED"]),
                              (0.01, [])):
            [record] = explain(earlier_years_report(
                BREAK_PLAN, alpha=strict, EVERY_SIGNAL={"chance": chance}))
            self.assertEqual([f["code"] for f in record["findings"]], codes)
            gate = next(g for g in record["gates"] if g["gate"] == "MEAN_RETURN_IS_SIGNIFICANT")
            self.assertAlmostEqual(gate["threshold"]["maximum_p_value"], strict)
        self.assertEqual(record["trials"], ["trendline_reversal_control:POSITION:EVERY_SIGNAL"])
        self.assertEqual(record["horizons"]["POSITION"]["settings"], 4)
        both = feedback.summarize([*explain(earlier_years_report()), record])
        self.assertEqual(both["trials_spent"], {"binance_usdm": 3})
        # The same years are listed once.
        self.assertEqual(len(both["development_data"]), 1)

    def test_a_verdict_that_does_not_follow_from_the_report_is_rejected(self) -> None:
        def checks(value):
            value["versions"][earlier.EVERY_SIGNAL]["bootstrap"]["p_value"] = 0.5

        def outcome(value):
            value["outcome"] = "REJECT"

        def settings(value):
            value["settings"].popitem()

        for change, message in ((checks, "recorded checks"), (outcome, "its versions"),
                                (settings, "differ from the plan")):
            value = earlier_years_report()
            change(value)
            with self.assertRaisesRegex(feedback.FeedbackError, message):
                explain(value)

    def test_a_generated_idea_keeps_its_name_from_the_batch(self) -> None:
        [record] = explain(earlier_years_report(
            THRUST_PLAN, alpha=0.05 / 4, EVERY_SIGNAL={"timing": 0.013}))
        self.assertEqual([f["code"] for f in record["findings"]],
                         ["TIMING_COULD_BE_CHANCE", "EVERY_FIXED_VERSION_FAILED"])
        self.assertEqual(record["trials"], ["volume_thrust/none/wide:SWING:EVERY_SIGNAL"])
        [closed] = record["closed_combinations"]
        self.assertEqual((closed["family"], closed["horizon"]),
                         ("volume_thrust/none/wide", "SWING"))
        self.assertIn(closed["family"], {r["family"] for r in explain(coin_batch_report({}))})
        self.assertIn("Close volume_thrust/none/SWING/wide", record["plan_says_next"])
        value = {**earlier_years_report(THRUST_PLAN, alpha=0.05 / 4), "idea": "another"}
        with self.assertRaisesRegex(feedback.FeedbackError, "idea differs"):
            explain(value)

    def test_each_version_gets_its_own_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            body = json.dumps(earlier_years_report(
                EVERY_SIGNAL={"stress": -1.0}, ONLY_WHILE_BITCOIN_RISES={"coins": 9})).encode()
            runner.record_evaluation(
                Path(folder), runner.Evaluation("11", SHA), body, lambda _: runner.load, SETTINGS)
            self.assertEqual(sorted(p.name for p in Path(folder).glob("closed/*")), [
                "11-breakout-position-every_signal-position.json",
                "11-breakout-position-only_while_bitcoin_rises-position.json"])


class HedgedFundingFeedbackTests(unittest.TestCase):
    def test_a_rejected_version_is_closed_with_its_causes(self) -> None:
        for change, failed, causes in (
            ({"chance": 0.03}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            ({"always": 6.0}, ["BETTER_THAN_ALWAYS_HEDGED"],
             ["METHOD_NOT_BETTER_THAN_ITS_CONTROL"]),
            ({"drawdown": 5.5}, ["PROFIT_EXCEEDS_DRAWDOWN"], []),
            ({"years": (4.0, -1.0), "drawdown": 2.0, "costs": 900.0}, ["PROFIT_IN_EVERY_YEAR"],
             ["COSTS_LARGER_THAN_PROFIT"]),
            ({"years": (4.0, -1.0), "drawdown": 2.0, "gap": -850.0}, ["PROFIT_IN_EVERY_YEAR"],
             ["NO_PROFIT_BEFORE_COSTS"]),
        ):
            with self.subTest(change):
                [record] = explain(hedged_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual({f["code"] for f in record["findings"]},
                                 {"EVERY_FIXED_VERSION_FAILED", *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["horizon"]),
                                 ("hedged_funding", "POSITION"))
                self.assertIn("Close hedged funding", record["plan_says_next"])

    def test_a_pass_only_leads_to_the_second_test(self) -> None:
        [record] = explain(hedged_report())
        self.assertEqual((record["outcome"], record["failed_gates"]), ("EARLIER_YEARS_TEST", []))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertIn("Plan the same version once on Binance", record["plan_says_next"])
        self.assertFalse(any(record["authority"].values()))
        chance = next(g for g in record["gates"] if g["gate"] == "MEAN_RETURN_IS_SIGNIFICANT")
        self.assertEqual(chance["threshold"], {"maximum_p_value": 0.025})

    def test_both_markets_and_the_control_count_as_used(self) -> None:
        records = explain(hedged_report())
        summary = feedback.summarize(records)
        self.assertEqual(summary["trials_spent"], {"pionex_public_futures": 2})
        self.assertEqual(
            {(d["provider"], d["symbols"][0], len(d["symbols"]), d["end_exclusive_utc"])
             for d in summary["development_data"]},
            {("pionex_public_futures", "AAVE_USDT_PERP", 147, "2025-08-01T00:00:00Z"),
             ("pionex_public_spot", "AAVE_USDT", 147, "2025-08-01T00:00:00Z")})
        self.assertEqual(records[0]["evidence_not_recorded"], ["exit_reasons", "by_market_state"])

    def test_a_verdict_that_does_not_follow_from_the_report_is_rejected(self) -> None:
        for key, number in (("always_hedged_total_return_pct", 9.0), ("daily_drawdown_pct", 9.0)):
            value = hedged_report()
            value["result"][key] = number
            with self.assertRaisesRegex(feedback.FeedbackError, "recorded checks"):
                explain(value)


class FundingPortfolioFeedbackTests(unittest.TestCase):
    def test_a_rejected_version_is_closed_with_its_causes(self) -> None:
        for change, failed, causes in (
            # One sixth of the policy alpha, not the half that the first version could use.
            ({"chance": 0.009}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            ({"always": 11.0}, ["BETTER_THAN_ALWAYS_HEDGED"],
             ["METHOD_NOT_BETTER_THAN_ITS_CONTROL"]),
            ({"idle": 11.0}, ["BETTER_THAN_DOLLAR_INTEREST"], ["NOT_BETTER_THAN_IDLE_DOLLARS"]),
            ({"years": (9.0, -0.5, 1.0), "costs": 900.0}, ["PROFIT_IN_EVERY_YEAR"],
             ["COSTS_LARGER_THAN_PROFIT"]),
        ):
            with self.subTest(change):
                [record] = explain(funding_portfolio_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual({f["code"] for f in record["findings"]},
                                 {"EVERY_FIXED_VERSION_FAILED", *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["data_window"]["provider"]),
                                 ("hedged_funding", "binance_usdm"))
                self.assertIn("Close hedged funding", record["plan_says_next"])

    def test_a_pass_only_leads_to_the_second_test(self) -> None:
        [record] = explain(funding_portfolio_report())
        self.assertEqual((record["outcome"], record["failed_gates"]),
                         ("PIONEX_CLOSED_YEAR_TEST", []))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertIn("Only a second pass leads to Shadow", record["plan_says_next"])
        self.assertFalse(any(record["authority"].values()))
        # The costs include the spot leg. They come from the plan of the first version.
        self.assertEqual(record["costs_bps_per_side"],
                         runner.load(HEDGED_PLAN)["costs_bps_per_side"])
        plan = runner.load_plan(FUNDING_PORTFOLIO_PLAN)
        summary = feedback.summarize([*explain(hedged_report()), record])
        self.assertEqual(summary["trials_spent"], {
            "pionex_public_futures": 2, "binance_usdm": plan["trial_budget"]["used_by_this_plan"]})
        spot = next(d for d in summary["development_data"] if d["provider"] == "binance_spot")
        self.assertIn("SHIBUSDT", spot["symbols"])
        self.assertEqual((spot["start_utc"], spot["end_exclusive_utc"], len(spot["symbols"])),
                         ("2020-08-01T00:00:00Z", "2023-08-01T00:00:00Z",
                          len(plan["data"]["coins"])))


class VenueGapFeedbackTests(unittest.TestCase):
    def test_a_rejected_version_is_closed_with_its_causes(self) -> None:
        for change, failed, causes in (
            # One seventh of the policy alpha is 0.00714.
            ({"chance": 0.008}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            ({"always": 11.0}, ["BETTER_THAN_ALWAYS_HEDGED"],
             ["METHOD_NOT_BETTER_THAN_ITS_CONTROL"]),
            ({"idle": 11.0}, ["BETTER_THAN_DOLLAR_INTEREST"], ["NOT_BETTER_THAN_IDLE_DOLLARS"]),
            ({"years": (11.0, -0.5), "gap": -900.0}, ["PROFIT_IN_EVERY_YEAR"],
             ["NO_PROFIT_BEFORE_COSTS"]),
        ):
            with self.subTest(change):
                [record] = explain(venue_gap_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual({f["code"] for f in record["findings"]},
                                 {"EVERY_FIXED_VERSION_FAILED", *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["horizon"]),
                                 ("venue_funding_gap", "POSITION"))
                self.assertIn("Close the funding gap", record["plan_says_next"])

    def test_a_pass_counts_the_years_of_both_exchanges_as_used(self) -> None:
        [record] = explain(venue_gap_report())
        self.assertEqual((record["outcome"], record["failed_gates"], len(record["gates"])),
                         ("PIONEX_CLOSED_YEAR_TEST", [], 10))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertIn("Only a second pass leads to Shadow", record["plan_says_next"])
        self.assertFalse(any(record["authority"].values()))
        view = record["horizons"]["POSITION"]
        self.assertEqual((view["average_days_held"],
                          view["share_of_trades_short_on_the_second_exchange"]), (6.0, 0.7))
        summary = feedback.summarize([record])
        self.assertEqual(summary["trials_spent"], {"binance_usdm": 1})
        self.assertEqual(
            [(d["provider"], d["symbols"][:1], len(d["symbols"]), d["start_utc"],
              d["end_exclusive_utc"]) for d in summary["development_data"]],
            [(name, [first], 182, "2023-08-01T00:00:00Z", "2025-08-01T00:00:00Z")
             for name, first in (("binance_usdm", "1000BONKUSDT"),
                                 ("hyperliquid_public_info", "kBONK"))])

    def test_another_exchange_or_setting_is_rejected(self) -> None:
        for change, reason in (({"second_provider": "another"}, "second exchange"),
                               ({"settings": {}}, "differ from the plan")):
            with self.assertRaisesRegex(feedback.FeedbackError, reason):
                explain({**venue_gap_report(), **change})


class HedgedForwardFeedbackTests(unittest.TestCase):
    def test_a_rejection_names_its_causes_and_closes_the_idea(self) -> None:
        gone = [f"{coin}_USDT_PERP" for coin in ("AAVE", "ADA", "ALGO")]
        for change, failed, causes in (
            # One quarter of the policy alpha is 0.0125.
            ({"chance": 0.013}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            ({"left": gone, "idle": 3.3}, ["PROFIT_COVERS_COINS_THAT_LEFT"],
             ["PROFIT_DOES_NOT_COVER_COINS_THAT_LEFT"]),
            # Both checks fail, but idle dollars already explain it.
            ({"idle": 3.6}, ["BETTER_THAN_DOLLAR_INTEREST", "PROFIT_COVERS_COINS_THAT_LEFT"],
             ["NOT_BETTER_THAN_IDLE_DOLLARS"]),
            ({"quarters": (4.0, -0.2)}, ["PROFIT_IN_EVERY_YEAR"], []),
        ):
            with self.subTest(change):
                [record] = explain(hedged_forward_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual({f["code"] for f in record["findings"]},
                                 {"EVERY_FIXED_VERSION_FAILED", *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["data_window"]["start_utc"]),
                                 ("hedged_funding", "2027-01-01T00:00:00Z"))
                self.assertIn("Close hedged funding for good", record["plan_says_next"])

    def test_a_pass_leads_to_shadow_and_counts_as_a_trial_of_its_own(self) -> None:
        [record] = explain(hedged_forward_report(left=["AAVE_USDT_PERP"]))
        self.assertEqual((record["outcome"], record["failed_gates"], len(record["gates"])),
                         ("SHADOW_WITH_BOTH_LEGS", [], 11))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertFalse(any(record["authority"].values()))
        view = record["horizons"]["POSITION"]
        self.assertEqual((view["parts_of_the_year_start_utc"], view["coins_that_left"]),
                         (["2027-01-01T00:00:00Z", "2027-04-01T00:00:00Z"], ["AAVE_USDT_PERP"]))
        summary = feedback.summarize([*explain(hedged_report()), record])
        self.assertEqual(summary["trials_spent"], {"pionex_public_futures": 3})
        self.assertIn(("pionex_public_spot", "AAVE_USDT", 134, "2027-07-01T00:00:00Z"),
                      {(d["provider"], d["symbols"][0], len(d["symbols"]), d["end_exclusive_utc"])
                       for d in summary["development_data"]})

    def test_a_charge_that_does_not_follow_from_the_plan_is_rejected(self) -> None:
        value = hedged_forward_report(idle=3.3)
        value["result"]["coins_that_left"] = [
            "AAVE_USDT_PERP", "ADA_USDT_PERP", "ALGO_USDT_PERP"]
        with self.assertRaisesRegex(feedback.FeedbackError, "recorded checks"):
            explain(value)


class RotationFeedbackTests(unittest.TestCase):
    def test_a_rejection_names_its_causes(self) -> None:
        for change, failed, causes in (
            ({"ranking": 0.4}, ["RANKING_IS_SIGNIFICANT"],
             ["RANKING_NOT_BETTER_THAN_RANDOM_COINS"]),
            ({"chance": 0.03}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            # More return with more risk than the control is not enough.
            ({"control": (20.0, 1.1)}, ["BETTER_THAN_EVERY_COIN"],
             ["METHOD_NOT_BETTER_THAN_ITS_CONTROL"]),
            ({"years": (30.0, -5.0), "market": (50.0, -20.0)}, ["PROFIT_IN_EVERY_YEAR"],
             ["PROFIT_ONLY_WHILE_THE_COINS_ROSE"]),
            ({"years": (30.0, -5.0), "price": 8.0}, ["PROFIT_IN_EVERY_YEAR"],
             ["COSTS_LARGER_THAN_PROFIT"]),
            ({"years": (30.0, -5.0), "price": 3.0}, ["PROFIT_IN_EVERY_YEAR"],
             ["NO_PROFIT_BEFORE_COSTS"]),
        ):
            with self.subTest(change):
                [record] = explain(rotation_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual({f["code"] for f in record["findings"]},
                                 {"EVERY_FIXED_VERSION_FAILED", *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["horizon"]),
                                 ("coin_rotation", "POSITION"))
                self.assertIn("Close this rotation", record["plan_says_next"])

    def test_a_pass_only_leads_to_the_second_test(self) -> None:
        [record] = explain(rotation_report())
        self.assertEqual((record["outcome"], record["failed_gates"]), ("EARLIER_YEARS_TEST", []))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertIn("Binance 2020-08 to 2023-07", record["plan_says_next"])
        self.assertFalse(any(record["authority"].values()))
        summary = feedback.summarize([record])
        # The budget counts each setting. The closed year is not in the data.
        self.assertEqual(summary["trials_spent"], {"pionex_public_futures": 8})
        self.assertEqual({(d["provider"], d["end_exclusive_utc"])
                          for d in summary["development_data"]},
                         {("pionex_public_futures", "2025-08-01T00:00:00Z"),
                          ("binance_usdm", "2025-08-01T00:00:00Z")})

    def test_a_changed_report_is_rejected(self) -> None:
        value = rotation_report()
        value["result"]["ranking"]["p_value"] = 0.5
        with self.assertRaisesRegex(feedback.FeedbackError, "recorded checks"):
            explain(value)
        value = rotation_report()
        value["settings"].popitem()
        with self.assertRaisesRegex(feedback.FeedbackError, "differs from the plan"):
            explain(value)


class LongShortFeedbackTests(unittest.TestCase):
    def test_each_failed_check_names_its_cause(self) -> None:
        falls = {"years": (30.0, -5.0, -5.0)}
        for change, failed, causes in (
            ({"beta": -0.3}, ["LITTLE_MARKET_RISK"], ["MARKET_RISK_NOT_REMOVED"]),
            # The limit is one fifth of the policy alpha, because four versions came before.
            ({"chance": 0.012}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            ({"ranking": 0.012}, ["RANKING_IS_SIGNIFICANT"],
             ["RANKING_NOT_BETTER_THAN_RANDOM_COINS"]),
            (falls, ["PROFIT_IN_EVERY_YEAR"], ["PROFIT_ONLY_WHILE_THE_COINS_ROSE"]),
            ({**falls, "market": (-9.0, 9.0, 9.0), "short": (-30.0, 9.0, 8.0)},
             ["PROFIT_IN_EVERY_YEAR"], ["ONLY_ONE_SIDE_EARNED"]),
            ({**falls, "market": (-9.0, 9.0, 9.0), "price": 3.0}, ["PROFIT_IN_EVERY_YEAR"],
             ["COSTS_LARGER_THAN_PROFIT"]),
        ):
            with self.subTest(change):
                [record] = explain(long_short_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual({f["code"] for f in record["findings"]},
                                 {"EVERY_FIXED_VERSION_FAILED", *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["horizon"]),
                                 ("coin_long_short", "POSITION"))
                self.assertIn("Close the ranking of coins", record["plan_says_next"])

    def test_a_pass_only_leads_to_the_second_test(self) -> None:
        [record] = explain(long_short_report())
        self.assertEqual((record["outcome"], record["failed_gates"]),
                         ("PIONEX_CLOSED_YEAR_TEST", []))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertIn("Only a second pass leads to Shadow", record["plan_says_next"])
        self.assertFalse(any(record["authority"].values()))
        summary = feedback.summarize([record])
        plan = runner.load_plan(LONG_SHORT_PLAN)
        self.assertEqual(summary["trials_spent"],
                         {"binance_usdm": plan["trial_budget"]["used_by_this_plan"]})
        (used,) = summary["development_data"]
        self.assertEqual((used["start_utc"], used["end_exclusive_utc"], len(used["symbols"])),
                         ("2020-08-01T00:00:00Z", "2023-08-01T00:00:00Z",
                          len(plan["data"]["coins"])))

    def test_a_changed_report_is_rejected(self) -> None:
        value = long_short_report()
        value["result"]["market_beta"] = None
        with self.assertRaisesRegex(feedback.FeedbackError, "recorded checks"):
            explain(value)


class FundingRankFeedbackTests(unittest.TestCase):
    def test_each_failed_check_names_its_cause(self) -> None:
        for change, failed, causes in (
            # The limit is one eighth of the policy alpha, because seven versions came before.
            ({"chance": 0.007}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            ({"ranking": 0.007}, ["RANKING_IS_SIGNIFICANT"],
             ["RANKING_NOT_BETTER_THAN_RANDOM_COINS"]),
            ({"beta": 0.3}, ["LITTLE_MARKET_RISK"], ["MARKET_RISK_NOT_REMOVED"]),
            # Funding alone does not carry the account when prices take more than it pays.
            ({"years": (30.0, -5.0, -5.0), "market": (-9.0, 9.0, 9.0), "price": -6.0},
             ["PROFIT_IN_EVERY_YEAR"], ["NO_PROFIT_BEFORE_COSTS"]),
        ):
            with self.subTest(change):
                [record] = explain(funding_rank_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual({f["code"] for f in record["findings"]},
                                 {"EVERY_FIXED_VERSION_FAILED", *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["horizon"]),
                                 ("funding_rank", "POSITION"))
                self.assertIn("Close the ranking of coins by their funding",
                              record["plan_says_next"])

    def test_a_pass_only_leads_to_the_second_test(self) -> None:
        [record] = explain(funding_rank_report())
        self.assertEqual((record["outcome"], record["failed_gates"]),
                         ("PIONEX_CLOSED_YEAR_TEST", []))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertIn("Only a second pass leads to Shadow", record["plan_says_next"])
        self.assertFalse(any(record["authority"].values()))
        self.assertEqual(feedback.summarize([record])["trials_spent"], {"binance_usdm": 1})

    def test_the_settings_of_another_ranking_are_rejected(self) -> None:
        value = funding_rank_report()
        value["settings"] = long_short_report()["settings"]
        with self.assertRaisesRegex(feedback.FeedbackError, "differs from the plan"):
            explain(value)


class LearnedRankFeedbackTests(unittest.TestCase):
    def test_each_failed_check_names_its_cause(self) -> None:
        falls = {"years": (30.0, -5.0, -5.0), "market": (-9.0, 9.0, 9.0)}
        for change, failed, causes in (
            # The limit is one ninth of the policy alpha, because eight versions came before.
            ({"chance": 0.006}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            ({"ranking": 0.006}, ["RANKING_IS_SIGNIFICANT"],
             ["RANKING_NOT_BETTER_THAN_RANDOM_COINS"]),
            ({**falls, "price": 3.0}, ["PROFIT_IN_EVERY_YEAR"], ["COSTS_LARGER_THAN_PROFIT"]),
            # Half of the days without a forecast is not yet most of them.
            ({**falls, "untrained": 497}, ["PROFIT_IN_EVERY_YEAR"], []),
            ({**falls, "untrained": 498}, ["PROFIT_IN_EVERY_YEAR"],
             ["MODEL_HAD_NO_FORECAST_ON_MOST_DAYS"]),
        ):
            with self.subTest(change):
                [record] = explain(learned_rank_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual({f["code"] for f in record["findings"]},
                                 {"EVERY_FIXED_VERSION_FAILED", *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["horizon"]),
                                 ("learned_rank", "POSITION"))
                self.assertIn("Close the ranking by a model", record["plan_says_next"])

    def test_a_pass_only_leads_to_the_second_test(self) -> None:
        value = learned_rank_report()
        [record] = explain(value)
        self.assertEqual((record["outcome"], record["failed_gates"]),
                         ("PIONEX_CLOSED_YEAR_TEST", []))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertIn("Only a second pass leads to Shadow", record["plan_says_next"])
        self.assertFalse(any(record["authority"].values()))
        self.assertEqual(record["horizons"]["POSITION"]["model"], value["model"])
        self.assertEqual(feedback.summarize([record])["trials_spent"], {"binance_usdm": 1})


class NewListingFeedbackTests(unittest.TestCase):
    def test_each_failed_check_names_its_cause(self) -> None:
        falls = {"years": (-9.0, 30.0, 5.0, 4.0, 3.0)}
        for change, failed, causes in (
            # The limit is one eleventh of the policy alpha, because ten tests came before.
            ({"chance": 0.005}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            ({"ranking": 0.005}, ["RANKING_IS_SIGNIFICANT"],
             ["RANKING_NOT_BETTER_THAN_RANDOM_COINS"]),
            (falls, ["PROFIT_IN_EVERY_YEAR"], []),
            # Most new coins fell in the losing year, but a few rose so far that the average rose.
            ({**falls, "moves": (4.0, -14.0)}, ["PROFIT_IN_EVERY_YEAR"],
             ["A_FEW_COINS_ROSE_TOO_FAR"]),
            ({**falls, "moves": (4.0, 2.0)}, ["PROFIT_IN_EVERY_YEAR"], []),
        ):
            with self.subTest(change):
                [record] = explain(new_listing_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual({f["code"] for f in record["findings"]},
                                 {"EVERY_FIXED_VERSION_FAILED", *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["horizon"]),
                                 ("new_listing_short", "POSITION"))
                self.assertIn("Close the short sale of new coins", record["plan_says_next"])
        [found] = [f for f in explain(new_listing_report(**falls, moves=(4.0, -14.0)))[0]["findings"]
                   if f["code"] == "A_FEW_COINS_ROSE_TOO_FAR"]
        self.assertEqual([row["year"] for row in found["measured"]["years"]], [1])

    def test_a_pass_only_leads_to_the_second_test(self) -> None:
        value = new_listing_report()
        [record] = explain(value)
        self.assertEqual((record["outcome"], record["failed_gates"]),
                         ("PIONEX_CLOSED_YEAR_TEST", []))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertIn("Only a second pass leads to Shadow", record["plan_says_next"])
        self.assertFalse(any(record["authority"].values()))
        self.assertEqual(record["horizons"]["POSITION"]["new_coins"], value["new_coins"])
        self.assertEqual(feedback.summarize([record])["trials_spent"], {"binance_usdm": 1})
        [used] = record["data_used"]
        self.assertEqual((used["start_utc"], used["end_exclusive_utc"]),
                         ("2020-08-01T00:00:00Z", "2025-08-01T00:00:00Z"))


class OrderFlowFeedbackTests(unittest.TestCase):
    def test_each_failed_check_names_its_cause(self) -> None:
        for change, failed, causes in (
            # The limit is one twelfth of the policy alpha, because eleven tests came before.
            ({"chance": 0.0045}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            ({"ranking": 0.0045}, ["RANKING_IS_SIGNIFICANT"],
             ["RANKING_NOT_BETTER_THAN_RANDOM_COINS"]),
            ({"years": (30.0, -5.0, 5.0, 4.0, 3.0), "price": 3.0}, ["PROFIT_IN_EVERY_YEAR"],
             ["COSTS_LARGER_THAN_PROFIT"]),
        ):
            with self.subTest(change):
                [record] = explain(order_flow_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual({f["code"] for f in record["findings"]},
                                 {"EVERY_FIXED_VERSION_FAILED", *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["horizon"]),
                                 ("order_flow_rank", "POSITION"))
                self.assertIn("Close the ranking by taker flow", record["plan_says_next"])

    def test_a_pass_only_leads_to_the_second_test(self) -> None:
        [record] = explain(order_flow_report())
        self.assertEqual((record["outcome"], record["failed_gates"]),
                         ("PIONEX_CLOSED_YEAR_TEST", []))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertIn("Only a second pass leads to Shadow", record["plan_says_next"])
        self.assertFalse(any(record["authority"].values()))
        self.assertEqual(feedback.summarize([record])["trials_spent"], {"binance_usdm": 1})


class LowVolumeFeedbackTests(unittest.TestCase):
    def test_a_rejection_names_its_causes_and_a_pass_only_leads_to_the_second_test(self) -> None:
        losing = (30.0, -5.0, 5.0, 4.0, 3.0)
        for change, failed, causes in (
            # The limit is one fourteenth of the policy alpha, because thirteen tests came before.
            ({"chance": 0.0036}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            ({"ranking": 0.0036}, ["RANKING_IS_SIGNIFICANT"],
             ["RANKING_NOT_BETTER_THAN_RANDOM_COINS"]),
            ({"years": losing, "price": 3.0}, ["PROFIT_IN_EVERY_YEAR"],
             ["COSTS_LARGER_THAN_PROFIT"]),
            ({"years": losing, "price": -9.0}, ["PROFIT_IN_EVERY_YEAR"],
             ["NO_PROFIT_BEFORE_COSTS"]),
        ):
            with self.subTest(change):
                [record] = explain(low_volume_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual({f["code"] for f in record["findings"]},
                                 {"EVERY_FIXED_VERSION_FAILED", *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["horizon"]),
                                 ("low_volume_reversal", "POSITION"))
                self.assertIn("Close the reversal of one day", record["plan_says_next"])
        [record] = explain(low_volume_report())
        self.assertEqual((record["outcome"], record["failed_gates"]),
                         ("PIONEX_CLOSED_YEAR_TEST", []))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertFalse(any(record["authority"].values()))
        # This plan has a higher slippage than the plan that its data come from.
        self.assertEqual(record["costs_bps_per_side"]["base"], {"fee": 5.0, "slippage": 10.0})


class DynamicGridFeedbackTests(unittest.TestCase):
    def test_a_rejection_names_its_causes(self) -> None:
        losing = (30.0, -5.0, 5.0, 4.0, 3.0)
        control = "METHOD_NOT_BETTER_THAN_ITS_CONTROL"
        for change, failed, causes in (
            ({"chance": 0.0034}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            ({"holding": (600.0, 0.4)}, ["MORE_PROFIT_THAN_HOLDING"], [control]),
            ({"holding": (600.0, 1.1)},
             ["MORE_PROFIT_THAN_HOLDING", "BETTER_SHARPE_THAN_HOLDING"], [control]),
            ({"years": losing, "market": (20.0, -4.0, 3.0, 9.0, 3.0)}, ["PROFIT_IN_EVERY_YEAR"],
             ["PROFIT_ONLY_WHILE_THE_COINS_ROSE"]),
            ({"years": losing, "price": 9.0}, ["PROFIT_IN_EVERY_YEAR"],
             ["COSTS_LARGER_THAN_PROFIT"]),
        ):
            with self.subTest(change):
                [record] = explain(dynamic_grid_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual(sorted(f["code"] for f in record["findings"]),
                                 sorted(["EVERY_FIXED_VERSION_FAILED", *causes]))
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["data_window"]["symbols"]),
                                 ("dynamic_grid", ["BTCUSDT", "ETHUSDT"]))
                self.assertIn("Keep the numbers as a control", record["plan_says_next"])

    def test_a_pass_only_leads_to_a_plan_for_all_coins(self) -> None:
        [record] = explain(dynamic_grid_report())
        self.assertEqual((record["outcome"], record["failed_gates"], len(record["gates"])),
                         ("PLAN_FOR_ALL_COINS", [], 6))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertIn("Nothing goes to Paper from this run", record["plan_says_next"])
        self.assertFalse(any(record["authority"].values()))
        view = record["horizons"]["POSITION"]
        self.assertEqual((view["settings"], len(view["grids"]), set(view["coin_year_return_pct"])),
                         (4, 4, {"BTCUSDT", "ETHUSDT"}))
        self.assertEqual(record["evidence_not_recorded"], ["exit_reasons", "by_market_state"])
        self.assertEqual(feedback.summarize([record])["trials_spent"], {"binance_usdm": 1})

    def test_a_check_that_only_other_plans_have_is_rejected(self) -> None:
        value = dynamic_grid_report()
        value["result"]["checks"]["enough_coins"] = True
        with self.assertRaisesRegex(feedback.FeedbackError, "recorded checks"):
            explain(value)


class LaterYearsFeedbackTests(unittest.TestCase):
    def test_each_failed_check_names_its_part_and_its_cause(self) -> None:
        for change, failed, causes in (
            # The new years have the whole policy alpha, and all years one tenth of it.
            ({"new": {"chance": 0.06}}, ["NEW_YEARS_MEAN_RETURN_IS_SIGNIFICANT"],
             [("PROFIT_COULD_BE_CHANCE", "new_years")]),
            ({"every": {"chance": 0.006}}, ["ALL_YEARS_MEAN_RETURN_IS_SIGNIFICANT"],
             [("PROFIT_COULD_BE_CHANCE", "all_years")]),
            ({"new": {"ranking": 0.06}}, ["NEW_YEARS_RANKING_IS_SIGNIFICANT"],
             [("RANKING_NOT_BETTER_THAN_RANDOM_COINS", "new_years")]),
            ({"shift": 1.5}, ["VERSION_IS_UNCHANGED"], []),
            ({"new": {"years": (-9.0, 3.0), "market": (9.0, -9.0)}},
             ["NEW_YEARS_PROFIT_IN_EVERY_YEAR", "NEW_YEARS_PROFIT_EXCEEDS_DRAWDOWN",
              "ALL_YEARS_PROFIT_IN_EVERY_YEAR"],
             [("PROFIT_DID_NOT_CONTINUE_ON_NEW_YEARS", None)]),
        ):
            with self.subTest(change):
                [record] = explain(later_years_report(**change))
                self.assertEqual((record["outcome"], record["failed_gates"]), ("REJECT", failed))
                self.assertEqual({(f["code"], f.get("part")) for f in record["findings"]},
                                 {("EVERY_FIXED_VERSION_FAILED", None), *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["horizon"]),
                                 ("learned_rank", "POSITION"))
                self.assertEqual(closed["data_window"]["end_exclusive_utc"],
                                 "2025-08-01T00:00:00Z")
                self.assertIn("only be watched on new prices", record["plan_says_next"])

    def test_a_pass_leads_to_the_closed_year_and_counts_another_trial(self) -> None:
        [first] = explain(learned_rank_report())
        [record] = explain(later_years_report())
        self.assertEqual((record["outcome"], record["failed_gates"]),
                         ("PIONEX_CLOSED_YEAR_TEST", []))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertEqual(len(record["gates"]), 17)
        self.assertIn("Only a second pass leads to Shadow", record["plan_says_next"])
        self.assertFalse(any(record["authority"].values()))
        figures = record["horizons"]["POSITION"]
        self.assertEqual((len(figures["year_return_pct"]),
                          len(figures["all_years"]["year_return_pct"])), (2, 5))
        summary = feedback.summarize([first, record])
        self.assertEqual(summary["trials_spent"], {"binance_usdm": 2})
        plan = runner.load_plan(LATER_YEARS_PLAN)
        self.assertEqual(len(record["data_used"][0]["symbols"]), len(plan["data"]["coins"]))

    def test_a_changed_report_is_rejected(self) -> None:
        for change, reason in (
            (lambda v: v["known_years"].update(version_is_unchanged=False), "first test"),
            (lambda v: v["all_years"]["result"].update(outcome="REJECT"), "one part"),
            (lambda v: v["all_years"]["result"].update(coins_held=3), "recorded checks"),
            (lambda v: v.update(outcome="REJECT"), "does not follow from its gates"),
        ):
            with self.subTest(reason):
                value = later_years_report()
                change(value)
                with self.assertRaisesRegex(feedback.FeedbackError, reason):
                    explain(value)


class TrendEnsembleFeedbackTests(unittest.TestCase):
    def test_each_failed_check_names_its_cause(self) -> None:
        falls = {"years": (30.0, -5.0, -5.0)}
        for change, failed, causes in (
            # The limit is one seventh of the policy alpha, because six versions came before.
            ({"chance": 0.008}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            ({"timing": 0.008}, ["TIMING_IS_SIGNIFICANT"], ["TIMING_COULD_BE_CHANCE"]),
            ({"control": 1.1}, ["BETTER_SHARPE_THAN_ALWAYS_HELD"],
             ["METHOD_NOT_BETTER_THAN_ITS_CONTROL"]),
            (falls, ["PROFIT_IN_EVERY_YEAR"], ["PROFIT_ONLY_WHILE_THE_COINS_ROSE"]),
            ({**falls, "market": (9.0, 9.0, 9.0), "price": 3.0}, ["PROFIT_IN_EVERY_YEAR"],
             ["NO_PROFIT_BEFORE_COSTS"]),
            # Without a profit there is no profit that could be chance.
            ({"years": (5.0, -9.0, -9.0), "market": (9.0, 9.0, 9.0), "timing": 0.5},
             ["PROFIT_IN_EVERY_YEAR", "TIMING_IS_SIGNIFICANT", "PROFIT_EXCEEDS_DRAWDOWN"], []),
        ):
            with self.subTest(change):
                [record] = explain(trend_ensemble_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual({f["code"] for f in record["findings"]},
                                 {"EVERY_FIXED_VERSION_FAILED", *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["horizon"]),
                                 ("trend_ensemble", "POSITION"))
                self.assertIn("Close trend following", record["plan_says_next"])

    def test_a_pass_only_leads_to_the_second_test(self) -> None:
        [record] = explain(trend_ensemble_report())
        self.assertEqual((record["outcome"], record["failed_gates"]),
                         ("PIONEX_CLOSED_YEAR_TEST", []))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertIn("Only a second pass leads to Shadow", record["plan_says_next"])
        self.assertFalse(any(record["authority"].values()))
        self.assertEqual(record["horizons"]["POSITION"]["settings"], 9)
        plan = runner.load_plan(TREND_ENSEMBLE_PLAN)
        self.assertEqual(feedback.summarize([record])["trials_spent"],
                         {"binance_usdm": plan["trial_budget"]["used_by_this_plan"]})

    def test_another_set_of_lengths_is_rejected(self) -> None:
        value = trend_ensemble_report()
        value["settings"].popitem()
        with self.assertRaisesRegex(feedback.FeedbackError, "differs from the plan"):
            explain(value)


class CrashReboundFeedbackTests(unittest.TestCase):
    def test_each_failed_check_names_its_cause(self) -> None:
        falls = {"years": (30.0, -5.0, 5.0, 4.0, 3.0)}
        for change, failed, causes in (
            # The limit is one thirteenth of the policy alpha, because twelve tests came before.
            ({"chance": 0.004}, ["MEAN_RETURN_IS_SIGNIFICANT"], ["PROFIT_COULD_BE_CHANCE"]),
            ({"moment": 0.004}, ["MOMENT_IS_SIGNIFICANT"],
             ["ENTRY_NOT_BETTER_THAN_RANDOM_MOMENTS"]),
            ({"control": 1.1}, ["BETTER_SHARPE_THAN_ALWAYS_HELD"],
             ["METHOD_NOT_BETTER_THAN_ITS_CONTROL"]),
            ({**falls, "price": 10.0}, ["PROFIT_IN_EVERY_YEAR"], ["COSTS_LARGER_THAN_PROFIT"]),
            ({**falls, "price": 3.0}, ["PROFIT_IN_EVERY_YEAR"], ["NO_PROFIT_BEFORE_COSTS"]),
        ):
            with self.subTest(change):
                [record] = explain(crash_rebound_report(**change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual({f["code"] for f in record["findings"]},
                                 {"EVERY_FIXED_VERSION_FAILED", *causes})
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["horizon"]),
                                 ("crash_rebound", "POSITION"))
                self.assertIn("Close the purchase after a sudden fall", record["plan_says_next"])

    def test_a_pass_only_leads_to_the_second_test(self) -> None:
        value = crash_rebound_report()
        [record] = explain(value)
        self.assertEqual((record["outcome"], record["failed_gates"]),
                         ("PIONEX_CLOSED_YEAR_TEST", []))
        self.assertEqual(record["findings"] + record["closed_combinations"], [])
        self.assertIn("Only a second pass leads to Shadow", record["plan_says_next"])
        self.assertFalse(any(record["authority"].values()))
        figures = record["horizons"]["POSITION"]
        self.assertEqual(figures["year_trades"], value["result"]["year_trades"])
        self.assertEqual(feedback.summarize([record])["trials_spent"], {"binance_usdm": 1})


class ScoreHistoryFeedbackTests(unittest.TestCase):
    GOOD = ("trend-70-4h-both", "trend-80-4h-both")

    def test_without_a_selected_model_the_later_years_stay_closed(self) -> None:
        for change, causes in (
            ({}, ["NO_PROFIT_BEFORE_COSTS"]),
            ({"price": 5.0}, ["COSTS_LARGER_THAN_PROFIT"]),
            ({"twin": -10.0}, ["NO_PROFIT_BEFORE_COSTS",
                               "SCORES_NOT_BETTER_THAN_THEIR_RANDOM_TWINS"]),
            ({"price": 30.0, "years": (30.0, -5.0, -9.0)}, ["PROFIT_ONLY_WHILE_THE_COINS_ROSE"]),
            # One good model is not enough, because its neighbour lost.
            ({"price": 30.0, "good": self.GOOD[:1]}, []),
        ):
            with self.subTest(change):
                value = score_history_report(**change)
                value |= {"selected_model": None, "later_years_opened": False, "result": None,
                          "outcome": "REJECT"}
                [record] = explain(value)
                self.assertEqual(record["failed_gates"],
                                 ["ONE_MODEL_SELECTED_ON_THE_EARLIER_YEARS"])
                self.assertEqual([f["code"] for f in record["findings"]],
                                 [*causes, "EVERY_FIXED_VERSION_FAILED"])
                [data] = record["data_used"]
                self.assertEqual((data["start_utc"], data["end_exclusive_utc"]),
                                 ("2020-08-01T00:00:00Z", "2023-08-01T00:00:00Z"))
                [closed] = record["closed_combinations"]
                self.assertEqual((closed["family"], closed["horizon"]),
                                 ("score_models", "POSITION"))
                self.assertIn("No other weight", record["plan_says_next"])
        earlier = record["horizons"]["POSITION"]["earlier_years"]
        self.assertEqual(earlier["models_that_missed"], {
            "PROFIT_IN_EVERY_YEAR": 47, "BETTER_THAN_EVERY_RANDOM_TWIN": 47,
            "PROFIT_WITH_THE_OTHER_MINIMUM_SCORE": 47})
        self.assertEqual(earlier["by_model"][self.GOOD[0]]["missed"],
                         ["PROFIT_WITH_THE_OTHER_MINIMUM_SCORE"])

    def test_the_selected_model_is_judged_by_the_later_years_alone(self) -> None:
        for change, failed, causes in (
            ({}, [], []),
            # The limit is one seventh of the policy alpha.
            ({"choice": 0.008}, ["CHOICE_OF_COINS_IS_SIGNIFICANT"],
             ["RANKING_NOT_BETTER_THAN_RANDOM_COINS", "EVERY_FIXED_VERSION_FAILED"]),
            ({"later": (-6.0, 3.0), "later_price": 1.0},
             ["PROFIT_IN_EVERY_YEAR", "PROFIT_EXCEEDS_DRAWDOWN"],
             ["PROFIT_DID_NOT_CONTINUE_ON_NEW_YEARS", "NO_PROFIT_BEFORE_COSTS",
              "EVERY_FIXED_VERSION_FAILED"]),
        ):
            with self.subTest(change):
                [record] = explain(score_history_report(good=self.GOOD, **change))
                self.assertEqual(record["failed_gates"], failed)
                self.assertEqual([f["code"] for f in record["findings"]], causes)
                self.assertEqual(record["outcome"],
                                 "REJECT" if failed else "PIONEX_CLOSED_YEAR_TEST")
                self.assertEqual(record["data_used"][0]["end_exclusive_utc"],
                                 "2025-08-01T00:00:00Z")
                figures = record["horizons"]["POSITION"]
                self.assertEqual(figures["earlier_years"]["selected_model"], self.GOOD[1])
                self.assertEqual(len(figures["year_return_pct"]), 2)
                self.assertFalse(any(record["authority"].values()))
                self.assertEqual(feedback.summarize([record])["trials_spent"],
                                 {"binance_usdm": 1})

    def test_a_selection_that_breaks_the_rule_is_an_error(self) -> None:
        good = score_history_report(good=self.GOOD)
        rows = good["learning_years"]["models"]
        for change, reason in (
            ({"selected_model": self.GOOD[0]}, "does not follow"),
            ({"later_years_opened": False}, "does not follow"),
            ({"outcome": "REJECT"}, "does not follow"),
            ({"learning_years": {**good["learning_years"], "models": rows[1:]}}, "differ"),
        ):
            with self.subTest(reason), self.assertRaisesRegex(feedback.FeedbackError, reason):
                explain({**good, **change})


class PaperFeedbackTests(unittest.TestCase):
    def record(self, results=(), registered=(), ledgers=None) -> dict:
        latest = {
            "slot_id": "9", "state": "NO_TRADE", "reason_codes": ["NO_ELIGIBLE_STRATEGY"],
            "market": {}, "account": {"equity_usd": 10_000.0, "closed_position_count": 0,
                                      "open_position_count": 0}}
        return feedback.paper_record(
            [latest], self.trades(results), commit=SHA, registered=dict.fromkeys(registered, "new"),
            policy=PAPER_POLICY, ledgers=ledgers or {})

    def trades(self, results) -> list[dict]:
        return [{"strategy_id": "s", "net_pnl_usd": r * 100, "fees_usd": 1.0, "r_multiple": r,
                 "exit_reason": "STOP" if r < 0 else "TARGET"} for r in results]

    def book(self, results, code="new", stopped=False) -> tuple:
        return {"market": {"strategy": {"strategy_id": "s", "implementation_sha256": code},
                           "account_risk": {"new_entries_stopped": stopped}},
                "account": {"equity_usd": 10_000.0}}, self.trades(results)

    def test_a_strategy_is_judged_by_the_ledger_of_its_current_code(self) -> None:
        many = PAPER_POLICY["minimum_trades"]
        losing, winning = [-1.0, 0.5] * many, [-1.0, 2.0] * many
        # The account saw few trades, and the older code lost.
        record = self.record([1.0], ("s",), {"s-1": self.book(losing, "old"),
                                             "s-2": self.book(winning)})
        self.assertEqual(record["findings"], [
            {"code": "PAPER_PROFITABLE_SO_FAR", "strategy_id": "s", "ledger": "s-2"}])
        self.assertEqual(record["owner_review"], [])
        self.assertEqual([row["registered"] for row in record["strategy_ledgers"].values()],
                         [False, True])
        self.assertEqual(record["strategies"]["s"]["closed_trades"], 1)
        # Without a ledger of the current code, only the account can say something.
        [finding] = self.record([1.0], ("s",), {"s-1": self.book(losing, "old")})["findings"]
        self.assertEqual(finding, {"code": "PAPER_SAMPLE_TOO_SMALL", "strategy_id": "s"})

    def test_a_stopped_ledger_goes_to_the_owner_before_thirty_trades(self) -> None:
        record = self.record((), ("s",), {"s-2": self.book([-1.0] * 9, stopped=True)})
        self.assertEqual([f["code"] for f in record["findings"]],
                         ["PAPER_SAMPLE_TOO_SMALL", "LEDGER_DRAWDOWN_STOP"])
        self.assertEqual(record["owner_review"], ["s"])

    def test_an_account_without_a_strategy_gives_no_performance(self) -> None:
        record = self.record()
        self.assertEqual([f["code"] for f in record["findings"]], ["NO_QUALIFIED_STRATEGY"])
        self.assertEqual((record["strategies"], record["owner_review"]), ({}, []))

    def test_conclusions_need_the_existing_minimum_number_of_trades(self) -> None:
        minimum = PAPER_POLICY["minimum_trades"]
        for results, code, review in (
            ([], "PAPER_SAMPLE_TOO_SMALL", []),
            ([-1.0] * (minimum - 1), "PAPER_SAMPLE_TOO_SMALL", []),
            ([-1.0, 0.5] * minimum, "PAPER_LOSES_AFTER_COSTS", ["s"]),
            ([-1.0, 2.0] * minimum, "PAPER_PROFITABLE_SO_FAR", []),
            ([1.0] * minimum, "PAPER_PROFITABLE_SO_FAR", []),
        ):
            with self.subTest(code=code, trades=len(results)):
                record = self.record(results, ["s"])
                self.assertEqual([f["code"] for f in record["findings"]], [code])
                self.assertEqual(record["owner_review"], review)
                self.assertEqual(record["strategies"]["s"]["closed_trades"], len(results))

    def test_a_gain_from_a_few_large_trades_is_not_called_a_loss(self) -> None:
        minimum = PAPER_POLICY["minimum_trades"]
        usual = {"strategy_id": "s", "fees_usd": 1.0, "exit_reason": "STOP", "r_multiple": -1.0}
        for large, code in ((5_000.0, "PAPER_GAINS_BUT_AVERAGE_TRADE_LOSES"),
                            (100.0, "PAPER_LOSES_AFTER_COSTS")):
            trades = [{**usual, "net_pnl_usd": -10.0}] * minimum + [
                {**usual, "net_pnl_usd": large, "r_multiple": 3.0}]
            with mock.patch.object(self, "trades", return_value=trades):
                record = self.record((), ("s",))
            self.assertEqual(([f["code"] for f in record["findings"]], record["owner_review"]),
                             ([code], ["s"]))


def trader_days(count: int, r: float, *, trader: str = "breakout-4h") -> list[dict]:
    """Days in which one trader closes ten trades and the others none."""

    config, net = trader_path.CONFIG, 50 * r
    trade = {"netPnlUsd": net, "feesUsd": 1.0, "r": r, "exitReason": "target"}
    return [{
        "schema": feedback.TRADER_DAY, "closesAtMs": trader_path.START + day * trader_path.DAY,
        "traders": {row["id"]: {
            "candidateId": row["candidate_id"], "equityUsd": 10_000 + net * 10 * day,
            "closed": [trade] * 10 if row["id"] == trader else []} for row in config["traders"]},
    } for day in range(1, count + 1)]


class ResearchTraderFeedbackTests(unittest.TestCase):
    def record(self, days: list[dict], history=None) -> dict:
        return feedback.trader_record(days, commit=SHA, config=trader_path.CONFIG,
                                      policy=PAPER_POLICY, history=history or {})

    def test_a_trader_is_judged_only_after_the_existing_minimum_of_trades(self) -> None:
        for count, r, code in ((2, -1.0, "SAMPLE_TOO_SMALL"), (3, -1.0, "LOSES_AFTER_COSTS"),
                               (3, 1.0, "PROFITABLE_SO_FAR")):
            record = self.record(trader_days(count, r))
            codes = {f["strategy_id"]: f["code"] for f in record["findings"]}
            self.assertEqual(len(codes), 16)
            self.assertEqual(codes.pop("breakout-4h"), f"RESEARCH_PAPER_{code}")
            self.assertEqual(set(codes.values()), {"RESEARCH_PAPER_SAMPLE_TOO_SMALL"})
            # A good result here is no step towards registration.
            self.assertFalse(any(record["authority"].values()))
            self.assertNotIn("change_requests", record)

    def test_the_watched_days_count_as_used_data(self) -> None:
        older, latest = (self.record(trader_days(n, 1.0)) for n in (1, 3))
        summary = feedback.summarize([older, latest])
        (used,) = summary["development_data"]
        self.assertEqual((used["start_utc"], used["end_exclusive_utc"], len(used["symbols"])),
                         ("2026-12-23T00:00:00Z", "2026-12-26T00:00:00Z", 20))
        self.assertEqual(summary["research_traders"], latest)
        self.assertEqual((summary["outcomes"], summary["trials_spent"]), ({}, {}))

    def test_earlier_results_are_shown_once_for_each_data_set(self) -> None:
        name = next(row["candidate_id"] for row in trader_path.CONFIG["traders"]
                    if row["id"] == "breakout-4h")
        families = report({"breakout": family_result("breakout", lambda c: FLAT)},
                          plan=FAMILIES_PLAN)
        coins, repeated = coin_report({}), reversal_report({})
        history = feedback.yearly_results([families, coins, repeated])
        row = self.record(trader_days(1, 1.0), history)["traders"]["breakout-4h"]
        self.assertEqual([item["plan"] for item in row["history"]], [FAMILIES_PLAN, COIN_PLAN])
        self.assertEqual(row["history"][0]["return_pct_by_year"], FLAT)
        self.assertEqual(row["candidate_id"], name)
        # A portfolio lists its settings with their years instead of candidates.
        value = crash_rebound_report()
        [setting] = value["settings"]
        [item] = feedback.yearly_results([value])[setting]
        self.assertEqual(item["return_pct_by_year"], value["setting_year_return_pct"][setting])

    def test_a_gap_or_another_candidate_is_rejected(self) -> None:
        with self.assertRaisesRegex(feedback.FeedbackError, "gap"):
            self.record(trader_days(3, 1.0)[1:])
        days = trader_days(2, 1.0)
        days[1]["traders"]["breakout-4h"]["candidateId"] = "another"
        with self.assertRaisesRegex(feedback.FeedbackError, "changed its candidate"):
            self.record(days)


class ResearchLeagueFeedbackTests(unittest.TestCase):
    """The league stores the same kind of day as the research traders."""

    CONFIG = runner.research_configs(SETTINGS["sources"])["research league"]

    def days(self, count: int, equity: dict[str, float], closed: dict[str, dict]) -> list[dict]:
        names = {row["id"]: row.get("candidate_id") or f"ranking-{row['lookback_days']}d-"
                 f"{row['coins']}" for row in self.CONFIG["analysts"]}
        names["equal-split"] = "equal-split"
        names |= {row["id"]: self.CONFIG["head_table"] for row in self.CONFIG["head_traders"]}
        [late], start = self.CONFIG["late_analysts"], feedback.utc_ms(self.CONFIG["start_utc"])
        first = (feedback.utc_ms(late["start_utc"]) - start) // feedback.DAY_MS + 1
        joined = {**names, late["id"]: late["candidate_id"]}
        return [{
            "schema": feedback.TRADER_DAY, "closesAtMs": start + day * feedback.DAY_MS,
            "traders": {name: {
                "candidateId": candidate, "equityUsd": equity.get(name, 10_000.0),
                "closed": [closed[name]] * 10 if name in closed else []}
                for name, candidate in (joined if day >= first else names).items()},
        } for day in range(1, count + 1)]

    def test_an_analyst_that_joins_later_is_read_from_its_own_start(self) -> None:
        [late] = self.CONFIG["late_analysts"]
        name = late["id"]
        trade = {"coin": "NEW", "netPnlUsd": 9.0, "feesUsd": 1.0, "exitReason": "new_listing"}
        days = self.days(5, {name: 9_900.0}, {name: trade})
        found = {}
        for count in (2, 4, 5):
            record = feedback.trader_record(
                days[:count], commit=SHA, config=self.CONFIG, policy=PAPER_POLICY,
                history={late["candidate_id"]: [{"run_id": "1"}]})
            found[count] = {f["strategy_id"]: f["code"] for f in record["findings"]}.get(name)
        # The hedge is no closed trade, so the value of the account overrules the thirty profits.
        self.assertEqual(found, {2: None, 4: "RESEARCH_PAPER_SAMPLE_TOO_SMALL",
                                 5: "RESEARCH_PAPER_LOSES_AFTER_COSTS"})
        account = record["traders"][name]
        self.assertEqual((account["start_utc"], account["history"]),
                         ("2026-12-26T00:00:00Z", [{"run_id": "1"}]))
        [used] = record["data_used"]
        self.assertEqual((len(used["symbols"]), used["symbols"][-1]), (101, "NEW_USDT_PERP"))
        del days[3]["traders"][name]
        with self.assertRaises(KeyError):
            feedback.trader_record(days, commit=SHA, config=self.CONFIG, policy=PAPER_POLICY,
                                   history={})

    def test_a_ranking_is_judged_by_its_whole_account(self) -> None:
        # What a ranking still holds is not among its closed positions.
        sold = {"netPnlUsd": -5.0, "feesUsd": 1.0, "exitReason": "ranking"}
        stopped = {**sold, "r": -1.0, "exitReason": "stop"}
        closed = {"strongest-10": sold, "long-short-10": sold, "trend-4h": stopped,
                  "head-bold": stopped}
        equity = {"strongest-10": 10_400.0, "long-short-10": 9_600.0, "trend-4h": 10_400.0,
                  "equal-split": 10_036.0}
        for count, codes in (
            (2, {}),
            (3, {"strongest-10": "PROFITABLE_SO_FAR", "long-short-10": "LOSES_AFTER_COSTS",
                 "trend-4h": "LOSES_AFTER_COSTS", "head-bold": "LOSES_AFTER_COSTS"}),
        ):
            record = feedback.trader_record(
                self.days(count, equity, closed), commit=SHA, config=self.CONFIG,
                policy=PAPER_POLICY, history={})
            self.assertEqual(
                {f["strategy_id"]: f["code"] for f in record["findings"]
                 if f["strategy_id"] != "new-listing-short"},
                {row["id"]: "RESEARCH_PAPER_" + codes.get(row["id"], "SAMPLE_TOO_SMALL")
                 for row in [*self.CONFIG["analysts"], *self.CONFIG["head_traders"]]})
            self.assertEqual(record["control"], {"id": "equal-split", "equity_usd": 10_036.0})
            self.assertFalse(any(record["authority"].values()))
        self.assertIsNone(record["traders"]["strongest-10"]["expectancy_r"])
        summary = feedback.summarize([record])
        self.assertEqual((summary["research_league"], summary["research_traders"]), (record, None))
        self.assertEqual(len(summary["development_data"][0]["symbols"]), 100)

    def test_its_records_have_names_of_their_own(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root, branch = Path(folder, "records"), Path(folder, "league")
            (branch / "days").mkdir(parents=True)
            root.mkdir()
            for number, day in enumerate(self.days(2, {}, {})):
                (branch / f"days/2026-12-{24 + number}.json").write_text(json.dumps(day))
            added = runner.record_traders(root, branch, SHA, self.CONFIG, SETTINGS)
            self.assertEqual(added, ["league-2026-12-25"])
            [record] = runner.read_records(root)
            self.assertEqual(record["source"],
                             {"kind": "RESEARCH_LEAGUE", "commit": SHA, "days": 2})
            self.assertEqual(
                runner.record_traders(root, branch, SHA, self.CONFIG, SETTINGS), [])

    def test_a_changed_reader_waits_for_the_next_day(self) -> None:
        before = {**self.CONFIG, "head_traders": []}
        with tempfile.TemporaryDirectory() as folder:
            root, branch = Path(folder, "records"), Path(folder, "league")
            (branch / "days").mkdir(parents=True)
            root.mkdir()
            added = []
            for day, config in zip(self.days(2, {}, {}), (before, self.CONFIG), strict=True):
                number = 24 + len(list(branch.glob("days/*")))
                (branch / f"days/2026-12-{number}.json").write_text(json.dumps(day))
                for reader in (config, self.CONFIG):
                    added.append(runner.record_traders(root, branch, SHA, reader, SETTINGS))
            self.assertEqual(added, [["league-2026-12-24"], [], ["league-2026-12-25"], []])


class ScoreModelsFeedbackTests(unittest.TestCase):
    """The contest of the score models is read once, at the review that its config fixed."""

    CONFIG = runner.research_configs(SETTINGS["sources"])["score models"]
    GOOD, OTHER = "trend-70-4h-both", "trend-80-4h-both"

    def days(self, *, more: int = 0, equity=None, trades: int = 30, twins=None) -> list[dict]:
        """Every day up to the review, and `more` days after it."""

        start, review = (feedback.utc_ms(v) for v in (
            self.CONFIG["start_utc"], self.CONFIG["review"]["at_utc"]))
        count, models = (review - start) // feedback.DAY_MS, score_models.models(self.CONFIG)
        ids = {m.model_id: "score-" + feedback.sha256_json(
            [m.weights, m.minimum, m.period, m.sides, self.CONFIG["exits"]])[:12] for m in models}
        value = {name: 9_900.0 for name in ids} | (
            {self.GOOD: 10_500.0, self.OTHER: 10_100.0} if equity is None else equity)
        lucky = {f"{name}-twin": 9_950.0 for name in ids} | (twins or {})
        trade = {"netPnlUsd": 5.0, "feesUsd": 1.0, "r": 0.1, "exitReason": "target"}
        return [{
            "schema": feedback.TRADER_DAY, "closesAtMs": start + day * feedback.DAY_MS,
            "twins": lucky,
            "traders": {"random-twins": {
                "candidateId": "random-twins", "equityUsd": 9_950.0, "closed": []}} | {
                name: {"candidateId": rule, "equityUsd": value[name],
                       "closed": [{**trade, "exitedAtMs": start + day * feedback.DAY_MS}]
                       * (day <= trades)}
                for name, rule in ids.items()},
        } for day in range(1, count + more + 1)]

    def record(self, days: list[dict]) -> dict | None:
        return feedback.score_record(days, commit=SHA, config=self.CONFIG, policy=PAPER_POLICY)

    def failed(self, days: list[dict]) -> dict[str, list[str]]:
        return {f["strategy_id"]: f["measured"]["failed"] for f in self.record(days)["findings"]}

    def test_each_model_names_the_conditions_that_it_missed(self) -> None:
        others = ["PROFIT_AFTER_COSTS", "BETTER_THAN_EVERY_RANDOM_TWIN",
                  "PROFIT_WITH_THE_OTHER_MINIMUM_SCORE"]
        failed = self.failed(self.days())
        self.assertEqual((len(failed), failed["balanced-70-1h-long"]), (48, others))
        self.assertEqual((failed[self.GOOD], failed[self.OTHER]), ([], []))
        for change, missed in (
            ({"trades": 29}, ["ENOUGH_CLOSED_TRADES"]),
            ({"twins": {"funding-80-1h-long-twin": 10_500.0}}, ["BETTER_THAN_EVERY_RANDOM_TWIN"]),
            ({"equity": {self.GOOD: 10_500.0}}, ["PROFIT_WITH_THE_OTHER_MINIMUM_SCORE"]),
        ):
            with self.subTest(change):
                self.assertEqual(self.failed(self.days(**change))[self.GOOD], missed)

    def test_it_agrees_with_the_review_of_the_contest(self) -> None:
        at = feedback.utc_ms(self.CONFIG["review"]["at_utc"])
        for change in ({}, {"trades": 29}, {"twins": {"trend-70-4h-both-twin": 10_200.0}},
                       {"equity": {self.GOOD: 10_500.0}}):
            days = self.days(**change)

            def account(name: str, value: float, **about) -> dict:
                closed = [t for day in days for t in day["traders"].get(name, {}).get("closed", ())]
                return {"id": name, "days": [{"atMs": at, "equityUsd": value}],
                        "closed": closed, **about}

            chosen = score_models.review(
                [account(m.model_id, days[-1]["traders"][m.model_id]["equityUsd"],
                         weightSet=m.weight_set, period=m.period, sides=m.sides)
                 for m in score_models.models(self.CONFIG)],
                [account(name, value) for name, value in days[-1]["twins"].items()],
                at_ms=at, capital=10_000.0, minimum_closed=30)
            self.assertEqual(
                chosen, [name for name, missed in self.failed(days).items() if not missed])

    def test_nothing_is_read_before_the_review_and_later_days_change_nothing(self) -> None:
        days = self.days(more=3)
        review = len(days) - 3
        for count in (1, review - 1):
            self.assertIsNone(self.record(days[:count]))
        days[-1]["traders"][self.GOOD]["equityUsd"] = 1.0
        record = self.record(days[:review])
        self.assertEqual(self.record(days), record)
        self.assertEqual(record["source"], {"kind": "SCORE_MODELS", "commit": SHA, "days": 56})
        self.assertEqual(record["random_twins"], {
            "count": 48, "best_equity_usd": 9_950.0, "median_equity_usd": 9_950.0,
            "models_above_the_best": 2})
        self.assertFalse(any(record["authority"].values()))
        self.assertIn("It does not qualify a strategy", record["plan_says_next"])
        summary = feedback.summarize([record])
        self.assertEqual((summary["score_models"], summary["research_league"]), (record, None))
        [used] = summary["development_data"]
        self.assertEqual((len(used["symbols"]), used["start_utc"], used["end_exclusive_utc"]),
                         (100, "2026-12-26T00:00:00Z", "2027-02-20T00:00:00Z"))

    def test_other_rules_or_missing_twins_are_rejected(self) -> None:
        days = self.days()
        days[3]["traders"][self.GOOD]["candidateId"] = "score-000000000000"
        with self.assertRaisesRegex(feedback.FeedbackError, "changed its rules"):
            self.record(days)
        days = self.days()
        days[-1]["twins"] = dict(list(days[-1]["twins"].items())[1:])
        with self.assertRaisesRegex(feedback.FeedbackError, "twins differ"):
            self.record(days)
        with self.assertRaisesRegex(feedback.FeedbackError, "gap"):
            self.record(self.days()[1:])

    def test_the_review_is_recorded_once(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root, branch = Path(folder, "records"), Path(folder, "scores")
            (branch / "days").mkdir(parents=True)
            root.mkdir()
            days, added = self.days(more=1), []
            for number, day in enumerate(days):
                (branch / f"days/{number:03}.json").write_text(json.dumps(day))
                if number >= len(days) - 3:
                    added.append(runner.record_traders(root, branch, SHA, self.CONFIG, SETTINGS))
            self.assertEqual(added, [[], ["scores-review"], []])


class ReviewedAccountsFeedbackTests(unittest.TestCase):
    """The leveraged accounts and the one with a small fixed risk are read once, at their review."""

    CONFIGS = runner.research_configs(SETTINGS["sources"])
    RISK, SMALL = CONFIGS["leveraged accounts"], CONFIGS["account with a small fixed risk"]

    def days(self, config: dict, *, equity=None, lucky=None, trades: int = 30,
             more: int = 0) -> list[dict]:
        """Every day up to the review, and `more` days after it."""

        start, review = (feedback.utc_ms(v) for v in (
            config["start_utc"], config["review"]["at_utc"]))
        accounts = [row for rows in feedback._reviewed_ideas(config).values() for row in rows]
        twins = {f"random-{n:02d}{ending}": 10_200.0 for _, _, ending in accounts
                 for n in range(1, config["random"]["accounts"] + 1)} | (lucky or {})
        trade = {"netPnlUsd": 5.0, "feesUsd": 1.0, "exitReason": "liquidation"}
        return [{
            "schema": feedback.TRADER_DAY, "closesAtMs": start + day * feedback.DAY_MS,
            "twins": twins,
            "traders": {name: {
                "candidateId": rule, "equityUsd": (equity or {}).get(name, 10_500.0),
                "closed": [{**trade, "exitedAtMs": start + day * feedback.DAY_MS}]
                * (day <= trades)} for name, rule, _ in accounts},
        } for day in range(1, (review - start) // feedback.DAY_MS + more + 1)]

    def record(self, config: dict, days: list[dict]) -> dict | None:
        return feedback.review_record(days, commit=SHA, config=config, policy=PAPER_POLICY)

    def worth(self, record: dict) -> list[str]:
        return [f["strategy_id"] for f in record["findings"]
                if f["code"] == "RESEARCH_IDEA_IS_WORTH_ONE_FORMAL_TEST"]

    def test_the_rules_are_those_of_the_stored_days(self) -> None:
        # These names are on the branches of the two experiments.
        ids = {name: rule for config in (self.RISK, self.SMALL)
               for rows in feedback._reviewed_ideas(config).values() for name, rule, _ in rows}
        self.assertEqual(
            (len(ids), ids["btc-long-10x"], ids["strongest-10x"], ids["fixed-risk-pullback"]),
            (10, "risk-4e5d98eb1e93", "risk-f0a5484cbc8b", "pullback-57f46668a0a4"))

    def test_it_agrees_with_the_review_of_each_experiment(self) -> None:
        name = "strongest-5x"
        for change, missed in (
            ({}, None), ({"trades": 29}, "ENOUGH_CLOSED_TRADES"),
            ({"equity": {name: 9_900.0}, "lucky": {f"random-{n:02d}-5x": 9_800.0
                                                   for n in range(1, 21)}}, "PROFIT_AFTER_COSTS"),
            ({"lucky": {"random-07-5x": 10_500.0}}, "BETTER_THAN_EVERY_RANDOM_ACCOUNT"),
        ):
            days = self.days(self.RISK, **change)
            at, record = days[-1]["closesAtMs"], self.record(self.RISK, days)
            failed = {f["strategy_id"]: f["measured"]["failed"] for f in record["findings"]}
            self.assertEqual(failed["strongest"][name], [missed] if missed else [])

            def account(name: str, value: float) -> dict:
                head, _, leverage = name.rpartition("-")
                return {"direction": head, "leverage": int(leverage[:-1]),
                        "days": [{"atMs": at, "equityUsd": value}],
                        "closed": [t for day in days
                                   for t in day["traders"].get(name, {}).get("closed", ())]}

            self.assertEqual(self.worth(record), high_risk.review(
                [account(k, v["equityUsd"]) for k, v in days[-1]["traders"].items()],
                [account(k, v) for k, v in days[-1]["twins"].items()], self.RISK))
        name = "fixed-risk-pullback"
        for change in ({}, {"trades": 29}, {"equity": {name: 10_200.0}},
                       {"lucky": {"random-20": 11_000.0}}):
            days = self.days(self.SMALL, **change)
            at = days[-1]["closesAtMs"]
            self.assertEqual(
                bool(self.worth(self.record(self.SMALL, days))),
                small_risk.review(
                    {"days": [{"atMs": at, "equityUsd": days[-1]["traders"][name]["equityUsd"]}],
                     "closed": [t for day in days for t in day["traders"][name]["closed"]]},
                    [{"days": [{"atMs": at, "equityUsd": v}]} for v in days[-1]["twins"].values()],
                    self.SMALL))

    def test_nothing_is_read_before_the_review_and_later_days_change_nothing(self) -> None:
        for config, kind, coins, end in (
            (self.RISK, "HIGH_RISK_CONTRACTS", 99, "2027-03-29T00:00:00Z"),
            (self.SMALL, "FIXED_RISK_PULLBACK", 100, "2027-03-31T00:00:00Z"),
        ):
            days = self.days(config, more=2)
            self.assertIsNone(self.record(config, days[:-3]))
            record = self.record(config, days[:-2])
            self.assertEqual(self.record(config, days), record)
            self.assertEqual(record["source"], {"kind": kind, "commit": SHA, "days": 91})
            self.assertFalse(any(record["authority"].values()))
            self.assertIn("It never qualifies a strategy", record["plan_says_next"])
            summary = feedback.summarize([record])
            self.assertEqual(summary["reviewed_research_accounts"], [record])
            [used] = summary["development_data"]
            self.assertEqual((len(used["symbols"]), used["end_exclusive_utc"]), (coins, end))
        row = self.record(self.RISK, self.days(self.RISK))["traders"]["btc-long-3x"]
        self.assertEqual((row["exits"], row["expectancy_r"]), ({"liquidation": 30}, None))
        self.assertEqual(row["random_accounts"], {
            "count": 20, "best_equity_usd": 10_200.0, "median_equity_usd": 10_200.0, "beaten": 20})

    def test_other_rules_or_missing_random_accounts_are_rejected(self) -> None:
        days = self.days(self.RISK)
        days[3]["traders"]["btc-long-3x"]["candidateId"] = "risk-000000000000"
        with self.assertRaisesRegex(feedback.FeedbackError, "changed its rules"):
            self.record(self.RISK, days)
        days = self.days(self.SMALL, lucky={"random-21": 1.0})
        with self.assertRaisesRegex(feedback.FeedbackError, "random accounts differ"):
            self.record(self.SMALL, days)

    def test_each_review_is_recorded_once(self) -> None:
        for config, name in ((self.RISK, "high-risk-contracts-review"),
                             (self.SMALL, "fixed-risk-pullback-review")):
            with tempfile.TemporaryDirectory() as folder:
                root, branch = Path(folder, "records"), Path(folder, "days")
                (branch / "days").mkdir(parents=True)
                root.mkdir()
                days, added = self.days(config, more=1), []
                for number, day in enumerate(days):
                    (branch / f"days/{number:03}.json").write_text(json.dumps(day))
                    if number >= len(days) - 3:
                        added.append(runner.record_traders(root, branch, SHA, config, SETTINGS))
                self.assertEqual(added, [[], [name], []])
                self.assertRegex(f"feedback/{name}.json", runner.PATHS)


class RunnerTests(unittest.TestCase):
    """Whole runs with the real Paper ledger code and a real Git remote."""

    cycle = paper_path.PaperPathTests.cycle
    lose = paper_path.PaperPathTests.lose
    work = paper_path.PaperPathTests.work
    report = paper_path.PaperPathTests.report

    def setUp(self) -> None:
        paper_path.PaperPathTests.setUp(self)
        self.bodies: dict[str, bytes | None] = {}

    def finish(self, run_id: str, value: dict | None = None) -> None:
        value = value or report(
            family_result("trend_following", like_the_first_run), run_id=run_id)
        self.bodies[run_id] = json.dumps(value).encode()

    def feedback_run(self, registry=paper_path.runner.REGISTRY, settings=SETTINGS) -> dict:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        return runner.run(
            self.remote, self.folder,
            evaluations=[runner.Evaluation(name, SHA) for name in self.bodies],
            download=lambda item: self.bodies[item.run_id], read_at=lambda sha: runner.load,
            registry=registry, settings=settings)

    def files(self) -> set[str]:
        root = self.folder / "feedback"
        return {str(p.relative_to(root)) for p in root.rglob("*.json")}

    def test_results_are_recorded_once_and_the_original_is_kept(self) -> None:
        self.cycle(0, registered=False)
        self.finish("7")
        first = self.feedback_run()
        self.assertEqual(first["problems"], [])
        names = self.files()
        self.assertTrue({"evidence/evaluation-7.json",
                         "feedback/evaluation-7-trend_following.json",
                         "closed/7-trend_following-intraday.json"} < names)
        kept = (self.folder / "feedback/evidence/evaluation-7.json").read_bytes()
        self.assertEqual(kept, self.bodies["7"])
        closed = json.loads(
            (self.folder / "feedback/closed/7-trend_following-intraday.json").read_text())
        self.assertEqual(closed["report_sha256"], sha256_bytes(kept))
        self.assertEqual(first["summary"]["paper"]["findings"][0]["code"], "NO_QUALIFIED_STRATEGY")

        [request] = first["summary"]["open_requests"]
        proposal = json.loads((self.folder / "feedback/proposals"
                               / f"{request['request_id']}.json").read_text())
        self.assertEqual(proposal["evidence"]["report_sha256"], sha256_bytes(kept))

        # Another cash decision and the same evaluation teach nothing new.
        self.cycle(2, registered=False)
        again = self.feedback_run()
        self.assertEqual((again["added"], again["commit"]), ([], first["commit"]))
        self.assertEqual(self.files(), names)

    def test_a_bad_report_does_not_block_the_others_and_is_named(self) -> None:
        self.finish("1", report(family_result("trend_following", like_the_first_run), run_id="9"))
        self.finish("2")
        self.bodies["3"] = None
        result = self.feedback_run()
        self.assertEqual(result["added"][0], "evaluation-2-trend_following")
        self.assertEqual([p.split(":")[0] for p in result["problems"]],
                         ["evaluation 1", "evaluation 3"])
        self.assertNotIn("evidence/evaluation-1.json", self.files())

    def test_nothing_new_writes_nothing(self) -> None:
        result = self.feedback_run()
        self.assertEqual((result["commit"], result["added"], result["problems"]), (None, [], []))

    def test_recorded_evidence_cannot_be_edited(self) -> None:
        self.finish("7")
        parent = self.feedback_run()["commit"]
        root = self.folder / "feedback"
        ref = "refs/heads/" + SETTINGS["branch"]
        path = root / "feedback/evaluation-7-trend_following.json"
        path.write_text(path.read_text().replace("REJECT", "PASS"))
        with self.assertRaisesRegex(ValueError, "append-only"):
            runner.publish(root, self.remote, ref, parent, 10**9, "edit")
        self.assertEqual(runner.remote_head(self.remote, ref), parent)

    def test_a_simulated_trade_is_traced_to_its_strategy(self) -> None:
        self.cycle(0)
        self.lose(2)
        result = self.feedback_run(self.registry)
        self.assertEqual(result["problems"], [])
        paper = result["summary"]["paper"]
        self.assertEqual([f["code"] for f in paper["findings"]], ["PAPER_SAMPLE_TOO_SMALL"])
        row = paper["strategies"][paper_path.STRATEGY]
        self.assertEqual((row["closed_trades"], row["exits"]), (1, {"STOP": 1}))
        self.assertAlmostEqual(row["expectancy_r"], -1.08, 1)
        [(name, own)] = paper["strategy_ledgers"].items()
        self.assertEqual((paper["findings"][0]["ledger"], own["registered"]), (name, True))
        self.assertEqual((own["closed_trades"], own["exits"]), (1, {"STOP": 1}))

    def test_a_broken_ledger_is_named_and_does_not_hide_the_account(self) -> None:
        self.cycle(0)
        self.lose(2)
        with mock.patch.object(runner, "open_ledger", side_effect=ValueError("BROKEN")):
            result = self.feedback_run(self.registry)
        [problem] = result["problems"]
        self.assertRegex(problem, "strategy ledger synthetic-breakout-[0-9a-f]{12}: .*BROKEN")
        self.assertEqual(result["summary"]["paper"]["findings"],
                         [{"code": "PAPER_SAMPLE_TOO_SMALL", "strategy_id": paper_path.STRATEGY}])


    def test_research_traders_are_recorded_when_a_conclusion_changes(self) -> None:
        state = self.work()
        state.mkdir()
        config = state / "config.json"
        config.write_text(json.dumps(trader_path.small_config()))
        settings = {**SETTINGS, "sources": {
            **SETTINGS["sources"], "research_traders": str(config)}}

        def result_after(days: int) -> dict:
            now = trader_path.START + days * trader_path.DAY + trader_path.STEP
            trader_path.go(state, now, Path(self.remote))
            return self.feedback_run(settings=settings)

        first = result_after(1)
        self.assertEqual((first["added"], first["problems"]), (["traders-2026-12-23"], []))
        source = first["summary"]["research_traders"]["source"]
        self.assertEqual((source["kind"], source["days"]), ("RESEARCH_TRADERS", 1))
        self.assertIsNone(first["summary"]["paper"])
        # A second day with too few trades teaches nothing new.
        self.assertEqual(result_after(2)["added"], [])


class ScopeTests(unittest.TestCase):
    def test_workflow_follows_existing_results_and_adds_no_timer(self) -> None:
        workflows = ROOT / ".github/workflows"
        text = (workflows / "strategy-feedback-v0-1.yml").read_text(encoding="utf-8")
        self.assertNotIn("schedule:", text)
        self.assertNotIn("secrets.", text)
        for name in (*SETTINGS["sources"]["evaluation_workflows"],
                     "github-paper-continuous-v0-1.yml"):
            title = (workflows / name).read_text(encoding="utf-8").splitlines()[0]
            self.assertIn(f'- "{title.removeprefix("name: ")}"', text)
        self.assertIn(runner.PAPER_WORKFLOW, text)

    def test_the_generator_accepts_every_proposal_and_puts_it_first(self) -> None:
        settings = SETTINGS["proposals"]
        config = runner.load(settings["generator"])
        rule = SETTINGS["change_requests"]["WEAKNESS_CONFINED_TO_ONE_YEAR"]
        self.assertEqual(set(settings[rule["rule"]]), set(rule["setting_by_family"]))
        for family in rule["setting_by_family"]:
            value = report(family_result("trend_following", like_the_first_run))
            [record] = explain(value)
            record["change_requests"][0]["parent"]["family"] = family
            [proposal] = feedback.proposals([record], settings, "https://example.test/")
            with self.subTest(family=family):
                idea = generator.proposed_idea(config, proposal)
                self.assertEqual(idea.horizon, "SWING")
                drawn = generator.draw_ideas(
                    config, set(), [proposal], record["closed_combinations"])
                self.assertEqual(drawn[0], (idea, proposal["proposal_id"]))
                self.assertEqual(len(drawn), config["limits"]["ideas_drawn_per_batch"])

    def test_requests_come_from_existing_definitions(self) -> None:
        rules = [v for v in SETTINGS["change_requests"].values() if isinstance(v, dict)]
        self.assertTrue(rules)
        for rule in rules:
            self.assertTrue((ROOT / rule["source"]).is_file())
        self.assertIn("trend_slope_atr_floor",
                      runner.load("config/strategy_router_v0_1.json")["policy"])
        self.assertIn("finer_parameter_steps_around_a_rejected_peak", SETTINGS["denied"])
        self.assertTrue((ROOT / SETTINGS["authority_receipt"]).is_file())


if __name__ == "__main__":
    unittest.main()
