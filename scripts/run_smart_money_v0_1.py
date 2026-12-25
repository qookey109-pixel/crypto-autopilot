"""Refresh the smart-money part of the dashboard from free public sources.

Hyperliquid publishes the positions and trades of every account. Once a week this looks
for accounts whose entries were early, and every hour it reads what they hold. It also
reads new SEC filings and articles. It needs no key and nothing here reaches a strategy
or the simulated account.
"""
from __future__ import annotations

import argparse
import json
import re
import time
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Mapping
from dataclasses import asdict
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from crypto_autopilot.exchanges.pionex_public import PionexPublicClient
from crypto_autopilot.research import smart_money_v0_1 as smart

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/smart_money_v0_1.json"
VIEW_SCHEMA = "qookey-smart-money-view-v0.1"
SAFETY_BOUNDARY = {
    "strategyInput": False, "paperAccountInput": False, "copyTrading": False,
    "realMoneyOrderAuthorized": False, "liveTradingAuthorized": False,
}
ERRORS = (OSError, ValueError, KeyError, TypeError, RuntimeError, ElementTree.ParseError)
# What a request costs before its answer is known, and the answer's rows that cost one more.
WEIGHTS = {"allMids": (2, None), "clearinghouseState": (2, None),
           "userFillsByTime": (20, 20), "candleSnapshot": (20, 60)}


def fetch(url: str, body: object = None) -> bytes:
    request = Request(url, data=None if body is None else json.dumps(body).encode(),
                      headers={"User-Agent": "public-data-reader/1.0", "Content-Type": "application/json"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=60) as response:  # noqa: S310 - fixed HTTPS hosts
                return response.read()
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504} or attempt == 2:
                raise
        except OSError:
            if attempt == 2:
                raise
        time.sleep(15 * (attempt + 1))
    raise AssertionError


