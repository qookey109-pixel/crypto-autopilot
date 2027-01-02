"""An analyst whose orders are chosen by small trained trees. Paper only, research only.

The idea follows a public lesson of richmanbtc: after every closed 15-minute candle, place a limit
order half a usual range away only when a model expects it to earn money after costs. The signals,
the trees, the stop and the coins are choices of this project. He says that he uses no stop.

Every signal looks back a fixed number of candles, so the same candle gives the same numbers in
training, in the history check and live. An order uses the newest model whose training ended before
it. Nothing is trained here.
"""
from __future__ import annotations

import json
import statistics
from bisect import bisect_right
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from crypto_autopilot.lineage import sha256_bytes
from crypto_autopilot.research import analyst_seven_v0_1 as seven
from crypto_autopilot.research.analyst_seven_v0_1 import (
    LONG, SHORT, STEP_MS, Analyst, Coin, Part, Plan, at_day,
)
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

ROOT = Path(__file__).resolve().parents[3]
RANGE_BARS, MEMORY_BARS = 14, 97
SIGNALS = (
    "move_1", "move_2", "move_4", "move_8", "move_16", "move_32", "move_96",
    "mean_5", "mean_14", "mean_30", "mean_96", "spread_5", "spread_30",
    "place_14", "place_96", "strength_14", "flow_14", "slope_14", "body", "bar_range",
    "range", "range_change", "volume_1", "volume_4")
TARGETS = ("buy", "sell", "high", "low")


# Signals and results ------------------------------------------------------------------------


def _trailing(values: np.ndarray, bars: int) -> np.ndarray:
    """A view with the last ``bars`` values of each candle. The first rows repeat the start."""
    padded = np.concatenate([np.repeat(values[:1], bars - 1), values])
    return np.lib.stride_tricks.sliding_window_view(padded, bars)


def _ratio(one: np.ndarray, other: np.ndarray) -> np.ndarray:
    return np.divide(one, other, out=np.zeros_like(one), where=other > 0)


def usual_range(bars: np.ndarray) -> np.ndarray:
    """The plain mean of the last true ranges."""
    high, low, close = bars[:, 1], bars[:, 2], bars[:, 3]
    before = np.concatenate([close[:1], close[:-1]])
    reach = np.maximum(high, before) - np.minimum(low, before)
    return _trailing(reach, RANGE_BARS).mean(axis=1)


def signals(bars: np.ndarray) -> np.ndarray:
    """One row for each candle (open, high, low, close, volume), known when it has closed."""
    opened, high, low, close, volume = bars.T
    unit = usual_range(bars)
    step = np.diff(close, prepend=close[:1])
    columns = [_ratio(close - np.concatenate([np.repeat(close[:1], n), close])[:len(close)], unit)
               for n in (1, 2, 4, 8, 16, 32, 96)]
    columns += [_ratio(close - _trailing(close, n).mean(axis=1), unit) for n in (5, 14, 30, 96)]
    columns += [_ratio(_trailing(close, n).std(axis=1), unit) for n in (5, 30)]
    for n in (14, 96):
        bottom, top = _trailing(low, n).min(axis=1), _trailing(high, n).max(axis=1)
        columns.append(_ratio(close - bottom, top - bottom))
    moves = _trailing(step, 14)
    columns.append(_ratio(np.clip(moves, 0, None).sum(axis=1), np.abs(moves).sum(axis=1)))
    money = _trailing(volume * np.sign(step), 14)
    columns.append(_ratio(money.sum(axis=1), np.abs(money).sum(axis=1)))
    weight = np.arange(14) - 6.5
    columns.append(_ratio(_trailing(close, 14) @ weight / (weight @ weight), unit))
    columns.append(_ratio(close - opened, high - low))
    columns.append(_ratio(high - low, unit))
    columns.append(unit / close)
    columns.append(_ratio(unit, _trailing(unit, 64).mean(axis=1)))
    usual = _trailing(volume, 96).mean(axis=1)
    columns += [_ratio(volume, usual), _ratio(_trailing(volume, 4).mean(axis=1), usual)]
    return np.stack(columns, axis=1).astype(np.float32)


