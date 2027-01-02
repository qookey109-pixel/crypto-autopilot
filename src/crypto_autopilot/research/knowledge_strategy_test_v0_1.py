"""Test the untested strategies of the knowledge base once, per market situation.

Each strategy trades long and short in separate books, so a card can name a direction. All
cells of the first history are judged together: the allowance for chance grows with their
number. Only cells that pass there are tried on a second history of another exchange. A pass
makes a research card SUITABLE. It never qualifies a strategy for the Paper account.
"""

from __future__ import annotations

import math
import random
from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial
from typing import Any

from crypto_autopilot.knowledge.bars import Bars
from crypto_autopilot.knowledge.rules import needs_data, replay
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.daily_breakout_earlier_years_v0_1 import (
    split_at_redenominations,
)
from crypto_autopilot.research.strategy_fit_evaluation_v0_1 import closest, merged, rounded
from crypto_autopilot.research.strategy_fit_evaluation_v0_1 import Tally
from crypto_autopilot.research.strategy_fit_v0_1 import INTERVALS, SITUATIONS, situations

TABLE_SCHEMA = "qookey-knowledge-strategy-table-v0.1"
REPORT_SCHEMA = "qookey-knowledge-strategy-report-v0.1"
WEEK_MS = 7 * shared.DAY_MS
DIRECTIONS = ("LONG", "SHORT")
Points = Sequence[tuple[int, float]]


class KnowledgeTestError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Result:
    """One closed trade in R, where one R is the loss at the stop."""

    symbol: str
    situation: str
    year: int
    week: int
    entry_ms: int
    base: float
    stress: float


@dataclass(frozen=True, slots=True)
class Book:
    """One strategy in one direction on one time frame."""

    key: str
    period: str
    entry: Mapping[str, Any]
    years: tuple[int, ...]


def one_direction(entry: Mapping[str, Any], direction: str) -> dict[str, Any]:
    rule = {
        "detect": [d for d in entry["rule"]["detect"] if d["direction"] == direction],
        "setups": [s for s in entry["rule"]["setups"] if s["direction"] == direction],
    }
    if not rule["setups"]:
        raise KnowledgeTestError(f"{entry['id']} has no {direction} setup")
    return {**entry, "rule": rule}


def books(plan: Mapping[str, Any], entries: Mapping[str, Mapping[str, Any]]) -> tuple[Book, ...]:
    """Every strategy of the plan. An entry that the plan does not explain stops the run."""

    untested = {
        name.removeprefix("strategy.") for name, entry in entries.items()
        if entry["kind"] == "STRATEGY" and entry["evidence"]["crypto_history"] == "NOT_TESTED"
    }
    named = set(plan["strategies"]) | set(plan["left_out"])
    if untested != named or set(plan["strategies"]) & set(plan["left_out"]):
        raise KnowledgeTestError(f"the plan and the entries differ: {sorted(untested ^ named)}")
    output = []
    for name, settings in plan["strategies"].items():
        entry = entries[f"strategy.{name}"]
        late = "open_interest" in needs_data(entry["rule"])
        years = tuple(plan["first"]["open_interest_years"] if late else plan["first"]["years"])
        for period in settings["periods"]:
            for direction in DIRECTIONS:
                output.append(
                    Book(f"{name}:{direction}", period, one_direction(entry, direction), years))
    return tuple(output)


