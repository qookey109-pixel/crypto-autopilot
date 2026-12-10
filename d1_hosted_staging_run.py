"""Review-only launcher for one synthetic hosted D1 run; no credentials in source."""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass
from pathlib import Path
from d1_hosted_staging_canary import HostedD1Canary, Rejected

REPO="qookey109-pixel/crypto-autopilot"
REF="refs/heads/isolated/d1-correct-account-hosted-once"
CALLS_PER_PHASE=3
LOSS_INJECTED=73

def required(name):
    value=os.environ.get(name)
    if not value:
        raise Rejected("protected configuration not present")
    return value

def utc(value):
    stamp=datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise Rejected("usage timestamps require time zone")
    return stamp.astimezone(timezone.utc)

@dataclass(frozen=True)
class StageFreeException:
    account: str
    database: str
    checked_at: datetime
    workers_free: bool
    scope: str

    def validate(self, *, account, database, now):
        if account != self.account or database != self.database:
            raise Rejected("wrong test target")
        if self.workers_free is not True or self.scope != "synthetic-D1-test-only":
            raise Rejected("Free not verified or unauthorized scope")
        if not self.checked_at <= now <= self.checked_at + timedelta(minutes=8):
            raise Rejected("Free plan verification expired")

def preflight():
    if (os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("GITHUB_REPOSITORY")!=REPO
        or os.environ.get("GITHUB_REF")!=REF or os.environ.get("GITHUB_EVENT_NAME")!="push"
        or os.environ.get("GITHUB_RUN_ATTEMPT")!="1"):
        raise Rejected("this runner or attempt is not authorized")
    config=json.loads(required("D1_NEW_STAGING_CONFIG"))
    account,db=config["account"],config["database"]
    config.pop("token")
    if (config.pop("run_id")!=required("GITHUB_RUN_ID")
        or config.pop("reviewed_commit")!=required("GITHUB_SHA")):
        raise Rejected("evidence is scoped to a different execution")
    not_after=utc(config.pop("expires_at"))
    config["checked_at"]=utc(config["checked_at"])
    evidence=StageFreeException(**config)
    def clock():
        now=datetime.now(timezone.utc)
        if now>=not_after:
            raise Rejected("staging authority expired")
        return now
    now=clock()
    evidence.validate(account=account,database=db,now=now)
    return account,db,evidence,clock

def phase(name):
    account,db,evidence,clock=preflight()
    api=HostedD1Canary(account=account,database=db,token=json.loads(required("D1_NEW_STAGING_CONFIG"))["token"],
                       admission=evidence,clock=clock)
    api.verify_target()
    if name=="first":
        api.prepare_empty_fixture()
        if api.persist()!=1 or api.calls!=CALLS_PER_PHASE:
            raise Rejected("not a fresh synthetic canary")
        print(json.dumps({"phase":"first","rows_read":api.rows_read,"rows_written":api.rows_written,
                          "db_bytes":api.max_db_bytes,"calls":api.calls}),flush=True)
        return LOSS_INJECTED
    if name=="replay":
        if api.persist()!=0 or not api.verify_single() or api.calls!=CALLS_PER_PHASE:
            raise Rejected("unexpected replay")
        print(json.dumps({"phase":"replay","rows_read":api.rows_read,"rows_written":api.rows_written,
                          "db_bytes":api.max_db_bytes,"calls":api.calls,"duplicate_writes":0}),flush=True)
        return 0
    raise Rejected("unknown phase")

def run():
    if len(sys.argv)==2 and sys.argv[1] in ("first","replay"):
        return phase(sys.argv[1])
    if len(sys.argv)!=1:
        raise Rejected("unexpected command")
    preflight()
    path=str(Path(__file__).resolve())
    for name,expected in (("first",LOSS_INJECTED),("replay",0)):
        child=subprocess.run([sys.executable,path,name],check=False,timeout=17)
        if child.returncode!=expected:
            raise Rejected("phase not confirmed; do not retry")
    return 0

if __name__=="__main__":
    try:
        code=run()
    except Exception:
        # Never print exceptions, URLs, environment content, headers or bodies.
        print("BLOCKED_OR_UNVERIFIED; no automatic retry",file=sys.stderr)
        code=1
    sys.exit(code)
