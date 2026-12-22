const { test, beforeEach, afterEach, mock } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
require("../web/assets/js/live-market.js");

const relay = JSON.parse(fs.readFileSync("config/pionex_price_relay_v0_1.json", "utf8"));
const START = Date.parse("2026-12-22T09:00:00Z");
const answer = (rows, extra) => ({
  schema: "qookey-pionex-relay-v0.1", source: "PIONEX_PUBLIC_REST", authority: false, sourceTimeMs: Date.now(),
  columns: ["symbol", "last", "open24h", "high24h", "low24h", "turnover24hUsdt", "timeMs"], markets: rows, ...extra,
});
const BTC = ["BTC_USDT_PERP", 125, 100, 130, 90, 5000, START];
const NAMED = ["币安人生_USDT_PERP", 2, null, null, null, 9000, START];

let client;
let latest;
let calls;
let respond;
let storage;
// Small steps with a pause in between, so a finished request can plan the next one.
async function tick(ms) {
  for (let left = ms; left > 0; left -= 1_000) {
    mock.timers.tick(Math.min(left, 1_000));
    for (let i = 0; i < 12; i += 1) await Promise.resolve();
  }
}
function setHidden(hidden) {
  document.hidden = hidden;
  document.dispatchEvent(new Event("visibilitychange"));
}
function begin() {
  client = globalThis.QookeyLiveMarket.start({ onUpdate: snapshot => { latest = snapshot; } });
}

beforeEach(() => {
  mock.timers.enable({ apis: ["setTimeout", "setInterval", "Date"], now: START });
  calls = [];
  storage = new Map();
  respond = () => ({ ok: true, status: 200, json: async () => answer([BTC, NAMED]) });
  mock.method(globalThis, "fetch", async (...args) => { calls.push(args); return respond(); });
  globalThis.window = new EventTarget();
  globalThis.document = Object.assign(new EventTarget(), { hidden: false });
  Object.defineProperty(globalThis, "navigator", { value: { onLine: true }, configurable: true, writable: true });
  Object.defineProperty(globalThis, "localStorage", {
    value: { getItem: key => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, value) },
    configurable: true, writable: true,
  });
});
afterEach(() => {
  client?.stop();
  client = undefined;
  mock.timers.reset();
  mock.restoreAll();
});

test("reads all pairs from the reviewed relay path without credentials", async () => {
  begin();
  assert.equal(latest.status, "CONNECTING");
  assert.deepEqual(latest.markets, []);
  await tick(1_000);
  assert.equal(new URL(calls[0][0]).pathname, relay.path);
  assert.equal(calls[0][1].credentials, "omit");
  assert.equal(latest.status, "LIVE");
  assert.equal(latest.authority, false);
  assert.deepEqual(latest.markets.map(market => market.symbol), ["币安人生_USDT_PERP", "BTC_USDT_PERP"]);
  assert.equal(latest.markets[1].change24hPct, 25);
  assert.equal(latest.markets[0].change24hPct, null);
});

test("asks every ten seconds, then once a minute after the daily share", async () => {
  begin();
  await tick(60_000);
  assert.equal(calls.length, 6);
  storage.set("qookey-live-market-requests-v1", JSON.stringify({ day: "2026-12-22", count: 4_000 }));
  await tick(300_000);
  assert.ok(calls.length >= 10 && calls.length <= 12, String(calls.length));
  assert.equal(latest.status, "LIVE");
  client.stop();
  storage.set("qookey-live-market-requests-v1", JSON.stringify({ day: "2026-12-21", count: 9_000 }));
  begin();
  const before = calls.length;
  await tick(60_000);
  assert.equal(calls.length - before, 6);
});

test("counts requests when the browser blocks storage", async () => {
  localStorage.getItem = localStorage.setItem = () => { throw new Error("blocked"); };
  begin();
  await tick(30_000);
  assert.equal(calls.length, 3);
  assert.equal(latest.status, "LIVE");
});

test("makes no request in a hidden tab or offline", async () => {
  begin();
  await tick(1_000);
  setHidden(true);
  assert.equal(latest.status, "PAUSED");
  await tick(600_000);
  assert.equal(calls.length, 1);
  setHidden(false);
  await tick(1_000);
  assert.equal(calls.length, 2);
  navigator.onLine = false;
  window.dispatchEvent(new Event("offline"));
  assert.equal(latest.status, "OFFLINE");
  await tick(600_000);
  assert.equal(calls.length, 2);
});

test("backs off after failures and keeps the old price marked as old", async () => {
  begin();
  await tick(1_000);
  const shown = latest.sourceTimeMs;
  respond = () => ({ ok: false, status: 503 });
  await tick(10_000);
  assert.equal(calls.length, 2);
  await tick(28_000);
  assert.equal(calls.length, 2);
  await tick(3_000);
  assert.equal(calls.length, 3);
  assert.equal(latest.status, "UNAVAILABLE");
  assert.equal(latest.sourceTimeMs, shown);
  assert.equal(latest.markets.length, 2);
  await tick(600_000);
  assert.ok(calls.length <= 6, String(calls.length));
  respond = () => ({ ok: true, status: 200, json: async () => answer([BTC]) });
  await tick(300_000);
  assert.equal(latest.status, "LIVE");
});

test("does not present an unchanged Pionex answer as new", async () => {
  respond = () => ({ ok: true, status: 200, json: async () => answer([BTC], { sourceTimeMs: START }) });
  begin();
  await tick(40_000);
  assert.ok(calls.length > 3);
  assert.equal(latest.status, "STALE");
});

test("rejects an answer with an unexpected format", async () => {
  for (const bad of [null, answer([]), answer([BTC], { authority: true }), answer([BTC], { source: "OTHER" }),
    answer([BTC], { columns: ["symbol"] }), answer([["<b>_USDT_PERP", 1, 1, 1, 1, 1, START]]),
    answer([["BTC_USDT_PERP", "1", 1, 1, 1, 1, START]])]) {
    respond = () => ({ ok: true, status: 200, json: async () => bad });
    begin();
    await tick(1_000);
    assert.deepEqual(latest.markets, []);
    assert.equal(latest.sourceTimeMs, null);
    client.stop();
  }
});

test("stops completely", async () => {
  begin();
  await tick(1_000);
  client.stop();
  latest = null;
  setHidden(false);
  await tick(600_000);
  assert.equal(calls.length, 1);
  assert.equal(latest, null);
});
