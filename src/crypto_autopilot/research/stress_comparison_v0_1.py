"""Research-only stress comparison of one synthetic Paper trade.

It reuses the existing fill simulation and risk values. It reads no market data
and writes no ledger. The scenarios repeat one trade, so they add no market
evidence.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace

from crypto_autopilot.paper.lifecycle_v0_1 import (
    PaperLifecyclePlan,
    PaperLifecyclePolicy,
    PaperLifecycleResult,
    PaperLiquidityBar,
    simulate_paper_lifecycle,
)

UNSEEN_STOP = "STOP_CROSSED_WHILE_DATA_WAS_MISSING"
NO_ENTRY_DATA = "DATA_MISSING_AT_ENTRY"


@dataclass(frozen=True, slots=True, kw_only=True)
class StressSettings:
    """Fix every stress before the comparison. The outage end is exclusive."""

    slippage_multiple: float
    liquidity_fraction: float
    outage_start_ms: int
    outage_end_ms: int

    def __post_init__(self) -> None:
        for value in (self.slippage_multiple, self.liquidity_fraction):
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError("stress values must be finite numbers")
        if self.slippage_multiple <= 1 or not 0 < self.liquidity_fraction < 1:
            raise ValueError("stress must be worse than the baseline")
        if (type(self.outage_start_ms) is not int or type(self.outage_end_ms) is not int
                or not 0 <= self.outage_start_ms < self.outage_end_ms):
            raise ValueError("invalid outage period")


def _drawdown_pct(
    result: PaperLifecycleResult, bars: Sequence[PaperLiquidityBar], equity_usd: float
) -> float:
    """Measure the deepest fall across the lows and closes of the visible bars."""
    fills = {fill.time_ms: fill for fill in result.fills}
    quantity = spent = fees = worst = 0.0
    peak = equity_usd
    for bar in bars:
        if result.exit_time_ms is not None and bar.time_ms >= result.exit_time_ms:
            break
        fill = fills.get(bar.time_ms)
        if fill is not None:
            quantity += fill.quantity
            spent += fill.notional_usd
            fees += fill.fee_usd
        if quantity > 0:
            for price in (bar.low, bar.close):
                value = equity_usd - fees - spent + quantity * price
                worst = max(worst, (peak - value) / peak)
                peak = max(peak, value)
    final = equity_usd + (result.net_pnl_usd or 0.0)
    return 100 * max(worst, (peak - final) / peak)


def _row(name: str, **values: object) -> dict:
    return {"scenario": name, "status": "REJECTED", "reason": None, "fill_fraction": 0.0,
            "net_pnl_usd": 0.0, "net_return_pct": 0.0, "max_drawdown_pct": 0.0,
            "failure": None, **values}


def _run(
    name: str, plan: PaperLifecyclePlan, bars: tuple[PaperLiquidityBar, ...],
    policy: PaperLifecyclePolicy, equity_usd: float,
) -> tuple[dict, PaperLifecycleResult]:
    result = simulate_paper_lifecycle(plan=plan, bars=bars, policy=policy)
    if not result.fills or result.net_pnl_usd is None:
        return _row(name, reason=result.reason), result
    return _row(
        name, status=result.status, reason=result.reason, fill_fraction=result.fill_fraction,
        net_pnl_usd=result.net_pnl_usd, net_return_pct=100 * result.net_pnl_usd / equity_usd,
        max_drawdown_pct=_drawdown_pct(result, bars, equity_usd)), result


def _outage(
    plan: PaperLifecyclePlan, bars: tuple[PaperLiquidityBar, ...],
    policy: PaperLifecyclePolicy, equity_usd: float, settings: StressSettings,
) -> dict:
    """Hide bars from the account. A stop crossed unseen leaves the result unknown."""
    name = "MARKET_DATA_OUTAGE"

    def missing(bar: PaperLiquidityBar) -> bool:
        return settings.outage_start_ms <= bar.time_ms < settings.outage_end_ms

    future = tuple(bar for bar in bars if bar.time_ms > plan.as_of_ms)
    hidden = tuple(bar for bar in future if missing(bar))
    if not hidden:
        raise ValueError("the outage hides no bar of this trade")
    if missing(future[0]):
        return _row(name, reason=NO_ENTRY_DATA)
    row, result = _run(name, plan, tuple(bar for bar in bars if not missing(bar)),
                       policy, equity_usd)
    if not result.fills:
        return row
    held = [bar for bar in hidden if bar.time_ms > result.fills[0].time_ms
            and (result.exit_time_ms is None or bar.time_ms < result.exit_time_ms)]
    following = next((bar for bar in future if bar.time_ms >= settings.outage_end_ms), None)
    if (any(bar.low <= plan.stop_price for bar in held)
            and (following is None or following.open > plan.stop_price)):
        row.update(status="UNKNOWN", net_pnl_usd=None, net_return_pct=None,
                   max_drawdown_pct=None, failure=UNSEEN_STOP)
    return row


def compare_stress(
    plan: PaperLifecyclePlan, bars: tuple[PaperLiquidityBar, ...], *,
    policy: PaperLifecyclePolicy, equity_usd: float, settings: StressSettings,
) -> dict:
    """Run the same synthetic trade once per scenario and keep every outcome."""
    if (type(equity_usd) not in (int, float) or not math.isfinite(equity_usd)
            or equity_usd <= 0 or type(bars) is not tuple):
        raise ValueError("invalid stress input")
    # Close at the last bar so that every filled scenario has a comparable result.
    base = replace(policy, close_at_end_of_data=True)
    slipped = replace(base,
                      entry_slippage_bps=base.entry_slippage_bps * settings.slippage_multiple,
                      exit_slippage_bps=base.exit_slippage_bps * settings.slippage_multiple)
    thin = tuple(replace(bar, available_notional_usd=bar.available_notional_usd
                         * settings.liquidity_fraction) for bar in bars)
    rows = [
        _run("BASELINE", plan, bars, base, equity_usd)[0],
        _run("HIGHER_SLIPPAGE", plan, bars, slipped, equity_usd)[0],
        _run("LOWER_LIQUIDITY", plan, thin, base, equity_usd)[0],
        _outage(plan, bars, base, equity_usd, settings),
    ]
    return {
        "schema": "synthetic-stress-comparison-v0.1",
        "scope": "SYNTHETIC_RESEARCH_ONLY",
        "formal_ledger_writes": 0,
        "independent_market_samples": 1,
        "equity_usd": equity_usd,
        "policy": asdict(base),
        "settings": asdict(settings),
        "scenarios": rows,
        "rejected": sum(row["status"] == "REJECTED" for row in rows),
        "failed": sum(row["failure"] is not None for row in rows),
    }
