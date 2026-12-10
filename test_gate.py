from dataclasses import replace
from datetime import datetime, timezone, timedelta
import sqlite3
import tempfile
import unittest
from gate import DayGrant, WRITER, initialize, run

NOW=datetime(2026,12,10,9,40,tzinfo=timezone.utc)
P=DayGrant("fake-account",NOW.date().isoformat(),NOW+timedelta(minutes=3),True,True,True,True,True,(2,5,20480))
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.p=self.tmp.name+"/budget.sqlite"
        self.db=sqlite3.connect(self.p)
        initialize(self.db)
        self.seen=0
    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()
    def mark(self):
        self.seen+=1
    def tick(self,p=P,t=NOW,writer=WRITER,slot="A",need=(12,15,900),cb=None):
        return run(self.db,p,t,account="fake-account",writer=writer,slot=slot,need=need,make_clients=cb or self.mark)
    def test_owner_attestation_alone_is_not_authority(self):
        self.assertEqual(self.tick(replace(P,sole_writer_enforced=False)),"HOLD_UNKNOWN")
        self.assertEqual(self.seen,0)
    def test_unbounded_readers_stop_even_with_sole_writer(self):
        self.assertEqual(self.tick(replace(P,reads_bounded=False)),"HOLD_UNKNOWN")
        self.assertEqual(self.seen,0)
    def test_unknown_cost_stops(self):
        self.assertEqual(self.tick(replace(P,charges_verified=False)),"HOLD_UNKNOWN")
        self.assertEqual(self.seen,0)
    def test_other_writer_stops(self):
        self.assertEqual(self.tick(writer="unregistered"),"HOLD_UNKNOWN")
        self.assertEqual(self.seen,0)
    def test_other_target_stops(self):
        self.assertEqual(self.tick(replace(P,account="other")),"HOLD_UNKNOWN")
        self.assertEqual(self.seen,0)
    def test_day_rollover_does_not_grant_fresh_budget(self):
        self.assertEqual(self.tick(t=NOW+timedelta(days=1)),"HOLD_UNKNOWN")
        self.assertEqual(self.seen,0)
    def test_reservation_precedes_client_and_survives_restart(self):
        def cb():
            other=sqlite3.connect(self.p)
            self.assertEqual(other.execute("SELECT reads,writes,bytes FROM debit").fetchone(),(12,15,900))
            other.close()
            self.mark()
        self.assertEqual(self.tick(cb=cb),"SYNTHETIC_ACCEPTED")
        self.db.close()
        self.db=sqlite3.connect(self.p)
        self.assertEqual(self.tick(),"HOLD_REPLAY")
        self.assertEqual(self.seen,1)
    def test_uncertain_manually_needs_reconciliation(self):
        def lost(): raise TimeoutError()
        self.assertEqual(self.tick(cb=lost),"HOLD_UNCERTAIN")
        self.assertEqual(self.tick(),"HOLD_REPLAY")
        self.assertEqual(self.db.execute("SELECT sum(writes) FROM debit").fetchone()[0],15)
        self.assertEqual(self.seen,0)
    def test_high_baseline_and_other_slot_reservation_count(self):
        p=replace(P,starting_upper_bounds=(2,74967,20480))
        self.assertEqual(self.tick(p),"SYNTHETIC_ACCEPTED")
        self.assertEqual(self.tick(p,slot="B",need=(12,18,900)),"HOLD_BUDGET")
        self.assertEqual(self.seen,1)