def coin_results(
    job: tuple[panel.Coin, Points | None],
    *,
    books: Sequence[Book],
    edges: Sequence[int],
    costs: Mapping[str, Mapping[str, float]],
    maximum_cost_share: float,
) -> dict[tuple[str, str], list[Result]]:
    """Follow every book on one coin. Funding is paid or received while a trade is open."""

    coin, interest = job
    series = coin.series
    funding = [(p.time_ms, p.rate) for p in series.funding]
    times, total = [t for t, _ in funding], [0.0]
    for _, rate in funding:
        total.append(total[-1] + rate)
    side = {k: (costs[k]["fee"] + costs[k]["slippage"]) / 10_000 for k in ("base", "stress")}
    made, output = {}, {}
    for book in books:
        if book.period not in made:
            bars = Bars(
                shared.aggregate(series.candles, series.bars_in(INTERVALS[book.period])),
                funding=funding, open_interest=interest,
            )
            made[book.period] = bars, situations(bars.candles)
        bars, names = made[book.period]
        if interest is None and "open_interest" in needs_data(book.entry["rule"]):
            continue
        sign = 1 if book.key.endswith(":LONG") else -1
        rows = []
        trades = replay(
            book.entry, bars, cost_fraction_per_side=0,
            minimum_risk_fraction=2 * side["base"] / maximum_cost_share,
        )
        for trade in trades:
            entry_ms = bars.candles[trade.entry_index].time_ms
            name = names[trade.plan.signal_index]
            year = bisect_right(edges, entry_ms) - 1
            if (name is None or year not in book.years
                    or panel.month_start(entry_ms) not in coin.months):
                continue
            # A payment at the moment of the entry belongs to the holder before it. The exit is
            # somewhere inside its bar, so the worse of the two ends counts.
            exit_ms = bars.candles[trade.exit_index].time_ms
            before = total[bisect_right(times, entry_ms)]
            paid = max(sign * (total[bisect_right(times, end)] - before)
                       for end in (exit_ms, exit_ms + bars.step_ms))
            risk = abs(trade.entry_price - trade.plan.stop)
            gross = trade.result_r - paid * trade.entry_price / risk
            turnover = (trade.entry_price + trade.exit_price) / risk
            rows.append(Result(
                series.symbol, name, year, entry_ms // WEEK_MS, entry_ms,
                gross - side["base"] * turnover, gross - side["stress"] * turnover))
        output[book.key, book.period] = rows
    return output


def run_books(
    jobs: Sequence[tuple[panel.Coin, Points | None]], workers: int = 1, **settings: Any
) -> dict[tuple[str, str], list[Result]]:
    work = partial(coin_results, **settings)
    found: dict[tuple[str, str], list[Result]] = defaultdict(list)
    if workers == 1:
        parts: Iterable[Any] = map(work, jobs)
        for part in parts:
            for key, rows in part.items():
                found[key].extend(rows)
        return found
    with ProcessPoolExecutor(workers) as pool:
        for part in pool.map(work, jobs):
            for key, rows in part.items():
                found[key].extend(rows)
    return found


def _tally(rows: Iterable[Result], stress: bool = False) -> Tally:
    output = Tally()
    for row in rows:
        output.add(row.week, row.stress if stress else row.base)
    return output


