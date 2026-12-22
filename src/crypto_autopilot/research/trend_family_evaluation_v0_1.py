"""Offline evaluation of the registered trend-following candidates.

The caller supplies closed 15M candles and published funding. This module reads
no provider, storage or account. It reuses the existing backtest engine and edge
validation, and its best outcome is a stage-two review.
"""

from __future__ import annotations

import statistics
from bisect import bisect_left
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from crypto_autopilot.backtest import (
    BacktestConfig,
    BacktestTrade,
    FundingPoint,
    LongTradePlan,
    run_long_backtest,
)
from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.models import Candle
from crypto_autopilot.risk import RiskConfig
from crypto_autopilot.strategy_edge_validation import (
    StrategyEdgeInput,
    TrialRegistryEvidence,
    policy_from_dict,
    validate_strategy_edge,
)
from crypto_autopilot.strategy_research_loop import StrategyCandidate, build_candidate_registry
from crypto_autopilot.technical import _ema, _true_ranges, _wilder

STEP_MS = 15 * 60_000
DAY_MS = 24 * 60 * 60_000
INTERVAL_BARS = {"15m": 1, "1h": 4, "4h": 16, "1d": 96}


class TrendEvaluationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class SymbolSeries:
    """Contiguous closed candles that start at a UTC day, plus funding."""

    symbol: str
    candles: tuple[Candle, ...]
    funding: tuple[FundingPoint, ...]
    step_ms: int = STEP_MS

    def __post_init__(self) -> None:
        if not self.candles:
            raise TrendEvaluationError("candles are required")
        first = self.candles[0].time_ms
        if first % DAY_MS or len(self.candles) % (DAY_MS // self.step_ms):
            raise TrendEvaluationError("candles must cover whole UTC days")
        if any(c.time_ms != first + i * self.step_ms for i, c in enumerate(self.candles)):
            raise TrendEvaluationError("candles must be contiguous")
        if any(point.symbol != self.symbol for point in self.funding):
            raise TrendEvaluationError("funding belongs to another symbol")

    def bars_in(self, interval: str) -> int:
        """Return how many of these candles make one bar of the interval."""

        bars, rest = divmod(INTERVAL_BARS[interval] * STEP_MS, self.step_ms)
        if bars < 1 or rest:
            raise TrendEvaluationError(f"candles are too coarse for {interval} bars")
        return bars


@dataclass(frozen=True, slots=True)
class WindowResult:
    return_pct: float
    trade_count: int
    rejected_plans: tuple[tuple[str, int], ...]
    daily_returns: tuple[float, ...]
    daily_exposure: tuple[float, ...]
    trades: tuple[BacktestTrade, ...] = ()


def utc_ms(value: str) -> int:
    return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)


def aggregate(candles: Sequence[Candle], bars: int) -> tuple[Candle, ...]:
    """Merge complete groups only. A trailing partial group is left out."""

    groups = (candles[i : i + bars] for i in range(0, len(candles) - bars + 1, bars))
    return tuple(
        Candle(
            time_ms=group[0].time_ms,
            open=group[0].open,
            high=max(c.high for c in group),
            low=min(c.low for c in group),
            close=group[-1].close,
            volume=sum(c.volume for c in group),
        )
        for group in groups
    )


def trend_candidates(
    proposal: Mapping[str, Any], registry_config: Mapping[str, Any]
) -> tuple[StrategyCandidate, ...]:
    family = proposal["family"]
    registry = build_candidate_registry(registry_config)
    if registry.registry_sha256 != family["registry_sha256"]:
        raise TrendEvaluationError("candidate registry changed after the proposal")
    selected = tuple(c for c in registry.candidates if c.family == family["registry_family"])
    if len(selected) != family["candidate_count"]:
        raise TrendEvaluationError("candidate count changed after the proposal")
    return selected


