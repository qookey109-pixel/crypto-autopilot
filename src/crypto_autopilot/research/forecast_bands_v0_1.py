"""Research-only scoring for multi-step price bands and candle paths.

Synthetic inputs only. No model, download, provider, account or ledger is used.
A forecaster receives past closes and never sees a target. Failed and unripe
forecasts are counted instead of dropped.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from statistics import fmean, quantiles

from crypto_autopilot.research.ai_lab_v0_1 import (
    Sample,
    _direction,
    _price,
    _validated_rows,
)

SCOPE = "SYNTHETIC_RESEARCH_ONLY"
NOMINAL_COVERAGE = 0.8  # P10 to P90
MAX_HORIZON = 96

BandRow = tuple[float, ...]
Forecaster = Callable[[tuple[float, ...], tuple[int, ...]], tuple[BandRow | None, ...]]


@dataclass(frozen=True)
class Band:
    mean: float
    p10: float
    p50: float
    p90: float


def read_band(row: BandRow) -> Band:
    """Read one output row: the mean comes first, then P10 to P90."""
    if type(row) is not tuple or len(row) != 10:
        raise ValueError("expected the mean and nine quantiles")
    values = tuple(_price(value) for value in row)
    levels = values[1:]
    if any(low > high for low, high in zip(levels, levels[1:])):
        raise ValueError("quantiles out of order")
    return Band(values[0], levels[0], levels[4], levels[8])


def last_close_band(
    history: tuple[float, ...], horizons: tuple[int, ...]
) -> tuple[BandRow | None, ...]:
    """Repeat the last close and use past moves of the same length as its band."""
    rows: list[BandRow | None] = []
    for horizon in horizons:
        moves = [b - a for a, b in zip(history, history[horizon:])]
        if len(moves) < 10:
            rows.append(None)
            continue
        cuts = quantiles(moves, n=10, method="inclusive")
        rows.append((history[-1], *(history[-1] + cut for cut in cuts)))
    return tuple(rows)


def _pinball(level: float, predicted: float, actual: float) -> float:
    gap = actual - predicted
    return max(level * gap, (level - 1) * gap)


@dataclass(frozen=True)
class _Scored:
    band: Band
    actual: float
    origin_close: float


def _group(scored: list[_Scored], failed: int, not_due: int) -> dict:
    count = len(scored)
    result: dict = {
        "scored": count,
        "failed": failed,
        "not_due": not_due,
        "nominal_coverage": NOMINAL_COVERAGE,
    }
    if not count:
        return {**result, "mae": None, "last_close_mae": None, "direction_accuracy": None,
                "inside": 0, "coverage": None, "mean_width": None, "quantile_loss": None}
    inside = sum(s.band.p10 <= s.actual <= s.band.p90 for s in scored)
    hits = sum(_direction(s.band.mean, s.origin_close) == _direction(s.actual, s.origin_close)
               for s in scored)
    return {
        **result,
        "mae": fmean(abs(s.band.mean - s.actual) for s in scored),
        "last_close_mae": fmean(abs(s.origin_close - s.actual) for s in scored),
        "direction_accuracy": hits / count,
        "inside": inside,
        "coverage": inside / count,
        "mean_width": fmean(s.band.p90 - s.band.p10 for s in scored),
        "quantile_loss": {
            "p10": fmean(_pinball(0.1, s.band.p10, s.actual) for s in scored),
            "p50": fmean(_pinball(0.5, s.band.p50, s.actual) for s in scored),
            "p90": fmean(_pinball(0.9, s.band.p90, s.actual) for s in scored),
        },
    }


def evaluate_bands(
    samples: tuple[Sample, ...], forecaster: Forecaster, *,
    interval_ms: int, window: int, horizons: tuple[int, ...], as_of_ms: int,
    regimes: tuple[str, ...], origin_step: int = 1,
) -> dict:
    """Score every published origin by horizon and by the regime known at that origin.

    A target counts only once it is published at ``as_of_ms``. An invalid or
    missing row is a failure of that forecast. An incomplete reply stops the run.
    ``origin_step`` skips origins so that long horizons need not overlap.
    """
    rows = _validated_rows(samples, interval_ms)
    if (type(window) is not int or not 2 <= window <= 512 or not window < len(rows) <= 2048
            or type(as_of_ms) is not int or type(origin_step) is not int or origin_step < 1):
        raise ValueError("invalid evaluation bounds")
    if (type(horizons) is not tuple or not horizons
            or any(type(h) is not int or not 1 <= h <= MAX_HORIZON for h in horizons)
            or list(horizons) != sorted(set(horizons))):
        raise ValueError("expected increasing forecast horizons")
    if (type(regimes) is not tuple or len(regimes) != len(rows)
            or any(type(label) is not str or not label for label in regimes)):
        raise ValueError("expected one regime label per sample")
    published = sum(row[1] <= as_of_ms for row in rows)
    if published < window:
        raise ValueError("not enough published history")

    scored: dict[tuple[int, str], list[_Scored]] = {}
    failed: Counter[tuple[int, str]] = Counter()
    not_due: Counter[tuple[int, str]] = Counter()
    reasons: Counter[str] = Counter()
    labels = set()
    origins = range(window - 1, published, origin_step)
    for origin in origins:
        history = tuple(row[2] for row in rows[origin - window + 1:origin + 1])
        replies = forecaster(history, horizons)
        if type(replies) is not tuple or len(replies) != len(horizons):
            raise ValueError("incomplete forecast coverage")
        labels.add(regimes[origin])
        for horizon, reply in zip(horizons, replies, strict=True):
            key = (horizon, regimes[origin])
            if origin + horizon >= published:
                not_due[key] += 1
                continue
            try:
                if reply is None:
                    raise ValueError("no forecast")
                band = read_band(reply)
            except ValueError as error:
                failed[key] += 1
                reasons[str(error)] += 1
                continue
            scored.setdefault(key, []).append(
                _Scored(band, rows[origin + horizon][2], history[-1]))

    ordered = sorted(labels)
    return {
        "schema": "synthetic-band-evaluation-v0.1",
        "scope": SCOPE,
        "execution_verified": False,
        "window": window,
        "interval_ms": interval_ms,
        "as_of_ms": as_of_ms,
        "origins": len(origins),
        "failure_reasons": dict(sorted(reasons.items())),
        "horizons": {
            horizon: {
                "all": _group(
                    [s for label in ordered for s in scored.get((horizon, label), [])],
                    sum(failed[(horizon, label)] for label in ordered),
                    sum(not_due[(horizon, label)] for label in ordered)),
                "by_regime": {
                    label: _group(scored.get((horizon, label), []), failed[(horizon, label)],
                                  not_due[(horizon, label)])
                    for label in ordered},
            }
            for horizon in horizons
        },
    }


@dataclass(frozen=True)
class Candle:
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None


def candle_problem(candle: Candle) -> str | None:
    """Name the first inconsistency, or return None for a usable candle."""
    try:
        prices = [_price(v) for v in (candle.open, candle.high, candle.low, candle.close)]
    except ValueError:
        return "INVALID_PRICE"
    if prices[1] < max(prices[0], prices[3]):
        return "HIGH_BELOW_BODY"
    if prices[2] > min(prices[0], prices[3]):
        return "LOW_ABOVE_BODY"
    volume = candle.volume
    if volume is not None and (type(volume) not in (int, float) or not math.isfinite(volume)
                               or volume < 0):
        return "INVALID_VOLUME"
    return None


def candle_history(candles: tuple[Candle, ...]) -> dict:
    """Validate past candles and name missing volume instead of filling it with zero."""
    if type(candles) is not tuple or not candles:
        raise ValueError("expected past candles")
    for index, candle in enumerate(candles):
        problem = candle_problem(candle)
        if problem:
            raise ValueError(f"candle {index}: {problem}")
    missing = tuple(i for i, candle in enumerate(candles) if candle.volume is None)
    return {"candles": candles, "missing_volume": missing, "volume_complete": not missing}


def evaluate_paths(
    paths: tuple[tuple[Candle, ...], ...], actual: tuple[Candle, ...], *, origin_close: float
) -> dict:
    """Score generated candle paths. Paths are scenarios, not a probability interval."""
    start = _price(origin_close)
    if type(paths) is not tuple or not paths or type(actual) is not tuple or not actual:
        raise ValueError("expected generated paths and actual candles")
    if any(candle_problem(candle) for candle in actual):
        raise ValueError("invalid actual candle")
    reasons: Counter[str] = Counter()
    valid = []
    for path in paths:
        problem = ("WRONG_LENGTH" if len(path) != len(actual) else
                   next((p for p in map(candle_problem, path) if p), None))
        if problem:
            reasons[problem] += 1
        else:
            valid.append(path)
    steps = []
    for step, target in enumerate(actual):
        closes = [path[step].close for path in valid]
        moved = _direction(target.close, start)
        steps.append({
            "horizon": step + 1,
            "mae": fmean(abs(close - target.close) for close in closes) if closes else None,
            "last_close_mae": abs(start - target.close),
            "direction_accuracy": (sum(_direction(close, start) == moved for close in closes)
                                   / len(closes)) if closes else None,
        })
    return {
        "schema": "synthetic-path-evaluation-v0.1",
        "scope": SCOPE,
        "execution_verified": False,
        "generated_paths": len(paths),
        "valid_paths": len(valid),
        "failed_paths": len(paths) - len(valid),
        "failure_reasons": dict(sorted(reasons.items())),
        "independent_market_samples": 1,
        "probability_interval": None,
        "steps": steps,
    }