def blocks(rows: Sequence[Result], weeks: int) -> tuple[float, dict[int, float]]:
    """The score of a cell, and what each block of weeks adds to it."""

    sums: dict[int, float] = defaultdict(float)
    for row in rows:
        sums[row.week // weeks] += row.base
    size = math.sqrt(math.fsum(v * v for v in sums.values()))
    if size <= 1e-12:
        return 0.0, {}
    parts = {k: v / size for k, v in sums.items()}
    return math.fsum(parts.values()), parts


def chance(
    cells: Mapping[Any, Sequence[Result]], *, samples: int, seed: int, weeks: int
) -> dict[Any, float]:
    """P-values for all cells together: how often does the best of them look this good by luck?

    Without an edge a block is as likely to lose what it won. The signs of whole blocks are drawn
    once for every cell, so cells that move together in the market also move together here.
    """

    scores, shares = {}, {}
    for key, rows in cells.items():
        scores[key], shares[key] = blocks(rows, weeks)
    names = sorted({b for share in shares.values() for b in share})
    place = {name: i for i, name in enumerate(names)}
    packed = [[(place[b], v) for b, v in share.items()] for share in shares.values() if share]
    rng, best = random.Random(seed), []
    for _ in range(samples):
        signs = [1 if rng.random() < 0.5 else -1 for _ in names]
        best.append(max((sum(signs[i] * v for i, v in row) for row in packed), default=0.0))
    best.sort()
    return {
        key: (samples - bisect_left(best, score) + 1) / (samples + 1)
        for key, score in scores.items()
    }


def judge(
    rows: Sequence[Result], years: Sequence[int], rules: Mapping[str, Any], p_value: float | None,
    alpha: float,
) -> dict[str, Any]:
    """Apply the fixed rules to one strategy, direction, time frame and situation."""

    by_year = [_tally(r for r in rows if r.year == year) for year in years]
    whole, stress = merged(by_year), _tally(rows, stress=True)
    coins: dict[str, float] = defaultdict(float)
    for row in rows:
        coins[row.symbol] += row.base
    best = sorted(coins, key=lambda s: (-coins[s], s))[: rules["best_coins_removed"]]
    rest = math.fsum(r.base for r in rows if r.symbol not in best)
    enough = min(y.trades for y in by_year) >= rules["minimum_trades_per_year"]
    checks = {
        "enough_trades": enough,
        "profit_every_year": all(y.mean > 0 for y in by_year),
        "clear_of_chance": p_value is not None and p_value <= alpha,
        "profit_after_stress_costs": stress.mean > 0,
        "profit_without_best_coins": rest > 0,
    }
    if not enough:
        status = "TOO_FEW"
    elif all(checks.values()):
        status = "FIT"
    else:
        status = "LOSS" if whole.mean <= 0 else "UNCERTAIN"
    low = whole.lower_bound(rules["standard_errors"])
    return {
        "status": status,
        "checks": checks,
        "trades": whole.trades,
        "mean_r": whole.mean,
        "low_r": None if math.isinf(low) else low,
        "win_rate": whole.wins / whole.trades if whole.trades else None,
        "years": [[y.trades, y.mean] for y in by_year],
        "weeks": len(whole.weeks),
        "stress_mean_r": stress.mean,
        "total_r_without_best_coins": rest,
        "p_value": p_value,
    }


def _groups(rows: Sequence[Result]) -> dict[str, list[float]]:
    """Weekend and session means. They describe the trades and decide nothing."""

    output: dict[str, list[float]] = {}
    for row in rows:
        day = (row.entry_ms // shared.DAY_MS + 3) % 7  # 1970-01-01 was a Thursday
        hour = row.entry_ms % shared.DAY_MS // 3_600_000
        session = ("UTC_00_08", "UTC_08_16", "UTC_16_24")[hour // 8]
        for name in ("WEEKEND" if day >= 5 else "WEEKDAY", session):
            item = output.setdefault(name, [0, 0.0])
            item[0] += 1
            item[1] += row.base
    return {k: [int(n), t / n] for k, (n, t) in sorted(output.items())}


def assess(
    results: Mapping[tuple[str, str], Sequence[Result]], books: Sequence[Book],
    rules: Mapping[str, Any], *, only: frozenset[tuple[str, str, str]] | None = None,
) -> dict[tuple[str, str, str], dict[str, Any]]:
    """Judge all cells of one history together."""

    cells, years = {}, {}
    for book in books:
        for situation in SITUATIONS:
            key = book.key, book.period, situation
            if only is None or key in only:
                cells[key] = [r for r in results.get(key[:2], ()) if r.situation == situation]
                years[key] = book.years
    judged = {
        key: rows for key, rows in cells.items()
        if min(sum(r.year == y for r in rows) for y in years[key])
        >= rules["minimum_trades_per_year"]
    }
    p_values = chance(
        judged, samples=rules["samples"], seed=rules["seed"], weeks=rules["block_weeks"])
    return {
        key: judge(rows, years[key], rules, p_values.get(key), rules["alpha"])
        for key, rows in cells.items()
    }


def prepared(
    series: Sequence[shared.SymbolSeries], proposal: Mapping[str, Any], end_ms: int
) -> tuple[panel.Coin, ...]:
    ratio = float(proposal["data"].get("maximum_open_to_previous_close_ratio", 2.0))
    return panel._until(
        panel.eligible_coins(split_at_redenominations(series, ratio), proposal["eligibility"]),
        end_ms)


def _edges(values: Sequence[str]) -> list[int]:
    return [shared.utc_ms(v) for v in values]


def evaluate(
    *,
    plan: Mapping[str, Any],
    entries: Mapping[str, Mapping[str, Any]],
    first: Mapping[str, Any],
    load_second: Callable[[bool], Mapping[str, Any]],
    workers: int = 1,
) -> dict[str, Any]:
    """Judge the first history, then try its passes on the second one.

    `first` and the answer of `load_second` hold series, proposal and open_interest. The answer
    also holds the series of coins that disappeared later. It is read only when something passed.
    """

    rules, chosen = plan["rules"], books(plan, entries)
    edges = _edges(plan["first"]["year_boundaries_utc"])

    def run(
        source: Mapping[str, Any], part: Sequence[Book], edges: Sequence[int],
        name: str = "series",
    ) -> Any:
        coins = prepared(source[name], source["proposal"], edges[-1])
        interest = source["open_interest"]
        return coins, run_books(
            [(c, interest.get(c.series.symbol)) for c in coins], workers,
            books=part, edges=edges, costs=source["proposal"]["costs_bps_per_side"],
            maximum_cost_share=rules["maximum_cost_share_of_risk"])

    coins, results = run(first, chosen, edges)
    cells = assess(results, chosen, rules)
    passed = frozenset(k for k, row in cells.items() if row["status"] == "FIT")
    limit = plan["second"]["maximum_trials"]
    ranked = sorted({k[:2] for k in passed}, key=lambda pair: min(
        (cells[k]["p_value"], k) for k in passed if k[:2] == pair))
    tried = ranked[:limit]
    second: dict[str, Any] = {"opened": bool(tried), "not_tried": [list(k) for k in ranked[limit:]]}
    confirmed: dict[tuple[str, str, str], dict[str, Any]] = {}
    if tried:
        later = _edges(plan["second"]["year_boundaries_utc"])
        part = [Book(b.key, b.period, b.entry, tuple(range(len(later) - 1)))
                for b in chosen if (b.key, b.period) in tried]
        source = load_second(any("open_interest" in needs_data(b.entry["rule"]) for b in part))
        others, again = run(source, part, later)
        gone, lost = run(source, part, later, "delisted")
        confirmed = assess(
            again, part, rules, only=frozenset(k for k in passed if k[:2] in tried))
        for key, row in confirmed.items():
            both = [r for found in (again, lost) for r in found.get(key[:2], ())
                    if r.situation == key[2]]
            kept = _tally(both).mean > 0
            row["checks"]["profit_with_delisted_coins"] = kept
            if row["status"] == "FIT" and not kept:
                row["status"] = "UNCERTAIN"
        second["delisted_coins"] = len({c.series.symbol for c in gone})
        second["coins"] = len({c.series.symbol for c in others})
    for key in passed:
        # A cell that the second history does not repeat is not suitable.
        own = confirmed.get(key)
        cells[key]["checks"]["repeated_on_second_history"] = bool(own and own["status"] == "FIT")
        if not cells[key]["checks"]["repeated_on_second_history"]:
            cells[key]["status"] = "UNCERTAIN"

    periods: dict[str, Any] = {}
    for period in plan["periods"]:
        keys = [b.key for b in chosen if b.period == period]
        # Only a suitable card can be lowered by one coin, so only its coins are kept.
        by_coin: dict[str, dict[str, dict[str, list[float]]]] = {}
        for key in keys:
            for row in results.get((key, period), ()):
                if cells[key, period, row.situation]["status"] != "FIT":
                    continue
                cell = by_coin.setdefault(row.symbol, {}).setdefault(key, {}).setdefault(
                    row.situation, [0, 0.0])
                cell[0] += 1
                cell[1] += row.base
        table = {}
        for situation in SITUATIONS:
            found = {key: cells[key, period, situation] for key in keys}
            table[situation] = {"results": found, "closest": closest(
                {k: {**v, "low_r": -math.inf if v["low_r"] is None else v["low_r"]}
                 for k, v in found.items()})}
        periods[period] = {
            "provider": first["proposal"]["data"]["provider"],
            "learning_years": list(plan["first"]["year_boundaries_utc"]),
            "coins": len({c.series.symbol for c in coins}),
            "situations": table,
            "strategies": {key: {
                "trades": len(results.get((key, period), ())),
                "groups": _groups(results.get((key, period), ())),
            } for key in keys},
            "by_coin": by_coin,
            "by_coin_kept": "SUITABLE_ONLY",
        }
    return {
        "schema": REPORT_SCHEMA,
        "outcome": "REFERENCE_ONLY",
        "cells": len(cells),
        "cells_judged_for_chance": sum(row["p_value"] is not None for row in cells.values()),
        "passed_first": sorted(list(k) for k in passed),
        "suitable": sorted(list(k) for k, row in cells.items() if row["status"] == "FIT"),
        "second": {**second, "cells": [
            {"cell": list(k), **row} for k, row in sorted(confirmed.items())]},
        "periods": periods,
        "authority": {name: False for name in plan["authority"]},
    }


def build_table(
    report: Mapping[str, Any], plan: Mapping[str, Any], entries: Mapping[str, Mapping[str, Any]],
    *, version: str, valid_from_utc: str, report_path: str,
) -> dict[str, Any]:
    """Keep what the result cards need from the finished report."""

    words = {"LONG": "做多", "SHORT": "放空"}
    periods = {}
    for period, row in report["periods"].items():
        strategies = {}
        for key, value in row["strategies"].items():
            name, direction = key.split(":")
            zh = entries[f"strategy.{name}"]["name"]["zh"]
            strategies[key] = {
                **value, "entry": f"strategy.{name}", "direction": direction,
                "name": f"{zh}（{words[direction]}）"}
        periods[period] = {**row, "strategies": strategies}
    return {
        "schema": TABLE_SCHEMA, "version": version, "valid_from_utc": valid_from_utc,
        "validated": False, "authority": False, "report": report_path, "rule": plan["rules"],
        "periods": rounded(periods, 4),
    }
