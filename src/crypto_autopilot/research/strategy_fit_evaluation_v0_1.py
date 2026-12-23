"""Compare finished strategies inside each market situation.

Every parameter set was already evaluated on this history. This module splits those
results by the situation at the signal, so it adds no parameter set. Its only output
is a reference table. It cannot qualify a strategy and it never reads the validation
year or the holdout.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.strategy_fit_v0_1 import (
    INTERVALS,
    SITUATIONS,
    TABLE_SCHEMA,
    situations,
)
from crypto_autopilot.risk import RiskConfig

WEEK_MS = 7 * shared.DAY_MS


class StrategyFitError(ValueError):
    pass


@dataclass(slots=True)
class Tally:
    """Net results in R, where one R is the loss at the stop. Weeks are kept apart."""

    trades: int = 0
    total: float = 0.0
    wins: int = 0
    weeks: dict[int, list[float]] = field(default_factory=dict)

    def add(self, week: int, result: float) -> None:
        self.trades += 1
        self.total += result
        self.wins += result > 0
        row = self.weeks.setdefault(week, [0, 0.0])
        row[0] += 1
        row[1] += result

    @property
    def mean(self) -> float:
        return self.total / self.trades if self.trades else 0.0

    def lower_bound(self, z: float) -> float:
        """Mean minus z standard errors. Coins move together, so weeks are the samples."""
        count = len(self.weeks)
        if count < 2:
            return -math.inf
        mean = self.mean
        spread = math.fsum((total - mean * n) ** 2 for n, total in self.weeks.values())
        return mean - z * math.sqrt(spread * count / (count - 1)) / self.trades


@dataclass(frozen=True, slots=True)
class Labels:
    """The situation of each closed bar of one unbroken series."""

    first_ms: int
    bar_ms: int
    names: tuple[str | None, ...]

    @property
    def start(self) -> int:
        return next((i for i, name in enumerate(self.names) if name), len(self.names))

    def index(self, closed_ms: int) -> int:
        return (closed_ms - self.first_ms) // self.bar_ms - 1


@dataclass(frozen=True, slots=True)
class Trade:
    series: int
    bar: int
    year: int
    week: int
    result: float


class Book:
    """All trades of the compared strategies on one set of coins."""

    def __init__(self, coins: Sequence[panel.Coin], period: str):
        self.coins = tuple(coins)
        bar_ms = shared.INTERVAL_BARS[INTERVALS[period]] * shared.STEP_MS
        self.labels = []
        self.by_symbol: dict[str, list[int]] = defaultdict(list)
        for i, coin in enumerate(self.coins):
            bars = shared.aggregate(
                coin.series.candles, coin.series.bars_in(INTERVALS[period]))
            self.labels.append(Labels(bars[0].time_ms, bar_ms, situations(bars)))
            self.by_symbol[coin.series.symbol].append(i)
        self.starts = [labels.start for labels in self.labels]

    def _series(self, symbol: str, time_ms: int) -> int:
        for i in self.by_symbol[symbol]:
            candles = self.coins[i].series.candles
            if candles[0].time_ms <= time_ms <= candles[-1].time_ms:
                return i
        raise StrategyFitError("a trade lies outside its coin's candles")

    def trades(
        self, folds: Sequence[Sequence[panel.CoinWindow]]
    ) -> tuple[list[Trade], dict[str, float]]:
        """Return the trades whose situation is known, and the cost of all trades in R."""
        output, count, costs = [], 0, 0.0
        for year, windows in enumerate(folds):
            for window in windows:
                for row in window.result.trades:
                    series = self._series(row.symbol, row.signal_time_ms)
                    labels = self.labels[series]
                    step = self.coins[series].series.step_ms
                    bar = labels.index(row.signal_time_ms + step)
                    count += 1
                    costs += (row.fees_usd + row.slippage_cost_usd + row.funding_usd) / row.risk_usd
                    if labels.names[bar] is not None:
                        output.append(Trade(
                            series, bar, year, row.entry_time_ms // WEEK_MS, row.r_multiple))
        return output, {"trades": count, "mean_cost_r": costs / count if count else 0.0}

    def situation(self, trade: Trade, shift: int = 0) -> str:
        labels, start = self.labels[trade.series], self.starts[trade.series]
        if not shift:
            return labels.names[trade.bar]
        length = len(labels.names) - start
        return labels.names[start + (trade.bar - start + shift) % length]

    def symbol(self, trade: Trade) -> str:
        return self.coins[trade.series].series.symbol


def tallies(
    book: Book, trades: Iterable[Trade], shift: int = 0
) -> dict[tuple[str, int], Tally]:
    """Group trades by situation and year."""
    output: dict[tuple[str, int], Tally] = defaultdict(Tally)
    for trade in trades:
        output[book.situation(trade, shift), trade.year].add(trade.week, trade.result)
    return output


def merged(parts: Iterable[Tally]) -> Tally:
    output = Tally()
    for part in parts:
        output.trades += part.trades
        output.total += part.total
        output.wins += part.wins
        for week, (count, total) in part.weeks.items():
            row = output.weeks.setdefault(week, [0, 0.0])
            row[0] += count
            row[1] += total
    return output


def judge(
    years: Sequence[Tally], siblings: Sequence[float], rules: Mapping[str, Any],
    *, stress_mean: float | None = None, with_delisted_mean: float | None = None,
) -> tuple[str, dict[str, bool], float]:
    """Apply the fixed rule to one strategy in one situation."""
    whole = merged(years)
    low = whole.lower_bound(float(rules["standard_errors"]))
    enough = min(year.trades for year in years) >= rules["minimum_trades_per_year"]
    checks = {
        "enough_trades": enough,
        "profit_every_year": all(year.mean > 0 for year in years),
        "clear_of_chance": low > 0,
        "most_settings_profit": (
            sum(value > 0 for value in siblings) >= rules["minimum_share_of_settings"]
            * len(siblings)),
    }
    if stress_mean is not None:
        checks["profit_after_stress_costs"] = stress_mean > 0
    if with_delisted_mean is not None:
        checks["profit_with_delisted_coins"] = with_delisted_mean > 0
    if all(checks.values()):
        return "FIT", checks, low
    if not enough:
        return "TOO_FEW", checks, low
    return ("LOSS" if whole.mean <= 0 else "UNCERTAIN"), checks, low


def _pick(rows: Mapping[str, tuple[str, float]]) -> str | None:
    """The fitting strategy whose result stays highest after the allowance for chance."""
    fitting = {key: low for key, (status, low) in rows.items() if status == "FIT"}
    return max(fitting, key=lambda key: (fitting[key], key), default=None)


def closest(results: Mapping[str, Mapping[str, Any]]) -> str | None:
    """Name what came closest to fitting: enough trades, a profit, and the fewest failed checks.

    This describes a finished comparison. It never makes a strategy fit.
    """
    near = {
        key: (-sum(not passed for passed in row["checks"].values()), row["low_r"], key)
        for key, row in results.items() if row["status"] == "UNCERTAIN"
    }
    return max(near, key=lambda key: near[key], default=None)


def learn_and_test(
    book: Book,
    trades: Mapping[str, Sequence[Trade]],
    groups: Mapping[str, Sequence[str]],
    rules: Mapping[str, Any],
    *,
    learn: Sequence[int],
    test: int,
    shift: int = 0,
) -> dict[str, Any]:
    """Choose per situation from the learning years alone, then read the next year."""
    learned = set(learn)
    totals = {
        name: [math.fsum(t.result for t in rows if t.year == year) for year in learn]
        for name, rows in trades.items()
    }
    leaders = {
        key: max(members, key=lambda name: (min(totals[name]), name))
        for key, members in groups.items()
    }
    cells = {
        name: tallies(book, (t for t in rows if t.year in learned), shift)
        for name, rows in trades.items()
    }
    picked: dict[str, str] = {}
    for situation in SITUATIONS:
        rows = {}
        for key, members in groups.items():
            years = [cells[leaders[key]].get((situation, y), Tally()) for y in learn]
            siblings = [
                merged(cells[name].get((situation, y), Tally()) for y in learn).mean
                for name in members
            ]
            status, _, low = judge(years, siblings, rules)
            rows[key] = (status, low)
        key = _pick(rows)
        if key is not None:
            picked[situation] = key
    result = Tally()
    for situation, key in picked.items():
        for trade in trades[leaders[key]]:
            if trade.year == test and book.situation(trade, shift) == situation:
                result.add(trade.week, trade.result)
    return {"picked": picked, "leaders": leaders, "result": result}


def choice_check(
    book: Book,
    trades: Mapping[str, Sequence[Trade]],
    groups: Mapping[str, Sequence[str]],
    rules: Mapping[str, Any],
    years: int,
) -> dict[str, Any]:
    """Ask whether choosing by situation would have worked in a year it had not seen."""
    steps = [(tuple(range(test)), test) for test in range(1, years)]

    def total(shift: int) -> float:
        return sum(
            learn_and_test(book, trades, groups, rules, learn=learn, test=test, shift=shift)[
                "result"].total
            for learn, test in steps
        )

    rows = []
    z = float(rules["standard_errors"])
    for learn, test in steps:
        step = learn_and_test(book, trades, groups, rules, learn=learn, test=test)
        # The comparison: one strategy for every situation, chosen from the same years.
        alone = {}
        for key, name in step["leaders"].items():
            tally = Tally()
            for trade in trades[name]:
                if trade.year in learn:
                    tally.add(trade.week, trade.result)
            alone[key] = tally.lower_bound(z)
        best = max(alone, key=lambda key: (alone[key], key))
        single = Tally()
        for trade in trades[step["leaders"][best]]:
            if trade.year == test:
                single.add(trade.week, trade.result)
        rows.append({
            "learning_years": list(learn), "test_year": test, "picked": step["picked"],
            "trades": step["result"].trades, "mean_r": step["result"].mean,
            "total_r": step["result"].total,
            "best_single_strategy": {"strategy": best, "trades": single.trades,
                                     "mean_r": single.mean, "total_r": single.total},
        })
    real = sum(row["total_r"] for row in rows)
    longest = max(len(labels.names) - start for labels, start in zip(book.labels, book.starts))
    count = int(rules["label_shifts"])
    # The same shift for every coin keeps the coins in step with each other.
    shifts = sorted({round(longest * (0.2 + 0.6 * i / max(count - 1, 1))) for i in range(count)})
    shifted = [total(shift) for shift in shifts]
    return {
        "steps": rows,
        "total_r": real,
        "shifts": len(shifts),
        "share_of_shifted_labels_beaten": sum(value < real for value in shifted) / len(shifts),
    }


def _means(cells: Mapping[tuple[str, int], Tally], situation: str) -> Tally:
    return merged(tally for (name, _), tally in cells.items() if name == situation)


def evaluate_period(
    *,
    period: str,
    settings: Mapping[str, Any],
    coins: Sequence[panel.Coin],
    delisted: Sequence[panel.Coin] | None,
    strategies: panel.Strategies,
    proposal: Mapping[str, Any],
    risk: RiskConfig,
    rules: Mapping[str, Any],
) -> dict[str, Any]:
    """Split the results of every listed strategy on one time frame by situation."""
    edges = [shared.utc_ms(value) for value in proposal["partitions"]["update_fold_boundaries_utc"]]
    folds = tuple(zip(edges, edges[1:]))
    if any(coin.series.candles[-1].time_ms >= edges[-1] for coin in (*coins, *(delisted or ()))):
        raise StrategyFitError("a candle lies after the learning years")
    runner = panel._Runner(coins, proposal, risk, strategies)
    book = Book(coins, period)
    trials = {c.candidate_id: c for c in strategies.trials}
    groups: dict[str, list[str]] = {}
    for key, row in settings["strategies"].items():
        chosen = trials[row["candidate_id"]]
        groups[key] = [c.candidate_id for c in strategies.trials
                       if (c.family, c.horizon) == (chosen.family, chosen.horizon)]

    trades, costs = {}, {}
    for name in dict.fromkeys(name for members in groups.values() for name in members):
        plans = runner.plans(trials[name])
        trades[name], costs[name] = book.trades(
            [runner.windows(trials[name], plans, *fold) for fold in folds])
    cells = {name: tallies(book, rows) for name, rows in trades.items()}

    stressed, gone = {}, {}
    gone_book = Book(delisted, period) if delisted is not None else None
    for key, row in settings["strategies"].items():
        candidate = trials[row["candidate_id"]]
        plans = runner.plans(candidate)
        rows, _ = book.trades(
            [runner.windows(candidate, plans, *fold, "stress") for fold in folds])
        stressed[key] = tallies(book, rows)
        if gone_book is not None:
            other = panel._Runner(delisted, proposal, risk, strategies)
            plans = other.plans(candidate)
            rows, _ = gone_book.trades(
                [other.windows(candidate, plans, *fold) for fold in folds])
            gone[key] = tallies(gone_book, rows)

    months = sum(sum(edges[0] <= month < edges[-1] for month in coin.months) for coin in coins)
    table: dict[str, Any] = {}
    for situation in SITUATIONS:
        results, picks = {}, {}
        for key, row in settings["strategies"].items():
            own = cells[row["candidate_id"]]
            years = [own.get((situation, year), Tally()) for year in range(len(folds))]
            siblings = [_means(cells[name], situation).mean for name in groups[key]]
            whole, stress = merged(years), _means(stressed[key], situation)
            extra = _means(gone[key], situation) if gone_book is not None else None
            status, checks, low = judge(
                years, siblings, rules, stress_mean=stress.mean,
                with_delisted_mean=None if extra is None else merged([whole, extra]).mean)
            picks[key] = (status, low)
            results[key] = {
                "status": status,
                "checks": checks,
                "trades": whole.trades,
                "mean_r": whole.mean,
                "low_r": None if math.isinf(low) else low,
                "win_rate": whole.wins / whole.trades if whole.trades else None,
                "years": [[year.trades, year.mean] for year in years],
                "weeks": len(whole.weeks),
                "stress_mean_r": stress.mean,
                "settings_with_profit": [sum(v > 0 for v in siblings), len(siblings)],
                "delisted": None if extra is None else [extra.trades, extra.mean],
            }
        table[situation] = {"choice": _pick(picks), "results": results}

    share: dict[str, int] = defaultdict(int)
    for labels in book.labels:
        for i, name in enumerate(labels.names):
            if name and edges[0] <= labels.first_ms + (i + 1) * labels.bar_ms <= edges[-1]:
                share[name] += 1
    own_coins: dict[str, dict[str, dict[str, list[float]]]] = {}
    for key, row in settings["strategies"].items():
        for trade in trades[row["candidate_id"]]:
            cell = own_coins.setdefault(book.symbol(trade), {}).setdefault(key, {}).setdefault(
                book.situation(trade), [0, 0.0])
            cell[0] += 1
            cell[1] += trade.result
    return {
        "provider": proposal["data"]["provider"],
        "learning_years": list(proposal["partitions"]["update_fold_boundaries_utc"]),
        "coins": len({coin.series.symbol for coin in coins}),
        "coin_months": months,
        "bars_share": {name: share[name] / max(sum(share.values()), 1) for name in SITUATIONS},
        "strategies": {
            key: {
                "candidate": {
                    "candidate_id": row["candidate_id"],
                    "family": trials[row["candidate_id"]].family,
                    "horizon": trials[row["candidate_id"]].horizon,
                    "parameters": dict(trials[row["candidate_id"]].parameters),
                    "hypothesis_sha256": trials[row["candidate_id"]].hypothesis_sha256,
                },
                "trades": costs[row["candidate_id"]]["trades"],
                "trades_per_coin_month": costs[row["candidate_id"]]["trades"] / months,
                "mean_cost_r": costs[row["candidate_id"]]["mean_cost_r"],
            }
            for key, row in settings["strategies"].items()
        },
        "rules": dict(proposal["rules"]),
        "situations": table,
        "choice_check": choice_check(book, trades, groups, rules, len(folds)),
        "by_coin": own_coins,
    }


def every_month(series: shared.SymbolSeries) -> panel.Coin:
    """A coin that was large enough during the whole window."""
    months, month = set(), panel.month_start(series.candles[0].time_ms)
    while month <= series.candles[-1].time_ms:
        months.add(month)
        month = panel._next_month(month)
    return panel.Coin(series, frozenset(months))


def rounded(value: Any, digits: int) -> Any:
    if isinstance(value, float):
        return round(value, digits)
    if isinstance(value, Mapping):
        return {key: rounded(item, digits) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [rounded(item, digits) for item in value]
    return value


def build_table(
    report: Mapping[str, Any], plan: Mapping[str, Any], *, version: str, valid_from_utc: str,
    report_path: str,
) -> dict[str, Any]:
    """Keep what the choice, the traders and the website need from the finished report."""
    periods = {}
    for period, row in report["periods"].items():
        names = plan["periods"][period]["strategies"]
        periods[period] = {
            **{name: row[name] for name in (
                "provider", "learning_years", "coins", "bars_share", "rules", "choice_check",
                "by_coin")},
            "situations": {
                name: {**cell, "closest": closest(cell["results"])}
                for name, cell in row["situations"].items()
            },
            "strategies": {
                key: {**value, "name": names[key]["name"], "direction": names[key]["direction"]}
                for key, value in row["strategies"].items()
            },
        }
    return {
        "schema": TABLE_SCHEMA,
        "version": version,
        "valid_from_utc": valid_from_utc,
        "validated": False,
        "authority": False,
        "report": report_path,
        "costs_bps_per_side": report["costs_bps_per_side"],
        "rule": plan["rule"],
        "periods": rounded(periods, 4),
    }


def evaluate(
    *,
    plan: Mapping[str, Any],
    sources: Mapping[str, Callable[[], Mapping[str, Any]]],
) -> dict[str, Any]:
    """Run each time frame. A source is read once, when its first time frame needs it."""
    loaded: dict[str, Mapping[str, Any]] = {}
    periods, costs = {}, {}
    for period, settings in plan["periods"].items():
        name = settings["source"]
        if name not in loaded:
            loaded[name] = sources[name]()
        source = loaded[name]
        periods[period] = evaluate_period(
            period=period, settings=settings, rules=plan["rule"], **source)
        costs[period] = source["proposal"]["costs_bps_per_side"]
    return {
        "schema": "qookey-strategy-fit-report-v0.1",
        "outcome": "REFERENCE_ONLY",
        "costs_bps_per_side": costs,
        "periods": periods,
        "authority": {name: False for name in plan["authority"]},
    }

