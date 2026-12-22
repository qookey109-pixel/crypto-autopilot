"""One fixed test of daily breakouts on years that did not shape the idea.

The all-coin run on Pionex found profit in both years for almost every daily
breakout setting, but no single setting was stable enough to choose. This test
therefore trades all registered settings with equal shares and chooses none. It
uses earlier years and every coin that Binance listed then, including the coins
that disappeared later. The result is never presented as a Pionex result.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from crypto_autopilot.backtest import LongTradePlan
from crypto_autopilot.models import Candle
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.strategy_edge_validation import (
    circular_shift_signal_permutation,
    policy_from_dict,
    stationary_bootstrap_mean_test,
)
from crypto_autopilot.strategy_research_loop import StrategyCandidate

EVERY_SIGNAL, BITCOIN_RISING = "EVERY_SIGNAL", "ONLY_WHILE_BITCOIN_RISES"
Plans = list[tuple[LongTradePlan, ...]]


class EarlierYearsError(ValueError):
    pass


def split_at_redenominations(
    series: Sequence[shared.SymbolSeries], maximum_ratio: float
) -> tuple[shared.SymbolSeries, ...]:
    """Split a coin where its price unit changed, so the change is never a profit.

    A traded market opens near its previous close. A new unit does not.
    """

    output: list[shared.SymbolSeries] = []
    for item in series:
        runs: list[list[Candle]] = [[]]
        for candle in item.candles:
            if runs[-1]:
                ratio = candle.open / runs[-1][-1].close
                if max(ratio, 1 / ratio) > maximum_ratio:
                    runs.append([])
            runs[-1].append(candle)
        if len(runs) == 1:
            output.append(item)
            continue
        for run in runs:
            output.extend(panel.contiguous_series(item.symbol, run, item.funding))
    return tuple(output)


def members(
    proposal: Mapping[str, Any], registry_config: Mapping[str, Any]
) -> tuple[StrategyCandidate, ...]:
    """Every registered breakout setting on daily bars."""

    registered = {**proposal, "candidate_count": proposal["strategy"]["registered_trials"]}
    trials = panel.panel_candidates(registered, registry_config)
    found = tuple(c for c in trials if (c.family, c.horizon) == ("breakout", "POSITION"))
    if len(found) != proposal["strategy"]["settings"]:
        raise EarlierYearsError("the number of breakout settings changed after the plan")
    return found


def rising_days(series: Sequence[shared.SymbolSeries], symbol: str, days: int) -> frozenset[int]:
    """Days whose close is above the average of the last `days` closes, that day included."""

    found = set()
    for item in series:
        if item.symbol != symbol:
            continue
        bars = shared.aggregate(item.candles, panel.DAY_BARS)
        closes = [bar.close for bar in bars]
        for i in range(days - 1, len(bars)):
            if closes[i] > statistics.fmean(closes[i - days + 1 : i + 1]):
                found.add(bars[i].time_ms)
    return frozenset(found)


def _on_days(plans: Plans, days: frozenset[int]) -> Plans:
    """Keep the signals of these days. A signal is dated by its last 4H candle."""

    return [
        tuple(p for p in row if p.signal_time_ms // panel.DAY_MS * panel.DAY_MS in days)
        for row in plans
    ]


def _mean(rows: Sequence[Sequence[float]]) -> tuple[float, ...]:
    return tuple(statistics.fmean(values) for values in zip(*rows, strict=True))


class _Run:
    """All settings together under one cost level. Each setting holds an equal share."""

    def __init__(
        self,
        runner: panel._Runner,
        settings: Sequence[StrategyCandidate],
        plans: Mapping[str, Plans],
        folds: Sequence[tuple[int, int]],
        cost: str,
    ):
        self.folds = folds
        self.windows = {
            c.candidate_id: [
                runner.windows(c, plans[c.candidate_id], *fold, cost) for fold in folds
            ]
            for c in settings
        }

    def daily(self, *, without: frozenset[str] = frozenset()) -> list[tuple[float, ...]]:
        """Daily returns of each year, averaged over the settings."""

        return [
            _mean(
                [
                    panel.combine(rows[i], panel._days(*fold), without=without).daily_returns
                    for rows in self.windows.values()
                ]
            )
            for i, fold in enumerate(self.folds)
        ]

    def panels(self, i: int) -> list[panel.Panel]:
        days = panel._days(*self.folds[i])
        return [panel.combine(rows[i], days) for rows in self.windows.values()]

    def coins(self) -> dict[str, dict[str, float]]:
        """Average trades and result of one setting, for each coin."""

        total: dict[str, dict[str, float]] = {}
        for rows in self.windows.values():
            for symbol, row in panel._coin_results(rows).items():
                target = total.setdefault(symbol, {"trades": 0.0, "net_result_usd": 0.0})
                for name, value in row.items():
                    target[name] += value / len(self.windows)
        return total

    def trades(self, i: int) -> float:
        rows = self.windows.values()
        return sum(w.result.trade_count for row in rows for w in row[i]) / len(self.windows)


def _joined(years: Sequence[Sequence[float]]) -> tuple[float, ...]:
    return tuple(value for year in years for value in year)


def _sharpe(daily: Sequence[float], periods: int) -> float | None:
    deviation = statistics.stdev(daily)
    return statistics.fmean(daily) / deviation * math.sqrt(periods) if deviation else None


def _version(
    base: _Run, stress: _Run, proposal: Mapping[str, Any], edge_policy: Mapping[str, Any]
) -> dict[str, Any]:
    gates = proposal["gates"]
    policy = policy_from_dict(edge_policy)
    strategy = proposal["strategy"]
    # A later plan on the same years also counts the versions that were tested before it.
    alpha = policy.alpha / strategy.get("versions_on_these_years", len(strategy["versions"]))
    years = base.daily()
    returns = [panel._compound_pct(year) for year in years]
    trades = [base.trades(i) for i in range(len(base.folds))]
    coins = base.coins()
    breadth = panel._breadth(coins, gates["minimum_trades_per_judged_coin"])
    ranked = sorted(coins, key=lambda s: (-coins[s]["net_result_usd"], s))
    best = ranked[: gates["best_coins_removed"]]
    trimmed = panel._compound_pct(_joined(base.daily(without=frozenset(best))))
    stressed = panel._compound_pct(_joined(stress.daily()))
    panels = [base.panels(i) for i in range(len(base.folds))]
    # The settings share one market, because the coins that count do not depend on them.
    market = _joined([row[0].market_returns for row in panels])
    exposure = _joined([_mean([p.daily_exposure for p in row]) for row in panels])
    daily = _joined(years)
    bootstrap = stationary_bootstrap_mean_test(
        daily,
        samples=policy.bootstrap_samples,
        mean_block_length=policy.stationary_bootstrap_mean_block_length,
        seed=policy.deterministic_seed + 1,
    )
    timing = circular_shift_signal_permutation(
        market, exposure, samples=policy.permutation_samples, seed=policy.deterministic_seed + 3
    )
    checks = {
        "profit_in_every_year": min(returns) > 0,
        "enough_trades_in_every_year": min(trades) >= gates["minimum_trades_per_year"],
        "enough_coins": breadth["coins_judged"] >= gates["minimum_judged_coins"],
        "most_coins_profit": breadth["share"] >= gates["minimum_share_of_coins_with_profit"],
        "profit_without_best_coins": trimmed > 0,
        "profit_after_stress_costs": stressed > 0,
        "mean_return_is_significant": bootstrap["p_value"] <= alpha,
        "timing_is_significant": timing["p_value"] <= alpha,
    }
    return {
        "outcome": proposal["decision"]["best_possible_outcome"]
        if all(checks.values())
        else "REJECT",
        "checks": checks,
        "alpha_used": alpha,
        "year_return_pct": returns,
        "year_trades_per_setting": trades,
        "year_buy_and_hold_return_pct": [
            panel._compound_pct(row[0].market_returns) for row in panels
        ],
        "total_return_pct": panel._compound_pct(daily),
        "total_return_with_stress_costs_pct": stressed,
        "total_return_without_best_coins_pct": trimmed,
        "annualized_sharpe": _sharpe(daily, proposal["decision"]["periods_per_year"]),
        "daily_drawdown_pct": shared._drawdown_pct(daily),
        "average_exposure": statistics.fmean(exposure),
        "bootstrap": bootstrap,
        "timing": timing,
        "breadth": breadth,
        "best_coins": best,
        "by_coin": coins,
    }


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
    settings: Sequence[StrategyCandidate] | None = None,
    build_plans: Callable[..., tuple[LongTradePlan, ...]] = price.build_plans,
) -> dict[str, Any]:
    """Test each fixed version once. Nothing is selected from these results.

    Without `settings` these are the registered daily breakouts.
    """

    data, strategy = proposal["data"], proposal["strategy"]
    if not {item.symbol for item in series} <= {c["symbol"] for c in data["coins"]}:
        raise EarlierYearsError("a coin is outside the plan")
    edges = [shared.utc_ms(v) for v in proposal["partitions"]["year_boundaries_utc"]]
    folds = tuple(zip(edges, edges[1:]))
    parts = split_at_redenominations(series, float(data["maximum_open_to_previous_close_ratio"]))
    coins = panel._until(panel.eligible_coins(parts, proposal["eligibility"]), edges[-1])
    if settings is None:
        settings = members(proposal, registry_config)
    runner = panel._Runner(
        coins,
        proposal,
        shared.risk_from_config(strategy_config),
        panel.Strategies(settings, frozenset(), build_plans, price.holding_minutes),
    )
    every = {c.candidate_id: runner.plans(c) for c in settings}
    rising = None
    if BITCOIN_RISING in strategy["versions"]:
        rule = strategy["market_rule"]
        rising = rising_days(parts, rule["symbol"], rule["average_days"])
    versions, setting_returns = {}, {}
    for name in strategy["versions"]:
        plans = every
        if name == BITCOIN_RISING:
            plans = {key: _on_days(rows, rising) for key, rows in every.items()}
        elif name != EVERY_SIGNAL:
            raise EarlierYearsError(f"no rule for version {name}")
        base = _Run(runner, settings, plans, folds, "base")
        stress = _Run(runner, settings, plans, folds, "stress")
        versions[name] = _version(base, stress, proposal, edge_policy)
        setting_returns[name] = {
            key: [panel.combine(w, panel._days(*f)).return_pct for w, f in zip(rows, folds)]
            for key, rows in base.windows.items()
        }
    return {
        "schema": "qookey-daily-breakout-earlier-years-report-v0.1",
        "provider": data["provider"],
        "relabeled_as_pionex": False,
        "coverage": {
            "coins_with_candles": len({item.symbol for item in series}),
            "coins_split_at_a_new_price_unit": sorted(
                {p.symbol for p in parts if sum(q.symbol == p.symbol for q in parts)
                 > sum(q.symbol == p.symbol for q in series)}
            ),
            "eligible_by_year": [panel._coverage(coins, *fold) for fold in folds],
            "share_of_days_bitcoin_rises": None if rising is None else [
                sum(day in rising for day in range(*fold, panel.DAY_MS)) / panel._days(*fold)
                for fold in folds
            ],
        },
        "settings": {c.candidate_id: dict(c.parameters) for c in settings},
        "setting_year_return_pct": setting_returns,
        "versions": versions,
        "outcome": max(
            (v["outcome"] for v in versions.values()), key=lambda outcome: outcome != "REJECT"
        ),
        "authority": {name: False for name in proposal["authority"]},
    }
