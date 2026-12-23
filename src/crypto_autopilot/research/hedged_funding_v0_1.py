"""Hedged funding on Pionex: buy a coin on spot and short the same amount of its perpetual.

Price moves cancel, and the short leg receives funding while the rate is positive. The
long-only engine cannot hold both legs, so this module keeps its own account for one coin.
Half of the account pays for the spot leg and the other half is the margin of the short leg.
"""

from __future__ import annotations

import statistics
import time
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from itertools import accumulate, product
from typing import Any

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.models import Candle
from crypto_autopilot.research import daily_breakout_earlier_years_v0_1 as fixed
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import pionex_all_coin_sources_v0_1 as sources
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.risk import RiskConfig
from crypto_autopilot.strategy_edge_validation import (
    policy_from_dict,
    stationary_bootstrap_mean_test,
)
from crypto_autopilot.strategy_research_loop import StrategyCandidate

HEDGED, ALWAYS = "hedged_funding", "always_hedged"
STEP_MS, DAY_MS, DAY_BARS = panel.STEP_MS, panel.DAY_MS, panel.DAY_BARS
INITIAL_EQUITY_USD = 10_000.0
Spot = Mapping[str, Mapping[int, Candle]]


class HedgedFundingError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class HoldDay:
    """Hold both legs on the day that starts when this candle closes."""

    symbol: str
    signal_time_ms: int


@dataclass(frozen=True, slots=True)
class HedgedTrade:
    """One stay in both legs. The parts add up to the net result."""

    net_pnl_usd: float
    funding_usd: float
    price_gap_usd: float
    costs_usd: float
    liquidated: bool


def settings(proposal: Mapping[str, Any]) -> tuple[StrategyCandidate, ...]:
    grid = proposal["strategy"]["parameters"]
    names = sorted(grid)
    found = []
    for values in product(*(grid[name] for name in names)):
        parameters = tuple(zip(names, values))
        digest = sha256_json({"family": HEDGED, "parameters": dict(parameters)})
        found.append(
            StrategyCandidate(f"hf-{digest[:12]}", HEDGED, "POSITION", parameters, digest)
        )
    if len(found) != proposal["strategy"]["settings"]:
        raise HedgedFundingError("the number of settings differs from the plan")
    return tuple(found)


class CoinDays:
    """What is known about one coin at each daily close. Day n ends n days after the start."""

    def __init__(
        self, series: shared.SymbolSeries, prices: Mapping[int, Candle], rules: Mapping[str, Any]
    ):
        self.series, self.prices, self.rules = series, prices, rules
        self.first, self.window = series.candles[0].time_ms, int(rules["spot_volume_median_days"])
        self.times = [p.time_ms for p in series.funding]
        self.paid = [0.0, *accumulate(p.rate for p in series.funding)]
        self.volumes = [
            sum(s.close * s.volume for c in series.candles[i : i + DAY_BARS]
                if (s := prices.get(c.time_ms)))
            for i in range(0, len(series.candles), DAY_BARS)
        ]

    def yearly_rate(self, day: int, lookback: int) -> float | None:
        """Funding of the last days before this close, scaled to a year."""

        end = self.first + day * DAY_MS
        low, high = bisect_left(self.times, end - lookback * DAY_MS), bisect_left(self.times, end)
        if day < lookback or low == high:
            return None
        return (self.paid[high] - self.paid[low]) / lookback * 365

    def tradable(self, day: int) -> bool:
        last = self.series.candles[day * DAY_BARS - 1]
        price = self.prices.get(last.time_ms)
        if price is None or day < self.window:
            return False
        if abs(last.close / price.close - 1) > float(self.rules["maximum_price_gap_at_entry"]):
            return False
        volume = statistics.median(self.volumes[day - self.window : day])
        return volume >= float(self.rules["minimum_median_daily_spot_volume_usd"])


def hold_days(
    series: shared.SymbolSeries,
    candidate: StrategyCandidate,
    rules: Mapping[str, Any],
    *,
    spot: Spot,
) -> tuple[HoldDay, ...]:
    """Decide once a day, from funding and prices before the day's close only."""

    parameters = dict(candidate.parameters)
    coin = CoinDays(series, spot.get(series.symbol, {}), rules)
    output, holding = [], False
    for day in range(1, len(coin.volumes) + 1):
        if candidate.family == ALWAYS:
            holding = holding or coin.tradable(day)
        else:
            yearly = coin.yearly_rate(day, int(parameters["lookback_days"]))
            if yearly is None:
                holding = False
            elif holding:
                holding = yearly >= float(parameters["exit_yearly_rate"])
            else:
                holding = yearly >= float(parameters["entry_yearly_rate"]) and coin.tradable(day)
        if holding:
            output.append(HoldDay(series.symbol, coin.first + day * DAY_MS - STEP_MS))
    return tuple(output)


