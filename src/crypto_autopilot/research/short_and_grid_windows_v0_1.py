"""Short trades and bounded grids for the historical evaluations.

The backtest engine holds one LONG position. This module adds the two position
types it lacks and leaves the engine as it is. It keeps the engine's rules: entry
at the next open, the stop first when a candle reaches both sides, the same risk
limits, and costs on every fill. Research only: it reads no provider or account.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

from crypto_autopilot.backtest import (
    BacktestConfig,
    BacktestTrade,
    FundingPoint,
    LongTradePlan,
    _day_key,
    _next_entry_index,
    _validate_candles,
)
from crypto_autopilot.models import Candle
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.risk import (
    PositionSizingPolicy,
    RiskConfig,
    plan_position_size,
    size_long_trade,
)

# The exchange closes a position before it can cost more than the account.
MAXIMUM_LOSS_FRACTION = 0.99


@dataclass(frozen=True, slots=True)
class ShortTradePlan:
    plan_id: str
    symbol: str
    signal_time_ms: int
    stop_price: float
    target_price: float

    def __post_init__(self) -> None:
        if not all(math.isfinite(v) and v > 0 for v in (self.stop_price, self.target_price)):
            raise ValueError("stop_price and target_price must be positive")
        if self.target_price >= self.stop_price:
            raise ValueError("a short needs its target below its stop")


@dataclass(frozen=True, slots=True)
class GridPlan:
    """One equal unit per cell. A unit buys at the lower line and sells at the upper one.

    The number of units is fixed and one stop below the lowest line closes them all.
    """

    plan_id: str
    symbol: str
    signal_time_ms: int
    lines: tuple[float, ...]
    stop_price: float

    def __post_init__(self) -> None:
        prices = (self.stop_price, *self.lines)
        if len(self.lines) < 3 or not all(math.isfinite(v) and v > 0 for v in prices):
            raise ValueError("a grid needs a stop and at least two cells")
        if any(low >= high for low, high in zip(prices, prices[1:])):
            raise ValueError("grid lines must rise from the stop")


Plan = LongTradePlan | ShortTradePlan | GridPlan


@dataclass(slots=True)
class _Account:
    """Equity and the daily limits that the engine keeps for one account."""

    equity: float
    free_after_ms: int = -1
    realized_r: Counter[str] = field(default_factory=Counter)
    opened: Counter[str] = field(default_factory=Counter)

    def close(self, trade: BacktestTrade) -> None:
        self.equity += trade.net_pnl_usd
        self.realized_r[_day_key(trade.exit_time_ms)] += trade.r_multiple
        self.free_after_ms = trade.exit_time_ms


def _short_exit(
    candles: Sequence[Candle], entry: int, plan: ShortTradePlan, maximum_holding_ms: int
) -> tuple[int, float, str]:
    """The engine's long exit, seen from the other side."""

    for candle in candles[entry:]:
        if candle.open >= plan.stop_price:
            return candle.time_ms, candle.open, "stop_gap"
        if candle.high >= plan.stop_price:
            both = candle.low <= plan.target_price
            return candle.time_ms, plan.stop_price, "stop_same_bar_collision" if both else "stop"
        if candle.low <= plan.target_price:
            return candle.time_ms, plan.target_price, "target"
        if candle.time_ms - candles[entry].time_ms >= maximum_holding_ms:
            return candle.time_ms, candle.close, "max_holding_time"
    return candles[-1].time_ms, candles[-1].close, "end_of_data"


