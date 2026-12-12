"""Prepared quality reader using the same V0.6 reservation as Signal.

No workflow or credential binding. A trusted caller supplies a prepaid SQL
executor, the protected identity check and a fresh, private SDK store factory.
The caller must not share that store between executions.
"""
from __future__ import annotations

import re
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from crypto_autopilot.paper.cloud_budget_v0_1 import BudgetBlocked, CloudBudgetGuard
from crypto_autopilot.paper.prepaid_query_controller_v0_1 import PrepaidQueryMeter
from crypto_autopilot.paper.shared_writer_budget_gate_v0_5 import Query, SharedWriterReservation
from crypto_autopilot.paper.shared_writer_r2_budget_v0_3 import SharedWriterR2BudgetV06
from crypto_autopilot.research.signal_quality import evaluate_research_signal_quality
from crypto_autopilot.research.signal_quality_admission import (
    AdmittedQualityReadAttempts,
    QualityReadBinding,
)
from crypto_autopilot.storage.r2 import R2Store

READER = "crypto-autopilot:research-signal-quality-v0-1"
NAMESPACE = "research/signal-layer/v0-2"
GET_LIMIT = 3


@dataclass(frozen=True, slots=True)
class QualityScope:
    binding: QualityReadBinding
    slot_ms: int
    ticket_ref: str


class _Grant:
    def __init__(self, binding: QualityReadBinding, budget: SharedWriterR2BudgetV06):
        self.binding = binding
        self._budget = budget
        self._lock = threading.Lock()
        self._active = True
        self._next = 1

    def close(self) -> None:
        with self._lock:
            self._active = False

    def reserve_class_b_get(self, *, binding: QualityReadBinding, sequence: int) -> bool:
        with self._lock:
            if (not self._active or binding != self.binding or type(sequence) is not int
                    or sequence != self._next or sequence > GET_LIMIT):
                self._active = False
                return False
            self._active = False
            self._budget.reserve("R2_CLASS_B")
            self._next += 1
            self._active = True
            return True


def run_shared_quality_check(
    *, scope: QualityScope, protected_scope: Callable[[], QualityScope],
    guard: CloudBudgetGuard, execute: Query, query_meter: PrepaidQueryMeter,
    make_store: Callable[[], R2Store], expected_run_id: str | None = None,
    previous_report: Mapping[str, Any] | None = None, execution_enabled: bool = False,
) -> dict[str, object]:
    """Never release a reservation on failure, reuse, or the one-GET fast path."""
    if execution_enabled is False:
        return {"status": "SKIPPED_DISABLED", "external_access_performed": False}
    if (execution_enabled is not True or type(scope) is not QualityScope
            or type(scope.binding) is not QualityReadBinding
            or type(query_meter) is not PrepaidQueryMeter or type(guard) is not CloudBudgetGuard):
        raise BudgetBlocked("BLOCKED_QUALITY_INPUT")
    target = scope.binding
    if (not isinstance(target.account, str) or not re.fullmatch("[a-f0-9]{32}", target.account)
            or not isinstance(target.bucket, str) or not re.fullmatch("[a-z0-9-]{3,63}", target.bucket)
            or target.namespace != NAMESPACE or type(scope.slot_ms) is not int or scope.slot_ms <= 0
            or not isinstance(target.execution_id, str)
            or not re.fullmatch(r"github-[1-9][0-9]*-1", target.execution_id)):
        raise BudgetBlocked("BLOCKED_QUALITY_IDENTITY")
    slot = f"slot:{scope.slot_ms}"
    ticket = query_meter.report()
    if ticket["ticket_ref"] != scope.ticket_ref or ticket["query_attempts_charged"] != 0:
        raise BudgetBlocked("BLOCKED_QUALITY_TICKET")
    costs = ticket["ticket_envelope_charged_in_full"]
    previous_ms = scope.slot_ms

    def validate() -> None:
        nonlocal previous_ms
        current = protected_scope()
        if type(current) is not QualityScope or current != scope:
            raise BudgetBlocked("BLOCKED_QUALITY_SCOPE_CHANGED")
        query_meter.validate_binding(writer_id=READER, slot_id=slot)
        if guard.storage_capacity_state() == "HARD_STOP":
            raise BudgetBlocked("BLOCKED_BUDGET_STORAGE_HARD_STOP")
        now = guard.clock_ms()
        if (type(now) is not int or now < previous_ms or now - scope.slot_ms > 600_000
                or now // 86_400_000 != scope.slot_ms // 86_400_000):
            raise BudgetBlocked("BLOCKED_QUALITY_CLOCK")
        previous_ms = now

    validate()
    # Test capacity for the entire path before even attempting shared SQL.
    # Do not debit the real per-send counters on this dry check.
    trial = CloudBudgetGuard(snapshot=guard.snapshot, policy=guard.policy, clock_ms=guard.clock_ms)
    if guard.attempted_usage() != trial.attempted_usage():
        raise BudgetBlocked("BLOCKED_QUALITY_GUARD_ALREADY_USED")
    for _ in range(GET_LIMIT):
        trial.reserve_r2_class_b()
    reservation = SharedWriterReservation(
        writer_id=READER, slot_id=slot, idempotency_key=slot,
        slot_at_ms=scope.slot_ms, reserved_at_ms=previous_ms,
        provider_requests=0, r2_class_a=0, r2_class_b=GET_LIMIT, r2_new_bytes=0,
        d1_queries=costs["queries"], d1_rows_read=costs["rows_read"],
        d1_rows_written=costs["rows_written"], d1_storage_growth_bytes=costs["storage_bytes"],
    )

    def checked_query(sql, params):
        validate()
        result = execute(sql, params)
        validate()
        return result

    budget = SharedWriterR2BudgetV06.admit(
        reservation=reservation, guard=guard, execute=checked_query, query_meter=query_meter,
        validate_binding=validate, execution_enabled=True,
    )
    store = make_store()
    if type(store) is not R2Store or store.bucket != target.bucket:
        raise BudgetBlocked("BLOCKED_QUALITY_STORE")
    grant = _Grant(target, budget)
    hook = AdmittedQualityReadAttempts(endpoint=store.endpoint_url, binding=target, grant=grant)
    store.client.meta.events.register("before-send.s3", hook.before_send)
    try:
        validate()
        result = evaluate_research_signal_quality(
            store, namespace=NAMESPACE, now=datetime.fromtimestamp(previous_ms / 1000, UTC),
            expected_run_id=expected_run_id, previous_report=previous_report,
        )
        validate()
        expected = 1 if result["decision"] == "NO_CHANGE" else GET_LIMIT
        if hook.blocked or hook.sends != expected or hook.sends != len(result["objects_read"]):
            raise BudgetBlocked("BLOCKED_QUALITY_SEND_COUNT")
        return {**result, "r2_admitted_get_attempts": hook.sends, "class_b_reserved": GET_LIMIT}
    finally:
        grant.close()
