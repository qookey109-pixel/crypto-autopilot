import { afterEach, beforeEach, mock, test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import relay from "../../workers/pionex-relay/index.mjs";

const scope = JSON.parse(readFileSync("config/pionex_price_relay_v0_2.json", "utf8"));
const overview = JSON.parse(readFileSync("config/market_overview_v0_1.json", "utf8"));
const wrangler = JSON.parse(readFileSync("workers/pionex-relay/wrangler.jsonc", "utf8"));
const upgrade = { Origin: scope.allowed_origin, Upgrade: "websocket" };

let calls;
let answer;
const ask = (path = scope.path, headers = upgrade, method = "GET") =>
  relay.fetch(new Request(`https://relay.example${path}`, { method, headers }));

beforeEach(() => {
  calls = [];
  // Node's Response cannot carry status 101, so a plain object stands in for it.
  answer = () => ({ status: 101, webSocket: {} });
  mock.method(globalThis, "fetch", async (...args) => { calls.push(args); return answer(); });
});
afterEach(() => mock.restoreAll());

test("joins the dashboard to the one reviewed public stream", async () => {
  const joined = answer();
  answer = () => joined;
  assert.equal(await ask(), joined);
  assert.equal(calls.length, scope.limits.pionex_connections_per_relay_request);
  // Only the upgrade goes to Pionex: no origin, cookie or address of the visitor.
  assert.deepEqual(calls[0], [scope.source, { headers: { Upgrade: "websocket" } }]);
});

test("reports a refusal or an unreachable source without trying again", async () => {
  for (const status of [200, 403, 429, 500]) {
    answer = () => new Response("", { status });
    const response = await ask();
    assert.equal(response.status, 503);
    assert.deepEqual(await response.json(), { error: `PIONEX_HTTP_${status}` });
  }
  answer = () => { throw new TypeError("network"); };
  assert.deepEqual(await (await ask()).json(), { error: "PIONEX_UNREACHABLE" });
  assert.equal(calls.length, 5);
});

test("answers other sites, paths and methods without asking Pionex", async () => {
  assert.equal((await ask(scope.path, { ...upgrade, Origin: "https://example.com" })).status, 403);
  assert.equal((await ask(scope.path, { Upgrade: "websocket" })).status, 403);
  assert.equal((await ask(scope.path, { Origin: scope.allowed_origin })).status, 426);
  assert.equal((await ask("/v1/pionex/usdt-perp")).status, 404);
  assert.equal((await ask(scope.path, upgrade, "POST")).status, 405);
  assert.equal((await ask("/")).status, 200);
  assert.equal(calls.length, 0);
});

const totals = {
  coins_count: 14000, total_mcap: "1210000000000.5", total_volume: "61000000000.25",
  btc_d: "55.61", eth_d: "9.40", mcap_change: "-1.25", volume_change: "12.5",
};
const mood = { value: "24", value_classification: "Extreme Fear", timestamp: "1797897600", time_until_update: "100" };
const sources = ({ first = Response.json({ data: totals }), second = Response.json({ data: [mood] }) } = {}) => {
  answer = () => {
    const source = calls.at(-1)[0];
    const body = { [overview.sources.totals]: first, [overview.sources.mood]: second }[source];
    if (body instanceof Error) throw body;
    return body;
  };
};
const market = () => ask(overview.path, { Origin: overview.allowed_origin });

test("reads the market from the two reviewed sources and lets Cloudflare keep the answer", async () => {
  sources();
  const response = await market();
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("Access-Control-Allow-Origin"), overview.allowed_origin);
  assert.equal(response.headers.get("Cache-Control"), `public, max-age=${overview.limits.cache_seconds}`);
  assert.equal(wrangler.cache.enabled, true);
  const { readAtMs, ...figures } = await response.json();
  assert.ok(Math.abs(Date.now() - readAtMs) < 5_000);
  assert.deepEqual(figures, {
    schema: "qookey-market-overview-v0.1",
    totals: { marketCapUsd: 1210000000000.5, marketCapChangePct: -1.25, volumeUsd: 61000000000.25,
      volumeChangePct: 12.5, btcPct: 55.61, ethPct: 9.4 },
    mood: { value: 24, label: "Extreme Fear", atMs: 1797897600000 },
  });
  assert.equal(calls.length, overview.limits.source_requests_per_worker_run);
  sources({ first: Response.json([totals]) });
  assert.deepEqual((await (await market()).json()).totals, figures.totals);
  // Nothing about the reader goes to the sources.
  for (const [, { headers }] of calls) assert.deepEqual(headers, { Accept: "application/json" });
});

test("passes on one half when the other source fails or sends a figure that cannot be true", async () => {
  mock.method(console, "error", () => {});
  for (const first of [new TypeError("network"), new Response("", { status: 429 }), new Response("<html>"),
    Response.json([]), Response.json({}), Response.json({ data: { ...totals, btc_d: "155" } }),
    Response.json({ data: { ...totals, total_mcap: null } }),
    Response.json({ data: { ...totals, mcap_change: "" } })]) {
    sources({ first });
    const response = await market();
    assert.equal(response.status, 200);
    assert.equal(response.headers.get("Cache-Control"), "public, max-age=30");
    const body = await response.json();
    assert.equal(body.totals, null);
    assert.equal(body.mood.value, 24);
  }
  sources({ second: Response.json({ data: [{ ...mood, value_classification: "<b>" }] }) });
  assert.equal((await (await market()).json()).mood, null);
});

test("keeps no failure and no refusal in the cache", async () => {
  mock.method(console, "error", () => {});
  sources({ first: new TypeError("network"), second: new TypeError("network") });
  const answers = [await market(), await ask(overview.path, {}), await ask(overview.path, { Origin: "https://example.com" }),
    await ask("/nothing"), await ask("/"), await ask(scope.path, { Origin: scope.allowed_origin })];
  assert.deepEqual(answers.map(({ status }) => status), [503, 403, 403, 404, 200, 426]);
  for (const response of answers) assert.equal(response.headers.get("Cache-Control"), "no-store");
});
