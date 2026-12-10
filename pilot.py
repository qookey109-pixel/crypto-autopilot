"""One bounded two-round true-market PAPER integration; ephemeral journal only."""
from datetime import datetime,timedelta,timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys

from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state
from paper_d1_guarded_entry import Verification,run_candidate
from paper_d1_evidence_store import SCHEMA,INSERT,decode_wire,StoreBlocked
import market

REGISTRY_SHA = "762eb702f53a3306c810acd2c85a0d7dcf2a7bfb"
NAMESPACE = "pionex-two-slot-ephemeral"
IDENTITY = ("ephemeral-pilot","tmp-sqlite")

def gate(n, root):
    now=datetime.now(timezone.utc)
    market.trusted_window(now)
    market.require(os.environ.get("GITHUB_REPOSITORY")=="qookey109-pixel/crypto-autopilot"
        and os.environ.get("GITHUB_REF")=="refs/heads/isolated/pionex-paper-two-rounds-once-20261210"
        and os.environ.get("GITHUB_RUN_ATTEMPT")=="1"
        and os.environ.get("VERIFIED_TWO_ROUND_CLAIM")=="1"
        and os.environ.get("RUNNER_TEMP")==str(root.parent),"UNVERIFIED_JOB")
    cfg=Path("source/config/cloud_paper_strategy_registry_v0_1.json").read_bytes()
    # Pin exact file independently of the immutable source checkout.
    git_blob=hashlib.sha1(f"blob {len(cfg)}\0".encode("ascii")+cfg,usedforsecurity=False).hexdigest()
    market.require(git_blob==REGISTRY_SHA,"REGISTRY_DIGEST_MISMATCH")
    r=json.loads(cfg)
    market.require(r["status"]=="EMPTY_NO_ELIGIBLE_STRATEGIES" and r["strategies"]==[]
        and r["provider"]=="PIONEX_PUBLIC" and r["production_fixture_admission"] is False
        and r["automatic_promotion"] is False,"EMPTY_REGISTRY_REQUIRED")
    return now

