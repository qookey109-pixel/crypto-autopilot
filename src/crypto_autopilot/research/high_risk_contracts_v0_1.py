"""Leveraged paper accounts that show the return beside the share of liquidations.

Every day one position opens with a seventh of the account as isolated margin and lasts
seven days, so one lucky or unlucky entry does not decide the result. A liquidation loses
the whole margin of its position. Random accounts show what luck alone reaches.
Research only. Nothing here reads or changes the Paper account or qualifies a strategy.
"""
from __future__ import annotations

import hashlib
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cache
from typing import Any

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import research_traders_v0_1 as base
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

STEP_MS, DAY_MS = base.STEP_MS, base.DAY_MS
DAY_BARS = DAY_MS // STEP_MS
LIQUIDATION = "liquidation"
Series = Mapping[str, base.RunningSeries]


@dataclass(frozen=True, slots=True)
class Outcome:
    """One position per dollar of margin. ``days`` holds its value at each day's end."""

    entry_price: float
    price: float
    ends_ms: int | None
    reason: str
    value: float
    days: tuple[float, ...]
    fees: float
    funding: float

    def after(self, number: int) -> float:
        """Its value at the end of a day since the entry, or the last one that is known."""
        return self.days[number - 1] if number <= len(self.days) else self.value


class Market:
    """Positions and signals over the stored candles. Equal positions are calculated once."""

    def __init__(self, series: Series, config: Mapping[str, Any]) -> None:
        self.config = config
        self.rates = config["liquidation"]["rates"]
        end_ms = utc_ms(config["end_utc"])
        self.series = {coin: replace(series[coin], candles=tuple(
            c for c in series[coin].candles if c.time_ms < end_ms)) for coin in self.rates}
        self.first = {coin: item.candles[0].time_ms for coin, item in self.series.items()}
        cost = config["costs_bps_per_side"]
        self.fee, self.slippage = cost["fee"] / 10_000, cost["slippage"] / 10_000
        self.outcome = cache(self._outcome)
        self.strongest = cache(self._strongest)

    def _bar(self, coin: str, at_ms: int) -> int:
        return (at_ms - self.first[coin]) // STEP_MS

    def past_return(self, coin: str, day_ms: int) -> float | None:
        """The return over the last closed days. None without all of these candles."""
        candles, end = self.series[coin].candles, self._bar(coin, day_ms) - 1
        start = end - self.config["lookback_days"] * DAY_BARS
        if start < 0 or end >= len(candles):
            return None
        return candles[end].close / candles[start].close - 1

    def _strongest(self, day_ms: int) -> str:
        found = {coin: value for coin in self.series
                 if (value := self.past_return(coin, day_ms)) is not None}
        return max(sorted(found), key=found.__getitem__)

    def signal(self, direction: str, day_ms: int, leverage: int) -> tuple[str, int]:
        if direction == "btc-long":
            return "BTC", 1
        if direction == "btc-trend":
            return "BTC", 1 if (self.past_return("BTC", day_ms) or 0.0) > 0 else -1
        if direction == "strongest":
            return self.strongest(day_ms), 1
        # Anything else is a random account. Its name, the day and the leverage are the seed.
        draw = hashlib.sha256(f"{direction}|{day_ms}|{leverage}".encode()).digest()
        coins = sorted(self.series)
        return coins[int.from_bytes(draw[:8]) % len(coins)], 1 if draw[8] % 2 else -1

    def _outcome(self, coin: str, side: int, day_ms: int, leverage: int) -> Outcome | None:
        item, rate = self.series[coin], self.rates[coin]
        start = self._bar(coin, day_ms)
        stop = start + self.config["batches"]["holding_days"] * DAY_BARS
        candles = item.candles
        if not 0 <= start < len(candles):
            return None
        entry = candles[start].open * (1 + side * self.slippage)
        size = leverage / entry
        fees, funding = leverage * self.fee, 0.0
        payments = [p for p in item.funding if p.time_ms > day_ms]
        due, days = 0, []

        def worth(price: float) -> float:
            return 1 - fees - funding + side * size * (price - entry)

        for index in range(start, min(stop, len(candles))):
            candle = candles[index]
            while due < len(payments) and payments[due].time_ms < candle.time_ms + STEP_MS:
                funding += side * payments[due].rate * size * candle.open
                due += 1
            worst = candle.low if side > 0 else candle.high
            if worth(worst) <= rate * size * worst:
                return Outcome(entry, worst, candle.time_ms + STEP_MS, LIQUIDATION, 0.0,
                               tuple(days), fees, funding)
            if (index - start + 1) % DAY_BARS == 0:
                days.append(worth(candle.close))
        finished = stop < len(candles)
        raw = candles[stop].open if finished else candles[-1].close
        price = raw * (1 - side * self.slippage)
        fees += size * price * self.fee
        return Outcome(entry, price, day_ms + (stop - start) * STEP_MS if finished else None,
                       "max_holding_time" if finished else base.OPEN,
                       max(0.0, worth(price)), tuple(days), fees, funding)


