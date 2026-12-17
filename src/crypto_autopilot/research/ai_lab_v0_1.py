"""Research-only one-step CPU benchmark. No provider, account or execution adapter."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from statistics import fmean


@dataclass(frozen=True)
class Sample:
    close_ms: int
    available_ms: int
    close: float


@dataclass(frozen=True)
class Forecast:
    model: str
    origin_ms: int
    target_ms: int
    predicted: float
    actual: float
    origin_close: float


def _price(value: float) -> float:
    if type(value) not in (int, float) or not 0 < value <= 1e15:
        raise ValueError("invalid price")
    return float(value)


def _trend(values: tuple[float, ...]) -> float:
    """Fit price against time on this window alone and extrapolate one step."""
    center = (len(values) - 1) / 2
    mean = fmean(values)
    slope = math.fsum((i - center) * (v - mean) for i, v in enumerate(values))
    slope /= math.fsum((i - center) ** 2 for i in range(len(values)))
    return mean + slope * (len(values) - center)


MODELS: tuple[tuple[str, Callable[[tuple[float, ...]], float]], ...] = (
    ("last-close-v1", lambda x: x[-1]),
    ("window-mean-v1", fmean),
    ("linear-trend-v1", _trend),
)


def _validated_rows(
    samples: tuple[Sample, ...], interval_ms: int
) -> list[tuple[int, int, float]]:
    if type(interval_ms) is not int or interval_ms <= 0 or type(samples) is not tuple:
        raise ValueError("invalid benchmark input")
    rows = []
    for i, row in enumerate(samples):
        if (type(row) is not Sample or type(row.close_ms) is not int
                or type(row.available_ms) is not int or row.close_ms < 0
                or not row.close_ms <= row.available_ms < row.close_ms + interval_ms
                or (i and row.close_ms != samples[i - 1].close_ms + interval_ms)):
            raise ValueError("invalid time or publication order")
        rows.append((row.close_ms, row.available_ms, _price(row.close)))
    return rows


def _score(predictions: list[Forecast]) -> dict:
    errors = [abs(p.predicted - p.actual) for p in predictions]
    hits = sum(_direction(p.predicted, p.origin_close)
               == _direction(p.actual, p.origin_close) for p in predictions)
    return {
        "count": len(errors),
        "mae": fmean(errors),
        "rmse": math.sqrt(fmean(d * d for d in errors)),
        "direction_accuracy": hits / len(errors),
        "forecasts": [vars(p) for p in predictions],
    }


def benchmark(samples: tuple[Sample, ...], *, interval_ms: int, window: int) -> dict:
    """Compare fixed models at identical origins, scoring only the next close.

    Synthetic inputs only. Forecast time is the latest sample's publication.
    Reject late, conflicting or gapped rows before running any model.
    """
    rows = _benchmark_rows(samples, interval_ms, window)
    return _baselines(rows, interval_ms, window)


def _benchmark_rows(
    samples: tuple[Sample, ...], interval_ms: int, window: int
) -> list[tuple[int, int, float]]:
    if (type(window) is not int or not 2 <= window <= 512
            or type(samples) is not tuple or not window < len(samples) <= 2048):
        raise ValueError("invalid benchmark bounds")
    return _validated_rows(samples, interval_ms)


def _baselines(rows: list[tuple[int, int, float]], interval_ms: int, window: int) -> dict:
    digest = hashlib.sha256(json.dumps([interval_ms, window, rows],
                                       separators=(",", ":")).encode()).hexdigest()
    scores = {}
    for name, predict in MODELS:
        predictions = []
        for i in range(window, len(rows)):
            history = tuple(r[2] for r in rows[i - window:i])
            point = _price(predict(history))
            predictions.append(Forecast(name, rows[i - 1][1], rows[i][0],
                                        point, rows[i][2], history[-1]))
        scores[name] = _score(predictions)
    return {"schema": "synthetic-forecast-comparison-v0.1", "input_sha256": digest,
            "window": window, "interval_ms": interval_ms, "horizon_bars": 1,
            "scope": "SYNTHETIC_RESEARCH_ONLY", "models": scores}


def _direction(price: float, reference: float) -> int:
    return (price > reference) - (price < reference)


def compare_windows(
    samples: tuple[Sample, ...], *, interval_ms: int, short_window: int, long_window: int
) -> dict:
    """Measure sensitivity to history length over the same synthetic targets.

    Validate the full series first. Trim only the extra warmup for the shorter
    run so its aggregate scores never include earlier, unmatched targets.
    """
    if (type(short_window) is not int or type(long_window) is not int
            or not 2 <= short_window < long_window <= 512):
        raise ValueError("expected two increasing benchmark windows")
    longer = benchmark(samples, interval_ms=interval_ms, window=long_window)
    shorter = benchmark(samples[long_window - short_window:],
                        interval_ms=interval_ms, window=short_window)
    targets = len(samples) - long_window
    changes = {}
    if not longer["models"] or longer["models"].keys() != shorter["models"].keys():
        raise ValueError("unmatched benchmark models")
    for name, model in longer["models"].items():
        short_rows = shorter["models"][name]["forecasts"]
        if len(short_rows) != targets or len(model["forecasts"]) != targets:
            raise ValueError("incomplete forecast coverage")
        max_delta = 0.0
        direction_changes = 0
        pairs = zip(short_rows, model["forecasts"], strict=True)
        for i, (a, b) in enumerate(pairs, start=long_window):
            origin, target = samples[i - 1], samples[i]
            expected = (origin.available_ms, target.close_ms, origin.close, target.close)
            for point in (a, b):
                if (point["origin_ms"], point["target_ms"],
                        point["origin_close"], point["actual"]) != expected:
                    raise ValueError("unmatched forecast targets")
            max_delta = max(max_delta, abs(a["predicted"] - b["predicted"]))
            direction_changes += (_direction(a["predicted"], a["origin_close"])
                                  != _direction(b["predicted"], b["origin_close"]))
        changes[name] = {"max_abs_prediction_delta": max_delta,
                         "direction_changes": direction_changes}
    return {
        "schema": "synthetic-window-sensitivity-v0.1",
        "scope": "SYNTHETIC_RESEARCH_ONLY",
        "matched_targets": targets,
        "short": shorter,
        "long": longer,
        "changes": changes,
    }


@dataclass(frozen=True)
class ForecastRequest:
    request_sha256: str
    origin_ms: int
    target_ms: int
    interval_ms: int
    values: tuple[float, ...]


@dataclass(frozen=True)
class SubmittedPoint:
    request_sha256: str
    origin_ms: int
    target_ms: int
    predicted: float


def prepare_request(
    history: tuple[Sample, ...], *, interval_ms: int, experiment_sha256: str
) -> ForecastRequest:
    """Construct one synthetic close-only input without a future row or full-series hash.

    The caller fingerprints its experiment separately from the series. This
    binds replies to a declared version, not to an authenticated execution.
    """
    if type(history) is not tuple or not 2 <= len(history) <= 512:
        raise ValueError("invalid history length")
    return _request(_validated_rows(history, interval_ms), interval_ms, experiment_sha256)


def _request(
    rows: list[tuple[int, int, float]], interval_ms: int, experiment_sha256: str
) -> ForecastRequest:
    if (type(experiment_sha256) is not str or len(experiment_sha256) != 64
            or any(ch not in "0123456789abcdef" for ch in experiment_sha256)):
        raise ValueError("invalid experiment fingerprint")
    payload = ["synthetic-close-request-v0.1", experiment_sha256, interval_ms, rows]
    digest = hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()
    return ForecastRequest(digest, rows[-1][1], rows[-1][0] + interval_ms,
                           interval_ms, tuple(row[2] for row in rows))


def compare_submissions(
    samples: tuple[Sample, ...], *, interval_ms: int, window: int,
    experiment_sha256: str, points: tuple[SubmittedPoint, ...],
) -> dict:
    """Score one complete, ordered set of supplied synthetic predictions.

    Only the evaluator sees the target closes. Never trim to the intersection
    of successful forecasts or trust submitted labels, metrics or model names.
    """
    rows = _benchmark_rows(samples, interval_ms, window)
    if type(points) is not tuple or len(points) != len(rows) - window:
        raise ValueError("incomplete submission coverage")
    predictions = []
    for i, point in enumerate(points, start=window):
        request = _request(rows[i - window:i], interval_ms, experiment_sha256)
        if (type(point) is not SubmittedPoint or type(point.request_sha256) is not str
                or type(point.origin_ms) is not int or type(point.target_ms) is not int
                or point.request_sha256 != request.request_sha256
                or point.origin_ms != request.origin_ms or point.target_ms != request.target_ms):
            raise ValueError(f"unmatched submission at target {request.target_ms}")
        predictions.append(Forecast("submitted-synthetic-v1", request.origin_ms, request.target_ms,
                                    _price(point.predicted), rows[i][2],
                                    request.values[-1]))
    return {
        "schema": "synthetic-submission-comparison-v0.1",
        "scope": "SYNTHETIC_RESEARCH_ONLY",
        "execution_verified": False,
        "experiment_sha256": experiment_sha256,
        "request_sha256s": [p.request_sha256 for p in points],
        "baseline": _baselines(rows, interval_ms, window),
        "submitted": _score(predictions),
    }