def build_plans(
    series: SymbolSeries, candidate: StrategyCandidate, rules: Mapping[str, Any]
) -> tuple[LongTradePlan, ...]:
    """Turn one candidate into plans that use closed bars only."""

    bars = series.bars_in(rules["horizon_intervals"][candidate.horizon])
    parameters = dict(candidate.parameters)
    confirm = int(parameters["confirmation_bars"])
    candles = aggregate(series.candles, bars)
    closes = tuple(c.close for c in candles)
    fast = _ema(closes, int(parameters["fast_window"]))
    slow = _ema(closes, int(parameters["slow_window"]))
    atr = _wilder(_true_ranges(candles), 14)
    above = [None if f is None or s is None else f > s for f, s in zip(fast, slow)]
    stop_multiple = float(rules["stop_atr14_multiple"])
    target_multiple = stop_multiple * float(rules["target_r_multiple"])
    plans = []
    for i in range(confirm, len(candles)):
        if above[i - confirm] is not False or not all(above[i - confirm + 1 : i + 1]):
            continue
        volatility = atr[i]
        if volatility is None or volatility <= 0:
            continue
        stop = closes[i] - stop_multiple * volatility
        if stop <= 0:
            continue
        plans.append(
            LongTradePlan(
                plan_id=f"{candidate.candidate_id}:{series.symbol}:{candles[i].time_ms}",
                symbol=series.symbol,
                # The last candle inside the signal bar. Entry is the next open.
                signal_time_ms=candles[i].time_ms + (bars - 1) * series.step_ms,
                stop_price=stop,
                target_price=closes[i] + target_multiple * volatility,
            )
        )
    return tuple(plans)


