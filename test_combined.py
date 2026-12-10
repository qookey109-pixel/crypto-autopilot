from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from subprocess import run
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

from candidate_composition import enter
from paper_d1_evidence_store import SCHEMA, INSERT, StoreBlocked, decode_wire

class Combined(unittest.TestCase):
    def setUp(self):
        self.scope=ExitStack()
        self.addCleanup(self.scope.close)
        directory=Path(self.scope.enter_context(TemporaryDirectory()))
        self.control=directory/"reservations.sqlite"
        self.data=directory/"paper.sqlite"
        with self.open(self.data) as db:
            db.execute(SCHEMA)
        for target in ("socket.getaddrinfo","socket.socket.connect","socket.socket.connect_ex"):
            self.scope.enter_context(patch(target,side_effect=AssertionError("unexpected provider/network transport")))
        self.now=datetime(2026,12,10,7,tzinfo=timezone.utc)

    def open(self,path):
        from contextlib import contextmanager
        @contextmanager
        def session():
            db=sqlite3.connect(path,timeout=7)
            db.row_factory=sqlite3.Row
            try:
                with db:
                    yield db
            finally:
                db.close()
        return session()

    def trial(self,slot,tick,*,mode="ok",rendezvous=None,enabled=True):
        events={"control":0,"data_factory":0,"d1":0,"writes":0,"market_factory":0}
        def allocate():
            if rendezvous:
                rendezvous.wait(timeout=10)
            r=run(["node","--disable-warning=ExperimentalWarning","broker_fixture.mjs",
                str(self.control),slot,str(tick),mode],check=True,capture_output=True,text=True,timeout=14)
            receipt=json.loads(r.stdout)
            events["control"]+=receipt["control"]
            return receipt
        def query(stmt,args):
            events["d1"]+=1
            with self.open(self.data) as db:
                rows=[dict(row) for row in db.execute(stmt,args).fetchall()]
                written=bool(rows) and stmt==INSERT
            if written:
                events["writes"]+=1
            if mode=="ack_lost" and written:
                return decode_wire(stmt,args,b'{"success":false}')
            wire={"success":True,"result":[{"success":True,"results":rows,"meta":{
                "rows_read":1,"rows_written":2 if written else 0,"size_after":20480}}]}
            return decode_wire(stmt,args,json.dumps(wire).encode())
        def d1_factory():
            events["data_factory"]+=1
            return query
        def market_factory():
            events["market_factory"]+=1
            raise AssertionError("empty registry must not construct market transport")
        def clock():
            return self.now+timedelta(seconds=5 if mode=="expired" and events["control"] else 0)
        try:
            result=enter(slot=slot,tick=tick,state_now=clock,permit_time=self.now,allocate=allocate,
                d1_factory=d1_factory,market_factory=market_factory,enabled=enabled)
            return result["state"],events,result
        except StoreBlocked as e:
            return str(e),events,None

    def counts(self):
        with self.open(self.data) as db:
            return {row[0]:row[1] for row in db.execute("SELECT kind,count(*) FROM paper_objects_v1 GROUP BY kind")}
    def claims(self):
        with self.open(self.control) as db:
            return [tuple(r) for r in db.execute("SELECT slot,d1queries,provider FROM envelope_claim ORDER BY slot")]
    def no_data(self,events,control):
        self.assertEqual(events,{"control":control,"data_factory":0,"d1":0,"writes":0,"market_factory":0})

    def test_distinct_valid_slots_race_through_real_coordinator(self):
        barrier=Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as jobs:
            a=jobs.submit(self.trial,"slot-a",5000,rendezvous=barrier)
            b=jobs.submit(self.trial,"slot-b",6000,rendezvous=barrier)
            outcomes=[a.result(timeout=25),b.result(timeout=25)]
        self.assertEqual(sorted(x[0] for x in outcomes),["BUDGET_BLOCKED","LIVE_PAPER_RUN_STEP_COMMITTED"])
        winner=next(i for i,x in enumerate(outcomes) if x[2] is not None)
        state, events, result=outcomes[winner]
        self.assertEqual(result["provider_requests_performed"],0)
        self.assertEqual(events["control"],1)
        self.assertEqual(events["data_factory"],1)
        self.assertLessEqual(events["d1"],18)
        self.assertGreater(events["writes"],0)
        self.no_data(outcomes[1-winner][1],1)
        self.assertEqual(self.claims(),[("slot-a" if winner==0 else "slot-b",18,2)])
        self.assertEqual(self.counts()["live-run-step"],1)

    def test_bad_freshness_and_disabled_default_open_nothing(self):
        status,events,_=self.trial("slot-a",5000,mode="stale")
        self.assertEqual(status,"EVIDENCE_DENIED")
        self.no_data(events,0)
        status,events,_=self.trial("slot-b",6000,enabled=False)
        self.assertEqual(status,"candidate disabled")
        self.no_data(events,0)
        self.assertFalse(self.control.exists())
        self.assertEqual(self.counts(),{})

    def test_time_expiry_after_debit_denies_factories_and_preserves_debit(self):
        status,events,_=self.trial("slot-a",5000,mode="expired")
        self.assertIn("expired",status)
        self.no_data(events,1)
        self.assertEqual(self.claims(),[("slot-a",18,2)])
        status,events,_=self.trial("slot-b",6000)
        self.assertEqual(status,"BUDGET_BLOCKED")
        self.no_data(events,1)
        self.assertEqual(self.counts(),{})

    def test_lost_d1_receipt_stops_after_one_commit_without_reissuing_budget(self):
        status,events,_=self.trial("slot-a",5000,mode="ack_lost")
        self.assertEqual(status,"unverified D1 wire response")
        self.assertEqual(events,{"control":1,"data_factory":1,"d1":1,"writes":1,"market_factory":0})
        before=self.counts()
        for slot,tick,expected in (("slot-a",5000,"DUPLICATE"),("slot-b",6000,"BUDGET_BLOCKED")):
            status,events,_=self.trial(slot,tick)
            self.assertEqual(status,expected)
            self.no_data(events,1)
        self.assertEqual(self.counts(),before)
        self.assertEqual(self.claims(),[("slot-a",18,2)])