class Hyperliquid:
    """Ask the public info endpoint and stay below its limit of weight per minute."""

    def __init__(self, url: str, weight_per_minute: float,
                 fetcher: Callable[..., bytes] = fetch, sleep: Callable[[float], None] = time.sleep) -> None:
        self.url, self.fetch, self.sleep = url, fetcher, sleep
        self.seconds_per_weight = 60 / weight_per_minute
        self.weight = 0

    def ask(self, kind: str, **values: object) -> Any:
        answer = json.loads(self.fetch(self.url, {"type": kind, **values}))
        base, rows = WEIGHTS[kind]
        weight = base + (len(answer) // rows if rows else 0)
        self.weight += weight
        self.sleep(weight * self.seconds_per_weight)
        return answer

    def fills(self, address: str, start_ms: int, maximum_pages: int) -> list[dict] | None:
        """All fills since a time, or None when there are more than the pages allow."""
        found: dict[object, dict] = {}
        for _ in range(maximum_pages):
            page = self.ask("userFillsByTime", user=address, startTime=start_ms, aggregateByTime=True)
            new = [row for row in page if row["tid"] not in found]
            if not new:
                return list(found.values())
            found.update((row["tid"], row) for row in new)
            start_ms = max(row["time"] for row in page)
        return None

    def closes(self, coin: str, start_ms: int, end_ms: int) -> dict[int, float]:
        rows = self.ask("candleSnapshot", req={
            "coin": coin, "interval": "4h", "startTime": start_ms, "endTime": end_ms})
        return {row["t"] + smart.BAR_MS: float(row["c"]) for row in rows
                if row["t"] + smart.BAR_MS <= end_ms}


class Scorer:
    """Score entries and read the bars of each coin only once."""

    def __init__(self, market: Hyperliquid, config: Mapping[str, Any], now_ms: int) -> None:
        self.market, self.after = market, config["score"]["after_hours"]
        self.start = now_ms - config["entries"]["history_days"] * smart.DAY_MS
        self.now, self.known = now_ms, {}

    def gain(self, entry: smart.Entry) -> float | None:
        if entry.at_ms + (self.after + 4) * smart.HOUR_MS > self.now:
            return None
        if entry.coin not in self.known:
            self.known[entry.coin] = self.market.closes(entry.coin, self.start, self.now)
        return smart.entry_gain(entry, self.known[entry.coin], self.after)


def select(market: Hyperliquid, scorer: Scorer, config: Mapping[str, Any], old: Mapping[str, Any],
           rows: list[dict]) -> dict[str, Any]:
    """Choose the traders again. One that stays keeps the date of its first choice."""
    summaries = {}
    addresses = smart.candidates(rows, config["candidates"])
    for address in addresses:
        fills = market.fills(address, scorer.start, config["entries"]["maximum_fill_pages"])
        if fills is None:  # Nobody can follow this many trades.
            continue
        scored = [(entry.at_ms, gain) for entry in smart.find_entries(fills, config["entries"])
                  if (gain := scorer.gain(entry)) is not None]
        if scored:
            summaries[address] = smart.summarize(scored)
    before = {row["address"]: row["sinceMs"] for row in old.get("traders", [])}
    chosen = smart.choose(summaries, config["score"], config["selection"]["count"])
    return {"atMs": scorer.now, "checked": len(addresses),
            "passed": sum(smart.qualifies(row, config["score"]) for row in summaries.values()),
            "traders": [{"address": address, "sinceMs": before.get(address, scorer.now),
                         "record": summaries[address]} for address in chosen]}


def read_traders(market: Hyperliquid, config: Mapping[str, Any], state: dict[str, Any], now_ms: int,
                 listed: set[str]) -> dict[str, Any]:
    """Update the state and return the part of the view about the traders."""
    scorer = Scorer(market, config, now_ms)
    selection = state.get("selection")
    if not selection or now_ms - selection["atMs"] >= config["selection"]["renew_after_days"] * smart.DAY_MS:
        rows = json.loads(market.fetch(config["sources"]["leaderboard"]))["leaderboardRows"]
        selection = state["selection"] = select(market, scorer, config, selection or {}, rows)
    prices = {coin: float(price) for coin, price in market.ask("allMids").items() if smart.is_perpetual(coin)}
    display = config["display"]
    since = now_ms - display["recent_entry_days"] * smart.DAY_MS
    followed = state.setdefault("followed", {})
    traders, recent, positions = [], [], {}
    for number, trader in enumerate(selection["traders"], 1):
        address = trader["address"]
        fills = market.fills(address, since, config["entries"]["maximum_fill_pages"])
        entries = smart.find_entries(fills or [], config["entries"])
        for entry in entries:
            recent.append({"trader": number, "address": address, **asdict(entry)})
            # An entry made before the choice says nothing about whether the choice was good. An
            # old one that is new here is the rest of an entry whose start left the window.
            key = f"{address}:{entry.coin}:{entry.side}:{entry.at_ms}"
            if entry.at_ms >= trader["sinceMs"] and (
                    key in followed or entry.at_ms > now_ms - 2 * smart.DAY_MS):
                followed.setdefault(key, {"gain": None}).update(asdict(entry))
        held = smart.read_positions(market.ask("clearinghouseState", user=address), prices, display)
        opened = {(entry.coin, entry.side): entry.at_ms for entry in entries}
        for row in held:
            row["openedAtMs"] = opened.get((row["coin"], row["side"]))
        positions[address] = held
        record = trader["record"]
        traders.append({
            "number": number, "address": address, "sinceMs": trader["sinceMs"],
            "record": {key: record[key] for key in ("entries", "days", "hitRate", "medianGain", "meanGain")},
            "positionCount": len(held), "positions": held[:display["positions_per_trader"]]})
    for row in followed.values():
        if row["gain"] is None:
            row["gain"] = scorer.gain(smart.Entry(*(row[key] for key in ("coin", "side", "at_ms", "price", "usd"))))
    after = smart.summarize([(row["at_ms"], row["gain"]) for row in followed.values() if row["gain"] is not None])
    recent.sort(key=lambda row: -row["at_ms"])
    coins = smart.shared_coins(positions)
    entries = [{"trader": row["trader"], "coin": row["coin"], "side": row["side"], "atMs": row["at_ms"],
                "price": row["price"], "usd": round(row["usd"]), "priceNow": prices.get(row["coin"])}
               for row in recent[:display["recent_entries"]]]
    for row in [*entries, *coins, *(row for trader in traders for row in trader["positions"])]:
        row["listed"] = row["coin"] in listed
    return {
        "readAtMs": now_ms, "selectedAtMs": selection["atMs"], "checked": selection["checked"],
        "passed": selection["passed"], "traders": traders, "coins": coins, "entries": entries,
        "afterChoice": {key: after[key] for key in ("entries", "hitRate", "medianGain")},
    }


def read_company(company: Mapping[str, Any], config: Mapping[str, Any], fetcher: Callable[..., bytes],
                 pause: Callable[[], None]) -> dict[str, Any] | None:
    """The newest report of current events (8-K), with its purchase when it can be read safely."""
    pause()
    recent = json.loads(fetcher(f"{config['sources']['filings']}CIK{company['cik']}.json"))["filings"]["recent"]
    base = f"{config['sources']['filing_documents']}{int(company['cik'])}/"
    newest = None
    for index, form in enumerate(recent["form"][:40]):
        if form != "8-K":
            continue
        folder = f"{base}{recent['accessionNumber'][index].replace('-', '')}/"
        item = {"id": company["id"], "kind": "FILING", "name": company["name"], "coin": company["coin"],
                "atMs": utc_ms(recent["acceptanceDateTime"][index]),
                "url": folder + recent["primaryDocument"][index], "purchase": None}
        newest = newest or item
        if company["reader"] is None:
            break
        pause()
        if company["reader"] == "STRATEGY_TABLE":
            item["purchase"] = smart.read_strategy_purchase(fetcher(item["url"]).decode("utf-8", "replace"))
        else:
            listing = json.loads(fetcher(f"{folder}index.json"))["directory"]["item"]
            for name in (row["name"] for row in listing if re.search(r"ex99.*\.htm$", row["name"])):
                pause()
                purchase = smart.read_bitmine_purchase(fetcher(folder + name).decode("utf-8", "replace"))
                if purchase:
                    item.update(purchase=purchase, url=folder + name)
                    break
        if item["purchase"]:
            return item
        if index >= 12:
            break
    return newest


def utc_ms(text: str) -> int:
    return round(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp() * 1000)


def read_article(writer: Mapping[str, Any], fetcher: Callable[..., bytes]) -> dict[str, Any]:
    item = ElementTree.fromstring(fetcher(writer["feed"])).find("channel/item")
    if item is None:
        raise ValueError("The feed has no article")
    url = item.findtext("link", "")
    if not url.startswith("https://"):
        raise ValueError("The article has no safe address")
    published = parsedate_to_datetime(item.findtext("pubDate", ""))
    return {"id": writer["id"], "kind": "ARTICLE", "name": writer["name"], "coin": None,
            "atMs": round(published.timestamp() * 1000), "url": url, "title": item.findtext("title", "")[:120]}


def warn(text: str) -> None:
    print(f"::warning::{text}")


def refresh(folder: Path, *, now_ms: int, config: Mapping[str, Any], fetcher: Callable[..., bytes] = fetch,
            sleep: Callable[[float], None] = time.sleep,
            listed: Callable[[], set[str]] | None = None) -> dict[str, Any]:
    state_file, view_file = folder / "state.json", folder / "view.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.is_file() else {}
    parts = state.setdefault("parts", {})
    worked = False
    market = Hyperliquid(config["sources"]["traders"], config["limits"]["hyperliquid_weight_per_minute"],
                         fetcher, sleep)
    try:
        coins = (listed or pionex_coins)()
    except ERRORS as error:
        warn(f"Pionex coin list: {error!r}")
        coins = set()
    try:
        parts["traders"] = read_traders(market, config, state, now_ms, coins)
        worked = True
    except ERRORS as error:
        # The last answer stays on the page with its own time.
        warn(f"Hyperliquid: {error!r}")
    known = {row["id"]: row for row in parts.get("publications", [])}
    if now_ms - state.get("publicationsAtMs", 0) >= config["limits"]["publications_every_hours"] * smart.HOUR_MS - 600_000:
        def pause() -> None:
            sleep(1 / config["limits"]["sec_requests_per_second"])

        jobs = [(row, lambda row=row: read_company(row, config, fetcher, pause)) for row in config["companies"]]
        jobs += [(row, lambda row=row: read_article(row, fetcher)) for row in config["writers"]]
        for source, read in jobs:
            try:
                if item := read():
                    known[source["id"]] = item
                    worked = True
            except ERRORS as error:
                warn(f"{source['id']}: {error!r}")
        state["publicationsAtMs"] = now_ms
        parts["publications"] = sorted(known.values(), key=lambda row: -row["atMs"])
    view = {
        "schema": VIEW_SCHEMA, "authority": False, "mode": "RESEARCH_DISPLAY_ONLY",
        "status": "READY" if parts.get("traders") else "NOT_BUILT",
        "traders": parts.get("traders"), "publications": parts.get("publications", []),
        "safetyBoundary": SAFETY_BOUNDARY,
    }
    folder.mkdir(parents=True, exist_ok=True)
    for path, value in ((state_file, state), (view_file, view)):
        path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Hyperliquid weight used: {market.weight}")
    if not worked:
        raise SystemExit("No source answered")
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
