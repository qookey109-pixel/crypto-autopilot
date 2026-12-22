"""Offline evaluation of picking a strategy type by market state.

The choice itself is the strategy under test. It learns from past years only,
trades the next year with the existing engine, and must beat cash, the best
single candidate and the same method on time-shifted state labels. The
validation year stays closed unless the earlier test years pass.
"""

from __future__ import annotations

import random
import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.risk import RiskConfig
from crypto_autopilot.strategy_edge_validation import (
    StrategyEdgeInput,
    TrialRegistryEvidence,
    policy_from_dict,
    validate_strategy_edge,
)
from crypto_autopilot.strategy_research_loop import StrategyCandidate
from crypto_autopilot.technical import build_technical_series

STATES = ("UP", "DOWN", "RANGE")
SELECTOR_ID = "market-state-selection-v0-1"
BARS = shared.INTERVAL_BARS["4h"]
BAR_MS = BARS * shared.STEP_MS

Choice = dict[str, str | None]


@dataclass(frozen=True, slots=True)
class TradeTable:
    """Trades of every candidate: (symbol, year, 4H bar of the signal, return)."""

    trades: dict[str, tuple[tuple[int, int, int, float], ...]]
    details: dict[str, dict[str, Any]] = field(default_factory=dict)


def market_states(series: shared.SymbolSeries, rule: Mapping[str, Any]) -> tuple[str | None, ...]:
    """The confirmed state after each closed 4H bar. None means stay in cash."""

    snapshots = build_technical_series(shared.aggregate(series.candles, BARS), "4H")
    floor, needed = float(rule["ema20_slope_atr_floor"]), int(rule["confirmation_bars"])
    states: list[str | None] = []
    current = candidate = None
    count = 0
    for s in snapshots:
        if s.ema200 is None or s.ema50 is None or s.ema20 is None or s.ema20_slope_atr is None:
            states.append(None)
            continue
        if s.ema20 > s.ema50 > s.ema200 and s.ema20_slope_atr >= floor:
            raw = "UP"
        elif s.ema20 < s.ema50 < s.ema200 and s.ema20_slope_atr <= -floor:
            raw = "DOWN"
        else:
            raw = "RANGE"
        count = count + 1 if raw == candidate else 1
        candidate = raw
        if count >= needed:
            current = raw
        states.append(current)
    return tuple(states)


def _state_bar(series: shared.SymbolSeries, signal_time_ms: int) -> int:
    """The last 4H bar that has closed when the signal bar closes."""

    elapsed = signal_time_ms + shared.STEP_MS - series.candles[0].time_ms
    return elapsed // BAR_MS - 1


def build_table(
    *,
    series: Sequence[shared.SymbolSeries],
    trials: Sequence[StrategyCandidate],
    folds: Sequence[int],
    rules: Mapping[str, Any],
    cost: Mapping[str, float],
    risk: RiskConfig,
) -> tuple[TradeTable, shared.DailyReturns]:
    """Run every candidate once on the UPDATE years."""

    trades, daily, details = {}, {}, {}
    for candidate in trials:
        rows, windows = [], {item.symbol: [] for item in series}
        for number, item in enumerate(series):
            plans = price.build_plans(item, candidate, rules)
            values: list[float] = []
            for year, (start, end) in enumerate(zip(folds, folds[1:])):
                window = shared.run_window(
                    item,
                    plans,
                    start_ms=start,
                    end_ms=end,
                    cost=cost,
                    maximum_holding_minutes=price.holding_minutes(candidate, rules),
                    risk=risk,
                )
                windows[item.symbol].append(window)
                values.extend(window.daily_returns)
                equity = 10_000.0
                for trade in window.trades:
                    bar = _state_bar(item, trade.signal_time_ms)
                    rows.append((number, year, bar, trade.net_pnl_usd / equity))
                    equity += trade.net_pnl_usd
            daily[candidate.candidate_id, item.symbol] = tuple(values)
        trades[candidate.candidate_id] = tuple(rows)
        details[candidate.candidate_id] = shared.trade_details(windows)
    return TradeTable(trades, details), daily