class _Account:
    """Both legs of one coin, valued at every step."""

    def __init__(self, cost: Mapping[str, float], rules: Mapping[str, Any]):
        self.equity = INITIAL_EQUITY_USD
        self.spot_cost = (float(cost["spot_fee"]) + float(cost["spot_slippage"])) / 10_000
        self.perp_cost = (float(cost["fee"]) + float(cost["slippage"])) / 10_000
        self.share = float(rules["spot_share_of_account"])
        self.usable_margin = float(rules["margin_share_lost_at_liquidation"])
        self.units = self.reference = self.margin = 0.0
        self.funding = self.gap = self.costs = 0.0
        self.trades: list[HedgedTrade] = []

    def _pay(self, units: float, spot: float, perp: float) -> None:
        cost = units * (spot * self.spot_cost + perp * self.perp_cost)
        self.equity -= cost
        self.costs += cost

    def _set_legs(self, spot: float, perp: float) -> None:
        self.units = self.equity * self.share / spot
        self.reference, self.margin = perp, self.equity - self.units * spot

    def open(self, spot: float, perp: float) -> None:
        self.funding = self.gap = self.costs = 0.0
        self._pay(self.equity * self.share / spot, spot, perp)
        self._set_legs(spot, perp)

    def rebalance(self, spot: float, perp: float) -> None:
        self._pay(abs(self.equity * self.share / spot - self.units), spot, perp)
        self._set_legs(spot, perp)

    def move(self, spot_change: float, perp_change: float) -> None:
        change = self.units * (spot_change - perp_change)
        self.equity += change
        self.gap += change

    def receive(self, rate: float, perp: float) -> None:
        amount = self.units * perp * rate
        self.equity += amount
        self.funding += amount

    def close(self, spot: float, perp: float, *, liquidated: bool = False) -> None:
        self._pay(self.units, spot, perp)
        self.units = 0.0
        self.trades.append(
            HedgedTrade(
                self.funding + self.gap - self.costs, self.funding, self.gap, self.costs, liquidated
            )
        )

    def is_liquidated(self, high: float) -> bool:
        return self.units * (high - self.reference) >= self.usable_margin * self.margin


