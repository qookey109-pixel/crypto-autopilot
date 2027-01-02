"""Static review checks only. This draft grants no external authority."""

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class CloudPaperAccountEvidenceIntakeDraftTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(
            (ROOT / "config/cloud_paper_account_evidence_intake_v0_6_draft.json").read_text()
        )

    def test_no_trigger_or_runtime_authority(self):
        self.assertEqual(self.plan["disposition"], "DESIGN_ONLY_NO_EXECUTION_AUTHORITY")
        self.assertEqual(self.plan["execution"]["external_requests"], 0)
        for key, flag in self.plan["execution"].items():
            if key != "external_requests":
                self.assertIs(flag, False, key)
        self.assertIs(self.plan["constraints"]["review_does_not_authorize_execution"], True)

    def test_fee_dimensions_remain_independent_from_runtime_admission(self):
        intake = {item["id"]: item for item in self.plan["evidence"]}
        self.assertEqual(set(intake), {"billing_fixed", "billing_metered", "shared_inventory", "persisted_gate"})
        self.assertIn("metered_usage_zero", intake["billing_fixed"]["not_evidence"])
        self.assertIn("measured_through_utc", intake["billing_metered"]["required"])
        self.assertIn("every_current_reader_and_writer", intake["shared_inventory"]["required"])
        self.assertIn("hosted_d1_measured_query_row_and_index_costs", intake["persisted_gate"]["required"])
        self.assertIn("budget_gate_own_operation_costs", self.plan["headroom"]["account_metrics"])
        self.assertEqual(self.plan["headroom"]["on_unknown_stale_untrusted_or_exceeded"],
                         "BLOCKED_BEFORE_NEW_EXTERNAL_OPERATIONS")

    def test_prior_scope_remains_consumed_and_pionex_is_the_only_market_source(self):
        self.assertEqual(
            self.plan["baseline"]["prior_diagnostic"],
            {"run_id": 41841230890, "disposition": "CONSUMED_REVIEW_REQUIRED_NO_RERUN"},
        )
        self.assertEqual(self.plan["constraints"]["primary_market_source"], "PIONEX_PUBLIC_ONLY")
        self.assertEqual(self.plan["constraints"]["monthly_budget_usd"], 0)
        self.assertIs(self.plan["constraints"]["paper_only"], True)
