import assert from "node:assert/strict";
import { fork } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { test } from "node:test";
import { prepareEnvelopeSchema } from "./atomic-envelope.mjs";
import { runWork } from "./fixture-gate.mjs";

function open(path) {
  const db=new DatabaseSync(path);
  db.exec("PRAGMA busy_timeout=5000");
  return { db, storage:{ sql:{ exec(sql,...args) {
    const stmt=db.prepare(sql);
    if (/^SELECT\b/.test(sql)) return { toArray:()=>stmt.all(...args) };
    stmt.run(...args);
  } }, transactionSync(callback) {
    db.exec("BEGIN IMMEDIATE");
    try { const answer=callback(); db.exec("COMMIT"); return answer; }
    catch(error) { db.exec("ROLLBACK"); throw error; }
  } } };
}
if (process.argv[2]==="child") {
  const { db,storage }=open(process.argv[3]);
  const ready = () => new Promise(resolve => {
    process.once("message", resolve); process.send("READY");
  });
  const result=await runWork(storage,{ slot:process.argv[4], rendezvous:ready });
  db.close();
  process.send(result);
  process.disconnect();
} else {
  function setup(t) {
    const dir=mkdtempSync(join(tmpdir(),"paper-budget-fixture-"));
    const path=join(dir,"fixture.sqlite");
    const testDb=open(path);
    assert.equal(prepareEnvelopeSchema(testDb.storage,true),"PREPARED");
    t.after(()=>{testDb.db.close();rmSync(dir,{recursive:true,force:true});});
    return { path, ...testDb };
  }
  function claims(db) {
    return db.prepare("SELECT slot, d1queries, provider FROM envelope_claim ORDER BY slot").all().map(row=>({...row}));
  }
  function child(t,path,slot) {
    const proc=fork(new URL(import.meta.url),["child",path,slot],{execArgv:[]});
    t.after(()=>{ if(proc.exitCode===null) proc.kill(); });
    let ready, finish, fail;
    const readyP=new Promise(resolve=>{ready=resolve;});
    const result=new Promise((resolve,reject)=>{finish=resolve;fail=reject;});
    proc.on("message", value=>value==="READY"?ready():finish(value));
    proc.on("error",fail);
    proc.on("exit", code=>{ if(code!==0) fail(Error("child failed: "+code));});
    return { proc, readyP, result };
  }
  test("different slots race in two processes for the same last allocation",{timeout:15000},async t=>{
    const {path,db}=setup(t);
    const jobs=[child(t,path,"slot-a"),child(t,path,"slot-b")];
    await Promise.all(jobs.map(j=>j.readyP));
    assert.deepEqual(claims(db),[]);
    for (const job of jobs) job.proc.send("GO");
    const outcomes=await Promise.all(jobs.map(j=>j.result));
    assert.deepEqual(outcomes.map(o=>o.status).sort(),["BUDGET_BLOCKED","NO_TRADE"]);
    const blocked=outcomes.find(o=>o.status==="BUDGET_BLOCKED");
    const won=outcomes.find(o=>o.status==="NO_TRADE");
    assert.deepEqual(blocked,{status:"BUDGET_BLOCKED",control:1,data:0,market:0});
    assert.deepEqual(won,{status:"NO_TRADE",control:1,data:1,market:1});
    assert.deepEqual(claims(db),[{slot:outcomes[0]===won?"slot-a":"slot-b",d1queries:18,provider:1}]);
  });
  test("fresh observation cannot rescue an old D1 write watermark",async t=>{
    const {db,storage}=setup(t);
    const outcome=await runWork(storage,{slot:"stale",stale:true});
    assert.deepEqual(outcome,{status:"EVIDENCE_DENIED",control:0,data:0,market:0});
    assert.deepEqual(claims(db),[]);
  });
  for (const fault of ["lost_ack","expired"]) {
    test(fault+" retains the debit across reconnect without data or market",async t=>{
      const {path,db,storage}=setup(t);
      const outcome=await runWork(storage,{slot:"original",fault});
      assert.deepEqual(outcome,{status:fault==="lost_ack"?"REVIEW_REQUIRED":"EXPIRED",control:1,data:0,market:0});
      const next=open(path);
      try {
        const repeated=await runWork(next.storage,{slot:"original"});
        const different=await runWork(next.storage,{slot:"different"});
        assert.deepEqual(repeated,{status:"DUPLICATE",control:1,data:0,market:0});
        assert.deepEqual(different,{status:"BUDGET_BLOCKED",control:1,data:0,market:0});
        assert.deepEqual(claims(db),[{slot:"original",d1queries:18,provider:1}]);
      } finally {next.db.close();}
    });
  }
}
