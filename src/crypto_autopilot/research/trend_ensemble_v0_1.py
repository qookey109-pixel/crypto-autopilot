"""Follow trends of nine lengths and let a winner run until its trailing stop.

Every trend rule tested before sold at a fixed profit target. This published method has no
target. It buys a new highest close, raises a stop behind the price, and gives a calm coin more
money than a wild one. It uses earlier years and every coin that Binance listed then. The
result is never presented as a Pionex result.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from crypto_autopilot.research import coin_rotation_v0_1 as rotation
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.daily_breakout_earlier_years_v0_1 import (
    _sharpe,
    split_at_redenominations,
)
from crypto_autopilot.strategy_edge_validation import (
    policy_from_dict,
    stationary_bootstrap_mean_test,
)

DAY_MS, DAY_BARS = panel.DAY_MS, panel.DAY_BARS
Weights = rotation.Weights


class TrendEnsembleError(ValueError):
    pass


def trend_days(closes: Sequence[float], lookback: int) -> list[bool]:
    """Whether a trend of this length is held at each day's open. Only earlier closes count.

    The last value belongs to the day after the last close.
    """

    output, held, stop = [False], False, 0.0
    for today, close in enumerate(closes):
        window = closes[max(0, today - lookback + 1) : today + 1]
        middle = (max(window) + min(window)) / 2
        if held:
            held, stop = close >= stop, max(stop, middle)
        elif today >= lookback and close > max(closes[today - lookback : today]):
            held, stop = True, middle
        output.append(held)
    return output


def sizes(closes: Sequence[float], rules: Mapping[str, Any]) -> list[float]:
    """The share of a coin's money that gives it the target volatility, at each day's open."""

    days, target = int(rules["volatility_days"]), float(rules["target_yearly_volatility"])
    moves = [b / a - 1 for a, b in zip(closes, closes[1:])]
    output = []
    for day in range(len(closes) + 1):
        if day <= days:
            output.append(0.0)
            continue
        spread = statistics.stdev(moves[day - 1 - days : day - 1]) * math.sqrt(365)
        most = float(rules["maximum_share"])
        output.append(min(most, target / spread) if spread else most)
    return output


class Lane(rotation.Lane):
    """One unbroken stretch of one coin with its trends, its size and its trading volume."""

    def __init__(self, coin: panel.Coin, rules: Mapping[str, Any], volume_days: int):
        super().__init__(coin)
        self.trends = {n: trend_days(self.closes, n) for n in rules["lookback_days"]}
        self.sizes = sizes(self.closes, rules)
        candles = coin.series.candles
        money = [
            sum(c.close * c.volume for c in candles[i : i + DAY_BARS])
            for i in range(0, len(candles), DAY_BARS)
        ]
        self.volume = {
            month: statistics.median(money[day - volume_days : day])
            for month in self.months
            if (day := month // DAY_MS - self.first) >= volume_days
        }


class Market:
    """The busiest coins of each month, and the weights of the strategy and its control."""

    def __init__(self, coins: Sequence[Lane], rules: Mapping[str, Any], days: range):
        self.lanes, self.rules, self.days = tuple(coins), rules, days
        self.places = int(rules["coins"])
        self.open: dict[int, list[int]] = {}
        chosen: dict[int, list[int]] = {}
        for day in days:
            month = panel.month_start(day * DAY_MS)
            if month not in chosen:
                rows = sorted(
                    (-lane.volume[month], lane.symbol, i)
                    for i, lane in enumerate(self.lanes)
                    if month in lane.volume and lane.trades_on(day)
                )
                chosen[month] = [i for _, _, i in rows[: self.places]]
            self.open[day] = [i for i in chosen[month] if self.lanes[i].trades_on(day)]

    def _weights(self, share: Callable[[Lane, int], float]) -> list[Weights]:
        output = []
        for day in self.days:
            row = {}
            for i in self.open[day]:
                lane = self.lanes[i]
                at = day - lane.first
                weight = share(lane, at) * lane.sizes[at] / self.places
                if weight:
                    row[i] = weight
            output.append(row)
        return output

    def trend(self, lookbacks: Sequence[int]) -> list[Weights]:
        """Each length holds an equal part of a coin's money."""

        return self._weights(lambda lane, at: statistics.fmean(lane.trends[n][at] for n in lookbacks))

    def always(self) -> list[Weights]:
        """The control: the same coins and sizes, held whatever the trend is."""

        return self._weights(lambda lane, at: 1.0)


def _gross(market: Market, rows: Sequence[Weights]) -> list[float]:
    """Price change and funding of these weights on each day, without costs."""

    return [
        sum(w * market.lanes[i].gain(day) for i, w in row.items())
        for day, row in zip(market.days, rows, strict=True)
    ]


