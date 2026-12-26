"""A pullback account that risks a fixed small share, to compare with the leveraged accounts.

It buys strong coins that touched their nine-day average and closed above it again. The stop
decides the size, so every trade risks the same half percent, and all positions together have a
limit. Random accounts take the same coins and stop distances at a later moment.
Research only. Nothing here reads or changes the Paper account or qualifies a strategy.
"""
from __future__ import annotations

import hashlib
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import research_traders_v0_1 as base
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms
from crypto_autopilot.technical import _ema

STEP_MS, DAY_MS = base.STEP_MS, base.DAY_MS
DAY_BARS = DAY_MS // STEP_MS
FOUR_HOURS = 4 * 3_600_000
BARS = FOUR_HOURS // STEP_MS
Series = Mapping[str, base.RunningSeries]


@dataclass(frozen=True, slots=True)
class Entry:
    """A purchase at an open, with the stop a fixed share below it."""

    at_ms: int
    coin: str
    distance: float
    strength: float


class Coin:
    """Candles of one coin with the closes and averages of its complete days."""

    def __init__(self, series: base.RunningSeries, rules: Mapping[str, Any]) -> None:
        self.candles, self.funding = series.candles, series.funding
        self.first = self.candles[0].time_ms
        self.closes = tuple(c.close for c in self.candles[DAY_BARS - 1::DAY_BARS])
        self.fast = _ema(self.closes, rules["fast_ema_days"])
        self.slow = _ema(self.closes, rules["slow_ema_days"])

    def day(self, at_ms: int) -> int:
        """The last day that is over at this moment."""
        return (at_ms - self.first) // DAY_MS - 1

    def is_strong(self, day: int, rules: Mapping[str, Any]) -> bool:
        before = day - rules["strength_days"]
        if before < 0 or day >= len(self.closes) or self.slow[day - 1] is None:
            return False
        return (self.closes[day] >= self.closes[before] * (1 + rules["minimum_gain"])
                and self.closes[day] > self.slow[day] > self.slow[day - 1])

    def is_below_average(self, at_ms: int) -> bool:
        day = self.day(at_ms)
        return 0 <= day < len(self.closes) and self.closes[day] < (self.fast[day] or 0.0)


def entries(coins: Mapping[str, Coin], config: Mapping[str, Any]) -> list[Entry]:
    """Every pullback that ended, from closed bars only."""
    rules, found = config["rules"], []
    start, end = utc_ms(config["start_utc"]), utc_ms(config["end_utc"])
    recent = rules["touch_bars"] * BARS
    for name, coin in coins.items():
        last = min(end, coin.first + len(coin.candles) * STEP_MS)
        for at in range(start, last, FOUR_HOURS):
            day, bar = coin.day(at), (at - coin.first) // STEP_MS
            if bar < recent or not coin.is_strong(day, rules):
                continue
            low = min(c.low for c in coin.candles[bar - recent:bar])
            if not low <= coin.fast[day] < coin.candles[bar - 1].close:
                continue
            distance = 1 - low / coin.candles[bar].open
            if rules["minimum_stop"] <= distance <= rules["maximum_stop"]:
                gain = coin.closes[day] / coin.closes[day - rules["strength_days"]] - 1
                found.append(Entry(at, name, distance, gain))
    return found


def random_entries(real: Sequence[Entry], number: int, config: Mapping[str, Any]) -> list[Entry]:
    """The same coins and stops, each a random number of bars later."""
    def delay(entry: Entry) -> int:
        seed = hashlib.sha256(f"{number}|{entry.coin}|{entry.at_ms}".encode()).digest()
        return int.from_bytes(seed[:8]) % config["random"]["maximum_delay_bars"] + 1
    return [replace(entry, at_ms=entry.at_ms + delay(entry) * FOUR_HOURS) for entry in real]


