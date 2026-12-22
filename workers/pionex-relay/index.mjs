// Read-only relay for one public Pionex endpoint. Pionex does not serve its prices
// to pages on other sites, so the dashboard reads them here. One request returns
// every USDT perpetual pair. No key, account, order or storage is reachable.
const SOURCE = "https://api.pionex.com/api/v1/market/tickers?type=PERP";
const PATH = "/v1/pionex/usdt-perp";
const SITE = "https://qookey109-pixel.github.io";
const FRESH_MS = 10_000;
const TIMEOUT_MS = 8_000;
const FAILURE_PAUSE_MS = 30_000;
const LIMITED_PAUSE_MS = 120_000;
// Some Pionex pairs have Chinese names.
const SYMBOL = /^[\p{L}\p{N}]{1,30}_USDT_PERP$/u;

// Kept per isolate, so visitors at the same time share one Pionex request.
let snapshot = null;
let failure = null;

const positive = value => {
  const parsed = typeof value === "string" && value.trim() ? Number(value) : NaN;
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
};

export function compact(payload) {
  const rows = payload?.data?.tickers;
  if (payload?.result !== true || !Number.isSafeInteger(payload.timestamp) || !Array.isArray(rows)) return null;
  const markets = [];
  for (const row of rows) {
    const last = positive(row?.close);
    if (!SYMBOL.test(row?.symbol) || last === null || !Number.isSafeInteger(row.time)) continue;
    markets.push([row.symbol, last, positive(row.open), positive(row.high), positive(row.low), positive(row.amount), row.time]);
  }
  if (!markets.length) return null;
  return JSON.stringify({
    schema: "qookey-pionex-relay-v0.1",
    source: "PIONEX_PUBLIC_REST",
    authority: false,
    sourceTimeMs: payload.timestamp,
    columns: ["symbol", "last", "open24h", "high24h", "low24h", "turnover24hUsdt", "timeMs"],
    markets
  });
}

async function read(now) {
  if (snapshot && now - snapshot.at < FRESH_MS) return { body: snapshot.body };
  if (failure && now < failure.until) return { error: failure.error };
  let error;
  let pause = FAILURE_PAUSE_MS;
  try {
    const response = await fetch(SOURCE, {
      headers: { Accept: "application/json" }, signal: AbortSignal.timeout(TIMEOUT_MS)
    });
    if (response.ok) {
      const body = compact(await response.json());
      if (body) {
        snapshot = { body, at: now };
        failure = null;
        return { body };
      }
      error = "PIONEX_FORMAT";
    } else {
      error = `PIONEX_HTTP_${response.status}`;
      if (response.status === 403 || response.status === 429) pause = LIMITED_PAUSE_MS;
    }
  } catch {
    error = "PIONEX_UNREACHABLE";
  }
  failure = { error, until: now + pause };
  return { error };
}

export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (request.method !== "GET") return new Response("Method not allowed", { status: 405, headers: { Allow: "GET" } });
    if (url.pathname === "/") return new Response("Qookey Pionex price relay is running.");
    if (url.pathname !== PATH) return new Response("Not found", { status: 404 });
    if (request.headers.get("Origin") !== SITE) return new Response("Only the dashboard can read this.", { status: 403 });

    const { body, error } = await read(Date.now());
    return new Response(body ?? JSON.stringify({ error }), {
      status: body ? 200 : 503,
      headers: {
        "Access-Control-Allow-Origin": SITE,
        "Cache-Control": "no-store",
        "Content-Type": "application/json; charset=utf-8",
        Vary: "Origin",
        "X-Content-Type-Options": "nosniff"
      }
    });
  }
};
