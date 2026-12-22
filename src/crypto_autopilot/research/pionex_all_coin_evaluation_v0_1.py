"""Offline evaluation of the registered strategies on every eligible Pionex coin.

The caller supplies closed 4H candles and published funding. This module reads
no provider, storage or account. Each coin trades in its own equal-sized account
and the strategy is judged on the average of all of them. Delisted coins come
from another provider, so they form a separate check and never enter the Pionex
result.
"""

from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any

from crypto_autopilot.backtest import FundingPoint, LongTradePlan
from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.models import Candle
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import strategy_edge_validation_v0_2 as edge_v0_2
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.risk import RiskConfig
from crypto_autopilot.strategy_edge_validation import (
    StrategyEdgeInput,
    TrialRegistryEvidence,
    policy_from_dict,
    validate_strategy_edge,
)
from crypto_autopilot.strategy_research_loop import StrategyCandidate

STEP_MS = 4 * 60 * 60_000
DAY_MS = shared.DAY_MS
DAY_BARS = DAY_MS // STEP_MS


class AllCoinEvaluationError(ValueError):
    pass


def month_start(time_ms: int) -> int:
    moment = datetime.fromtimestamp(time_ms / 1000, tz=timezone.utc)
    return int(datetime(moment.year, moment.month, 1, tzinfo=timezone.utc).timestamp() * 1000)


def _next_month(time_ms: int) -> int:
    return month_start(month_start(time_ms) + 32 * DAY_MS)


def contiguous_series(
    symbol: str, candles: Sequence[Candle], funding: Sequence[FundingPoint]
) -> tuple[shared.SymbolSeries, ...]:
    """Split at every gap and keep whole UTC days. Missing candles are never filled."""

    runs: list[list[Candle]] = []
    for candle in candles:
        if not runs or candle.time_ms != runs[-1][-1].time_ms + STEP_MS:
            runs.append([])
        runs[-1].append(candle)
    output = []
    for run in runs:
        skip = next((i for i, c in enumerate(run) if c.time_ms % DAY_MS == 0), len(run))
        size = (len(run) - skip) // DAY_BARS * DAY_BARS
        if not size:
            continue
        kept = tuple(run[skip : skip + size])
        end = kept[-1].time_ms + STEP_MS
        points = tuple(p for p in funding if kept[0].time_ms <= p.time_ms < end)
        output.append(shared.SymbolSeries(symbol, kept, points, STEP_MS))
    return tuple(output)


def eligible_months(series: shared.SymbolSeries, rules: Mapping[str, Any]) -> frozenset[int]:
    """Months in which a coin may open positions, decided from earlier days only."""

    first = series.candles[0].time_ms
    volumes = [
        sum(c.close * c.volume for c in series.candles[i : i + DAY_BARS])
        for i in range(0, len(series.candles), DAY_BARS)
    ]
    window = int(rules["volume_median_days"])
    end = first + len(volumes) * DAY_MS
    found = set()
    month = _next_month(first)
    while month < end:
        days = (month - first) // DAY_MS
        if days >= max(window, int(rules["minimum_history_days"])):
            volume = statistics.median(volumes[days - window : days])
            if volume >= float(rules["minimum_median_daily_volume_usd"]):
                found.add(month)
        month = _next_month(month)
    return frozenset(found)


@dataclass(frozen=True, slots=True)
class Coin:
    series: shared.SymbolSeries
    months: frozenset[int]


def eligible_coins(
    series: Sequence[shared.SymbolSeries], rules: Mapping[str, Any]
) -> tuple[Coin, ...]:
    coins = (Coin(item, eligible_months(item, rules)) for item in series)
    return tuple(coin for coin in coins if coin.months)


@dataclass(frozen=True, slots=True)
class CoinWindow:
    """One coin's own account inside one test window."""

    symbol: str
    first_day: int
    eligible: tuple[bool, ...]
    market_returns: tuple[float, ...]
    result: shared.WindowResult


@dataclass(frozen=True, slots=True)
class Panel:
    daily_returns: tuple[float, ...]
    daily_exposure: tuple[float, ...]
    market_returns: tuple[float, ...]
    coins_per_day: tuple[int, ...]

    @property
    def return_pct(self) -> float:
        return _compound_pct(self.daily_returns)


def _compound_pct(returns: Sequence[float]) -> float:
    equity = 1.0
    for value in returns:
        equity *= 1 + value
    return (equity - 1) * 100


