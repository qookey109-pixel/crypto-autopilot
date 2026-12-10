from datetime import datetime, timedelta, timezone
from dataclasses import replace
import unittest
from quota_source import observation, Proof, PRODUCTS
N=datetime(2026,12,10,9,30,tzinfo=timezone.utc)
W=frozenset(("registered-test-writer",))
P=Proof("test-account",PRODUCTS,N-timedelta(minutes=1),W,True,True)
class QuotaSourceTest(unittest.TestCase):
    def probe(self, response, proof=None, expected="BLOCKED_NO_COMPLETENESS_TIMESTAMP"):
        admitted=[]
        decision=observation(response,proof,when=N,account="test-account",writers=W)
        if decision=="READY_FOR_SEPARATE_BUDGET_CHECK":
            admitted.append("synthetic budget check only")
        self.assertEqual(decision,expected)
        self.assertEqual(admitted,["synthetic budget check only"] if expected.startswith("READY") else [])
    def test_billing_window_is_not_completeness(self):
        self.probe({"success":True,"result":[{"ChargePeriodEnd":N.isoformat(),"BilledCost":0}]})
    def test_request_received_at_is_not_completeness(self):
        self.probe({"success":True,"received_at":N.isoformat(),"result":[{"datetimeMinute":N.isoformat()}]})
    def test_zero_counters_are_not_completeness(self):
        self.probe({"success":True,"result":[{"rowsRead":0,"rowsWritten":0,"amountUsd":0}]})
    def test_empty_success_is_not_zero_usage(self):
        self.probe({"success":True,"result":[]})
    def test_provider_error_stops(self):
        self.probe({"success":False},P,"BLOCKED_SOURCE_ERROR")
    def test_missing_product_stops(self):
        self.probe({"success":True},replace(P,products=frozenset(("D1","Workers"))),"BLOCKED_COVERAGE")
    def test_unknown_writer_stops(self):
        self.probe({"success":True},replace(P,covered_writers=frozenset()),"BLOCKED_COVERAGE")
    def test_future_or_stale_through_stops(self):
        for at in (N+timedelta(seconds=1),N-timedelta(minutes=6)):
            self.probe({"success":True},replace(P,measured_through=at),"BLOCKED_STALE")
    def test_pending_or_total_missing_stops(self):
        self.probe({"success":True},replace(P,pending_complete=False),"BLOCKED_UNVERIFIED_COST")
        self.probe({"success":True},replace(P,gross_usage_usd_zero=None),"BLOCKED_UNVERIFIED_COST")
    def test_independent_proof_only_moves_to_budget(self):
        self.probe({"success":True},P,"READY_FOR_SEPARATE_BUDGET_CHECK")
