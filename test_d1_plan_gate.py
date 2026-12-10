from datetime import datetime,timedelta,timezone
from dataclasses import replace
import unittest
from d1_plan_gate import Target,evaluate
class Cases(unittest.TestCase):
    def setUp(self):
        self.x=Target("fixture","db","1","a",1)
        self.n=datetime(2026,12,10,12,tzinfo=timezone.utc)
        self.p=dict(target=self.x,fixture=True,authoritative=True,pages_complete=True,product_mapping_reviewed=True,
            product="WORKERS_D1",entitlements=["WORKERS_FREE"],change_pending=False,daily_hard_caps=True)
        self.b=dict(target=self.x,current_day_verified=True,reserved_atomically=True,cost_scope="D1_ONLY",
            activation_allowed=False,r2=False,workers_invocation=False,public_storage=False,
            rows_read=[2,30,20,1000],rows_written_with_indexes=[5,30,20,1000],
            stored_bytes=[20000,500,200,1000000],query_attempts=[0,4,12,30])
    def run_gate(self,**k):
        d=dict(target=self.x,observed=self.n,plan=self.p,budget=self.b,scope="DISABLED_DESIGN_FIXTURE",now=self.n)
        return evaluate(**(d|k))
    def test_positive_only_fixture(self):
        self.assertEqual(self.run_gate(),"FIXTURE_ONLY_D1_GATE_PASS")
        self.assertEqual(self.run_gate(scope="PRODUCTION"),"FORMAL_AUTHORITY_REQUIRED")
    def test_rate_plan_named_free_but_wrong_product(self):
        self.assertEqual(self.run_gate(plan=self.p|dict(product="R2")),"PLAN_UNVERIFIED")
    def test_zero_missing_purchase_and_conflicting_plans(self):
        for values in ([],["WORKERS_FREE","WORKERS_PAID"],["WORKERS_PAID"]):
            self.assertEqual(self.run_gate(plan=self.p|dict(entitlements=values)),"PLAN_UNVERIFIED")
    def test_ambiguous_upgrade_or_partial_response(self):
        for v in (dict(pages_complete=False),dict(change_pending=None),dict(product_mapping_reviewed=False)):
            self.assertEqual(self.run_gate(plan=self.p|v),"PLAN_UNVERIFIED")
    def test_wrong_db_or_attempt(self):
        self.assertEqual(self.run_gate(plan=self.p|dict(target=replace(self.x,database="same-name"))),"PLAN_UNVERIFIED")
        self.assertEqual(self.run_gate(target=replace(self.x,attempt=2)),"TARGET_UNVERIFIED")
    def test_stale_future_and_rollover(self):
        self.assertEqual(self.run_gate(observed=self.n-timedelta(seconds=46)),"CLOCK_UNVERIFIED")
        self.assertEqual(self.run_gate(observed=self.n+timedelta(seconds=1)),"CLOCK_UNVERIFIED")
        m=self.n.replace(hour=0)
        self.assertEqual(self.run_gate(now=m,observed=m-timedelta(seconds=1)),"CLOCK_UNVERIFIED")
    def test_unknown_or_extra_service_not_allowed(self):
        for v in (dict(current_day_verified=False),dict(reserved_atomically=False),dict(r2=True),
                  dict(workers_invocation=True),dict(public_storage=True)):
            self.assertEqual(self.run_gate(budget=self.b|v),"BUDGET_BLOCKED")
    def test_pending_and_index_rows_are_counted(self):
        self.assertEqual(self.run_gate(budget=self.b|dict(rows_written_with_indexes=[990,4,7,1000])),"BUDGET_BLOCKED")
    def test_unsigned_or_missing_observation(self):
        self.assertEqual(self.run_gate(plan=self.p|dict(authoritative=False)),"PLAN_UNVERIFIED")
        self.assertEqual(self.run_gate(budget=self.b|dict(stored_bytes=[0,None,200,1000])),"BUDGET_BLOCKED")
