"""Verify expiring usage evidence does not release a prepaid reservation."""

import os
import unittest
from dataclasses import replace
from unittest.mock import patch

import test_prepaid_live_coordinator_v0_1 as prepaid
from test_shared_paper_writer_restart import configured

from crypto_autopilot.paper.cloud_budget_v0_1 import BudgetBlocked, CloudBudgetPolicy
from crypto_autopilot.paper.cloud_r2_store_v0_1 import BudgetedR2Store
from crypto_autopilot.paper.prepaid_live_coordinator_v0_2 import (
    SharedWriterR2BudgetV06,
    run_prepaid_live_coordinator,
)
from crypto_autopilot.paper.shared_writer_budget_gate_v0_5 import RESERVE_SHARED_WRITER_SQL


class PaperPostAdmissionFreshnessTests(unittest.TestCase):
    def test_stale_after_claim_keeps_reservation_and_never_opens_data_clients(self):
        self._check_closed(lambda fixture: setattr(
            fixture.f, "now", fixture.f.now + CloudBudgetPolicy().max_evidence_age_ms + 1,
        ))

    def test_short_tick_deadline_expires_with_r2_evidence_still_fresh(self):
        self._check_closed(
            lambda fixture: setattr(fixture.f, "now", fixture.f.now + 59_001),
            newer_r2_evidence=True,
        )

    def test_database_binding_changes_after_claim(self):
        self._check_closed(
            lambda fixture: os.environ.__setitem__("CLOUDFLARE_D1_DATABASE_ID", "different-database"),
        )

    def _check_closed(self, change_runtime, *, newer_r2_evidence=False):
        module = "crypto_autopilot.paper.prepaid_live_coordinator_v0_2"
        with configured(prepaid.SharedLiveCoordinatorTests()) as fixture:
            args = fixture.args()
            if newer_r2_evidence:
                # The market tick preceded the official usage observation by one second.
                fixture.f.now += 1000
                args["r2_snapshot"] = replace(
                    args["r2_snapshot"], observed_at_ms=fixture.f.now,
                    measured_through_ms=fixture.f.now,
                )
            original_admit = SharedWriterR2BudgetV06.admit

            def expire_after_admission(**kwargs):
                admitted = original_admit(**kwargs)
                change_runtime(fixture)
                if newer_r2_evidence:
                    kwargs["guard"].require_full_run_headroom()
                return admitted

            with (
                patch("socket.getaddrinfo", side_effect=AssertionError("unexpected network access")),
                patch("socket.socket.connect", side_effect=AssertionError("unexpected network access")),
                patch("socket.socket.connect_ex", side_effect=AssertionError("unexpected network access")),
                patch.object(SharedWriterR2BudgetV06, "admit", side_effect=expire_after_admission),
                patch.object(BudgetedR2Store, "from_credentials") as r2,
                patch(module + ".CloudPaperPionexPublicClient") as provider,
            ):
                result = run_prepaid_live_coordinator(**args)
                self.assertEqual(result["status"], "REVIEW_REQUIRED")
                self.assertEqual(result["stage"], "CHECK_ENVELOPE_AFTER_ADMISSION")
                self.assertTrue(result["central_reservation_retained"])
                self.assertFalse(result["automatic_retry_allowed"])
                self.assertEqual(result["provider_requests_attempted"], 0)
                with self.assertRaises(BudgetBlocked):
                    run_prepaid_live_coordinator(**args)
                r2.assert_not_called()
                provider.assert_not_called()
            self.assertEqual(fixture.statements, [RESERVE_SHARED_WRITER_SQL])
            self.assertEqual(fixture.f.sdk.calls, [])
            rows = fixture.db.execute(
                "SELECT COUNT(*) FROM cloudflare_shared_writer_reservations_v0_3"
            ).fetchone()
            self.assertEqual(rows, (1,))
