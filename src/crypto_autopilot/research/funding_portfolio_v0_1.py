"""Hedged funding in one account that goes to the coins with the highest funding.

The hedged funding test on Pionex gave each coin its own account, so most of the money waited
for a signal. This plan keeps its entry and exit rules and its account for one position. The
money now sits in a few equal slots, and a free slot takes the coin with the highest funding.
It uses earlier years and every coin that Binance listed then, with the spot pair as the other
leg. The result is never presented as a Pionex result.
"""

from __future__ import annotations

import statistics
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from functools import partial
from typing import Any

from crypto_autopilot.binance import vision
from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.models import Candle
from crypto_autopilot.research import daily_breakout_earlier_years_v0_1 as fixed
from crypto_autopilot.research import hedged_funding_v0_1 as hedged
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.strategy_edge_validation import (
    policy_from_dict,
    stationary_bootstrap_mean_test,
)
from crypto_autopilot.strategy_research_loop import StrategyCandidate

STEP_MS, DAY_MS = panel.STEP_MS, panel.DAY_MS
SPOT_URL = vision.BINANCE_VISION_BASE_URL + "data/spot/monthly/klines"


class FundingPortfolioError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Stay:
    """One coin in one slot, from its first day to the day on which it is closed."""

    symbol: str
    slot: int
    first_day: int
    last_day: int
    result: shared.WindowResult


@dataclass(slots=True)
class Year:
    """One account in one year. Each slot starts with an equal part and keeps its result."""

    slots: list[list[float]]
    exposure: list[float]
    stays: list[Stay] = field(default_factory=list)

    def daily(self) -> tuple[float, ...]:
        value, output = float(len(self.slots)), []
        equity = [1.0] * len(self.slots)
        for day in range(len(self.exposure)):
            equity = [e * slot[day] for e, slot in zip(equity, self.slots)]
            output.append(sum(equity) / value - 1)
            value = sum(equity)
        return tuple(output)


class Portfolio:
    def __init__(
        self,
        coins: Sequence[panel.Coin],
        spot: hedged.Spot,
        proposal: Mapping[str, Any],
    ):
        self.rules, self.costs = proposal["rules"], proposal["costs_bps_per_side"]
        self.slots = int(proposal["strategy"]["slots"])
        self.spot = spot
        self.coins = [
            (coin, hedged.CoinDays(coin.series, spot.get(coin.series.symbol, {}), self.rules))
            for coin in coins
        ]

    def _entries(self, today: int, parameters: Mapping[str, Any]) -> list[tuple[float, str, int]]:
        """Coins that may be opened at this day's open, the highest funding first."""

        found = []
        for i, (coin, days) in enumerate(self.coins):
            day = (today - days.first) // DAY_MS
            if not 0 < day < len(days.volumes) or panel.month_start(today) not in coin.months:
                continue
            rate = days.yearly_rate(day, int(parameters["lookback_days"]))
            if rate is None or rate < float(parameters["entry_yearly_rate"]):
                continue
            if days.tradable(day):
                found.append((-rate, coin.series.symbol, i))
        return sorted(found)

    def _exit_day(self, i: int, today: int, end: int, parameters: Mapping[str, Any]) -> int:
        """The first later day on which the rule no longer holds, known at that day's open."""

        coin, days = self.coins[i]
        end = min(end, days.first + len(days.volumes) * DAY_MS)
        for moment in range(today + DAY_MS, end, DAY_MS):
            rate = days.yearly_rate(
                (moment - days.first) // DAY_MS, int(parameters["lookback_days"])
            )
            if rate is None or rate < float(parameters["exit_yearly_rate"]):
                return moment
            if moment - STEP_MS not in days.prices:
                return moment
        return end

    def _stay(self, i: int, n: int, today: int, leave: int, end: int, cost: str) -> Stay:
        series = self.coins[i][0].series
        last = series.candles[-1].time_ms + STEP_MS
        # The position is closed at the first price of the day on which it leaves.
        result = hedged.run_window(
            series,
            [hedged.HoldDay(series.symbol, t - STEP_MS) for t in range(today, leave, DAY_MS)],
            start_ms=today,
            end_ms=min(leave + DAY_MS, end, last),
            cost=self.costs[cost],
            maximum_holding_minutes=0,
            risk=None,
            spot=self.spot,
            rules=self.rules,
        )
        return Stay(series.symbol, n, today, leave, result)

    def year(
        self,
        candidate: StrategyCandidate,
        start: int,
        end: int,
        *,
        cost: str = "base",
        without: frozenset[str] = frozenset(),
    ) -> Year:
        parameters, days = dict(candidate.parameters), panel._days(start, end)
        year = Year([[1.0] * days for _ in range(self.slots)], [0.0] * days)
        free, held = [start] * self.slots, [""] * self.slots
        for today in range(start, end, DAY_MS):
            waiting = [n for n in range(self.slots) if free[n] <= today]
            for n in waiting:
                held[n] = ""
            entries = [row for row in self._entries(today, parameters)
                       if row[1] not in held and row[1] not in without] if waiting else []
            taken: set[str] = set()
            for _, symbol, i in entries:
                if not waiting:
                    break
                if symbol in taken:
                    continue
                n = waiting.pop(0)
                leave = self._exit_day(i, today, end, parameters)
                stay = self._stay(i, n, today, leave, end, cost)
                year.stays.append(stay)
                taken.add(symbol)
                free[n], held[n] = leave, symbol
                for k, (value, share) in enumerate(
                    zip(stay.result.daily_returns, stay.result.daily_exposure, strict=True)
                ):
                    day = (today - start) // DAY_MS + k
                    year.slots[n][day] *= 1 + value
                    year.exposure[day] += share / self.slots
        return year


