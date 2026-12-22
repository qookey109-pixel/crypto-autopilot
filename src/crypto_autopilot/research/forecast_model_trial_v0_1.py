"""Synthetic trial of external forecasters against simple baselines.

The price processes are known, so the best possible forecast is known too. Nothing
here downloads a model, reads market data or touches an account.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Callable
from statistics import fmean

from crypto_autopilot.research.ai_lab_v0_1 import Sample
from crypto_autopilot.research.forecast_bands_v0_1 import (
    SCOPE,
    BandRow,
    Candle,
    candle_problem,
    evaluate_bands,
    evaluate_paths,
    last_close_band,
)

PROCESSES = ("random_walk", "mean_reverting", "daily_cycle")
_PHI = 0.9
_NOISE = {"random_walk": 0.005, "mean_reverting": 0.005, "daily_cycle": 0.002}
_CYCLE = 0.02

Series = tuple[str, int, tuple[Candle, ...]]
Context = tuple[int, tuple[Candle, ...]]
Path = tuple[Candle, ...]
# One entry per context: a band row (or None) for each horizon, and any generated candle paths.
Reply = tuple[tuple[BandRow | None, ...], tuple[Path, ...] | None]
Predictor = Callable[[tuple[Context, ...], tuple[int, ...]], list[Reply]]


def _cycle(index: int) -> float:
    return _CYCLE * math.sin(2 * math.pi * index / 24)


def synthetic_candles(process: str, seed: int, rows: int) -> tuple[Candle, ...]:
    """Generate hourly candles from a named process. The same seed gives the same candles."""
    noise = _NOISE[process]
    rng = random.Random(f"{process}:{seed}")
    level, previous, candles = 0.0, 100.0, []
    for index in range(rows):
        step = rng.gauss(0, noise)
        level = (_PHI if process == "mean_reverting" else 1.0) * level + step
        close = 100 * math.exp(level + (_cycle(index) if process == "daily_cycle" else 0.0))
        high = max(previous, close) * math.exp(abs(rng.gauss(0, noise / 2)))
        low = min(previous, close) * math.exp(-abs(rng.gauss(0, noise / 2)))
        volume = 1000 * math.exp(rng.gauss(0, 0.3) + 20 * abs(math.log(close / previous)))
        candles.append(Candle(previous, high, low, close, volume))
        previous = close
    return tuple(candles)


def best_possible(process: str, index: int, close: float, horizon: int) -> float:
    """Median of the known process. Its error is the floor for any forecaster."""
    if process == "mean_reverting":
        return 100 * math.exp(_PHI**horizon * math.log(close / 100))
    if process == "daily_cycle":
        return close * math.exp(_cycle(index + horizon) - _cycle(index))
    return close


def point_row(price: float) -> BandRow:
    """Carry one price through the band scorer. Its band scores must not be reported."""
    return (price,) * 10


def path_rows(
    paths: tuple[Path, ...], horizons: tuple[int, ...], *, valid_only: bool = True
) -> tuple[BandRow | None, ...]:
    """Average the closes of possible paths. With none left, the forecast has failed."""
    used = [p for p in paths if not valid_only or not any(map(candle_problem, p))]
    if not used:
        return (None,) * len(horizons)
    return tuple(point_row(fmean(p[h - 1].close for p in used)) for h in horizons)


def last_close(contexts: tuple[Context, ...], horizons: tuple[int, ...]) -> list[Reply]:
    return [(last_close_band(tuple(c.close for c in candles), horizons), None)
            for _, candles in contexts]


def window_mean(contexts: tuple[Context, ...], horizons: tuple[int, ...]) -> list[Reply]:
    return [((point_row(fmean(c.close for c in candles)),) * len(horizons), None)
            for _, candles in contexts]


def score_series(
    replies: list[Reply], series: list[Series], *, window: int, horizons: tuple[int, ...],
    interval_ms: int, origin_step: int = 1, regimes: list[tuple[str, ...]] | None = None,
) -> dict[str, list[dict]]:
    """Score one forecaster on each independent series, grouped by process."""
    scores: dict[str, list[dict]] = {}
    at = 0
    for number, (process, _, candles) in enumerate(series):
        rows = len(candles)
        count = len(range(window - 1, rows, origin_step))
        queue = iter(replies[at:at + count])
        at += count
        samples = tuple(Sample(i * interval_ms, i * interval_ms, c.close)
                        for i, c in enumerate(candles))
        scores.setdefault(process, []).append(evaluate_bands(
            samples, lambda history, wanted: next(queue)[0], interval_ms=interval_ms,
            window=window, horizons=horizons, as_of_ms=rows * interval_ms,
            regimes=regimes[number] if regimes else (process,) * rows,
            origin_step=origin_step))
    return scores


def run_trial(
    predictors: dict[str, tuple[Predictor, bool]], *, processes: tuple[str, ...], seeds: int,
    rows: int, window: int, horizons: tuple[int, ...], interval_ms: int,
) -> dict:
    """Score every forecaster on the same origins. The flag says whether it gives real bands.

    A predictor receives only candles up to each origin. Series are independent, but
    neighbouring origins inside one series overlap, so wins are counted by series.
    """
    series = [(process, seed, synthetic_candles(process, seed, rows))
              for process in processes for seed in range(seeds)]
    contexts = tuple((origin, candles[origin - window + 1:origin + 1])
                     for _, _, candles in series for origin in range(window - 1, rows))
    per_series = rows - window + 1
    entries: dict[str, tuple[list[Reply], bool]] = {}
    for name, (predict, has_bands) in predictors.items():
        replies = predict(contexts, horizons)
        if len(replies) != len(contexts):
            raise ValueError(f"{name}: incomplete forecast coverage")
        entries[name] = (replies, has_bands)
    best = [((*(point_row(best_possible(process, origin, candles[origin].close, h))
                for h in horizons),), None)
            for process, _, candles in series for origin in range(window - 1, rows)]
    entries["best-possible"] = (best, False)

    results: dict = {}
    for name, (replies, has_bands) in entries.items():
        scores = score_series(replies, series, window=window, horizons=horizons,
                              interval_ms=interval_ms)
        paths, reasons = Counter(), Counter()
        for number, (_, _, candles) in enumerate(series):
            for offset, (_, made) in enumerate(replies[number * per_series:
                                                       (number + 1) * per_series]):
                if made is None:
                    continue
                paths["generated"] += len(made)
                origin = window - 1 + offset
                actual = candles[origin + 1:origin + 1 + len(made[0])]
                if len(actual) < len(made[0]):
                    paths["not_due"] += len(made)
                    continue
                checked = evaluate_paths(made, actual, origin_close=candles[origin].close)
                paths["valid"] += checked["valid_paths"]
                reasons.update(checked["failure_reasons"])
        results[name] = {
            "scores": {process: {str(h): summarize([s["horizons"][h]["all"] for s in runs],
                                                   has_bands) for h in horizons}
                       for process, runs in scores.items()},
            "candle_paths": {**paths, "failure_reasons": dict(reasons)} if paths else None,
        }
    return {"schema": "forecast-model-trial-result-v0.1", "scope": SCOPE,
            "forecasts_per_model": len(contexts), "series_per_process": seeds,
            "models": results}


def summarize(runs: list[dict], has_bands: bool) -> dict:
    used = [r for r in runs if r["scored"]]
    result = {"scored": sum(r["scored"] for r in runs), "failed": sum(r["failed"] for r in runs)}
    if not used:
        return {**result, "mae": None}
    count = result["scored"]

    def mean(read: Callable[[dict], float]) -> float:
        return sum(read(r) * r["scored"] for r in used) / count

    mae, base = mean(lambda r: r["mae"]), mean(lambda r: r["last_close_mae"])
    result |= {
        "mae": mae, "last_close_mae": base, "error_vs_last_close": mae / base - 1,
        "series_better_than_last_close": sum(r["mae"] < r["last_close_mae"] for r in used),
        "direction_accuracy": mean(lambda r: r["direction_accuracy"]),
    }
    if has_bands:
        result |= {
            "inside": sum(r["inside"] for r in used),
            "coverage": mean(lambda r: r["coverage"]),
            "mean_width": mean(lambda r: r["mean_width"]),
            "quantile_loss": fmean(mean(lambda r, k=k: r["quantile_loss"][k])
                                   for k in ("p10", "p50", "p90")),
        }
    return result
