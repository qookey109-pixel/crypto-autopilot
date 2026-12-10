from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock
from unittest import TestCase, main
from unittest.mock import Mock
import sqlite3

import test_live_paper_v0_1 as fixture
from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state
from crypto_autopilot.paper.run_claim_v0_1 import LivePaperRunClaimConflictError
from paper_d1_evidence_store import SCHEMA, QueryReceipt, StoreBlocked
from paper_d1_guarded_entry import Verification, run_candidate

class ClaimIntegration(TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"fixture.sqlite"
        db=self.connection()
        db.execute(SCHEMA)
        db.close()
        self.now=datetime(2026,12,10,4,tzinfo=timezone.utc)
        self.identity=("paper-account","paper-db","protected-slot")
        self.proof=Verification(*self.identity,self.now,self.now+timedelta(seconds=20),True,True,30,4,5000)
        self.symbol="BTC_USDT_PERP"
        self.candidate={"candidate":fixture.candidate(symbol=self.symbol,family="TREND_FOLLOWING",
            equity_usd=10000.0,as_of_ms=4000),"target_price":105.0}
        self.market_started=Event()
        self.release=Event()
        self.hits=[]
        self.lock=Lock()

    def connection(self):
        c=sqlite3.connect(self.path,timeout=5)
        c.row_factory=sqlite3.Row
        return c

    def market(self,user):
        def send(path,params):
            with self.lock:
                self.hits.append((user,path))
            if path.endswith("/depth"):
                if user=="first":
                    self.market_started.set()
                    if not self.release.wait(8):
                        raise AssertionError("race fixture did not progress")
                return {"result":True,"data":{"bids":[[100.,1000.]],"asks":[[101.,1000.]],"updateTime":5000}}
            return {"result":True,"data":{"trades":[]}}
        return send

    def invoke(self,user,tick=5000):
        db=self.connection()
        def query(sql,args):
            with db:
                cur=db.execute(sql,args)
                return QueryReceipt(max(0,cur.rowcount),tuple(dict(x) for x in cur.fetchall()))
        try:
            return run_candidate(identity=self.identity,namespace="test-paper",clock=lambda:self.now,
                recheck=lambda:self.proof,d1_factory=lambda:query,market_factory=lambda:self.market(user),
                run_name="simulated-slot",tick_time_ms=tick,candidate_specs=(self.candidate,),
                initial_state=initialize_cloud_paper_state(),enabled=True)
        finally:
            db.close()

    def test_atomic_claim_stops_duplicate_market_and_preserves_completed_replay(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(self.invoke,"first")
            try:
                self.assertTrue(self.market_started.wait(5))
                second=pool.submit(self.invoke,"second")
                with self.assertRaisesRegex(LivePaperRunClaimConflictError,"already claimed"):
                    second.result(timeout=6)
            finally:
                self.release.set()
            complete=first.result(timeout=6)
        self.assertEqual(complete["state"],"LIVE_PAPER_RUN_STEP_COMMITTED")
        replay=self.invoke("replay")
        self.assertEqual(replay["state"],"COMMITTED_STEP_REPLAYED")
        self.assertEqual(replay["provider_requests_performed"],0)
        self.assertEqual(replay["persistent_objects_created"],0)
        self.assertEqual(self.hits,[("first","/api/v1/market/depth"),("first","/api/v1/market/trades")])
        db=self.connection()
        try:
            self.assertEqual(db.execute("SELECT count(*) FROM paper_objects_v1 WHERE kind='live-run-claim'").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT count(*) FROM paper_objects_v1 WHERE kind='live-run-result'").fetchone()[0],1)
        finally:
            db.close()

    def test_wrong_tick_never_constructs_protected_clients(self):
        ledger,market=Mock(),Mock()
        with self.assertRaisesRegex(StoreBlocked,"unapproved tick"):
            run_candidate(identity=self.identity,namespace="test-paper",clock=lambda:self.now,
                recheck=lambda:self.proof,d1_factory=ledger,market_factory=market,run_name="simulated-slot",
                tick_time_ms=5001,candidate_specs=(),initial_state=initialize_cloud_paper_state(),enabled=True)
        ledger.assert_not_called()
        market.assert_not_called()

    def test_partial_reservation_stops_before_first_client(self):
        ledger, market = Mock(side_effect=StoreBlocked("unexpected fake transport")), Mock()
        for capacity in (1, 17):
            proof=replace(self.proof,reserved_d1=capacity)
            with self.subTest(capacity=capacity):
                with self.assertRaises(StoreBlocked):
                    run_candidate(identity=self.identity,namespace="test-paper",clock=lambda:self.now,
                        recheck=lambda:proof,d1_factory=ledger,market_factory=market,
                        run_name="simulated-slot",tick_time_ms=5000,candidate_specs=(),
                        initial_state=initialize_cloud_paper_state(),enabled=True)
                ledger.assert_not_called()
                market.assert_not_called()

    def test_fully_reserved_empty_slot_can_commit_continue_and_replay(self):
        db=self.connection()
        self.addCleanup(db.close)
        counts=[]
        def query(sql,args):
            counts.append(sql.partition(" ")[0])
            with db:
                cur=db.execute(sql,args)
                return QueryReceipt(max(0,cur.rowcount),tuple(dict(x) for x in cur.fetchall()))
        market=Mock()
        def invoke(tick,previous=None):
            proof=replace(self.proof,reserved_d1=18,reserved_market=0,tick_time_ms=tick)
            return run_candidate(identity=self.identity,namespace="test-paper",clock=lambda:self.now,
                recheck=lambda:proof,d1_factory=lambda:query,market_factory=market,
                run_name="simulated-slot",tick_time_ms=tick,candidate_specs=(),previous_step=previous,
                initial_state=initialize_cloud_paper_state() if previous is None else None,enabled=True)
        first=invoke(5000)
        start=len(counts)
        next_step=invoke(6000,first["run_step"])
        middle=len(counts)
        replay=invoke(6000,first["run_step"])
        self.assertEqual(first["state"],"LIVE_PAPER_RUN_STEP_COMMITTED")
        self.assertEqual(next_step["sequence"],2)
        self.assertEqual(replay["state"],"COMMITTED_STEP_REPLAYED")
        self.assertEqual(replay["persistent_objects_created"],0)
        self.assertTrue(all(0<n<=18 for n in (start,middle-start,len(counts)-middle)))
        market.assert_not_called()
        print(f"fake SQL calls first={start} continuation={middle-start} replay={len(counts)-middle}")

if __name__=="__main__":
    main(verbosity=2)