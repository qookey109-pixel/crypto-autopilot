// Isolated broker fixture: no routes, credentials, or provider clients.
import { DatabaseSync } from "node:sqlite";
import { prepareEnvelopeSchema, reserveEnvelope } from "./atomic-envelope.mjs";
import { conservativeRemaining } from "./lagged-usage.mjs";
const [, , path, slot, tick, mode] = process.argv;
const fields=["worker","github","provider","r2a","r2b","bytes","d1queries","d1read","d1write","d1bytes","doReq","doGbMs","doRead","doWrite","doBytes"];
const cost=Object.fromEntries(fields.map(k=>[k,({d1queries:18,d1read:18,d1write:18,d1bytes:4096,provider:2})[k]??0]));
const now=1000;
const counters=Object.fromEntries(fields.map(k=>[k,{cap:cost[k]+2,used:1,margin:1,
  measuredThroughMs:mode==="stale"&&k==="d1write"?800:990,periodStartMs:100,periodEndMs:2000}]));
const snapshot=conservativeRemaining({enabled:true,nowMs:now,observedAtMs:now,ledgerAsOfMs:now,
  maxObservationAgeMs:50,maxDataLagMs:100,completeCoverage:true,counters,reservations:[]});
let answer={status:"EVIDENCE_DENIED",control:0};
if(snapshot.status==="READY_FOR_REVIEW" && fields.every(k=>snapshot.remaining[k]>=cost[k])) {
  const db=new DatabaseSync(path);
  db.exec("PRAGMA busy_timeout=7000");
  const storage={sql:{exec(sql,...args) {
    const s=db.prepare(sql);
    if(/^SELECT\b/.test(sql)) return {toArray:()=>s.all(...args)};
    s.run(...args);
  }},transactionSync(fn) {
    db.exec("BEGIN IMMEDIATE");
    try { const result=fn(); db.exec("COMMIT"); return result; }
    catch(e) { db.exec("ROLLBACK"); throw e; }
  }};
  if(prepareEnvelopeSchema(storage,true)!=="PREPARED") throw new Error("control fixture unavailable");
  const reserve=reserveEnvelope(storage,{enabled:true, nowMs:now,
    policy:{scope:"test-account:test-db:test-period",policyHash:"a".repeat(64),
      startsMs:100,endsMs:2000,caps:snapshot.remaining},
    claim:{writer:"paper-fixture",slot,run:"tick:"+tick,cost}});
  answer={status:reserve,control:1};
  if(reserve==="RESERVED") answer={...answer, account:"test-account",database:"test-db",
    slot,tick:+tick,d1:cost.d1queries,market:cost.provider};
  db.close();
}
console.log(JSON.stringify(answer));