def coin_windows(
    coins: Sequence[Coin],
    plans: Sequence[Sequence[LongTradePlan]],
    *,
    start_ms: int,
    end_ms: int,
    cost: Mapping[str, float],
    maximum_holding_minutes: int,
    risk: RiskConfig,
    run_window: Callable[..., shared.WindowResult] = shared.run_window,
) -> tuple[CoinWindow, ...]:
    output = []
    for coin, coin_plans in zip(coins, plans, strict=True):
        months = sorted(m for m in coin.months if start_ms <= m < end_ms)
        if not months:
            continue
        candles = coin.series.candles
        begin = months[0]
        finish = min(end_ms, candles[-1].time_ms + STEP_MS)
        result = run_window(
            coin.series,
            # Entry is the open of the candle after the signal.
            [p for p in coin_plans if month_start(p.signal_time_ms + STEP_MS) in coin.months],
            start_ms=begin,
            end_ms=finish,
            cost=cost,
            maximum_holding_minutes=maximum_holding_minutes,
            risk=risk,
        )
        days = range(begin, finish, DAY_MS)
        output.append(
            CoinWindow(
                symbol=coin.series.symbol,
                first_day=(begin - start_ms) // DAY_MS,
                eligible=tuple(month_start(day) in coin.months for day in days),
                market_returns=shared._market_returns(coin.series, begin, finish),
                result=result,
            )
        )
    return tuple(output)


def combine(
    windows: Sequence[CoinWindow], days: int, *, without: frozenset[str] = frozenset()
) -> Panel:
    """Average the accounts each day.

    A coin counts on a day when it is eligible or still holds a position.
    """

    returns, exposure, market = [0.0] * days, [0.0] * days, [0.0] * days
    counts, eligible = [0] * days, [0] * days
    for window in windows:
        if window.symbol in without:
            continue
        for i, allowed in enumerate(window.eligible):
            held = window.result.daily_exposure[i]
            day = window.first_day + i
            if allowed or held != 0:  # A short position counts as negative exposure.
                returns[day] += window.result.daily_returns[i]
                exposure[day] += held
                counts[day] += 1
            if allowed:
                market[day] += window.market_returns[i]
                eligible[day] += 1
    return Panel(
        tuple(r / n if n else 0.0 for r, n in zip(returns, counts)),
        tuple(e / n if n else 0.0 for e, n in zip(exposure, counts)),
        tuple(m / n if n else 0.0 for m, n in zip(market, eligible)),
        tuple(eligible),
    )


def panel_candidates(
    proposal: Mapping[str, Any], registry_config: Mapping[str, Any]
) -> tuple[StrategyCandidate, ...]:
    """Repeat the registered 4H candidates on 4H bars and again on daily bars."""

    registered = price.load_trials(proposal, registry_config)
    swing = [c for c in registered if c.horizon == "SWING"]
    daily = [
        replace(c, candidate_id=f"{c.candidate_id}-1d", horizon="POSITION") for c in swing
    ]
    candidates = (*swing, *daily)
    if len(candidates) != proposal["candidate_count"]:
        raise AllCoinEvaluationError("candidate count differs from the plan")
    return candidates


@dataclass(frozen=True, slots=True)
class Strategies:
    """Every trial of one plan and how to trade it.

    A later plan lists the trials of earlier plans as well, so the overfitting
    checks count them. Only the families in `selectable` can produce a leader.
    `run_window` may be replaced by one that also knows other kinds of positions.
    """

    trials: tuple[StrategyCandidate, ...]
    selectable: frozenset[str]
    build_plans: shared.PlanBuilder = price.build_plans
    holding_minutes: shared.HoldingRule = price.holding_minutes
    run_window: Callable[..., shared.WindowResult] = shared.run_window


def registered_strategies(
    proposal: Mapping[str, Any], registry_config: Mapping[str, Any]
) -> Strategies:
    trials = panel_candidates(proposal, registry_config)
    return Strategies(trials, frozenset(c.family for c in trials))


def _coin_results(windows: Sequence[Sequence[CoinWindow]]) -> dict[str, dict[str, float]]:
    rows: dict[str, dict[str, float]] = {}
    for window in (w for fold in windows for w in fold):
        row = rows.setdefault(window.symbol, {"trades": 0, "net_result_usd": 0.0})
        row["trades"] += window.result.trade_count
        row["net_result_usd"] += sum(t.net_pnl_usd for t in window.result.trades)
    return rows


