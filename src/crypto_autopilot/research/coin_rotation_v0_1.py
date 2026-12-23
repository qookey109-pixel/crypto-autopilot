"""Coin rotation on Pionex: hold the coins that rose most, and only while Bitcoin rises.

Earlier plans judged each coin by its own chart. This one ranks all eligible coins against
each other. The single-coin engine cannot do that, so this module keeps one account that holds
many coins. Every decision uses closed days only and is filled at the next open.
"""

from __future__ import annotations

import random
import statistics
from bisect import bisect_right
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from itertools import product
from typing import Any

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.lineage import sha256_json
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
Weights = Mapping[int, float]


class CoinRotationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Setting:
    setting_id: str
    lookback_days: int
    top_share: float
    market_average_days: int


def settings(proposal: Mapping[str, Any]) -> tuple[Setting, ...]:
    grid = proposal["strategy"]["parameters"]
    names = ("lookback_days", "top_share", "market_average_days")
    found = []
    for values in product(*(grid[name] for name in names)):
        parameters = dict(zip(names, values))
        digest = sha256_json({"family": "coin_rotation", "parameters": parameters})
        found.append(Setting(f"cr-{digest[:12]}", **parameters))
    if set(grid) != set(names) or len(found) != proposal["strategy"]["settings"]:
        raise CoinRotationError("the settings differ from the plan")
    return tuple(found)


