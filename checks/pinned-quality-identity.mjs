import assert from "node:assert/strict";
import { webcrypto } from "node:crypto";
import { verifyGithubJob as oldOIDC } from "../baseline/oidc.mjs";
import { checkJobMetadata as oldMeta } from "../baseline/metadata.mjs";
import { verifyGithubJob } from "../candidate/oidc.mjs";
import { checkJobMetadata } from "../candidate/metadata.mjs";
import { QUALITY } from "../candidate/quality-upstream-policy.mjs";
globalThis.crypto ??= webcrypto;
const k=await crypto.subtle.generateKey({name:"RSASSA-PKCS1-v1_5",modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:"SHA-256"},true,["sign","verify"]);
const keys={keys:[{...(await crypto.subtle.exportKey("jwk",k.publicKey)),kid:"fixture",alg:"RS256",use:"sig"}]};
const fetchKeys=async()=>keys;
const enc=x=>Buffer.from(JSON.stringify(x)).toString("base64url");
const ts=Date.parse("2026-12-10T02:19:00Z");
const now=ts/1000;
const sha="a".repeat(40);
const policy={...QUALITY,allowPreparedQualityUpstream:true,audience:"quality-fixture",subject:"synthetic-fixed-subject",
 sha,workflowSha:sha,workflowRef:QUALITY.repository+"/"+QUALITY.workflowPath+"@refs/heads/main",
 allowedEvents:["workflow_run"],maxAgeSeconds:120};
const run={id:321,event:"workflow_run",repository:{id:Number(QUALITY.repositoryId)},workflow_id:Number(QUALITY.workflowId),
 run_attempt:1,path:QUALITY.workflowPath,head_branch:"main",head_sha:sha,status:"in_progress",created_at:"2026-12-10T02:18:00Z"};
const job={id:123,run_id:321,name:"quality",head_sha:sha,status:"in_progress",completed_at:null,started_at:"2026-12-10T02:18:10Z",run_attempt:1};
const claims={iss:"https://token.actions.githubusercontent.com",aud:policy.audience,sub:policy.subject,repository:policy.repository,
 repository_id:policy.repositoryId,workflow_ref:policy.workflowRef,workflow_sha:sha,sha,ref:"refs/heads/main",ref_type:"branch",
 runner_environment:"github-hosted",run_attempt:"1",event_name:"workflow_run",check_run_id:"123",run_id:"321",jti:"fake-unique-id",
 iat:now-5,nbf:now-5,exp:now+50};
async function make(changes={}) {
 const msg=enc({alg:"RS256",typ:"JWT",kid:"fixture"})+"."+enc({...claims,...changes});
 return msg+"."+Buffer.from(await crypto.subtle.sign("RSASSA-PKCS1-v1_5",k.privateKey,new TextEncoder().encode(msg))).toString("base64url");
}
const options={enabled:true,policy,now,fetchKeys};
const token=await make();
assert.equal(await oldOIDC(token,options),null);
const good=await verifyGithubJob(token, options);
assert.ok(good);
assert.equal(oldMeta(good,run,job,policy,ts),false);
assert.equal(checkJobMetadata(good,run,job,policy,ts),true);
let count=0;
for(const change of [
 {allowPreparedQualityUpstream:false},{workflowId:"340924790"},{workflowPath:".github/workflows/other.yml"},
 {jobName:"collect"},{repositoryId:"1"},{repository:"other/repo"},{workflowSha:"b".repeat(40)},
 {allowedEvents:["workflow_run","schedule"]},
]) {
 assert.equal(await verifyGithubJob(token,{...options,policy:{...policy,...change}}),null);
 count++;
}
for(const change of [{event_name:"pull_request"},{ref:"refs/heads/dev"},{run_attempt:"2"},{exp:now},{check_run_id:"0"},{workflow_sha:"b".repeat(40)}]) {
 assert.equal(await verifyGithubJob(await make(change),options),null);
 count++;
}
for(const change of [{id:1234},{run_id:322},{status:"completed"},{run_attempt:2},{head_sha:"b".repeat(40)},{name:"collect"}]) {
 assert.equal(checkJobMetadata(good,run,{...job,...change},policy,ts),false);
 count++;
}
const scheduled={...policy,allowedEvents:["schedule"],allowPreparedQualityUpstream:false};
const oldEvent=await make({event_name:"schedule"});
const fallbackRun={...run,event:"schedule"};
const ordinary=await verifyGithubJob(oldEvent,{...options,policy:scheduled});
assert.deepEqual(ordinary,await oldOIDC(oldEvent,{...options,policy:scheduled}));
assert.ok(ordinary&&checkJobMetadata(ordinary,fallbackRun,job,scheduled,ts)&&oldMeta(ordinary,fallbackRun,job,scheduled,ts));
console.log(JSON.stringify({baseline_denials:2,positive_pinned_identity:1,negative_cases:count,legacy_schedule_unchanged:true,real_github_metadata_requests:0,deployed:false}));