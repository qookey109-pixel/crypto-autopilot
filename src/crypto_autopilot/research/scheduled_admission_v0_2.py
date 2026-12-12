"""Disabled scheduled-only successor. No dispatch, bootstrap or credential issuer.

A trusted host must authenticate the current job independently. Its creation
timestamp is cross-checked during the existing protected GitHub claim, never
inferred from cron. The one-ticket daily ring outlives process and slot changes.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from crypto_autopilot.paper.cloud_budget_ledger_v0_1 import D1LedgerUnavailable
from crypto_autopilot.paper.cloud_budget_v0_1 import BudgetBlocked
from crypto_autopilot.paper.prepaid_d1_client_v0_1 import PrepaidCloudflareD1QueryClient
from crypto_autopilot.paper.prepaid_query_controller_v0_1 import (
    AllocationEvidence,
    GitHubTransport,
    PoolAuthority,
    PrepaidQueryMeter,
    claim_prepaid_query_meter,
)
from crypto_autopilot.paper.shared_writer_budget_gate_v0_5 import (
    READ_SHARED_WRITER_SQL,
    RESERVE_SHARED_WRITER_SQL,
    SharedWriterReservation,
    reservation_params,
)
from crypto_autopilot.research.prepaid_research_d1_v0_1 import WRITER
from crypto_autopilot.research.shared_quality_read_v0_1 import NAMESPACE, READER, QualityScope
from crypto_autopilot.research.signal_quality_admission import QualityReadBinding

REPOSITORY = "qookey109-pixel/crypto-autopilot"
WORKFLOWS = {
    WRITER: (340924790, ".github/workflows/research-signal-layer-v0-2.yml"),
    READER: (340936187, ".github/workflows/research-signal-quality-v0-1.yml"),
}
_DAY = 86_400_000
_ISSUED = object()


@dataclass(frozen=True, slots=True)
class ScheduledJob:
    writer: str
    run_id: int
    head_sha: str
    created_at: str
    account: str
    bucket: str

    @property
    def run_name(self) -> str:
        return f"github-{self.run_id}-1"


def _utc_ms(value: str) -> int:
    if type(value) is not str or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value):
        raise BudgetBlocked("BLOCKED_SCHEDULE_TIMESTAMP")
    try:
        return int(datetime.fromisoformat(value).timestamp()) * 1000
    except (ValueError, OverflowError, OSError):
        raise BudgetBlocked("BLOCKED_SCHEDULE_TIMESTAMP") from None


def claim_scheduled_research(
    *, current_job: Callable[[], ScheduledJob], authority_document: dict[str, object],
    transport: GitHubTransport, evidence: AllocationEvidence, clock_ms: Callable[[], int],
    execution_enabled: bool = False,
):
    if execution_enabled is not True:
        raise BudgetBlocked("BLOCKED_SCHEDULE_DISABLED")
    authority = PoolAuthority.parse(authority_document)
    job = current_job()
    if (type(job) is not ScheduledJob or type(job.writer) is not str or job.writer not in WORKFLOWS
            or any(type(x) is not str for x in (job.account, job.bucket, job.head_sha))
            or authority.repository != REPOSITORY or type(job.run_id) is not int or job.run_id <= 0
            or not re.fullmatch("[a-f0-9]{40}", job.head_sha)
            or not re.fullmatch("[a-f0-9]{32}", job.account)
            or not re.fullmatch("[a-z0-9-]{3,63}", job.bucket)):
        raise BudgetBlocked("BLOCKED_SCHEDULE_JOB")
    allocation = next((w for w in authority.writers if w.writer_id == job.writer), None)
    if (allocation is None or allocation.daily_tickets != 1 or allocation.queries_per_ticket < 4
            or (allocation.workflow_id, allocation.workflow_path) != WORKFLOWS[job.writer]):
        raise BudgetBlocked("BLOCKED_SCHEDULE_ALLOCATION")
    created = _utc_ms(job.created_at)
    slot = f"slot:{created}"
    high = created
    failed = False
    matched = False

    def checked_clock():
        nonlocal high, failed
        if failed:
            raise BudgetBlocked("BLOCKED_SCHEDULE_REVIEW")
        failed = True
        active = current_job()
        now = clock_ms()
        if (type(active) is not ScheduledJob or active != job or type(now) is not int
                or now < high or now // _DAY != created // _DAY
                or now - created > authority.max_run_age_ms):
            raise BudgetBlocked("BLOCKED_SCHEDULE_STALE_OR_CHANGED")
        high = now
        failed = False
        return now

    def bound_transport(method, path, body=None):
        nonlocal matched
        if method == "POST" and not matched:
            raise BudgetBlocked("BLOCKED_SCHEDULE_UNVERIFIED")
        checked_clock()
        response = transport(method, path, body)
        checked_clock()
        if method == "GET" and path == f"/repos/{REPOSITORY}/actions/runs/{job.run_id}":
            run = response.payload
            if (response.status != 200 or run.get("event") != "schedule"
                    or run.get("created_at") != job.created_at or run.get("head_sha") != job.head_sha
                    or _utc_ms(run.get("run_started_at")) < created):
                raise BudgetBlocked("BLOCKED_SCHEDULE_RUN_MISMATCH")
            matched = True
        return response

    meter = claim_prepaid_query_meter(
        authority_document=authority_document, writer_id=job.writer, slot_id=slot,
        run_id=job.run_id, transport=bound_transport, evidence=evidence, clock_ms=checked_clock,
        authority_path="config/cloudflare_prepaid_query_controller_execution_v0_2.json",
    )
    if not matched:
        raise BudgetBlocked("BLOCKED_SCHEDULE_UNVERIFIED")
    return ScheduledAdmission(_ISSUED, job, created, meter, checked_clock)


@dataclass(frozen=True, slots=True, init=False)
class ScheduledAdmission:
    job: ScheduledJob
    slot_ms: int
    meter: PrepaidQueryMeter
    _clock: Callable[[], int]

    def __init__(self, issuer, job, created, meter, clock):
        if issuer is not _ISSUED:
            raise BudgetBlocked("BLOCKED_SCHEDULE_UNVERIFIED")
        object.__setattr__(self, "job", job)
        object.__setattr__(self, "slot_ms", created)
        object.__setattr__(self, "meter", meter)
        object.__setattr__(self, "_clock", clock)

    def validate(self):
        self.meter.validate_binding(writer_id=self.job.writer, slot_id=f"slot:{self.slot_ms}")

    def quality_scope(self):
        self.validate()
        if self.job.writer != READER:
            raise BudgetBlocked("BLOCKED_QUALITY_IDENTITY")
        target = QualityReadBinding(self.job.account, self.job.bucket, NAMESPACE, self.job.run_name)
        return QualityScope(target, self.slot_ms, self.meter.report()["ticket_ref"])

    def envelope(self, *, reserved_at_ms=None):
        self.validate()
        now = self._clock()
        when = now if reserved_at_ms is None else reserved_at_ms
        if type(when) is not int or not self.slot_ms <= when <= now:
            raise BudgetBlocked("BLOCKED_SCHEDULE_TIME")
        slot = f"slot:{self.slot_ms}"
        costs = self.meter.report()["ticket_envelope_charged_in_full"]
        provider, a, b, growth = (3, 3, 6, 270336) if self.job.writer == WRITER else (0, 0, 3, 0)
        return SharedWriterReservation(
            writer_id=self.job.writer, slot_id=slot, idempotency_key=slot, slot_at_ms=self.slot_ms,
            reserved_at_ms=when, provider_requests=provider, r2_class_a=a, r2_class_b=b,
            r2_new_bytes=growth, d1_queries=costs["queries"], d1_rows_read=costs["rows_read"],
            d1_rows_written=costs["rows_written"], d1_storage_growth_bytes=costs["storage_bytes"],
        )


class ScheduledResearchD1Client(PrepaidCloudflareD1QueryClient):
    """Only shared reservation and replay read, with no clock or workload substitution."""

    def __init__(self, *, admission, account_id, execution_enabled=False, **kwargs):
        if (execution_enabled is not True or type(admission) is not ScheduledAdmission
                or admission.job.account != account_id):
            raise BudgetBlocked("BLOCKED_SCHEDULE_CLIENT")
        admission.validate()
        self._admission = admission
        super().__init__(
            account_id=account_id, writer_id=admission.job.writer, slot_id=f"slot:{admission.slot_ms}",
            query_meter=admission.meter, **kwargs,
        )

    def _validate_statement(self, sql, params):
        self._admission.validate()
        if type(params) is not tuple or type(sql) is not str or any(
            type(value) not in (int, str) for value in params
        ):
            raise D1LedgerUnavailable("D1_LEDGER_STATEMENT_NOT_APPROVED")
        if sql == READ_SHARED_WRITER_SQL and params == (self._writer, self._slot):
            return "REPLAY_READ"
        if sql == RESERVE_SHARED_WRITER_SQL and len(params) == sql.count("?"):
            expected = reservation_params(self._admission.envelope(reserved_at_ms=params[8]))
            if params == expected and all(type(a) is type(b) for a, b in zip(params, expected, strict=True)):
                return "RESERVATION"
        raise D1LedgerUnavailable("D1_LEDGER_STATEMENT_NOT_APPROVED")

    def _request(self, sql, params):
        self._validate_statement(sql, params)
        result = super()._request(sql, params)
        try:
            self._validate_statement(sql, params)
            self._guard.validate_evidence()
            self._database_evidence.validate(database_id=self._database_id, guard=self._guard)
        except Exception:
            raise D1LedgerUnavailable("D1_LEDGER_RESPONSE_UNVERIFIED") from None
        return result