def payment_times(funding: Sequence[FundingPoint]) -> list[int]:
    """The minute of each payment. The Binance archives add a few milliseconds to some.

    Otherwise a position opened at midnight would receive the payment of that same moment.
    """

    minute = 60_000
    return [(point.time_ms + minute // 2) // minute * minute for point in funding]


class Lane:
    """One unbroken stretch of one coin, as daily numbers. Days count from 1970."""

    def __init__(self, coin: panel.Coin):
        candles, funding = coin.series.candles, coin.series.funding
        self.symbol, self.months = coin.series.symbol, coin.months
        self.first = candles[0].time_ms // DAY_MS
        opens = [candles[i].open for i in range(0, len(candles), DAY_BARS)]
        self.closes = [candles[i].close for i in range(DAY_BARS - 1, len(candles), DAY_BARS)]
        self.after = self.first + len(self.closes)
        following = [*opens[1:], self.closes[-1]]
        times = payment_times(funding)
        self.moves, self.funding = [], []
        for i, (start, end) in enumerate(zip(opens, following)):
            begin = (self.first + i) * DAY_MS
            paid = 0.0
            # A payment at the moment of a purchase belongs to the holder before it.
            due = slice(bisect_right(times, begin), bisect_right(times, begin + DAY_MS))
            for time, point in zip(times[due], funding[due]):
                bar = (time - candles[0].time_ms) // panel.STEP_MS
                price = candles[bar].open if bar < len(candles) else end
                paid += point.rate * price
            self.moves.append(end / start - 1)
            self.funding.append(-paid / start)

    def trades_on(self, day: int) -> bool:
        return self.first <= day < self.after and panel.month_start(day * DAY_MS) in self.months

    def gain(self, day: int) -> float:
        """Price change and funding from this day's open to the next, for a long position."""

        return self.moves[day - self.first] + self.funding[day - self.first]

    def score(self, day: int, lookback: int) -> float | None:
        """Return over the last closed days, known at this day's open."""

        last = day - 1 - self.first
        if last - lookback < 0:
            return None
        return self.closes[last] / self.closes[last - lookback] - 1


def lanes(coins: Sequence[panel.Coin]) -> tuple[Lane, ...]:
    return tuple(Lane(coin) for coin in coins)


def rising_days(series: Sequence[shared.SymbolSeries], symbol: str, average: int) -> frozenset[int]:
    """Days that open after a close above the average of the last closes, that close included."""

    found = set()
    for item in series:
        if item.symbol != symbol:
            continue
        first = item.candles[0].time_ms // DAY_MS
        closes = [item.candles[i].close for i in range(DAY_BARS - 1, len(item.candles), DAY_BARS)]
        for i in range(average - 1, len(closes)):
            if closes[i] > statistics.fmean(closes[i - average + 1 : i + 1]):
                found.add(first + i + 1)
    return frozenset(found)


class Market:
    """The coins that may be held on each day, and the picks of each day."""

    def __init__(self, coins: Sequence[Lane], rules: Mapping[str, Any], days: range):
        self.lanes, self.rules, self.days = tuple(coins), rules, days
        self.parts = int(rules["days_to_replace_the_portfolio"])
        self.open = {
            day: [i for i, lane in enumerate(self.lanes) if lane.trades_on(day)]
            for day in range(days.start - self.parts + 1, days.stop)
        }

    def ranked(self, day: int, lookback: int) -> tuple[int, ...]:
        """All coins at this day's open, the strongest first. Ties go to the first name."""

        rows = [
            (-score, self.lanes[i].symbol, i)
            for i in self.open[day]
            if (score := self.lanes[i].score(day, lookback)) is not None
        ]
        if len(rows) < int(self.rules["minimum_ranked_coins"]):
            return ()
        return tuple(i for _, _, i in sorted(rows))

    def count(self, ranked: Sequence[int], share: float) -> int:
        return max(int(self.rules["minimum_held_coins"]), round(share * len(ranked)))

    def picks(self, day: int, lookback: int, share: float) -> tuple[int, ...]:
        """The strongest coins at this day's open."""

        ranked = self.ranked(day, lookback)
        return ranked[: self.count(ranked, share)]

    def _spread(self, picks: Callable[[int], Sequence[int]], rising: frozenset[int]) -> list[Weights]:
        """Each picked coin gets an equal share."""

        def equal(day: int) -> Weights:
            chosen = picks(day)
            return dict.fromkeys(chosen, 1 / len(chosen)) if chosen else {}

        return self.spread(equal, rising)

    def spread(self, shares: Callable[[int], Weights], rising: frozenset[int]) -> list[Weights]:
        """Each day replaces one part of the portfolio, so no weekday is chosen."""

        made = {day: shares(day) for day in self.open}
        output = []
        for day in self.days:
            weights: dict[int, float] = {}
            if day in rising:
                may_hold = set(self.open[day])
                for chosen in (made[day - k] for k in range(self.parts)):
                    for i, share in chosen.items():
                        if i in may_hold:
                            weights[i] = weights.get(i, 0.0) + share / self.parts
            output.append(weights)
        return output

    def rotation(self, setting: Setting, rising: frozenset[int]) -> list[Weights]:
        return self._spread(
            lambda day: self.picks(day, setting.lookback_days, setting.top_share), rising
        )

    def every_coin(self, rising: frozenset[int]) -> list[Weights]:
        """The control: the same account and market rule without a ranking."""

        fewest = int(self.rules["minimum_ranked_coins"])
        return self._spread(
            lambda day: self.open[day] if len(self.open[day]) >= fewest else (), rising
        )


@dataclass(frozen=True, slots=True)
class Result:
    daily: tuple[float, ...]
    turnover: float
    by_coin: dict[str, float]
    parts: dict[str, float]


def run_account(
    market: Market, targets: Sequence[Weights], cost: Mapping[str, float], *, band: float = 0.0
) -> Result:
    """Trade to the target weights at every open and pay costs on the traded amount.

    A negative weight is a short position. A position stays as it is while the change that its
    target asks for is at most `band` of that target. A position without a target always ends.
    """

    fee, slippage = float(cost["fee"]) / 10_000, float(cost["slippage"]) / 10_000
    rate = fee + slippage
    held: dict[int, float] = {}
    daily, turnover, by_coin = [], 0.0, {}
    price = funding = 0.0
    for day, target in zip(market.days, targets, strict=True):
        total = 0.0
        if band:
            target = {
                i: held[i] if i in held and abs(w - held[i]) <= band * abs(w) else w
                for i, w in target.items()
            }
        for i in sorted(held.keys() | target.keys()):
            traded = abs(target.get(i, 0.0) - held.get(i, 0.0))
            weight = target.get(i, 0.0)
            result = -traded * rate
            if weight:
                lane = market.lanes[i]
                result += weight * lane.gain(day)
                price += weight * lane.moves[day - lane.first]
                funding += weight * lane.funding[day - lane.first]
            turnover += traded
            total += result
            symbol = market.lanes[i].symbol
            by_coin[symbol] = by_coin.get(symbol, 0.0) + result
        if total <= -1:
            raise CoinRotationError("simulated equity is not positive")
        held = {i: w * (1 + market.lanes[i].gain(day)) / (1 + total) for i, w in target.items()}
        daily.append(total)
    if daily:  # Every position is closed at the end.
        closed = sum(map(abs, held.values()))
        daily[-1] -= closed * rate
        turnover += closed
        for i, weight in held.items():
            by_coin[market.lanes[i].symbol] -= abs(weight) * rate
    parts = {
        "price": price,
        "funding": funding,
        "fees": -turnover * fee,
        "slippage": -turnover * slippage,
    }
    return Result(tuple(daily), turnover, by_coin, parts)


def _mean(rows: Sequence[Sequence[float]]) -> tuple[float, ...]:
    return tuple(statistics.fmean(values) for values in zip(*rows, strict=True))


def _average_weights(rows: Sequence[Sequence[Weights]]) -> list[dict[int, float]]:
    output = []
    for day in zip(*rows, strict=True):
        total: dict[int, float] = {}
        for weights in day:
            for i, weight in weights.items():
                total[i] = total.get(i, 0.0) + weight / len(day)
        output.append(total)
    return output


def ranking_test(
    market: Market, weights: Sequence[Weights], *, samples: int, seed: int
) -> dict[str, Any]:
    """Give the same weights to other coins, drawn at random within each month.

    The number of coins, the time in the market and the time each weight is kept stay the
    same. Only the link between a coin's rank and its weight is lost. Costs are left out on
    both sides. A coin with a gap in the month keeps its own weight.
    """

    months: dict[int, list[int]] = {}
    for position, day in enumerate(market.days):
        months.setdefault(panel.month_start(day * DAY_MS), []).append(position)
    blocks = []
    for positions in months.values():
        days = [market.days[p] for p in positions]
        whole = [
            i for i in market.open[days[0]] if all(market.lanes[i].trades_on(d) for d in days)
        ]
        place = {i: k for k, i in enumerate(whole)}
        fixed, rows = 0.0, []
        for p, day in zip(positions, days):
            moving = [(place[i], w) for i, w in sorted(weights[p].items()) if i in place]
            fixed += sum(
                w * market.lanes[i].gain(day) for i, w in weights[p].items() if i not in place
            )
            if moving:
                rows.append((moving, [market.lanes[i].gain(day) for i in whole]))
        blocks.append((len(whole), fixed, rows))

    def total(orders: Sequence[Sequence[int]]) -> float:
        return sum(
            fixed + sum(w * gains[order[k]] for moving, gains in rows for k, w in moving)
            for (_, fixed, rows), order in zip(blocks, orders, strict=True)
        )

    observed = total([range(size) for size, _, _ in blocks])
    rng, at_least, drawn = random.Random(seed), 0, []
    for _ in range(samples):
        value = total([rng.sample(range(size), size) for size, _, _ in blocks])
        drawn.append(value)
        at_least += value >= observed
    return {
        "method": "random_coins_with_the_same_weights_within_each_month",
        "observed_mean_daily_return_before_costs": observed / len(market.days),
        "random_mean_daily_return_before_costs": statistics.fmean(drawn) / len(market.days),
        "p_value": (at_least + 1) / (samples + 1),
        "samples": samples,
    }


class _Study:
    """All settings together on one group of coins. Each setting holds an equal share."""

    def __init__(
        self,
        coins: Sequence[Lane],
        members: Sequence[Setting],
        rising: Mapping[int, frozenset[int]],
        proposal: Mapping[str, Any],
        folds: Sequence[tuple[int, int]],
    ):
        self.folds, self.costs = folds, proposal["costs_bps_per_side"]
        self.market = Market(
            coins, proposal["rules"], range(folds[0][0] // DAY_MS, folds[-1][1] // DAY_MS)
        )
        self.targets = [self.market.rotation(s, rising[s.market_average_days]) for s in members]

    def results(self, cost: str = "base") -> list[Result]:
        return [run_account(self.market, rows, self.costs[cost]) for rows in self.targets]

    def years(self, daily: Sequence[float]) -> list[float]:
        start = self.folds[0][0]
        return [
            panel._compound_pct(daily[(a - start) // DAY_MS : (b - start) // DAY_MS])
            for a, b in self.folds
        ]


def _daily(results: Sequence[Result]) -> tuple[float, ...]:
    return _mean([r.daily for r in results])


def _every_coin_all_the_time(market: Market) -> list[float]:
    """Price change of equal parts of all eligible coins, without a market rule or costs."""

    output = []
    for day in market.days:
        moves = [market.lanes[i].moves[day - market.lanes[i].first] for i in market.open[day]]
        output.append(statistics.fmean(moves) if moves else 0.0)
    return output


def _coverage(market: Market) -> dict[str, Any]:
    counts = [len(market.open[day]) for day in market.days]
    return {"fewest": min(counts), "median": statistics.median(counts), "most": max(counts)}


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    load_delisted: Callable[[], Sequence[shared.SymbolSeries]],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    selection_policy: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Test all settings together once. Nothing is selected, and the closed year stays closed."""

    data, rules, gates = proposal["data"], proposal["rules"], proposal["gates"]
    if not {item.symbol for item in series} <= set(data["symbols"]):
        raise CoinRotationError("a coin is outside the plan")
    edges = [shared.utc_ms(v) for v in proposal["partitions"]["update_fold_boundaries_utc"]]
    end = shared.utc_ms(data["end_exclusive_utc"])
    if edges[-1] != end or any(s.candles[-1].time_ms >= end for s in series):
        raise CoinRotationError("the closed year must not be read")
    folds = tuple(zip(edges, edges[1:]))
    members = settings(proposal)
    # A new price unit would look like the strongest coin of all.
    unit = float(rules["maximum_open_to_previous_close_ratio"])
    parts = split_at_redenominations(series, unit)
    dead = split_at_redenominations(load_delisted(), unit)
    averages = sorted({s.market_average_days for s in members})
    rising = {a: rising_days(series, rules["market_symbol"], a) for a in averages}
    listed = lanes(panel.eligible_coins(parts, proposal["eligibility"]))
    gone = lanes(panel._until(panel.eligible_coins(dead, proposal["eligibility"]), end))
    study = _Study(listed, members, rising, proposal, folds)
    results = study.results()
    daily = _daily(results)
    by_coin: dict[str, float] = {}
    for result in results:
        for symbol, value in result.by_coin.items():
            by_coin[symbol] = by_coin.get(symbol, 0.0) + value / len(results)
    best = sorted(by_coin, key=lambda s: (-by_coin[s], s))[: gates["best_coins_removed"]]
    trimmed = _Study([x for x in listed if x.symbol not in best], members, rising, proposal, folds)
    mixed = _Study((*listed, *gone), members, rising, proposal, folds)
    control = _mean(
        [
            run_account(study.market, study.market.every_coin(rising[a]), study.costs["base"]).daily
            for a in averages
        ]
    )
    years = study.years(daily)
    mixed_daily = _daily(mixed.results())
    mixed_years = mixed.years(mixed_daily)
    total, periods = panel._compound_pct(daily), proposal["decision"]["periods_per_year"]
    stressed = panel._compound_pct(_daily(study.results("stress")))
    without_best = panel._compound_pct(_daily(trimmed.results()))
    policy = policy_from_dict(edge_policy)
    alpha = policy.alpha * float(gates["share_of_policy_alpha"])
    bootstrap = stationary_bootstrap_mean_test(
        daily,
        samples=policy.bootstrap_samples,
        mean_block_length=policy.stationary_bootstrap_mean_block_length,
        seed=policy.deterministic_seed + 1,
    )
    ranking = ranking_test(
        study.market,
        _average_weights(study.targets),
        samples=policy.permutation_samples,
        seed=policy.deterministic_seed + 3,
    )
    drawdown = shared._drawdown_pct(daily)
    sharpe, control_sharpe = _sharpe(daily, periods), _sharpe(control, periods)
    checks = {
        "profit_in_every_year": min(years) > 0,
        "profit_with_delisted_coins_in_every_year": min(mixed_years) > 0,
        "enough_coins": len(by_coin) >= gates["minimum_held_coins_in_total"],
        "profit_without_best_coins": without_best > 0,
        "profit_after_stress_costs": stressed > 0,
        "mean_return_is_significant": bootstrap["p_value"] <= alpha,
        "ranking_is_significant": ranking["p_value"] <= alpha,
        "better_than_every_coin": total > panel._compound_pct(control)
        and sharpe is not None
        and control_sharpe is not None
        and sharpe > control_sharpe,
        "profit_exceeds_drawdown": total > drawdown,
    }
    outcome = proposal["strategy"]["outcome_if_passed"] if all(checks.values()) else "REJECT"
    return {
        "schema": "qookey-coin-rotation-report-v0.1",
        "provider": data["provider"],
        "coverage": {
            "coins_with_candles": len({item.symbol for item in series}),
            "splits_at_a_new_price_unit": len(parts) - len(series),
            "delisted_coins_read": len({x.symbol for x in gone}),
            "delisted_provider": proposal["delisted_check"]["provider"],
            "eligible_coins_per_day": _coverage(study.market),
            "eligible_coins_per_day_with_delisted": _coverage(mixed.market),
            "share_of_days_bitcoin_rises": {
                str(a): sum(day in rising[a] for day in study.market.days) / len(study.market.days)
                for a in averages
            },
        },
        "settings": {
            s.setting_id: {
                "lookback_days": s.lookback_days,
                "top_share": s.top_share,
                "market_average_days": s.market_average_days,
            }
            for s in members
        },
        "setting_year_return_pct": {
            s.setting_id: study.years(r.daily) for s, r in zip(members, results, strict=True)
        },
        "result": {
            "outcome": outcome,
            "checks": checks,
            "alpha_used": alpha,
            "year_return_pct": years,
            "year_buy_and_hold_return_pct": study.years(_every_coin_all_the_time(study.market)),
            "total_return_pct": total,
            "total_return_with_stress_costs_pct": stressed,
            "total_return_without_best_coins_pct": without_best,
            "year_return_with_delisted_coins_pct": mixed_years,
            "annualized_sharpe": sharpe,
            "daily_drawdown_pct": drawdown,
            "daily_drawdown_with_delisted_coins_pct": shared._drawdown_pct(mixed_daily),
            "every_coin": {
                "year_return_pct": study.years(control),
                "total_return_pct": panel._compound_pct(control),
                "annualized_sharpe": control_sharpe,
                "daily_drawdown_pct": shared._drawdown_pct(control),
            },
            "average_yearly_turnover": statistics.fmean(r.turnover for r in results) / len(folds),
            "average_exposure": statistics.fmean(
                sum(w.values()) for rows in study.targets for w in rows
            ),
            # Sums of daily returns, so they add up to the mean daily return times the days.
            "result_parts_pct": {
                name: 100 * statistics.fmean(r.parts[name] for r in results)
                for name in results[0].parts
            },
            "bootstrap": bootstrap,
            "ranking": ranking,
            "coins_held": len(by_coin),
            "best_coins": best,
            "contribution_by_coin": by_coin,
        },
        "outcome": outcome,
        "authority": {name: False for name in proposal["authority"]},
    }
