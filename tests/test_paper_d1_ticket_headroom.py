"""Cloud Paper must fund the full D1 ticket before the first reservation."""

import unittest
from dataclasses import replace
from unittest.mock import patch

import test_prepaid_live_coordinator_v0_1 as prepaid
from test_shared_paper_writer_restart import configured

from crypto_autopilot.paper.cloud_budget_ledger_v0_1 import D1UsagePolicy
from crypto_autopilot.paper.cloud_budget_v0_1 import BudgetBlocked
from crypto_autopilot.paper.prepaid_live_coordinator_v0_2 import run_prepaid_live_coordinator


class PaperD1HeadroomTests(unittest.TestCase):
    def setUp(self):
        for target in ("socket.getaddrinfo", "socket.socket.connect", "socket.socket.connect_ex"):
            self.enterContext(patch(target, side_effect=AssertionError("unexpected network access")))

    @staticmethod
    def dimensions():
        p = D1UsagePolicy()
        return (
            ("rows_read_day", "rows_read", p.rows_read_per_day, "ROWS_READ_DAILY_LIMIT"),
            ("rows_written_day", "rows_written", p.rows_written_per_day, "ROWS_WRITTEN_DAILY_LIMIT"),
            ("storage_bytes", "storage_bytes", p.storage_bytes_total, "STORAGE_HARD_STOP"),
        )

    def test_one_unit_short_refuses_before_d1_even_on_retry(self):
        for field, cost, limit, reason in self.dimensions():
            with self.subTest(field=field), configured(prepaid.SharedLiveCoordinatorTests()) as fixture:
                args = fixture.args()
                meter = args["query_meter"]
                before = meter.report()
                ticket = before["ticket_envelope_charged_in_full"]
                self.assertGreater(ticket["queries"], 1)
                args["d1_snapshot"] = replace(
                    args["d1_snapshot"], **{field: limit - ticket[cost], "pending_" + field: 1},
                )
                for _ in range(2):
                    with self.assertRaisesRegex(BudgetBlocked, "^BLOCKED_D1_" + reason + "$"):
                        run_prepaid_live_coordinator(**args)
                self.assertEqual(meter.report(), before)
                fixture.opener.open.assert_not_called()
                self.assertEqual(fixture.statements, [])
                self.assertEqual(fixture.f.sdk.calls, [])

    def test_exact_limit_preserves_existing_admission_and_transport_charges(self):
        with configured(prepaid.SharedLiveCoordinatorTests()) as fixture:
            args = fixture.args()
            meter = args["query_meter"]
            ticket = meter.report()["ticket_envelope_charged_in_full"]
            changes = {}
            for field, cost, limit, _ in self.dimensions():
                changes[field] = limit - ticket[cost] - 1
                changes["pending_" + field] = 1
            args["d1_snapshot"] = replace(args["d1_snapshot"], **changes)
            result = run_prepaid_live_coordinator(**args)
            self.assertEqual(result["status"], "COMMITTED")
            # Existing V0.5 admission and transport each debit once for one SQL send.
            self.assertEqual(meter.report()["query_attempts_charged"], 2)
            self.assertEqual(fixture.opener.open.call_count, 1)
            self.assertEqual(len(fixture.statements), 1)

    def test_invalid_ticket_stops_before_client_creation(self):
        with configured(prepaid.SharedLiveCoordinatorTests()) as fixture:
            args = fixture.args()
            meter = args["query_meter"]
            valid = meter.report()["ticket_envelope_charged_in_full"]
            for invalid in (None, {}, dict(valid, queries=True), dict(valid, rows_written=-1)):
                with self.subTest(ticket=invalid), patch.object(
                    meter, "report", return_value={"ticket_envelope_charged_in_full": invalid},
                ):
                    with self.assertRaisesRegex(BudgetBlocked, "COORDINATOR_D1_TICKET_INVALID"):
                        run_prepaid_live_coordinator(**args)
            fixture.opener.open.assert_not_called()
            self.assertEqual(fixture.f.sdk.calls, [])

    def test_check_is_read_only_and_includes_prior_reservations(self):
        with configured(prepaid.SharedLiveCoordinatorTests()) as fixture:
            guard = fixture.f.make_guard()
            p = guard.policy
            guard.snapshot = replace(guard.snapshot, rows_read_day=p.rows_read_per_day - 2 * p.rows_read_per_query)
            for invalid in (True, 0, -1, 1.5, "2"):
                with self.assertRaisesRegex(BudgetBlocked, "TICKET_SIZE_INVALID"):
                    guard.require_ticket_headroom(invalid)
            guard.require_ticket_headroom(2)
            guard.require_ticket_headroom(2)
            guard.reserve_query()
            with self.assertRaisesRegex(BudgetBlocked, "ROWS_READ_DAILY_LIMIT"):
                guard.require_ticket_headroom(2)
            guard.reserve_query()
            with self.assertRaisesRegex(BudgetBlocked, "ROWS_READ_DAILY_LIMIT"):
                guard.reserve_query()
