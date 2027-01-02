// Synthetic composition only. It is deliberately not a Worker fetch handler.
// The injected policy, clock, reserve, transport and database are not a
// production trust boundary. Never connect real credentials or bindings here.
import { prepareSignalPublication, sha256Hex, signalByteLimit } from "./research-publication.mjs";
import { readGithubKeys } from "./github-keys.mjs";
import { verifyGithubJob } from "./github-oidc.mjs";
import { readJobMetadata } from "./github-metadata-reader-v0-2.mjs";
import { checkJobMetadata } from "./github-metadata.mjs";
import { confirmedManualScope, processingSlot, readCoordinatorInputApproval } from "./manual-dispatch.mjs";
export { processingSlot };
import { claimJobSlot, readJobR2Ceilings, R2_READBACK_ROWS } from "./d1-job-claim.mjs";


const repository = "qookey109-pixel/crypto-autopilot";
const repositoryId = "1336841226";
const scheduledWriters = new Map([
  ["crypto-autopilot:research-signal-layer-v0-2", {
    workflowId: "340924790", file: "research-signal-layer-v0-2.yml", job: "collect",
    minuteOfDay: 2 * 60 + 17, sundayOnly: false,
  }],
  ["crypto-autopilot:binance-usdm-detailed-training-v0-1", {
    workflowId: "340899183", file: "binance-usdm-detailed-training-v0-1.yml", job: "train",
    minuteOfDay: 4 * 60 + 37, sundayOnly: true,
  }],
]);

export function processingSlotForJob(policy, now, after, createdAt) {
  if (typeof policy?.writerId !== "string" || typeof policy.workflowRef !== "string") return null;
  // Preserve the generic synthetic Paper fixture. This path cannot select
  // a project writer, repository or project workflow reference.
  if (policy.repository !== repository && policy.repositoryId !== repositoryId &&
      !policy.writerId.startsWith("crypto-autopilot:") &&
      !policy.workflowRef.startsWith(repository + "/")) return processingSlot(now, after);

  const writer = scheduledWriters.get(policy.writerId);
  if (!writer || policy.repository !== repository || policy.repositoryId !== repositoryId ||
      policy.workflowId !== writer.workflowId || policy.jobName !== writer.job) return null;
  const path = ".github/workflows/" + writer.file;
  if (policy.workflowPath !== path || policy.workflowRef !== repository + "/" + path + "@refs/heads/main" ||
      policy.workflowSha !== policy.sha) return null;
  if (!Number.isSafeInteger(now) || !Number.isSafeInteger(after) || after < now || now < 0) return null;
  const dayStart = now - now % 86400000;
  if (writer.sundayOnly && new Date(dayStart).getUTCDay() !== 0) return null;
  const slot = dayStart + writer.minuteOfDay * 60000;
  // GitHub exposes creation time, not the intended cron occurrence. Admit
  // only work created and processed inside the same fresh window.
  const created = Date.parse(createdAt);
  return Number.isSafeInteger(created) && slot <= created && created <= now &&
    slot <= now && after - slot <= 600000 ? slot : null;
}

export function admitScheduledJob(options) {
  return admitJob("schedule", options);
}

export function admitScheduledSignalPublication({ publication, ...options } = {}) {
  if (options.enabled !== true) return Promise.resolve({ status: "DISABLED" });
  if (options.workload !== undefined || !options.r2Boundary?.signalBucket)
    return Promise.resolve({ status: "INVALID" });
  let prepared;
  try { prepared = prepareSignalPublication(publication, options.clock); }
  catch { return Promise.resolve({ status: "INVALID" }); }
  return admitJob("schedule", { ...options, workload: prepared.publish }, prepared.byteCount);
}

export function admitManualJob(options) {
  return admitJob("workflow_dispatch", options);
}

