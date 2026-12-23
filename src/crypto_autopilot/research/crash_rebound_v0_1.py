"""Buy a coin right after it lost 4 percent within half an hour, and sell it a day later.

A sudden fall forces traders with borrowed money to sell at any price. A public study of
Binance perpetuals finds that such coins recover part of the fall within a day. This plan tests
that rule once on every coin that Binance listed, those that disappeared included, with dearer
entries than in the study. The result is never presented as a Pionex result.
"""

from __future__ import annotations

import random
import statistics
from array import array
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import coin_rotation_v0_1 as rotation
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.daily_breakout_earlier_years_v0_1 import (
    _sharpe,
    split_at_redenominations,
)
from crypto_autopilot.research.new_listing_short_v0_1 import _certainty, _month
from crypto_autopilot.strategy_edge_validation import (
    policy_from_dict,
    stationary_bootstrap_mean_test,
)

HALF_MS = 30 * 60_000
DAY_MS = panel.DAY_MS
DAY_HALVES = DAY_MS // HALF_MS


class CrashReboundError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Setting:
    setting_id: str
    drop: float
    holding_hours: int
    places: int


def settings(proposal: Mapping[str, Any]) -> tuple[Setting, ...]:
    grid = proposal["strategy"]["parameters"]
    names = {"drop", "holding_hours", "places"}
    if set(grid) != names or any(len(values) != 1 for values in grid.values()):
        raise CrashReboundError("the settings differ from the plan")
    parameters = {name: values[0] for name, values in grid.items()}
    digest = sha256_json({"family": "crash_rebound", "parameters": parameters})
    return (Setting(f"cb-{digest[:12]}", **parameters),)


