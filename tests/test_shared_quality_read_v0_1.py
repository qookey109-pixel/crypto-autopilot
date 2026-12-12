"""Exercise both readers against one real SQL policy, with isolated fake transports."""
import io
import json
import os
import unittest
from copy import deepcopy
from dataclasses import replace
from unittest.mock import Mock, patch
from urllib.parse import unquote, urlsplit

import test_prepaid_d1_runtime_v0_1 as paper
import test_prepaid_query_controller_v0_1 as tickets
import test_research_v05_collection_integration as fixtures
from botocore.awsrequest import AWSResponse
from botocore.httpsession import URLLib3Session

from crypto_autopilot.paper.cloud_budget_v0_1 import BudgetBlocked, CloudBudgetPolicy
from crypto_autopilot.paper.cloud_r2_store_v0_1 import BudgetedR2Store
from crypto_autopilot.paper.prepaid_query_controller_v0_1 import (
    AllocationEvidence,
    claim_prepaid_query_meter,
)
from crypto_autopilot.paper.shared_writer_budget_gate_v0_4 import READ_SHARED_WRITER_SQL
from crypto_autopilot.research.shared_quality_read_v0_1 import (
    NAMESPACE,
    READER,
    QualityScope,
    run_shared_quality_check,
)
from crypto_autopilot.research.shared_signal_collection_v0_3 import run_shared_signal_collection
from crypto_autopilot.research.signal_quality import ResearchSignalQualityError
from crypto_autopilot.research.signal_quality_admission import QualityReadBinding
from crypto_autopilot.storage.r2 import R2Store