def _breadth(coins: Mapping[str, Mapping[str, float]], minimum_trades: int) -> dict[str, Any]:
    judged = [c for c in coins.values() if c["trades"] >= minimum_trades]
    winners = sum(c["net_result_usd"] > 0 for c in judged)
    return {
        "coins_judged": len(judged),
        "coins_with_profit": winners,
        "share": winners / len(judged) if judged else 0.0,
    }


class _Runner:
    """Run one candidate on one set of coins with the frozen rules."""

    def __init__(
        self,
        coins: Sequence[Coin],
        proposal: Mapping[str, Any],
        risk: RiskConfig,
        strategies: Strategies,
    ):
        self.coins = tuple(coins)
        self.proposal = proposal
        self.risk = risk
        self.strategies = strategies

    def plans(self, candidate: StrategyCandidate) -> list[tuple[LongTradePlan, ...]]:
        rules = self.proposal["rules"]
        build = self.strategies.build_plans
        return [build(coin.series, candidate, rules) for coin in self.coins]

    def windows(
        self,
        candidate: StrategyCandidate,
        plans: Sequence[Sequence[LongTradePlan]],
        start_ms: int,
        end_ms: int,
        cost: str = "base",
    ) -> tuple[CoinWindow, ...]:
        return coin_windows(
            self.coins,
            plans,
            start_ms=start_ms,
            end_ms=end_ms,
            cost=self.proposal["costs_bps_per_side"][cost],
            maximum_holding_minutes=self.strategies.holding_minutes(
                candidate, self.proposal["rules"]
            ),
            risk=self.risk,
            run_window=self.strategies.run_window,
        )


def _until(coins: Sequence[Coin], end_ms: int) -> tuple[Coin, ...]:
    """Cut later candles off before any candidate runs."""

    kept = []
    for coin in coins:
        if coin.series.candles[0].time_ms >= end_ms:
            continue
        end = min(end_ms, coin.series.candles[-1].time_ms + STEP_MS)
        months = frozenset(m for m in coin.months if m < end)
        if months:
            kept.append(Coin(shared._until(coin.series, end), months))
    return tuple(kept)


def _days(start_ms: int, end_ms: int) -> int:
    return (end_ms - start_ms) // DAY_MS


def _summary(
    candidate: StrategyCandidate, folds: Sequence[Sequence[CoinWindow]], panels: Sequence[Panel]
) -> dict[str, Any]:
    returns = [panel.return_pct for panel in panels]
    by_symbol: dict[str, list[shared.WindowResult]] = {}
    for window in (w for fold in folds for w in fold):
        by_symbol.setdefault(window.symbol, []).append(window.result)
    details = shared.trade_details(by_symbol)
    details.pop("by_symbol")
    return {
        "family": candidate.family,
        "horizon": candidate.horizon,
        "parameters": dict(candidate.parameters),
        "fold_return_pct": returns,
        "worst_fold_return_pct": min(returns),
        "median_fold_return_pct": statistics.median(returns),
        "worst_fold_drawdown_pct": max(shared._drawdown_pct(p.daily_returns) for p in panels),
        "fold_trades": [sum(w.result.trade_count for w in fold) for fold in folds],
        "total_trades": sum(w.result.trade_count for fold in folds for w in fold),
        **details,
    }


def _screen(
    candidate: StrategyCandidate,
    runner: _Runner,
    delisted: _Runner,
    folds: Sequence[tuple[int, int]],
    gate: Mapping[str, Any],
) -> dict[str, Any]:
    """Check that a leader is broad and survives the coins that later disappeared."""

    plans, gone = runner.plans(candidate), delisted.plans(candidate)
    windows = [runner.windows(candidate, plans, *fold) for fold in folds]
    dead = [delisted.windows(candidate, gone, *fold) for fold in folds]
    coins = _coin_results(windows)
    breadth = _breadth(coins, gate["minimum_trades_per_judged_coin"])
    count = gate["best_coins_removed"]
    best = sorted(coins, key=lambda s: (-coins[s]["net_result_usd"], s))[:count]
    trimmed = _compound_pct(
        [
            value
            for rows, fold in zip(windows, folds)
            for value in combine(rows, _days(*fold), without=frozenset(best)).daily_returns
        ]
    )
    mixed = [
        combine([*rows, *extra], _days(*fold)).return_pct
        for rows, extra, fold in zip(windows, dead, folds)
    ]
    checks = {
        "enough_coins": breadth["coins_judged"] >= gate["minimum_judged_coins"],
        "most_coins_profit": breadth["share"] >= gate["minimum_share_of_coins_with_profit"],
        "profit_without_best_coins": trimmed > 0,
        "profit_with_delisted_coins": min(mixed) > 0,
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "breadth": breadth,
        "best_coins": best,
        "return_without_best_coins_pct": trimmed,
        "fold_return_with_delisted_coins_pct": mixed,
        "by_coin": coins,
    }


