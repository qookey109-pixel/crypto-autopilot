"""Choose traders by how prices moved after their entries, and describe what they hold.

Pure calculations on public account data. The result is shown on the dashboard. No
strategy and no simulated account reads it.
"""
from __future__ import annotations

import html
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from math import sqrt
from statistics import fmean, median, stdev

HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
BAR_MS = 4 * HOUR_MS


@dataclass(frozen=True)
class Entry:
    coin: str
    side: str
    at_ms: int
    price: float
    usd: float


def is_perpetual(coin: str) -> bool:
    """Spot pairs look like @107 or PURR/USDC, markets of other operators like xyz:TSLA."""
    return not any(mark in coin for mark in "@/:")


def candidates(rows: Iterable[Mapping], rules: Mapping) -> list[str]:
    """Return the addresses worth a closer look, largest all-time profit first."""
    found = []
    for row in rows:
        windows = dict(row["windowPerformances"])
        account = float(row["accountValue"])
        profit = float(windows["allTime"]["pnl"])
        month = windows["month"]
        if (account >= rules["minimum_account_usd"]
                and profit >= rules["minimum_all_time_profit_usd"]
                and float(month["pnl"]) > rules["minimum_month_profit_usd"]
                and 0 < float(month["vlm"]) <= account * rules["maximum_month_volume_to_account"]):
            found.append((-profit, row["ethAddress"].lower()))
    return [address for _, address in sorted(found)[:rules["count"]]]


def find_entries(fills: Iterable[Mapping], rules: Mapping) -> list[Entry]:
    """Join the fills that open a position into entries, oldest first."""
    groups: list[dict] = []
    current: dict[tuple[str, str], dict] = {}
    for fill in sorted(fills, key=lambda row: (row["time"], row["tid"])):
        coin = fill["coin"]
        if not is_perpetual(coin):
            continue
        price, start = float(fill["px"]), float(fill["startPosition"])
        end = start + float(fill["sz"]) * (1 if fill["side"] == "B" else -1)
        # Size that reduces a position is no entry. A flip opens only the part beyond zero.
        opened = abs(end) if start * end < 0 else abs(end) - abs(start)
        if opened <= 0:
            continue
        key = coin, "LONG" if end > 0 else "SHORT"
        group = current.get(key)
        if group is None or fill["time"] - group["at_ms"] >= rules["merge_hours"] * HOUR_MS:
            if start * end > 0 and abs(start) * price >= rules["flat_below_usd"]:
                continue  # Adds to a position from before.
            group = current[key] = {"key": key, "at_ms": fill["time"], "size": 0.0, "usd": 0.0}
            groups.append(group)
        group["size"] += opened
        group["usd"] += opened * price
    return [Entry(*group["key"], group["at_ms"], group["usd"] / group["size"], group["usd"])
            for group in groups if group["usd"] >= rules["minimum_usd"]]


