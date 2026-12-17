"""Research-only one-step CPU benchmark. No provider, account or execution adapter."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable
from dataclasses import asdict, dataclass
from statistics import fmean

from crypto_autopilot.lineage import assert_sha256, sha256_json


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


def _input_sha256(rows: list[tuple[int, int, float]], interval_ms: int, window: int) -> str:
    return hashlib.sha256(json.dumps([interval_ms, window, rows],
                                     separators=(",", ":")).encode()).hexdigest()


def _baselines(rows: list[tuple[int, int, float]], interval_ms: int, window: int) -> dict:
    digest = _input_sha256(rows, interval_ms, window)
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


def _validated_forecasts(
    rows: list[tuple[int, int, float]], interval_ms: int, window: int,
    experiment_sha256: str, points: tuple[SubmittedPoint, ...],
) -> list[Forecast]:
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
    return predictions


def compare_submissions(
    samples: tuple[Sample, ...], *, interval_ms: int, window: int,
    experiment_sha256: str, points: tuple[SubmittedPoint, ...],
) -> dict:
    """Score one complete, ordered set of supplied synthetic predictions.

    Only the evaluator sees the target closes. Never trim to the intersection
    of successful forecasts or trust submitted labels, metrics or model names.
    """
    rows = _benchmark_rows(samples, interval_ms, window)
    predictions = _validated_forecasts(rows, interval_ms, window, experiment_sha256, points)
    return {
        "schema": "synthetic-submission-comparison-v0.1",
        "scope": "SYNTHETIC_RESEARCH_ONLY",
        "execution_verified": False,
        "experiment_sha256": experiment_sha256,
        "request_sha256s": [p.request_sha256 for p in points],
        "baseline": _baselines(rows, interval_ms, window),
        "submitted": _score(predictions),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class SyntheticClosePlan:
    """Bind declared CPU experiment settings separately from evaluator-only labels.

    No model runs here. Resource limits describe a single proposed attempt.
    They do not establish available capacity or measured consumption.
    """

    code_revision: str
    environment_sha256: str
    model_config_sha256: str
    license_sha256: str
    seed: int
    interval_ms: int
    window: int
    computed_horizon_bars: int
    max_output_points: int
    max_cpu_ms: int
    max_memory_bytes: int
    max_temp_bytes: int
    weights_sha256: str | None = None
    tokenizer_sha256: str | None = None

    def __post_init__(self) -> None:
        if (type(self.code_revision) is not str or len(self.code_revision) != 40
                or any(c not in "0123456789abcdef" for c in self.code_revision)):
            raise ValueError("expected a pinned code revision")
        pins = [self.environment_sha256, self.model_config_sha256, self.license_sha256]
        if self.weights_sha256 is not None:
            pins.append(self.weights_sha256)
        if self.tokenizer_sha256 is not None:
            if self.weights_sha256 is None:
                raise ValueError("tokenizer requires pinned weights")
            pins.append(self.tokenizer_sha256)
        if any(type(pin) is not str or assert_sha256(pin) != pin for pin in pins):
            raise ValueError("invalid experiment pin")
        positive = (self.interval_ms, self.computed_horizon_bars, self.max_output_points,
                    self.max_cpu_ms, self.max_memory_bytes)
        if (any(type(n) is not int or n <= 0 for n in positive)
                or type(self.seed) is not int or self.seed < 0
                or type(self.window) is not int or not 2 <= self.window <= 512
                or type(self.max_temp_bytes) is not int or self.max_temp_bytes < 0):
            raise ValueError("invalid experiment bounds")
        if self.computed_horizon_bars > self.max_output_points:
            raise ValueError("one origin exceeds output budget")

    def _experiment(self) -> dict:
        return {"schema": "synthetic-close-plan-v0.1", "settings": asdict(self),
                "scored_horizon_bars": 1, "max_download_bytes": 0, "max_attempts": 1}

    def preflight(self, samples: tuple[Sample, ...]) -> dict:
        """Keep this complete evaluation record on the scoring side."""
        rows = _benchmark_rows(samples, self.interval_ms, self.window)
        origins = len(rows) - self.window
        planned = origins * self.computed_horizon_bars
        if planned > self.max_output_points:
            raise ValueError("evaluation exceeds output budget")
        experiment = self._experiment()
        identity = {"experiment_sha256": sha256_json(experiment),
                    "input_sha256": _input_sha256(rows, self.interval_ms, self.window)}
        return {"schema": "synthetic-close-preflight-v0.1", "scope": "SYNTHETIC_RESEARCH_ONLY",
                "execution_authorized": False, "execution_verified": False,
                "experiment": experiment, **identity, "evaluation_sha256": sha256_json(identity),
                "origins": origins, "planned_output_points": planned}

    def request(self, history: tuple[Sample, ...]) -> ForecastRequest:
        """Give the forecaster only this past-window request."""
        if type(history) is not tuple or len(history) != self.window:
            raise ValueError("history does not match planned window")
        return prepare_request(history, interval_ms=self.interval_ms,
                               experiment_sha256=sha256_json(self._experiment()))

    def compare(
        self, samples: tuple[Sample, ...], *, points: tuple[SubmittedPoint, ...],
        expected_evaluation_sha256: str,
    ) -> dict:
        """Reject changed settings or scoring rows before scoring any supplied first steps."""
        saved = self.preflight(samples)
        if (type(expected_evaluation_sha256) is not str
                or expected_evaluation_sha256 != saved["evaluation_sha256"]):
            raise ValueError("unmatched evaluation fingerprint")
        comparison = compare_submissions(
            samples, interval_ms=self.interval_ms, window=self.window,
            experiment_sha256=saved["experiment_sha256"], points=points,
        )
        return {"preflight": saved, "comparison": comparison}


@dataclass(frozen=True, slots=True, kw_only=True)
class SyntheticCloseBatch:
    """Compare two or three declared plans on the same synthetic first-step targets.

    Reserve each plan's full CPU, memory and temporary space allowance. These
    declarations neither measure resource usage nor authorize any execution.
    """

    plans: tuple[SyntheticClosePlan, ...]
    max_output_points: int
    max_cpu_ms: int
    max_memory_bytes: int
    max_temp_bytes: int

    def __post_init__(self) -> None:
        if (type(self.plans) is not tuple or not 2 <= len(self.plans) <= 3
                or any(type(plan) is not SyntheticClosePlan for plan in self.plans)):
            raise ValueError("expected two or three synthetic close plans")
        first = self.plans[0]
        if any(p.window != first.window or p.interval_ms != first.interval_ms for p in self.plans):
            raise ValueError("unmatched batch windows")
        if type(self.max_output_points) is not int or self.max_output_points <= 0:
            raise ValueError("invalid batch output limit")
        for field in ("max_cpu_ms", "max_memory_bytes", "max_temp_bytes"):
            cap = getattr(self, field)
            if type(cap) is not int or cap < sum(getattr(p, field) for p in self.plans):
                raise ValueError(f"invalid or insufficient batch limit for {field}")

    def preflight(self, samples: tuple[Sample, ...]) -> dict:
        """Bind ordered plans, aggregate caps and the complete evaluator input."""
        members = [p.preflight(samples) for p in self.plans]
        if len({m["experiment_sha256"] for m in members}) != len(members):
            raise ValueError("duplicate batch experiment")
        planned = sum(m["planned_output_points"] for m in members)
        if planned > self.max_output_points:
            raise ValueError("batch exceeds output budget")
        limits = {"max_output_points": self.max_output_points, "max_cpu_ms": self.max_cpu_ms,
                  "max_memory_bytes": self.max_memory_bytes, "max_temp_bytes": self.max_temp_bytes}
        record = {"schema": "synthetic-close-batch-v0.1", "scope": "SYNTHETIC_RESEARCH_ONLY",
                  "execution_authorized": False, "execution_verified": False,
                  "members": members, "limits": limits, "planned_output_points": planned}
        return {**record, "batch_sha256": sha256_json(record)}

    def compare(
        self, samples: tuple[Sample, ...], *, submissions: tuple[tuple[SubmittedPoint, ...], ...],
        expected_batch_sha256: str,
    ) -> dict:
        """Validate all replies in plan order before computing even the baseline scores."""
        saved = self.preflight(samples)
        if (type(expected_batch_sha256) is not str
                or expected_batch_sha256 != saved["batch_sha256"]):
            raise ValueError("unmatched batch fingerprint")
        if type(submissions) is not tuple or len(submissions) != len(self.plans):
            raise ValueError("expected one submission per plan")
        first = self.plans[0]
        rows = _benchmark_rows(samples, first.interval_ms, first.window)
        forecasts = {}
        for member, points in zip(saved["members"], submissions, strict=True):
            digest = member["experiment_sha256"]
            forecasts[digest] = _validated_forecasts(
                rows, first.interval_ms, first.window, digest, points,
            )
        return {"preflight": saved, "baseline": _baselines(rows, first.interval_ms, first.window),
                "submitted": {key: _score(group) for key, group in forecasts.items()}}
