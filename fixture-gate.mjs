// Isolated harness, not a hosted identity verifier or production gateway.
import { reserveEnvelope } from "./atomic-envelope.mjs";
import { conservativeRemaining } from "./lagged-usage.mjs";
export const keys = ["worker","github","provider","r2a","r2b","bytes","d1queries","d1read","d1write",
  "d1bytes","doReq","doGbMs","doRead","doWrite","doBytes"];
const vector = fields => Object.fromEntries(keys.map(k => [k, fields[k] ?? 0]));
const now = 1000;
const cost = Object.freeze(vector({ d1queries:18, d1read:10, d1write:7, d1bytes:512, provider:1 }));
const policy = Object.freeze({ scope:"fixture:one-period", policyHash:"a".repeat(64),
  startsMs:100, endsMs:2000, caps:cost });
const evidence = stale => Object.fromEntries(keys.map(k => [k, {
  cap: cost[k]+2, used:1, margin:1, measuredThroughMs: stale && k==="d1write"? 800 : 990,
  periodStartMs:100, periodEndMs:2000,
}]));
export async function runWork(storage, { slot, stale=false, fault="none", rendezvous=async()=>{} }) {
  const hits={ control:0, data:0, market:0 };
  const control = () => { hits.control += 1; };
  const data = () => { hits.data += 1; };
  const market = () => { hits.market += 1; };
  const done = status => ({ status, ...hits });
  const preflight = conservativeRemaining({ enabled:true, nowMs:now, observedAtMs:now, maxObservationAgeMs:50,
    maxDataLagMs:100, ledgerAsOfMs:now, completeCoverage:true, reservations:[], counters:evidence(stale) });
  if (preflight.status !== "READY_FOR_REVIEW" || keys.some(k => preflight.remaining[k] < cost[k]))
    return done("EVIDENCE_DENIED");
  await rendezvous(); // both processes saw the same last allocation
  // Prepaid synthetic control operation, separate from the data allowance.
  control();
  const boundary = fault === "lost_ack" ? { ...storage, transactionSync(callback) {
    storage.transactionSync(callback);
    throw new Error("synthetic lost acknowledgement after commit");
  } } : storage;
  const result = reserveEnvelope(boundary, { enabled:true, policy, nowMs:now,
    claim:{ writer:"paper-fixture", slot, run:"run:"+slot, cost } });
  if (result !== "RESERVED") return done(result);
  const beforeSend = fault === "expired" ? policy.endsMs : now + 1;
  if (beforeSend >= policy.endsMs) return done("EXPIRED");
  data(); market();
  return done("NO_TRADE");
}