def results(bars: np.ndarray, side: int, rules: Mapping[str, Any], cost: float) -> np.ndarray:
    """What an order after each candle earned, in units of its risk, as the account counts it.

    An order without a trade earned 0. The last rows, whose outcome is not known, are nan.
    """
    opened, close = side * bars[:, 0], side * bars[:, 3]
    high, low = (bars[:, 1], bars[:, 2]) if side > 0 else (-bars[:, 2], -bars[:, 1])
    unit, hold, count = usual_range(bars), rules["hold_bars"], len(bars)
    limit, target = close - rules["distance"] * unit, close + rules["distance"] * unit
    stop = limit - rules["stop_ranges"] * unit
    known = max(0, count - hold - 2)

    def at(values: np.ndarray, later: int) -> np.ndarray:
        return values[later:later + known]
    limit, target, stop = limit[:known], target[:known], stop[:known]
    stopped = at(low, 1) <= stop
    filled = (at(low, 1) < limit) & (at(opened, 1) > stop) & (stopped | (at(high, 1) < target))
    price = np.where(stopped, stop, np.nan)
    for later in range(2, hold + 2):
        free = np.isnan(price)
        price = np.where(free & (at(opened, later) <= stop), at(opened, later), price)
        free = np.isnan(price)
        price = np.where(free & (at(low, later) <= stop), stop, price)
        free = np.isnan(price)
        price = np.where(free & (at(high, later) > target), target, price)
    price = np.where(np.isnan(price), at(opened, hold + 2), price)
    gain = price - limit - cost * (np.abs(price) + np.abs(limit))
    risk = limit - stop + cost * (np.abs(limit) + np.abs(stop))
    output = np.full(count, np.nan)
    output[:known] = np.where(filled, _ratio(gain, risk), 0.0)
    return output