def account(
    direction: str, name: str, leverage: int, market: Market, *, capital: float, start_ms: int,
) -> dict[str, Any]:
    """Open one position a day, value all of them at each day's end and describe the account."""
    config, through = market.config, max(item.end_ms for item in market.series.values())
    slots, holding = config["batches"]["slots"], config["batches"]["holding_days"]
    cash, held, rows, values = capital, [], [], []
    for day_ms in range(start_ms, max(through, start_ms), DAY_MS):
        still = []
        for margin, opened, outcome, row in held:
            if outcome.ends_ms is not None and outcome.ends_ms <= day_ms:
                cash += margin * outcome.value
            else:
                still.append((margin, opened, outcome, row))
        held = still
        # A position that has ended pays out at its end, so only the running ones are valued.
        equity = cash + sum(margin * outcome.after((day_ms - opened) // DAY_MS)
                            for margin, opened, outcome, _ in held)
        margin = min(cash, equity / slots)
        coin, side = market.signal(direction, day_ms, leverage)
        outcome = market.outcome(coin, side, day_ms, leverage) if margin > 0 else None
        if outcome:
            cash -= margin
            row = {
                "coin": coin, "side": "LONG" if side > 0 else "SHORT", "enteredAtMs": day_ms,
                "entryPrice": outcome.entry_price, "notionalUsd": round(margin * leverage, 2),
                "marginUsd": round(margin, 2), "feesUsd": round(margin * outcome.fees, 4),
                "fundingUsd": round(margin * outcome.funding, 4),
                "netPnlUsd": round(margin * (outcome.value - 1), 4),
                "returnPct": round((outcome.value - 1) * 100, 2)}
            rows.append({**row, "markPrice": outcome.price} if outcome.ends_ms is None else {
                **row, "exitedAtMs": outcome.ends_ms, "exitPrice": outcome.price,
                "exitReason": outcome.reason})
            held.append((margin, day_ms, outcome, row))
        closes = day_ms + DAY_MS
        if closes <= through:
            values.append(round(cash + sum(margin * outcome.after((closes - opened) // DAY_MS)
                                           for margin, opened, outcome, _ in held), 4))
    equity = cash + sum(margin * outcome.value for margin, _, outcome, _ in held)
    output = base.account_row({
        "id": f"{direction}-{leverage}x", "name": f"{name} {leverage} 倍",
        "direction": direction, "leverage": leverage,
        "candidateId": "risk-" + sha256_json([direction, leverage, slots, holding,
                                              config["lookback_days"]])[:12],
    }, rows, values, round(equity, 4), capital=capital, start_ms=start_ms)
    return {**output, **positions(output["closed"])}


def positions(closed: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """How the finished positions ended, as a share of the margin that each one risked."""
    results = [row["returnPct"] for row in closed]
    lost = sum(row["exitReason"] == LIQUIDATION for row in closed)
    return {
        "liquidatedCount": lost,
        "liquidatedPct": round(lost / len(closed) * 100, 2) if closed else None,
        "medianPositionPct": round(statistics.median(results), 2) if closed else None,
        "bestPositionPct": max(results, default=None),
    }


def simulate(
    series: Series, config: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The accounts of the three ideas, then the random accounts, over the same candles."""
    market = Market(series, config)
    options = {"capital": float(config["virtual_equity_usd"]),
               "start_ms": utc_ms(config["start_utc"])}
    rows = [account(direction, about["name"], leverage, market, **options)
            for direction, about in config["directions"].items()
            for leverage in config["leverages"]]
    chance = [account(f"random-{number:02d}", "隨機", leverage, market, **options)
              for leverage in config["leverages"]
              for number in range(1, config["random"]["accounts"] + 1)]
    return rows, chance


def luck(chance: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """What the random accounts of each leverage reached together."""
    output = []
    for leverage in sorted({row["leverage"] for row in chance}):
        same = [row for row in chance if row["leverage"] == leverage]
        returns = [row["returnPct"] for row in same]
        closed = [trade for row in same for trade in row["closed"]]
        output.append({
            "leverage": leverage, "accounts": len(same), "closedCount": len(closed),
            "medianReturnPct": round(statistics.median(returns), 4),
            "bestReturnPct": max(returns), "worstReturnPct": min(returns), **positions(closed)})
    return output


def mix(
    view: Mapping[str, Any], config: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Equal parts of three league analysts from this start. None before a day has ended."""
    about, start = config["mix"], utc_ms(config["start_utc"])
    capital = float(config["virtual_equity_usd"])
    known = {row["id"]: row for row in [*view.get("traders", ()), *view.get("lateTraders", ())]}
    parts = []
    for name in about["analysts"]:
        days = {day["atMs"]: day["equityUsd"] for day in known[name]["days"]}
        if start not in days:
            return None
        parts.append({at: value / days[start] for at, value in days.items() if at > start})
    times = sorted(set.intersection(*(set(part) for part in parts)))
    if not times:
        return None
    values = [round(capital * statistics.fmean(part[at] for part in parts), 4) for at in times]
    return {
        **base.account_row({"id": about["id"], "name": about["name"], "candidateId": about["id"]},
                           (), values, values[-1], capital=capital, start_ms=start),
        "parts": [{"id": name, "name": known[name]["name"],
                   "returnPct": round((part[times[-1]] - 1) * 100, 4)}
                  for name, part in zip(about["analysts"], parts, strict=True)],
    }


def review(
    rows: Sequence[Mapping[str, Any]], chance: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> list[str] | None:
    """The ideas that are worth one formal test, on the one day that the config fixed."""
    at, capital = utc_ms(config["review"]["at_utc"]), float(config["virtual_equity_usd"])

    def value(row: Mapping[str, Any]) -> float | None:
        return next((day["equityUsd"] for day in row["days"] if day["atMs"] == at), None)

    if value(rows[0]) is None:
        return None
    fewest = config["minimum_closed_trades_to_compare"]

    def good(row: Mapping[str, Any]) -> bool:
        best = max(value(other) for other in chance if other["leverage"] == row["leverage"])
        return (sum(trade["exitedAtMs"] <= at for trade in row["closed"]) >= fewest
                and value(row) > max(capital, best))

    return [name for name in config["directions"]
            if all(good(row) for row in rows if row["direction"] == name)]
