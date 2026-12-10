"""Restart contract fixture only, not production."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import sys
from unittest.mock import patch
from contextlib import ExitStack
from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state
from paper_d1_guarded_entry import Verification, run_candidate
from paper_d1_evidence_store import SCHEMA, INSERT, decode_wire, StoreBlocked
from test_live_paper_v0_1 import candidate

class FixtureControl:
    """Synthetic protected head and reservation. No deployable authority."""
    def __init__(self, path):
        self.db=sqlite3.connect(path,timeout=7,isolation_level=None)
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""CREATE TABLE IF NOT EXISTS head (
            singleton INTEGER PRIMARY KEY CHECK(singleton=1), sequence INTEGER NOT NULL,
            step TEXT, run TEXT, tick INTEGER NOT NULL);
            INSERT OR IGNORE INTO head VALUES (1,0,NULL,NULL,0);
            CREATE TABLE IF NOT EXISTS attempt (
                slot TEXT PRIMARY KEY, tick INTEGER NOT NULL UNIQUE, prior INTEGER NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('pending','confirmed')));
        """)
    def reserve(self, slot, tick, expected):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self.db.execute("SELECT 1 FROM attempt WHERE slot=? OR tick=?",(slot,tick)).fetchone():
                raise StoreBlocked("DUPLICATE_SLOT")
            if self.db.execute("SELECT 1 FROM attempt WHERE status='pending'").fetchone():
                raise StoreBlocked("REVIEW_REQUIRED_PENDING")
            head=dict(self.db.execute("SELECT * FROM head WHERE singleton=1").fetchone())
            if head["sequence"]!=expected or tick<=head["tick"]:
                raise StoreBlocked("CURSOR_MISMATCH")
            if self.db.execute("SELECT count(*) FROM attempt").fetchone()[0]>=2:
                raise StoreBlocked("BUDGET_BLOCKED")
            self.db.execute("INSERT INTO attempt VALUES (?,?,?,'pending')",(slot,tick,expected))
            self.db.commit()
            return head
        except Exception:
            self.db.rollback()
            raise
    def complete(self, head, slot, tick, result):
        step=result["run_step"]
        if (result["state"]!="LIVE_PAPER_RUN_STEP_COMMITTED" or step["sequence"]!=head["sequence"]+1
                or step["previous_step_id"]!=head["step"]
                or (head["run"] is not None and result["run_id"]!=head["run"])):
            raise StoreBlocked("CURSOR_RESULT_MISMATCH")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            updated=self.db.execute("""UPDATE head SET sequence=?,step=?,run=?,tick=?
                WHERE singleton=1 AND sequence=? AND step IS ? AND run IS ? AND tick=?""",
                (step["sequence"],result["step_id"],result["run_id"],tick,head["sequence"],
                 head["step"],head["run"],head["tick"])).rowcount
            confirmed=self.db.execute("""UPDATE attempt SET status='confirmed'
                WHERE slot=? AND tick=? AND prior=? AND status='pending'""",
                (slot,tick,head["sequence"])).rowcount
            if updated!=1 or confirmed!=1:
                raise StoreBlocked("CURSOR_CAS_FAILED")
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

def main(path,slot,tick,expected,mode):
    events={"d1":0,"writes":0,"market":0}
    db=sqlite3.connect(path/"paper.sqlite")
    db.row_factory=sqlite3.Row
    db.execute(SCHEMA.replace("CREATE TABLE","CREATE TABLE IF NOT EXISTS"))
    db.commit()
    now=datetime(2026,12,10,7,tzinfo=timezone.utc)
    identity=("fixture-account","fixture-data",slot)
    def query(sql,args):
        events["d1"]+=1
        with db:
            rows=[dict(r) for r in db.execute(sql,args).fetchall()]
            written=bool(rows) and sql==INSERT
        if written:
            events["writes"]+=1
        if written and args[1]=="live-run-result" and mode=="lose_final_ack":
            return decode_wire(sql,args,b'{"success":false}')
        wire={"success":True,"result":[{"success":True,"results":rows,"meta":{
            "rows_read":1,"rows_written":2 if written else 0,"size_after":20480}}]}
        return decode_wire(sql,args,json.dumps(wire).encode())
    def market(endpoint,params):
        events["market"]+=1
        assert params["symbol"]=="BTC_USDT_PERP"
        if endpoint.endswith("/depth"):
            bid,ask = (100.,101.) if tick==5000 else (105.2,105.4)
            return {"result":True,"data":{"bids":[[bid,1000.]],"asks":[[ask,1000.]],"updateTime":tick}}
        assert endpoint.endswith("/trades")
        prices=[100.,100.5] if tick==5000 else [101.,106.,105.3]
        return {"result":True,"data":{"trades":[{"timestamp":tick-3+i,"price":p,"size":1} for i,p in enumerate(prices)]}}
    def describe(result):
        step=result["run_step"]
        return {"status":result["state"],"events":events,"run_id":result["run_id"],"step_id":result["step_id"],
                "sequence":step["sequence"],"previous_step_id":step["previous_step_id"],"state_id":step["next_state_id"]}
    permit=Verification(*identity,now,now+timedelta(seconds=5),True,True,20,2,tick)
    candidates=({"candidate":candidate(symbol="BTC_USDT_PERP",family="TREND_FOLLOWING",
                  equity_usd=10000.0,as_of_ms=4000),"target_price":105.0},) if tick==5000 else ()
    control=FixtureControl(path/"control.sqlite")
    try:
        head=control.reserve(slot,tick,expected)
        def recover(store):
            if head["sequence"]==0 and head["step"] is None and head["run"] is None:
                return initialize_cloud_paper_state(), None
            if head["sequence"]<1 or not head["step"] or not head["run"]:
                raise StoreBlocked("CURSOR_UNVERIFIED")
            previous=store.get_json("live-run-step",head["step"])
            if (previous is None or previous.get("step_id")!=head["step"] or previous.get("run_id")!=head["run"]
                    or previous.get("sequence")!=head["sequence"]):
                raise StoreBlocked("CURSOR_UNVERIFIED")
            return None,previous
        result=run_candidate(identity=identity,namespace="restart-fixture",clock=lambda:now,recheck=lambda:permit,
            d1_factory=lambda:query,market_factory=lambda:market,run_name="restart-paper-fixed-lineage",
            tick_time_ms=tick,candidate_specs=candidates,recover=recover,enabled=True)
        control.complete(head,slot,tick,result)
        return describe(result)
    except StoreBlocked as e:
        return {"status":str(e),"events":events}
    finally:
        control.db.close()
        db.close()

if __name__=="__main__":
    path,slot,tick,expected,mode=sys.argv[1:]
    with ExitStack() as guard:
        for target in ("socket.getaddrinfo","socket.socket.connect","socket.socket.connect_ex"):
            guard.enter_context(patch(target,side_effect=AssertionError("unexpected provider/network transport")))
        print(json.dumps(main(Path(path),slot,int(tick),int(expected),mode)))