def _sums(
    table: TradeTable, labels: Sequence[Sequence[str | None]], years: int
) -> dict[str, dict[str | None, list[list[float]]]]:
    """Return and trade count per candidate, state and year."""

    output = {}
    for candidate_id, rows in table.trades.items():
        cells = {state: [[0.0, 0] for _ in range(years)] for state in (*STATES, None)}
        for symbol, year, bar, value in rows:
            cell = cells[labels[symbol][bar] if bar >= 0 else None][year]
            cell[0] += value
            cell[1] += 1
        output[candidate_id] = cells
    return output


def _best(
    totals: Mapping[str, Sequence[Sequence[float]]], years: int, minimum_trades: int
) -> str | None:
    """The highest learning return among candidates that qualify in every year."""

    qualified = [
        (sum(cell[0] for cell in cells[:years]), candidate_id)
        for candidate_id, cells in totals.items()
        if all(cell[1] >= minimum_trades and cell[0] > 0 for cell in cells[:years])
    ]
    return min(qualified, key=lambda row: (-row[0], row[1]))[1] if qualified else None


def choose(sums: Mapping[str, Any], years: int, minimum_trades: int) -> Choice:
    """Pick one candidate per state from the first years only, or cash."""

    return {
        state: _best({i: cells[state] for i, cells in sums.items()}, years, minimum_trades)
        for state in STATES
    }


def choose_single(sums: Mapping[str, Any], years: int, minimum_trades: int) -> str | None:
    """The comparison: one candidate for every state, from the same data."""

    merged = {
        i: [
            [sum(cells[k][year][n] for k in cells) for n in (0, 1)]
            for year in range(len(cells[None]))
        ]
        for i, cells in sums.items()
    }
    return _best(merged, years, minimum_trades)


def walk_forward_score(sums: Mapping[str, Any], test_years: Sequence[int], minimum: int) -> float:
    """Table return of the learned choices on each following year."""

    total = 0.0
    for year in test_years:
        for state, candidate_id in choose(sums, year, minimum).items():
            if candidate_id is not None:
                total += sums[candidate_id][state][year][0]
    return total


def shift_percentile(
    table: TradeTable,
    labels: Sequence[Sequence[str | None]],
    *,
    years: int,
    test_years: Sequence[int],
    minimum_trades: int,
    shifts: int,
) -> float:
    """Percentage of time-shifted labels that the real labels beat."""

    first = max(next(i for i, s in enumerate(row) if s is not None) for row in labels)
    size = len(labels[0]) - first
    margin = 30 * shared.DAY_MS // BAR_MS
    observed = walk_forward_score(_sums(table, labels, years), test_years, minimum_trades)
    choices = range(margin, size - margin)
    offsets = random.Random(20261222).sample(choices, min(shifts, len(choices)))
    beaten = 0
    for offset in offsets:
        # Every symbol moves together, so shared market moves stay shared.
        moved = []
        for row in labels:
            tail = row[first:]
            moved.append((*row[:first], *tail[offset:], *tail[:offset]))
        score = walk_forward_score(_sums(table, moved, years), test_years, minimum_trades)
        beaten += observed > score
    return beaten / len(offsets) * 100


def run_choice(
    series: shared.SymbolSeries,
    states: Sequence[str | None],
    choice: Choice,
    trials: Mapping[str, StrategyCandidate],
    *,
    start_ms: int,
    end_ms: int,
    cost: Mapping[str, float],
    rules: Mapping[str, Any],
    risk: RiskConfig,
) -> shared.WindowResult:
    """Trade one symbol with the existing engine, one position at a time.

    The engine takes one holding limit per run, so each chosen candidate has its
    own run. An entry that meets another candidate's open position is dropped.
    """

    plans = {}
    for candidate_id in sorted({c for c in choice.values() if c is not None}):
        wanted = {state for state, chosen in choice.items() if chosen == candidate_id}
        kept = []
        for plan in price.build_plans(series, trials[candidate_id], rules):
            bar = _state_bar(series, plan.signal_time_ms)
            if bar >= 0 and states[bar] in wanted:
                kept.append(plan)
        plans[candidate_id] = kept

    def run(candidate_id: str) -> shared.WindowResult:
        return shared.run_window(
            series,
            plans[candidate_id],
            start_ms=start_ms,
            end_ms=end_ms,
            cost=cost,
            maximum_holding_minutes=price.holding_minutes(trials[candidate_id], rules),
            risk=risk,
        )

    runs = {candidate_id: run(candidate_id) for candidate_id in plans}
    dropped = 0
    while (conflict := _first_conflict(runs, risk.max_new_trades_per_day)) is not None:
        candidate_id, plan_id = conflict
        plans[candidate_id] = [p for p in plans[candidate_id] if p.plan_id != plan_id]
        runs[candidate_id] = run(candidate_id)
        dropped += 1
    days = (end_ms - start_ms) // shared.DAY_MS
    returns, exposure = [1.0] * days, [0.0] * days
    for result in runs.values():
        for day in range(days):
            returns[day] *= 1 + result.daily_returns[day]
            exposure[day] += result.daily_exposure[day]
    total = 1.0
    for value in returns:
        total *= value
    rejected = sum((Counter(dict(r.rejected_plans)) for r in runs.values()), Counter())
    if dropped:
        rejected["other_candidate_open"] = dropped
    return shared.WindowResult(
        return_pct=(total - 1) * 100,
        trade_count=sum(r.trade_count for r in runs.values()),
        rejected_plans=tuple(sorted(rejected.items())),
        daily_returns=tuple(value - 1 for value in returns),
        daily_exposure=tuple(exposure),
    )


