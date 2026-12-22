"""Offline evaluation of the registered breakout and mean-reversion candidates.

It shares windows, costs, selection and validation with the trend-family
evaluation. Every price-only candidate tried so far stays in the trial registry,
so testing more families makes the overfitting checks harder to pass.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from crypto_autopilot.backtest import LongTradePlan
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.strategy_research_loop import StrategyCandidate, build_candidate_registry
from crypto_autopilot.technical import (
    _rolling_population_stddev,
    _rolling_sma,
    _true_ranges,
    _wilder,
)


def load_trials(
    proposal: Mapping[str, Any], registry_config: Mapping[str, Any]
) -> tuple[StrategyCandidate, ...]:
    registry = build_candidate_registry(registry_config)
    expected = proposal["trial_registry"]
    if registry.registry_sha256 != expected["registry_sha256"]:
        raise shared.TrendEvaluationError("candidate registry changed after the proposal")
    counts = expected["candidate_count_by_family"]
    trials = tuple(c for c in registry.candidates if c.family in counts)
    if {f: sum(c.family == f for c in trials) for f in counts} != counts:
        raise shared.TrendEvaluationError("candidate count changed after the proposal")
    return trials


def holding_minutes(candidate: StrategyCandidate, rules: Mapping[str, Any]) -> int:
    if candidate.family != "mean_reversion":
        return shared.holding_minutes(candidate, rules)
    bars = shared.INTERVAL_BARS[rules["horizon_intervals"][candidate.horizon]]
    return int(dict(candidate.parameters)["exit_window"]) * bars * 15


def build_plans(
    series: shared.SymbolSeries, candidate: StrategyCandidate, rules: Mapping[str, Any]
) -> tuple[LongTradePlan, ...]:
    """Turn one candidate into plans that use closed bars only."""

    if candidate.family == "trend_following":
        return shared.build_plans(series, candidate, rules)
    bars = shared.INTERVAL_BARS[rules["horizon_intervals"][candidate.horizon]]
    candles = shared.aggregate(series.candles, bars)
    closes = tuple(c.close for c in candles)
    atr = _wilder(_true_ranges(candles), 14)
    parameters = dict(candidate.parameters)
    # Each signal is (bar index, stop distance in ATR, target price).
    if candidate.family == "breakout":
        signals = _breakouts(candles, atr, parameters, rules)
    elif candidate.family == "mean_reversion":
        signals = _reversions(closes, atr, parameters, rules)
    else:
        raise shared.TrendEvaluationError(f"no rules for family {candidate.family}")
    plans = []
    for i, stop_multiple, target in signals:
        stop = closes[i] - stop_multiple * atr[i]
        if stop <= 0 or target <= stop:
            continue
        plans.append(
            LongTradePlan(
                plan_id=f"{candidate.candidate_id}:{series.symbol}:{candles[i].time_ms}",
                symbol=series.symbol,
                signal_time_ms=candles[i].time_ms + (bars - 1) * shared.STEP_MS,
                stop_price=stop,
                target_price=target,
            )
        )
    return tuple(plans)


def _breakouts(candles, atr, parameters, rules):
    """The first close above the highest high of the previous window."""

    window = int(parameters["donchian_window"])
    stop = float(parameters["atr_stop"])
    base = int(rules["volume_z_bars"])
    volumes = tuple(c.volume for c in candles)
    mean, deviation = _rolling_sma(volumes, base), _rolling_population_stddev(volumes, base)
    highs = [None] * len(candles)
    for i in range(window, len(candles)):
        highs[i] = max(c.high for c in candles[i - window : i])
    for i in range(max(window, base) + 1, len(candles)):
        if highs[i - 1] is None or not atr[i]:
            continue
        if candles[i].close <= highs[i] or candles[i - 1].close > highs[i - 1]:
            continue
        # The signal bar is compared with the bars before it.
        if not deviation[i - 1]:
            continue
        if (volumes[i] - mean[i - 1]) / deviation[i - 1] < parameters["minimum_volume_z"]:
            continue
        reward = stop * float(rules["breakout_target_r_multiple"])
        yield i, stop, candles[i].close + reward * atr[i]


def _reversions(closes, atr, parameters, rules):
    """The first close at least z_entry deviations below its average."""

    window = int(parameters["lookback"])
    limit = -float(parameters["z_entry"])
    mean, deviation = _rolling_sma(closes, window), _rolling_population_stddev(closes, window)
    z = [(c - m) / d if m is not None and d else None for c, m, d in zip(closes, mean, deviation)]
    for i in range(1, len(closes)):
        if z[i] is None or z[i - 1] is None or not atr[i]:
            continue
        if z[i] <= limit < z[i - 1]:
            yield i, float(rules["stop_atr14_multiple"]), mean[i]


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
    risk = shared.risk_from_config(strategy_config)
    trials = load_trials(proposal, registry_config)
    summaries, daily = shared.summarize_update(
        series=series,
        candidates=trials,
        proposal=proposal,
        risk=risk,
        plan_builder=build_plans,
        holding=holding_minutes,
    )
    families = {}
    for family in proposal["families"]:
        members = [c for c in trials if c.family == family]
        rows = {c.candidate_id: summaries[c.candidate_id] for c in members}
        selection = shared.select_candidate(members, rows, selection_policy)
        selected = selection["selected_candidate_id"]
        checks = None
        if selected is not None:
            checks = shared.validate_selected(
                series=series,
                selected=next(c for c in members if c.candidate_id == selected),
                trials=trials,
                daily=daily,
                proposal=proposal,
                edge_policy=edge_policy,
                risk=risk,
                plan_builder=build_plans,
                holding=holding_minutes,
            )
        passed = checks is not None and all(c["passed"] for c in checks.values())
        families[family] = {
            "candidates": rows,
            "selection": selection,
            "validation_opened": checks is not None,
            "validation": checks,
            "outcome": proposal["decision"]["best_possible_outcome"] if passed else "REJECT",
        }
    return {
        "schema": "qookey-price-family-historical-evaluation-report-v0.2",
        "provider": proposal["data"]["provider"],
        "trial_count": len(trials),
        "families": families,
        "authority": {name: False for name in proposal["authority"]},
    }
