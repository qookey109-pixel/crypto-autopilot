"""Decide whether averaging forecasters is worth doing.

Members are chosen on the first half of the series and judged on the other half, so
the choice never sees the scores that judge it. Weights are equal and never tuned.
The result is research evidence only. It promotes nothing.
"""

from __future__ import annotations

from statistics import fmean

from crypto_autopilot.research.forecast_bands_v0_1 import SCOPE
from crypto_autopilot.research.forecast_model_trial_v0_1 import (
    Reply,
    Series,
    point_row,
    score_series,
)


def combine(members: list[list[Reply]]) -> list[Reply]:
    """Average the point forecasts. One missing member makes the combined forecast missing."""
    if len(members) < 2 or len({len(m) for m in members}) != 1:
        raise ValueError("expected at least two members with equal coverage")
    combined: list[Reply] = []
    for replies in zip(*members, strict=True):
        combined.append((tuple(
            None if any(row is None for row in rows) else point_row(fmean(r[0] for r in rows))
            for rows in zip(*(reply[0] for reply in replies), strict=True)), None))
    return combined


def _errors(scores: dict[str, list[dict]], horizon: int, part: slice) -> tuple[float, list[float]]:
    """Return the error relative to last close, equal by process, and each series' error."""
    ratios, own = [], []
    for runs in scores.values():
        groups = [run["horizons"][horizon]["all"] for run in runs[part]]
        if any(g["failed"] or not g["scored"] for g in groups):
            return float("inf"), []
        ratios.append(sum(g["mae"] for g in groups) / sum(g["last_close_mae"] for g in groups))
        own.extend(g["mae"] for g in groups)
    return fmean(ratios), own


def evaluate_ensemble(
    models: dict[str, list[Reply]], series: list[Series], *, window: int,
    horizons: tuple[int, ...], interval_ms: int, origin_step: int = 1, scope: str = SCOPE,
) -> dict:
    """Compare an equal-weight average with the best single model at each horizon."""
    counts = {process: sum(s[0] == process for s in series) for process, _, _ in series}
    per_process = min(counts.values())
    if len(models) < 2 or len(set(counts.values())) != 1 or per_process < 4 or per_process % 2:
        raise ValueError("expected two models and an even number of series per process")
    choose, judge = slice(0, per_process // 2), slice(per_process // 2, None)
    options = {"window": window, "horizons": horizons, "interval_ms": interval_ms,
               "origin_step": origin_step}
    scores = {name: score_series(replies, series, **options)
              for name, replies in models.items()}
    cache: dict[tuple[str, ...], dict[str, list[dict]]] = {}

    decisions = {}
    for horizon in horizons:
        chosen = {name: _errors(s, horizon, choose)[0] for name, s in scores.items()}
        members = tuple(sorted(name for name, error in chosen.items() if error < 1))
        best = min(sorted(chosen), key=lambda name: chosen[name])
        single_error, single_series = _errors(scores[best], horizon, judge)
        row: dict = {"members": list(members), "selection_error": {
            name: error if error != float("inf") else None for name, error in chosen.items()}}
        if len(members) < 2:
            row |= {"decision": "NO_ENSEMBLE",
                    "reason": "fewer than two complete models beat the last close"}
        else:
            if members not in cache:
                cache[members] = score_series(combine([models[m] for m in members]), series,
                                              **options)
            error, own = _errors(cache[members], horizon, judge)
            wins = sum(a < b for a, b in zip(own, single_series))
            better = error < min(1, single_error) and wins * 2 > len(single_series)
            row |= {"best_single": best, "best_single_error": single_error,
                    "ensemble_error": error, "series_better_than_best_single": wins,
                    "judged_series": len(single_series),
                    "decision": "STUDY_ENSEMBLE_FURTHER" if better else "KEEP_BEST_SINGLE"}
        decisions[str(horizon)] = row
    return {"schema": "forecast-ensemble-result-v0.1", "scope": scope, "weights": "EQUAL",
            "error_unit": "MAE_DIVIDED_BY_LAST_CLOSE_MAE", "promotion_authorized": False,
            "horizons": decisions}
