import sqlite3
from pathlib import Path
import test_restart

class ReadOnlyAudit(test_restart.Restart):
    def open_gap(self):
        self.assertEqual(self.job("start",5000,0)["status"],"LIVE_PAPER_RUN_STEP_COMMITTED")
        self.assertEqual(self.job("closing",6000,1,"lose_final_ack")["status"],"unverified D1 wire response")
    def test_read_only_audit_of_exact_lost_receipt(self):
        self.open_gap()
        before=self.counts()
        verified=self.job("closing",6000,1,"audit")
        self.assertEqual(verified["status"],"RECONCILED")
        self.assertEqual(verified["events"],{"d1":4,"writes":0,"market":0})
        report=self.snapshot(verified)
        self.assertEqual(report["next_account_input"]["initial_equity_usd"],10000.)
        self.assertEqual(report["account_snapshot"]["closed_position_count"],1)
        self.assertEqual(len(report["next_account_input"]["records"]),1)
        self.assertEqual(self.counts(),before)
        self.assert_denied(self.job("closing",6000,1,"audit"),"AUDIT_NOT_PENDING")
        self.assert_denied(self.job("later",7000,1),"CURSOR_MISMATCH")
    def test_bad_or_missing_evidence_spends_at_most_one_read(self):
        self.open_gap()
        self.assert_denied(self.job("closing",6000,1,"audit_denied"),"AUDIT_BUDGET_DENIED")
        with sqlite3.connect(Path(self.directory.name)/"paper.sqlite") as db:
            db.execute("""DELETE FROM paper_objects_v1 WHERE kind='live-run-result'
               AND json_extract(body,'$.sequence')=2""")
        before=self.counts()
        out=self.job("closing",6000,1,"audit")
        self.assertEqual(out["status"],"AUDIT_RECEIPT_UNVERIFIED")
        self.assertEqual(out["events"],{"d1":1,"writes":0,"market":0})
        self.assert_denied(self.job("closing",6000,1,"audit"),"AUDIT_ALREADY_SPENT")
        self.assert_denied(self.job("later",7000,1),"REVIEW_REQUIRED_PENDING")
        self.assertEqual(self.counts(),before)
