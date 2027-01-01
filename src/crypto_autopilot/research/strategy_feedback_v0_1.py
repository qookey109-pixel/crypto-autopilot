"""Turn finished evaluations and simulated-account results into research input.

Every function is pure: it reads no provider, storage or account. A record
explains why a result failed, which data it has used up and which single rule may
be tried next. It cannot change a result, a threshold or a strategy registration.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import channel_2140_methods_v0_1 as channel
from crypto_autopilot.research import coin_long_short_v0_1 as long_short
from crypto_autopilot.research import coin_rotation_v0_1 as rotation
from crypto_autopilot.research import crash_rebound_v0_1 as crash_rebound
from crypto_autopilot.research import daily_breakout_earlier_years_v0_1 as earlier_years
from crypto_autopilot.research import funding_rank_v0_1 as funding_rank
from crypto_autopilot.research import generated_idea_earlier_years_v0_1 as generated_idea
from crypto_autopilot.research import dynamic_grid_v0_1 as dynamic_grid
from crypto_autopilot.research import hedged_funding_v0_1 as hedged
from crypto_autopilot.research import later_generated_batch_evaluation_v0_1 as later_batch
from crypto_autopilot.research import learned_rank_v0_1 as learned_rank
from crypto_autopilot.research import low_volume_reversal_v0_1 as low_volume
from crypto_autopilot.research import new_listing_short_v0_1 as new_listing
from crypto_autopilot.research import order_flow_rank_v0_1 as order_flow
from crypto_autopilot.research import score_models_history_v0_1 as score_history
from crypto_autopilot.research import score_models_v0_1 as score_models
from crypto_autopilot.research import trendline_break_earlier_years_v0_1 as trendline_break
from crypto_autopilot.research import venue_funding_gap_v0_1 as venue_gap
from crypto_autopilot.research.fibonacci_pullback_evaluation_v0_1 import (
    FIBONACCI,
    compare_levels,
    pullback_candidates,
)
from crypto_autopilot.research.generated_batch_evaluation_v0_1 import all_coin_strategies
from crypto_autopilot.research.market_state_selection_v0_1 import SELECTOR_ID
from crypto_autopilot.research.pionex_all_coin_evaluation_v0_1 import (
    Strategies,
    registered_strategies,
)
from crypto_autopilot.research.strategy_generator_v0_1 import Idea, submitted_candidates
from crypto_autopilot.research.trend_family_evaluation_v0_1 import (
    DAY_MS,
    _neighbors,
    select_candidate,
    utc_ms,
)
from crypto_autopilot.research.trendline_reversal_v0_1 import (
    REVERSAL,
    compare_with_controls,
    reversal_candidates,
)
from crypto_autopilot.strategy_research_loop import StrategyCandidate, build_candidate_registry

RECORD = "qookey-strategy-feedback-record-v0.1"
CLOSED = "qookey-strategy-feedback-closed-combination-v0.1"
TREND_REPORT = "qookey-trend-family-historical-evaluation-report-v0.1"
FAMILIES_REPORT = "qookey-price-family-historical-evaluation-report-v0.2"
PULLBACK_REPORT = "qookey-fibonacci-pullback-evaluation-report-v0.1"
SELECTION_REPORT = "qookey-market-state-selection-report-v0.1"
BATCH_REPORT = "qookey-generated-batch-evaluation-report-v0.1"
ALL_COIN_REPORT = "qookey-pionex-all-coin-evaluation-report-v0.1"
REVERSAL_REPORT = "qookey-trendline-reversal-evaluation-report-v0.1"
COIN_BATCH_REPORT = "qookey-generated-pionex-batch-evaluation-report-v0.1"
CHANNEL_REPORT = "qookey-channel-2140-methods-evaluation-report-v0.1"
EARLIER_YEARS_REPORT = "qookey-daily-breakout-earlier-years-report-v0.1"
TRENDLINE_BREAK_REPORT = "qookey-trendline-break-earlier-years-report-v0.1"
IDEA_YEARS_REPORT = "qookey-generated-idea-earlier-years-report-v0.1"
HEDGED_REPORT = "qookey-hedged-funding-report-v0.1"
FUNDING_PORTFOLIO_REPORT = "qookey-funding-portfolio-report-v0.1"
HEDGED_FORWARD_REPORT = "qookey-hedged-funding-forward-report-v0.1"
VENUE_GAP_REPORT = "qookey-venue-funding-gap-report-v0.1"
# Reports of one account in ten slots that is paid by funding, each with the name of its version.
FUNDING_PORTFOLIOS = {
    FUNDING_PORTFOLIO_REPORT: "FUNDING_PORTFOLIO",
    HEDGED_FORWARD_REPORT: "FUNDING_PORTFOLIO_ON_NEW_PRICES",
    VENUE_GAP_REPORT: "VENUE_FUNDING_GAP",
}
ROTATION_REPORT = "qookey-coin-rotation-report-v0.1"
LONG_SHORT_REPORT = "qookey-coin-long-short-report-v0.1"
FUNDING_RANK_REPORT = "qookey-funding-rank-report-v0.1"
LEARNED_RANK_REPORT = "qookey-learned-rank-report-v0.1"
NEW_LISTING_REPORT = "qookey-new-listing-short-report-v0.1"
ORDER_FLOW_REPORT = "qookey-order-flow-rank-report-v0.1"
CRASH_REBOUND_REPORT = "qookey-crash-rebound-report-v0.1"
LOW_VOLUME_REPORT = "qookey-low-volume-reversal-report-v0.1"
DYNAMIC_GRID_REPORT = "qookey-dynamic-grid-report-v0.1"
LATER_YEARS_REPORT = "qookey-learned-rank-later-years-report-v0.1"
TREND_ENSEMBLE_REPORT = "qookey-trend-ensemble-report-v0.1"
SCORE_HISTORY_REPORT = "qookey-score-models-history-report-v0.1"
# Reports of one account that holds many coins, each with the module that names its settings.
PORTFOLIOS = {
    ROTATION_REPORT: rotation, LONG_SHORT_REPORT: long_short, FUNDING_RANK_REPORT: funding_rank,
    LEARNED_RANK_REPORT: learned_rank, NEW_LISTING_REPORT: new_listing,
    ORDER_FLOW_REPORT: order_flow, CRASH_REBOUND_REPORT: crash_rebound,
    LOW_VOLUME_REPORT: low_volume, DYNAMIC_GRID_REPORT: dynamic_grid,
}
COMPARISON_ONLY = {"status": "COMPARISON_ONLY", "selected_candidate_id": None}
SELECTION, BY_STATE = "market_state_selection", "BY_STATE"
# A direction with one of these findings is not tried again on the same data.
CLOSING = {
    "EVERY_CANDIDATE_LOSES_EVERY_YEAR", "VALIDATION_FAILED", "SELECTION_STAYED_IN_CASH",
    "SELECTION_LOSES_AFTER_COSTS", "SELECTION_NOT_BETTER_THAN_ONE_CANDIDATE",
    "MARKET_STATE_ADDS_NOTHING", "EVERY_FIXED_VERSION_FAILED",
}
CHANCE = {
    "MEAN_RETURN_IS_SIGNIFICANT": "PROFIT_COULD_BE_CHANCE",
    "TIMING_IS_SIGNIFICANT": "TIMING_COULD_BE_CHANCE",
}
FIXED_VERSION_FIGURES = (
    "year_return_pct", "year_buy_and_hold_return_pct", "year_trades_per_setting",
    "total_return_pct", "always_hedged_total_return_pct", "always_hedged_year_return_pct",
    "dollar_interest_total_return_pct", "annualized_sharpe", "daily_drawdown_pct",
    "worst_day_pct", "average_exposure", "result_parts", "coins_that_left",
    "charge_for_coins_that_left_pct", "average_days_held",
    "share_of_trades_short_on_the_second_exchange",
)
PORTFOLIO_FIGURES = (
    "year_return_pct", "year_buy_and_hold_return_pct", "year_return_with_delisted_coins_pct",
    "total_return_pct", "every_coin", "always_held", "annualized_sharpe", "daily_drawdown_pct",
    "average_exposure", "largest_exposure", "average_yearly_turnover", "result_parts_pct", "coins_held",
    "worst_day_pct", "market_beta", "year_return_long_side_pct", "year_return_short_side_pct",
    "year_trades", "half_hour_drawdown_pct", "largest_daily_exposure",
    "share_of_days_without_a_position", "holding", "grids",
)
PAPER_THRESHOLDS = ("minimum_trades", "minimum_expectancy_r", "minimum_profit_factor")
TRADER_DAY = "qookey-research-traders-day-v0.1"
# Research accounts that one fixed day compares with random accounts.
REVIEWED = {"qookey-high-risk-contracts-v0.1": "HIGH_RISK_CONTRACTS",
            "qookey-fixed-risk-pullback-v0.1": "FIXED_RISK_PULLBACK"}
Rows = Mapping[str, Mapping[str, Any]]
Read = Any  # Callable[[str], dict]: loads one config as it was at the evaluated commit.
LoadPlan = Any  # Callable[[str, Read], dict]: builds the complete plan like the evaluation did.

# What a later report could add so that a cause is measured instead of guessed.
WANTED_EVIDENCE = {
    "cost_breakdown": "Gross result, fees, slippage and funding for each candidate",
    "by_symbol": "Yearly result for each symbol",
    "exit_reasons": "Number of exits at stop, target and holding limit",
    "by_market_state": "Result in rising, falling and sideways markets",
}


class FeedbackError(ValueError):
    pass


def _horizons(
    rows: Mapping[str, Mapping[str, Any]], eligible: Iterable[str]
) -> dict[str, dict[str, Any]]:
    """Describe each holding period with the numbers of the selection period only."""

    chosen, output = set(eligible), {}
    for horizon in dict.fromkeys(row["horizon"] for row in rows.values()):
        members = {i: row for i, row in rows.items() if row["horizon"] == horizon}
        years = list(zip(*(row["fold_return_pct"] for row in members.values())))
        worst = [row["fold_return_pct"].index(min(row["fold_return_pct"]))
                 for row in members.values()]
        weakest, count = Counter(worst).most_common(1)[0]
        output[horizon] = {
            "candidates": len(members),
            "eligible": sum(i in chosen for i in members),
            "losing_every_year": sum(max(r["fold_return_pct"]) < 0 for r in members.values()),
            "median_return_pct_by_year": [round(statistics.median(year), 4) for year in years],
            "median_worst_year_return_pct": round(
                statistics.median(r["worst_fold_return_pct"] for r in members.values()), 4),
            "best_worst_year_return_pct": round(
                max(r["worst_fold_return_pct"] for r in members.values()), 4),
            "median_trades_per_year": statistics.median(
                n for r in members.values() for n in r["fold_trades"]),
            "weakest_year": weakest + 1,
            "candidates_weakest_in_that_year": count,
        }
    return output


def _selection_gates(
    candidates: Sequence[StrategyCandidate], rows: Mapping[str, Mapping[str, Any]],
    selection: Mapping[str, Any], policy: Mapping[str, Any], source: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Restate both selection gates with measured values, and explain the leader."""

    gate, stable = policy["eligibility"], policy["stable_neighbor"]
    eligible = selection["eligible_candidate_ids"]
    leader = next(c for c in candidates if c.candidate_id == selection["diagnostic_leader_id"])
    best = rows[leader.candidate_id]
    gates = [{
        "gate": "ENOUGH_TRADES_AND_PROFIT_IN_EVERY_YEAR",
        "threshold": {
            "minimum_trades_per_year": gate["minimum_realized_trades_per_fold"],
            "worst_year_return_pct_above": gate["minimum_worst_fold_return_pct_exclusive"]},
        "measured": {"candidates_passing": len(eligible), "candidates_tested": len(rows)},
        "threshold_source": source,
        "passed": bool(eligible),
    }]
    if not eligible:
        return gates, []
    floor = best["worst_fold_return_pct"] * stable["minimum_worst_return_retention_fraction"]
    neighbors = []
    for name in _neighbors(candidates, leader):
        row = rows[name]
        neighbors.append({
            "candidate_id": name,
            "changed": {k: v for k, v in row["parameters"].items() if v != best["parameters"][k]},
            "return_pct_by_year": [round(v, 4) for v in row["fold_return_pct"]],
            "eligible": name in eligible,
            "holds_up": name in selection["stable_neighbor_ids"],
        })
    holding = sum(n["holds_up"] for n in neighbors)
    gates.append({
        "gate": "NEIGHBOURING_PARAMETERS_HOLD_UP",
        "threshold": {
            "minimum_neighbours": stable["minimum_count"],
            "neighbour_worst_year_return_pct_at_least": round(floor, 4)},
        "measured": {"neighbours_holding_up": holding, "neighbours_tested": len(neighbors)},
        "threshold_source": source,
        "passed": holding >= stable["minimum_count"],
    })
    if gates[-1]["passed"]:
        return gates, []
    return gates, [{
        "code": "ISOLATED_PEAK",
        "horizon": leader.horizon,
        "measured": {
            "leader": leader.candidate_id, "parameters": dict(best["parameters"]),
            "return_pct_by_year": [round(v, 4) for v in best["fold_return_pct"]],
            "neighbours": neighbors},
    }]


