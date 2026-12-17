"""Offline, unverified Pionex candidate windows for the prepared 4H context.

Only the fixed crypto context members are exercised here. No provider I/O,
asset admission, macro substitution, account action or execution authority.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from crypto_autopilot.historical import INTERVAL_MS
from crypto_autopilot.paper.cloud_four_hour_slot_v0_1 import (
    SYMBOLS,
    ClosedWindow,
    SlotPlan,
    plan_slot,
    validate_slot_inputs,
)
from crypto_autopilot.paper.cloud_multiframe_inputs_v0_1 import MultiframeInputs, _closed_bars
from crypto_autopilot.paper.volume_window_v0_1 import build_volume_checked_series
from crypto_autopilot.technical import TechnicalSnapshot


@dataclass(frozen=True, slots=True)
class CandidateWindows:
    plan: SlotPlan
    context: MultiframeInputs
    setup_60m: Mapping[str, TechnicalSnapshot]
    setup_observed_ms: Mapping[str, int]
    entry_observed_ms: Mapping[str, int]


def _check_identity(window: ClosedWindow, symbol: str, interval: str, cutoff: int) -> None:
    step = INTERVAL_MS[interval]
    close = cutoff // step * step
    if (type(window) is not ClosedWindow or window.symbol != symbol
            or window.provider != "PIONEX_PUBLIC" or window.interval != interval
            or type(window.observed_ms) is not int
            or not max(close, cutoff - 60_000) <= window.observed_ms <= cutoff):
        raise ValueError("CANDIDATE_WINDOW_PROVENANCE_INVALID")


def prepare_candidate_windows(
    *, as_of_ms: int, remaining_calls: int, required_position_calls: int | None,
    cached: Mapping[str, ClosedWindow], refreshed: Mapping[str, ClosedWindow],
    selected: tuple[str, ...], setup: Mapping[str, ClosedWindow], entry: Mapping[str, ClosedWindow],
) -> CandidateWindows:
    """Check one complete, already supplied scan at a single decision time.

    Recompute capacity from the pre-refresh cache so newly supplied 4H bars
    cannot hide refresh costs. A missing pair rejects the whole selection.
    Observation timestamps are declarations, not proof of source or units.
    """
    if (type(selected) is not tuple or not 1 <= len(selected) <= 5
            or any(type(s) is not str or s not in SYMBOLS for s in selected)
            or len(set(selected)) != len(selected)):
        raise ValueError("CANDIDATE_SELECTION_INVALID")
    plan = plan_slot(
        as_of_ms=as_of_ms, windows=cached, remaining_calls=remaining_calls,
        required_position_calls=required_position_calls, candidate_limit=len(selected),
    )
    if plan.status != "CONDITIONAL_CANDIDATE_CAPACITY":
        raise ValueError(plan.status)
    if plan.candidate_capacity < len(selected):
        raise ValueError("CANDIDATE_CAPACITY_EXCEEDED")
    if not isinstance(refreshed, Mapping) or set(refreshed) != set(plan.refresh_symbols):
        raise ValueError("FOUR_HOUR_REFRESH_MISMATCH")
    if any(not isinstance(group, Mapping) or set(group) != set(selected) for group in (setup, entry)):
        raise ValueError("CANDIDATE_WINDOW_MISMATCH")

    hourly = {}
    entries = {}
    setup_times = {}
    entry_times = {}
    for symbol in selected:
        hour, quarter = setup[symbol], entry[symbol]
        _check_identity(hour, symbol, "60M", as_of_ms)
        _check_identity(quarter, symbol, "15M", as_of_ms)
        hourly[symbol] = _closed_bars(
            hour.bars, interval_ms=INTERVAL_MS["60M"], count=200, as_of_ms=as_of_ms,
        )
        entries[symbol] = quarter.bars
        setup_times[symbol] = hour.observed_ms
        entry_times[symbol] = quarter.observed_ms

    context = validate_slot_inputs(
        plan=plan, as_of_ms=as_of_ms, windows={**cached, **refreshed}, candidates=entries,
    )
    snapshots = {}
    for symbol, bars in hourly.items():
        latest = build_volume_checked_series(bars, "60M")[-1]
        if not latest.ready_v0_2:
            raise ValueError("HOURLY_CANDIDATE_NOT_READY")
        snapshots[symbol] = latest
    return CandidateWindows(plan, context, snapshots, setup_times, entry_times)