async function admitJob(event, { enabled = false, policy, token, githubToken, fetcher, db, clock, reserve, readDispatch, workload, r2Boundary } = {}, publicationBytes = null) {
  if (enabled !== true) return { status: "DISABLED" };
  try {
    if (!policy || typeof clock !== "function" || typeof reserve !== "function") return { status: "INVALID" };
    const fixed = structuredClone(policy);
    if (typeof fixed.writerId !== "string" ||
        !/^[a-z0-9][a-z0-9:._/-]{0,127}$/.test(fixed.writerId)) return { status: "INVALID" };
    // Values are synthetic upper bounds. Real ceilings must be independently
    // measured, account-scoped, server-owned and prepaid before any access.
    // Four written rows is a fixture floor for the table and three indexes;
    // it is not an upper bound or a substitute for real D1 calibration.
    const costs = fixed.admissionCosts;
    const coordinator = event === "workflow_dispatch" && fixed.writerId === "crypto-autopilot:live-paper-run-coordinator-v0-1";
    const deliver = workload !== undefined;
    const native = r2Boundary?.signalBucket !== undefined;
    if (native && (!deliver || event !== "schedule" || fixed.writerId !== "crypto-autopilot:research-signal-layer-v0-2" ||
        typeof r2Boundary.signalBucket?.get !== "function" || typeof r2Boundary.signalBucket?.put !== "function" ||
        r2Boundary.sendOnce !== undefined)) return { status: "INVALID" };
    if (deliver && (typeof workload !== "function" || typeof r2Boundary?.allow !== "function" ||
        (!native && typeof r2Boundary.sendOnce !== "function") || fixed.repository !== repository ||
        fixed.repositoryId !== repositoryId || !fixed.writerId.startsWith("crypto-autopilot:")))
      return { status: "INVALID" };
    const boundary = deliver ? Object.freeze({
      allow: r2Boundary.allow.bind(r2Boundary),
      signalBucket: native ? r2Boundary.signalBucket : null,
      sendOnce: native ? null : r2Boundary.sendOnce.bind(r2Boundary),
    }) : null;
    const minimum = { workerRequests: 1, githubRequests: coordinator ? 5 : 4, d1Queries: deliver ? 2 : 1,
      d1RowsRead: deliver ? 32 + R2_READBACK_ROWS : 1, d1RowsWritten: deliver ? 9 : 4, d1StorageBytes: 1 };
    if (!costs || typeof costs !== "object" || Array.isArray(costs) ||
        Object.keys(costs).length !== Object.keys(minimum).length ||
        Object.entries(minimum).some(([key, min]) =>
          !Number.isSafeInteger(costs[key]) || costs[key] < min)) return { status: "INVALID" };
    if (!Number.isSafeInteger(fixed.databaseBytesBefore) || fixed.databaseBytesBefore < 0 ||
        !Number.isSafeInteger(fixed.databaseBytesBefore + costs.d1StorageBytes)) return { status: "INVALID" };
    if (await reserve(Object.freeze({ ...costs })) !== true) return { status: "BUDGET_BLOCKED" };
    const now = clock();
    if (!Number.isSafeInteger(now)) return { status: "INVALID" };
    const identity = await verifyGithubJob(token, {
      enabled: true, policy: fixed, now: Math.floor(now / 1000),
      fetchKeys: () => readGithubKeys({ enabled: true, fetcher }),
    });
    if (!identity || identity.eventName !== event) return { status: "IDENTITY_BLOCKED" };
    const metadata = await readJobMetadata({
      enabled: true, repository: fixed.repository, identity, token: githubToken, fetcher,
    });
    const after = clock();
    if (!metadata || metadata.main?.commit?.sha !== fixed.sha || !Number.isSafeInteger(after) || Math.floor(after / 1000) >= identity.expiresAt ||
        !checkJobMetadata(identity, metadata.run, metadata.job,
          { ...fixed, allowedEvents: [event] }, after)) return { status: "IDENTITY_BLOCKED" };
    // Processing time only; never claim to know the scheduler's nominal slot.
    const manual = event === "workflow_dispatch";
    const slotAt = end => manual ? processingSlot(now, end) : processingSlotForJob(fixed, now, end, metadata.run.created_at);
    const slot = slotAt(after);
    if (slot === null) return { status: "SLOT_BLOCKED" };
    if (manual && typeof readDispatch !== "function") return { status: "DISPATCH_SCOPE_BLOCKED" };
    const receipt = manual ? await readDispatch(identity.runId) : null;
    const approvedBlobSha = coordinator && receipt
      ? await readCoordinatorInputApproval(fetcher, fixed.sha, fixed.approvedInputs?.input_path) : null;
    const scope = manual ? confirmedManualScope(fixed, identity, metadata.run.created_at, slot, now, receipt, approvedBlobSha) : null;
    if (manual && !scope) return { status: "DISPATCH_SCOPE_BLOCKED" };
    if (scope && JSON.stringify(scope).length > costs.d1StorageBytes) return { status: "BUDGET_BLOCKED" };
    const claimTime = manual ? clock() : after;
    if (!Number.isSafeInteger(claimTime) || claimTime < after || slotAt(claimTime) !== slot ||
        Math.floor(claimTime / 1000) >= identity.expiresAt) return { status: "SLOT_BLOCKED" };
    const slotId = "slot:" + slot;
    const claim = { repositoryId: identity.repositoryId, runId: identity.runId,
      attempt: "1", checkRunId: identity.checkRunId, writerId: fixed.writerId, slotId, operationScope: scope, observedAtMs: claimTime };
    const maxDatabaseBytes = fixed.databaseBytesBefore + costs.d1StorageBytes;
    const status = await claimJobSlot(db, claim, { enabled: true,
      limits: { rowsRead: costs.d1RowsRead - (deliver ? R2_READBACK_ROWS : 0),
        rowsWritten: costs.d1RowsWritten, maxDatabaseBytes } });
    if (status !== "CLAIMED") return { status };
    // A commit can succeed after identity or processing-window expiry.
    // Keep the consumed claim and require review; never release work.
    const finished = clock();
    if (!Number.isSafeInteger(finished) || finished < claimTime || Math.floor(finished / 1000) >= identity.expiresAt ||
        slotAt(finished) !== slot) return { status: "REVIEW_REQUIRED" };
    if (deliver) {
      let latest = finished;
      const fresh = () => {
        const at = clock();
        if (!Number.isSafeInteger(at) || at < latest || slotAt(at) !== slot ||
            Math.floor(at / 1000) >= identity.expiresAt) throw Error("R2 job expired");
        latest = at;
      };
      const context = Object.freeze({ repositoryId, writerId: fixed.writerId, runId: identity.runId,
        checkRunId: identity.checkRunId, slotId, sourceSha: fixed.sha,
        operationScopeJson: scope ? JSON.stringify(scope) : null });
      let caps;
      try {
        fresh();
        if (boundary.allow(context, "ReadReservation", null, 0) !== true)
          throw Error("Reservation read blocked");
        fresh();
        caps = await readJobR2Ceilings(db, claim, maxDatabaseBytes);
      } catch {
        return { status: "REVIEW_REQUIRED", slotId, reason: "R2_RESERVATION_READBACK_UNVERIFIED",
          attemptedR2: { r2_class_a: 0, r2_class_b: 0, r2_new_bytes: 0 } };
      }
      return await runReservedR2({ caps, context, scope, fresh, workload, boundary, publicationBytes });
    }
    return manual ? { status, slotId, operationScope: scope } : { status, slotId };
  } catch { return { status: "REVIEW_REQUIRED" }; }
}

