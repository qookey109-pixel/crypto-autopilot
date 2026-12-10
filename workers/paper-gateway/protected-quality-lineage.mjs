// Preparation only. Not a deployed gateway, identity verifier, or D1 binding.
const ROOT = "research/signal-layer/v0-2";
const WRITER = "crypto-autopilot:research-signal-quality-v0-1";
const CAP = 270336;
const HEX = /^[0-9a-f]{64}$/;
const RUN = /^github-[1-9][0-9]{0,19}-1$/;
const DECODE = new TextDecoder("utf-8", { fatal: true });

const digest = async (b) => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", b)),
  c => c.toString(16).padStart(2, "0")).join("");

export async function readProtectedQualityLineage(input = {}) {
  const { enabled, context, acquire, fresh, authorizeSend, readOnce } = input;
  const denied = (reason, chargedGetAttempts = 0) => ({ status: "BLOCKED", reason, chargedGetAttempts });
  if (enabled !== true) return denied("DISABLED");
  // Context must be supplied by a trusted holder, never an incoming client directly.
  if (context?.writerId !== WRITER || !RUN.test(context?.expectedRunId ?? "") ||
      typeof context?.jobId !== "string" || !/^\d{1,20}$/.test(context.jobId) ||
      typeof context?.slotId !== "string" || !/^slot:\d{1,16}$/.test(context.slotId) ||
      !/^[0-9a-f]{32}$/.test(context?.account ?? "") ||
      !/^[a-z0-9][a-z0-9-]{2,62}$/.test(context?.bucket ?? "") ||
      [acquire, fresh, authorizeSend, readOnce].some(f => typeof f !== "function"))
    return denied("INVALID_CONTEXT");
  const fixed = Object.freeze({
    writerId: context.writerId, expectedRunId: context.expectedRunId, jobId: context.jobId,
    slotId: context.slotId, account: context.account, bucket: context.bucket,
  });
  const key = ROOT + "/runs/run=" + fixed.expectedRunId;
  let spent = 0, bytes = 0;
  const same = (c) => c && Object.entries(fixed).every(([k, v]) => c[k] === v);
  const remaining = () => CAP - bytes;
  const time = () => { if (fresh(fixed) !== true) throw Error("expired"); };
  async function get(grant, objectKey, expected, limit) {
    time();
    if (limit <= 0) throw Error("bytes exhausted");
    const ticket = Object.freeze({ sequence: spent + 1, operation: "GetObject", key: objectKey, maxBytes: limit });
    if (await authorizeSend(grant, fixed, ticket) !== true) throw Error("denied");
    time();
    spent += 1; // The attempted transfer is charged even if its outcome is unknown.
    const value = await readOnce(fixed, ticket);
    time();
    if (!(value instanceof Uint8Array) || value.length === 0 || value.length > limit) throw Error("invalid body");
    if (expected !== undefined && await digest(value) !== expected) throw Error("hash mismatch");
    const doc = JSON.parse(DECODE.decode(value));
    bytes += value.length;
    return doc;
  }

  try {
    time();
    const grant = await acquire(fixed, Object.freeze({ classA: 0, classB: 3, writeBytes: 0 }));
    time();
    if (grant?.status !== "RESERVED" || !same(grant.binding) || grant.classB !== 3 ||
        grant.classA !== 0 || grant.writeBytes !== 0) return denied("GRANT_UNVERIFIED");
    const latest = await get(grant, ROOT + "/latest.json", undefined, Math.min(16384, remaining()));
    if (latest?.schema !== "research-signal-layer-latest-v0.2" || latest.run_id !== fixed.expectedRunId ||
        latest.manifest_key !== key + "/manifest.json" || !HEX.test(latest.manifest_sha256 ?? "")) throw Error("wrong pointer");
    const manifest = await get(grant, key + "/manifest.json", latest.manifest_sha256, Math.min(32768, remaining()));
    if (manifest?.schema !== "research-signal-layer-manifest-v0.2" || manifest.run_id !== fixed.expectedRunId ||
        manifest.payload_key !== key + "/signals.json" || !HEX.test(manifest.payload_sha256 ?? "") ||
        !Number.isSafeInteger(manifest.bytes) || manifest.bytes < 1 || manifest.bytes > remaining()) throw Error("wrong manifest");
    const prior = bytes;
    const data = await get(grant, key + "/signals.json", manifest.payload_sha256, manifest.bytes);
    if (bytes - prior !== manifest.bytes || data?.schema !== "research-signal-layer-run-v0.2" ||
        data.run_id !== fixed.expectedRunId || data.mode !== "RESEARCH_ONLY" ||
        data.generated_at_utc !== latest.generated_at_utc ||
        ["automatic_model_promotion", "direct_trade_trigger", "real_money_order", "live_trading"]
        .some(flag => data.authority?.[flag] !== false)) throw Error("wrong payload");
    time();
    return { status: "LINEAGE_READ_VERIFIED", chargedGetAttempts: spent, runId: fixed.expectedRunId };
  } catch {
    // Never replay a request or release the prepaid cap after an ambiguous acknowledgement.
    return denied("REVIEW_REQUIRED", spent);
  }
}