def _validation_gates(
    validation: Mapping[str, Any], horizon: str, source: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    gates, findings = [], []
    for symbol, check in validation.items():
        edge, stress = check["edge"], check["stress_return_pct"]
        passed = edge["verdict"] == "PASS"
        gates += [
            {"gate": "OVERFITTING_CHECKS", "symbol": symbol, "threshold": "ALL_CHECKS_PASS",
             "measured": {"verdict": edge["verdict"], "reasons": list(edge["reasons"])},
             "threshold_source": source, "passed": passed},
            {"gate": "PROFIT_AFTER_STRESS_COSTS", "symbol": symbol,
             "threshold": {"return_pct_above": 0}, "measured": {"return_pct": round(stress, 4)},
             "threshold_source": "THE_EVALUATION_PLAN", "passed": stress > 0},
        ]
        if not passed or stress <= 0:
            findings.append({
                "code": "VALIDATION_FAILED", "horizon": horizon,
                "measured": {"symbol": symbol, "reasons": list(edge["reasons"]),
                             "base_return_pct": round(check["base_return_pct"], 4),
                             "stress_return_pct": round(stress, 4)}})
    return gates, findings


def _horizon_findings(
    horizons: Mapping[str, Mapping[str, Any]], rows: Mapping[str, Mapping[str, Any]],
    policy: Mapping[str, Any], share: float,
) -> list[dict[str, Any]]:
    findings = []
    minimum = policy["eligibility"]["minimum_realized_trades_per_fold"]
    for horizon, view in horizons.items():
        if view["losing_every_year"] == view["candidates"]:
            findings.append({"code": "EVERY_CANDIDATE_LOSES_EVERY_YEAR", "horizon": horizon,
                             "measured": dict(view)})
            continue
        if not view["eligible"]:
            findings.append({"code": "NO_ELIGIBLE_CANDIDATE", "horizon": horizon,
                             "measured": dict(view)})
            thin = [i for i, r in rows.items() if r["horizon"] == horizon
                    and r["worst_fold_return_pct"] > 0 and min(r["fold_trades"]) < minimum]
            if thin:
                findings.append({"code": "TOO_FEW_TRADES", "horizon": horizon,
                                 "measured": {"profitable_every_year_but_thin": thin,
                                              "minimum_trades_per_year": minimum}})
        others = [value for year, value in enumerate(view["median_return_pct_by_year"], 1)
                  if year != view["weakest_year"]]
        # One weak year out of two says nothing about a pattern.
        if (view["candidates_weakest_in_that_year"] >= share * view["candidates"]
                and len(others) > 1 and min(others) > 0):
            findings.append({"code": "WEAKNESS_CONFINED_TO_ONE_YEAR", "horizon": horizon,
                             "measured": dict(view)})
    return findings


def _cost_findings(rows: Rows, share: float) -> list[dict[str, Any]]:
    """Tell a rule without an edge from one whose costs are larger than its edge."""

    findings = []
    for horizon in dict.fromkeys(row["horizon"] for row in rows.values()):
        costs = [row["cost_breakdown"] for row in rows.values()
                 if row["horizon"] == horizon and "cost_breakdown" in row]
        findings += _common_cost_cause(
            [(c["result_before_costs_usd"], c["net_result_usd"]) for c in costs],
            share, horizon, "usd")
    return findings


def _common_cost_cause(
    results: Iterable[tuple[float, float]], share: float, horizon: str, unit: str
) -> list[dict[str, Any]]:
    """Name what most versions share, from the result of each before and after costs."""

    # A version that never traded paid nothing and says nothing about its signal.
    results = [(before, after) for before, after in results if before != after]
    if not results:
        return []
    if sum(before <= 0 for before, _ in results) >= share * len(results):
        code = "NO_PROFIT_BEFORE_COSTS"
    elif sum(before > 0 >= after for before, after in results) >= share * len(results):
        code = "COSTS_LARGER_THAN_PROFIT"
    else:
        return []
    return [{"code": code, "horizon": horizon, "measured": {
        "candidates": len(results),
        "profitable_before_costs": sum(before > 0 for before, _ in results),
        "profitable_after_costs": sum(after > 0 for _, after in results),
        f"median_result_before_costs_{unit}": round(
            statistics.median(before for before, _ in results), 2),
        f"median_costs_{unit}": round(
            statistics.median(before - after for before, after in results), 2)}}]


def _requests(
    family: str, findings: Sequence[Mapping[str, Any]],
    candidates: Sequence[StrategyCandidate], report_sha256: str, rules: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Ask for at most a few versions. Each changes one rule and keeps the parent grid."""

    output = []
    # A combination that failed validation or always lost is closed, not changed.
    failed = {f["horizon"] for f in findings
              if f["code"] in {"ISOLATED_PEAK", "NO_ELIGIBLE_CANDIDATE"}}
    for finding in findings:
        rule = rules.get(finding["code"])
        horizon = finding["horizon"]
        if not isinstance(rule, Mapping) or horizon not in failed:
            continue
        setting = rule.get("setting") or rule["setting_by_family"].get(family)
        if setting is None:
            continue
        parents = [c.candidate_id for c in candidates if c.horizon == horizon]
        body = {
            "parent": {"family": family, "horizon": horizon, "candidate_ids": parents,
                       "report_sha256": report_sha256},
            "change": {"rule": rule["rule"], "setting": setting,
                       "definition": rule["definition"], "source": rule["source"]},
            "grid": rules["grid"],
            "because": sorted({f["code"] for f in findings if f["horizon"] == horizon}),
            "partition": "UPDATE_ONLY",
            "trials_if_tested": len(parents),
        }
        output.append({"request_id": f"fr-v0-1-{sha256_json(body)[:12]}",
                       "status": "PROPOSED_NOT_EXECUTED", **body})
    return output[:rules["maximum_per_family"]]


def _data_used(
    shared: Mapping[str, Any], validation_opened: bool, earlier: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    data, parts = shared["data"], shared["partitions"]
    base = {"provider": data["provider"], "symbols": list(data["symbols"])}
    validation = {**base, "start_utc": parts["validation_start_utc"],
                  "end_exclusive_utc": parts["validation_end_exclusive_utc"]}
    # A year opened for one family is known to the project, so it is spent for all.
    spent = validation_opened or any(
        {k: row[k] for k in validation} == validation and row["role"] == "DEVELOPMENT"
        for record in earlier for row in record.get("data_used", ()))
    return [
        {**base, "start_utc": parts["update_start_utc"],
         "end_exclusive_utc": parts["update_end_exclusive_utc"], "role": "DEVELOPMENT"},
        {**validation, "role": "DEVELOPMENT" if spent else "NOT_OPENED_BY_A_RECORDED_RUN"},
    ]


def _comparisons(
    requested: Sequence[str], horizons: Mapping[str, Mapping[str, Any]],
    data_used: Sequence[Mapping[str, Any]], costs: Mapping[str, Any],
    earlier: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Show a tested request next to its parent. Unlike conditions are not compared."""

    known = {r["request_id"]: (record, r) for record in earlier
             for r in record.get("change_requests", ())}
    output = []
    for name in requested:
        if name not in known:
            raise FeedbackError("the plan answers an unknown change request")
        record, request = known[name]
        horizon = request["parent"]["horizon"]
        same = record["data_used"][0] == data_used[0] and record["costs_bps_per_side"] == costs
        output.append({
            "request_id": name, "horizon": horizon,
            "comparable": same and horizon in horizons,
            "before": record["horizons"][horizon],
            "after": horizons.get(horizon),
        })
    return output


def _method_gates(
    report: Mapping[str, Any], plan: Mapping[str, Any], edge_path: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Restate the gates of the method that picks a strategy by market state."""

    steps, shift_test = report["walk_forward"], plan["acceptance"]["state_label_shift_test"]
    total = sum(step["return_pct"] for step in steps)
    single = sum(step["best_single_return_pct"] for step in steps)
    percentile, minimum = report["shift_percentile"], shift_test["minimum_percentile"]
    rows = (
        ("beats_cash", "SELECTION_LOSES_AFTER_COSTS", total > 0,
         {"return_pct_above": 0}, {"return_pct": round(total, 4)}),
        ("beats_best_single_candidate", "SELECTION_NOT_BETTER_THAN_ONE_CANDIDATE", total > single,
         {"return_pct_above": round(single, 4)}, {"return_pct": round(total, 4)}),
        ("beats_shifted_labels", "MARKET_STATE_ADDS_NOTHING", percentile >= minimum,
         {"minimum_percentile": minimum}, {"percentile": percentile}),
    )
    if {name: passed for name, _, passed, _, _ in rows} != report["gates"]:
        raise FeedbackError("the recorded gates do not follow from their numbers")
    gates = [{"gate": name.upper(), "threshold": threshold, "measured": measured,
              "threshold_source": report["run"]["plan"], "passed": passed}
             for name, _, passed, threshold, measured in rows]
    codes = [code for _, code, passed, _, _ in rows if not passed]
    if not any(choice for step in steps for choice in step["choice"].values()):
        # Without one trade the comparisons say nothing about the market states.
        codes = ["SELECTION_STAYED_IN_CASH"]
    findings = [{"code": code, "horizon": BY_STATE, "measured": {"walk_forward": list(steps)}}
                for code in codes]
    if report["validation_opened"] != all(report["gates"].values()):
        raise FeedbackError("validation was opened without passing the earlier years")
    if report["validation_opened"]:
        more, failed = _validation_gates(report["validation"], BY_STATE, edge_path)
        gates, findings = gates + more, findings + failed
    return gates, findings


def _request_evidence(
    rows: Rows, earlier: Sequence[Mapping[str, Any]], minimum_trades: int
) -> list[dict[str, Any]]:
    """What the measured market states already say about an open request."""

    output = []
    for request in (q for record in earlier for q in record.get("change_requests", ())):
        if request["change"]["rule"] != "MARKET_STATE_GATE":
            continue
        state = request["change"]["setting"]
        cells = [rows[i]["by_market_state"][state] for i in request["parent"]["candidate_ids"]]
        output.append({
            "request_id": request["request_id"], "state": state, "candidates": len(cells),
            "candidates_that_never_trade": sum(not any(c["trades"]) for c in cells),
            "profitable_every_year_with_enough_trades": sum(
                min(c["return_pct"]) > 0 and min(c["trades"]) >= minimum_trades for c in cells),
            "median_return_pct_by_year": [
                round(statistics.median(year), 4)
                for year in zip(*(c["return_pct"] for c in cells))],
            "limit": "An estimate on used data. The states are confirmed over several bars, and "
                     "trades that another state blocked are missing.",
        })
    return output


def _explain_method(
    report: Mapping[str, Any], plan: Mapping[str, Any], shared: Mapping[str, Any],
    policy: Mapping[str, Any], settings: Mapping[str, Any], earlier: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Explain picking a strategy by market state. The method counts as one more trial."""

    rows = report["candidates"]
    gates, findings = _method_gates(report, plan, shared["decision"]["edge_policy"])
    families = dict.fromkeys(row["family"] for row in rows.values())
    return {
        "family": SELECTION, "result": report, "gates": gates, "findings": findings,
        "horizons": {}, "candidates": (), "trials": (*rows, SELECTOR_ID),
        "extra": {
            # The same report measures the families that earlier runs rejected.
            "earlier_families": {
                family: _cost_findings({i: r for i, r in rows.items() if r["family"] == family},
                                       settings["diagnosis"]["cost_share"])
                for family in families},
            "request_evidence": _request_evidence(
                rows, earlier, policy["eligibility"]["minimum_realized_trades_per_fold"])},
    }


def _explain_family(
    family: str, result: Mapping[str, Any], candidates: Sequence[StrategyCandidate],
    shared: Mapping[str, Any], policy: Mapping[str, Any], settings: Mapping[str, Any], *,
    may_open: bool = True,
) -> dict[str, Any]:
    rows, selection, diagnosis = result["candidates"], result["selection"], settings["diagnosis"]
    # The verdict must follow from the recorded numbers before it is explained.
    if select_candidate(candidates, rows, policy) != selection:
        raise FeedbackError("the recorded selection does not follow from its numbers")
    if result["validation_opened"] != (
            may_open and selection["selected_candidate_id"] is not None):
        raise FeedbackError("validation was opened without one frozen candidate")
    horizons = _horizons(rows, selection["eligible_candidate_ids"])
    gates, findings = _selection_gates(
        candidates, rows, selection, policy, shared["selection"]["policy"])
    findings += _horizon_findings(horizons, rows, policy, diagnosis["one_weak_year_share"])
    findings += _cost_findings(rows, diagnosis["cost_share"])
    if result["validation_opened"]:
        chosen = rows[selection["selected_candidate_id"]]["horizon"]
        more, failed = _validation_gates(
            result["validation"], chosen, shared["decision"]["edge_policy"])
        gates, findings = gates + more, findings + failed
    return {"family": family, "result": result, "gates": gates, "findings": findings,
            "horizons": horizons, "candidates": candidates, "trials": rows, "extra": {}}


def _explain(
    report: Mapping[str, Any], plan: Mapping[str, Any], shared: Mapping[str, Any], read: Read,
    settings: Mapping[str, Any], earlier: Sequence[Mapping[str, Any]], load_plan: LoadPlan,
) -> list[dict[str, Any]]:
    schema = report.get("schema")
    if schema == EARLIER_YEARS_REPORT:
        registry_config = read(plan["trial_registry"]["registry_config"])
        return _explain_fixed_versions(
            report, plan, _parameters(earlier_years.members(plan, registry_config)), read)
    if schema == TRENDLINE_BREAK_REPORT:
        full = load_plan(report["run"]["plan"], read)
        return _explain_fixed_versions(
            report, full, _parameters(trendline_break.members(full)), read)
    if schema == IDEA_YEARS_REPORT:
        full = load_plan(report["run"]["plan"], read)
        found = generated_idea.members(full)
        if report["idea"] != full["strategy"]["idea"]:
            raise FeedbackError("the evaluated idea differs from the plan")
        # The Pionex batch recorded the idea under this family, so both use one name.
        named = {**full, "strategy": {**full["strategy"], "family": found[0].family}}
        return _explain_fixed_versions(report, named, _parameters(found), read)
    if schema == HEDGED_REPORT:
        return _explain_hedged_funding(report, plan, read)
    if schema in FUNDING_PORTFOLIOS:
        return _explain_funding_portfolio(
            report, load_plan(report["run"]["plan"], read), read)
    if schema in (*PORTFOLIOS, TREND_ENSEMBLE_REPORT):
        return _explain_portfolio(report, load_plan(report["run"]["plan"], read), read)
    if schema == LATER_YEARS_REPORT:
        return _explain_later_years(report, plan, read)
    if schema == SCORE_HISTORY_REPORT:
        return _explain_score_history(
            report, load_plan(report["run"]["plan"], read), read, settings["diagnosis"])
    policy = read(shared["selection"]["policy"])
    if schema == SELECTION_REPORT:
        return [_explain_method(report, plan, shared, policy, settings, earlier)]
    if schema == PULLBACK_REPORT:
        return [_explain_pullback(report, plan, shared, policy, settings)]
    if schema == BATCH_REPORT:
        return _explain_batch(report, plan, shared, policy, settings, read)
    if schema in (ALL_COIN_REPORT, REVERSAL_REPORT):
        tested = registered_strategies(shared, read(shared["trial_registry"]["registry_config"]))
        if schema == ALL_COIN_REPORT:
            return _explain_all_coins(report, shared, policy, settings, tested)
        tested = Strategies((*tested.trials, *reversal_candidates(plan)), frozenset({REVERSAL}))
        output = _explain_all_coins(report, shared, policy, settings, tested)
        return _compare_with_control(
            output, {f"{REVERSAL}:{h}": row for h, row in report["comparison"].items()},
            lambda _, horizon: compare_with_controls(report["groups"], horizon),
            "divergence_adds_value", "RSI_CONDITION_ADDS_NOTHING")
    if schema in (COIN_BATCH_REPORT, CHANNEL_REPORT):
        # The complete plan, because it may name another edge policy than the shared one.
        full = load_plan(report["run"]["plan"], read)
        registry_config = read(shared["trial_registry"]["registry_config"])
        if schema == CHANNEL_REPORT:
            output = _explain_all_coins(
                report, full, policy, settings, channel.strategies(full, registry_config))
            return _compare_with_control(
                output, report["comparison"],
                lambda family, horizon: channel.compare_with_control(
                    report["groups"], family, horizon),
                "better_than_control", "METHOD_NOT_BETTER_THAN_ITS_CONTROL")
        if report["batch_sha256"] != plan["generated_batch"]["batch_sha256"]:
            raise FeedbackError("the evaluated ideas differ from the recorded batch")
        build = later_batch.strategies if "earlier_plan" in plan else all_coin_strategies
        return _explain_all_coins(report, full, policy, settings, build(full, registry_config))
    if schema == TREND_REPORT:
        results = {plan["family"]["registry_family"]: report}
    elif schema == FAMILIES_REPORT:
        results = report["families"]
    else:
        raise FeedbackError("no feedback rules for this report format")
    expected = plan.get("family") or plan["trial_registry"]
    registry = build_candidate_registry(read(expected["registry_config"]))
    if registry.registry_sha256 != expected["registry_sha256"]:
        raise FeedbackError("candidate registry differs from the evaluated plan")
    return [_explain_family(family, result, [c for c in registry.candidates if c.family == family],
                            shared, policy, settings)
            for family, result in results.items()]


def _explain_pullback(
    report: Mapping[str, Any], plan: Mapping[str, Any], shared: Mapping[str, Any],
    policy: Mapping[str, Any], settings: Mapping[str, Any],
) -> dict[str, Any]:
    """Only Fibonacci levels can be selected. Ordinary levels are the comparison."""

    tested, rows, comparison = pullback_candidates(plan), report["candidates"], report["comparison"]
    if compare_levels(tested, rows) != comparison:
        raise FeedbackError("the recorded comparison does not follow from its numbers")
    members = [c for c in tested if c.family == FIBONACCI]
    own = {c.candidate_id: rows[c.candidate_id] for c in members}
    output = _explain_family(
        FIBONACCI, {**report, "candidates": own}, members, shared, policy, settings)
    if not comparison["fibonacci_adds_value"]:
        output["findings"].append({
            "code": "LEVELS_NOT_BETTER_THAN_ORDINARY_ONES", "horizon": None,
            "measured": comparison["mean_return_pct"]})
    return {**output, "trials": rows}


def _explain_batch(
    report: Mapping[str, Any], plan: Mapping[str, Any], shared: Mapping[str, Any],
    policy: Mapping[str, Any], settings: Mapping[str, Any], read: Read,
) -> list[dict[str, Any]]:
    """Explain each generated idea. Only one winner of the batch opens validation."""

    batch, ideas = plan["generated_batch"], report["ideas"]
    ledger, number = read(batch["ledger"]), batch["batch"]
    submitted = submitted_candidates(ledger, read(batch["config"]), number)
    if (report["batch_sha256"] != ledger["batches"][number - 1]["batch_sha256"]
            or set(ideas) != set(submitted)):
        raise FeedbackError("the evaluated ideas differ from the recorded batch")
    winners = {idea: result["candidates"][name]["worst_fold_return_pct"]
               for idea, result in ideas.items()
               if (name := result["selection"]["selected_candidate_id"]) is not None}
    best = max(winners, default=None, key=lambda idea: (
        winners[idea], ideas[idea]["selection"]["selected_candidate_id"]))
    chosen = ideas[best]["selection"]["selected_candidate_id"] if best else None
    if (report["selected_candidate_id"], report["validation_opened"]) != (chosen, bool(best)):
        raise FeedbackError("the opened candidate is not the best winner of the batch")
    output = []
    for key, result in ideas.items():
        idea, opened = Idea(*key.split("/")), key == best
        waiting = key in winners and not opened
        outcome = report["outcome"] if opened else "WINNER_NOT_OPENED" if waiting else "REJECT"
        item = _explain_family(
            idea.family, {**result, "validation_opened": opened, "outcome": outcome,
                          "validation": report["validation"] if opened else None},
            submitted[key], shared, policy, settings, may_open=not waiting)
        if waiting:
            # Neither passed nor failed. Another idea used the only validation of the batch.
            item["findings"].append({
                "code": "WINNER_NOT_OPENED", "horizon": idea.horizon,
                "measured": {"worst_year_return_pct": round(winners[key], 4),
                             "opened_idea": best,
                             "opened_worst_year_return_pct": round(winners[best], 4)}})
        # The batch opens the year once, and then it is spent for all of its ideas.
        output.append({**item, "year_opened": bool(best), "extra": {"idea": key}})
    return output


def _gate(
    name: str, passed: bool, threshold: Any, measured: Any, source: str = "THE_EVALUATION_PLAN",
) -> dict[str, Any]:
    return {"gate": name, "threshold": threshold, "measured": measured,
            "threshold_source": source, "passed": passed}


def _version_gates(
    version: Mapping[str, Any], plan: Mapping[str, Any], edge_policy: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Restate every check of one fixed version with its measured value.

    Some plans have checks of their own. A recorded check without a rule here is an error.
    """

    rule, edge, strategy = plan["gates"], plan["decision"]["edge_policy"], plan["strategy"]
    # A later plan on the same years also counts the versions that were tested before it.
    alpha = edge_policy["policy"]["alpha"] * rule.get("share_of_policy_alpha", 1) / strategy.get(
        "versions_on_these_years", len(strategy["versions"]))
    worst, trades = min(version["year_return_pct"]), min(version["year_trades_per_setting"])
    coins, share = version["breadth"]["coins_judged"], version["breadth"]["share"]
    trimmed = version["total_return_without_best_coins_pct"]
    stressed = version["total_return_with_stress_costs_pct"]
    chance, total = version["bootstrap"]["p_value"], version["total_return_pct"]
    rows = {
        "profit_in_every_year": _gate(
            "PROFIT_IN_EVERY_YEAR", worst > 0,
            {"worst_year_return_pct_above": 0}, {"worst_year_return_pct": round(worst, 4)}),
        "enough_trades_in_every_year": _gate(
            "ENOUGH_TRADES_IN_EVERY_YEAR", trades >= rule["minimum_trades_per_year"],
            {"minimum_trades": rule["minimum_trades_per_year"]}, {"trades": round(trades, 4)}),
        "enough_coins": _gate(
            "ENOUGH_COINS", coins >= rule["minimum_judged_coins"],
            {"minimum_coins": rule["minimum_judged_coins"]}, {"coins": coins}),
        "most_coins_profit": _gate(
            "MOST_COINS_PROFIT", share >= rule["minimum_share_of_coins_with_profit"],
            {"minimum_share": rule["minimum_share_of_coins_with_profit"]},
            {"share": round(share, 4)}),
        "profit_without_best_coins": _gate(
            "PROFIT_WITHOUT_THE_BEST_COINS", trimmed > 0,
            {"return_pct_above": 0, "best_coins_removed": rule["best_coins_removed"]},
            {"return_pct": round(trimmed, 4)}),
        "profit_after_stress_costs": _gate(
            "PROFIT_AFTER_STRESS_COSTS", stressed > 0,
            {"return_pct_above": 0}, {"return_pct": round(stressed, 4)}),
        "mean_return_is_significant": _gate(
            "MEAN_RETURN_IS_SIGNIFICANT", chance <= alpha,
            {"maximum_p_value": alpha}, {"p_value": chance}, edge),
    }
    if "timing" in version:
        timing = version["timing"]["p_value"]
        rows["timing_is_significant"] = _gate(
            "TIMING_IS_SIGNIFICANT", timing <= alpha,
            {"maximum_p_value": alpha}, {"p_value": timing}, edge)
    if "always_hedged_total_return_pct" in version:
        control, drawdown = version["always_hedged_total_return_pct"], version["daily_drawdown_pct"]
        rows["better_than_always_hedged"] = _gate(
            "BETTER_THAN_ALWAYS_HEDGED", total > control,
            {"return_pct_above": round(control, 4)}, {"return_pct": round(total, 4)})
        if "dollar_interest_total_return_pct" in version:
            idle = version["dollar_interest_total_return_pct"]
            rows["better_than_dollar_interest"] = _gate(
                "BETTER_THAN_DOLLAR_INTEREST", total > idle,
                {"return_pct_above": round(idle, 4)}, {"return_pct": round(total, 4)})
        rows["profit_exceeds_drawdown"] = _gate(
            "PROFIT_EXCEEDS_DRAWDOWN", total > drawdown,
            {"return_pct_above": round(drawdown, 4)}, {"return_pct": round(total, 4)})
    if "coins_that_left" in version:
        left = len(version["coins_that_left"])
        charge = 100 * plan["rules"]["missing_spot_exit_discount"] * left / strategy["slots"]
        rows["profit_covers_coins_that_left"] = _gate(
            "PROFIT_COVERS_COINS_THAT_LEFT", total - charge > idle,
            {"return_pct_above": round(idle, 4)},
            {"return_pct_after_charge": round(total - charge, 4), "coins_that_left": left})
    if {name: gate["passed"] for name, gate in rows.items()} != version["checks"]:
        raise FeedbackError("the recorded checks do not follow from their numbers")
    return list(rows.values())


def _follows_the_market(result: Mapping[str, Any], horizon: str) -> list[dict[str, Any]]:
    """Name a rule that earned in each year when the coins rose and lost in each other year."""

    years = result["year_return_pct"]
    market = result.get("year_buy_and_hold_return_pct", years)
    same = all((mine > 0) == (coins > 0) for mine, coins in zip(years, market, strict=True))
    if market is years or not same or min(years) > 0 or max(years) <= 0:
        return []
    return [{"code": "PROFIT_ONLY_WHILE_THE_COINS_ROSE", "horizon": horizon,
             "measured": {"year_return_pct": years, "year_buy_and_hold_return_pct": market}}]


def _parameters(members: Iterable[StrategyCandidate]) -> dict[str, dict[str, Any]]:
    return {c.candidate_id: dict(c.parameters) for c in members}


def _plan_settings(module: Any, plan: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """The settings of a plan whose module names them itself."""

    return {s.setting_id: {k: getattr(s, k) for k in plan["strategy"]["parameters"]}
            for s in module.settings(plan)}


def _explain_fixed_versions(
    report: Mapping[str, Any], plan: Mapping[str, Any], settings: Mapping[str, Mapping[str, Any]],
    read: Read,
) -> list[dict[str, Any]]:
    """Explain versions that were fixed before the run. Nothing was selected.

    The settings of a version share one account, so a version counts as one trial.
    """

    strategy, versions = plan["strategy"], report["versions"]
    family, horizon = strategy["family"], strategy["horizon"]
    returns = report["setting_year_return_pct"]
    if (report["settings"] != settings or set(versions) != set(strategy["versions"])
            or any(set(returns.get(name, ())) != set(settings) for name in versions)):
        raise FeedbackError("the evaluated versions differ from the plan")
    rejected = all(version["outcome"] == "REJECT" for version in versions.values())
    if rejected != (report["outcome"] == "REJECT"):
        raise FeedbackError("the recorded outcome does not follow from its versions")
    data, edges = plan["data"], plan["partitions"]["year_boundaries_utc"]
    edge_policy = read(plan["decision"]["edge_policy"])
    output = []
    for name in strategy["versions"]:
        version, years = versions[name], list(returns[name].values())
        gates = _version_gates(version, plan, edge_policy)
        view = {
            "settings": len(settings),
            "settings_with_profit_every_year": sum(min(row) > 0 for row in years),
            "settings_losing_every_year": sum(max(row) < 0 for row in years),
            **{key: version[key] for key in FIXED_VERSION_FIGURES if key in version},
        }
        findings = []
        if version["total_return_pct"] > 0:
            # Chance is a cause to name only when there was a profit.
            findings = [
                {"code": code, "horizon": horizon, "measured": gate["measured"]}
                for gate in gates if not gate["passed"]
                and (code := CHANCE.get(gate["gate"])) is not None]
        findings += _follows_the_market(version, horizon)
        if rejected:
            # The plan closes the idea only when no version passed.
            findings.append({
                "code": "EVERY_FIXED_VERSION_FAILED", "horizon": horizon,
                "measured": {"failed": [g["gate"] for g in gates if not g["passed"]]}})
        output.append({
            "family": family, "gates": gates, "horizons": {horizon: view}, "candidates": (),
            "result": {"outcome": version["outcome"], "validation_opened": False,
                       "candidates": {name: {"by_symbol": version["by_coin"]}}},
            "findings": findings,
            "data_used": [{
                "provider": data["provider"], "symbols": [c["symbol"] for c in data["coins"]],
                "start_utc": edges[0], "end_exclusive_utc": edges[-1], "role": "DEVELOPMENT"}],
            "trials": [f"{family}:{horizon}:{item}" for item in strategy["versions"]],
            "extra": {"group": f"{family}:{horizon}:{name}",
                      "plan_says_next": plan["after_the_result"][
                          "reject" if rejected else "pass"]},
        })
    return output


def _part_findings(
    parts: Mapping[str, float], before: float, costs: float, horizon: str
) -> list[dict[str, Any]]:
    """Tell a result without a profit before costs from one that the costs used up."""

    causes = {
        "NO_PROFIT_BEFORE_COSTS": before <= 0,
        "COSTS_LARGER_THAN_PROFIT": 0 < before <= costs,
    }
    return [{"code": code, "horizon": horizon, "measured": dict(parts)}
            for code, found in causes.items() if found]


def _explain_hedged(
    report: Mapping[str, Any], plan: Mapping[str, Any], read: Read, name: str,
    symbols: Sequence[str],
) -> dict[str, Any]:
    """Explain one version whose two legs cancel the price, whatever its markets and account."""

    result, horizon = report["result"], "POSITION"
    if report["schema"] == VENUE_GAP_REPORT:
        settings = _plan_settings(venue_gap, plan)
    else:
        settings = _parameters(hedged.settings(plan))
    [item] = _explain_fixed_versions(
        {**report, "versions": {name: result},
         "setting_year_return_pct": {name: report["setting_year_return_pct"]}},
        {**plan, "data": {**plan["data"], "coins": [{"symbol": s} for s in symbols]},
         "strategy": {**plan["strategy"], "horizon": horizon, "versions": [name]}},
        settings, read)
    parts = result["result_parts"]
    item["findings"] += _part_findings(
        parts, parts["funding_usd"] + parts["price_gap_usd"], parts["costs_usd"], horizon)
    if not result["checks"]["better_than_always_hedged"]:
        item["findings"].append({
            "code": "METHOD_NOT_BETTER_THAN_ITS_CONTROL", "horizon": horizon,
            "measured": {name: result["total_return_pct"],
                         hedged.ALWAYS: result["always_hedged_total_return_pct"]}})
    item["result"]["candidates"][name]["cost_breakdown"] = parts
    return item


def _explain_hedged_funding(
    report: Mapping[str, Any], plan: Mapping[str, Any], read: Read
) -> list[dict[str, Any]]:
    """Explain the version in which every coin had an account of its own."""

    data, horizon = plan["data"], "POSITION"
    item = _explain_hedged(report, plan, read, "HEDGED_FUNDING", data["symbols"])
    [perpetual] = item["data_used"]
    return [{
        **item,
        "more_data": [{**perpetual, "provider": data["spot_provider"],
                       "symbols": [s.removesuffix("_PERP") for s in data["symbols"]]}],
        # The control cannot pass, but its result is seen, so it counts as a trial too.
        "trials": [*item["trials"], f"{hedged.ALWAYS}:{horizon}"],
        "extra": {**item["extra"], "group": f"{hedged.HEDGED}:{horizon}"},
    }]


def _explain_funding_portfolio(
    report: Mapping[str, Any], plan: Mapping[str, Any], read: Read
) -> list[dict[str, Any]]:
    """Explain the version whose one account goes to the coins with the highest funding.

    Its second test uses prices from after the plan, with two quarters in place of the years.
    Another version earns the gap between two exchanges, so its second leg is a perpetual too.
    """

    data, result, forward = plan["data"], report["result"], report["schema"] == HEDGED_FORWARD_REPORT
    name = FUNDING_PORTFOLIOS[report["schema"]]
    # The plan takes the gates of the first version, but not their share of the policy alpha.
    gates = {k: v for k, v in plan["gates"].items() if k != "share_of_policy_alpha"}
    symbols = data["symbols"] if forward else [c["symbol"] for c in data["coins"]]
    item = _explain_hedged(report, {**plan, "gates": gates}, read, name, symbols)
    measured = {name: result["total_return_pct"],
                "dollar_interest": result["dollar_interest_total_return_pct"]}
    if not result["checks"]["better_than_dollar_interest"]:
        item["findings"].append({
            "code": "NOT_BETTER_THAN_IDLE_DOLLARS", "horizon": "POSITION", "measured": measured})
    elif not result["checks"].get("profit_covers_coins_that_left", True):
        item["findings"].append({
            "code": "PROFIT_DOES_NOT_COVER_COINS_THAT_LEFT", "horizon": "POSITION",
            "measured": {**measured, "charge": result["charge_for_coins_that_left_pct"],
                         "coins_that_left": result["coins_that_left"]}})
    [perpetual] = item["data_used"]
    if report["schema"] == VENUE_GAP_REPORT:
        second = data["second_venue"]
        if report["second_provider"] != second["provider"]:
            raise FeedbackError("the second exchange differs from the plan")
        return [{**item, "more_data": [{
            **perpetual, "provider": second["provider"], "symbols": [
                second["names"].get(symbol, symbol.removesuffix("USDT")) for symbol in symbols]}]}]
    if forward:
        pairs = [symbol.removesuffix("_PERP") for symbol in symbols]
        # A reader would otherwise take the two results of `year_return_pct` for years.
        item["horizons"]["POSITION"]["parts_of_the_year_start_utc"] = (
            plan["partitions"]["year_boundaries_utc"][:-1])
    else:
        pairs = [data["spot_pairs"].get(symbol, (symbol, 1))[0] for symbol in symbols]
    return [{**item, "more_data": [
        {**perpetual, "provider": data["spot_provider"], "symbols": pairs}]}]


def _portfolio_gates(result: Mapping[str, Any], plan: Mapping[str, Any], alpha: float) -> list:
    """Restate every check of a portfolio with daily weights with its measured value.

    Each plan has checks of its own. A recorded check without a rule here is an error.
    """

    edge = plan["decision"]["edge_policy"]
    rule = {**plan.get("gates", {}), **plan.get("limits", {})}
    worst, total = min(result["year_return_pct"]), result["total_return_pct"]
    stressed, drawdown = result["total_return_with_stress_costs_pct"], result["daily_drawdown_pct"]
    rows = {"profit_in_every_year": _gate(
        "PROFIT_IN_EVERY_YEAR", worst > 0,
        {"worst_year_return_pct_above": 0}, {"worst_year_return_pct": round(worst, 4)})}
    if "year_return_with_delisted_coins_pct" in result:
        mixed = min(result["year_return_with_delisted_coins_pct"])
        rows["profit_with_delisted_coins_in_every_year"] = _gate(
            "PROFIT_WITH_DELISTED_COINS", mixed > 0,
            {"worst_year_return_pct_above": 0}, {"worst_year_return_pct": round(mixed, 4)})
    if "coins_held" in result:  # A plan for a few named coins has neither check.
        held, trimmed = result["coins_held"], result["total_return_without_best_coins_pct"]
        rows["enough_coins"] = _gate(
            "ENOUGH_COINS", held >= rule["minimum_held_coins_in_total"],
            {"minimum_coins": rule["minimum_held_coins_in_total"]}, {"coins": held})
        rows["profit_without_best_coins"] = _gate(
            "PROFIT_WITHOUT_THE_BEST_COINS", trimmed > 0,
            {"return_pct_above": 0, "best_coins_removed": rule["best_coins_removed"]},
            {"return_pct": round(trimmed, 4)})
    rows |= {
        "profit_after_stress_costs": _gate(
            "PROFIT_AFTER_STRESS_COSTS", stressed > 0,
            {"return_pct_above": 0}, {"return_pct": round(stressed, 4)}),
        "mean_return_is_significant": _gate(
            "MEAN_RETURN_IS_SIGNIFICANT", result["bootstrap"]["p_value"] <= alpha,
            {"maximum_p_value": alpha}, {"p_value": result["bootstrap"]["p_value"]}, edge),
    }
    for test, name in (("ranking", "ranking"), ("timing", "timing"), ("moment", "moment"),
                       ("random_coins", "choice_of_coins")):
        if test in result:
            chance = result[test]["p_value"]
            rows[f"{name}_is_significant"] = _gate(
                f"{name.upper()}_IS_SIGNIFICANT", chance <= alpha,
                {"maximum_p_value": alpha}, {"p_value": chance}, edge)
    if "enough_trades_in_every_year" in result["checks"]:
        least, fewest = rule["minimum_trades_per_year"], min(result["year_trades"])
        rows["enough_trades_in_every_year"] = _gate(
            "ENOUGH_TRADES_IN_EVERY_YEAR", fewest >= least,
            {"minimum_trades": least}, {"trades": fewest})
    if "every_coin" in result:
        control = result["every_coin"]
        sharpe, other = result["annualized_sharpe"], control["annualized_sharpe"]
        rows["better_than_every_coin"] = _gate(
            "BETTER_THAN_EVERY_COIN",
            total > control["total_return_pct"] and None not in (sharpe, other)
            and sharpe > other,
            {"return_pct_above": control["total_return_pct"], "annualized_sharpe_above": other},
            {"return_pct": total, "annualized_sharpe": sharpe})
    if "always_held" in result:
        sharpe, other = result["annualized_sharpe"], result["always_held"]["annualized_sharpe"]
        rows["better_sharpe_than_always_held"] = _gate(
            "BETTER_SHARPE_THAN_ALWAYS_HELD", None not in (sharpe, other) and sharpe > other,
            {"annualized_sharpe_above": other}, {"annualized_sharpe": sharpe})
    if "holding" in result:
        control = result["holding"]
        sharpe, other = result["annualized_sharpe"], control["annualized_sharpe"]
        rows["more_profit_than_holding"] = _gate(
            "MORE_PROFIT_THAN_HOLDING", total > control["total_return_pct"],
            {"return_pct_above": control["total_return_pct"]}, {"return_pct": total})
        rows["better_sharpe_than_holding"] = _gate(
            "BETTER_SHARPE_THAN_HOLDING", None not in (sharpe, other) and sharpe > other,
            {"annualized_sharpe_above": other}, {"annualized_sharpe": sharpe})
    if "market_beta" in result:
        beta, limit = result["market_beta"], rule["maximum_market_beta"]
        rows["little_market_risk"] = _gate(
            "LITTLE_MARKET_RISK", beta is not None and abs(beta) <= limit,
            {"maximum_market_beta_either_way": limit}, {"market_beta": beta})
    rows["profit_exceeds_drawdown"] = _gate(
        "PROFIT_EXCEEDS_DRAWDOWN", total > drawdown,
        {"return_pct_above": round(drawdown, 4)}, {"return_pct": round(total, 4)})
    if {name: gate["passed"] for name, gate in rows.items()} != result["checks"]:
        raise FeedbackError("the recorded checks do not follow from their numbers")
    return list(rows.values())


def _one_side_earned(result: Mapping[str, Any], horizon: str) -> list[dict[str, Any]]:
    """Name a long and short portfolio of which only one side made money over all years."""

    sides = {side: result[f"year_return_{side}_side_pct"] for side in ("long", "short")
             if f"year_return_{side}_side_pct" in result}
    earned = {side: math.prod(1 + year / 100 for year in years) > 1
              for side, years in sides.items()}
    if len(set(earned.values())) < 2:
        return []
    return [{"code": "ONLY_ONE_SIDE_EARNED", "horizon": horizon,
             "measured": {f"{side}_side_year_return_pct": sides[side] for side in sides}}]


def _idle_model(model: Mapping[str, Any], horizon: str) -> list[dict[str, Any]]:
    """Name a model that had no forecast on more than half of the days."""

    idle = {k: model[k] for k in ("days_before_enough_training", "days_without_a_useful_signal")}
    if 2 * sum(idle.values()) <= model["days"]:
        return []
    return [{"code": "MODEL_HAD_NO_FORECAST_ON_MOST_DAYS", "horizon": horizon,
             "measured": {"days": model["days"], **idle}}]


def _few_coins_rose(
    moves: Sequence[Mapping[str, Any]], returns: Sequence[float], horizon: str
) -> list[dict[str, Any]]:
    """Name the losing years in which most coins that were sold short fell, but not on average."""

    found = [{"year": i, "account_return_pct": value, **row}
             for i, (value, row) in enumerate(zip(returns, moves, strict=True), start=1)
             if value < 0 and row["coins"]
             and row["average_price_change_pct"] > 0 > row["median_price_change_pct"]]
    return [{"code": "A_FEW_COINS_ROSE_TOO_FAR", "horizon": horizon,
             "measured": {"years": found}}] if found else []


def _portfolio_settings(schema: str, plan: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    grid = plan["strategy"]["parameters"]
    if schema == TREND_ENSEMBLE_REPORT:
        return {f"trend-{days}d": {"lookback_days": days} for days in grid["lookback_days"]}
    return _plan_settings(PORTFOLIOS[schema], plan)


def _explain_portfolio(
    report: Mapping[str, Any], plan: Mapping[str, Any], read: Read,
    settings: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Explain one portfolio with a target weight for each coin and day.

    All settings share the account, and none of them was selected. Another report can pass
    the settings of the one version that it tested.
    """

    result, strategy, horizon = report["result"], plan["strategy"], "POSITION"
    family, on_pionex = strategy["family"], report["schema"] == ROTATION_REPORT
    if "always_held_sharpe" in result:
        # The control has no Sharpe ratio when its value never changes. That counts as zero.
        control = {"annualized_sharpe": result["always_held_sharpe"] or 0.0}
        result = {**result, "always_held": control}
    settings = settings or _portfolio_settings(report["schema"], plan)
    years, rejected = report["setting_year_return_pct"], result["outcome"] == "REJECT"
    if (report["settings"] != settings or set(years) != set(settings)
            or report["outcome"] != result["outcome"]):
        raise FeedbackError("the evaluated portfolio differs from the plan")
    # A later plan on the same years also counts the versions that were tested before it.
    alpha = (read(plan["decision"]["edge_policy"])["policy"]["alpha"]
             * plan.get("gates", {}).get("share_of_policy_alpha", 1)
             / strategy.get("versions_on_these_years", 1))
    gates = _portfolio_gates(result, plan, alpha)
    failed = [gate["gate"] for gate in gates if not gate["passed"]]
    parts = result["result_parts_pct"]
    findings = _follows_the_market(result, horizon) + _part_findings(
        parts, parts["price"] + parts["funding"], -parts["fees"] - parts["slippage"], horizon)
    if result["total_return_pct"] > 0:
        # Chance is a cause to name only when there was a profit.
        findings += [{"code": CHANCE[gate["gate"]], "horizon": horizon,
                      "measured": gate["measured"]}
                     for gate in gates if not gate["passed"] and gate["gate"] in CHANCE]
    if "RANKING_IS_SIGNIFICANT" in failed:
        findings.append({"code": "RANKING_NOT_BETTER_THAN_RANDOM_COINS", "horizon": horizon,
                         "measured": {"p_value": result["ranking"]["p_value"]}})
    if "CHOICE_OF_COINS_IS_SIGNIFICANT" in failed:
        findings.append({"code": "RANKING_NOT_BETTER_THAN_RANDOM_COINS", "horizon": horizon,
                         "measured": {"p_value": result["random_coins"]["p_value"]}})
    if "MOMENT_IS_SIGNIFICANT" in failed:
        findings.append({"code": "ENTRY_NOT_BETTER_THAN_RANDOM_MOMENTS", "horizon": horizon,
                         "measured": {"p_value": result["moment"]["p_value"]}})
    for checks, control in (
            ({"BETTER_THAN_EVERY_COIN"}, "every_coin"),
            ({"BETTER_SHARPE_THAN_ALWAYS_HELD"}, "always_held"),
            ({"MORE_PROFIT_THAN_HOLDING", "BETTER_SHARPE_THAN_HOLDING"}, "holding")):
        if checks & set(failed):
            findings.append({
                "code": "METHOD_NOT_BETTER_THAN_ITS_CONTROL", "horizon": horizon,
                "measured": {name: {k: row[k] for k in ("total_return_pct", "annualized_sharpe")
                                    if k in row}
                             for name, row in ((family, result), (control, result[control]))}})
    if "LITTLE_MARKET_RISK" in failed:
        findings.append({"code": "MARKET_RISK_NOT_REMOVED", "horizon": horizon,
                         "measured": {"market_beta": result["market_beta"]}})
    model, listed = report.get("model"), report.get("new_coins")
    by_coin = report.get("coin_year_return_pct")  # Only a plan for a few named coins has this.
    if rejected:
        findings += _one_side_earned(result, horizon)
        findings += _idle_model(model, horizon) if model else []
        if listed:
            findings += _few_coins_rose(listed["years"], result["year_return_pct"], horizon)
        findings.append({"code": "EVERY_FIXED_VERSION_FAILED", "horizon": horizon,
                         "measured": {"failed": failed}})
    data, parts_of_time, more = plan["data"], plan["partitions"], []
    if on_pionex:
        edges, symbols = parts_of_time["update_fold_boundaries_utc"], list(data["symbols"])
    else:
        edges = parts_of_time["year_boundaries_utc"]
        symbols = [c["symbol"] for c in data["coins"]] if "coins" in data else data["symbols"]
    window = {"start_utc": edges[0], "end_exclusive_utc": edges[-1], "role": "DEVELOPMENT"}
    if "delisted_check" in plan:
        gone = plan["delisted_check"]
        more = [{"provider": gone["provider"],
                 "symbols": [c["symbol"] for c in gone["coins"]], **window}]
    return [{
        "family": family, "gates": gates, "findings": findings, "candidates": (),
        "horizons": {horizon: {
            "settings": len(settings),
            "settings_with_profit_every_year": sum(min(row) > 0 for row in years.values()),
            "settings_losing_every_year": sum(max(row) < 0 for row in years.values()),
            **{key: result[key] for key in PORTFOLIO_FIGURES if key in result},
            **({"model": model} if model else {}),
            **({"new_coins": listed} if listed else {}),
            **({"coin_year_return_pct": by_coin} if by_coin else {}),
        }},
        "result": {
            "outcome": result["outcome"], "validation_opened": False,
            "candidates": {family: {"by_symbol": by_coin or result["contribution_by_coin"],
                                    "cost_breakdown": parts}}},
        "data_used": [{"provider": data["provider"], "symbols": symbols, **window}],
        "more_data": more,
        # The Pionex budget counts every setting whose return was calculated. The plans for
        # the earlier Binance years count one version each.
        "trials": list(settings) if on_pionex else [f"{family}:{horizon}"],
        "extra": {"group": f"{family}:{horizon}",
                  "plan_says_next": plan["after_the_result"]["reject" if rejected else "pass"]},
    }]


def _explain_later_years(
    report: Mapping[str, Any], plan: Mapping[str, Any], read: Read
) -> list[dict[str, Any]]:
    """Explain a finished version that was tested again, unchanged, with years it had not seen.

    Every check has to pass on the new years alone and again on all years together.
    """

    strategy, edges = plan["strategy"], plan["partitions"]["year_boundaries_utc"]
    parts, gates, findings = {}, [], []
    for name, more in (("new_years", {}), ("all_years", report["all_years"])):
        part, chosen = {**report, **more, "schema": LEARNED_RANK_REPORT}, strategy["parts"][name]
        [item] = _explain_portfolio(
            {**part, "outcome": part["result"]["outcome"]},
            {**plan, "partitions": {"year_boundaries_utc": edges[chosen["first_year"]:]},
             "strategy": {**strategy, "versions_on_these_years": chosen["versions"]}}, read)
        if (part["result"]["outcome"] == "REJECT") == all(g["passed"] for g in item["gates"]):
            raise FeedbackError("the outcome of one part does not follow from its gates")
        parts[name] = item
        gates += [{**g, "gate": f"{name.upper()}_{g['gate']}"} for g in item["gates"]]
        findings += [{**f, "part": name} for f in item["findings"]
                     if f["code"] != "EVERY_FIXED_VERSION_FAILED"]

    # The known years are calculated again. Another result would mean another version.
    before, known = plan["finished_version"]["year_return_pct"], report["known_years"]
    now = report["all_years"]["result"]["year_return_pct"][:len(before)]
    limit = strategy["largest_difference_of_known_years_pct"]
    difference = max(abs(a - b) for a, b in zip(before, now, strict=True))
    if known != {"first_test_year_return_pct": before, "this_test_year_return_pct": now,
                 "version_is_unchanged": difference <= limit}:
        raise FeedbackError("the comparison with the first test does not follow from its numbers")
    gates.append(_gate("VERSION_IS_UNCHANGED", difference <= limit,
                       {"largest_difference_pct": limit}, {"difference_pct": round(difference, 4)}))

    new, every, horizon = parts["new_years"], parts["all_years"], "POSITION"
    rejected = report["outcome"] == "REJECT"
    if report["result"]["total_return_pct"] <= 0:
        findings.append({
            "code": "PROFIT_DID_NOT_CONTINUE_ON_NEW_YEARS", "horizon": horizon,
            "measured": {"known_year_return_pct": now,
                         "new_year_return_pct": report["result"]["year_return_pct"]}})
    if rejected:
        findings.append({
            "code": "EVERY_FIXED_VERSION_FAILED", "horizon": horizon,
            "measured": {"failed": [g["gate"] for g in gates if not g["passed"]]}})
    return [{
        **new, "gates": gates, "findings": findings,
        "horizons": {horizon: {
            **new["horizons"][horizon], "all_years": every["horizons"][horizon],
            "known_years": known}},
        "result": {**new["result"], "outcome": report["outcome"]},
        "data_used": every["data_used"],
        # The plan counts the second test of the same version as another trial.
        "trials": [f"{new['family']}:{horizon}:later_years"],
        "extra": {**new["extra"],
                  "plan_says_next": plan["after_the_result"]["reject" if rejected else "pass"]},
    }]


def _learning_failures(
    rows: Sequence[Mapping[str, Any]], limits: Mapping[str, Any]
) -> dict[str, list[str]]:
    """The conditions that each score model missed on the years that only select a model."""

    luck = max(0.0, *(row["twin_return_pct"] for row in rows))
    pairs: dict[tuple[Any, ...], list[Mapping[str, Any]]] = {}
    for row in rows:
        pairs.setdefault((row["weight_set"], row["period"], row["sides"]), []).append(row)
    return {row["model"]: [name for name, met in (
        ("PROFIT_IN_EVERY_YEAR", min(row["year_return_pct"]) > 0),
        ("ENOUGH_TRADES_IN_EVERY_YEAR",
         min(row["year_trades"]) >= limits["minimum_trades_per_year"]),
        ("BETTER_THAN_EVERY_RANDOM_TWIN", row["total_return_pct"] > luck),
        ("PROFIT_WITH_THE_OTHER_MINIMUM_SCORE", all(
            other["total_return_pct"] > 0
            for other in pairs[row["weight_set"], row["period"], row["sides"]]
            if other is not row)),
    ) if not met] for row in rows}


def _explain_score_history(
    report: Mapping[str, Any], plan: Mapping[str, Any], read: Read, diagnosis: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Explain the test of the score models on past prices.

    The first years only select a model, so they can never pass. The later years are read for
    the selected model alone. Without one they stay closed, and the first years are explained.
    """

    learning, limits = report["learning_years"], plan["limits"]
    rows, chosen, result = learning["models"], report["selected_model"], report["result"]
    models = {m.model_id: {"weight_set": m.weight_set, "minimum": m.minimum, "period": m.period,
                           "sides": m.sides} for m in score_models.models(plan)}
    if [(row["model"], {k: row[k] for k in models[row["model"]]}) for row in rows] != list(
            models.items()):
        raise FeedbackError("the evaluated score models differ from the plan")
    missed = _learning_failures(rows, limits)
    if (score_history.select(rows, limits) != chosen or (chosen is None) != all(missed.values())
            or (result is not None) != report["later_years_opened"]
            or (result is None) != (chosen is None)
            or report["outcome"] != (result["outcome"] if result else "REJECT")):
        raise FeedbackError("the recorded selection does not follow from its numbers")
    family, horizon = plan["strategy"]["family"], "POSITION"
    edges = plan["partitions"]["year_boundaries_utc"]
    split = edges.index(plan["partitions"]["new_years_start_utc"])
    missing = Counter(name for names in missed.values() for name in names)
    counts = {"models": len(rows), "models_with_every_condition": sum(
        not names for names in missed.values()), "models_that_missed": dict(sorted(missing.items()))}
    gate = _gate("ONE_MODEL_SELECTED_ON_THE_EARLIER_YEARS", chosen is not None,
                 {"minimum_models_with_every_condition": 1,
                  "minimum_trades_per_year": limits["minimum_trades_per_year"]}, counts)
    earlier = {
        "selected_model": chosen, **counts,
        "every_coin_year_return_pct": learning["every_coin_year_return_pct"],
        "best_random_twin_return_pct": max(row["twin_return_pct"] for row in rows),
        "by_model": {row["model"]: {**{k: row[k] for k in (
            "year_return_pct", "year_trades", "total_return_pct", "twin_return_pct",
            "result_parts_pct")}, "missed": missed[row["model"]]} for row in rows}}
    if chosen is None:
        findings = _learning_findings(rows, learning, diagnosis, horizon)
        findings.append({"code": "EVERY_FIXED_VERSION_FAILED", "horizon": horizon,
                         "measured": {"failed": [gate["gate"]]}})
        item = {
            "family": family, "gates": [], "findings": findings, "candidates": (),
            "horizons": {horizon: {"settings": len(rows)}},
            "result": {
                "outcome": "REJECT", "validation_opened": False,
                "candidates": {row["model"]: {"cost_breakdown": row["result_parts_pct"]}
                               for row in rows}},
            "extra": {"group": f"{family}:{horizon}",
                      "plan_says_next": plan["after_the_result"]["reject"]}}
    else:
        one = {chosen: models[chosen]}
        [item] = _explain_portfolio(
            {**report, "settings": one,
             "setting_year_return_pct": {chosen: result["year_return_pct"]}},
            {**plan, "partitions": {"year_boundaries_utc": edges[split:]}, "strategy": {
                **plan["strategy"],
                "versions_on_these_years": plan["strategy"]["versions_on_later_years"]}},
            read, one)
        if result["total_return_pct"] <= 0:
            [row] = [row for row in rows if row["model"] == chosen]
            item["findings"].insert(0, {
                "code": "PROFIT_DID_NOT_CONTINUE_ON_NEW_YEARS", "horizon": horizon,
                "measured": {"known_year_return_pct": row["year_return_pct"],
                             "new_year_return_pct": result["year_return_pct"]}})
    data = plan["data"]
    return [{
        **item, "gates": [gate, *item["gates"]],
        "horizons": {horizon: {**item["horizons"][horizon], "earlier_years": earlier}},
        # Years that stayed closed are not used up.
        "data_used": [{
            "provider": data["provider"], "symbols": [c["symbol"] for c in data["coins"]],
            "start_utc": edges[0], "end_exclusive_utc": edges[split if chosen is None else -1],
            "role": "DEVELOPMENT"}],
        # The plan counts the whole comparison as one version on these years.
        "trials": [f"{family}:{horizon}"],
    }]


def _learning_findings(
    rows: Sequence[Mapping[str, Any]], learning: Mapping[str, Any], diagnosis: Mapping[str, Any],
    horizon: str,
) -> list[dict[str, Any]]:
    """What most score models have in common when none of them could be selected."""

    parts = [row["result_parts_pct"] for row in rows]
    findings = _common_cost_cause(
        [(p["price"] + p["funding"], sum(p.values())) for p in parts],
        diagnosis["cost_share"], horizon, "pct")
    market = learning["every_coin_year_return_pct"]
    follow = sum(bool(_follows_the_market(
        {**row, "year_buy_and_hold_return_pct": market}, horizon)) for row in rows)
    if follow >= diagnosis["one_weak_year_share"] * len(rows):
        findings.append({
            "code": "PROFIT_ONLY_WHILE_THE_COINS_ROSE", "horizon": horizon,
            "measured": {"models": len(rows), "models_with_this_pattern": follow,
                         "year_buy_and_hold_return_pct": market}})
    better = sum(row["total_return_pct"] > row["twin_return_pct"] for row in rows)
    if 2 * better <= len(rows):
        findings.append({
            "code": "SCORES_NOT_BETTER_THAN_THEIR_RANDOM_TWINS", "horizon": horizon,
            "measured": {
                "models": len(rows), "models_better_than_their_twin": better,
                "median_model_return_pct": round(
                    statistics.median(row["total_return_pct"] for row in rows), 4),
                "median_twin_return_pct": round(
                    statistics.median(row["twin_return_pct"] for row in rows), 4)}})
    return findings


def _coin_gates(
    screen: Mapping[str, Any], validation: Mapping[str, Any] | None, plan: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Restate whether a leader earns on most coins and survives the delisted ones."""

    rule = plan["breadth_gate"]
    share, judged = rule["minimum_share_of_coins_with_profit"], rule["minimum_judged_coins"]
    breadth, trimmed = screen["breadth"], screen["return_without_best_coins_pct"]
    mixed = min(screen["fold_return_with_delisted_coins_pct"])
    screened = [
        _gate("ENOUGH_COINS", breadth["coins_judged"] >= judged,
              {"minimum_coins": judged}, {"coins": breadth["coins_judged"]}),
        _gate("MOST_COINS_PROFIT", breadth["share"] >= share,
              {"minimum_share": share}, {"share": round(breadth["share"], 4)}),
        _gate("PROFIT_WITHOUT_THE_BEST_COINS", trimmed > 0,
              {"return_pct_above": 0, "best_coins_removed": rule["best_coins_removed"]},
              {"return_pct": round(trimmed, 4)}),
        _gate("PROFIT_WITH_DELISTED_COINS", mixed > 0,
              {"worst_year_return_pct_above": 0}, {"worst_year_return_pct": round(mixed, 4)}),
    ]
    if [gate["passed"] for gate in screened] != [screen["checks"][name] for name in (
            "enough_coins", "most_coins_profit", "profit_without_best_coins",
            "profit_with_delisted_coins")]:
        raise FeedbackError("the recorded coin checks do not follow from their numbers")
    if validation is None:
        return screened, []
    share_open, gone = validation["breadth"]["share"], validation["return_with_delisted_coins_pct"]
    return screened, [
        _gate("MOST_COINS_PROFIT_IN_VALIDATION", share_open >= share,
              {"minimum_share": share}, {"share": round(share_open, 4)}),
        _gate("PROFIT_WITH_DELISTED_COINS_IN_VALIDATION", gone > 0,
              {"return_pct_above": 0}, {"return_pct": round(gone, 4)}),
    ]


def _explain_all_coins(
    report: Mapping[str, Any], plan: Mapping[str, Any], policy: Mapping[str, Any],
    settings: Mapping[str, Any], strategies: Strategies,
) -> list[dict[str, Any]]:
    """Explain each family and holding period. Every coin trades in its own account.

    A family that cannot be selected ran only for comparison. It gets no record of
    its own, but its trials count.
    """

    # Every listed coin is already in the test, so asking for more markets is pointless.
    rules = {k: v for k, v in settings["change_requests"].items() if k != "TOO_FEW_TRADES"}
    tested: dict[str, list[StrategyCandidate]] = {}
    for candidate in strategies.trials:
        tested.setdefault(f"{candidate.family}:{candidate.horizon}", []).append(candidate)
    if {name: set(group["candidates"]) for name, group in report["groups"].items()} != {
            name: {c.candidate_id for c in members} for name, members in tested.items()}:
        raise FeedbackError("the evaluated groups differ from the plan")
    delisted, year_opened = [], any(g["validation_opened"] for g in report["groups"].values())
    if report["coverage"]["delisted_coins_read"]:
        parts, check = plan["partitions"], plan["delisted_check"]
        delisted = [{
            "provider": check["provider"], "symbols": [c["symbol"] for c in check["coins"]],
            "start_utc": parts["update_start_utc"],
            "end_exclusive_utc": parts[
                "validation_end_exclusive_utc" if year_opened else "update_end_exclusive_utc"],
            "role": "DEVELOPMENT"}]
    output = []
    for name, members in tested.items():
        group = report["groups"][name]
        family, horizon = name.split(":")
        if family not in strategies.selectable:
            if (group["selection"] != COMPARISON_ONLY or group["validation_opened"]
                    or group["outcome"] != "REJECT"):
                raise FeedbackError("a group that is only a comparison was selected")
            continue
        screen, validation = group["screen"], group["validation"]
        # The coins are checked as one portfolio, so the shared checks see one market.
        item = _explain_family(
            family, {**group, "validation": validation and {"ALL_COINS": validation}},
            members, plan, policy, settings,
            may_open=screen is not None and all(screen["checks"].values()))
        if screen is not None:
            screened, opened = _coin_gates(screen, validation, plan)
            item["gates"] += screened + opened
            for code, gates in (("LEADER_FAILS_THE_COIN_CHECKS", screened),
                                ("VALIDATION_FAILED", opened)):
                failed = [gate["gate"] for gate in gates if not gate["passed"]]
                if failed:
                    item["findings"].append(
                        {"code": code, "horizon": horizon, "measured": {"gates": failed}})
        output.append({**item, "year_opened": year_opened, "more_data": delisted, "rules": rules,
                       "trials": [c.candidate_id for c in strategies.trials],
                       "extra": {"group": name}})
    return output


def _compare_with_control(
    output: list[dict[str, Any]], recorded: Mapping[str, Mapping[str, Any]],
    compare: Callable[[str, str], Mapping[str, Any]], helped: str, code: str,
) -> list[dict[str, Any]]:
    """Add a finding to each group whose idea did no better than its control."""

    names = [item["extra"]["group"] for item in output]
    if {name: compare(*name.split(":")) for name in names} != recorded:
        raise FeedbackError("the recorded comparison does not follow from its numbers")
    for name, item in zip(names, output):
        if not recorded[name][helped]:
            item["findings"].append({"code": code, "horizon": name.split(":")[1],
                                     "measured": recorded[name]["mean_return_pct"]})
    return output


def evaluation_records(
    report: Mapping[str, Any], *, report_sha256: str, read: Read, load_plan: LoadPlan,
    settings: Mapping[str, Any], earlier: Sequence[Mapping[str, Any]] = (),
) -> list[dict[str, Any]]:
    """Explain one finished evaluation, with one record for each strategy family."""

    run = report["run"]
    plan = read(run["plan"])
    shared = read(plan["shared_plan"]) if "shared_plan" in plan else plan
    # A plan can take its costs from another plan than its data.
    source = plan.get("sections_from", {}).get("costs_bps_per_side")
    costs = (read(source) if source else shared)["costs_bps_per_side"]
    records = []
    for item in _explain(report, plan, shared, read, settings, earlier, load_plan):
        family, result, horizons = item["family"], item["result"], item["horizons"]
        gates, findings = item["gates"], item["findings"]
        passed = all(gate["passed"] for gate in gates)
        if passed == (result["outcome"] == "REJECT"):
            raise FeedbackError("the recorded outcome does not follow from its gates")
        opened = item.get("year_opened", result["validation_opened"])
        data_used = item.get("data_used") or _data_used(shared, opened, [*earlier, *records])
        data_used += item.get("more_data", ())
        window = {k: data_used[0][k] for k in
                  ("provider", "symbols", "start_utc", "end_exclusive_utc")}
        closed = {f["horizon"]: f["code"] for f in findings if f["code"] in CLOSING}
        records.append({
            "schema": RECORD,
            "source": {
                "kind": "EVALUATION", "run_id": run["run_id"], "main_sha": run["main_sha"],
                "plan": run["plan"], "report_sha256": report_sha256},
            "family": family,
            "outcome": result["outcome"],
            "failed_gates": list(dict.fromkeys(g["gate"] for g in gates if not g["passed"])),
            "gates": gates,
            "horizons": horizons,
            "findings": findings,
            "closed_combinations": [
                {"schema": CLOSED, "family": family, "horizon": horizon, "data_window": window,
                 "report_sha256": report_sha256, "reason": reason,
                 "reopen": "ONLY_WITH_DIFFERENT_RULES_AND_A_STATED_REASON"}
                for horizon, reason in closed.items()],
            "change_requests": [] if passed else _requests(
                family, findings, item["candidates"], report_sha256,
                item.get("rules", settings["change_requests"])),
            "tested_requests": _comparisons(
                plan.get("answers_change_requests", ()), horizons, data_used, costs, earlier),
            "data_used": data_used,
            "costs_bps_per_side": costs,
            "trials": sorted(item["trials"]),
            "evidence_not_recorded": [
                name for name in WANTED_EVIDENCE
                if not all(name in row for row in result["candidates"].values())],
            "limits": [
                "Candidates of one holding period share most rules, so their agreement is "
                "weak evidence.",
                "A finding describes a pattern. It does not prove the cause.",
                "A version shaped by this record needs other data to qualify.",
            ],
            "authority": _no_authority(),
            **item["extra"],
        })
    return records


def _performance(
    rows: Sequence[Mapping[str, Any]], policy: Mapping[str, Any]
) -> tuple[dict[str, Any], str]:
    """Measure closed trades and name the conclusion. Few trades give none."""

    net = [t["net_pnl_usd"] for t in rows]
    wins, losses = sum(v for v in net if v > 0), -sum(v for v in net if v < 0)
    multiples = [t["r_multiple"] for t in rows if t["r_multiple"] is not None]
    expectancy = statistics.fmean(multiples) if multiples else None
    factor = wins / losses if losses else None
    if len(rows) < policy["minimum_trades"]:
        code = "PAPER_SAMPLE_TOO_SMALL"
    elif factor is not None and factor < policy["minimum_profit_factor"]:
        code = "PAPER_LOSES_AFTER_COSTS"
    elif expectancy is not None and expectancy <= policy["minimum_expectancy_r"]:
        # A few trades with a large size can lift the account while the usual trade loses.
        code = "PAPER_GAINS_BUT_AVERAGE_TRADE_LOSES" if sum(net) > 0 else "PAPER_LOSES_AFTER_COSTS"
    else:
        code = "PAPER_PROFITABLE_SO_FAR"
    return {
        "closed_trades": len(rows),
        "win_rate": round(sum(v > 0 for v in net) / len(rows), 4) if rows else None,
        "net_pnl_usd": round(sum(net), 4),
        "fees_usd": round(sum(t["fees_usd"] for t in rows), 4),
        "expectancy_r": None if expectancy is None else round(expectancy, 4),
        "profit_factor": None if factor is None else round(factor, 4),
        "exits": dict(sorted(Counter(t["exit_reason"] for t in rows).items())),
    }, code


def _stopped(report: Mapping[str, Any]) -> bool:
    return bool(report["market"].get("account_risk", {}).get("new_entries_stopped"))


def paper_record(
    reports: Sequence[Mapping[str, Any]], trades: Sequence[Mapping[str, Any]], *,
    commit: str, registered: Mapping[str, str], policy: Mapping[str, Any],
    ledgers: Mapping[str, tuple[Mapping[str, Any], Sequence[Mapping[str, Any]]]],
) -> dict[str, Any]:
    """Explain the simulated account and each strategy.

    `registered` maps a strategy to the hash of its code. `ledgers` holds the latest
    report and the trades of every strategy ledger. The account misses entries while
    it holds a position, so a strategy is judged by the ledger of its current code and
    by the account only when it has no such ledger.
    """

    latest = reports[-1]
    strategies, own, current = {}, {}, {}
    findings = [] if registered else [{"code": "NO_QUALIFIED_STRATEGY", "strategy_id": None}]
    for ledger, (report, rows) in sorted(ledgers.items()):
        identity, (measured, code) = report["market"]["strategy"], _performance(rows, policy)
        name = identity["strategy_id"]
        active = registered.get(name) == identity["implementation_sha256"]
        own[ledger] = {"strategy_id": name, "registered": active,
                       "equity_usd": report["account"]["equity_usd"], **measured}
        if active:
            current[name] = [{"code": code, "strategy_id": name, "ledger": ledger}]
            if _stopped(report):
                # It takes no more entries, so it may never reach the minimum of trades.
                current[name].append(
                    {"code": "LEDGER_DRAWDOWN_STOP", "strategy_id": name, "ledger": ledger})
    for name in sorted({*registered, *(t["strategy_id"] for t in trades)}):
        strategies[name], code = _performance(
            [t for t in trades if t["strategy_id"] == name], policy)
        findings += current.get(name) or [{"code": code, "strategy_id": name}]
    if _stopped(latest):
        findings.append({"code": "ACCOUNT_DRAWDOWN_STOP", "strategy_id": None})
    return {
        "schema": RECORD,
        "source": {"kind": "PAPER_ACCOUNT", "commit": commit, "slot": latest["slot_id"]},
        "account": {k: latest["account"][k] for k in
                    ("equity_usd", "closed_position_count", "open_position_count")},
        "decisions": dict(sorted(Counter(r["state"] for r in reports).items())),
        "decision_reasons": dict(sorted(
            Counter(code for r in reports for code in r["reason_codes"]).items())),
        "strategies": strategies,
        "strategy_ledgers": own,
        "findings": findings,
        # A losing strategy needs a person to review its registration.
        "owner_review": sorted({f["strategy_id"] for f in findings if f["code"] in {
            "PAPER_LOSES_AFTER_COSTS", "PAPER_GAINS_BUT_AVERAGE_TRADE_LOSES",
            "LEDGER_DRAWDOWN_STOP"}}),
        "thresholds": {k: policy[k] for k in PAPER_THRESHOLDS},
        "authority": _no_authority(),
    }


def yearly_results(reports: Iterable[Mapping[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """What each candidate returned in every evaluation, oldest first."""

    output: dict[str, list[dict[str, Any]]] = {}
    for report in reports:
        parts = [report, *(part for key in ("families", "ideas", "groups")
                           for part in report.get(key, {}).values())]
        # A portfolio states the years of each setting. Several versions nest them further.
        parts.append({"candidates": {
            name: {"fold_return_pct": years}
            for name, years in report.get("setting_year_return_pct", {}).items()
            if isinstance(years, list)}})
        for name, row in (item for part in parts for item in part.get("candidates", {}).items()):
            years, known = row.get("fold_return_pct"), output.setdefault(name, [])
            # Later reports repeat earlier candidates on the same data for comparison.
            if years and all(years != other["return_pct_by_year"] for other in known):
                known.append({"run_id": report["run"]["run_id"], "plan": report["run"]["plan"],
                              "return_pct_by_year": years})
    return output


def _research_accounts(config: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The fixed accounts of the research traders, or of the league with its later additions."""

    fixed = [
        {**row, "candidate_id": row.get("candidate_id")
         or f"ranking-{row['lookback_days']}d-{row['coins']}"}
        for row in config.get("traders") or config["analysts"]]
    heads = [{**row, "candidate_id": config["head_table"]} for row in config.get("head_traders", ())]
    return [*fixed, *heads, *config.get("late_analysts", ())]


def _check_days(days: Sequence[Mapping[str, Any]], start: int) -> None:
    if any(day["schema"] != TRADER_DAY or day["closesAtMs"] != start + (i + 1) * DAY_MS
           for i, day in enumerate(days)):
        raise FeedbackError("the recorded days have a gap or another format")


def _closed_trades(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [{"net_pnl_usd": t["netPnlUsd"], "fees_usd": t["feesUsd"], "r_multiple": t.get("r"),
             "exit_reason": t["exitReason"]} for row in rows for t in row["closed"]]


def _research_window(
    config: Mapping[str, Any], end_ms: int, more_coins: Iterable[str] = ()
) -> dict[str, Any]:
    return {
        "provider": "pionex_public_futures",
        "symbols": [f"{coin}_USDT_PERP" for coin in dict.fromkeys([*config["coins"], *more_coins])],
        "start_utc": config["start_utc"],
        "end_exclusive_utc": datetime.fromtimestamp(
            end_ms / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "role": "DEVELOPMENT"}


def trader_record(
    days: Sequence[Mapping[str, Any]], *, commit: str, config: Mapping[str, Any],
    policy: Mapping[str, Any], history: Mapping[str, Sequence[Mapping[str, Any]]],
) -> dict[str, Any]:
    """Explain the virtual trades of strategies that did not pass validation.

    `history` holds the yearly results of each candidate, so a reader can see whether they
    continue. These trades qualify nothing and lead to no change request, because a rule
    shaped by them would need other data.
    """

    start, capital = utc_ms(config["start_utc"]), float(config["virtual_equity_usd"])
    _check_days(days, start)
    traders, findings, new_coins = {}, [], set()
    for entry in _research_accounts(config):
        name, candidate = entry["id"], entry["candidate_id"]
        joined = utc_ms(entry["start_utc"]) if "start_utc" in entry else start
        rows = [day["traders"][name] for day in days if day["closesAtMs"] > joined]
        if not rows:
            continue  # An analyst that joins later has no days yet.
        if "start_utc" in entry:  # It trades coins that no fixed list can name.
            new_coins |= {trade["coin"] for row in rows for trade in row["closed"]}
        if any(row["candidateId"] != candidate for row in rows):
            raise FeedbackError("a research trader changed its candidate")
        measured, code = _performance(_closed_trades(rows), policy)
        equity = rows[-1]["equityUsd"]
        whole = entry.get("kind") in ("RANKING", "FUNDING_RANKING", "NEW_LISTING_SHORT")
        if whole and measured["closed_trades"] >= policy["minimum_trades"]:
            # A ranking sells what fell behind and keeps what rises, so its closed positions
            # alone look too bad. The closed positions of the short sale of new coins leave out
            # its hedge. The value of the whole account counts instead.
            code = "PAPER_PROFITABLE_SO_FAR" if equity > capital else "PAPER_LOSES_AFTER_COSTS"
        traders[name] = {
            "candidate_id": candidate, "plan": entry.get("plan"),
            **({"start_utc": entry["start_utc"]} if "start_utc" in entry else {}),
            "equity_usd": equity, **measured,
            "history": list(history.get(candidate, ()))}
        findings.append({"code": f"RESEARCH_{code}", "strategy_id": name})
    control = config.get("control", {}).get("id")
    return {
        "schema": RECORD,
        "source": {"kind": "RESEARCH_LEAGUE" if "analysts" in config else "RESEARCH_TRADERS",
                   "commit": commit, "days": len(days)},
        "traders": traders,
        **({"control": {"id": control, "equity_usd": days[-1]["traders"][control]["equityUsd"]}}
           if control else {}),
        "findings": findings,
        "data_used": [_research_window(config, days[-1]["closesAtMs"], sorted(new_coins))],
        "costs_bps_per_side": config["costs_bps_per_side"],
        "thresholds": {k: policy[k] for k in PAPER_THRESHOLDS},
        "limits": [
            f"With {len(traders)} traders some will lead by luck.",
            "The coins move together, so the trades are not independent.",
            "Every later day counts as used too, because the results are shown as they arrive.",
        ],
        "authority": _no_authority(),
    }


def _days_until_review(
    days: Sequence[Mapping[str, Any]], config: Mapping[str, Any]
) -> list[Mapping[str, Any]]:
    """Every day up to the review that the config fixed. Empty before that time."""

    review = utc_ms(config["review"]["at_utc"])
    days = [day for day in days if day["closesAtMs"] <= review]
    if not days or days[-1]["closesAtMs"] != review:
        return []
    _check_days(days, utc_ms(config["start_utc"]))
    return days


def score_record(
    days: Sequence[Mapping[str, Any]], *, commit: str, config: Mapping[str, Any],
    policy: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Explain the contest of the score models once, at the review that its config fixed.

    None before that time, so nobody reads a conclusion early. Later days change nothing.
    """

    capital, fewest = float(config["virtual_equity_usd"]), config["minimum_closed_trades_to_compare"]
    days = _days_until_review(days, config)
    if not days:
        return None
    last, models = days[-1], score_models.models(config)
    lucky = last["twins"]
    if set(lucky) != {f"{model.model_id}-twin" for model in models}:
        raise FeedbackError("the random twins differ from the models")
    best, value = max(lucky.values()), {
        m.model_id: last["traders"][m.model_id]["equityUsd"] for m in models}
    table, findings = {}, []
    for model in models:
        name = model.model_id
        candidate = "score-" + sha256_json(
            [model.weights, model.minimum, model.period, model.sides, config["exits"]])[:12]
        rows = [day["traders"][name] for day in days]
        if any(row["candidateId"] != candidate for row in rows):
            raise FeedbackError("a score model changed its rules")
        measured, _ = _performance(_closed_trades(rows), policy)
        same = (model.weight_set, model.period, model.sides)
        others = [value[m.model_id] for m in models
                  if m != model and (m.weight_set, m.period, m.sides) == same]
        passed = {
            "ENOUGH_CLOSED_TRADES": measured["closed_trades"] >= fewest,
            "PROFIT_AFTER_COSTS": value[name] > capital,
            "BETTER_THAN_EVERY_RANDOM_TWIN": value[name] > best,
            "PROFIT_WITH_THE_OTHER_MINIMUM_SCORE": all(other > capital for other in others)}
        failed = [check for check, fine in passed.items() if not fine]
        table[name] = {"candidate_id": candidate, "equity_usd": value[name], **measured}
        findings.append({
            "code": "SCORE_MODEL_FAILED_THE_REVIEW" if failed
            else "SCORE_MODEL_IS_WORTH_ONE_FORMAL_TEST",
            "strategy_id": name, "measured": {"failed": failed}})
    control = config["control"]["id"]
    return {
        "schema": RECORD,
        "source": {"kind": "SCORE_MODELS", "commit": commit, "days": len(days)},
        "traders": table,
        "control": {"id": control, "equity_usd": last["traders"][control]["equityUsd"]},
        "random_twins": {
            "count": len(lucky), "best_equity_usd": best,
            "median_equity_usd": statistics.median(lucky.values()),
            "models_above_the_best": sum(row > best for row in value.values())},
        "findings": findings,
        "data_used": [_research_window(config, last["closesAtMs"])],
        "costs_bps_per_side": config["costs_bps_per_side"],
        "thresholds": {"minimum_trades": fewest, "equity_usd_above": max(capital, best)},
        "plan_says_next": config["review"]["rule"],
        "limits": [
            "The models trade the same coins on the same days, so they are not independent.",
            "A model that is worth a test was chosen on these days. The test needs other data.",
        ],
        "authority": _no_authority(),
    }


def _reviewed_ideas(config: Mapping[str, Any]) -> dict[str, list[tuple[str, str, str]]]:
    """Each idea with its accounts, the hash of their rules and the ending of their rivals."""

    if "rules" in config:
        name = "fixed-risk-pullback"
        return {name: [(name, "pullback-" + sha256_json(config["rules"])[:12], "")]}
    fixed = [config["batches"]["slots"], config["batches"]["holding_days"], config["lookback_days"]]
    return {idea: [(f"{idea}-{leverage}x",
                    "risk-" + sha256_json([idea, leverage, *fixed])[:12], f"-{leverage}x")
                   for leverage in config["leverages"]] for idea in config["directions"]}


def review_record(
    days: Sequence[Mapping[str, Any]], *, commit: str, config: Mapping[str, Any],
    policy: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Explain accounts that were started to compare them with random ones, once at their review.

    None before that time. An idea passes only when each of its accounts passes.
    """

    days = _days_until_review(days, config)
    if not days:
        return None
    capital, fewest = float(config["virtual_equity_usd"]), config["minimum_closed_trades_to_compare"]
    last, ideas = days[-1], _reviewed_ideas(config)
    rivals = {ending: {f"random-{number:02d}{ending}"
                       for number in range(1, config["random"]["accounts"] + 1)}
              for accounts in ideas.values() for _, _, ending in accounts}
    if set(last["twins"]) != set().union(*rivals.values()):
        raise FeedbackError("the random accounts differ from the config")
    table, findings = {}, []
    for idea, accounts in ideas.items():
        failed = {}
        for name, candidate, ending in accounts:
            rows = [day["traders"][name] for day in days]
            if any(row["candidateId"] != candidate for row in rows):
                raise FeedbackError("a reviewed account changed its rules")
            measured, _ = _performance(_closed_trades(rows), policy)
            value = rows[-1]["equityUsd"]
            lucky = [last["twins"][rival] for rival in rivals[ending]]
            passed = {
                "ENOUGH_CLOSED_TRADES": measured["closed_trades"] >= fewest,
                "PROFIT_AFTER_COSTS": value > capital,
                "BETTER_THAN_EVERY_RANDOM_ACCOUNT": value > max(lucky)}
            failed[name] = [check for check, fine in passed.items() if not fine]
            table[name] = {
                "candidate_id": candidate, "equity_usd": value, **measured,
                "random_accounts": {"count": len(lucky), "best_equity_usd": max(lucky),
                                    "median_equity_usd": statistics.median(lucky),
                                    "beaten": sum(value > other for other in lucky)}}
        findings.append({
            "code": "RESEARCH_IDEA_FAILED_THE_REVIEW" if any(failed.values())
            else "RESEARCH_IDEA_IS_WORTH_ONE_FORMAL_TEST",
            "strategy_id": idea, "measured": {"failed": failed}})
    return {
        "schema": RECORD,
        "source": {"kind": REVIEWED[config["schema"]], "commit": commit, "days": len(days)},
        "traders": table,
        "findings": findings,
        "data_used": [_research_window(config, last["closesAtMs"])],
        "costs_bps_per_side": config["costs_bps_per_side"],
        "thresholds": {"minimum_trades": fewest, "equity_usd_above": capital},
        "plan_says_next": config["review"]["rule"],
        "limits": [
            "The coins move together, so the accounts are not independent.",
            "An idea that is worth a test was chosen on these days. The test needs other data.",
        ],
        "authority": _no_authority(),
    }


def label(record: Mapping[str, Any]) -> str:
    """Two records of one run can share a family and differ in their holding period."""

    return record.get("idea") or record.get("group") or record["family"]


def same_findings(left: Mapping[str, Any], right: Mapping[str, Any]) -> bool:
    return left["findings"] == right["findings"]


def summarize(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """What the next piece of research has to know, from every record so far."""

    evaluations = [r for r in records if r["source"]["kind"] == "EVALUATION"]
    paper = [r for r in records if r["source"]["kind"] == "PAPER_ACCOUNT"]
    traders, league, scores = (
        [r for r in records if r["source"]["kind"] == kind][-1:]
        for kind in ("RESEARCH_TRADERS", "RESEARCH_LEAGUE", "SCORE_MODELS"))
    reviewed = [r for r in records if r["source"]["kind"] in REVIEWED.values()]
    tested = {t["request_id"] for r in evaluations for t in r["tested_requests"]}
    evidence = [e for r in evaluations for e in r.get("request_evidence", ())]
    # A median of exactly zero every year means that half of the versions never trade.
    idle = {e["request_id"] for e in evidence if not any(e["median_return_pct_by_year"])}
    trials: dict[str, set[str]] = {}
    for record in evaluations:
        trials.setdefault(record["data_used"][0]["provider"], set()).update(record["trials"])
    seen: dict[str, set[str]] = {}
    for record in evaluations:
        for finding in record["findings"]:
            seen.setdefault(finding["code"], set()).add(
                f"{record['source']['run_id']}:{label(record)}")
    used = {sha256_json({k: v for k, v in row.items() if k != "role"}): row
            for r in [*evaluations, *traders, *league, *scores, *reviewed]
            for row in r["data_used"]
            if row["role"] == "DEVELOPMENT"}
    return {
        "outcomes": {f"{r['source']['run_id']}:{label(r)}": r["outcome"] for r in evaluations},
        "closed_combinations": [c for r in evaluations for c in r["closed_combinations"]],
        "open_requests": [q for r in evaluations for q in r["change_requests"]
                          if q["request_id"] not in tested | idle],
        "withdrawn_requests": [
            {"request_id": name, "reason": "HALF_OF_THE_VERSIONS_NEVER_TRADE_IN_THAT_STATE"}
            for name in sorted(idle - tested)],
        "request_evidence": evidence,
        "tested_requests": [t for r in evaluations for t in r["tested_requests"]],
        "development_data": list(used.values()),
        # The same rule on another market is another trial.
        "trials_spent": {provider: len(names) for provider, names in sorted(trials.items())},
        "repeated_findings": {code: len(where) for code, where in sorted(seen.items())
                              if len(where) > 1},
        "paper": paper[-1] if paper else None,
        "research_traders": traders[0] if traders else None,
        "research_league": league[0] if league else None,
        "score_models": scores[0] if scores else None,
        "reviewed_research_accounts": reviewed,
    }


def proposals(
    records: Sequence[Mapping[str, Any]], settings: Mapping[str, Any], runs_url: str
) -> list[dict[str, Any]]:
    """Name the closest idea in the generator's fixed list for each open request."""

    runs = {r["source"]["report_sha256"]: r["source"]["run_id"]
            for r in records if r["source"]["kind"] == "EVALUATION"}
    output = []
    for request in summarize(records)["open_requests"]:
        parent = request["parent"]
        idea = settings.get(request["change"]["rule"], {}).get(parent["family"])
        if idea is None:
            continue
        output.append({
            "schema": settings["schema"],
            "proposal_id": request["request_id"],
            "evidence": {"report_sha256": parent["report_sha256"],
                         "run_url": runs_url + runs[parent["report_sha256"]],
                         "partition": request["partition"]},
            "parent_candidate_ids": parent["candidate_ids"],
            "failure_reasons": request["because"],
            "hypothesis": {**idea, "horizon": parent["horizon"]},
            "meaning": settings["meaning"],
        })
    return output


def _no_authority() -> dict[str, bool]:
    return dict.fromkeys((
        "strategy_registration", "promotion", "threshold_change", "holdout_access",
        "paper_submission", "real_money_order", "live_trading"), False)