def _run_shorts(
    candles: tuple[Candle, ...],
    plans: Sequence[ShortTradePlan],
    funding: Sequence[FundingPoint],
    config: BacktestConfig,
) -> tuple[list[BacktestTrade], list[str]]:
    """Every trade has a negative quantity, so price gains count as losses."""

    account = _Account(config.initial_equity_usd)
    fee, slip = config.taker_fee_bps / 10_000, config.slippage_bps / 10_000
    policy = PositionSizingPolicy(
        config.risk.risk_fraction_per_trade,
        config.risk.max_leverage,
        config.risk.daily_loss_limit_r,
        config.risk.max_new_trades_per_day,
    )
    trades, rejected = [], []
    for plan in sorted(plans, key=lambda p: (p.signal_time_ms, p.plan_id)):
        if plan.signal_time_ms < account.free_after_ms:
            rejected.append("position_overlap")
            continue
        index = _next_entry_index(candles, plan.signal_time_ms)
        if index is None:
            rejected.append("no_future_entry_bar")
            continue
        opened = candles[index]
        price = opened.open * (1 - slip)
        if plan.target_price >= price:
            rejected.append("target_not_below_entry")
            continue
        day = _day_key(opened.time_ms)
        size = plan_position_size(
            direction="SHORT",
            equity_usd=account.equity,
            entry_price=price,
            stop_price=plan.stop_price,
            realized_daily_r=account.realized_r[day],
            new_positions_today=account.opened[day],
            policy=policy,
        )
        # The engine rejects a trade above the leverage cap instead of shrinking it.
        if size.status != "SIZING_READY" or size.clipped_by:
            rejected.append("required_leverage_exceeds_cap" if size.clipped_by else size.reason)
            continue
        account.opened[day] += 1
        exit_ms, raw_exit, reason = _short_exit(
            candles, index, plan, int(config.max_holding_minutes) * 60_000
        )
        exit_price = raw_exit * (1 + slip)
        notional = size.approved_notional_usd
        quantity = notional / price
        gross = quantity * (price - exit_price)
        fees = quantity * (price + exit_price) * fee
        # A positive rate is paid by longs to shorts.
        paid = -notional * sum(p.rate for p in funding if opened.time_ms < p.time_ms <= exit_ms)
        net, floor = gross - fees - paid, -account.equity * MAXIMUM_LOSS_FRACTION
        if net < floor:
            net, reason = floor, "account_lost"
        trades.append(
            BacktestTrade(
                plan_id=plan.plan_id,
                symbol=plan.symbol,
                signal_time_ms=plan.signal_time_ms,
                entry_time_ms=opened.time_ms,
                exit_time_ms=exit_ms,
                raw_entry_price=opened.open,
                entry_price=price,
                raw_exit_price=raw_exit,
                exit_price=exit_price,
                quantity=-quantity,
                risk_usd=size.realized_risk_usd,
                notional_usd=notional,
                gross_pnl_usd=gross,
                fees_usd=fees,
                funding_usd=paid,
                slippage_cost_usd=quantity * ((opened.open - price) + (exit_price - raw_exit)),
                net_pnl_usd=net,
                r_multiple=net / size.realized_risk_usd,
                exit_reason=reason,
            )
        )
        account.close(trades[-1])
    return trades, rejected


class _Grid:
    """The units of one running grid. Limit orders fill at their line, never better."""

    def __init__(self, plan: GridPlan, start: float, quantity: float, config: BacktestConfig):
        self.lines = plan.lines
        self.quantity = quantity
        self.fee, self.slip = config.taker_fee_bps / 10_000, config.slippage_bps / 10_000
        self.held = [False] * (len(plan.lines) - 1)
        self.cash = self.gross = self.fees = self.slippage = 0.0
        self.fills = 0
        # Units above the starting cell are bought at once, so that rising prices sell them.
        for cell, line in enumerate(self.lines[:-1]):
            if line > start:
                self._fill(cell, start, buy=True)

    def _fill(self, cell: int, price: float, *, buy: bool) -> None:
        value, sign = self.quantity * price, -1 if buy else 1
        self.held[cell] = buy
        self.cash += sign * value - value * self.slip
        paid = value * (1 - sign * self.slip) * self.fee
        self.cash -= paid
        self.fees += paid
        self.slippage += value * self.slip
        self.fills += 1

    def move(self, price: float) -> None:
        """Follow the price to its next point. A line fills only once price is beyond it."""

        for cell, held in enumerate(self.held):
            if not held and price < self.lines[cell]:
                self._fill(cell, self.lines[cell], buy=True)
            elif held and price > self.lines[cell + 1]:
                self._fill(cell, self.lines[cell + 1], buy=False)

    def sell_all(self, price: float) -> None:
        for cell, held in enumerate(self.held):
            if held:
                self._fill(cell, price, buy=False)

    def notional(self, price: float) -> float:
        return sum(self.held) * self.quantity * price