def _daily_path(
    candles: Sequence[Candle],
    funding: Sequence[FundingPoint],
    trades: Sequence[BacktestTrade],
    initial_equity: float,
    fee_bps: float,
    step_ms: int = STEP_MS,
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """Mark the account at each UTC day close, including open positions."""

    start = candles[0].time_ms
    per_day = DAY_MS // step_ms
    returns, exposure = [], []
    previous = initial_equity
    for day in range(len(candles) // per_day):
        opened = start + day * DAY_MS
        closed = opened + DAY_MS
        mark = candles[(day + 1) * per_day - 1].close
        equity = initial_equity
        held = 0.0
        for trade in trades:
            if trade.entry_time_ms >= closed:
                break
            # Exit happens inside the bar that starts at exit_time_ms.
            end = trade.exit_time_ms + step_ms
            overlap = min(closed, end) - max(opened, trade.entry_time_ms)
            if overlap > 0:
                held += overlap / DAY_MS * trade.notional_usd / previous
            if trade.exit_time_ms < closed:
                equity += trade.net_pnl_usd
                continue
            paid = sum(
                trade.notional_usd * point.rate
                for point in funding
                if trade.entry_time_ms < point.time_ms < closed
            )
            equity += (
                trade.quantity * (mark - trade.entry_price)
                - trade.notional_usd * fee_bps / 10_000
                - paid
            )
        if equity <= 0:
            raise TrendEvaluationError("simulated equity is not positive")
        returns.append(equity / previous - 1)
        exposure.append(held)
        previous = equity
    return tuple(returns), tuple(exposure)


def run_window(
    series: SymbolSeries,
    plans: Sequence[LongTradePlan],
    *,
    start_ms: int,
    end_ms: int,
    cost: Mapping[str, float],
    maximum_holding_minutes: int,
    risk: RiskConfig,
) -> WindowResult:
    """Run one window from fresh capital. No position crosses its end."""

    first = (start_ms - series.candles[0].time_ms) // series.step_ms
    last = (end_ms - series.candles[0].time_ms) // series.step_ms
    if first < 0 or last > len(series.candles) or first >= last:
        raise TrendEvaluationError("window is outside the supplied candles")
    candles = series.candles[first:last]
    funding = tuple(p for p in series.funding if start_ms <= p.time_ms < end_ms)
    active = [p for p in plans if start_ms <= p.signal_time_ms < end_ms - series.step_ms]
    config = BacktestConfig(
        taker_fee_bps=float(cost["fee"]),
        slippage_bps=float(cost["slippage"]),
        risk=risk,
        max_holding_minutes=maximum_holding_minutes,
    )
    result = run_long_backtest(
        candles_by_symbol={series.symbol: candles},
        plans=active,
        funding_points=funding,
        config=config,
    )
    returns, exposure = _daily_path(
        candles,
        funding,
        result.trades,
        config.initial_equity_usd,
        config.taker_fee_bps,
        series.step_ms,
    )
    return WindowResult(
        return_pct=result.metrics.return_pct,
        trade_count=result.metrics.trade_count,
        rejected_plans=tuple(sorted(Counter(r for _, r in result.rejected_plans).items())),
        daily_returns=returns,
        daily_exposure=exposure,
        trades=tuple(result.trades),
    )


def _drawdown_pct(daily_returns: Sequence[float]) -> float:
    equity = peak = 1.0
    worst = 0.0
    for value in daily_returns:
        equity *= 1 + value
        peak = max(peak, equity)
        worst = max(worst, 1 - equity / peak)
    return worst * 100


def _neighbors(
    candidates: Sequence[StrategyCandidate], candidate: StrategyCandidate
) -> tuple[str, ...]:
    """Candidates of the same horizon that differ on one parameter by one step."""

    current = dict(candidate.parameters)
    values = {axis: sorted({dict(c.parameters)[axis] for c in candidates}) for axis in current}
    found = []
    for other in candidates:
        if other.horizon != candidate.horizon:
            continue
        parameters = dict(other.parameters)
        changed = [axis for axis in current if parameters[axis] != current[axis]]
        if len(changed) == 1:
            axis = values[changed[0]]
            step = axis.index(parameters[changed[0]]) - axis.index(current[changed[0]])
            if abs(step) == 1:
                found.append(other.candidate_id)
    return tuple(sorted(found))


def select_candidate(
    candidates: Sequence[StrategyCandidate],
    summaries: Mapping[str, Mapping[str, Any]],
    policy: Mapping[str, Any],
) -> dict[str, Any]:
    """Apply the frozen selection policy to UPDATE results only."""

    if set(summaries) != {c.candidate_id for c in candidates}:
        raise TrendEvaluationError("the candidate matrix must be complete")
    gate, stable = policy["eligibility"], policy["stable_neighbor"]
    ranked = sorted(
        candidates,
        key=lambda c: (
            -summaries[c.candidate_id]["worst_fold_return_pct"],
            -summaries[c.candidate_id]["median_fold_return_pct"],
            summaries[c.candidate_id]["worst_fold_drawdown_pct"],
            -summaries[c.candidate_id]["total_trades"],
            c.candidate_id,
        ),
    )
    eligible = [
        c
        for c in ranked
        if min(summaries[c.candidate_id]["fold_trades"])
        >= gate["minimum_realized_trades_per_fold"]
        and summaries[c.candidate_id]["worst_fold_return_pct"]
        > gate["minimum_worst_fold_return_pct_exclusive"]
    ]
    result: dict[str, Any] = {
        "diagnostic_leader_id": ranked[0].candidate_id,
        "eligible_candidate_ids": [c.candidate_id for c in eligible],
        "selected_candidate_id": None,
        "stable_neighbor_ids": [],
    }
    if not eligible:
        return {**result, "status": "NO_ELIGIBLE_CANDIDATE"}
    leader = eligible[0]
    floor = (
        summaries[leader.candidate_id]["worst_fold_return_pct"]
        * stable["minimum_worst_return_retention_fraction"]
    )
    result["stable_neighbor_ids"] = [
        n
        for n in _neighbors(candidates, leader)
        if n in result["eligible_candidate_ids"]
        and summaries[n]["worst_fold_return_pct"] >= floor
    ]
    if len(result["stable_neighbor_ids"]) < stable["minimum_count"]:
        return {**result, "status": "ISOLATED_PEAK_REJECTED"}
    return {
        **result,
        "status": "CANDIDATE_FROZEN",
        "selected_candidate_id": leader.candidate_id,
    }


def holding_minutes(candidate: StrategyCandidate, rules: Mapping[str, Any]) -> int:
    return int(rules["maximum_holding_hours"][candidate.horizon]) * 60


PlanBuilder = Callable[
    [SymbolSeries, StrategyCandidate, Mapping[str, Any]], tuple[LongTradePlan, ...]
]
HoldingRule = Callable[[StrategyCandidate, Mapping[str, Any]], int]
DailyReturns = dict[tuple[str, str], tuple[float, ...]]


def risk_from_config(strategy_config: Mapping[str, Any]) -> RiskConfig:
    limits = strategy_config["risk"]
    return RiskConfig(
        risk_fraction_per_trade=float(limits["risk_fraction_per_trade"]),
        max_leverage=float(limits["max_leverage"]),
        daily_loss_limit_r=float(limits["daily_loss_limit_r"]),
        max_new_trades_per_day=int(strategy_config["max_new_trades_per_day"]),
    )


def trade_details(windows: Mapping[str, Sequence[WindowResult]]) -> dict[str, Any]:
    """Explain a result by cost, symbol and exit. This never affects a decision."""

    trades = [t for row in windows.values() for window in row for t in window.trades]
    fees, slippage, funding, net = (
        sum(getattr(t, name) for t in trades)
        for name in ("fees_usd", "slippage_cost_usd", "funding_usd", "net_pnl_usd")
    )
    return {
        "cost_breakdown": {
            "result_before_costs_usd": net + fees + slippage + funding,
            "fees_usd": fees,
            "slippage_usd": slippage,
            "funding_usd": funding,
            "net_result_usd": net,
        },
        "by_symbol": {symbol: [w.return_pct for w in row] for symbol, row in windows.items()},
        "exit_reasons": dict(sorted(Counter(t.exit_reason for t in trades).items())),
    }


def summarize_update(
    *,
    series: Sequence[SymbolSeries],
    candidates: Sequence[StrategyCandidate],
    proposal: Mapping[str, Any],
    risk: RiskConfig,
    plan_builder: PlanBuilder = build_plans,
    holding: HoldingRule = holding_minutes,
) -> tuple[dict[str, dict[str, Any]], DailyReturns]:
    """Run every candidate on the UPDATE years. Later candles are cut off first."""

    rules, cost = proposal["rules"], proposal["costs_bps_per_side"]["base"]
    folds = [utc_ms(v) for v in proposal["partitions"]["update_fold_boundaries_utc"]]
    update = [_until(item, folds[-1]) for item in series]
    summaries: dict[str, dict[str, Any]] = {}
    daily: DailyReturns = {}
    for candidate in candidates:
        rows = []
        for item in update:
            plans = plan_builder(item, candidate, rules)
            rows.append(
                [
                    run_window(
                        item,
                        plans,
                        start_ms=start,
                        end_ms=end,
                        cost=cost,
                        maximum_holding_minutes=holding(candidate, rules),
                        risk=risk,
                    )
                    for start, end in zip(folds, folds[1:])
                ]
            )
            daily[candidate.candidate_id, item.symbol] = tuple(
                value for window in rows[-1] for value in window.daily_returns
            )
        by_fold = list(zip(*rows))
        returns = [statistics.fmean(w.return_pct for w in fold) for fold in by_fold]
        summaries[candidate.candidate_id] = {
            "horizon": candidate.horizon,
            "parameters": dict(candidate.parameters),
            "fold_return_pct": returns,
            "worst_fold_return_pct": min(returns),
            "median_fold_return_pct": statistics.median(returns),
            "worst_fold_drawdown_pct": max(
                _drawdown_pct(
                    [statistics.fmean(day) for day in zip(*(w.daily_returns for w in fold))]
                )
                for fold in by_fold
            ),
            "fold_trades": [sum(w.trade_count for w in fold) for fold in by_fold],
            "total_trades": sum(w.trade_count for row in rows for w in row),
            "rejected_plans": dict(
                sum((Counter(dict(w.rejected_plans)) for row in rows for w in row), Counter())
            ),
            **trade_details({item.symbol: row for item, row in zip(update, rows)}),
        }
    return summaries, daily


def validate_selected(
    *,
    series: Sequence[SymbolSeries],
    selected: StrategyCandidate,
    trials: Sequence[StrategyCandidate],
    daily: DailyReturns,
    proposal: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    risk: RiskConfig,
    plan_builder: PlanBuilder = build_plans,
    holding: HoldingRule = holding_minutes,
) -> dict[str, Any]:
    """Open the validation year for one frozen candidate and check every symbol."""

    rules, parts = proposal["rules"], proposal["partitions"]
    costs = proposal["costs_bps_per_side"]
    update_end = utc_ms(parts["update_end_exclusive_utc"])
    start = utc_ms(parts["validation_start_utc"])
    end = utc_ms(parts["validation_end_exclusive_utc"])
    ids = tuple(c.candidate_id for c in trials)
    registry = TrialRegistryEvidence(True, ids, sha256_json(list(ids)))
    policy = policy_from_dict(dict(edge_policy))
    checks = {}
    for item in series:
        plans = plan_builder(item, selected, rules)
        base, stress = (
            run_window(
                item,
                plans,
                start_ms=start,
                end_ms=end,
                cost=costs[name],
                maximum_holding_minutes=holding(selected, rules),
                risk=risk,
            )
            for name in ("base", "stress")
        )
        matrix = tuple(zip(*(daily[i, item.symbol] for i in ids)))
        market = _market_returns(item, start, end)
        edge = validate_strategy_edge(
            StrategyEdgeInput(
                provider=proposal["data"]["provider"],
                selected_candidate_id=selected.candidate_id,
                candidate_ids=ids,
                update_returns_matrix=matrix,
                update_benchmark_returns=(0.0,) * len(matrix),
                validation_returns=base.daily_returns,
                validation_benchmark_returns=(0.0,) * len(base.daily_returns),
                validation_market_returns=market,
                validation_positions=base.daily_exposure,
                periods_per_year=proposal["decision"]["periods_per_year"],
                trial_registry=registry,
                partition_integrity_passed=update_end <= start,
                evaluation_integrity_sha256=sha256_json(dict(parts)),
            ),
            policy,
        )
        held = 1.0
        for value in market:
            held *= 1 + value
        checks[item.symbol] = {
            "edge": edge,
            "base_return_pct": base.return_pct,
            "stress_return_pct": stress.return_pct,
            "trades": base.trade_count,
            "daily_drawdown_pct": _drawdown_pct(base.daily_returns),
            "buy_and_hold_return_pct": (held - 1) * 100,
            "passed": edge["verdict"] == "PASS" and stress.return_pct > 0,
        }
    return checks


def evaluate(
    *,
    series: Sequence[SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    selection_policy: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    if [s.symbol for s in series] != proposal["data"]["symbols"]:
        raise TrendEvaluationError("symbols differ from the proposal")
    risk = risk_from_config(strategy_config)
    candidates = trend_candidates(proposal, registry_config)
    summaries, daily = summarize_update(
        series=series, candidates=candidates, proposal=proposal, risk=risk
    )
    selection = select_candidate(candidates, summaries, selection_policy)
    report: dict[str, Any] = {
        "schema": "qookey-trend-family-historical-evaluation-report-v0.1",
        "provider": proposal["data"]["provider"],
        "candidates": summaries,
        "selection": selection,
        "validation_opened": False,
        "validation": None,
        "outcome": "REJECT",
        "authority": {name: False for name in proposal["authority"]},
    }
    selected_id = selection["selected_candidate_id"]
    if selected_id is None:
        return report
    report["validation_opened"] = True
    report["validation"] = validate_selected(
        series=series,
        selected=next(c for c in candidates if c.candidate_id == selected_id),
        trials=candidates,
        daily=daily,
        proposal=proposal,
        edge_policy=edge_policy,
        risk=risk,
    )
    if all(check["passed"] for check in report["validation"].values()):
        report["outcome"] = proposal["decision"]["best_possible_outcome"]
    return report


def _until(series: SymbolSeries, end_ms: int) -> SymbolSeries:
    size = (end_ms - series.candles[0].time_ms) // series.step_ms
    cut = bisect_left([p.time_ms for p in series.funding], end_ms)
    return SymbolSeries(
        series.symbol, series.candles[:size], series.funding[:cut], series.step_ms
    )


def _market_returns(series: SymbolSeries, start_ms: int, end_ms: int) -> tuple[float, ...]:
    per_day = DAY_MS // series.step_ms
    first = (start_ms - series.candles[0].time_ms) // series.step_ms
    last = (end_ms - series.candles[0].time_ms) // series.step_ms
    closes = [series.candles[i].close for i in range(first + per_day - 1, last, per_day)]
    opening = series.candles[first].open
    return tuple(b / a - 1 for a, b in zip([opening, *closes], closes))