def setup_control(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS slot(n INTEGER PRIMARY KEY, status TEXT NOT NULL,
        run_id TEXT, step TEXT, tick INTEGER, depth_n INTEGER NOT NULL DEFAULT 0,
        trade_n INTEGER NOT NULL DEFAULT 0)""")

def validate_prior(root, row):
    db=sqlite3.connect((root/"paper.sqlite").as_uri()+"?mode=ro&immutable=1",uri=True)
    try:
        got=db.execute("select body from paper_objects_v1 where namespace=? and kind='live-run-step' and object_id=?",
                       (NAMESPACE,row["step"])).fetchone()
        market.require(got is not None,"PRIOR_STEP_MISSING")
        step=json.loads(got[0])
        market.require(step["step_id"]==row["step"] and step["run_id"]==row["run_id"]
            and step["sequence"]==1,"PRIOR_STEP_MISMATCH")
        a=db.execute("select body from paper_objects_v1 where namespace=? and kind='live-state' and object_id=?",
                     (NAMESPACE,step["next_state_id"])).fetchone()
        market.require(a is not None,"PRIOR_STATE_MISSING")
        state=json.loads(a[0])
        market.require(state.get("active_session") is None,"OPEN_POSITION_OUT_OF_SCOPE")
        snapshot=state["checkpoint_report"]["account_snapshot"]
        market.require(snapshot["open_position_count"]==0 and snapshot["closed_position_count"]==0,
                       "PRIOR_BALANCE_OR_POSITION_MISMATCH")
        return step
    finally:
        db.close()

def run(n,root):
    calls=[0,0]
    status="PRECHECK"
    try:
        gate(n,root)
        market.require(n in (1,2),"OUT_OF_SCOPE_ROUND")
        if n==1:
            root.mkdir(mode=0o700,exist_ok=False)
        else:
            market.require(root.is_dir() and (root/"control.sqlite").is_file()
                and (root/"paper.sqlite").is_file(),"PRIOR_CHECKPOINT_NOT_PRESENT")
        ctl=sqlite3.connect(root/"control.sqlite",isolation_level=None)
        ctl.row_factory=sqlite3.Row
        with ctl:
            setup_control(ctl)
            ctl.execute("BEGIN IMMEDIATE")
            rows=ctl.execute("select * from slot order by n").fetchall()
            market.require((n==1 and not rows) or (n==2 and len(rows)==1 and rows[0]["status"]=="CONFIRMED"
                and rows[0]["depth_n"]==rows[0]["trade_n"]==1),"ROUND_ORDER_OR_REPLAY")
            last=rows[0] if n==2 else None
            previous=validate_prior(root,last) if last else None
            ctl.execute("insert into slot(n,status) values (?,'PENDING')",(n,))
            ctl.commit()
        for target,validate in zip(market.TARGETS,(market.depth,market.trades)):
            value=market.read_target(target,calls)
            validate(value,int(datetime.now(timezone.utc).timestamp()*1000))
            del value
        now=datetime.now(timezone.utc)
        tick=int(now.timestamp()*1000)
        market.require(last is None or tick>last["tick"],"CLOCK_NOT_ADVANCING")
        d1=sqlite3.connect(root/"paper.sqlite")
        d1.row_factory=sqlite3.Row
        d1.execute(SCHEMA.replace("CREATE TABLE","CREATE TABLE IF NOT EXISTS"))
        d1.commit()
        def query(sql,args):
            with d1:
                rows_=[dict(x) for x in d1.execute(sql,args).fetchall()]
            w=bool(rows_) and sql==INSERT
            return decode_wire(sql,args,json.dumps({"success":True,"result":[
                {"success":True,"results":rows_,"meta":{"rows_read":1,"rows_written":2 if w else 0,
                "size_after":20480}}]}).encode())
        def forbid_extra_market():
            raise market.Denied("UNAUTHORIZED_EXTRA_MARKET_ACCESS")
        permit=Verification(*IDENTITY,str(n),now,now+timedelta(seconds=5),True,True,20,0,tick)
        result=run_candidate(identity=(*IDENTITY,str(n)),namespace=NAMESPACE,
            clock=lambda:datetime.now(timezone.utc),recheck=lambda:permit,d1_factory=lambda:query,
            market_factory=forbid_extra_market,run_name="pionex-public-no-trade-ephemeral",
            tick_time_ms=tick,candidate_specs=(),
            initial_state=initialize_cloud_paper_state() if n==1 else None,
            previous_step=previous,enabled=True)
        market.require(result["state"]=="LIVE_PAPER_RUN_STEP_COMMITTED"
            and result["run_step"]["sequence"]==n and (not last or result["run_id"]==last["run_id"]),
            "STATE_COMMIT_UNVERIFIED")
        row=d1.execute("select body from paper_objects_v1 where namespace=? and kind='live-state' and object_id=?",
                       (NAMESPACE,result["run_step"]["next_state_id"])).fetchone()
        snapshot=json.loads(row[0])["checkpoint_report"]
        market.require(snapshot["next_account_input"]["initial_equity_usd"]==10000
            and snapshot["account_snapshot"]["open_position_count"]==0
            and snapshot["account_snapshot"]["closed_position_count"]==0
            and len(snapshot["next_account_input"]["records"])==0,"UNEXPECTED_POSITION_OR_BALANCE")
        d1.close()
        with ctl:
            changed=ctl.execute("""update slot set status='CONFIRMED',run_id=?,step=?,tick=?,depth_n=?,trade_n=?
                where n=? and status='PENDING'""",(result["run_id"],result["step_id"],tick,*calls,n)).rowcount
            market.require(changed==1,"UNVERIFIED_SLOT_COMMIT")
        ctl.close()
        status="PILOT_NO_TRADE_NO_ELIGIBLE_STRATEGY"
    except market.Denied as e:
        status=str(e)
    except (OSError,ValueError,KeyError,TypeError,StoreBlocked,sqlite3.Error):
        status="VALIDATION_OR_TRANSPORT_FAILED"
    finally:
        print(json.dumps({"ephemeral_paper_only":True,"round":n,"status":status,"depth_attempts":calls[0],
                  "trades_attempts":calls[1],"cloudflare_calls":0,"real_orders":0,"retry":False}))
    return 0 if status=="PILOT_NO_TRADE_NO_ELIGIBLE_STRATEGY" else 2

def verify(root):
    gate(0,root)
    with sqlite3.connect((root/"control.sqlite").as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        r=db.execute("select n,status,run_id,step,tick,depth_n,trade_n from slot order by n").fetchall()
    with sqlite3.connect((root/"paper.sqlite").as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        c=dict(db.execute("select kind,count(*) from paper_objects_v1 group by kind"))
        b=json.loads(db.execute("select body from paper_objects_v1 where kind='live-run-step' and object_id=?",
                               (r[1][3],)).fetchone()[0])
    assert len(r)==2 and [x[0] for x in r]==[1,2] and all(x[1]=="CONFIRMED" and x[5:]==(1,1) for x in r)
    assert r[1][2]==r[0][2] and r[1][4]>r[0][4] and b["previous_step_id"]==r[0][3]
    assert c["live-run"]==1 and c["live-run-result"]==2
    print(json.dumps({"confirmed_rounds":2,"virtual_accounts":1,"initial_usd":10000,
          "active_positions":0,"settlements":0,"real_orders":0,"market_attempts":4,
          "paper_state_scope":"EPHEMERAL_ONLY","formal_activation":False}))

if __name__=="__main__":
    root=Path(os.environ["RUNNER_TEMP"])/"pionex-ephemeral-private-trial"
    command=sys.argv[1]
    if command=="verify":
        verify(root)
    else:
        raise SystemExit(run(int(command),root))
