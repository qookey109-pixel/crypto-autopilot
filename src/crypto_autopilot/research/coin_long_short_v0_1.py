"""Long the strongest coins and short the weakest ones, in equal amounts.

The coin rotation on Pionex was rejected. Its ranking beat random coins, but the account fell
with the market. This plan keeps the ranking and sells the weakest coins short, so that a fall
of the whole market hits both sides. It uses earlier years that no ranking has seen, and every
coin that Binance listed then. The result is never presented as a Pionex result.
"""

from __future__ import annotations

import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from itertools import product
from typing import Any

from crypto_autopilot.lineage import sha256_json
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

DAY_MS = panel.DAY_MS
Weights = rotation.Weights


class CoinLongShortError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Setting:
    setting_id: str
    lookback_days: int
    side_share: float


def settings(
    proposal: Mapping[str, Any], *, family: str = "coin_long_short", prefix: str = "ls"
) -> tuple[Setting, ...]:
    grid, names = proposal["strategy"]["parameters"], ("lookback_days", "side_share")
    found = []
    for values in product(*(grid[name] for name in names)):
        parameters = dict(zip(names, values))
        digest = sha256_json({"family": family, "parameters": parameters})
        found.append(Setting(f"{prefix}-{digest[:12]}", **parameters))
    if set(grid) != set(names) or len(found) != proposal["strategy"]["settings"]:
        raise CoinLongShortError("the settings differ from the plan")
    return tuple(found)


class Market(rotation.Market):
    def sides(self, setting: Setting) -> tuple[list[Weights], list[Weights]]:
        """Half of the account in the strongest coins and half short in the weakest ones."""

        every_day = frozenset(self.days)
        order = {day: self.ranked(day, setting.lookback_days) for day in self.open}

        def side(sign: int) -> list[Weights]:
            def picks(day: int) -> Sequence[int]:
                ranked = order[day][::sign]
                return ranked[: self.count(ranked, setting.side_share)]

            rows = self._spread(picks, every_day)
            return [{i: sign * w / 2 for i, w in row.items()} for row in rows]

        return side(1), side(-1)


def _together(strong: Sequence[Weights], weak: Sequence[Weights]) -> list[Weights]:
    """One account. A coin that changes sides holds the difference."""

    output = []
    for long, short in zip(strong, weak, strict=True):
        row = {i: long.get(i, 0.0) + short.get(i, 0.0) for i in long.keys() | short.keys()}
        output.append({i: w for i, w in sorted(row.items()) if w})
    return output


def market_beta(daily: Sequence[float], market: Sequence[float]) -> float | None:
    """How much the account moves when all coins together move by one."""

    spread = statistics.variance(market)
    return statistics.covariance(daily, market) / spread if spread else None