def _first_conflict(
    runs: Mapping[str, shared.WindowResult], daily_limit: int
) -> tuple[str, str] | None:
    trades = sorted(
        ((t, candidate_id) for candidate_id, run in runs.items() for t in run.trades),
        key=lambda row: (row[0].entry_time_ms, row[1]),
    )
    closes, by_day = -1, Counter()
    for trade, candidate_id in trades:
        day = trade.entry_time_ms // shared.DAY_MS
        by_day[day] += 1
        # The exit happens inside the bar that starts at exit_time_ms.
        if trade.entry_time_ms <= closes or by_day[day] > daily_limit:
            return candidate_id, trade.plan_id
        closes = trade.exit_time_ms
    return None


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
    rules, parts = proposal["rules"], proposal["partitions"]
    base = proposal["costs_bps_per_side"]["base"]
    risk = shared.risk_from_config(strategy_config)
    trials = price.load_trials(proposal, registry_config)
    by_id = {c.candidate_id: c for c in trials}
    folds = [shared.utc_ms(v) for v in parts["update_fold_boundaries_utc"]]
    years = len(folds) - 1
    minimum = int(proposal["selection_rule"]["minimum_trades_per_state_and_learning_year"])
    # Later candles are cut off before anything is learned.
    update = [shared._until(item, folds[-1]) for item in series]
    labels = [market_states(item, proposal["market_state"]) for item in update]
    table, daily = build_table(
        series=update, trials=trials, folds=folds, rules=rules, cost=base, risk=risk
    )
    sums = _sums(table, labels, years)
    test_years = range(1, years)

    steps, chosen_daily = [], {item.symbol: [] for item in update}
    for year in test_years:
        choice = choose(sums, year, minimum)
        single = choose_single(sums, year, minimum)
        rows = {"selector": [], "single": []}
        for item, states in zip(update, labels):
            window = {"start_ms": folds[year], "end_ms": folds[year + 1], "cost": base}
            result = run_choice(item, states, choice, by_id, rules=rules, risk=risk, **window)
            chosen_daily[item.symbol].extend(result.daily_returns)
            rows["selector"].append(result)
            if single is not None:
                rows["single"].append(
                    shared.run_window(
                        item,
                        price.build_plans(item, by_id[single], rules),
                        maximum_holding_minutes=price.holding_minutes(by_id[single], rules),
                        risk=risk,
                        **window,
                    )
                )
        steps.append(
            {
                "learning_years": year,
                "choice": choice,
                "return_pct": statistics.fmean(r.return_pct for r in rows["selector"]),
                "trades": sum(r.trade_count for r in rows["selector"]),
                "best_single_candidate_id": single,
                "best_single_return_pct": statistics.fmean(r.return_pct for r in rows["single"])
                if rows["single"]
                else 0.0,
            }
        )
    test = proposal["acceptance"]["state_label_shift_test"]
    percentile = shift_percentile(
        table,
        labels,
        years=years,
        test_years=test_years,
        minimum_trades=minimum,
        shifts=int(test["shifts"]),
    )
    total = sum(step["return_pct"] for step in steps)
    gates = {
        "beats_cash": total > 0,
        "beats_best_single_candidate": total > sum(s["best_single_return_pct"] for s in steps),
        "beats_shifted_labels": percentile >= float(test["minimum_percentile"]),
    }
    report: dict[str, Any] = {
        "schema": "qookey-market-state-selection-report-v0.1",
        "provider": proposal["data"]["provider"],
        "trial_count": len(trials),
        "state_share": {
            item.symbol: {
                str(state): count / len(states) for state, count in Counter(states).items()
            }
            for item, states in zip(update, labels)
        },
        "candidates": {
            c.candidate_id: {
                "family": c.family,
                "horizon": c.horizon,
                "parameters": dict(c.parameters),
                "by_market_state": {
                    state: {
                        "return_pct": [cell[0] / len(update) * 100 for cell in cells],
                        "trades": [cell[1] for cell in cells],
                    }
                    for state, cells in sums[c.candidate_id].items()
                    if state is not None
                },
                **table.details[c.candidate_id],
            }
            for c in trials
        },
        "walk_forward": steps,
        "shift_percentile": percentile,
        "gates": gates,
        "validation_opened": False,
        "validation": None,
        "outcome": "REJECT",
        "authority": {name: False for name in proposal["authority"]},
    }
    if not all(gates.values()):
        return report
    report["validation_opened"] = True
    report["validation_choice"] = choose(sums, years, minimum)
    report["validation"] = _validate(
        series=series,
        choice=report["validation_choice"],
        by_id=by_id,
        chosen_daily=chosen_daily,
        daily=daily,
        test_days=(folds[-1] - folds[1]) // shared.DAY_MS,
        proposal=proposal,
        edge_policy=edge_policy,
        risk=risk,
    )
    if all(check["passed"] for check in report["validation"].values()):
        report["outcome"] = proposal["acceptance"]["best_possible_outcome"]
    return report


