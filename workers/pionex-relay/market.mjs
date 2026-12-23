// Market-wide figures that Pionex does not have, read from two free public sources that need
// no key. Cloudflare keeps an answer for two minutes ("cache" in wrangler.jsonc), so more
// readers do not mean more requests to the sources.
export const TOTALS = "https://api.coinlore.net/api/v2/global/";
export const MOOD = "https://api.alternative.me/fng/?limit=1";
const FRESH_S = 120;
// Half an answer is asked for again sooner.
const PARTIAL_S = 30;
const MOODS = ["Extreme Fear", "Fear", "Neutral", "Greed", "Extreme Greed"];

const number = (value, low, high) => {
  const parsed = typeof value === "string" && value.trim() ? Number(value) : value;
  if (!Number.isFinite(parsed) || parsed < low || parsed > high) throw new Error("OUT_OF_RANGE");
  return parsed;
};

export function readTotals(body) {
  // CoinLore answers {"data": {...}}. Its older clients expect the same figures in a list.
  const row = Array.isArray(body) ? body[0] : body.data;
  return {
    marketCapUsd: number(row.total_mcap, 1e9, 1e15),
    marketCapChangePct: number(row.mcap_change, -100, 1000),
    volumeUsd: number(row.total_volume, 1e6, 1e15),
    volumeChangePct: number(row.volume_change, -100, 100_000),
    btcPct: number(row.btc_d, 0, 100),
    ethPct: number(row.eth_d, 0, 100)
  };
}

export function readMood(body) {
  const row = body.data[0];
  if (!MOODS.includes(row.value_classification)) throw new Error("UNKNOWN_LABEL");
  return { value: number(row.value, 0, 100), label: row.value_classification, atMs: number(row.timestamp, 1.5e9, 1e11) * 1000 };
}

async function read(source, parse) {
  try {
    const response = await fetch(source, { headers: { Accept: "application/json" }, signal: AbortSignal.timeout(8_000) });
    if (!response.ok) throw new Error(`HTTP_${response.status}`);
    return parse(await response.json());
  } catch (error) {
    // Cloudflare's log says which source failed. The reader sees that the figure is missing.
    console.error(new URL(source).hostname, error.message);
    return null;
  }
}

export async function market(site) {
  const [totals, mood] = await Promise.all([read(TOTALS, readTotals), read(MOOD, readMood)]);
  const none = !totals && !mood;
  const seconds = totals && mood ? FRESH_S : PARTIAL_S;
  return Response.json({ schema: "qookey-market-overview-v0.1", readAtMs: Date.now(), totals, mood }, {
    status: none ? 503 : 200,
    headers: {
      "Access-Control-Allow-Origin": site,
      "Cache-Control": none ? "no-store" : `public, max-age=${seconds}`
    }
  });
}