def _held(rows: Sequence[Sequence[Weights]]) -> dict[str, float]:
    days = [w for setting in rows for w in setting]
    return {
        "both_sides": statistics.fmean(sum(map(abs, w.values())) for w in days),
        "long_minus_short": statistics.fmean(sum(w.values()) for w in days),
    }


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Test the ranking by past return once."""

    return evaluate_both_sides(
        series=series,
        proposal=proposal,
        edge_policy=edge_policy,
        members=settings(proposal),
        lane=rotation.Lane,
        market_of=Market,
        schema="qookey-coin-long-short-report-v0.1",
    )


def evaluate_both_sides(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    members: Sequence[Any],
    lane: Callable[[panel.Coin], rotation.Lane],
    market_of: Callable[[Sequence[rotation.Lane], Mapping[str, Any], range], Market],
    schema: str,
    with_new_coins: bool = False,
    ranking_test: Callable[..., dict[str, Any]] = rotation.ranking_test,
) -> dict[str, Any]:
    """Test all settings together once. Nothing is selected from the result.

    The market ranks the coins of each day. The first ones are bought. `with_new_coins` also
    gives it the coins that are not eligible or never become so. The market decides whether
    they are traded. `ranking_test` compares the chosen coins with coins chosen at random.
    """

    data, limits = proposal["data"], proposal["limits"]
    if not {item.symbol for item in series} <= {c["symbol"] for c in data["coins"]}:
        raise CoinLongShortError("a coin is outside the plan")
    edges = [shared.utc_ms(v) for v in proposal["partitions"]["year_boundaries_utc"]]
    folds = tuple(zip(edges, edges[1:]))
    if any(item.candles[-1].time_ms >= edges[-1] for item in series):
        raise CoinLongShortError("later years must not be read")
    parts = split_at_redenominations(series, float(data["maximum_open_to_previous_close_ratio"]))
    rules = proposal["eligibility"]
    every_part = [panel.Coin(item, panel.eligible_months(item, rules)) for item in parts]
    coins = tuple(lane(coin) for coin in every_part if coin.months or with_new_coins)
    days = range(edges[0] // DAY_MS, edges[-1] // DAY_MS)
    costs = proposal["costs_bps_per_side"]

    def years(daily: Sequence[float]) -> list[float]:
        return [
            panel._compound_pct(daily[(a - edges[0]) // DAY_MS : (b - edges[0]) // DAY_MS])
            for a, b in folds
        ]

    market = market_of(coins, proposal["rules"], days)
    sides = [market.sides(member) for member in members]
    targets = [_together(*pair) for pair in sides]
    results = [rotation.run_account(market, rows, costs["base"]) for rows in targets]
    daily = rotation._daily(results)
    every_coin = rotation._every_coin_all_the_time(market)

    by_coin: dict[str, float] = {}
    for result in results:
        for symbol, value in result.by_coin.items():
            by_coin[symbol] = by_coin.get(symbol, 0.0) + value / len(results)
    best = sorted(by_coin, key=lambda s: (-by_coin[s], s))[
        : proposal["gates"]["best_coins_removed"]
    ]
    fewer = market_of([x for x in coins if x.symbol not in best], proposal["rules"], days)
    without_best = panel._compound_pct(rotation._daily([
        rotation.run_account(fewer, _together(*fewer.sides(member)), costs["base"])
        for member in members
    ]))
    stressed = panel._compound_pct(rotation._daily([
        rotation.run_account(market, rows, costs["stress"]) for rows in targets
    ]))

    policy = policy_from_dict(edge_policy)
    alpha = policy.alpha / proposal["strategy"]["versions_on_these_years"]
    bootstrap = stationary_bootstrap_mean_test(
        daily,
        samples=policy.bootstrap_samples,
        mean_block_length=policy.stationary_bootstrap_mean_block_length,
        seed=policy.deterministic_seed + 1,
    )
    ranking = ranking_test(
        market,
        rotation._average_weights(targets),
        samples=policy.permutation_samples,
        seed=policy.deterministic_seed + 3,
    )
    total, drawdown = panel._compound_pct(daily), shared._drawdown_pct(daily)
    beta = market_beta(daily, every_coin)
    returns = years(daily)
    checks = {
        "profit_in_every_year": min(returns) > 0,
        "enough_coins": len(by_coin) >= limits["minimum_held_coins_in_total"],
        "profit_without_best_coins": without_best > 0,
        "profit_after_stress_costs": stressed > 0,
        "mean_return_is_significant": bootstrap["p_value"] <= alpha,
        "ranking_is_significant": ranking["p_value"] <= alpha,
        "little_market_risk": beta is not None and abs(beta) <= limits["maximum_market_beta"],
        "profit_exceeds_drawdown": total > drawdown,
    }
    outcome = proposal["strategy"]["outcome_if_passed"] if all(checks.values()) else "REJECT"

    def one_side(index: int) -> list[float]:
        return years(rotation._daily([
            rotation.run_account(market, pair[index], costs["base"]) for pair in sides
        ]))

    return {
        "schema": schema,
        "provider": data["provider"],
        "relabeled_as_pionex": False,
        "coverage": {
            "coins_with_candles": len({item.symbol for item in series}),
            "splits_at_a_new_price_unit": len(parts) - len(series),
            "eligible_coins_per_day": rotation._coverage(market),
        },
        "settings": {
            s.setting_id: {k: v for k, v in asdict(s).items() if k != "setting_id"}
            for s in members
        },
        "setting_year_return_pct": {
            s.setting_id: years(r.daily) for s, r in zip(members, results, strict=True)
        },
        "result": {
            "outcome": outcome,
            "checks": checks,
            "alpha_used": alpha,
            "year_return_pct": returns,
            "year_buy_and_hold_return_pct": years(every_coin),
            "total_return_pct": total,
            "total_return_with_stress_costs_pct": stressed,
            "total_return_without_best_coins_pct": without_best,
            "annualized_sharpe": _sharpe(daily, proposal["decision"]["periods_per_year"]),
            "daily_drawdown_pct": drawdown,
            "worst_day_pct": 100 * min(daily),
            "market_beta": beta,
            # Each side alone, with half of the account and its own costs.
            "year_return_long_side_pct": one_side(0),
            "year_return_short_side_pct": one_side(1),
            "average_yearly_turnover": statistics.fmean(r.turnover for r in results) / len(folds),
            "average_exposure": _held(targets),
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