def _validate(
    *,
    series: Sequence[shared.SymbolSeries],
    choice: Choice,
    by_id: Mapping[str, StrategyCandidate],
    chosen_daily: Mapping[str, Sequence[float]],
    daily: shared.DailyReturns,
    test_days: int,
    proposal: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    risk: RiskConfig,
) -> dict[str, Any]:
    parts, costs = proposal["partitions"], proposal["costs_bps_per_side"]
    start = shared.utc_ms(parts["validation_start_utc"])
    end = shared.utc_ms(parts["validation_end_exclusive_utc"])
    # The selector is one more trial next to every candidate it could pick.
    ids = (*by_id, SELECTOR_ID)
    registry = TrialRegistryEvidence(True, ids, sha256_json(list(ids)))
    policy = policy_from_dict(dict(edge_policy))
    checks = {}
    for item in series:
        states = market_states(item, proposal["market_state"])
        normal, stress = (
            run_choice(
                item,
                states,
                choice,
                by_id,
                start_ms=start,
                end_ms=end,
                cost=costs[name],
                rules=proposal["rules"],
                risk=risk,
            )
            for name in ("base", "stress")
        )
        columns = [daily[i, item.symbol][-test_days:] for i in by_id]
        matrix = tuple(zip(*columns, chosen_daily[item.symbol], strict=True))
        edge = validate_strategy_edge(
            StrategyEdgeInput(
                provider=proposal["data"]["provider"],
                selected_candidate_id=SELECTOR_ID,
                candidate_ids=ids,
                update_returns_matrix=matrix,
                update_benchmark_returns=(0.0,) * len(matrix),
                validation_returns=normal.daily_returns,
                validation_benchmark_returns=(0.0,) * len(normal.daily_returns),
                validation_market_returns=shared._market_returns(item, start, end),
                validation_positions=normal.daily_exposure,
                periods_per_year=proposal["decision"]["periods_per_year"],
                trial_registry=registry,
                partition_integrity_passed=shared.utc_ms(parts["update_end_exclusive_utc"])
                <= start,
                evaluation_integrity_sha256=sha256_json(dict(parts)),
            ),
            policy,
        )
        checks[item.symbol] = {
            "edge": edge,
            "base_return_pct": normal.return_pct,
            "stress_return_pct": stress.return_pct,
            "trades": normal.trade_count,
            "daily_drawdown_pct": shared._drawdown_pct(normal.daily_returns),
            "passed": edge["verdict"] == "PASS" and stress.return_pct > 0,
        }
    return checks
