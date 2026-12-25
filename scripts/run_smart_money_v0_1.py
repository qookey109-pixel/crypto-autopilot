"""Refresh the smart-money part of the dashboard from free public sources.

Every hour this reads public headlines once, keeps the ones about a few well-known people, and
adds what the coin cost at that time and costs now. It needs no key and nothing here reaches a
strategy or the simulated account.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from crypto_autopilot.exchanges.pionex_public import PionexPublicClient
from crypto_autopilot.research import smart_money_v0_1 as smart

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/smart_money_v0_1.json"
STATE_SCHEMA = "qookey-smart-money-state-v0.2"
VIEW_SCHEMA = "qookey-smart-money-view-v0.2"
SAFETY_BOUNDARY = {
    "strategyInput": False, "paperAccountInput": False, "copyTrading": False,
    "realMoneyOrderAuthorized": False, "liveTradingAuthorized": False,
}
ERRORS = (OSError, ValueError, KeyError, TypeError, RuntimeError, SyntaxError)  # XML errors are syntax errors.
CANDLE_WEIGHT = 21


def fetch(url: str, body: object = None) -> bytes:
    request = Request(url, data=None if body is None else json.dumps(body).encode(),
                      headers={"User-Agent": "public-data-reader/1.0", "Content-Type": "application/json"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=60) as response:  # noqa: S310 - fixed HTTPS hosts
                return response.read(smart.MAXIMUM_BYTES + 1)
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504} or attempt == 2:
                raise
        except OSError:
            if attempt == 2:
                raise
        time.sleep(15 * (attempt + 1))
    raise AssertionError


def warn(text: str) -> None:
    print(f"::warning::{text}")


def read_headlines(config: Mapping[str, Any], fetcher: Callable[..., bytes]) -> tuple[list[dict], list[dict], bool]:
    """Headlines of the tracker and of the press, and whether the tracker answered."""
    source = config["sources"]["headlines"]
    tracker, press, worked = [], [], False
    try:
        tracker = smart.read_sitemap(fetcher(source["url"]), source["name"])
        worked = bool(tracker)
    except ERRORS as error:
        warn(f"{source['name']}: {error!r}")
    for source in config["sources"]["press"]:
        try:
            press += smart.read_feed(fetcher(source["url"]), source["name"])
        except ERRORS as error:
            warn(f"{source['name']}: {error!r}")
    return tracker, press, worked


def sort_headlines(rows: list[dict], people: list[dict], coins: set[str]) -> tuple[list[dict], list[dict], list[dict]]:
    """Split headlines into trades, statements and warnings by ZachXBT."""
    trades, statements, warnings = [], [], []
    for row in rows:
        if re.search(r"\bZachXBT\b", row["title"], re.IGNORECASE):
            warnings.append(row)
            continue
        found = smart.mentioned(row["title"], people)
        if not found:
            continue
        person, end = found
        if trade := smart.read_trade(row["title"], end, coins):
            trades.append({"person": person["id"], **trade, **row})
        elif person["basis"] == "TRACKED_WALLET" and smart.is_statement(row["title"], end):
            statements.append({"person": person["id"], **row})
    return trades, statements, warnings


def newest(known: list[dict], new: list[dict], since_ms: int) -> list[dict]:
    rows = {row["url"]: row for row in (*known, *new) if row["atMs"] >= since_ms}
    return sorted(rows.values(), key=lambda row: -row["atMs"])


def price_at(coin: str, at_ms: int, config: Mapping[str, Any], fetcher: Callable[..., bytes]) -> float | None:
    """What the coin cost in the hour of the news."""
    start = at_ms - at_ms % smart.HOUR_MS
    rows = json.loads(fetcher(config["sources"]["prices"], {"type": "candleSnapshot", "req": {
        "coin": coin, "interval": "1h", "startTime": start, "endTime": start}}))
    return next((float(row["o"]) for row in rows if row["t"] == start), None)


def with_time(rows: list[dict]) -> list[dict]:
    return [{**{key: value for key, value in row.items() if key != "at"}, "atMs": smart.iso_ms(row["at"])}
            for row in rows]


def refresh(folder: Path, *, now_ms: int, config: Mapping[str, Any], fetcher: Callable[..., bytes] = fetch,
            sleep: Callable[[float], None] = time.sleep,
            listed: Callable[[], set[str]] | None = None) -> dict[str, Any]:
    state_file, view_file = folder / "state.json", folder / "view.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.is_file() else {}
    if state.get("schema") != STATE_SCHEMA:
        state = {"schema": STATE_SCHEMA, "readAtMs": None, "events": [], "statements": [], "warnings": []}
    display, limits = config["display"], config["limits"]
    since = now_ms - display["keep_days"] * smart.DAY_MS
    try:
        prices = {coin: float(price) for coin, price in json.loads(
            fetcher(config["sources"]["prices"], {"type": "allMids"})).items() if coin.isalnum()}
    except ERRORS as error:
        warn(f"Prices: {error!r}")
        prices = {}
    try:
        pionex = (listed or pionex_coins)()
    except ERRORS as error:
        warn(f"Pionex coin list: {error!r}")
        pionex = set()

    tracker, press, worked = read_headlines(config, fetcher)
    if worked:
        state["readAtMs"] = now_ms
    people = config["people"]
    trades, statements, warnings = sort_headlines(tracker + press, people, pionex | set(prices))
    for person in people:
        if feed := person.get("feed"):
            try:
                statements += [{"person": person["id"], **row} for row in smart.read_feed(fetcher(feed["url"]), feed["name"])]
            except ERRORS as error:
                warn(f"{feed['name']}: {error!r}")
    stored = {row["url"] for row in state["events"]}  # These already have their price.
    known = [*(row for row in with_time(config["known_events"]) if row["url"] not in stored), *state["events"]]
    events = [row for row in smart.merge(known, trades, display["same_event_hours"]) if row["atMs"] >= since]
    state["statements"] = newest(state["statements"], statements, since)
    state["warnings"] = newest([*with_time(config["known_warnings"]), *state["warnings"]], warnings, since)

    asked = 0
    for row in reversed(events):
        if row.get("price") is None and row["coin"] in prices and asked < limits["price_requests_per_run"]:
            asked += 1
            try:
                row["price"] = price_at(row["coin"], row["atMs"], config, fetcher)
            except ERRORS as error:
                warn(f"Price of {row['coin']}: {error!r}")
            sleep(CANDLE_WEIGHT * 60 / limits["hyperliquid_weight_per_minute"])
    state["events"] = events

    names = {person["id"]: person for person in people}
    shown = [{**row, "name": names[row["person"]]["name"], "basis": names[row["person"]]["basis"],
              "price": row.get("price"), "priceNow": prices.get(row["coin"]), "listed": row["coin"] in pionex}
             for row in sorted(events, key=lambda row: -row["atMs"]) if row["person"] in names]
    view = {
        "schema": VIEW_SCHEMA, "authority": False, "mode": "RESEARCH_DISPLAY_ONLY",
        "status": "READY" if state["readAtMs"] else "NOT_BUILT", "readAtMs": state["readAtMs"],
        "events": shown[:display["events"]],
        "people": [{"id": person["id"], "name": person["name"], "style": person["style"], "basis": person["basis"],
                    "lastAtMs": next((row["atMs"] for row in shown if row["person"] == person["id"]), None)}
                   for person in people],
        "statements": [{**row, "name": names[row["person"]]["name"]} for row in state["statements"]
                       if row["person"] in names][:display["statements"]],
        "warnings": state["warnings"][:display["warnings"]],
        "safetyBoundary": SAFETY_BOUNDARY,
    }
    folder.mkdir(parents=True, exist_ok=True)
    for path, value in ((state_file, state), (view_file, view)):
        path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Headlines: {len(tracker)} tracker, {len(press)} press. Trades found: {len(trades)}. Prices asked: {asked}")
    if not worked:
        raise SystemExit("The tracker did not answer")
    return view


def pionex_coins() -> set[str]:
    return {symbol.split("_")[0] for symbol in PionexPublicClient().list_perpetual_symbols()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    args = parser.parse_args()
    refresh(args.state, now_ms=round(datetime.now(UTC).timestamp() * 1000),
            config=json.loads(CONFIG.read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
