import { afterEach, beforeEach, mock, test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const scope = JSON.parse(readFileSync("config/pionex_price_relay_v0_1.json", "utf8"));
const NOW = 1_800_000_000_000;
const ticker = (symbol, extra) => ({
  symbol, time: NOW - 5, open: "100", close: "110", high: "120", low: "90", volume: "3", amount: "330", count: 2, ...extra,
});
const payload = (...tickers) => ({ result: true, timestamp: NOW, data: { tickers } });

let relay;
let calls;
let answer;
let version = 0;
const ask = (path = scope.path, init = {}) => relay.fetch(new Request(`https://relay.example${path}`, {
  headers: { Origin: scope.allowed_origin }, ...init,
}));

beforeEach(async () => {
  mock.timers.enable({ apis: ["Date"], now: NOW });
  calls = [];
  answer = () => Response.json(payload(ticker("BTC_USDT_PERP")));
  mock.method(globalThis, "fetch", async (...args) => { calls.push(args); return answer(); });
  // A new query string gives each test an empty relay memory.
  relay = (await import(`../../workers/pionex-relay/index.mjs?${version += 1}`)).default;
});
afterEach(() => {
  mock.timers.reset();
  mock.restoreAll();
});

test("returns every USDT perpetual pair from one reviewed public request", async () => {
  const symbols = Array.from({ length: 600 }, (_, index) => `C${index}_USDT_PERP`).concat("币安人生_USDT_PERP");
  answer = () => Response.json(payload(...symbols.map(symbol => ticker(symbol))));
  const response = await ask();
  const body = await response.json();
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("Access-Control-Allow-Origin"), scope.allowed_origin);
  assert.deepEqual(body.markets.map(row => row[0]), symbols);
  assert.deepEqual(body.markets[0], ["C0_USDT_PERP", 110, 100, 120, 90, 330, NOW - 5]);
  assert.equal(body.columns.length, body.markets[0].length);
  assert.equal(body.sourceTimeMs, NOW);
  assert.equal(body.authority, false);
  assert.equal(calls.length, 1);
  assert.equal(calls[0][0], scope.source);
  assert.deepEqual(calls[0][1].headers, { Accept: "application/json" });
});

test("leaves out other quotes and rows without a usable price", async () => {
  answer = () => Response.json(payload(
    ticker("BTC_USDT_PERP", { open: "0" }), ticker("BTC_USD_PERP"), ticker("BTC_USDT"),
    ticker("ETH_USDT_PERP", { close: "" }), ticker("SOL_USDT_PERP", { time: "now" }), ticker("<b>_USDT_PERP"), null,
  ));
  const { markets } = await (await ask()).json();
  assert.deepEqual(markets, [["BTC_USDT_PERP", 110, null, 120, 90, 330, NOW - 5]]);
});

test("shares one Pionex request for ten seconds", async () => {
  await ask();
  mock.timers.tick(scope.limits.pionex_reuse_seconds * 1_000 - 1);
  await ask();
  assert.equal(calls.length, 1);
  mock.timers.tick(1);
  await ask();
  assert.equal(calls.length, 2);
});

test("pauses after a refusal instead of asking Pionex again", async () => {
  for (const [status, seconds] of [[500, 30], [429, 120], [403, 120]]) {
    const before = calls.length;
    answer = () => new Response("", { status });
    const response = await ask();
    assert.equal(response.status, 503);
    assert.deepEqual(await response.json(), { error: `PIONEX_HTTP_${status}` });
    mock.timers.tick(seconds * 1_000 - 1);
    assert.equal((await ask()).status, 503);
    assert.equal(calls.length, before + 1);
    mock.timers.tick(1);
  }
});

test("reports an unreachable source and an unknown format", async () => {
  answer = () => { throw new TypeError("network"); };
  assert.deepEqual(await (await ask()).json(), { error: "PIONEX_UNREACHABLE" });
  for (const body of [{ result: false }, payload(), { ...payload(ticker("BTC_USDT_PERP")), timestamp: null }]) {
    mock.timers.tick(30_000);
    answer = () => Response.json(body);
    assert.deepEqual(await (await ask()).json(), { error: "PIONEX_FORMAT" });
  }
});

test("answers other sites, paths and methods without asking Pionex", async () => {
  assert.equal((await ask(scope.path, { headers: { Origin: "https://example.com" } })).status, 403);
  assert.equal((await ask(scope.path, { headers: {} })).status, 403);
  assert.equal((await ask("/ws")).status, 404);
  assert.equal((await ask(scope.path, { method: "POST" })).status, 405);
  assert.equal((await ask("/")).status, 200);
  assert.equal(calls.length, 0);
});