class SharedQualityTest(unittest.TestCase):
    def setUp(self):
        for name in ("socket.getaddrinfo", "socket.socket.connect", "socket.socket.connect_ex"):
            self.enterContext(patch(name, side_effect=AssertionError("unexpected network")))
        self.f = fixtures.ResearchV05CollectionTests(
            "test_existing_github_run_identity_survives_shared_collection"
        )
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.host = self.f.f.f
        self.start = self.host.now
        self.f.db.execute("INSERT INTO cloudflare_shared_writer_identities_v0_3 "
                          "VALUES (?, 'ACTIVE', ?, ?)", (READER, "b" * 64, self.start))
        self.authority = deepcopy(self.host.authority)
        self.authority["writers"][1]["writer_id"] = READER
        self.github = tickets.FakeGitHub(self.authority)
        self.github.runs[202] = self.github.run(202, 2, 8, "b")
        self.transport = self.enterContext(patch.object(URLLib3Session, "send", side_effect=self.reply))
        self.factory = Mock(side_effect=lambda: R2Store(
            account_id="a" * 32, bucket="fixture", access_key_id="fixture", secret_access_key="fixture",
        ))
        self.args = self.arguments(201)

    def arguments(self, number):
        stamp = self.host.github.runs[101]["created_at"]
        self.github.runs[number].update(created_at=stamp, run_started_at=stamp)
        now = self.host.now
        meter = claim_prepaid_query_meter(
            authority_document=self.authority, writer_id=READER, slot_id=f"slot:{now}",
            run_id=number, transport=self.github, clock_ms=lambda: self.host.now,
            evidence=AllocationEvidence(
                account_coverage_complete=True, zero_cost_verified=True,
                observed_at_ms=now, measured_through_ms=now,
                available={"queries": 1000, "rows_read": 1000000, "rows_written": 10000,
                           "storage_bytes": 10000000},
            ),
        )
        target = QualityReadBinding("a" * 32, "fixture", NAMESPACE, f"github-{number}-1")
        scope = QualityScope(target, now, meter.report()["ticket_ref"])
        return dict(
            scope=scope, protected_scope=lambda: scope, guard=self.f.guard(),
            execute=lambda sql, params: self.f.sqlite_request(sql, params)[0],
            query_meter=meter, make_store=self.factory, expected_run_id="github-101-1",
        )

    def collect(self):
        def store_factory(**kwargs):
            return BudgetedR2Store(client=self.f.sdk, bucket=kwargs["bucket"],
                                   before_external=kwargs["before_external"])
        with (
            patch.object(fixtures, "run_shared_signal_collection", run_shared_signal_collection),
            patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": "a" * 32, "R2_BUCKET_NAME": "fixture"}),
            patch("crypto_autopilot.paper.prepaid_d1_client_v0_1.PrepaidCloudflareD1QueryClient._request",
                  side_effect=self.f.sqlite_request),
            patch.object(BudgetedR2Store, "from_credentials", side_effect=store_factory),
        ):
            self.assertEqual(self.f.run_collection("github-101-1")["status"], "PUBLISHED")

    def reply(self, request):
        self.assertEqual(request.method, "GET")
        path = unquote(urlsplit(request.url).path).lstrip("/").removeprefix("fixture/")
        data = self.f.sdk.objects[path]
        return AWSResponse(request.url, 200, {"content-length": str(len(data))}, io.BytesIO(data))

    def total(self):
        return self.f.db.execute(
            "SELECT COALESCE(SUM(r2_class_b),0) FROM cloudflare_shared_writer_reservations_v0_3"
        ).fetchone()[0]

    def limit(self, value):
        self.f.db.execute("UPDATE cloudflare_shared_writer_budget_policy_v0_4 "
                          "SET r2_class_b_per_rolling_31_days=?", (value,))

    def test_disabled_and_insufficient_local_headroom_stop_before_sql(self):
        self.assertEqual(run_shared_quality_check(**self.args)["status"], "SKIPPED_DISABLED")
        guard = self.args["guard"]
        guard.snapshot = replace(guard.snapshot, pending_class_b_day=guard.policy.r2_class_b_per_day - 2)
        with self.assertRaisesRegex(BudgetBlocked, "DAILY_LIMIT"):
            run_shared_quality_check(**self.args, execution_enabled=True)
        self.assertEqual(self.f.sql_called, [])
        self.factory.assert_not_called()
        self.transport.assert_not_called()

    def test_collector_six_plus_reader_three_exact_cap_and_replay(self):
        self.limit(9)
        self.collect()
        self.assertEqual(self.total(), 6)
        result = run_shared_quality_check(**self.args, execution_enabled=True)
        self.assertEqual((result["status"], result["lineage"]), ("PASS", "PASS"))
        self.assertEqual(result["source_binding"], "MATCHED_TRIGGERING_RUN")
        self.assertEqual(result["r2_admitted_get_attempts"], 3)
        self.assertEqual(self.total(), 9)
        with self.assertRaisesRegex(BudgetBlocked, "EXISTING_RESERVATION"):
            run_shared_quality_check(**self.arguments(202), execution_enabled=True)
        self.assertEqual(self.factory.call_count, 1)
        self.assertEqual(self.transport.call_count, 3)
        self.assertEqual(self.total(), 9)

    def test_no_change_uses_one_get_and_retains_whole_reservation(self):
        self.collect()
        first = run_shared_quality_check(**self.args, execution_enabled=True)
        self.host.now += 1000
        result = run_shared_quality_check(**self.arguments(202), previous_report=first,
                                          execution_enabled=True)
        self.assertEqual(result["decision"], "NO_CHANGE")
        self.assertEqual(result["r2_admitted_get_attempts"], 1)
        self.assertEqual(self.transport.call_count, 4)
        self.assertEqual(self.total(), 12)

    def test_one_short_denies_reader_before_sdk_creation(self):
        self.limit(8)
        self.collect()
        with self.assertRaisesRegex(BudgetBlocked, "POLICY_OR_WRITER_GATE"):
            run_shared_quality_check(**self.args, execution_enabled=True)
        self.assertEqual(self.total(), 6)
        self.factory.assert_not_called()
        self.transport.assert_not_called()

    def test_reverse_order_failed_reader_retains_three_and_blocks_signal(self):
        self.limit(8)
        self.factory.side_effect = RuntimeError("fixture failure")
        with self.assertRaisesRegex(RuntimeError, "fixture failure"):
            run_shared_quality_check(**self.args, execution_enabled=True)
        with self.assertRaisesRegex(BudgetBlocked, "POLICY_OR_WRITER_GATE"):
            self.collect()
        self.assertEqual(self.total(), 3)
        self.assertEqual(self.f.sources_called, [])
        self.assertEqual(self.f.sdk.events, [])
        self.transport.assert_not_called()

    def test_binding_change_after_first_get_stops_before_second(self):
        self.collect()
        original = self.args["scope"]

        def changed():
            return replace(original, ticket_ref="changed") if self.transport.call_count else original

        self.args["protected_scope"] = changed
        with self.assertRaises(ResearchSignalQualityError):
            run_shared_quality_check(**self.args, execution_enabled=True)
        self.assertEqual(self.transport.call_count, 1)
        self.assertEqual(self.total(), 9)

    def paper_runtime(self, *, corrupt_read_cost=False):
        runtime = paper.PrepaidD1RuntimeTests("test_meter_readonly_checks_never_debit_or_refresh")
        with patch.object(paper, "NOW", paper.NOW + paper.SLOT_MS):
            runtime.setUp()
        self.addCleanup(runtime.doCleanups)
        size = [1024]

        def send(request, timeout):
            data = json.loads(request.data)
            sql = data["sql"]
            prior = self.f.db.total_changes
            cursor = self.f.db.execute(sql, tuple(data["params"]))
            names = tuple(item[0] for item in cursor.description or ())
            rows = tuple(dict(zip(names, row, strict=True)) for row in cursor.fetchall())
            self.f.db.commit()
            writes = self.f.db.total_changes - prior
            if sql == READ_SHARED_WRITER_SQL:
                self.assertEqual(writes, 0)
                if corrupt_read_cost:
                    writes = 7
            if writes:
                size[0] += 64
            return paper.Response(paper.body(rows=rows, reads=1, writes=writes, size=size[0]))

        opener = Mock()
        opener.open.side_effect = send
        self.enterContext(patch(f"{paper.CLIENT_MODULE}.build_opener", return_value=opener))

        def advance(number, previous=None):
            if previous is not None:
                runtime.now += paper.SLOT_MS
                runtime._set_run(number)
                runtime.meter = runtime.claim(number)
            self.assertGreater(runtime.now, self.start)
            slot = runtime.runtime(database_size=size[0])
            return slot.run_slot(tick_ms=runtime.now, previous_slot=previous,
                                 activation_enabled=True, run_id=f"synthetic-main-{number}")

        return runtime, advance

    def test_two_paper_slots_resume_on_the_same_sql_budget_after_both_research_roles(self):
        self.collect()
        run_shared_quality_check(**self.args, execution_enabled=True)
        per_slot = CloudBudgetPolicy().r2_class_b_per_run
        self.limit(9 + 2 * per_slot)
        runtime, advance = self.paper_runtime()
        first = advance(101)
        self.assertEqual(self.total(), 9 + per_slot)
        resumed = advance(102, first["slot_id"])
        for result in (first, resumed):
            self.assertEqual(result["state"], "NO_TRADE")
            self.assertEqual(result["account"]["initial_equity_usd"], 10000)
            self.assertEqual(result["account"]["open_position_count"], 0)
        self.assertEqual(self.total(), 9 + 2 * per_slot)
        self.assertEqual(self.f.db.execute(
            "SELECT COUNT(*) FROM cloud_paper_budget_reservations WHERE state='SETTLED'"
        ).fetchone()[0], 2)
        self.assertTrue(runtime.sdk.calls)

    def test_one_short_after_research_blocks_paper_before_object_storage(self):
        self.collect()
        run_shared_quality_check(**self.args, execution_enabled=True)
        self.limit(9 + CloudBudgetPolicy().r2_class_b_per_run - 1)
        runtime, advance = self.paper_runtime()
        with self.assertRaisesRegex(BudgetBlocked, "POLICY_OR_WRITER_GATE"):
            advance(101)
        self.assertEqual(runtime.sdk.calls, [])
        self.assertEqual(self.total(), 9)

    def test_expiry_after_committed_reservation_blocks_store_creation(self):
        def delayed(sql, params):
            result = self.f.sqlite_request(sql, params)[0]
            self.host.now += 60_001
            return result
        self.args["execute"] = delayed
        with self.assertRaises(BudgetBlocked):
            run_shared_quality_check(**self.args, execution_enabled=True)
        self.assertEqual(self.total(), 3)
        self.factory.assert_not_called()
        self.transport.assert_not_called()

    def test_inconsistent_cost_on_replay_remains_unverified_and_blocks_paper(self):
        self.collect()
        run_shared_quality_check(**self.args, execution_enabled=True)
        self.limit(9 + CloudBudgetPolicy().r2_class_b_per_run - 1)
        runtime, advance = self.paper_runtime(corrupt_read_cost=True)
        with self.assertRaisesRegex(BudgetBlocked, "REPLAY_UNVERIFIED"):
            advance(101)
        self.assertEqual(runtime.sdk.calls, [])
        self.assertEqual(self.total(), 9)
