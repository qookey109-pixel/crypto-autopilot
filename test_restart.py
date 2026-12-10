import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

class Restart(unittest.TestCase):
    def setUp(self):
        self.directory=TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
    def job(self, slot, tick, sequence, mode="ok"):
        r=subprocess.run([sys.executable,"restart_fixture.py",self.directory.name,slot,str(tick),
                          str(sequence),mode],check=False,capture_output=True,text=True,timeout=25)
        self.assertEqual(r.returncode,0,r.stderr)
        return json.loads(r.stdout)
    def counts(self):
        with sqlite3.connect(Path(self.directory.name)/"paper.sqlite") as db:
            return dict(db.execute("select kind, count(*) from paper_objects_v1 group by kind"))
    def assert_denied(self,outcome,status):
        self.assertEqual(outcome["status"],status)
        self.assertEqual(outcome["events"],{"d1":0,"writes":0,"market":0})
    def snapshot(self, data):
        with sqlite3.connect(Path(self.directory.name)/"paper.sqlite") as db:
            (body,)=db.execute("select body from paper_objects_v1 where kind='live-state' and object_id=?",
                              (data["state_id"],)).fetchone()
        return json.loads(body)["checkpoint_report"]
    def test_restart_settles_one_position_in_same_account(self):
        first=self.job("start",5000,0)
        self.assertEqual(first["status"],"LIVE_PAPER_RUN_STEP_COMMITTED")
        self.assertEqual(self.snapshot(first)["account_snapshot"]["open_position_count"],1)
        self.assertEqual(first["events"]["market"],2)
        second=self.job("next",6000,1)
        self.assertEqual(second["status"],"LIVE_PAPER_RUN_STEP_COMMITTED")
        self.assertEqual(second["run_id"],first["run_id"])
        self.assertEqual(second["sequence"],2)
        self.assertEqual(second["previous_step_id"],first["step_id"])
        self.assertEqual(second["events"]["market"],2)
        report=self.snapshot(second)
        self.assertEqual(report["next_account_input"]["initial_equity_usd"],10000.)
        self.assertEqual(len(report["next_account_input"]["records"]),1)
        self.assertEqual(report["account_snapshot"]["open_position_count"],0)
        self.assertEqual(report["account_snapshot"]["closed_position_count"],1)
        before=self.counts()
        self.assertEqual(before["live-run"],1)
        self.assertEqual(before["live-run-result"],2)
        self.assert_denied(self.job("next",6000,1),"DUPLICATE_SLOT")
        self.assert_denied(self.job("old-head",7000,1),"CURSOR_MISMATCH")
        self.assertEqual(self.counts(),before)
    def test_lost_final_ack_does_not_restart_or_advance_the_account(self):
        first=self.job("start",5000,0)
        self.assertEqual(first["status"],"LIVE_PAPER_RUN_STEP_COMMITTED")
        lost=self.job("closing",6000,1,"lose_final_ack")
        self.assertEqual(lost["status"],"unverified D1 wire response")
        self.assertEqual(lost["events"]["market"],2)
        before=self.counts()
        self.assertEqual(before["live-run-result"],2)
        self.assert_denied(self.job("later",7000,1),"REVIEW_REQUIRED_PENDING")
        self.assert_denied(self.job("closing",6000,1),"DUPLICATE_SLOT")
        self.assertEqual(self.counts(),before)