def next_edges(bars: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """How far the next candle reached above and below this close, in usual ranges."""
    unit, close, output = usual_range(bars)[:-1], bars[:-1, 3], []
    for column in (1, 2):
        output.append(np.append(_ratio(bars[1:, column] - close, unit), np.nan))
    return output[0], output[1]


# Trees --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Forest:
    """Trees as flat arrays. A negative child -k-1 is leaf k."""

    signal: np.ndarray
    threshold: np.ndarray
    left: np.ndarray
    right: np.ndarray
    value: np.ndarray

    @classmethod
    def of(cls, trees: Sequence[Mapping[str, Sequence[float]]]) -> Forest:
        def table(key: str, kind: type) -> np.ndarray:
            output = np.zeros((len(trees), max(len(tree[key]) for tree in trees)), kind)
            for row, tree in zip(output, trees, strict=True):
                row[:len(tree[key])] = tree[key]
            return output
        return cls(table("signal", np.int32), table("threshold", np.float32),
                   table("left", np.int32), table("right", np.int32), table("value", np.float64))

    def predict(self, rows: np.ndarray) -> np.ndarray:
        total = np.zeros(len(rows))
        lines = np.arange(len(rows))
        for t in range(len(self.signal)):
            node = np.zeros(len(rows), np.int32)
            while (open_ := node >= 0).any():
                here, line = node[open_], lines[open_]
                down = rows[line, self.signal[t, here]] <= self.threshold[t, here]
                node[open_] = np.where(down, self.left[t, here], self.right[t, here])
            total += self.value[t, -node - 1]
        return total


@dataclass(frozen=True)
class Models:
    """The trees of every training, each with the time from which it may be used."""

    from_ms: tuple[int, ...]
    forests: tuple[Mapping[str, Forest], ...]

    def number(self, at_ms: int) -> int:
        """The newest usable training, or -1 before the first one."""
        return bisect_right(self.from_ms, at_ms) - 1


@lru_cache(maxsize=2)
def load_models(path: str, sha256: str) -> Models:
    content = (ROOT / path).read_bytes()
    if sha256_bytes(content) != sha256:
        raise ValueError("The stored model differs from the one that the rules name")
    data = json.loads(content)
    if tuple(data["signals"]) != SIGNALS:
        raise ValueError("The model was trained on other signals")
    for row in data["trainings"]:
        if utc_ms(row["train_end_exclusive_utc"]) > utc_ms(row["use_from_utc"]):
            raise ValueError("A model may not trade in its own training time")
    return Models(tuple(utc_ms(row["use_from_utc"]) for row in data["trainings"]), tuple(
        {name: Forest.of(row["forests"][name]) for name in TARGETS} for row in data["trainings"]))


# Orders -------------------------------------------------------------------------------------


def month_start(at_ms: int) -> int:
    day = datetime.fromtimestamp(at_ms / 1000, UTC)
    return int(datetime(day.year, day.month, 1, tzinfo=UTC).timestamp() * 1000)


class ModelOrders(Analyst):
    """A limit order where the trees expect a profit after costs."""

    # An order lives for one candle, so the next one may follow at once.
    renews = True

    def see(self, market: Mapping[str, Coin], facts: Mapping[str, Any] | None = None) -> None:
        super().see(market, facts)
        self._largest: dict[int, set[str]] = {}

    def largest(self, month_ms: int) -> set[str]:
        """The coins with the largest usual turnover in the 30 days before this month."""
        if month_ms not in self._largest:
            usual = {}
            for name, coin in self.market.items():
                day = at_day(coin, month_ms)
                if day >= 30 and month_ms <= coin.end:
                    usual[name] = statistics.median(coin.turnover(i) for i in range(day - 30, day))
            self._largest[month_ms] = set(sorted(
                usual, key=lambda name: (-usual[name], name))[:self.rules["largest_coins"]])
        return self._largest[month_ms]

    def view(self, coin: Coin, start_ms: int) -> tuple[int, np.ndarray, dict[str, np.ndarray]]:
        """The first candle, the usual ranges and what the trees say after each candle."""
        key = "model_view", self.rules["model_sha256"], start_ms
        kept = coin.__dict__.setdefault("_kept", {})
        if key not in kept:
            models = load_models(self.rules["model"], self.rules["model_sha256"])
            first = max(coin.index(max(start_ms, coin.first)) - 1, MEMORY_BARS + 64)
            rows = [(c.open, c.high, c.low, c.close, c.volume)
                    for c in coin.candles[max(0, first - MEMORY_BARS - 64):]]
            skipped = min(first, len(coin.candles)) - max(0, first - MEMORY_BARS - 64)
            bars = np.array(rows, dtype=float).reshape(-1, 5)
            said = {name: np.full(max(0, len(bars) - skipped), np.nan) for name in TARGETS}
            unit = np.zeros(0)
            if len(bars) > skipped:
                table, unit = signals(bars)[skipped:], usual_range(bars)[skipped:]
                times = coin.first + (first + 1 + np.arange(len(table))) * STEP_MS
                for number, forests in enumerate(models.forests):
                    now = times >= models.from_ms[number]
                    if number + 1 < len(models.from_ms):
                        now &= times < models.from_ms[number + 1]
                    months = {month_start(int(at)) for at in times[now][::96 * 7]} | (
                        {month_start(int(times[now][-1]))} if now.any() else set())
                    if not any(coin.name in self.largest(month) for month in months):
                        continue
                    for name, forest in forests.items():
                        said[name][now] = forest.predict(table[now])
            kept[key] = first, unit, said
        return kept[key]

    def plans(self, coin: Coin, start_ms: int) -> Iterable[Plan]:
        first, unit, said = self.view(coin, start_ms)
        for i in np.flatnonzero(self.wanted(said)):
            bar = first + int(i)
            at = coin.first + (bar + 1) * STEP_MS
            if start_ms <= at < coin.end and unit[i] > 0 and (
                    coin.name in self.largest(month_start(at))):
                plan = self.order(coin, at, coin.candles[bar].close, float(unit[i]),
                                  {name: float(values[i]) for name, values in said.items()})
                if plan:
                    yield plan

    def wanted(self, said: Mapping[str, np.ndarray]) -> np.ndarray:
        return np.fmax(said["buy"], said["sell"]) > self.rules["minimum_expected_r"]

    def order(self, coin: Coin, at: int, close: float, unit: float,
              said: Mapping[str, float]) -> Plan | None:
        side = LONG if said["buy"] >= said["sell"] else SHORT
        distance = self.rules["distance"] * unit
        return self.place(coin, side, at, side * close - distance, side * close + distance, unit,
                          max(said["buy"], said["sell"]))

    def place(self, coin: Coin, side: int, at: int, limit: float, target: float, unit: float,
              rank: float) -> Plan | None:
        """Prices are upside up. The order waits for one candle and is out after a few more."""
        limit, target = coin.toward_entry(limit), coin.toward_entry(target)
        stop = limit - self.rules["stop_ranges"] * unit
        if not stop < limit < target or side > 0 and stop <= 0 or side < 0 and target >= 0:
            return None
        return Plan(at, coin.name, side, (Part(1.0, abs(stop), abs(target)),),
                    leaves_ms=at + (self.rules["hold_bars"] + 1) * STEP_MS, rank=rank,
                    limit=abs(limit), expires_ms=at + STEP_MS)


class EdgeOrders(ModelOrders):
    """Predict how far the next candle reaches, and wait at the edge that fits the direction."""

    def wanted(self, said: Mapping[str, np.ndarray]) -> np.ndarray:
        return np.abs(said["high"] + said["low"]) >= self.rules["minimum_lean"]

    def order(self, coin: Coin, at: int, close: float, unit: float,
              said: Mapping[str, float]) -> Plan | None:
        side = LONG if said["high"] + said["low"] > 0 else SHORT
        below, above = (said["low"], said["high"]) if side > 0 else (-said["high"], -said["low"])
        if below >= 0 or above <= 0:
            return None
        plan = self.place(coin, side, at, side * close + below * unit, side * close + above * unit,
                          unit, abs(said["high"] + said["low"]))
        if plan is None or self.net_reward(plan.limit, plan.parts) < self.rules["minimum_net_reward"]:
            return None
        return plan


seven.KINDS.update({"MODEL_ORDERS": ModelOrders, "EDGE_ORDERS": EdgeOrders})
