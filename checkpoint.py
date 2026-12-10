"""Two synthetic PAPER cycles on distinct hosted runners, with Git-only persistence."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import zlib
from tempfile import TemporaryDirectory

REPOSITORY="qookey109-pixel/crypto-autopilot"
CODE="refs/heads/isolated/paper-github-only-fresh-runner-20261210"
DATA="refs/heads/isolated/paper-github-only-fresh-state-20261210"
SEED="9ccb42d1addb74a67c81fed2902dbe124242d8f8"
NAMES=("paper.sqlite","control.sqlite")
MAX_DB=262144
MAX_MANIFEST=180000
HEX40=re.compile(r"[0-9a-f]{40}")
HEX64=re.compile(r"[0-9a-f]{64}")
ZERO={"d1":0,"writes":0,"market":0}


def git(*args):
    return subprocess.check_output(["git","-C",".ledger",*args],text=True,timeout=50).strip()


def remote_exact(commit):
    assert HEX40.fullmatch(commit) and git("ls-remote","origin",DATA).split()==[commit,DATA]
    git("fetch","--no-tags","origin",DATA)
    assert git("rev-parse","FETCH_HEAD")==commit


def digest(b):
    return hashlib.sha256(b).hexdigest()


def decode(raw, expected_digest, run, parent, prior_cycle):
    if not HEX64.fullmatch(expected_digest) or len(raw)>MAX_MANIFEST or digest(raw)!=expected_digest:
        raise ValueError("UNVERIFIED_CHECKPOINT_DIGEST")
    o=json.loads(raw)
    if (not isinstance(o,dict) or set(o)!={"schema","run","attempt","parent","cycle","files"}
            or (o["schema"],o["run"],o["attempt"],o["parent"],o["cycle"])
              !=("synthetic-paper-github-checkpoint-v1",run,"1",parent,prior_cycle)
            or type(o["cycle"]) is not int or not isinstance(o["files"],dict)
            or set(o["files"])!=set(NAMES)):
        raise ValueError("CHECKPOINT_SCOPE_MISMATCH")
    decoded={}
    for name in NAMES:
        item=o["files"][name]
        if not isinstance(item,dict) or set(item)!={"zlib_b64","sha256","bytes"}:
            raise ValueError("INVALID_CHECKPOINT_FILE")
        if type(item["bytes"]) is not int or not 0<item["bytes"]<=MAX_DB:
            raise ValueError("INVALID_CHECKPOINT_SIZE")
        packed=base64.b64decode(item["zlib_b64"],validate=True)
        decoder=zlib.decompressobj()
        b=decoder.decompress(packed,max_length=item["bytes"]+1)
        if (len(b)!=item["bytes"] or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail
                or not b.startswith(b"SQLite format 3\x00") or digest(b)!=item["sha256"]):
            raise ValueError("INVALID_CHECKPOINT_BYTES")
        decoded[name]=b
    return decoded


def hydrate(path, raw, sig, run, parent, cycle):
    assert not list(path.iterdir())
    for name,b in decode(raw,sig,run,parent,cycle).items():
        (path/name).write_bytes(b)
    for name in NAMES:
        with sqlite3.connect((path/name).as_uri()+"?mode=ro&immutable=1",uri=True) as conn:
            assert conn.execute("PRAGMA quick_check").fetchall()==[("ok",)]


def snapshot(path):
    with sqlite3.connect((path/"control.sqlite").as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        seq,step,run,tick=db.execute("select sequence,step,run,tick from head").fetchone()
        reservations=db.execute("select slot,status from attempt order by tick").fetchall()
    with sqlite3.connect((path/"paper.sqlite").as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        result=dict(db.execute("select kind,count(*) from paper_objects_v1 group by kind"))
        row=db.execute("select body from paper_objects_v1 where kind='live-run-step' and object_id=?",(step,)).fetchone()
        step_object=json.loads(row[0])
        (body,)=db.execute("select body from paper_objects_v1 where kind='live-state' and object_id=?",
                          (step_object["next_state_id"],)).fetchone()
        report=json.loads(body)["checkpoint_report"]
    return {"seq":seq,"run":run,"step":step,"tick":tick,"reservations":reservations,
            "previous_step":step_object["previous_step_id"],"counts":result,
            "initial":report["next_account_input"]["initial_equity_usd"],
            "records":len(report["next_account_input"]["records"]),
            "open":report["account_snapshot"]["open_position_count"],
            "closed":report["account_snapshot"]["closed_position_count"]}


def job(path,slot,tick,prior):
    return json.loads(subprocess.check_output(
        [sys.executable,"restart_fixture.py",str(path),slot,str(tick),str(prior),"ok"],
        text=True,timeout=35))


def publish(path,run,parent,cycle):
    assert git("rev-parse","HEAD")==parent
    remote_exact(parent)
    files={}
    for n in NAMES:
        b=(path/n).read_bytes()
        assert 0<len(b)<=MAX_DB, (n,len(b))
        files[n]={"sha256":digest(b),"bytes":len(b),"zlib_b64":base64.b64encode(zlib.compress(b,9)).decode("ascii")}
    raw=json.dumps({"schema":"synthetic-paper-github-checkpoint-v1","run":run,"attempt":"1",
                    "parent":parent,"cycle":cycle,"files":files},separators=(",",":"),sort_keys=True).encode("ascii")
    assert 0<len(raw)<=MAX_MANIFEST, len(raw)
    assert sum(x["bytes"] for x in files.values())<=2*MAX_DB
    print("bounded synthetic manifest bytes:", len(raw), "uncompressed SQLite bytes:", [x["bytes"] for x in files.values()])
    (Path(".ledger")/"checkpoint.json").write_bytes(raw)
    git("config","user.name","github-actions[bot]")
    git("config","user.email","41898282+github-actions[bot]@users.noreply.github.com")
    git("add","--","checkpoint.json")
    git("commit","-m",f"Store isolated synthetic PAPER state {cycle}/2")
    ack=git("rev-parse","HEAD")
    git("push","origin","HEAD:"+DATA)
    remote_exact(ack)
    assert git("rev-parse",ack+"^")==parent
    assert git("show",ack+":checkpoint.json").encode()==raw
    with Path(os.environ["GITHUB_OUTPUT"]).open("a",encoding="ascii") as out:
        print("checkpoint="+ack,file=out)
        print("digest="+digest(raw),file=out)
    return ack


def read_checkpoint(path, run, ref, verifier, parent, cycle):
    remote_exact(ref)
    assert git("rev-parse",ref+"^")==parent
    raw=git("show",ref+":checkpoint.json").encode("ascii")
    if cycle==1:
        for candidate in (b"",raw+b" ",raw):
            wrong=verifier if candidate!=raw else "0"*64
            try:
                hydrate(path,candidate,wrong,run,parent,cycle)
            except ValueError as exc:
                assert str(exc)=="UNVERIFIED_CHECKPOINT_DIGEST"
            else:
                raise AssertionError("invalid checkpoint accepted")
            assert not list(path.iterdir())
        print("rejected missing, altered and wrong-digest checkpoints before any fixture client")
    hydrate(path,raw,verifier,run,parent,cycle)


def assert_first(a):
    assert a["seq"]==1 and a["open"]==1 and a["closed"]==0 and a["initial"]==10000
    assert a["counts"]["live-run"]==a["counts"]["live-run-result"]==1
    assert a["reservations"]==[("start","confirmed")]


def assert_final(a):
    assert a["seq"]==2 and a["records"]==1 and a["open"]==0 and a["closed"]==1 and a["initial"]==10000
    assert a["counts"]["live-run"]==1 and a["counts"]["live-run-result"]==2
    assert a["reservations"]==[("start","confirmed"),("next","confirmed")]


def main(phase):
    assert os.environ["GITHUB_REPOSITORY"]==REPOSITORY and os.environ["GITHUB_REF"]==CODE
    assert os.environ["GITHUB_RUN_ATTEMPT"]=="1"
    run=os.environ["GITHUB_RUN_ID"]
    assert re.fullmatch(r"[0-9]+",run)
    with TemporaryDirectory() as tmp:
        p=Path(tmp)
        if phase=="first":
            assert git("rev-parse","HEAD")==SEED
            remote_exact(SEED)
            a=job(p,"start",5000,0)
            assert a["status"]=="LIVE_PAPER_RUN_STEP_COMMITTED" and a["events"]["market"]==2
            assert_first(snapshot(p))
            publish(p,run,SEED,1)
            print("runner 1: one 10000 USD synthetic account and one open position, checkpoint persisted")
        elif phase=="second":
            first=os.environ["FIRST_REF"]
            assert git("rev-parse","HEAD")==first
            read_checkpoint(p,run,first,os.environ["FIRST_DIGEST"],SEED,1)
            a=snapshot(p)
            assert_first(a)
            b=job(p,"next",6000,1)
            assert b["status"]=="LIVE_PAPER_RUN_STEP_COMMITTED" and b["events"]["market"]==2
            final=snapshot(p)
            assert_final(final)
            assert (final["run"],final["previous_step"])==(a["run"],a["step"])
            duplicate=job(p,"next",6000,1)
            assert duplicate=={"status":"DUPLICATE_SLOT","events":ZERO}
            assert snapshot(p)==final
            publish(p,run,first,2)
            print("runner 2: prior account restored, one settlement, replay denied before mock sends")
        elif phase=="verify":
            f,s=os.environ["FIRST_REF"],os.environ["SECOND_REF"]
            assert git("rev-parse","HEAD")==s and git("rev-parse",f+"^")==SEED
            assert git("rev-list","--count",SEED+".."+s)=="2"
            read_checkpoint(p,run,s,os.environ["SECOND_DIGEST"],f,2)
            assert_final(snapshot(p))
            print("runner 3: read-only verified 2 checkpoints, 1 virtual account, 1 settlement, no external providers")
        else:
            raise ValueError("unrecognized phase")


main(sys.argv[1])
