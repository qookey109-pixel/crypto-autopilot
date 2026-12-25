"""Summarize the other files of the built site for the daily brief and the alert of the overview.

It reads only files that the Pages build has already put into the site. It says when each source
was last updated, how the analysts rank and which results contradict themselves. Whether a
source is too old is decided in the browser: a site that is no longer built cannot say so itself.
A source that cannot be read is named and never stops the build.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = "qookey-daily-brief-v0.1"
DAY_MS, HOUR_MS = 86_400_000, 3_600_000
# The hourly runs update the first five. The score models run once a day.
CONTESTS = {"LEAGUE": "research-league", "SCORES": "research-score-models",
            "FIXED": "research-traders"}
FILES = {**CONTESTS, "PLANS": "coin-plans/index", "PAPER": "paper-account", "SMART": "smart-money"}
CONFIG = Path(__file__).resolve().parents[1] / "config"
CONFIGS = {"LEAGUE": "research_league_v0_1", "SCORES": "score_models_v0_1", "FIXED": "research_traders_v0_1"}
# A contest that starts may take this long to show its first result. The score models have a
# result once a day.
FIRST_RESULT_MS = 30 * HOUR_MS
RANKED = 3
# An account that gains or loses this much in one day needs a look, whatever the reason.
MAXIMUM_DAY_CHANGE = 0.30
# On 2026-12-25 the money of all analysts equalled the sum of their trades to the cent.
MAXIMUM_MONEY_GAP = 0.001
# A stored day that is calculated again may differ by this share of the money.
MAXIMUM_RECORD_CHANGE = 0.001
# The middle position of an account may differ this much from the newest price of its coin.
# On 2026-12-25 it was below 0.7 percent for every analyst, with prices up to an hour apart.
MAXIMUM_PRICE_GAP = 0.05
MINIMUM_PRICES = 3
PRICES_TOGETHER_MS = 3 * HOUR_MS
# A trade cannot have a price outside the four-hour bar of its time. Slippage is far smaller.
TRADE_PRICE_ROOM = 0.01
MINIMUM_WRONG_TRADES = 2
SAFETY_BOUNDARY = {
    "strategyInput": False, "paperAccountInput": False, "strategyPromotionAuthorized": False,
    "realMoneyOrderAuthorized": False, "liveTradingAuthorized": False,
}
BROKEN = (AttributeError, ArithmeticError, KeyError, IndexError, TypeError, ValueError, OSError)


def updated_at(name: str, data: Mapping[str, Any]) -> int:
    if name == "PAPER":
        return data["decisions"]["recent"][0]["decidedAtMs"]
    if name == "SMART":
        return data["readAtMs"]
    if name in CONTESTS and data["status"] == "READY":
        # A run that got no new candles still has a new time of its own.
        return min(data["generatedAtMs"], data["dataThroughMs"])
    return data["generatedAtMs"]


def may_be_empty(name: str, now_ms: int) -> bool:
    """Only a contest that has just been planned has no data yet. Any other gap is a loss."""
    if name not in CONTESTS:
        return False
    start = json.loads((CONFIG / f"{CONFIGS[name]}.json").read_text(encoding="utf-8"))["start_utc"]
    return now_ms < datetime.fromisoformat(start).timestamp() * 1000 + FIRST_RESULT_MS


def read_source(name: str, site: Path, now_ms: int) -> tuple[dict[str, Any], dict[str, Any] | None]:
    row: dict[str, Any] = {"id": name, "state": "UNREADABLE", "updatedAtMs": None}
    try:
        data = json.loads((site / "data" / f"{FILES[name]}.json").read_text(encoding="utf-8"))
        if data["authority"] is not False or any(data["safetyBoundary"].values()):
            return row, None
        if data["status"] == "NOT_BUILT":
            return {**row, "state": "MISSING" if may_be_empty(name, now_ms) else "UNREADABLE"}, None
        if data["status"] not in ("READY", "WAITING"):
            return {**row, "state": "UNVERIFIED"}, None
        row |= {"state": "READY", "updatedAtMs": int(updated_at(name, data))}
        if name in CONTESTS:
            row["endsAtMs"] = data["endMs"]
        return row, data
    except BROKEN as error:
        print(f"::warning::The daily brief cannot read {name}: {error!r}", file=sys.stderr)
        return {**row, "state": "UNREADABLE"}, None


class Prices:
    """The newest price and the four-hour bars of each coin, from the coin plan refresh.

    The contests read their own candles, so this is a second source for the same market.
    """

    def __init__(self, site: Path, index: Mapping[str, Any] | None) -> None:
        self.folder = site / "data" / "coin-plans" / "bars"
        self.at_ms = int(index["pricesAtMs"]) if index else 0
        coins = [coin for coin in index["coins"] if coin["market"] == "PERP"] if index else []
        self.newest = {coin["id"]: coin["price"] for coin in coins}
        self.files = {coin["id"]: f"{coin['file']}-4H.json" for coin in coins}
        self.charts: dict[str, Mapping[str, Any] | None] = {}

    def bar(self, coin: str, at_ms: int) -> list[float] | None:
        if coin not in self.charts:
            try:
                self.charts[coin] = json.loads((self.folder / self.files[coin]).read_text(encoding="utf-8"))
            except (KeyError, OSError, ValueError):
                self.charts[coin] = None
        chart = self.charts[coin]
        if chart is None:
            return None
        place = (at_ms - chart["startMs"]) // chart["stepMs"]
        return chart["bars"][place] if 0 <= place < len(chart["bars"]) else None

    def impossible(self, trade: Mapping[str, Any]) -> bool:
        # A bar is named by its start, so an exit belongs to the bar that has just ended.
        points = [(trade["enteredAtMs"], trade["entryPrice"])]
        if "exitedAtMs" in trade:
            points.append((trade["exitedAtMs"] - 1, trade["exitPrice"]))
        return any(
            bar is not None and not bar[2] * (1 - TRADE_PRICE_ROOM) <= price <= bar[1] * (1 + TRADE_PRICE_ROOM)
            for at, price in points for bar in [self.bar(trade["coin"], at)])


def jump_since(values: list[tuple[int, float]]) -> int | None:
    """The end of the newest day on which the money changed too much, within two days of now."""
    jumps = [at for (_, before), (at, after) in zip(values, values[1:], strict=False)
             if abs(after / before - 1) > MAXIMUM_DAY_CHANGE]
    return jumps[-1] if jumps and values[-1][0] - jumps[-1] <= 2 * DAY_MS else None


def contest_anomalies(
    name: str, data: Mapping[str, Any], prices: Prices,
) -> list[dict[str, Any]]:
    if data["status"] != "READY":
        return []
    initial, through = data["initialEquityUsd"], data["dataThroughMs"]
    everyone = [*data["traders"], *data.get("headTraders", []), *data.get("lateTraders", [])]
    found: list[dict[str, Any]] = []

    def add(kind: str, row: Mapping[str, Any], since: int) -> None:
        same = next((item for item in found if item["kind"] == kind), None)
        if same is None:
            found.append({"source": name, "kind": kind, "names": [row["name"]], "sinceMs": since})
        else:
            same["names"].append(row["name"])
            same["sinceMs"] = min(same["sinceMs"], since)

    comparable = abs(through - prices.at_ms) <= PRICES_TOGETHER_MS
    for row in everyone:
        # An analyst that joined later has a start of its own.
        days = [(row.get("startMs", data["startMs"]), initial), *((day["atMs"], day["equityUsd"]) for day in row["days"])]
        if through > days[-1][0]:
            days.append((through, row["equityUsd"]))
        if (since := jump_since(days)) is not None:
            add("JUMP", row, since)
        # Older closed trades are left out of the view, so their sum is unknown then.
        if row["closedCount"] == len(row["closed"]):
            trades = sum(trade["netPnlUsd"] for trade in (*row["closed"], *row["open"]))
            # The short sale of new coins buys old coins beside it, which are no trades of its own.
            trades += row.get("hedgePnlUsd", 0)
            if abs(initial + trades - row["equityUsd"]) > MAXIMUM_MONEY_GAP * initial:
                add("MONEY", row, through)
        gaps = [abs(trade["markPrice"] / prices.newest[trade["coin"]] - 1)
                for trade in row["open"] if prices.newest.get(trade["coin"])]
        far = comparable and len(gaps) >= MINIMUM_PRICES and statistics.median(gaps) > MAXIMUM_PRICE_GAP
        wrong = [trade["enteredAtMs"] for trade in (*row["closed"], *row["open"]) if prices.impossible(trade)]
        if len(wrong) >= MINIMUM_WRONG_TRADES:
            add("PRICE", row, min(wrong))
        elif far:
            add("PRICE", row, through)
    # The page shows the names. A change of a fraction of a dollar is rounding, not a fault.
    names = {row["id"]: row["name"] for row in
             [*everyone, *([data["control"]] if "control" in data else [])]}
    changed = [row for row in (data.get("record") or {}).get("changedAccounts", [])
               if abs(row["changeUsd"]) > MAXIMUM_RECORD_CHANGE * initial]
    if changed:
        first = min(row["day"] for row in changed)
        found.append({
            "source": name, "kind": "RECALCULATED",
            "names": list(dict.fromkeys(names.get(row["id"], row["id"]) for row in changed)),
            "sinceMs": int(datetime.fromisoformat(first).replace(tzinfo=UTC).timestamp() * 1000)})
    return found


def paper_anomalies(data: Mapping[str, Any]) -> list[dict[str, Any]]:
    account, latest = data["account"], data["decisions"]["recent"][0]["decidedAtMs"]
    found = []
    daily = {row["atMs"] // DAY_MS: (row["atMs"], row["equityUsd"]) for row in data["equity"]}
    if (since := jump_since([daily[day] for day in sorted(daily)])) is not None:
        found.append({"source": "PAPER", "kind": "JUMP", "names": [], "sinceMs": since})
    expected = account["initialEquityUsd"] + account["realizedPnlUsd"] + account["unrealizedPnlUsd"]
    if abs(expected - account["equityUsd"]) > MAXIMUM_MONEY_GAP * account["initialEquityUsd"]:
        found.append({"source": "PAPER", "kind": "MONEY", "names": [], "sinceMs": latest})
    return found


def ranking(data: Mapping[str, Any]) -> dict[str, Any] | None:
    """The best analysts now, with what each did on the last complete day."""
    if data["status"] != "READY":
        return None
    initial = data["initialEquityUsd"]

    def day_change(row: Mapping[str, Any]) -> float | None:
        values = [initial, *(day["equityUsd"] for day in row["days"])]
        return round((values[-1] / values[-2] - 1) * 100, 4) if len(values) > 1 else None

    rows = sorted(data["traders"], key=lambda row: -row["returnPct"])
    control = data["control"]["returnPct"]
    closes = [day["atMs"] for row in rows[:1] for day in row["days"]]
    return {
        "analysts": len(rows), "startMs": data["startMs"],
        "dayEndsAtMs": closes[-1] if closes else None,
        "best": [{"id": row["id"], "name": row["name"], "returnPct": row["returnPct"], "dayPct": day_change(row)}
                 for row in rows[:RANKED]],
        "last": {"name": rows[-1]["name"], "returnPct": rows[-1]["returnPct"]},
        "controlReturnPct": control,
        "aboveControl": sum(row["returnPct"] > control for row in rows),
        "minimumClosedTrades": data["minimumClosedTrades"],
        "tooFewTrades": sum(row["closedCount"] < data["minimumClosedTrades"] for row in rows),
    }


def build(site: Path, now_ms: int) -> dict[str, Any]:
    sources, views = [], {}
    for name in FILES:
        row, data = read_source(name, site, now_ms)
        sources.append(row)
        if data is not None:
            views[name] = data

    def attempt(name: str, work: Callable[[], Any], empty: Any) -> Any:
        """A view of an unexpected shape makes its own source unreadable, not the brief."""
        if name not in views:
            return empty
        try:
            return work()
        except BROKEN as error:
            print(f"::warning::The daily brief cannot check {name}: {error!r}", file=sys.stderr)
            next(row for row in sources if row["id"] == name)["state"] = "UNREADABLE"
            return empty

    prices = attempt("PLANS", lambda: Prices(site, views["PLANS"]), Prices(site, None))
    anomalies = [item for name in CONTESTS for item in attempt(
        name, lambda name=name: contest_anomalies(name, views[name], prices), [])]
    anomalies += attempt("PAPER", lambda: paper_anomalies(views["PAPER"]), [])
    league = attempt("LEAGUE", lambda: ranking(views["LEAGUE"]), None)
    return {
        "schema": SCHEMA, "authority": False, "mode": "RESEARCH_DISPLAY_ONLY", "status": "READY",
        "generatedAtMs": now_ms, "sources": sources, "league": league, "anomalies": anomalies,
        "safetyBoundary": SAFETY_BOUNDARY,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True)
    args = parser.parse_args()
    brief = build(args.site, time.time_ns() // 1_000_000)
    (args.site / "data" / "daily-brief.json").write_text(
        json.dumps(brief, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps({"sources": brief["sources"], "anomalies": brief["anomalies"]},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
