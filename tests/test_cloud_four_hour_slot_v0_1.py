from dataclasses import replace

import pytest

from crypto_autopilot.paper.cloud_four_hour_slot_v0_1 import (
    FOUR_HOURS, SYMBOLS, ClosedWindow, plan_slot, validate_slot_inputs,
)
from test_cloud_multiframe_inputs_v0_1 import AS_OF, _bars, _fixture


def windows():
    breadth, _, _ = _fixture()
    return {s: ClosedWindow(s, "PIONEX_PUBLIC", "4H", AS_OF,
                            _bars(FOUR_HOURS, 40 if s in breadth else 21)) for s in SYMBOLS}


def plan(data, *, time=AS_OF, positions=0, budget=18):
    return plan_slot(as_of_ms=time, windows=data, remaining_calls=budget,
                     required_position_calls=positions)


def test_cold_start_then_partial_refresh_and_restart():
    all_windows = windows()
    first = plan({}, positions=2)
    assert first.status == "FOUR_HOUR_WARMUP_INCOMPLETE"
    assert (first.position_calls, first.shared_calls, first.candidate_capacity) == (2, 0, 0)
    assert first.maximum_calls == 18
    cached = {s: all_windows[s] for s in first.refresh_symbols}
    with pytest.raises(ValueError, match="WARMUP_INCOMPLETE"):
        validate_slot_inputs(plan=first, as_of_ms=AS_OF, windows=cached, candidates={})
    later = AS_OF + 900_000
    second = plan(dict(cached), time=later, positions=2)
    assert len(second.refresh_symbols) == 9
    assert (second.candidate_capacity, second.maximum_calls) == (1, 18)
    for s in second.refresh_symbols:
        cached[s] = replace(all_windows[s], observed_ms=later)
    result = validate_slot_inputs(plan=second, as_of_ms=later, windows=cached, candidates={})
    assert len(result.breadth_series) == 21
    assert not result.source_verified
    warm = plan(cached, time=later)
    assert (warm.refresh_symbols, warm.candidate_capacity, warm.maximum_calls) == ((), 3, 15)


def test_rollover_and_missed_slots_require_current_bars():
    cached = windows()
    for elapsed in (FOUR_HOURS, 3 * FOUR_HOURS):
        reset = plan(cached, time=AS_OF + elapsed, positions=4)
        assert reset == plan({}, time=AS_OF + elapsed, positions=4)
        assert (len(reset.refresh_symbols), reset.candidate_capacity, reset.maximum_calls) == (14, 0, 18)
        with pytest.raises(ValueError, match="WARMUP_INCOMPLETE"):
            validate_slot_inputs(plan=reset, as_of_ms=AS_OF + elapsed, windows=cached, candidates={})
    key = SYMBOLS[0]
    cached[key] = replace(cached[key], observed_ms=AS_OF + FOUR_HOURS)
    with pytest.raises(ValueError, match="BAR_GRID_INVALID"):
        plan(cached, time=AS_OF + FOUR_HOURS)


def test_positions_first_and_allowance_boundaries():
    for held, reason in ((None, "POSITION_EVIDENCE_UNKNOWN"), (19, "POSITION_BUDGET_INSUFFICIENT")):
        decision = plan({}, positions=held)
        assert decision.status == reason and decision.maximum_calls == 0
    cached = windows()
    for budget in range(19):
        for held in range(budget + 1):
            decision = plan(cached, positions=held, budget=budget)
            assert decision.position_calls == held
            assert decision.maximum_calls <= budget
            assert decision.candidate_capacity == max(0, budget - held - 3) // 4
    with pytest.raises(ValueError, match="ALLOWANCE_INVALID"):
        plan({}, budget=19)


def test_future_or_misbound_window_rejected():
    cached = windows()
    key = SYMBOLS[0]
    for changes in ({"observed_ms": AS_OF + 1}, {"symbol": SYMBOLS[1]},
                    {"provider": "OTHER"}, {"interval": "60M"}):
        with pytest.raises(ValueError, match="PROVENANCE_INVALID"):
            plan({key: replace(cached[key], **changes)})


def test_evaluator_accepts_only_current_affordable_candidate_scan():
    cached = windows()
    _, _, candidates = _fixture()
    decision = plan(cached, budget=7)
    assert decision.candidate_capacity == 1
    result = validate_slot_inputs(plan=decision, as_of_ms=AS_OF, windows=cached, candidates=candidates)
    assert set(result.candidate_technical) == set(candidates)
    extra = {**candidates, "ETH_USDT_PERP": candidates["SOL_USDT_PERP"]}
    with pytest.raises(ValueError, match="CANDIDATE_CAPACITY_EXCEEDED"):
        validate_slot_inputs(plan=decision, as_of_ms=AS_OF, windows=cached, candidates=extra)
    with pytest.raises(ValueError, match="SLOT_TIME_MISMATCH"):
        validate_slot_inputs(plan=decision, as_of_ms=AS_OF + 900_000, windows=cached, candidates={})
    blocked = plan(cached, positions=None)
    with pytest.raises(ValueError, match="CANDIDATE_SCAN_NOT_PLANNED"):
        validate_slot_inputs(plan=blocked, as_of_ms=AS_OF, windows=cached, candidates={})
