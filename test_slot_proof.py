import unittest
from dataclasses import replace
from slot_proof import Slot,check

class Contract(unittest.TestCase):
    def setUp(self):
        self.s=Slot("a"*40,"42",1,"first",1,"BTC_USDT_PERP",150000,None)
        self.m=dict(slot=self.s,authority="SYNTHETIC_FIXTURE_ONLY",provider_shape="PIONEX_PUBLIC",status="VERIFIED",
                    depth_reads=1,trades_reads=1,retry=False,depth_ms=149000,trade_ms=148000)
        self.r=dict(checkout=self.s.checkout,status="VERIFIED",strategies=[])
        self.a=dict(prior_step=None,run_lineage="b"*64,initial_equity_usd=10000,open_positions=0)
    def go(self, **overrides):
        args=dict(g=self.s,market=self.m,registry=self.r,account=self.a,
                  verified_checkpoint=True,admission=True,now_ms=150500)
        return check(**(args|overrides))
    def test_empty_registry_with_fresh_market_and_account(self):
        self.assertEqual(self.go(),"FIXTURE_ACCEPTS_NO_TRADE_CLASSIFICATION")
    def test_disabled_budget(self):
        self.assertEqual(self.go(admission=None),"BUDGET_BLOCKED")
    def test_empty_registry_not_a_market_receipt(self):
        self.assertEqual(self.go(market=None),"NO_DATA")
    def test_nonread_and_old_or_future_quote_are_not_no_trade(self):
        for patch in ({"trade_ms":80000},{"trade_ms":150001},{"depth_reads":0},{"retry":True},{"trades_reads":True}):
            with self.subTest(patch=patch):
                self.assertEqual(self.go(market=self.m|patch),"NO_DATA")
    def test_wrong_slot_attempt_or_checkout(self):
        for slot in ("second","invalid"):
            self.assertEqual(self.go(market=self.m|{"slot":replace(self.s,slot=slot)}),"NO_DATA")
        self.assertEqual(self.go(g=replace(self.s,attempt=2)),"SLOT_UNVERIFIED")
        self.assertEqual(self.go(registry=self.r|{"checkout":"b"*40}),"STRATEGY_STATUS_UNKNOWN")
    def test_unknown_registry_is_not_empty(self):
        self.assertEqual(self.go(registry={"checkout":self.s.checkout,"strategies":[]}),"STRATEGY_STATUS_UNKNOWN")
    def test_existing_strategy_or_position_is_not_this_narrow_pilot(self):
        self.assertEqual(self.go(registry=self.r|{"strategies":["not-part-of-pilot"]}),"OUTSIDE_EMPTY_REGISTRY_PILOT")
        self.assertEqual(self.go(account=self.a|{"open_positions":1}),"CHECKPOINT_UNVERIFIED")
    def test_restart_needs_verified_predecessor(self):
        s=replace(self.s,slot="second",sequence=2,prior_step="1"*64)
        m=self.m|{"slot":s}
        self.assertEqual(self.go(g=s,market=m),"CHECKPOINT_UNVERIFIED")
        a=self.a|{"prior_step":s.prior_step}
        self.assertEqual(self.go(g=s,market=m,account=a,verified_checkpoint=False),"CHECKPOINT_UNVERIFIED")
        self.assertEqual(self.go(g=s,market=m,account=a),"FIXTURE_ACCEPTS_NO_TRADE_CLASSIFICATION")
    def test_never_pass_live_payload(self):
        self.assertEqual(self.go(market=self.m|{"authority":"LIVE"}),"NO_DATA")
if __name__=="__main__":
    unittest.main(verbosity=2)