def entry_gain(entry: Entry, closes: Mapping[int, float], after_hours: int) -> float | None:
    """How much further the price went than the coin's average move, or None if unknown.

    `closes` maps the end of each four-hour bar to its close.
    """
    after = after_hours * HOUR_MS
    end = -(-(entry.at_ms + after) // BAR_MS) * BAR_MS
    if end not in closes:
        return None
    usual = fmean(closes[time + after] / price - 1 for time, price in closes.items()
                  if time + after in closes)
    direction = 1 if entry.side == "LONG" else -1
    return direction * (closes[end] / entry.price - 1 - usual)


def summarize(scored: Sequence[tuple[int, float]]) -> dict:
    """Describe (time, gain) pairs. Entries of one day are often one decision, so they share a vote."""
    days = defaultdict(list)
    for at_ms, gain in scored:
        days[at_ms // DAY_MS].append(gain)
    daily = [fmean(days[day]) for day in sorted(days)]
    spread = stdev(daily) if len(daily) > 1 else 0.0
    return {
        "entries": len(scored),
        "days": len(daily),
        "hitRate": sum(gain > 0 for _, gain in scored) / len(scored) if scored else None,
        "medianGain": median(gain for _, gain in scored) if scored else None,
        "meanGain": fmean(daily) if daily else None,
        "certainty": fmean(daily) / (spread / sqrt(len(daily))) if spread else 0.0,
        "halves": [fmean(part) for part in (daily[:len(daily) // 2], daily[len(daily) // 2:]) if part],
    }


def qualifies(summary: Mapping, rules: Mapping) -> bool:
    return (summary["entries"] >= rules["minimum_entries"] and summary["days"] >= rules["minimum_days"]
            and summary["hitRate"] >= rules["minimum_hit_rate"] and summary["medianGain"] > 0
            and min(summary["halves"]) > 0)


def choose(summaries: Mapping[str, Mapping], rules: Mapping, count: int) -> list[str]:
    passed = [address for address, summary in summaries.items() if qualifies(summary, rules)]
    return sorted(passed, key=lambda address: (-summaries[address]["certainty"], address))[:count]


def read_positions(state: Mapping, prices: Mapping[str, float], rules: Mapping) -> list[dict]:
    """The open perpetual positions of one account, largest first."""
    account = float(state["marginSummary"]["accountValue"])
    rows = []
    for item in state["assetPositions"]:
        position = item["position"]
        size, usd = float(position["szi"]), float(position["positionValue"])
        coin = position["coin"]
        if not size or usd < rules["minimum_position_usd"] or coin not in prices:
            continue
        entry = float(position["entryPx"])
        rows.append({
            "coin": coin, "side": "LONG" if size > 0 else "SHORT", "usd": round(usd),
            "entryPrice": entry, "price": prices[coin],
            "gainPct": (prices[coin] / entry - 1) * (100 if size > 0 else -100),
            "accountShare": usd / account if account > 0 else None,
        })
    return sorted(rows, key=lambda row: -row["usd"])


def shared_coins(positions: Mapping[str, Sequence[Mapping]]) -> list[dict]:
    """Coins that at least two of the traders hold, most holders first."""
    held = defaultdict(list)
    for rows in positions.values():
        for row in rows:
            held[row["coin"]].append(row)
    coins = []
    for coin, rows in held.items():
        if len(rows) < 2:
            continue
        sides = {}
        for side in ("LONG", "SHORT"):
            part = [row for row in rows if row["side"] == side]
            usd = sum(row["usd"] for row in part)
            size = sum(row["usd"] / row["price"] for row in part)
            sides[side.lower()] = {
                "traders": len(part), "usd": usd,
                "entryPrice": sum(row["usd"] / row["price"] * row["entryPrice"] for row in part) / size
                if size else None,
            }
        coins.append({"coin": coin, "price": rows[0]["price"], **sides})
    return sorted(coins, key=lambda row: (
        -abs(row["long"]["traders"] - row["short"]["traders"]),
        -(row["long"]["usd"] + row["short"]["usd"])))


def plain_text(document: str) -> str:
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>|<[^>]+>", " ", document)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _number(text: str) -> float:
    return float(text.replace(",", ""))


def read_strategy_purchase(document: str) -> dict | None:
    """Read the table of Strategy's weekly report. The figures must agree with each other."""
    number, money = r"([\d,]+)", r"\$\s*([\d,]+(?:\.\d+)?)"
    row = re.compile(rf"\b{number}\s+{money}\s+{money}\s+{number}\s+{money}\s+{money}")
    for match in row.finditer(plain_text(document)):
        bought, millions, average, held, billions, held_average = map(_number, match.groups())
        if (bought and held and abs(bought * average / (millions * 1e6) - 1) < .01
                and abs(held * held_average / (billions * 1e9) - 1) < .01):
            return {"bought": bought, "averagePrice": average, "usd": millions * 1e6, "held": held}
    return None


def read_bitmine_purchase(document: str) -> dict | None:
    text = plain_text(document)
    bought = re.search(r"past week, we acquired ([\d,]+) ETH", text)
    held = re.search(r"comprised of ([\d,]+) ETH", text)
    if not bought or not held:
        return None
    return {"bought": _number(bought[1]), "averagePrice": None, "usd": None, "held": _number(held[1])}