def _exposure(rows: Sequence[Weights]) -> list[float]:
    return [sum(row.values()) for row in rows]


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Test the joined account once. The single lengths are shown, but none is selected."""

    data, rules, limits = proposal["data"], proposal["rules"], proposal["limits"]
    lookbacks = proposal["strategy"]["parameters"]["lookback_days"]
    if len(lookbacks) != proposal["strategy"]["settings"]:
        raise TrendEnsembleError("the settings differ from the plan")
    if not {item.symbol for item in series} <= {c["symbol"] for c in data["coins"]}:
        raise TrendEnsembleError("a coin is outside the plan")
    edges = [shared.utc_ms(v) for v in proposal["partitions"]["year_boundaries_utc"]]
    folds = tuple(zip(edges, edges[1:]))
    if any(item.candles[-1].time_ms >= edges[-1] for item in series):
        raise TrendEnsembleError("later years must not be read")
    parts = split_at_redenominations(series, float(data["maximum_open_to_previous_close_ratio"]))
    volume_days = int(proposal["eligibility"]["volume_median_days"])
    lane_rules = {**rules, "lookback_days": lookbacks}
    coins = [
        Lane(coin, lane_rules, volume_days)
        for coin in panel.eligible_coins(parts, proposal["eligibility"])
    ]
    days = range(edges[0] // DAY_MS, edges[-1] // DAY_MS)
    costs, band = proposal["costs_bps_per_side"], float(rules["smallest_change_of_a_position"])
    periods = proposal["decision"]["periods_per_year"]

    def years(daily: Sequence[float]) -> list[float]:
        return [
            panel._compound_pct(daily[(a - edges[0]) // DAY_MS : (b - edges[0]) // DAY_MS])
            for a, b in folds
        ]

    def run(market: Market, rows: Sequence[Weights], cost: str = "base") -> rotation.Result:
        return rotation.run_account(market, rows, costs[cost], band=band)

    market = Market(coins, rules, days)
    targets = market.trend(lookbacks)
    result, always = run(market, targets), market.always()
    control = run(market, always)
    single = {n: run(market, market.trend([n])) for n in lookbacks}
    by_coin = dict(sorted(result.by_coin.items()))
    best = sorted(by_coin, key=lambda s: (-by_coin[s], s))[
        : proposal["gates"]["best_coins_removed"]
    ]
    fewer = Market([x for x in coins if x.symbol not in best], rules, days)
    without_best = panel._compound_pct(run(fewer, fewer.trend(lookbacks)).daily)
    stressed = panel._compound_pct(run(market, targets, "stress").daily)

    policy = policy_from_dict(edge_policy)
    alpha = policy.alpha / proposal["strategy"]["versions_on_these_years"]
    bootstrap = stationary_bootstrap_mean_test(
        result.daily,
        samples=policy.bootstrap_samples,
        mean_block_length=policy.stationary_bootstrap_mean_block_length,
        seed=policy.deterministic_seed + 1,
    )
    held, possible = _exposure(targets), _exposure(always)
    share = sum(held) / sum(possible) if any(possible) else 0.0
    timing = stationary_bootstrap_mean_test(
        [
            ours - share * theirs
            for ours, theirs in zip(_gross(market, targets), _gross(market, always), strict=True)
        ],
        samples=policy.bootstrap_samples,
        mean_block_length=policy.stationary_bootstrap_mean_block_length,
        seed=policy.deterministic_seed + 3,
    )
    total, drawdown = panel._compound_pct(result.daily), shared._drawdown_pct(result.daily)
    sharpe, control_sharpe = _sharpe(result.daily, periods), _sharpe(control.daily, periods)
    returns = years(result.daily)
    checks = {
        "profit_in_every_year": min(returns) > 0,
        "enough_coins": len(by_coin) >= limits["minimum_held_coins_in_total"],
        "profit_without_best_coins": without_best > 0,
        "profit_after_stress_costs": stressed > 0,
        "mean_return_is_significant": bootstrap["p_value"] <= alpha,
        "timing_is_significant": timing["p_value"] <= alpha,
        "better_sharpe_than_always_held": sharpe > control_sharpe,
        "profit_exceeds_drawdown": total > drawdown,
    }
    outcome = proposal["strategy"]["outcome_if_passed"] if all(checks.values()) else "REJECT"
    return {
        "schema": "qookey-trend-ensemble-report-v0.1",
        "provider": data["provider"],
        "relabeled_as_pionex": False,
        "coverage": {
            "coins_with_candles": len({item.symbol for item in series}),
            "splits_at_a_new_price_unit": len(parts) - len(series),
            "coins_per_day": rotation._coverage(market),
        },
        "settings": {f"trend-{n}d": {"lookback_days": n} for n in lookbacks},
        "setting_year_return_pct": {f"trend-{n}d": years(single[n].daily) for n in lookbacks},
        "result": {
            "outcome": outcome,
            "checks": checks,
            "alpha_used": alpha,
            "year_return_pct": returns,
            "year_buy_and_hold_return_pct": years(rotation._every_coin_all_the_time(market)),
            "total_return_pct": total,
            "total_return_with_stress_costs_pct": stressed,
            "total_return_without_best_coins_pct": without_best,
            "annualized_sharpe": sharpe,
            "daily_drawdown_pct": drawdown,
            "worst_day_pct": 100 * min(result.daily),
            "always_held": {
                "year_return_pct": years(control.daily),
                "total_return_pct": panel._compound_pct(control.daily),
                "annualized_sharpe": control_sharpe,
                "daily_drawdown_pct": shared._drawdown_pct(control.daily),
            },
            "average_exposure": statistics.fmean(held),
            "largest_exposure": max(held),
            "average_yearly_turnover": result.turnover / len(folds),
            # Sums of daily returns, so they add up to the mean daily return times the days.
            "result_parts_pct": {name: 100 * value for name, value in result.parts.items()},
            "bootstrap": bootstrap,
            "timing": {"share_of_the_control": share, **timing},
            "coins_held": len(by_coin),
            "best_coins": best,
            "contribution_by_coin": by_coin,
        },
        "outcome": outcome,
        "authority": {name: False for name in proposal["authority"]},
    }
