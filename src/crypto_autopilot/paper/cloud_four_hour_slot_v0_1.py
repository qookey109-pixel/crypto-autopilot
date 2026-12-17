"""Offline slot allocation for the prepared Pionex 4H context. Performs no I/O."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from crypto_autopilot.models import Candle
from crypto_autopilot.paper.cloud_budget_v0_1 import CloudBudgetPolicy
from crypto_autopilot.paper.cloud_market_v0_1 import EARLIEST_CANDLE_MS
from crypto_autopilot.paper.cloud_multiframe_inputs_v0_1 import (
    MultiframeInputs, _BREADTH, _REFERENCES, _closed_bars,
)
from crypto_autopilot.paper.cloud_multiframe_inputs_v0_2 import validate_multiframe_inputs

FOUR_HOURS = 14_400_000
SYMBOLS = tuple(sorted(_BREADTH | _REFERENCES))
RUN_CAP = CloudBudgetPolicy().provider_per_run


@dataclass(frozen=True, slots=True)
class ClosedWindow:
    symbol: str
    provider: str
    interval: str
    observed_ms: int
    bars: tuple[Candle, ...]
    # Standalone slot planning does not infer units from the provider label.
    price_unit: str | None = None
    volume_unit: str | None = None


@dataclass(frozen=True, slots=True)
class SlotPlan:
    as_of_ms: int
    status: str
    position_calls: int
    refresh_symbols: tuple[str, ...] = ()
    shared_calls: int = 0
    candidate_capacity: int = 0

    @property
    def maximum_calls(self) -> int:
        return self.position_calls + len(self.refresh_symbols) + self.shared_calls + 4 * self.candidate_capacity


def current_windows(
    windows: Mapping[str, ClosedWindow], as_of_ms: int,
) -> dict[str, tuple[Candle, ...]]:
    if type(as_of_ms) is not int or as_of_ms < 0:
        raise ValueError("AS_OF_INVALID")
    close = as_of_ms // FOUR_HOURS * FOUR_HOURS
    if close - 40 * FOUR_HOURS < EARLIEST_CANDLE_MS:
        raise ValueError("HOLDOUT_OR_PRE_AUTHORITY_WINDOW")
    if not isinstance(windows, Mapping) or set(windows) - set(SYMBOLS):
        raise ValueError("WINDOW_MEMBERSHIP_INVALID")
    current = {}
    for symbol, window in windows.items():
        if (not isinstance(window, ClosedWindow) or window.symbol != symbol
                or window.provider != "PIONEX_PUBLIC" or window.interval != "4H"
                or type(window.observed_ms) is not int or not 0 <= window.observed_ms <= as_of_ms):
            raise ValueError("WINDOW_PROVENANCE_INVALID")
        if window.observed_ms < close:
            continue
        current[symbol] = _closed_bars(
            window.bars, interval_ms=FOUR_HOURS, count=40 if symbol in _BREADTH else 21,
            as_of_ms=as_of_ms,
        )
    return current


def plan_slot(
    *, as_of_ms: int, windows: Mapping[str, ClosedWindow], remaining_calls: int,
    required_position_calls: int | None, candidate_limit: int = 5,
) -> SlotPlan:
    """Use a remaining allowance after other costs, including any macro lookups.

    Position cost must cover the whole existing basket and its continuity evidence.
    Candidate capacity reserves both timeframes and both execution-frame calls.
    A scan capacity cannot authorize an order or trim an admitted basket.
    """
    if type(as_of_ms) is not int or as_of_ms < 0:
        raise ValueError("AS_OF_INVALID")
    if type(remaining_calls) is not int or not 0 <= remaining_calls <= RUN_CAP:
        raise ValueError("ALLOWANCE_INVALID")
    if type(candidate_limit) is not int or not 0 <= candidate_limit <= 5:
        raise ValueError("CANDIDATE_LIMIT_INVALID")
    if required_position_calls is None:
        return SlotPlan(as_of_ms, "POSITION_EVIDENCE_UNKNOWN", 0)
    if type(required_position_calls) is not int or required_position_calls < 0:
        raise ValueError("POSITION_ALLOWANCE_INVALID")
    if required_position_calls > remaining_calls:
        return SlotPlan(as_of_ms, "POSITION_BUDGET_INSUFFICIENT", 0)
    available = remaining_calls - required_position_calls
    if candidate_limit == 0:
        return SlotPlan(as_of_ms, "POSITIONS_ONLY", required_position_calls)
    valid = current_windows(windows, as_of_ms)
    missing = tuple(symbol for symbol in SYMBOLS if symbol not in valid)
    refresh = missing[:available]
    capacity = min(candidate_limit, max(0, available - len(refresh) - 3) // 4)
    if len(refresh) < len(missing):
        return SlotPlan(as_of_ms, "FOUR_HOUR_WARMUP_INCOMPLETE", required_position_calls, refresh)
    if not capacity:
        return SlotPlan(as_of_ms, "CANDIDATE_BUDGET_INSUFFICIENT", required_position_calls, refresh)
    return SlotPlan(as_of_ms, "CONDITIONAL_CANDIDATE_CAPACITY", required_position_calls, refresh, 3, capacity)


def validate_slot_inputs(
    *, plan: SlotPlan, as_of_ms: int, windows: Mapping[str, ClosedWindow],
    candidates: Mapping[str, Sequence[Candle]],
) -> MultiframeInputs:
    """Revalidate the received windows before handing data to the V0.2 evaluator."""
    valid = current_windows(windows, as_of_ms)
    if len(valid) != len(SYMBOLS):
        raise ValueError("FOUR_HOUR_WARMUP_INCOMPLETE")
    if plan.as_of_ms != as_of_ms:
        raise ValueError("SLOT_TIME_MISMATCH")
    if plan.status != "CONDITIONAL_CANDIDATE_CAPACITY":
        raise ValueError("CANDIDATE_SCAN_NOT_PLANNED")
    if not isinstance(candidates, Mapping) or len(candidates) > plan.candidate_capacity:
        raise ValueError("CANDIDATE_CAPACITY_EXCEEDED")
    return validate_multiframe_inputs(
        as_of_ms=as_of_ms, breadth={s: valid[s] for s in _BREADTH},
        references={s: valid[s] for s in _REFERENCES}, candidates=candidates,
    )
