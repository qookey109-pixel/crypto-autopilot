"""Rolling comparison of external forecasters on closed public candles.

Every forecast uses only candles closed at its starting point. Starting points are one
day apart, so the targets of one horizon never overlap. Research evidence only.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from statistics import fmean, stdev
from typing import Any

from crypto_autopilot.research.forecast_bands_v0_1 import (
    Candle,
    candle_problem,
    read_band,
)
from crypto_autopilot.research.forecast_ensemble_v0_1 import evaluate_ensemble
from crypto_autopilot.research.forecast_model_trial_v0_1 import (
    Context,
    Predictor,
    Reply,
    Series,
    last_close,
    path_rows,
    score_series,
    summarize,
    window_mean,
)

SCOPE = "PUBLIC_HISTORY_RESEARCH_ONLY"
HOUR_MS = 3_600_000


@dataclass(frozen=True)
class Market:
    """Contiguous closed hourly candles and the market state known after each one."""

    symbol: str
    candles: tuple[Candle, ...]
    states: tuple[str, ...]


@dataclass(frozen=True)
class Layout:
    window: int
    horizons: tuple[int, ...]
    step: int
    per_block: int
    blocks: int

    @property
    def block_rows(self) -> int:
        return self.window + self.step * self.per_block

    def first_row(self, rows: int) -> int:
        """Use the most recent blocks. Older candles only warm up the market state."""
        first = rows - self.window - self.step * self.per_block * self.blocks
        if first < 0 or max(self.horizons) > self.step:
            raise ValueError("not enough history or overlapping targets")
        return first


def split(markets: list[Market], layout: Layout) -> tuple[list[Series], list[tuple[str, ...]],
                                                          tuple[Context, ...]]:
    """Cut each market into consecutive blocks and list the forecast starting points."""
    series, states, contexts = [], [], []
    for market in markets:
        if len(market.candles) != len(market.states):
            raise ValueError("expected one market state per candle")
        first = layout.first_row(len(market.candles))
        for block in range(layout.blocks):
            start = first + block * layout.step * layout.per_block
            end = start + layout.block_rows
            series.append((market.symbol, block, market.candles[start:end]))
            states.append(market.states[start:end])
            for number in range(layout.per_block):
                origin = start + layout.window - 1 + number * layout.step
                contexts.append((origin,
                                 market.candles[origin - layout.window + 1:origin + 1]))
    return series, states, tuple(contexts)


def _pad(replies: list[Reply], layout: Layout) -> list[Reply]:
    """The last row of a block starts the next block, so its forecast is never due here."""
    blank: Reply = ((None,) * len(layout.horizons), None)
    padded: list[Reply] = []
    for at in range(0, len(replies), layout.per_block):
        padded += [*replies[at:at + layout.per_block], blank]
    return padded


def _block_t(ours: dict, base: dict, horizon: int, blocks: int, read: Any) -> dict:
    """Test the error difference with one value per block, averaged over the symbols."""
    scale = {symbol: fmean(read(run["horizons"][horizon]["all"]) for run in runs)
             for symbol, runs in base.items()}
    gains = {symbol: [] for symbol in base}
    for symbol in base:
        for block in range(blocks):
            mine = ours[symbol][block]["horizons"][horizon]["all"]
            if not mine["scored"]:
                return {"improvement": None, "t": None, "by_symbol": None}
            other = base[symbol][block]["horizons"][horizon]["all"]
            gains[symbol].append((read(other) - read(mine)) / scale[symbol])
    values = [fmean(gains[symbol][block] for symbol in gains) for block in range(blocks)]
    spread = stdev(values)
    return {"improvement": fmean(values),
            "t": fmean(values) / (spread / math.sqrt(blocks)) if spread else None,
            "blocks_improved": sum(v > 0 for v in values),
            "by_symbol": {symbol: fmean(own) for symbol, own in gains.items()}}


def _point(group: dict) -> float:
    return group["mae"]


def _range(group: dict) -> float:
    return fmean(group["quantile_loss"].values())


def evaluate(
    predictors: dict[str, tuple[Predictor, bool]], markets: list[Market], layout: Layout,
    decision: dict[str, Any],
) -> dict:
    """Score every model on the same starting points and apply the frozen decision rule."""
    series, states, contexts = split(markets, layout)
    options = {"window": layout.window, "horizons": layout.horizons, "interval_ms": HOUR_MS,
               "origin_step": layout.step}
    entries = {**predictors, "last-close": (last_close, True),
               "window-mean": (window_mean, False)}
    raw: dict[str, list[Reply]] = {}
    scores: dict[str, dict[str, list[dict]]] = {}
    report: dict[str, Any] = {}

    def add(name: str, replies: list[Reply], has_bands: bool) -> None:
        scores[name] = score_series(_pad(replies, layout), series, regimes=states, **options)
        flat = [run for runs in scores[name].values() for run in runs]
        labels = sorted({label for market in markets for label in market.states})
        report[name] = {
            "by_symbol": {symbol: {str(h): summarize([r["horizons"][h]["all"] for r in runs],
                                                     has_bands) for h in layout.horizons}
                          for symbol, runs in scores[name].items()},
            "by_market_state": {
                label: {str(h): summarize(
                    [r["horizons"][h]["by_regime"][label] for r in flat
                     if label in r["horizons"][h]["by_regime"]], has_bands)
                    for h in layout.horizons} for label in labels},
        }

    for name, (predict, has_bands) in entries.items():
        replies = predict(contexts, layout.horizons)
        if len(replies) != len(contexts):
            raise ValueError(f"{name}: incomplete forecast coverage")
        raw[name] = replies
        add(name, replies, has_bands)
        if any(paths for _, paths in replies):
            problems = Counter(next(filter(None, map(candle_problem, path)), "VALID")
                               for _, paths in replies for path in paths or ())
            report[name]["candle_paths"] = dict(sorted(problems.items()))
            add(f"{name}-all-paths", [(path_rows(paths, layout.horizons, valid_only=False), None)
                                      for _, paths in replies], False)

    tests = []
    for kind, names, read in (("POINT", decision["point_tests"], _point),
                              ("RANGE", decision["range_tests"], _range)):
        for name in names:
            for horizon in layout.horizons:
                groups = [r["horizons"][horizon]["all"] for runs in scores[name].values()
                          for r in runs]
                failed = sum(g["failed"] for g in groups) / len(contexts)
                row = _block_t(scores[name], scores["last-close"], horizon, layout.blocks, read)
                passed = (failed <= decision["maximum_failed_share"]
                          and row["t"] is not None and row["t"] >= decision["minimum_t"]
                          and (not decision["every_symbol_must_improve"]
                               or all(v > 0 for v in row["by_symbol"].values())))
                tests.append({"kind": kind, "model": name, "horizon_hours": horizon,
                              "failed_share": failed, **row, "passed": passed})
    members = {name: _pad(raw[name], layout) for name in predictors}
    return {
        "schema": "forecast-history-trial-result-v0.1", "scope": SCOPE,
        "forecasts_per_model": len(contexts), "models": report, "tests": tests,
        "outcome": decision["best_possible_outcome"] if any(t["passed"] for t in tests)
        else "NO_MODEL_BEATS_THE_BASELINE",
        "ensemble": evaluate_ensemble(members, series, scope=SCOPE, **options)
        if len(members) > 1 else None,
    }


def chart_example(
    market: Market, predict: Predictor, *, model: str, layout: Layout, start_ms: int,
    shown_history: int = 72,
) -> dict:
    """One finished forecast with its range and the later closes, ready for a chart."""
    steps = tuple(range(1, layout.step + 1))
    origin = len(market.candles) - 1 - layout.step
    context = (origin, market.candles[origin - layout.window + 1:origin + 1])
    bands = [read_band(row) for row in predict((context,), steps)[0][0]]

    def closed(row: int) -> int:
        return start_ms + (row + 1) * HOUR_MS

    def close_points(first: int, last: int) -> list[dict]:
        return [{"time_ms": closed(i), "close": market.candles[i].close}
                for i in range(first, last)]

    return {
        "model": model, "symbol": market.symbol, "interval": "1h", "synthetic": False,
        "forecast_start_ms": closed(origin), "data_until_ms": closed(origin),
        "forecast": [{"time_ms": closed(origin + s), "mean": b.mean, "p10": b.p10,
                      "p50": b.p50, "p90": b.p90} for s, b in zip(steps, bands)],
        "history": close_points(origin - shown_history + 1, origin + 1),
        "actual": close_points(origin + 1, len(market.candles)),
        "expired": True, "scored": True,
    }