def _grid_bar(grid: _Grid, candle: Candle, stop: float) -> tuple[float, str] | None:
    """Play one candle. Return the exit when the grid ends inside it.

    The order of high and low is unknown. The shortest path that fits the candle is
    used, which gives the fewest round trips. A candle that reaches the stop goes
    there directly.
    """

    if candle.low <= stop:
        price = min(candle.open, stop)
        grid.move(price)
        grid.sell_all(price)
        return price, "stop_gap" if candle.open <= stop else "stop"
    rising = candle.close >= candle.open
    extremes = (candle.low, candle.high) if rising else (candle.high, candle.low)
    for price in (candle.open, *extremes, candle.close):
        grid.move(price)
        if price > grid.lines[-1]:
            return grid.lines[-1], "target"
    return None


def _run_grids(
    candles: tuple[Candle, ...],
    plans: Sequence[GridPlan],
    funding: Sequence[FundingPoint],
    config: BacktestConfig,
    step_ms: int,
) -> tuple[list[BacktestTrade], list[str], list[float], list[float]]:
    """One grid at a time. A whole grid counts as one trade.

    Also returns the equity and the held value at every candle close.
    """

    account = _Account(config.initial_equity_usd)
    holding_ms = int(config.max_holding_minutes) * 60_000
    rates: Counter[int] = Counter()
    for point in funding:
        rates[(point.time_ms - candles[0].time_ms) // step_ms] += point.rate
    equity, held = [0.0] * len(candles), [0.0] * len(candles)
    trades, rejected, position = [], [], 0
    for plan in sorted(plans, key=lambda p: (p.signal_time_ms, p.plan_id)):
        if plan.signal_time_ms < account.free_after_ms:
            rejected.append("position_overlap")
            continue
        index = _next_entry_index(candles, plan.signal_time_ms)
        if index is None:
            rejected.append("no_future_entry_bar")
            continue
        opened = candles[index]
        if not plan.lines[0] < opened.open < plan.lines[-1]:
            rejected.append("start_outside_range")
            continue
        # The worst case is every unit bought and then stopped, so that is what gets sized.
        average = math.fsum(min(v, opened.open) for v in plan.lines[:-1]) / (len(plan.lines) - 1)
        average *= 1 + config.slippage_bps / 10_000
        day = _day_key(opened.time_ms)
        risk = size_long_trade(
            equity_usd=account.equity,
            entry_price=average,
            stop_price=plan.stop_price,
            realized_daily_r=account.realized_r[day],
            new_trades_today=account.opened[day],
            config=config.risk,
        )
        if not risk.approved:
            rejected.append(risk.reason)
            continue
        quantity = risk.notional_usd / average / (len(plan.lines) - 1)
        grid = _Grid(plan, opened.open, quantity, config)
        equity[position:index] = [account.equity] * (index - position)
        paid, end = 0.0, None
        for i in range(index, len(candles)):
            candle = candles[i]
            carried = grid.notional(candle.open)
            if i > index:
                # Units held before this candle pay the funding settled during it.
                paid += carried * rates[i]
            end = _grid_bar(grid, candle, plan.stop_price)
            late = candle.time_ms - opened.time_ms >= holding_ms
            if end is None and (late or i == len(candles) - 1):
                grid.sell_all(candle.close)
                end = candle.close, "max_holding_time" if late else "end_of_data"
            equity[i] = account.equity + grid.cash + grid.notional(candle.close) - paid
            held[i] = (carried + grid.notional(candle.close)) / 2
            if end is not None:
                break
        position = i + 1
        if not grid.fills:
            # Price left through the top before any unit was bought.
            rejected.append("never_filled")
            account.free_after_ms = candle.time_ms
            continue
        account.opened[day] += 1
        net = grid.cash - paid
        trades.append(
            BacktestTrade(
                plan_id=plan.plan_id,
                symbol=plan.symbol,
                signal_time_ms=plan.signal_time_ms,
                entry_time_ms=opened.time_ms,
                exit_time_ms=candle.time_ms,
                raw_entry_price=opened.open,
                entry_price=average,
                raw_exit_price=end[0],
                exit_price=end[0],
                quantity=quantity * (len(plan.lines) - 1),
                risk_usd=risk.risk_usd,
                notional_usd=risk.notional_usd,
                gross_pnl_usd=net + grid.fees + paid,
                fees_usd=grid.fees,
                funding_usd=paid,
                slippage_cost_usd=grid.slippage,
                net_pnl_usd=net,
                r_multiple=net / risk.risk_usd,
                exit_reason=end[1],
            )
        )
        account.close(trades[-1])
    equity[position:] = [account.equity] * (len(candles) - position)
    return trades, rejected, equity, held


def _daily(
    equity: Sequence[float], held: Sequence[float], per_day: int, initial: float
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    returns, exposure, previous = [], [], initial
    for end in range(per_day, len(equity) + 1, per_day):
        returns.append(equity[end - 1] / previous - 1)
        exposure.append(math.fsum(held[end - per_day : end]) / per_day / previous)
        previous = equity[end - 1]
    return tuple(returns), tuple(exposure)


def run_window(
    series: shared.SymbolSeries,
    plans: Sequence[Plan],
    *,
    start_ms: int,
    end_ms: int,
    cost: Mapping[str, float],
    maximum_holding_minutes: int,
    risk: RiskConfig,
) -> shared.WindowResult:
    """Like shared.run_window, and long plans go there unchanged."""

    kinds = {type(plan) for plan in plans}
    if kinds <= {LongTradePlan}:
        return shared.run_window(
            series,
            plans,
            start_ms=start_ms,
            end_ms=end_ms,
            cost=cost,
            maximum_holding_minutes=maximum_holding_minutes,
            risk=risk,
        )
    if len(kinds) != 1:
        raise shared.TrendEvaluationError("one candidate uses one kind of position")
    first = (start_ms - series.candles[0].time_ms) // series.step_ms
    last = (end_ms - series.candles[0].time_ms) // series.step_ms
    if first < 0 or last > len(series.candles) or first >= last:
        raise shared.TrendEvaluationError("window is outside the supplied candles")
    candles = series.candles[first:last]
    _validate_candles(candles, series.symbol)
    funding = tuple(p for p in series.funding if start_ms <= p.time_ms < end_ms)
    active = [p for p in plans if start_ms <= p.signal_time_ms < end_ms - series.step_ms]
    config = BacktestConfig(
        taker_fee_bps=float(cost["fee"]),
        slippage_bps=float(cost["slippage"]),
        risk=risk,
        max_holding_minutes=maximum_holding_minutes,
    )
    if kinds == {ShortTradePlan}:
        trades, rejected = _run_shorts(candles, active, funding, config)
        returns, exposure = shared._daily_path(
            candles,
            # Shorts receive what longs pay.
            [replace(point, rate=-point.rate) for point in funding],
            trades,
            config.initial_equity_usd,
            config.taker_fee_bps,
            series.step_ms,
        )
        exposure = tuple(-value for value in exposure)
    else:
        trades, rejected, equity, held = _run_grids(
            candles, active, funding, config, series.step_ms
        )
        returns, exposure = _daily(
            equity, held, shared.DAY_MS // series.step_ms, config.initial_equity_usd
        )
    result = config.initial_equity_usd + math.fsum(t.net_pnl_usd for t in trades)
    return shared.WindowResult(
        return_pct=(result / config.initial_equity_usd - 1) * 100,
        trade_count=len(trades),
        rejected_plans=tuple(sorted(Counter(rejected).items())),
        daily_returns=returns,
        daily_exposure=exposure,
        trades=tuple(trades),
    )
