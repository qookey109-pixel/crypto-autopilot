const { test, beforeEach, afterEach, mock } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
require("../web/assets/js/live-market.js");

const scope = JSON.parse(fs.readFileSync("config/live_market_view_v0_1.json", "utf8"));
const BTC = "BTCUSDT";
const ETH = "ETHUSDT";
const START = 1_800_000_000_000;

class FakeSocket extends EventTarget {
  static all = [];
  constructor(url) {
    super();
    this.url = url;
    this.sent = [];
    this.closed = false;
    FakeSocket.all.push(this);
  }
  send(text) {
    assert.equal(this.closed, false, "sent on a closed socket");
    this.sent.push(JSON.parse(text));
  }
  close() {
    this.closed = true;
  }
  push(message) {
    const data = typeof message === "string" ? message : JSON.stringify(message);
    this.dispatchEvent(new MessageEvent("message", { data }));
  }
  drop() {
    this.closed = true;
    this.dispatchEvent(new Event("close"));
  }
}

let client;
let latest;
const last = () => FakeSocket.all.at(-1);
const market = symbol => latest.markets.find(row => row.symbol === symbol);
// Small steps, because one large tick runs every callback at the final time.
const tick = ms => {
  for (let left = ms; left > 0; left -= 250) mock.timers.tick(Math.min(left, 250));
};
const ticker = (symbol, price, at, fields) => ({
  stream: `${symbol.toLowerCase()}@miniTicker`,
  data: { e: "24hrMiniTicker", E: at, s: symbol, c: price, o: "100", h: "300", l: "50", v: "1", q: "1", ...fields }
});
function start(symbols = [BTC, ETH]) {
  client = globalThis.QookeyLiveMarket.start({ symbols, onUpdate: snapshot => { latest = snapshot; } });
}
function setHidden(hidden) {
  globalThis.document.hidden = hidden;
  globalThis.document.dispatchEvent(new Event("visibilitychange"));
}
function setOnline(onLine) {
  globalThis.navigator.onLine = onLine;
  globalThis.window.dispatchEvent(new Event(onLine ? "online" : "offline"));
}

beforeEach(() => {
  mock.timers.enable({ apis: ["setTimeout", "setInterval", "Date"], now: START });
  FakeSocket.all = [];
  latest = null;
  globalThis.WebSocket = FakeSocket;
  globalThis.window = new EventTarget();
  globalThis.document = Object.assign(new EventTarget(), { hidden: false });
  Object.defineProperty(globalThis, "navigator", { value: { onLine: true }, configurable: true, writable: true });
});
afterEach(() => {
  client?.stop();
  client = undefined;
  mock.timers.reset();
});

test("opens only the reviewed public stream and sends nothing", () => {
  start();
  assert.equal(last().url, `${scope.endpoint}?streams=btcusdt@${scope.stream}/ethusdt@${scope.stream}`);
  last().push(ticker(BTC, "200", START));
  tick(5_000);
  assert.deepEqual(last().sent, []);
});

test("starts without prices and reports live values once they arrive", () => {
  start();
  assert.equal(latest.status, "CONNECTING");
  assert.equal(market(BTC).lastPrice, null);
  last().push(ticker(BTC, "125", START));
  tick(1_000);
  assert.equal(latest.status, "LIVE");
  assert.equal(latest.authority, false);
  assert.deepEqual(market(BTC), {
    symbol: BTC, lastPrice: 125, change24hPct: 25, high24h: 300, low24h: 50, eventAtMs: START
  });
  assert.equal(market(ETH).lastPrice, null);
});

test("keeps the newest price when messages are late or invalid", () => {
  start([BTC]);
  last().push(ticker(BTC, "200", START + 20));
  last().push(ticker(BTC, "90", START));
  for (const price of ["0", "-1", "", "abc", 300, null]) last().push(ticker(BTC, price, START + 100));
  last().push(ticker(BTC, "300", START + 100, { o: "0" }));
  last().push(ticker(BTC, "300", "later"));
  last().push(ticker(BTC, "300", START + 100, { e: "trade" }));
  last().push(ticker("DOGEUSDT", "1", START + 100));
  last().push("not json");
  last().push("null");
  last().push({ result: null, id: 1 });
  tick(1_000);
  assert.equal(market(BTC).lastPrice, 200);
  assert.equal(latest.markets.length, 1);
});

test("marks prices stale when no data follows, and invalid data does not refresh them", () => {
  start([BTC]);
  last().push(ticker(BTC, "200", START));
  tick(29_000);
  assert.equal(latest.status, "LIVE");
  last().push(ticker(BTC, "0", START + 29_000));
  tick(2_000);
  assert.equal(latest.status, "STALE");
  assert.equal(latest.receivedAtMs, START);
  assert.equal(market(BTC).lastPrice, 200);
});

test("replaces a silent connection and ignores the old one", () => {
  start([BTC]);
  const old = last();
  old.push(ticker(BTC, "200", START));
  tick(50_000);
  assert.equal(old.closed, true);
  assert.equal(FakeSocket.all.length, 2);
  old.push(ticker(BTC, "999", START + 60_000));
  tick(1_000);
  assert.equal(market(BTC).lastPrice, 200);
});

test("backs off when refused and reports that the source is unavailable", () => {
  start([BTC]);
  for (const wait of [2_000, 5_000, 15_000, 60_000, 300_000, 300_000]) {
    const attempts = FakeSocket.all.length;
    last().drop();
    tick(wait - 1);
    assert.equal(FakeSocket.all.length, attempts);
    tick(1);
    assert.equal(FakeSocket.all.length, attempts + 1);
  }
  assert.equal(latest.status, "UNAVAILABLE");
  last().push(ticker(BTC, "200", START));
  tick(1_000);
  assert.equal(latest.status, "LIVE");
});

test("closes in the background and resumes when visible", () => {
  start([BTC]);
  setHidden(true);
  tick(29_000);
  setHidden(false);
  tick(5_000);
  assert.equal(last().closed, false);
  last().push(ticker(BTC, "200", Date.now()));
  setHidden(true);
  tick(30_000);
  assert.equal(last().closed, true);
  assert.equal(latest.status, "PAUSED");
  tick(600_000);
  assert.equal(FakeSocket.all.length, 1);
  setHidden(false);
  assert.equal(FakeSocket.all.length, 2);
});

test("waits while offline and stops completely", () => {
  start([BTC]);
  setOnline(false);
  assert.equal(latest.status, "OFFLINE");
  tick(600_000);
  assert.equal(FakeSocket.all.length, 1);
  setOnline(true);
  assert.equal(FakeSocket.all.length, 2);
  client.stop();
  latest = null;
  tick(600_000);
  setHidden(true);
  setOnline(true);
  assert.equal(FakeSocket.all.length, 2);
  assert.equal(latest, null);
});

test("rejects symbols outside the USDT spot format", () => {
  for (const symbols of [[], ["BTC_USDT_PERP"], ["btcusdt"], ["BTCUSDT/ethusdt"], Array.from({ length: 11 }, (_, i) => `A${i}USDT`)]) {
    assert.throws(() => start(symbols));
  }
  assert.equal(FakeSocket.all.length, 0);
});