def account(
    about: Mapping[str, Any], wanted: Sequence[Entry], coins: Mapping[str, Coin],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """Trade the entries in time order and value the account at each day's end."""
    rules, cost = config["rules"], config["costs_bps_per_side"]
    fee, slippage = cost["fee"] / 10_000, cost["slippage"] / 10_000
    start = utc_ms(config["start_utc"])
    through = min(utc_ms(config["end_utc"]),
                  max(coin.first + len(coin.candles) * STEP_MS for coin in coins.values()))
    capital = cash = float(config["virtual_equity_usd"])
    waiting: dict[int, list[Entry]] = {}
    for entry in wanted:
        waiting.setdefault(entry.at_ms, []).append(entry)
    payments = {name: {p.time_ms // STEP_MS * STEP_MS: p.rate for p in coin.funding}
                for name, coin in coins.items()}
    held: dict[str, dict[str, Any]] = {}
    closed: list[dict[str, Any]] = []
    days: list[float] = []

    def value(position: Mapping[str, Any]) -> float:
        return position["size"] * (position["price"] - position["entry"])

    def leave(name: str, raw: float, at_ms: int, reason: str) -> None:
        nonlocal cash
        position = held.pop(name)
        position["price"] = raw * (1 - slippage)
        charge = position["size"] * position["price"] * fee
        cash += value(position) - charge
        position["fees"] += charge
        closed.append({**row(name, position), "exitedAtMs": at_ms, "exitPrice": position["price"],
                       "exitReason": reason})

    def row(name: str, position: Mapping[str, Any]) -> dict[str, Any]:
        net = value(position) - position["fees"] - position["funding"]
        return {
            "coin": name, "side": "LONG", "enteredAtMs": position["at"],
            "entryPrice": position["entry"], "stopPrice": position["stop"],
            "notionalUsd": round(position["size"] * position["entry"], 2),
            "feesUsd": round(position["fees"], 4), "fundingUsd": round(position["funding"], 4),
            "netPnlUsd": round(net, 4), "r": round(net / position["risk"], 3)}

    for at in range(start, through, STEP_MS):
        if not at % DAY_MS:
            for name in [n for n in held if coins[n].is_below_average(at)]:
                bar = (at - coins[name].first) // STEP_MS
                if bar < len(coins[name].candles):
                    leave(name, coins[name].candles[bar].open, at, "trend_end")
        for entry in sorted(waiting.get(at, ()), key=lambda e: (-e.strength, e.coin)):
            coin = coins[entry.coin]
            bar = (at - coin.first) // STEP_MS
            if entry.coin in held or bar >= len(coin.candles):
                continue
            equity = cash + sum(value(p) for p in held.values())
            price = coin.candles[bar].open * (1 + slippage)
            stop = coin.candles[bar].open * (1 - entry.distance)
            room = rules["maximum_exposure"] * equity - sum(
                p["size"] * p["price"] for p in held.values())
            size = min(rules["risk_per_trade"] * equity / (price - stop), room / price)
            if size <= 0:
                continue
            charge = size * price * fee
            cash -= charge
            held[entry.coin] = {"at": at, "entry": price, "price": price, "stop": stop,
                                "size": size, "fees": charge, "funding": 0.0,
                                "risk": size * (price - stop)}
        for name in list(held):
            position, coin = held[name], coins[name]
            bar = (at - coin.first) // STEP_MS
            if bar >= len(coin.candles):
                continue
            candle = coin.candles[bar]
            # A position that opens at this moment does not take part in its payment.
            rate = payments[name].get(at, 0.0) if at > position["at"] else 0.0
            paid = rate * position["size"] * candle.open
            cash -= paid
            position["funding"] += paid
            position["price"] = candle.close
            if candle.low <= position["stop"]:
                leave(name, min(candle.open, position["stop"]), at + STEP_MS, "stop")
        if not (at + STEP_MS) % DAY_MS:
            days.append(round(cash + sum(value(p) for p in held.values()), 4))
    equity = cash + sum(value(p) for p in held.values())
    still = [{**row(name, p), "markPrice": p["price"]} for name, p in held.items()]
    return base.account_row(about, [*closed, *still], days, round(equity, 4),
                            capital=capital, start_ms=start)


def simulate(series: Series, config: Mapping[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The pullback account and its random accounts over the same candles."""
    end = utc_ms(config["end_utc"])
    coins = {name: Coin(replace(item, candles=tuple(
        c for c in item.candles if c.time_ms < end)), config["rules"])
        for name, item in series.items()}
    real = entries(coins, config)
    candidate = "pullback-" + sha256_json(config["rules"])[:12]
    main = account({"id": "fixed-risk-pullback", "name": config["name"], "candidateId": candidate},
                   real, coins, config)
    chance = [account({"id": f"random-{number:02d}", "candidateId": candidate},
                      random_entries(real, number, config), coins, config)
              for number in range(1, config["random"]["accounts"] + 1)]
    return main, chance


def luck(chance: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    returns = [row["returnPct"] for row in chance]
    return {"accounts": len(chance), "medianReturnPct": round(statistics.median(returns), 4),
            "bestReturnPct": max(returns)}


def review(
    row: Mapping[str, Any], chance: Sequence[Mapping[str, Any]], config: Mapping[str, Any]
) -> bool | None:
    """Whether the idea is worth one formal test, on the one day that the config fixed."""
    at = utc_ms(config["review"]["at_utc"])

    def value(item: Mapping[str, Any]) -> float | None:
        return next((day["equityUsd"] for day in item["days"] if day["atMs"] == at), None)

    now = value(row)
    if now is None:
        return None
    return (sum(trade["exitedAtMs"] <= at for trade in row["closed"])
            >= config["minimum_closed_trades_to_compare"]
            and now > max(float(config["virtual_equity_usd"]), *(value(item) for item in chance)))