class Lane(rotation.Lane):
    """One unbroken stretch of one coin in half hours. Half hours count from 1970."""

    def __init__(self, coin: panel.Coin):
        super().__init__(coin)
        candles = coin.series.candles
        self.start = candles[0].time_ms // HALF_MS
        self.half_opens, self.half_closes = array("d"), array("d")
        for candle in candles:
            self.half_opens.extend(candle.opens)
            self.half_closes.extend(candle.closes)
        self.end = self.start + len(self.half_opens)
        points = coin.series.funding
        self.rates: dict[int, float] = {}
        for time, point in zip(rotation.payment_times(points), points, strict=True):
            half = -(-time // HALF_MS)  # A payment between two opens counts at the later one.
            self.rates[half] = self.rates.get(half, 0.0) + point.rate

    def price(self, half: int) -> float:
        """The open of this half hour, or the last close when the coin has stopped."""

        if half < self.end:
            return self.half_opens[half - self.start]
        return self.half_closes[-1]

    def crashes(self, setting: Setting) -> list[int]:
        """The opens after a half hour that closed at least `drop` below the one before.

        Only the first crash of a coin within the holding time counts, traded or not.
        """

        wait = setting.holding_hours * 2
        found: list[int] = []
        closes, floor = self.half_closes, 1 - setting.drop
        for i in range(1, len(closes) - 1):
            if closes[i] <= closes[i - 1] * floor:
                half = self.start + i + 1
                if not found or half >= found[-1] + wait:
                    found.append(half)
        return found


@dataclass(frozen=True, slots=True)
class Trade:
    lane: int
    entry: int
    exit: int
    share: float
    result: float  # In parts of the account at the entry, after all costs.


@dataclass(frozen=True, slots=True)
class Account:
    daily: tuple[float, ...]
    exposure: tuple[float, ...]
    trades: tuple[Trade, ...]
    parts: dict[str, float]
    largest_fall_pct: float


@dataclass(slots=True)
class _Position:
    lane: int
    entry: int
    exit: int
    share: float
    units: float
    equity: float
    paid: float
    received: float = 0.0


def entries(
    lanes: Sequence[Lane], setting: Setting, days: range
) -> dict[int, list[int]]:
    """The coins to buy at each open. A coin must be eligible in the month of the entry."""

    found: dict[int, list[int]] = {}
    for i, lane in enumerate(lanes):
        for half in lane.crashes(setting):
            day = half // DAY_HALVES
            if day in days and lane.trades_on(day):
                found.setdefault(half, []).append(i)
    return found


def run_account(
    lanes: Sequence[Lane],
    bought: Mapping[int, Sequence[int]],
    setting: Setting,
    days: range,
    cost: Mapping[str, float],
    entry_slippage_multiple: float,
) -> Account:
    """One account with a fixed number of places. Nothing is borrowed.

    A coin gets one place. When more coins crash at once than places are free, they share the
    free places equally, so no name or later information decides.
    """

    fee, slip = float(cost["fee"]) / 10_000, float(cost["slippage"]) / 10_000
    entry_slip = slip * entry_slippage_multiple
    stop = days.stop * DAY_HALVES
    cash, held, trades = 1.0, [], []
    parts = dict.fromkeys(("price", "funding", "fees", "slippage"), 0.0)
    daily, exposure = [], []
    equity = before = peak = 1.0
    fall = 0.0

    def sell(p: _Position, half: int) -> None:
        nonlocal cash
        value = p.units * lanes[p.lane].price(half)
        cash += value * (1 - fee - slip)
        spent = p.share * p.equity
        parts["price"] += (value - spent) / p.equity
        parts["funding"] += p.received / p.equity
        parts["fees"] -= (value + spent) * fee / p.equity
        parts["slippage"] -= (value * slip + spent * entry_slip) / p.equity
        gained = value * (1 - fee - slip) + p.received - p.paid
        trades.append(Trade(p.lane, p.entry, half, p.share, gained / p.equity))

    for day in days:
        in_use = 0.0
        for half in range(day * DAY_HALVES, (day + 1) * DAY_HALVES):
            if held:
                for p in held:
                    lane = lanes[p.lane]
                    rate = lane.rates.get(half)
                    # A payment at the moment of a trade belongs to the holder before it.
                    if rate and half < lane.end:
                        paid = rate * p.units * lane.price(half)
                        cash -= paid
                        p.received -= paid
                for p in held:
                    if p.exit <= half:
                        sell(p, half)
                held = [p for p in held if p.exit > half]
            chosen = bought.get(half, ())
            if chosen:
                equity = cash + sum(p.units * lanes[p.lane].price(half) for p in held)
                free = 1 - sum(p.share for p in held)
                share = min(1 / setting.places, free / len(chosen))
                for i in chosen if share > 1e-9 else ():
                    spent = share * equity
                    paid = spent * (1 + fee + entry_slip)
                    cash -= paid
                    held.append(_Position(
                        lane=i, entry=half,
                        exit=min(half + setting.holding_hours * 2, lanes[i].end, stop),
                        share=share, units=spent / lanes[i].price(half), equity=equity, paid=paid,
                    ))
            if held:
                in_use += sum(p.share for p in held)
                equity = cash + sum(p.units * lanes[p.lane].price(half + 1) for p in held)
            else:
                equity = cash
            peak = max(peak, equity)
            fall = max(fall, 1 - equity / peak)
        if day == days.stop - 1:
            for p in held:
                sell(p, stop)
            equity = cash
        daily.append(equity / before - 1)
        exposure.append(in_use / DAY_HALVES)
        before = equity
    return Account(tuple(daily), tuple(exposure), tuple(trades), parts, 100 * fall)


def moment_test(
    lanes: Sequence[Lane], trades: Sequence[Trade], *, samples: int, seed: int
) -> dict[str, Any]:
    """Move all trades of one day to another moment of the same month, together.

    Coins that crash together stay together, and every trade keeps its coin and its size, so
    only the link to the crash is lost. A moment whose holding time would contain the crash
    itself is not drawn, because a purchase just before a known fall is no fair comparison.
    Prices swing more after a crash than at other times, and a wide spread alone would look like
    skill. The test therefore compares how certain the average month is, not how large. Costs
    are left out on both sides.
    """

    def value(trade: Trade, moved: int) -> float:
        lane = lanes[trade.lane]
        start = trade.entry + moved
        if not lane.start <= start < lane.end:
            return 0.0
        end = min(start + trade.exit - trade.entry, lane.end)
        return trade.share * (lane.price(end) / lane.price(start) - 1)

    days: dict[int, list[Trade]] = {}
    for trade in trades:
        days.setdefault(trade.entry // DAY_HALVES, []).append(trade)
    observed: dict[str, float] = {}
    choices = []
    for day, rows in sorted(days.items()):
        month = _month(day)
        observed[month] = observed.get(month, 0.0) + sum(value(t, 0) for t in rows)
        first = panel.month_start(day * DAY_MS) // HALF_MS
        after = panel._next_month(day * DAY_MS) // HALF_MS
        start, last = min(t.entry for t in rows), max(t.entry for t in rows)
        longest = max(t.exit - t.entry for t in rows)
        moves = [
            *range(first - start, start - last - longest), *range(0, after - last)
        ]
        choices.append((month, rows, moves))
    certainty = _certainty(observed)
    rng, at_least, drawn = random.Random(seed), 0, []
    for _ in range(samples):
        totals: dict[str, float] = {}
        for month, rows, moves in choices:
            moved = rng.choice(moves)
            totals[month] = totals.get(month, 0.0) + sum(value(t, moved) for t in rows)
        drawn.append(sum(totals.values()))
        at_least += _certainty(totals) >= certainty
    count = len(trades) or 1
    return {
        "method": "certainty_of_the_same_trades_at_random_moments_of_the_same_month",
        "observed_average_gain_per_trade_in_account_pct": 100 * sum(observed.values()) / count,
        "random_average_gain_per_trade_in_account_pct": 100 * statistics.fmean(drawn) / count,
        "observed_certainty": certainty,
        "p_value": (at_least + 1) / (samples + 1),
        "samples": samples,
    }


def _trades_by_year(trades: Sequence[Trade], edges: Sequence[int]) -> list[dict[str, Any]]:
    output = []
    for start, end in zip(edges, edges[1:]):
        rows = [t for t in trades if start <= t.entry * HALF_MS < end]
        gains = [100 * t.result / t.share for t in rows]
        output.append({
            "trades": len(rows),
            "average_result_pct": statistics.fmean(gains) if rows else None,
            "median_result_pct": statistics.median(gains) if rows else None,
            "share_with_profit": statistics.fmean(g > 0 for g in gains) if rows else None,
        })
    return output


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Test the purchase after a crash once. Nothing is selected from the result."""

    data, limits, costs = proposal["data"], proposal["limits"], proposal["costs_bps_per_side"]
    if not {item.symbol for item in series} <= {c["symbol"] for c in data["coins"]}:
        raise CrashReboundError("a coin is outside the plan")
    edges = [shared.utc_ms(v) for v in proposal["partitions"]["year_boundaries_utc"]]
    if any(item.candles[-1].time_ms >= edges[-1] for item in series):
        raise CrashReboundError("later years must not be read")
    parts = split_at_redenominations(series, float(data["maximum_open_to_previous_close_ratio"]))
    lanes = [Lane(coin) for coin in panel.eligible_coins(parts, proposal["eligibility"])]
    days = range(edges[0] // DAY_MS, edges[-1] // DAY_MS)
    (setting,) = settings(proposal)
    multiple = float(proposal["rules"]["entry_slippage_multiple"])
    periods = proposal["decision"]["periods_per_year"]

    def run(chosen: Sequence[Lane], cost: str = "base") -> Account:
        return run_account(
            chosen, entries(chosen, setting, days), setting, days, costs[cost], multiple
        )

    def years(daily: Sequence[float]) -> list[float]:
        return [
            panel._compound_pct(daily[(a - edges[0]) // DAY_MS : (b - edges[0]) // DAY_MS])
            for a, b in zip(edges, edges[1:])
        ]

    account = run(lanes)
    by_coin: dict[str, float] = {}
    for trade in account.trades:
        symbol = lanes[trade.lane].symbol
        by_coin[symbol] = by_coin.get(symbol, 0.0) + trade.result
    best = sorted(by_coin, key=lambda s: (-by_coin[s], s))[
        : proposal["gates"]["best_coins_removed"]
    ]
    without_best = panel._compound_pct(run([x for x in lanes if x.symbol not in best]).daily)
    stressed = panel._compound_pct(run(lanes, "stress").daily)
    market = rotation.Market(lanes, {"days_to_replace_the_portfolio": 1}, days)
    every_coin = rotation._every_coin_all_the_time(market)

    policy = policy_from_dict(edge_policy)
    alpha = policy.alpha / proposal["strategy"]["versions_on_these_years"]
    bootstrap = stationary_bootstrap_mean_test(
        account.daily,
        samples=policy.bootstrap_samples,
        mean_block_length=policy.stationary_bootstrap_mean_block_length,
        seed=policy.deterministic_seed + 1,
    )
    moment = moment_test(
        lanes, account.trades, samples=policy.permutation_samples,
        seed=policy.deterministic_seed + 3,
    )
    total, drawdown = panel._compound_pct(account.daily), shared._drawdown_pct(account.daily)
    sharpe, market_sharpe = _sharpe(account.daily, periods), _sharpe(every_coin, periods)
    returns, traded = years(account.daily), _trades_by_year(account.trades, edges)
    checks = {
        "profit_in_every_year": min(returns) > 0,
        "enough_coins": len(by_coin) >= limits["minimum_held_coins_in_total"],
        "profit_without_best_coins": without_best > 0,
        "profit_after_stress_costs": stressed > 0,
        "mean_return_is_significant": bootstrap["p_value"] <= alpha,
        "moment_is_significant": moment["p_value"] <= alpha,
        "better_sharpe_than_always_held": sharpe is not None and sharpe > (market_sharpe or 0.0),
        "profit_exceeds_drawdown": total > drawdown,
    }
    outcome = proposal["strategy"]["outcome_if_passed"] if all(checks.values()) else "REJECT"
    return {
        "schema": "qookey-crash-rebound-report-v0.1",
        "provider": data["provider"],
        "relabeled_as_pionex": False,
        "coverage": {
            "coins_with_candles": len({item.symbol for item in series}),
            "splits_at_a_new_price_unit": len(parts) - len(series),
            "eligible_coins_per_day": rotation._coverage(market),
        },
        "settings": {
            setting.setting_id: {
                "drop": setting.drop, "holding_hours": setting.holding_hours,
                "places": setting.places,
            }
        },
        "setting_year_return_pct": {setting.setting_id: returns},
        "result": {
            "outcome": outcome,
            "checks": checks,
            "alpha_used": alpha,
            "year_return_pct": returns,
            "year_buy_and_hold_return_pct": years(every_coin),
            "year_trades": traded,
            "total_return_pct": total,
            "total_return_with_stress_costs_pct": stressed,
            "total_return_without_best_coins_pct": without_best,
            "annualized_sharpe": sharpe,
            "always_held_sharpe": market_sharpe,
            "daily_drawdown_pct": drawdown,
            "half_hour_drawdown_pct": account.largest_fall_pct,
            "worst_day_pct": 100 * min(account.daily),
            "average_exposure": statistics.fmean(account.exposure),
            "largest_daily_exposure": max(account.exposure),
            "share_of_days_without_a_position": statistics.fmean(
                value == 0 for value in account.exposure
            ),
            # Sums over all trades, each in parts of the account at its entry.
            "result_parts_pct": {name: 100 * value for name, value in account.parts.items()},
            "bootstrap": bootstrap,
            "moment": moment,
            "coins_held": len(by_coin),
            "best_coins": best,
            "contribution_by_coin": dict(sorted(by_coin.items())),
        },
        "outcome": outcome,
        "authority": {name: False for name in proposal["authority"]},
    }
