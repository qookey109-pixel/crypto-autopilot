"""Offline, unverified Pionex candidate windows for the prepared 4H context.

Only the fixed crypto context members are exercised here. No provider I/O,
asset admission, macro substitution, account action or execution authority.
Require explicit USDT per base asset and additive base volume for this
synthetic comparison. These labels cannot authenticate provider semantics.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from crypto_autopilot.historical import INTERVAL_MS
from crypto_autopilot.models import Candle
from crypto_autopilot.paper.cloud_four_hour_slot_v0_1 import (
    SYMBOLS,
    ClosedWindow,
    SlotPlan,
    current_windows,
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


def _check_window(window: ClosedWindow) -> None:
    if type(window.bars) is not tuple:
        raise ValueError("WINDOW_BARS_NOT_IMMUTABLE")
    # One explicit convention for supplied fixtures. Never infer or convert
    # native provider quantities, contract sizes or quote turnover.
    base = window.symbol.split("_")[0]
    if (type(window.price_unit) is not str or window.price_unit != f"USDT/{base}"
            or type(window.volume_unit) is not str or window.volume_unit != base):
        raise ValueError(f"WINDOW_UNITS_INVALID:{window.symbol}:{window.interval}")


def _check_refresh_history(
    cached: Mapping[str, ClosedWindow], refreshed: Mapping[str, ClosedWindow], as_of_ms: int,
) -> None:
    """Validate each replaced grid at its own close before comparing shared candles."""
    incoming = current_windows(refreshed, as_of_ms)
    if len(incoming) != len(refreshed):
        raise ValueError("FOUR_HOUR_WARMUP_INCOMPLETE")
    for symbol in sorted(incoming):
        previous = cached.get(symbol)
        if previous is None:
            continue
        _check_window(previous)
        _check_window(refreshed[symbol])
        # Stale for this decision, but still evidence about earlier closes.
        older = current_windows({symbol: previous}, previous.observed_ms)[symbol]
        by_time = {bar.time_ms: bar for bar in older}
        for bar in incoming[symbol]:
            if bar.time_ms in by_time and bar != by_time[bar.time_ms]:
                raise ValueError(f"FOUR_HOUR_HISTORY_REVISED:{symbol}:{bar.time_ms}")


def _reconcile(parent: ClosedWindow, child: ClosedWindow) -> None:
    """Check two validated, contiguous grids. Never synthesize a missing bar."""
    span = INTERVAL_MS[parent.interval]
    step = INTERVAL_MS[child.interval]
    groups: dict[int, list[Candle]] = {}
    for bar in child.bars:
        groups.setdefault(bar.time_ms // span * span, []).append(bar)

    complete = 0
    for bar in parent.bars:
        parts = groups.get(bar.time_ms)
        if not parts:
            continue
        key = f"{parent.symbol}:{parent.interval}:{bar.time_ms}"
        full = len(parts) * step == span
        # The earliest shared hour may start before the 15M window.
        # Compare only known endpoints and bounds on such a partial overlap.
        high = max(c.high for c in parts)
        low = min(c.low for c in parts)
        if ((parts[0].time_ms == bar.time_ms and parts[0].open != bar.open)
                or (parts[-1].time_ms + step == bar.time_ms + span and parts[-1].close != bar.close)
                or high > bar.high or low < bar.low
                or (full and (high != bar.high or low != bar.low))):
            raise ValueError(f"CROSS_FRAME_PRICE_MISMATCH:{key}")

        # Add the decimal spellings exactly, independent of float summation
        # order and ambient Decimal precision. This cannot restore raw wire precision.
        volume = sum(Fraction(str(c.volume)) for c in parts)
        expected = Fraction(str(bar.volume))
        if volume > expected or (full and volume != expected):
            raise ValueError(f"CROSS_FRAME_VOLUME_MISMATCH:{key}")
        if full:
            complete += 1
    if not complete:
        raise ValueError("CROSS_FRAME_NO_COMPLETE_OVERLAP")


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

    _check_refresh_history(cached, refreshed, as_of_ms)
    four_hour = {**cached, **refreshed}
    pairs = {symbol: (setup[symbol], entry[symbol]) for symbol in selected}
    hourly = {}
    entries = {}
    setup_times = {}
    entry_times = {}
    for symbol, (hour, quarter) in pairs.items():
        _check_identity(hour, symbol, "60M", as_of_ms)
        _check_identity(quarter, symbol, "15M", as_of_ms)
        _check_window(hour)
        _check_window(quarter)
        hourly[symbol] = _closed_bars(
            hour.bars, interval_ms=INTERVAL_MS["60M"], count=200, as_of_ms=as_of_ms,
        )
        entries[symbol] = quarter.bars
        setup_times[symbol] = hour.observed_ms
        entry_times[symbol] = quarter.observed_ms

    context = validate_slot_inputs(
        plan=plan, as_of_ms=as_of_ms, windows=four_hour, candidates=entries,
    )
    for window in four_hour.values():
        _check_window(window)
    snapshots = {}
    for symbol, bars in hourly.items():
        latest = build_volume_checked_series(bars, "60M")[-1]
        if not latest.ready_v0_2:
            raise ValueError("HOURLY_CANDIDATE_NOT_READY")
        hour, quarter = pairs[symbol]
        _reconcile(four_hour[symbol], hour)
        _reconcile(hour, quarter)
        snapshots[symbol] = latest
    return CandidateWindows(plan, context, snapshots, setup_times, entry_times)
