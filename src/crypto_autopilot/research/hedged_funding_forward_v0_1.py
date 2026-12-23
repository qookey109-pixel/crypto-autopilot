"""Hedged funding once more, on Pionex prices that did not exist when the plan was fixed.

The version with ten slots missed one of ten checks on earlier years, by 0.2 percent in one
year. Those years are closed for it, so only new prices can say more. This module changes
nothing in the strategy or its account. It adds one check for coins that leave the exchange
before the data are read at the end.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from crypto_autopilot.research import funding_portfolio_v0_1 as portfolio
from crypto_autopilot.research import hedged_funding_v0_1 as hedged
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared


def coins_that_left(
    symbols: Sequence[str], series: Sequence[shared.SymbolSeries], spot: hedged.Spot, end_ms: int
) -> list[str]:
    """Coins without a perpetual or a spot candle on the last day."""

    last_day = end_ms - portfolio.DAY_MS
    trades = {item.symbol for item in series if item.candles[-1].time_ms >= last_day}
    quoted = {name for name, rows in spot.items() if rows and max(rows) >= last_day}
    return sorted(set(symbols) - (trades & quoted))


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    spot: hedged.Spot,
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Test all settings together once, each with an equal share. Nothing is selected."""

    data = proposal["data"]
    report = portfolio.evaluate(
        series=series,
        spot=spot,
        proposal={**proposal, "data": {**data, "coins": [{"symbol": s} for s in data["symbols"]]}},
        registry_config=registry_config,
        edge_policy=edge_policy,
        strategy_config=strategy_config,
    )
    result = report["result"]
    end = shared.utc_ms(proposal["partitions"]["year_boundaries_utc"][-1])
    left = coins_that_left(data["symbols"], series, spot, end)
    # As if every setting had held each of these coins and sold its spot leg at a discount.
    discount = float(proposal["rules"]["missing_spot_exit_discount"])
    charge = 100 * discount * len(left) / int(proposal["strategy"]["slots"])
    result["coins_that_left"] = left
    result["charge_for_coins_that_left_pct"] = charge
    result["checks"]["profit_covers_coins_that_left"] = (
        result["total_return_pct"] - charge > result["dollar_interest_total_return_pct"]
    )
    passed = all(result["checks"].values())
    outcome = proposal["strategy"]["outcome_if_passed"] if passed else "REJECT"
    result["outcome"] = report["outcome"] = outcome
    report["schema"] = "qookey-hedged-funding-forward-report-v0.1"
    return report
