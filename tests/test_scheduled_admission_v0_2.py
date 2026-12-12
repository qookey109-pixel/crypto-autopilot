"""Scheduled research integration, intercepted transport, no real claims or I/O."""
import os
import unittest
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
from unittest.mock import patch

import test_prepaid_query_controller_v0_1 as tickets
import test_shared_quality_read_v0_1 as quality

from crypto_autopilot.paper.cloud_budget_ledger_v0_1 import D1LedgerUnavailable
from crypto_autopilot.paper.cloud_budget_v0_1 import BudgetBlocked
from crypto_autopilot.paper.cloud_r2_store_v0_1 import BudgetedR2Store
from crypto_autopilot.paper.prepaid_query_controller_v0_1 import AllocationEvidence
from crypto_autopilot.paper.shared_writer_budget_gate_v0_5 import (
    READ_SHARED_WRITER_SQL,
    RESERVE_SHARED_WRITER_SQL,
    reservation_params,
)
from crypto_autopilot.research.prepaid_research_d1_v0_1 import WRITER, ResearchPrepaidD1Client
from crypto_autopilot.research.scheduled_admission_v0_2 import (
    WORKFLOWS,
    ScheduledJob,
    ScheduledResearchD1Client,
    claim_scheduled_research,
)
from crypto_autopilot.research.shared_quality_read_v0_1 import READER, run_shared_quality_check
from crypto_autopilot.research.shared_signal_collection_v0_3 import run_shared_signal_collection

# Public GitHub schedule run ID, created_at and updated_at. Historical timing
# inputs only. All run states, clocks, authorities and account evidence are fixtures.
OBSERVED = (
    (48845775374, "2026-12-11T18:18:12Z", "2026-12-11T18:19:23Z"),
    (48599086864, "2026-12-10T16:56:49Z", "2026-12-10T16:57:46Z"),
    (48330518915, "2026-12-09T14:58:56Z", "2026-12-09T14:59:55Z"),
    (48069347016, "2026-12-08T13:21:58Z", "2026-12-08T13:23:00Z"),
    (47812650161, "2026-12-07T11:41:54Z", "2026-12-07T11:42:54Z"),
    (47638734576, "2026-12-06T10:29:51Z", "2026-12-06T10:30:51Z"),
    (47511441033, "2026-12-05T10:50:51Z", "2026-12-05T10:51:49Z"),
    (47257953308, "2026-12-04T03:16:40Z", "2026-12-04T03:17:45Z"),
    (47004719276, "2026-12-03T00:36:54Z", "2026-12-03T00:37:57Z"),
    (46726557734, "2026-12-01T19:27:42Z", "2026-12-01T19:28:46Z"),
    (46412277837, "2026-11-30T11:45:49Z", "2026-11-30T11:46:58Z"),
    (46252913759, "2026-11-29T10:33:35Z", "2026-11-29T10:34:27Z"),
)


def ms(timestamp):
    return int(datetime.fromisoformat(timestamp).timestamp() * 1000)


