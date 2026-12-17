// Receives the three byte buffers produced by the existing Python publisher.
// No binding, credential or network client is available to this module.
const root = "research/signal-layer/v0-2";
const pointer = root + "/latest.json";
export const signalByteLimit = 2500000;

export async function sha256Hex(bytes) {
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return Array.from(digest, value => value.toString(16).padStart(2, "0")).join("");
}

function json(bytes) {
  return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
}

// Keep the microseconds accepted by the Python publisher when ordering pointers.
function utcMicros(value) {
  const match = typeof value === "string" && /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?Z$/.exec(value);
  if (!match) throw Error("Invalid research timestamp");
  const ms = Date.parse(match[1] + "Z");
  if (!Number.isFinite(ms) || new Date(ms).toISOString().slice(0, 19) !== match[1])
    throw Error("Invalid research timestamp");
  return BigInt(ms) * 1000n + BigInt((match[2] ?? "").padEnd(6, "0"));
}

function validPointer(value) {
  const id = value?.run_id;
  return value?.schema === "research-signal-layer-latest-v0.2" && typeof id === "string" &&
    /^(?:[1-9]\d{0,19}|github-[1-9]\d{0,19}-[1-9]\d{0,9})$/.test(id) &&
    value.manifest_key === root + "/runs/run=" + id + "/manifest.json" &&
    typeof value.manifest_sha256 === "string" && /^[0-9a-f]{64}$/.test(value.manifest_sha256);
}

export function prepareSignalPublication(parts, clock) {
  if (!Array.isArray(parts) || parts.length !== 3 || typeof clock !== "function")
    throw Error("Expected three prepared publication objects");
  let byteCount = 0;
  const bytes = [];
  for (const part of parts) {
    if (!(part instanceof Uint8Array) || !part.length || part.length > signalByteLimit - byteCount)
      throw Error("Invalid publication length");
    byteCount += part.length;
    bytes.push(new Uint8Array(part));
  }
  async function publish(send, context) {
    const runId = "github-" + context.runId + "-1";
    const prefix = root + "/runs/run=" + runId;
    const keys = [prefix + "/signals.json", prefix + "/manifest.json", pointer];
    const [payload, manifest, latest] = bytes.map(json);
    const hashes = await Promise.all(bytes.map(sha256Hex));
    if (payload?.schema !== "research-signal-layer-run-v0.2" || payload.run_id !== runId ||
        payload.mode !== "RESEARCH_ONLY" || ["automatic_model_promotion", "direct_trade_trigger", "real_money_order", "live_trading"]
          .some(flag => payload.authority?.[flag] !== false) ||
        manifest?.schema !== "research-signal-layer-manifest-v0.2" || manifest.run_id !== runId ||
        manifest.payload_key !== keys[0] || manifest.bytes !== bytes[0].length || manifest.payload_sha256 !== hashes[0] ||
        !validPointer(latest) || latest.run_id !== runId || latest.manifest_sha256 !== hashes[1] ||
        latest.generated_at_utc !== payload.generated_at_utc) throw Error("Publication bytes do not bind to this run");
    const generated = utcMicros(latest.generated_at_utc);
    const now = clock();
    if (!Number.isSafeInteger(now) || generated > BigInt(now) * 1000n ||
        generated < BigInt(context.slotId.slice(5)) * 1000n) throw Error("Publication outside admitted slot");

    const previous = await send("GetObject", pointer);
    if (previous !== null) {
      const old = json(previous.bytes);
      if (!validPointer(old) || utcMicros(old.generated_at_utc) >= generated)
        throw Error("Earlier pointer unverified or not older");
    }
    for (let i = 0; i < keys.length; i++) {
      const immutable = i < 2;
      const existing = immutable ? await send("GetObject", keys[i]) : null;
      if (existing === null) {
        const condition = immutable || previous === null ? { IfNoneMatch: "*" } : { IfMatch: previous.etag };
        await send("PutObject", keys[i], bytes[i], condition);
      } else if (existing.sha256 !== hashes[i]) throw Error("Conflicting immutable research object");
      const check = await send("GetObject", keys[i]);
      if (!check || check.bytes.length !== bytes[i].length || check.sha256 !== hashes[i])
        throw Error("Publication readback failed");
    }
    return "COMPLETED";
  }
  return { byteCount, publish };
}