def on_the_minute(series: shared.SymbolSeries) -> shared.SymbolSeries:
    """Funding times without the few milliseconds that the archives add.

    Otherwise a position opened at midnight would receive the payment of that same moment.
    """

    minute = 60_000
    points = tuple(
        replace(p, time_ms=(p.time_ms + minute // 2) // minute * minute) for p in series.funding
    )
    return replace(series, funding=points)


def always_hedged(runner: panel._Runner, folds: Sequence[tuple[int, int]]) -> list[list[float]]:
    """The control: equal parts of every tradable coin, held whatever the funding is."""

    always = StrategyCandidate("always-hedged", hedged.ALWAYS, "POSITION", (), "")
    plans, output = runner.plans(always), []
    for start, end in folds:
        rows: list[list[float]] = [[] for _ in range(panel._days(start, end))]
        for window in runner.windows(always, plans, start, end):
            result = window.result
            for k, (value, share) in enumerate(
                zip(result.daily_returns, result.daily_exposure, strict=True)
            ):
                if share:
                    rows[window.first_day + k].append(value)
        output.append([statistics.fmean(row) if row else 0.0 for row in rows])
    return output


def dollar_interest(rates: Mapping[str, float], start: int, end: int) -> list[float]:
    """Interest on idle dollars for each day, from the average rate of its calendar year."""

    return [
        float(rates[str(datetime.fromtimestamp(day / 1000, UTC).year)]) / 365
        for day in range(start, end, DAY_MS)
    ]


def _by_coin(years: Sequence[Year], slots: int, settings: int) -> dict[str, dict[str, float]]:
    """Average stays of one setting and result as a share of the account, for each coin."""

    rows: dict[str, dict[str, float]] = {}
    for stay in (s for year in years for s in year.stays):
        row = rows.setdefault(stay.symbol, {"trades": 0.0, "net_result_usd": 0.0})
        row["trades"] += stay.result.trade_count / settings
        row["net_result_usd"] += sum(t.net_pnl_usd for t in stay.result.trades) / slots / settings
    return rows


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

    data, gates = proposal["data"], proposal["gates"]
    if not {item.symbol for item in series} <= {c["symbol"] for c in data["coins"]}:
        raise FundingPortfolioError("a coin is outside the plan")
    edges = [shared.utc_ms(v) for v in proposal["partitions"]["year_boundaries_utc"]]
    folds = tuple(zip(edges, edges[1:]))
    if any(item.candles[-1].time_ms >= edges[-1] for item in series):
        raise FundingPortfolioError("later years must not be read")
    parts = fixed.split_at_redenominations(
        [on_the_minute(item) for item in series],
        float(data["maximum_open_to_previous_close_ratio"]),
    )
    coins = panel.eligible_coins(parts, proposal["eligibility"])
    members = hedged.settings(proposal)
    portfolio = Portfolio(coins, spot, proposal)

    def run(cost: str = "base", without: frozenset[str] = frozenset()) -> list[list[Year]]:
        return [
            [portfolio.year(c, *fold, cost=cost, without=without) for fold in folds]
            for c in members
        ]

    def daily(rows: Sequence[Sequence[Year]]) -> list[tuple[float, ...]]:
        """Daily returns of each year, averaged over the settings."""

        return [fixed._mean([years[f].daily() for years in rows]) for f in range(len(folds))]

    base = run()
    by_year = daily(base)
    joined = fixed._joined(by_year)
    returns = [panel._compound_pct(year) for year in by_year]
    stays = [
        sum(y.result.trade_count for years in base for y in years[f].stays) / len(members)
        for f in range(len(folds))
    ]
    by_coin = _by_coin([y for years in base for y in years], portfolio.slots, len(members))
    breadth = panel._breadth(by_coin, gates["minimum_trades_per_judged_coin"])
    ranked = sorted(by_coin, key=lambda s: (-by_coin[s]["net_result_usd"], s))
    best = ranked[: gates["best_coins_removed"]]
    trimmed = panel._compound_pct(fixed._joined(daily(run(without=frozenset(best)))))
    stressed = panel._compound_pct(fixed._joined(daily(run("stress"))))
    runner = panel._Runner(
        coins,
        proposal,
        shared.risk_from_config(strategy_config),
        panel.Strategies(
            members,
            frozenset(),
            partial(hedged.hold_days, spot=spot),
            lambda candidate, rules: 0,
            partial(hedged.run_window, spot=spot, rules=proposal["rules"]),
        ),
    )
    control = always_hedged(runner, folds)
    interest = [dollar_interest(proposal["dollar_interest"]["yearly"], *fold) for fold in folds]
    policy = policy_from_dict(edge_policy)
    alpha = policy.alpha / proposal["strategy"]["versions_on_these_years"]
    bootstrap = stationary_bootstrap_mean_test(
        joined,
        samples=policy.bootstrap_samples,
        mean_block_length=policy.stationary_bootstrap_mean_block_length,
        seed=policy.deterministic_seed + 1,
    )
    total, drawdown = panel._compound_pct(joined), shared._drawdown_pct(joined)
    always, idle = (panel._compound_pct(fixed._joined(rows)) for rows in (control, interest))
    checks = {
        "profit_in_every_year": min(returns) > 0,
        "enough_trades_in_every_year": min(stays) >= gates["minimum_trades_per_year"],
        "enough_coins": breadth["coins_judged"] >= gates["minimum_judged_coins"],
        "most_coins_profit": breadth["share"] >= gates["minimum_share_of_coins_with_profit"],
        "profit_without_best_coins": trimmed > 0,
        "profit_after_stress_costs": stressed > 0,
        "mean_return_is_significant": bootstrap["p_value"] <= alpha,
        "better_than_always_hedged": total > always,
        "better_than_dollar_interest": total > idle,
        "profit_exceeds_drawdown": total > drawdown,
    }
    outcome = proposal["strategy"]["outcome_if_passed"] if all(checks.values()) else "REJECT"
    trades = [
        t for years in base for y in years for s in y.stays for t in s.result.trades
    ]
    share = portfolio.slots * len(members)
    return {
        "schema": "qookey-funding-portfolio-report-v0.1",
        "provider": data["provider"],
        "relabeled_as_pionex": False,
        "coverage": {
            "coins_with_candles": len({item.symbol for item in series}),
            "coins_with_spot_candles": sum(bool(rows) for rows in spot.values()),
            "splits_at_a_new_price_unit": len(parts) - len(series),
            "eligible_by_year": [panel._coverage(coins, *fold) for fold in folds],
        },
        "settings": {c.candidate_id: dict(c.parameters) for c in members},
        "setting_year_return_pct": {
            c.candidate_id: [panel._compound_pct(year.daily()) for year in years]
            for c, years in zip(members, base, strict=True)
        },
        "result": {
            "outcome": outcome,
            "checks": checks,
            "alpha_used": alpha,
            "year_return_pct": returns,
            "year_trades_per_setting": stays,
            "total_return_pct": total,
            "total_return_with_stress_costs_pct": stressed,
            "total_return_without_best_coins_pct": trimmed,
            "always_hedged_year_return_pct": [panel._compound_pct(row) for row in control],
            "always_hedged_total_return_pct": always,
            "dollar_interest_total_return_pct": idle,
            "annualized_sharpe": fixed._sharpe(joined, proposal["decision"]["periods_per_year"]),
            "daily_drawdown_pct": drawdown,
            "worst_day_pct": 100 * min(joined),
            "average_exposure": statistics.fmean(
                value for years in base for year in years for value in year.exposure
            ),
            # Parts of a 10,000 USD account in all years, before any compounding.
            "result_parts": {
                "funding_usd": sum(t.funding_usd for t in trades) / share,
                "price_gap_usd": sum(t.price_gap_usd for t in trades) / share,
                "costs_usd": sum(t.costs_usd for t in trades) / share,
                "liquidations": sum(t.liquidated for t in trades) / len(members),
            },
            "bootstrap": bootstrap,
            "breadth": breadth,
            "best_coins": best,
            "by_coin": by_coin,
        },
        "outcome": outcome,
        "authority": {name: False for name in proposal["authority"]},
    }


def load_binance_spot(
    read: Callable[[str], bytes | None], data: Mapping[str, Any], workers: int = 8
) -> tuple[dict[str, dict[int, Candle]], dict[str, Any]]:
    """Read the spot candles of every planned coin from its monthly archives.

    `spot_pairs` names a pair that differs from the perpetual, and how many spot coins one
    contract holds. A month without a file stays a gap. Too many of them stop the run.
    """

    first, stop = data["start_utc"][:7], data["end_exclusive_utc"][:7]

    def one(coin: Mapping[str, str]) -> tuple[str, dict[int, Candle], list[str], int]:
        symbol = coin["symbol"]
        pair, units = data["spot_pairs"].get(symbol, (symbol, 1))
        rows: dict[int, Candle] = {}
        missing, count = [], 0
        month = max(coin["first_month"], first)
        while month <= coin["last_month"] and month < stop:
            count += 1
            key = vision.BinanceVisionArchiveKey(
                "klines", "monthly", pair, data["source_interval"], month
            )
            url = f"{SPOT_URL}/{pair}/{key.interval}/{key.filename}"
            archive, checksum = read(url), read(url + ".CHECKSUM")
            if archive is None or checksum is None:
                missing.append(f"{symbol} {month}")
            else:
                vision._verify_archive_checksum(
                    key, archive_bytes=archive, checksum_payload=checksum
                )
                for row in vision._csv_rows_from_archive(key, archive):
                    c = vision._parse_kline_row(row)
                    if c.time_ms % STEP_MS or c.time_ms in rows:
                        raise FundingPortfolioError(f"unusable spot candle: {pair} {month}")
                    if min(c.open, c.high, c.low, c.close) > 0 and c.volume > 0:
                        rows[c.time_ms] = Candle(
                            c.time_ms, c.open * units, c.high * units, c.low * units,
                            c.close * units, c.volume / units,
                        )
            year, number = int(month[:4]), int(month[5:])
            month = f"{year + 1:04d}-01" if number == 12 else f"{year:04d}-{number + 1:02d}"
        return symbol, rows, missing, count

    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(one, data["coins"]))
    months, gone = sum(r[3] for r in results), [line for r in results for line in r[2]]
    if len(gone) > months * float(data["maximum_missing_month_share"]):
        raise FundingPortfolioError(f"{len(gone)} of {months} spot months are missing")
    spot = {symbol: rows for symbol, rows, _, _ in results}
    return spot, {
        "provider": data["spot_provider"],
        "coin_months": months,
        "missing_months": gone,
        "candles": sum(len(rows) for rows in spot.values()),
        "rows_sha256": sha256_json(
            [[s, [[c.time_ms, c.open, c.close, c.volume] for c in rows.values()]]
             for s, rows in spot.items()]
        ),
    }