class ScheduledResearchTests(unittest.TestCase):
    def setUp(self):
        self.q = quality.SharedQualityTest("test_collector_six_plus_reader_three_exact_cap_and_replay")
        self.q.setUp()
        self.addCleanup(self.q.doCleanups)
        self.f = self.q.f
        self.host = self.q.host
        self.authority = deepcopy(self.q.authority)
        self.authority.update(starts_on="2026-11-29", ends_on="2026-12-12")
        for row, writer in zip(self.authority["writers"], (WRITER, READER), strict=True):
            workflow, path = WORKFLOWS[writer]
            row.update(writer_id=writer, daily_tickets=1, workflow_id=workflow, workflow_path=path)
        self.github = tickets.FakeGitHub(self.authority)
        self.job = self.configure(WRITER, *OBSERVED[0])

    def configure(self, writer, number, start, end):
        wid, path = WORKFLOWS[writer]
        run = self.github.run(number, 1, wid, "a")
        run.update(path=path, created_at=start, run_started_at=start)
        self.github.runs[number] = run
        self.host.now = ms(end)
        self.f.snapshot = replace(self.f.snapshot, measured_through_ms=self.host.now,
                                  observed_at_ms=self.host.now)
        return ScheduledJob(writer, number, tickets.SHA, start, "a" * 32, "fixture")

    def claim(self, **options):
        evidence = AllocationEvidence(
            account_coverage_complete=True, zero_cost_verified=True,
            observed_at_ms=self.host.now, measured_through_ms=self.host.now,
            available={"queries": 1000, "rows_read": 1000000, "rows_written": 10000,
                       "storage_bytes": 10000000},
        )
        kwargs = dict(current_job=lambda: self.job, authority_document=self.authority,
                      transport=self.github, evidence=evidence, clock_ms=lambda: self.host.now,
                      execution_enabled=True)
        return claim_scheduled_research(**{**kwargs, **options})

    def client(self, claim):
        return ScheduledResearchD1Client(
            admission=claim, account_id=self.job.account, api_token="synthetic",
            database_id=quality.paper.DB_ID, database_evidence=self.host.database_evidence(),
            usage_guard=self.host.make_guard(), execution_enabled=True,
        )

    def test_observed_schedule_times_legacy_rejected_successor_accepted(self):
        self.assertEqual(len(OBSERVED), 12)
        for row in OBSERVED:
            with self.subTest(run=row[0]):
                self.job = self.configure(WRITER, *row)
                with self.assertRaisesRegex(BudgetBlocked, "RESEARCH_SLOT_OR_WRITER"):
                    ResearchPrepaidD1Client(writer_id=WRITER, slot_id=f"slot:{ms(row[1])}")
                claimed = self.claim()
                self.assertEqual(claimed.envelope().slot_at_ms, ms(row[1]))
                self.assertEqual(claimed.envelope().reserved_at_ms, ms(row[2]))
                self.assertEqual(claimed.meter.report()["query_attempts_charged"], 0)
        self.assertEqual(len(self.github.refs), 12)
        self.assertEqual(len(self.github.calls), 12 * 8)
        self.assertEqual(self.f.sql_called, [])

    def test_one_ticket_survives_a_second_fresh_run_on_the_same_utc_day(self):
        self.claim()
        self.job = self.configure(WRITER, 901, "2026-12-11T23:58:00Z", "2026-12-11T23:59:00Z")
        with self.assertRaises(BudgetBlocked):
            self.claim()
        self.assertEqual(len(self.github.refs), 1)

    def test_wrong_event_mismatched_time_rerun_or_old_sha_cannot_claim(self):
        good = self.github.runs[self.job.run_id].copy()
        for change in (dict(event="workflow_dispatch"), dict(run_attempt=2),
                       dict(created_at="2026-12-11T18:18:11Z"), dict(head_sha="b"*40),
                       dict(status="completed"), dict(head_branch="topic"),
                       dict(run_started_at="2026-12-11T18:20:00Z")):
            with self.subTest(change=change), self.assertRaises(BudgetBlocked):
                self.github.runs[self.job.run_id] = {**good, **change}
                self.claim()
        self.assertEqual(self.github.refs, {})

    def test_stale_future_rollover_and_disabled_fail_before_github(self):
        with self.assertRaises(BudgetBlocked):
            self.claim(execution_enabled=False)
        for value in (ms(self.job.created_at) - 1, ms(self.job.created_at) + 600001):
            self.host.now = value
            with self.assertRaises(BudgetBlocked):
                self.claim()
        self.job = self.configure(WRITER, 902, "2026-12-11T23:59:59Z", "2026-12-12T00:00:00Z")
        with self.assertRaises(BudgetBlocked):
            self.claim()
        self.assertEqual(self.github.calls, [])

    def test_stale_evidence_and_time_rollback_after_claim_remain_blocked(self):
        claim = self.claim()
        self.host.now -= 1
        with self.assertRaises(BudgetBlocked):
            claim.validate()
        self.host.now += 1
        with self.assertRaises(BudgetBlocked):
            claim.validate()
        self.job = self.configure(WRITER, *OBSERVED[1])
        claim = self.claim()
        self.host.now += 60001
        with self.assertRaisesRegex(BudgetBlocked, "STALE"):
            claim.validate()

    def test_cross_role_sql_and_changed_envelope_never_reach_transport(self):
        claim = self.claim()
        client = self.client(claim)
        changed = replace(claim.envelope(), r2_class_b=3)
        with patch.object(client, "_request") as send:
            for sql, params in ((READ_SHARED_WRITER_SQL, (READER, changed.slot_id)),
                                (RESERVE_SHARED_WRITER_SQL, reservation_params(changed))):
                with self.assertRaises(D1LedgerUnavailable):
                    client.query(sql, params)
            send.assert_not_called()
        self.assertEqual(claim.meter.report()["query_attempts_charged"], 0)

    def test_observed_pair_through_prepaid_sql_publication_and_quality(self):
        def storage(**kw):
            return BudgetedR2Store(client=self.f.sdk, bucket=kw["bucket"],
                                   before_external=kw["before_external"])

        with (
            patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": self.job.account,
                                    "R2_BUCKET_NAME": self.job.bucket}),
            patch("crypto_autopilot.paper.prepaid_d1_client_v0_1.PrepaidCloudflareD1QueryClient._request",
                  side_effect=self.f.sqlite_request),
            patch.object(BudgetedR2Store, "from_credentials", side_effect=storage),
        ):
            signal = self.claim()
            upstream = signal.job.run_name
            result = run_shared_signal_collection(
                sources=quality.fixtures.SOURCES, run_id=upstream, reservation=signal.envelope(),
                guard=self.f.guard(), execute=self.client(signal).query, query_meter=signal.meter,
                validate_binding=signal.validate, transport=self.f.source,
                credentials={"account_id": self.job.account, "bucket": self.job.bucket,
                             "access_key_id": "fixture", "secret_access_key": "fixture"},
                execution_enabled=True,
            )
            self.assertEqual(result["status"], "PUBLISHED")
            self.job = self.configure(READER, 48850213657, "2026-12-11T18:42:19Z",
                                      "2026-12-11T18:42:43Z")
            reader = self.claim()
            report = run_shared_quality_check(
                scope=reader.quality_scope(), protected_scope=reader.quality_scope,
                guard=self.f.guard(), execute=self.client(reader).query, query_meter=reader.meter,
                make_store=self.q.factory, expected_run_id=upstream, execution_enabled=True,
            )
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["source_binding"], "MATCHED_TRIGGERING_RUN")
        self.assertEqual(self.q.total(), 9)
        self.assertEqual(len(self.github.refs), 2)
        self.assertEqual(self.q.transport.call_count, 3)
        self.assertEqual(len(self.f.sql_called), 2)
        for meter in (reader.meter, signal.meter):
            self.assertEqual(meter.report()["query_attempts_charged"], 2)
