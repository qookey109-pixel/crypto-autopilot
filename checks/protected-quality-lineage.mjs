import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readProtectedQualityLineage } from "../workers/paper-gateway/protected-quality-lineage.mjs";
const context = { writerId:"crypto-autopilot:research-signal-quality-v0-1", expectedRunId:"github-123-1",
  jobId:"456", slotId:"slot:1796900000000", account:"a".repeat(32), bucket:"fixture-bucket" };
const root="research/signal-layer/v0-2";
const prefix=root+"/runs/run="+context.expectedRunId;
const keys=[root+"/latest.json",prefix+"/manifest.json",prefix+"/signals.json"];
const bytes=x=>new TextEncoder().encode(JSON.stringify(x));
const sha=x=>createHash("sha256").update(x).digest("hex");
const generated_at_utc="2026-12-10T13:50:00Z";
const p=bytes({schema:"research-signal-layer-run-v0.2",run_id:context.expectedRunId,mode:"RESEARCH_ONLY",
  generated_at_utc,authority:Object.fromEntries(["automatic_model_promotion","direct_trade_trigger","real_money_order","live_trading"].map(x=>[x,false]))});
const manifest={schema:"research-signal-layer-manifest-v0.2",run_id:context.expectedRunId,
  payload_key:keys[2],payload_sha256:sha(p),bytes:p.length};
const m=bytes(manifest);
const latest={schema:"research-signal-layer-latest-v0.2",run_id:context.expectedRunId,
  manifest_key:keys[1],manifest_sha256:sha(m),generated_at_utc};
let tested=0;
for(const [variant, count] of [["ok",3],["disabled",0],["bad context",0],["wrong grant",0],["scope drift",0],
 ["claim reused",0],["claim timeout",0],["deny first",0],["deny second",1],["deny third",2],["unknown after send",1],
 ["pointer drift",1],["manifest tamper",2],["old pointer",1],["bad manifest scope",2],["payload tamper",3],
 ["expiry during claim",0],["expiry during send",1]]) {
 const events=[]; let active=true;
 const bodies=[bytes(latest),m,p];
 if(variant==="pointer drift") bodies[0]=bytes({...latest,manifest_key:"different/manifest.json"});
 if(variant==="old pointer") bodies[0]=bytes({...latest,run_id:"github-122-1"});
 if(variant==="manifest tamper") bodies[1]=bytes({...manifest,bytes:p.length+1});
 if(variant==="bad manifest scope") {
   bodies[1]=bytes({...manifest,payload_key:"different/signals.json"});
   bodies[0]=bytes({...latest,manifest_sha256:sha(bodies[1])});
 }
 if(variant==="payload tamper") bodies[2]=bytes({schema:"junk"});
 const result=await readProtectedQualityLineage({
   enabled:variant!=="disabled", context:{...context,...(variant==="bad context"?{jobId:"bad"}:{})},
   fresh:()=>active,
   async acquire(fixed, cap) {
      assert.deepEqual(cap,{classA:0,classB:3,writeBytes:0});
      events.push("reserve");
      if(variant==="claim timeout") throw Error("private test marker");
      if(variant==="expiry during claim") active=false;
      return {status:variant==="claim reused"?"EXISTING_RESERVATION":"RESERVED",
        binding:variant==="scope drift"?{...fixed,bucket:"other-bucket"}:fixed,
        classB:variant==="wrong grant"?2:3,classA:0,writeBytes:0};
   },
   async authorizeSend(grant, fixed, op) {
      assert.equal(op.operation,"GetObject");
      assert.equal(op.key,keys[op.sequence-1]);
      events.push("debit "+op.sequence);
      return !((variant==="deny first"&&op.sequence===1)||(variant==="deny second"&&op.sequence===2)||(variant==="deny third"&&op.sequence===3));
   },
   async readOnce(fixed, op) {
      assert.equal(events.at(-1),"debit "+op.sequence);
      events.push("send "+op.sequence);
      if(variant==="unknown after send") throw Error("private test marker");
      if(variant==="expiry during send") active=false;
      return bodies[op.sequence-1];
   },
 });
 assert.equal(result.status,variant==="ok"?"LINEAGE_READ_VERIFIED":"BLOCKED",variant);
 assert.equal(result.chargedGetAttempts,count,variant);
 assert.deepEqual(events.filter(x=>x.startsWith("send ")),Array.from({length:count},(_,i)=>"send "+(i+1)),variant);
 assert.equal(events.includes("reserve"),!["bad context","disabled"].includes(variant));
 assert.ok(!JSON.stringify(result).includes("private test marker"));
 tested++;
}
console.log(JSON.stringify({checked:tested,blocked_cases:tested-1,positive_ordered_gets:3,
  real_r2_calls:0,real_d1_calls:0,protected_gateway_deployed:false}));
