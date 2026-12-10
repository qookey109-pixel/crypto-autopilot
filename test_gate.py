from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest
from gate import Target, Review, Usage, Blocked, footprint, gate

now=datetime(2026,12,10,9,0,tzinfo=timezone.utc)
new=Target("a"*32,"a"*8+"-aaaa-aaaa-aaaa-"+"a"*12)
old_acct=Target("b"*32,new.database)
old_db=Target(new.account,"b"*8+"-bbbb-bbbb-bbbb-"+"b"*12)
ref="refs/heads/isolated-test"
approved=Review(footprint(new),ref,1,now.date(),now+timedelta(minutes=2),"SYNTHETIC_STAGING_ONLY")
known=Usage(footprint(new),now-timedelta(minutes=1),now,1,1,12288)

class GateTests(unittest.TestCase):
    def setUp(self):
        self.sent=[]
    def probe(self,target=new,review=approved,usage=known,when=now,attempt=1,pending=(0,0,0),proposed=(6,10,49152)):
        if gate(target,review,usage,ref=ref,attempt=attempt,now=when,pending=pending,proposed=proposed):
            self.sent.append("synthetic-only")
    def denies(self,**kw):
        with self.assertRaises(Blocked): self.probe(**kw)
        self.assertEqual(self.sent,[])
    def test_matches_exact_target(self):
        self.probe()
        self.assertEqual(self.sent,["synthetic-only"])
    def test_other_account_even_if_database_name_matches(self):
        self.denies(target=old_acct)
    def test_old_database_same_account(self):
        self.denies(target=old_db)
    def test_remapping_both_settings_and_usage_cannot_replace_review(self):
        self.denies(target=old_acct,usage=replace(known,fingerprint=footprint(old_acct)))
    def test_missing_usage(self):
        self.denies(usage=None)
    def test_fresh_observation_does_not_make_source_fresh(self):
        self.denies(usage=replace(known,through=now-timedelta(minutes=6)))
    def test_future_measurement(self):
        self.denies(usage=replace(known,through=now+timedelta(seconds=1)))
    def test_utc_rollover(self):
        when=datetime(2026,12,11,0,1,tzinfo=timezone.utc)
        self.denies(review=replace(approved,expires=when+timedelta(minutes=1)),usage=replace(known,through=when-timedelta(minutes=2),observed=when),when=when)
    def test_wrong_attempt_or_scope(self):
        self.denies(attempt=2)
        self.denies(review=replace(approved,scope="PRODUCTION"))
    def test_pending_included_and_exact_ceiling_stops(self):
        self.denies(usage=replace(known,writes=74988),pending=(0,2,0))
    def test_unknown_limits_or_expired_review(self):
        self.denies(pending=None)
        self.denies(review=replace(approved,expires=now))

if __name__=="__main__":
    unittest.main()
