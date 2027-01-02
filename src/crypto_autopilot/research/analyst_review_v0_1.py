"""The monthly look at the seven analysts. It only describes results and changes nothing.

At the start of each month the trades closed until then are grouped by method and by situation. An
account with too few trades is left alone. Otherwise the review names at most one method to look
at. A person decides, and a changed rule is a new analyst with a new id beside the old one.
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from itertools import combinations
from typing import Any

from crypto_autopilot.models import Candle


def month_start(at_ms: int, later: int = 0) -> int:
    """The first moment of the month of ``at_ms``, or of a later month."""
    now = datetime.fromtimestamp(at_ms / 1000, UTC)
    month = now.year * 12 + now.month - 1 + later
    return round(datetime(month // 12, month % 12 + 1, 1, tzinfo=UTC).timestamp() * 1000)


def results(trades: Iterable[Mapping[str, Any]], key: str) -> list[dict[str, Any]]:
    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for trade in trades:
        if trade.get(key):
            groups[trade[key]].append(trade)
    return [{"name": name, "closedCount": len(rows),
             "winCount": sum(row["netPnlUsd"] > 0 for row in rows),
             "netPnlUsd": round(sum(row["netPnlUsd"] for row in rows), 2),
             "averageR": round(statistics.fmean(row["r"] for row in rows), 3)}
            for name, rows in sorted(groups.items())]


def hold_return(candles: Sequence[Candle], start_ms: int) -> float | None:
    """What buying one coin at the start and doing nothing returned, in percent before costs."""
    rows = [candle for candle in candles if candle.time_ms >= start_ms]
    return round((rows[-1].close / rows[0].open - 1) * 100, 4) if rows else None


def review(row: Mapping[str, Any], *, start_ms: int, through_ms: int, rules: Mapping[str, Any],
           bitcoin: Sequence[Candle]) -> dict[str, Any]:
    """The last monthly review of one account, with what has closed before it."""
    due = month_start(through_ms)
    answer: dict[str, Any] = {"nextAtMs": month_start(through_ms, 1), "status": "NOT_YET"}
    if due <= start_ms:
        return answer
    closed = [trade for trade in row["closed"] if trade["exitedAtMs"] <= due]
    days = [day["equityUsd"] for day in row["days"] if day["atMs"] <= due]
    answer |= {"atMs": due, "closedCount": len(closed), "status": "TOO_FEW_TRADES"}
    if len(closed) < rules["minimum_closed_trades"] or not days:
        return answer
    plays = results(closed, "play")
    weak = [play for play in plays if play["closedCount"] >= rules["minimum_trades_per_method"]
            and play["averageR"] < 0]
    returned = round((days[-1] / rules["capital"] - 1) * 100, 4)
    held = hold_return([candle for candle in bitcoin if candle.time_ms < due], start_ms)
    answer |= {
        "status": "LOOK_AT_ONE_METHOD" if weak else "KEEP", "returnPct": returned,
        "bitcoinPct": held, "beatsCash": returned > 0,
        "beatsBitcoin": held is not None and returned > held,
        "plays": plays, "situations": results(closed, "situation")}
    if weak:
        answer["lookAt"] = min(weak, key=lambda play: (play["averageR"], play["name"]))["name"]
    return answer


def correlation(one: Sequence[float], other: Sequence[float]) -> float | None:
    if len(one) < 2 or len(set(one)) == 1 or len(set(other)) == 1:
        return None
    return statistics.correlation(one, other)


def overlap(rows: Sequence[Mapping[str, Any]], *, capital: float, rules: Mapping[str, Any],
            ) -> list[dict[str, Any]]:
    """Pairs of different analysts that do nearly the same, so that they count as one opinion."""
    def changes(row: Mapping[str, Any]) -> list[float]:
        values = [capital, *(day["equityUsd"] for day in row["days"])]
        return [new / old - 1 for old, new in zip(values, values[1:])]

    def held(row: Mapping[str, Any]) -> set[tuple[str, str]]:
        return {(trade["coin"], trade["side"]) for trade in row["open"]}

    pairs = []
    for one, other in combinations(rows, 2):
        if one["inspiredBy"] == other["inspiredBy"]:
            continue
        common = held(one) & held(other)
        smaller = min(len(held(one)), len(held(other)))
        days = changes(one), changes(other)
        alike = correlation(*days) if len(days[0]) >= rules["minimum_days"] else None
        if alike is not None and alike >= rules["minimum_correlation"] or (
                smaller >= rules["minimum_positions"]
                and len(common) / smaller >= rules["minimum_shared_positions"]):
            pairs.append({"ids": [one["id"], other["id"]], "sharedPositions": len(common),
                          "correlation": None if alike is None else round(alike, 2)})
    return pairs
