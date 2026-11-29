from __future__ import annotations

import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from botocore.awsrequest import AWSResponse
from botocore.httpsession import URLLib3Session

import test_shared_writer_budget_gate_v0_4 as ledger_fixture

from crypto_autopilot.paper.cloud_budget_v0_1 import (
    BudgetBlocked, CloudBudgetGuard, R2UsageSnapshot,
)
from crypto_autopilot.paper.cloud_r2_store_v0_1 import BudgetedR2Store
from crypto_autopilot.paper.shared_writer_budget_gate_v0_4 import SharedWriterReservation
from crypto_autopilot.paper.shared_writer_r2_budget_v0_1 import SharedWriterR2Budget
from crypto_autopilot.paper.shared_writer_r2_budget_v0_3 import SharedWriterR2BudgetV06

NOW = 1_800_000_000_000


@dataclass
class Result:
    rows: tuple[dict[str, object], ...]


class Meter:
    def __init__(self):
        self.charges = []

    def charge_before_query(self, *, writer_id, slot_id, operation):
        self.charges.append((writer_id, slot_id, operation))
        return "CHARGED"


class Backend:
    def __init__(self):
        self.calls = 0

    def put_object(self, **kwargs):
        self.calls += 1
        raise RuntimeError("transport failed")


class SharedR2BudgetTests(unittest.TestCase):
    def fixture(self):
        snapshot = R2UsageSnapshot(
            account_wide=True, reservation_coverage_complete=True,
            observed_at_ms=NOW, measured_through_ms=NOW, storage_bytes=0,
            class_a_month=0, class_b_month=0, class_a_31_days=0, class_b_31_days=0,
            class_a_day=0, class_b_day=0, provider_requests_day=0, new_bytes_day=0,
        )
        clock = [NOW]
        guard = CloudBudgetGuard(snapshot=snapshot, clock_ms=lambda: clock[0])
        reservation = SharedWriterReservation(
            writer_id="repo:writer", slot_id=f"slot:{NOW}", idempotency_key=f"slot:{NOW}",
            slot_at_ms=NOW, reserved_at_ms=NOW, provider_requests=0,
            r2_class_a=1, r2_class_b=1, r2_new_bytes=4,
            d1_queries=4, d1_rows_read=100, d1_rows_written=10,
            d1_storage_growth_bytes=100,
        )
        meter = Meter()
        calls = []
        def execute(sql, params):
            calls.append(sql)
            return Result(({"writer_id": reservation.writer_id,
                            "slot_id": reservation.slot_id},))
        return guard, reservation, meter, calls, execute, clock

    def admit(self, fixture):
        guard, reservation, meter, calls, execute, clock = fixture
        return SharedWriterR2Budget.admit(
            reservation=reservation, guard=guard, execute=execute,
            query_meter=meter, validate_binding=lambda: None,
        )

    def test_admission_then_attempt_caps(self):
        fixture = self.fixture()
        budget = self.admit(fixture)
        self.assertEqual(len(fixture[3]), 1)
        self.assertEqual(len(fixture[2].charges), 1)
        budget.reserve("R2_CLASS_A", 4)
        budget.reserve("R2_CLASS_B")
        with self.assertRaisesRegex(BudgetBlocked, "EXHAUSTED"):
            budget.reserve("R2_CLASS_A")
        self.assertEqual(budget.attempted_usage(),
                         {"r2_class_a": 1, "r2_class_b": 1, "r2_new_bytes": 4})

    def test_existing_reservation_never_reopens_r2(self):
        guard, reservation, meter, calls, _, clock = self.fixture()
        row = asdict(reservation)
        row["utc_day"] = reservation.utc_day
        def execute(sql, params):
            calls.append(sql)
            return Result(()) if len(calls) == 1 else Result((row,))
        with self.assertRaisesRegex(BudgetBlocked, "EXISTING_RESERVATION"):
            SharedWriterR2Budget.admit(
                reservation=reservation, guard=guard, execute=execute,
                query_meter=meter, validate_binding=lambda: None,
            )
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(meter.charges), 2)

    def test_stale_snapshot_and_bad_binding_precede_query(self):
        guard, reservation, meter, calls, execute, clock = self.fixture()
        clock[0] += 60_001
        with self.assertRaisesRegex(BudgetBlocked, "STALE"):
            SharedWriterR2Budget.admit(
                reservation=reservation, guard=guard, execute=execute,
                query_meter=meter, validate_binding=lambda: None,
            )
        self.assertEqual(calls, [])
        clock[0] = NOW
        def invalid():
            raise BudgetBlocked("binding changed")
        with self.assertRaisesRegex(BudgetBlocked, "binding"):
            SharedWriterR2Budget.admit(
                reservation=reservation, guard=guard, execute=execute,
                query_meter=meter, validate_binding=invalid,
            )
        self.assertEqual(calls, [])

    def test_failed_store_attempt_is_not_refunded_or_retried(self):
        budget = self.admit(self.fixture())
        backend = Backend()
        store = BudgetedR2Store(client=backend, bucket="fixture",
                                before_external=budget.reserve)
        with self.assertRaisesRegex(RuntimeError, "transport"):
            store.put_bytes("key", b"1234")
        with self.assertRaisesRegex(BudgetBlocked, "EXHAUSTED"):
            store.put_bytes("key", b"1234")
        self.assertEqual(backend.calls, 1)
        self.assertEqual(budget.attempted_usage()["r2_new_bytes"], 4)

    def sdk_store(self, budget):
        return BudgetedR2Store.from_credentials(
            account_id="fixture", bucket="fixture", access_key_id="test",
            secret_access_key="test", before_external=budget.reserve,
        )

    def test_sdk_charges_final_send_and_denies_next_operation_above_envelope(self):
        budget = self.admit(self.fixture())
        store = self.sdk_store(budget)
        def transport(request):
            if request.method == "GET":
                self.assertEqual(budget.attempted_usage()["r2_class_b"], 1)
                body = b"<Error><Code>NoSuchKey</Code></Error>"
                return AWSResponse(request.url, 404, {}, SimpleNamespace(stream=lambda: iter([body])))
            self.assertEqual(budget.attempted_usage()["r2_new_bytes"], 4)
            return AWSResponse(request.url, 200, {}, SimpleNamespace(stream=lambda: iter(())))
        with patch.object(URLLib3Session, "send", side_effect=transport) as wire:
            self.assertIsNone(store.get_bytes_if_exists("key"))
            self.assertEqual(store.put_bytes("key", b"1234").bytes, 4)
            with self.assertRaisesRegex(BudgetBlocked, "EXHAUSTED"):
                store.list_keys("prefix/")
        self.assertEqual(wire.call_count, 2)
        self.assertEqual(budget.attempted_usage(), {"r2_class_a": 1, "r2_class_b": 1, "r2_new_bytes": 4})

    def test_sdk_retry_after_failed_list_does_not_spend_or_send_again(self):
        budget = self.admit(self.fixture())
        store = self.sdk_store(budget)
        sdk = store.client._client
        # Force the real pinned SDK retry loop, regardless of its zero-retry configuration.
        sdk.meta.events.register_first("needs-retry.s3.ListObjectsV2",
                                       lambda attempts, **kwargs: 0 if attempts == 1 else None)
        body = b"<Error><Code>SlowDown</Code></Error>"
        def unavailable(request):
            self.assertEqual(budget.attempted_usage()["r2_class_a"], 1)
            return AWSResponse(request.url, 503, {}, SimpleNamespace(stream=lambda: iter([body])))
        with patch.object(URLLib3Session, "send", side_effect=unavailable) as wire:
            with self.assertRaisesRegex(BudgetBlocked, "UNEXPECTED_SEND"):
                store.list_keys("prefix/")
        self.assertEqual(wire.call_count, 1)
        self.assertEqual(budget.attempted_usage()["r2_class_a"], 1)

    def test_lost_sdk_response_keeps_full_reservation_across_reopen(self):
        seed = ledger_fixture.SharedWriterBudgetGateTests()
        seed.setUp()
        self.addCleanup(seed.tearDown)
        seed.db.commit()
        guard, _, meter, _, _, _ = self.fixture()
        from crypto_autopilot.paper.shared_writer_budget_gate_v0_5 import SharedWriterReservation
        reservation = SharedWriterReservation(**asdict(seed.reservation("project-a:writer", NOW)))

        def admit(db):
            return SharedWriterR2BudgetV06.admit(
                guard=guard, reservation=reservation, execute=ledger_fixture.SQLiteQuery(db),
                query_meter=meter, validate_binding=lambda: None, execution_enabled=True,
            )

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "account.sqlite"
            db = sqlite3.connect(path, isolation_level=None)
            try:
                seed.db.backup(db)
                store = self.sdk_store(admit(db))
                with patch.object(URLLib3Session, "send", side_effect=RuntimeError("response lost")) as wire:
                    with self.assertRaisesRegex(RuntimeError, "response lost"):
                        store.put_bytes("key", b"1234")
                    self.assertEqual(wire.call_count, 1)
            finally:
                db.close()
            reopened = sqlite3.connect(path, isolation_level=None)
            try:
                with patch.object(URLLib3Session, "send") as wire:
                    with self.assertRaisesRegex(BudgetBlocked, "EXISTING_RESERVATION"):
                        self.sdk_store(admit(reopened))
                    wire.assert_not_called()
                self.assertEqual(reopened.execute(
                    "SELECT r2_class_a, r2_new_bytes FROM cloudflare_shared_writer_reservations_v0_3"
                ).fetchall(), [(1, 100)])
            finally:
                reopened.close()

    def test_sdk_time_and_put_size_are_checked_after_request_preparation(self):
        for failure in ("stale", "size"):
            with self.subTest(failure=failure):
                fixture = self.fixture()
                budget = self.admit(fixture)
                store = self.sdk_store(budget)
                def change(request, **kwargs):
                    if failure == "stale":
                        fixture[-1][0] += 60_001
                    else:
                        request.headers["x-amz-decoded-content-length"] = "999"
                store.client._client.meta.events.register("before-sign.s3.PutObject", change)
                with patch.object(URLLib3Session, "send") as wire:
                    reason = "STALE" if failure == "stale" else "SIZE_MISMATCH"
                    with self.assertRaisesRegex(BudgetBlocked, reason):
                        store.put_bytes("key", b"1234")
                wire.assert_not_called()
                self.assertEqual(budget.attempted_usage()["r2_new_bytes"], 0)

    def test_parallel_callbacks_cannot_overspend(self):
        budget = self.admit(self.fixture())
        def attempt(_):
            try:
                budget.reserve("R2_CLASS_A", 1)
                return True
            except BudgetBlocked:
                return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(attempt, range(8))), 1)

    def test_invalid_operations_bytes_and_expiry(self):
        fixture = self.fixture()
        budget = self.admit(fixture)
        for op, size in (("DELETE", 0), ("R2_CLASS_B", 1),
                         ("R2_CLASS_A", True), ("R2_CLASS_A", -1)):
            with self.subTest(op=op, size=size), self.assertRaises(BudgetBlocked):
                budget.reserve(op, size)
        self.assertEqual(budget.attempted_usage()["r2_class_a"], 0)
        fixture[-1][0] += 60_001
        with self.assertRaisesRegex(BudgetBlocked, "STALE"):
            budget.reserve("R2_CLASS_A")
        self.assertEqual(budget.attempted_usage()["r2_class_a"], 0)

    def test_post_admission_failure_retains_charge(self):
        guard, reservation, meter, calls, execute, clock = self.fixture()
        count = [0]
        def binding():
            count[0] += 1
            if count[0] == 2:
                raise BudgetBlocked("binding changed")
        with self.assertRaisesRegex(BudgetBlocked, "binding"):
            SharedWriterR2Budget.admit(
                reservation=reservation, guard=guard, execute=execute,
                query_meter=meter, validate_binding=binding,
            )
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(meter.charges), 1)

    def test_ledger_failure_keeps_prepaid_debit(self):
        guard, reservation, meter, calls, execute, clock = self.fixture()
        def fail(sql, params):
            calls.append(sql)
            raise RuntimeError("network")
        with self.assertRaisesRegex(BudgetBlocked, "UNVERIFIED"):
            SharedWriterR2Budget.admit(
                reservation=reservation, guard=guard, execute=fail,
                query_meter=meter, validate_binding=lambda: None,
            )
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(meter.charges), 1)

    def test_unknown_coverage_precedes_query(self):
        guard, reservation, meter, calls, execute, clock = self.fixture()
        guard.snapshot = replace(guard.snapshot, reservation_coverage_complete=False)
        with self.assertRaisesRegex(BudgetBlocked, "INCOMPLETE"):
            SharedWriterR2Budget.admit(
                reservation=reservation, guard=guard, execute=execute,
                query_meter=meter, validate_binding=lambda: None,
            )
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