def _require_active_trials(
    matrix: Sequence[Sequence[float]], ids: Sequence[str], blocks: int
) -> None:
    """Stop before the validation year opens when the overfitting check cannot read a trial.

    It compares halves of the blocks. A trial that rests for a whole half has no Sharpe ratio,
    and the check then rejects every strategy.
    """

    size = len(matrix) // blocks
    for i, name in enumerate(ids):
        active = sum(any(row[i] for row in matrix[b * size : (b + 1) * size]) for b in range(blocks))
        if active <= blocks // 2:
            raise AllCoinEvaluationError(f"{name} rests in half of the UPDATE days")


def _validate(
    candidate: StrategyCandidate,
    runner: _Runner,
    delisted: _Runner,
    *,
    matrix: tuple[tuple[float, ...], ...],
    ids: tuple[str, ...],
    opened: int,
    edge_policy: Mapping[str, Any],
) -> dict[str, Any]:
    proposal = runner.proposal
    parts, gate = proposal["partitions"], proposal["breadth_gate"]
    start = shared.utc_ms(parts["validation_start_utc"])
    end = shared.utc_ms(parts["validation_end_exclusive_utc"])
    plans = runner.plans(candidate)
    windows = runner.windows(candidate, plans, start, end)
    base = combine(windows, _days(start, end))
    stress = combine(runner.windows(candidate, plans, start, end, "stress"), _days(start, end))
    dead = delisted.windows(candidate, delisted.plans(candidate), start, end)
    mixed = combine([*windows, *dead], _days(start, end))
    # Several openings of the same year share one error allowance.
    policy = {
        **edge_policy,
        "policy": {
            **edge_policy["policy"],
            "alpha": float(edge_policy["policy"]["alpha"]) / opened,
        },
    }
    corrected = edge_policy["schema_version"] == edge_v0_2.SCHEMA
    limits = (edge_v0_2.policy_from_dict if corrected else policy_from_dict)(policy)
    edge = validate_strategy_edge(
        StrategyEdgeInput(
            provider=proposal["data"]["provider"],
            selected_candidate_id=candidate.candidate_id,
            candidate_ids=ids,
            update_returns_matrix=matrix,
            update_benchmark_returns=(0.0,) * len(matrix),
            validation_returns=base.daily_returns,
            validation_benchmark_returns=(0.0,) * len(base.daily_returns),
            validation_market_returns=base.market_returns,
            validation_positions=base.daily_exposure,
            periods_per_year=proposal["decision"]["periods_per_year"],
            trial_registry=TrialRegistryEvidence(True, ids, sha256_json(list(ids))),
            partition_integrity_passed=shared.utc_ms(parts["update_end_exclusive_utc"]) <= start,
            evaluation_integrity_sha256=sha256_json(dict(parts)),
        ),
        limits,
    )
    if corrected:
        edge = edge_v0_2.replace_luck_hurdle(edge, observations=len(matrix), policy=limits)
    coins = _coin_results([windows])
    breadth = _breadth(coins, gate["minimum_trades_per_judged_coin"])
    checks = {
        "edge_validation": edge["verdict"] == "PASS",
        "profit_after_stress_costs": stress.return_pct > 0,
        "most_coins_profit": breadth["share"] >= gate["minimum_share_of_coins_with_profit"],
        "profit_with_delisted_coins": mixed.return_pct > 0,
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "edge": edge,
        "alpha_used": policy["policy"]["alpha"],
        "base_return_pct": base.return_pct,
        "stress_return_pct": stress.return_pct,
        "return_with_delisted_coins_pct": mixed.return_pct,
        "equal_weight_buy_and_hold_return_pct": _compound_pct(base.market_returns),
        "daily_drawdown_pct": shared._drawdown_pct(base.daily_returns),
        "trades": sum(w.result.trade_count for w in windows),
        "breadth": breadth,
        "by_coin": coins,
    }