def run_window(
    series: shared.SymbolSeries,
    plans: Sequence[HoldDay],
    *,
    start_ms: int,
    end_ms: int,
    cost: Mapping[str, float],
    maximum_holding_minutes: int,
    risk: RiskConfig,
    spot: Spot,
    rules: Mapping[str, Any],
) -> shared.WindowResult:
    """Run one coin's account from fresh capital. Both legs are closed at the window's end.

    `risk` and `maximum_holding_minutes` belong to the long-only engine. Here the plan's
    rules set the size of both legs, and a position ends by its funding rule.
    """

    first = (start_ms - series.candles[0].time_ms) // STEP_MS
    bars = series.candles[first : (end_ms - series.candles[0].time_ms) // STEP_MS]
    prices, hold = spot.get(series.symbol, {}), {p.signal_time_ms for p in plans}
    times = [p.time_ms for p in series.funding]
    account = _Account(cost, rules)
    drift_limit, patience = float(rules["rebalance_move"]), int(rules["missing_spot_bars"])
    discount = 1 - float(rules["missing_spot_exit_discount"])
    last_spot = last_perp = 0.0
    missing, held_bars, previous = 0, 0, account.equity
    returns, exposure = [], []
    for i, bar in enumerate(bars):
        price = prices.get(bar.time_ms)
        missing = 0 if price else missing + 1
        spot_open, spot_close = (price.open, price.close) if price else (last_spot, last_spot)
        if account.units:
            account.move(spot_open - last_spot, bar.open - last_perp)
            # A payment belongs to whoever held the position before that moment.
            low = bisect_right(times, bar.time_ms - STEP_MS)
            for point in series.funding[low : bisect_right(times, bar.time_ms)]:
                account.receive(point.rate, bar.open)
        wanted = i % DAY_BARS != 0 or bar.time_ms - STEP_MS in hold
        if account.units and missing >= patience:
            account.move(last_spot * (discount - 1), 0.0)
            account.close(last_spot * discount, bar.open)
        elif account.units and not wanted:
            account.close(spot_open, bar.open)
        elif account.units and abs(bar.open / account.reference - 1) >= drift_limit and price:
            account.rebalance(spot_open, bar.open)
        elif not account.units and i % DAY_BARS == 0 and wanted and price:
            account.open(spot_open, bar.open)
        if account.units:
            held_bars += 1
            if account.is_liquidated(bar.high):
                # The short leg loses its whole margin. The spot leg is sold at the close.
                lost = account.units * (bar.open - account.reference)
                rest = max(0.0, account.margin - lost) / account.units
                account.move(spot_close - spot_open, rest)
                account.close(spot_close, bar.high, liquidated=True)
            else:
                account.move(spot_close - spot_open, bar.close - bar.open)
        last_spot, last_perp = spot_close, bar.close
        if i == len(bars) - 1 and account.units:
            account.close(last_spot, last_perp)
        if account.equity <= 0:
            raise HedgedFundingError("simulated equity is not positive")
        if i % DAY_BARS == DAY_BARS - 1:
            returns.append(account.equity / previous - 1)
            exposure.append(held_bars / DAY_BARS * account.share)
            previous, held_bars = account.equity, 0
    return shared.WindowResult(
        return_pct=(account.equity / INITIAL_EQUITY_USD - 1) * 100,
        trade_count=len(account.trades),
        rejected_plans=(),
        daily_returns=tuple(returns),
        daily_exposure=tuple(exposure),
        trades=tuple(account.trades),
    )


def load_spot(
    client: sources.PionexHistory,
    data: Mapping[str, Any],
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[dict[str, dict[int, Candle]], list[dict[str, Any]], int]:
    """Read the spot candles of every planned coin. A gap stays a gap."""

    start, end = shared.utc_ms(data["start_utc"]), shared.utc_ms(data["end_exclusive_utc"])
    reader = sources._Reader(int(data["maximum_spot_requests"]), sleep)
    output, receipts = {}, []
    for symbol in data["symbols"]:
        name = symbol.removesuffix("_PERP")
        candles = sources._pages(
            lambda cursor, s=name: reader(
                lambda: client.get_klines(
                    s, data["source_interval"], limit=sources.PAGE, end_time_ms=cursor
                )
            ),
            start,
            end - STEP_MS,
            "time_ms",
        )
        valid, repaired, removed = sources.with_valid_range(
            candles, float(data["maximum_candle_range_error"])
        )
        output[symbol] = {c.time_ms: c for c in valid}
        receipts.append(
            {
                "symbol": name,
                "candles": len(candles),
                "candles_range_repaired": repaired,
                "candles_removed_as_invalid": removed,
                "first_time_ms": candles[0].time_ms if candles else None,
                "rows_sha256": sha256_json(
                    [[c.time_ms, c.open, c.high, c.low, c.close, c.volume] for c in candles]
                ),
            }
        )
    return output, receipts, reader.requests


def _parts(run: fixed._Run) -> dict[str, float]:
    """Where the result came from, as an average of the settings."""

    trades = [
        t for rows in run.windows.values() for fold in rows for w in fold for t in w.result.trades
    ]
    share = len(run.windows)
    return {
        "funding_usd": sum(t.funding_usd for t in trades) / share,
        "price_gap_usd": sum(t.price_gap_usd for t in trades) / share,
        "costs_usd": sum(t.costs_usd for t in trades) / share,
        "liquidations": sum(t.liquidated for t in trades) / share,
    }


def _judge(
    base: fixed._Run,
    stress: fixed._Run,
    always: fixed._Run,
    proposal: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
) -> dict[str, Any]:
    gates, policy = proposal["gates"], policy_from_dict(edge_policy)
    alpha = policy.alpha * float(gates["share_of_policy_alpha"])
    years = base.daily()
    daily = fixed._joined(years)
    returns = [panel._compound_pct(year) for year in years]
    trades = [base.trades(i) for i in range(len(base.folds))]
    coins = base.coins()
    breadth = panel._breadth(coins, gates["minimum_trades_per_judged_coin"])
    ranked = sorted(coins, key=lambda s: (-coins[s]["net_result_usd"], s))
    best = ranked[: gates["best_coins_removed"]]
    trimmed = panel._compound_pct(fixed._joined(base.daily(without=frozenset(best))))
    stressed = panel._compound_pct(fixed._joined(stress.daily()))
    total, control = panel._compound_pct(daily), panel._compound_pct(fixed._joined(always.daily()))
    bootstrap = stationary_bootstrap_mean_test(
        daily,
        samples=policy.bootstrap_samples,
        mean_block_length=policy.stationary_bootstrap_mean_block_length,
        seed=policy.deterministic_seed + 1,
    )
    drawdown = shared._drawdown_pct(daily)
    checks = {
        "profit_in_every_year": min(returns) > 0,
        "enough_trades_in_every_year": min(trades) >= gates["minimum_trades_per_year"],
        "enough_coins": breadth["coins_judged"] >= gates["minimum_judged_coins"],
        "most_coins_profit": breadth["share"] >= gates["minimum_share_of_coins_with_profit"],
        "profit_without_best_coins": trimmed > 0,
        "profit_after_stress_costs": stressed > 0,
        "mean_return_is_significant": bootstrap["p_value"] <= alpha,
        "better_than_always_hedged": total > control,
        "profit_exceeds_drawdown": total > drawdown,
    }
    return {
        "outcome": proposal["decision"]["best_possible_outcome"]
        if all(checks.values())
        else "REJECT",
        "checks": checks,
        "alpha_used": alpha,
        "year_return_pct": returns,
        "year_trades_per_setting": trades,
        "total_return_pct": total,
        "total_return_with_stress_costs_pct": stressed,
        "total_return_without_best_coins_pct": trimmed,
        "always_hedged_total_return_pct": control,
        "annualized_sharpe": fixed._sharpe(daily, proposal["decision"]["periods_per_year"]),
        "daily_drawdown_pct": drawdown,
        "average_exposure": statistics.fmean(
            value for i in range(len(base.folds)) for p in base.panels(i) for value in p.daily_exposure
        ),
        "result_parts": _parts(base),
        "bootstrap": bootstrap,
        "breadth": breadth,
        "best_coins": best,
        "by_coin": coins,
    }


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    spot: Spot,
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Test all settings together once, each with an equal share. Nothing is selected."""

    if not {item.symbol for item in series} <= set(proposal["data"]["symbols"]):
        raise HedgedFundingError("a coin is outside the plan")
    rules = proposal["rules"]
    edges = [shared.utc_ms(v) for v in proposal["partitions"]["year_boundaries_utc"]]
    folds = tuple(zip(edges, edges[1:]))
    coins = panel._until(panel.eligible_coins(series, proposal["eligibility"]), edges[-1])
    members = settings(proposal)
    always = StrategyCandidate("always-hedged", ALWAYS, "POSITION", (), sha256_json(ALWAYS))
    runner = panel._Runner(
        coins,
        proposal,
        shared.risk_from_config(strategy_config),
        panel.Strategies(
            (*members, always),
            frozenset(),
            partial(hold_days, spot=spot),
            lambda candidate, rules: 0,
            partial(run_window, spot=spot, rules=rules),
        ),
    )
    plans = {c.candidate_id: runner.plans(c) for c in (*members, always)}
    base = fixed._Run(runner, members, plans, folds, "base")
    stress = fixed._Run(runner, members, plans, folds, "stress")
    control = fixed._Run(runner, (always,), plans, folds, "base")
    result = _judge(base, stress, control, proposal, edge_policy)
    return {
        "schema": "qookey-hedged-funding-report-v0.1",
        "provider": proposal["data"]["provider"],
        "coverage": {
            "coins_with_candles": len({item.symbol for item in series}),
            "coins_with_spot_candles": sum(bool(rows) for rows in spot.values()),
            "eligible_by_year": [panel._coverage(coins, *fold) for fold in folds],
        },
        "settings": {c.candidate_id: dict(c.parameters) for c in members},
        "setting_year_return_pct": {
            key: [panel.combine(w, panel._days(*f)).return_pct for w, f in zip(rows, folds)]
            for key, rows in base.windows.items()
        },
        "result": result,
        "outcome": result["outcome"],
        "authority": {name: False for name in proposal["authority"]},
    }