const signalPointer = "research/signal-layer/v0-2/latest.json";
const quotedEtag = /^"[!#-~]{1,128}"$/;

async function readSignalObject(bucket, key) {
  // Limit bytes at the source as well as checking the full object's size.
  const object = await bucket.get(key, { range: { offset: 0, length: signalByteLimit } });
  if (object === null) return null;
  if (object.key !== key || !Number.isSafeInteger(object.size) || object.size <= 0 ||
      object.size > signalByteLimit || (typeof object.httpEtag !== "string" || !quotedEtag.test(object.httpEtag)) ||
      (object.range && (object.range.offset !== 0 || object.range.length !== object.size)) ||
      !/^[0-9a-f]{64}$/.test(object.customMetadata?.sha256)) {
    await object.body?.cancel();
    throw Error("Invalid signal read receipt");
  }
  const bytes = new Uint8Array(await object.arrayBuffer());
  if (bytes.length !== object.size || await sha256Hex(bytes) !== object.customMetadata.sha256)
    throw Error("Unverified signal readback");
  return { bytes, etag: object.httpEtag, sha256: object.customMetadata.sha256 };
}

async function writeSignalObject(bucket, key, bytes, options) {
  const receipt = await bucket.put(key, bytes, options);
  if (!receipt || receipt.key !== key || receipt.size !== bytes.length || typeof receipt.httpEtag !== "string" || !quotedEtag.test(receipt.httpEtag))
    throw Error("Unconfirmed conditional signal write");
  return { etag: receipt.httpEtag };
}

