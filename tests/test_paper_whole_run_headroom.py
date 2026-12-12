"""Verify whole-run budget checks before any external transport."""

import unittest
from dataclasses import replace
from unittest.mock import patch

import test_prepaid_live_coordinator_v0_1 as prepaid
from test_shared_paper_writer_restart import configured

from crypto_autopilot.paper.cloud_budget_v0_1 import (
    BudgetBlocked,
    CloudBudgetGuard,
    CloudBudgetPolicy,
)
from crypto_autopilot.paper.cloud_r2_store_v0_1 import BudgetedR2Store
from crypto_autopilot.paper.prepaid_live_coordinator_v0_2 import run_prepaid_live_coordinator


class PaperWholeRunHeadroomTests(unittest.TestCase):
    def setUp(self):
        for target in ("socket.getaddrinfo", "socket.socket.connect", "socket.socket.connect_ex"):
            self.enterContext(patch(target, side_effect=AssertionError("unexpected network access")))

    def dimensions(self):
        p = CloudBudgetPolicy()
        return (
            ("provider_requests_day", "pending_provider_requests_day", p.provider_per_day,
             p.provider_per_run, "PROVIDER_DAILY"),
            ("class_a_day", "pending_class_a_day", p.r2_class_a_per_day,
             p.r2_class_a_per_run, "CLASS_A_DAILY"),
            ("class_b_day", "pending_class_b_day", p.r2_class_b_per_day,
             p.r2_class_b_per_run, "CLASS_B_DAILY"),
            ("class_a_month", "pending_class_a_month",
             min(p.project_class_a_per_month, p.free_class_a_per_month),
             p.r2_class_a_per_run, "CLASS_A_MONTHLY"),
            ("class_b_month", "pending_class_b_month",
             min(p.project_class_b_per_month, p.free_class_b_per_month),
             p.r2_class_b_per_run, "CLASS_B_MONTHLY"),
            ("class_a_31_days", "pending_class_a_31_days", p.r2_class_a_per_31_days,
             p.r2_class_a_per_run, "CLASS_A_31_DAY"),
            ("class_b_31_days", "pending_class_b_31_days", p.r2_class_b_per_31_days,
             p.r2_class_b_per_run, "CLASS_B_31_DAY"),
            ("new_bytes_day", "pending_new_bytes_day", p.r2_new_bytes_per_day,
             p.r2_new_bytes_per_run, "DAILY_BYTES"),
        )

    def test_partial_headroom_never_opens_transports_or_retries(self):
        module = "crypto_autopilot.paper.prepaid_live_coordinator_v0_2"
        for observed, pending, ceiling, reservation, reason in self.dimensions():
            with self.subTest(reason=reason), configured(prepaid.SharedLiveCoordinatorTests()) as fixture:
                args = fixture.args()
                # Each individual operation could fit. Counting pending use
                # makes this complete maximum reservation one unit too large.
                args["r2_snapshot"] = replace(
                    args["r2_snapshot"], **{observed: ceiling - reservation, pending: 1},
                )
                with (
                    patch.object(BudgetedR2Store, "from_credentials") as r2,
                    patch(module + ".CloudPaperPionexPublicClient") as pionex,
                ):
                    for _ in range(2):
                        with self.assertRaisesRegex(BudgetBlocked, f"^BLOCKED_BUDGET_ENVELOPE_{reason}$"):
                            run_prepaid_live_coordinator(**args)
                    r2.assert_not_called()
                    pionex.assert_not_called()
                fixture.opener.open.assert_not_called()
                self.assertEqual(fixture.statements, [])
                self.assertEqual(fixture.f.sdk.calls, [])
                self.assertEqual(fixture.f.meter.report()["query_attempts_charged"], 0)

    def test_exact_request_boundaries_allow_preflight_without_debit(self):
        with configured(prepaid.SharedLiveCoordinatorTests()) as fixture:
            args = fixture.args()
            exact = {observed: ceiling - reservation for observed, _, ceiling, reservation, _ in self.dimensions()}
            snapshot = replace(args["r2_snapshot"], **exact)
            guard = CloudBudgetGuard(snapshot=snapshot, clock_ms=lambda: fixture.f.now)
            before = guard.attempted_usage()
            guard.require_full_run_headroom()
            guard.require_full_run_headroom()
            self.assertEqual(guard.attempted_usage(), before)
            guard.reserve_provider_request()
            self.assertEqual(guard.attempted_usage().provider_requests, 1)
            with self.assertRaisesRegex(BudgetBlocked, "^BLOCKED_BUDGET_ENVELOPE_ALREADY_IN_USE$"):
                guard.require_full_run_headroom()