def _coverage(coins: Sequence[Coin], start_ms: int, end_ms: int) -> dict[str, int]:
    counts = Counter(m for c in coins for m in c.months if start_ms <= m < end_ms)
    months = []
    month = start_ms
    while month < end_ms:
        months.append(counts[month])
        month = _next_month(month)
    return {
        "first_month": months[0],
        "last_month": months[-1],
        "median_month": int(statistics.median(months)),
        "distinct_coins": len(
            {c.series.symbol for c in coins if any(start_ms <= m < end_ms for m in c.months)}
        ),
    }


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    load_delisted: Callable[[], Sequence[shared.SymbolSeries]],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    selection_policy: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
    strategies: Strategies | None = None,
) -> dict[str, Any]:
    if not {item.symbol for item in series} <= set(proposal["data"]["symbols"]):
        raise AllCoinEvaluationError("a coin is outside the plan")
    risk = shared.risk_from_config(strategy_config)
    strategies = strategies or registered_strategies(proposal, registry_config)
    candidates = strategies.trials
    coins = eligible_coins(series, proposal["eligibility"])
    parts = proposal["partitions"]
    edges = [shared.utc_ms(v) for v in parts["update_fold_boundaries_utc"]]
    folds = tuple(zip(edges, edges[1:]))
    update = _Runner(_until(coins, edges[-1]), proposal, risk, strategies)

    rows: dict[str, dict[str, Any]] = {}
    daily: dict[str, tuple[float, ...]] = {}
    for candidate in candidates:
        plans = update.plans(candidate)
        windows = [update.windows(candidate, plans, *fold) for fold in folds]
        panels = [combine(row, _days(*fold)) for row, fold in zip(windows, folds)]
        rows[candidate.candidate_id] = _summary(candidate, windows, panels)
        daily[candidate.candidate_id] = tuple(v for p in panels for v in p.daily_returns)

    groups: dict[str, dict[str, Any]] = {}
    leaders: dict[str, StrategyCandidate] = {}
    for family, horizon in dict.fromkeys((c.family, c.horizon) for c in candidates):
        members = [c for c in candidates if (c.family, c.horizon) == (family, horizon)]
        selection: dict[str, Any] = {"status": "COMPARISON_ONLY", "selected_candidate_id": None}
        if family in strategies.selectable:
            selection = shared.select_candidate(
                members, {c.candidate_id: rows[c.candidate_id] for c in members}, selection_policy
            )
        name = f"{family}:{horizon}"
        groups[name] = {
            "candidates": {c.candidate_id: rows[c.candidate_id] for c in members},
            "selection": selection,
            "screen": None,
            "validation_opened": False,
            "validation": None,
            "outcome": "REJECT",
        }
        for candidate in members:
            if candidate.candidate_id == selection["selected_candidate_id"]:
                leaders[name] = candidate

    # The delisted coins are only read when a leader needs the check.
    gone = eligible_coins(load_delisted(), proposal["eligibility"]) if leaders else ()
    gone_update = _Runner(_until(gone, edges[-1]), proposal, risk, strategies)
    for name, candidate in leaders.items():
        groups[name]["screen"] = _screen(
            candidate, update, gone_update, folds, proposal["breadth_gate"]
        )
    opened = {n: c for n, c in leaders.items() if groups[n]["screen"]["passed"]}
    ids = tuple(c.candidate_id for c in candidates)
    matrix = tuple(zip(*(daily[i] for i in ids)))
    # The overfitting check compares equal blocks of days. The oldest days that do not fill a
    # block are left out, because it rejects every strategy when a block is incomplete.
    blocks = int(edge_policy["policy"]["cscv_partitions"])
    matrix = matrix[len(matrix) % blocks :]
    if opened:
        _require_active_trials(matrix, ids, blocks)
    for name, candidate in opened.items():
        checks = _validate(
            candidate,
            _Runner(coins, proposal, risk, strategies),
            _Runner(gone, proposal, risk, strategies),
            matrix=matrix,
            ids=ids,
            opened=len(opened),
            edge_policy=edge_policy,
        )
        groups[name].update(validation_opened=True, validation=checks)
        if checks["passed"]:
            groups[name]["outcome"] = proposal["decision"]["best_possible_outcome"]
    validation = tuple(
        shared.utc_ms(parts[k])
        for k in ("validation_start_utc", "validation_end_exclusive_utc")
    )
    return {
        "schema": "qookey-pionex-all-coin-evaluation-report-v0.1",
        "provider": proposal["data"]["provider"],
        "trial_count": len(candidates),
        "coverage": {
            "coins_with_candles": len({item.symbol for item in series}),
            "eligible_by_update_year": [_coverage(coins, *fold) for fold in folds],
            "eligible_in_validation_year": _coverage(coins, *validation),
            "delisted_coins_read": len({c.series.symbol for c in gone}),
            "delisted_provider": proposal["delisted_check"]["provider"],
        },
        "groups": groups,
        "authority": {name: False for name in proposal["authority"]},
    }