async function runReservedR2({ caps, context, scope, fresh, workload, boundary, publicationBytes }) {
  const used = { r2_class_a: 0, r2_class_b: 0, r2_new_bytes: 0 };
  let open = true, pending = null, failed = false;
  let stage = "R2_WORKLOAD";
  // undefined means unread; null means a verified missing pointer in this invocation.
  let observedPointer;
  const attempt = async (operation, key, body, condition) => {
    try {
      stage = "R2_FRESHNESS";
      fresh();
      stage = "R2_OPERATION_SCOPE";
      if (!open || failed || typeof key !== "string" || !key || key.length > 1024)
        throw Error("R2 request unavailable");
      const put = operation === "PutObject";
      if (!["GetObject", "ListObjectsV2", "PutObject"].includes(operation) ||
          (put ? !(body instanceof Uint8Array) : body !== undefined) ||
          (put && scope?.inputs?.repair_missing_result_seals === false))
        throw Error("R2 operation outside scope");
      // Preserve the caller's conditional write through authorization and
      // transport. A missing condition could otherwise overwrite an existing object.
      let precondition = null;
      if (put) {
        if (!condition || typeof condition !== "object" || Object.keys(condition).length !== 1)
          throw Error("R2 write condition required");
        const [field] = Object.keys(condition);
        const value = condition[field];
        if (!(field === "IfNoneMatch" && value === "*" ||
              field === "IfMatch" && typeof value === "string" && quotedEtag.test(value)))
          throw Error("R2 write condition invalid");
        precondition = Object.freeze({ [field]: value });
      } else if (condition !== undefined) throw Error("unexpected R2 read condition");
      if (context.writerId === "crypto-autopilot:research-signal-layer-v0-2") {
        const root = "research/signal-layer/v0-2";
        const run = root + "/runs/run=github-" + context.runId + "-1";
        const immutable = key === run + "/signals.json" || key === run + "/manifest.json";
        if (operation === "ListObjectsV2" || (!immutable && key !== root + "/latest.json") ||
            (put && immutable && precondition.IfNoneMatch !== "*"))
          throw Error("outside admitted signal publication");
      }
      const metric = operation === "GetObject" ? "r2_class_b" : "r2_class_a";
      const size = put ? body.byteLength : 0;
      stage = "R2_BUDGET_OR_HEADROOM";
      if (used[metric] >= caps[metric] || size > caps.r2_new_bytes - used.r2_new_bytes)
        throw Error("R2 budget exhausted");
      const payload = put ? new Uint8Array(body) : undefined;
      if (failed || (put && payload.byteLength !== size)) throw Error("R2 request changed");
      let options;
      if (put && boundary.signalBucket) {
        if (size === 0 || size > signalByteLimit) throw Error("Invalid publication size");
        if (key === signalPointer && (observedPointer === undefined ||
            (observedPointer === null ? precondition.IfNoneMatch !== "*" : precondition.IfMatch !== observedPointer)))
          throw Error("Pointer condition differs from observed version");
        options = {
          onlyIf: precondition.IfMatch === undefined
            ? new Headers({ "If-None-Match": "*" }) : new Headers({ "If-Match": precondition.IfMatch }),
          httpMetadata: { contentType: "application/json" },
          customMetadata: { sha256: await sha256Hex(payload), provider: "public_research", version: "v0.2" },
        };
      }
      // Hashing can yield control. Check the live policy and time at the binding call.
      fresh();
      if (!open || failed || boundary.allow(context, operation, key, size, precondition) !== true)
        throw Error("R2 budget or scope blocked");
      fresh();
      if (put && key === signalPointer) observedPointer = undefined;
      used[metric]++;
      used.r2_new_bytes += size;
      // The server-owned transport must perform at most one physical attempt.
      // A failed or ambiguous response retains both this debit and the slot.
      stage = "R2_TRANSPORT";
      let response;
      if (!boundary.signalBucket) {
        response = await boundary.sendOnce(context, operation, key, payload, precondition);
      } else if (put) {
        response = await writeSignalObject(boundary.signalBucket, key, payload, options);
      } else {
        response = await readSignalObject(boundary.signalBucket, key);
        if (key === signalPointer) observedPointer = response?.etag ?? null;
      }
      if (!failed) {
        stage = "R2_FRESHNESS";
        fresh();
        stage = "R2_WORKLOAD";
      }
      return response;
    } catch (error) {
      failed = true;
      throw error;
    }
  };
  const send = (operation, key, body, condition) => {
    if (!open || pending || failed) {
      if (!failed) stage = "R2_DELIVERY_CLOSED_OR_CONCURRENT";
      failed = true;
      throw Error("R2 request unavailable");
    }
    let settle;
    pending = new Promise(resolve => { settle = resolve; });
    const result = attempt(operation, key, body, condition).finally(() => { pending = null; settle(); });
    // The enclosing workload can exit before an attempted send settles.
    result.catch(() => {});
    return result;
  };
  try {
    fresh();
    if (publicationBytes !== null && (caps.r2_class_a < 3 || caps.r2_class_b < 6 || caps.r2_new_bytes < publicationBytes)) {
      stage = "R2_PUBLICATION_ENVELOPE";
      throw Error("Reservation cannot cover one complete publication");
    }
    if (await workload(send, context) !== "COMPLETED") failed = true;
    if (pending) { failed = true; stage = "R2_DELIVERY_UNFINISHED"; }
  } catch { failed = true; }
  finally { open = false; }
  if (pending) {
    try { await pending; } catch { failed = true; }
  }
  try {
    fresh();
    if (!failed && boundary.allow(context, "CompleteReservation", null, 0) !== true) {
      failed = true;
      stage = "R2_FINAL_HEADROOM";
    }
    fresh();
  } catch { failed = true; stage = "R2_FRESHNESS"; }
  return { status: failed ? "REVIEW_REQUIRED" : "R2_DELIVERY_COMPLETED", ...(failed ? { reason: stage } : {}),
    slotId: context.slotId, attemptedR2: used };
}
