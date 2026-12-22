const { test, beforeEach, afterEach, mock } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
require("../web/assets/js/live-market.js");

const scope = JSON.parse(fs.readFileSync("config/live_market_view_v0_1.json", "utf8"));
const BTC = "BTC_USDT_PERP";
const ETH = "ETH_USDT_PERP";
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
  open() {
    this.dispatchEvent(new Event("open"));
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
const trade = (symbol, price, timestamp) => ({
  topic: "TRADE", symbol, timestamp, data: [{ symbol, tradeId: "1", price, size: "1", side: "BUY", type: "NORMAL", timestamp }]
});
const index = (symbol, fields) => ({
  topic: "INDEX", symbol, timestamp: START,
  data: [{ symbol, indexPrice: "100", markPrice: "101", nextFundingRate: "-0.0001", nextFundingTime: START + 5000, updateTime: START, ...fields }]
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

test("uses only the reviewed public endpoint and topics, within the message limit", () => {
  start();
  assert.equal(last().url, scope.endpoint);
  assert.equal(globalThis.QookeyLiveMarket.ENDPOINT, scope.endpoint);
  last().open();
  tick(1_000);
  assert.ok(last().sent.length <= scope.limits.max_messages_per_second);
  tick(5_000);
  assert.deepEqual(last().sent, [BTC, ETH].flatMap(symbol =>
    scope.topics.map(topic => ({ op: "SUBSCRIBE", topic, symbol }))));
});

test("starts without prices and reports live values once they arrive", () => {
  start();
  assert.equal(latest.status, "CONNECTING");
  assert.equal(market(BTC).lastPrice, null);
  last().open();
  last().push(trade(BTC, "81234.5", START));
  last().push(index(ETH));
  tick(1_000);
  assert.equal(latest.status, "LIVE");
  assert.equal(latest.authority, false);
  assert.equal(market(BTC).lastPrice, 81234.5);
  assert.equal(market(BTC).markPrice, null);
  assert.equal(market(ETH).markPrice, 101);
  assert.equal(market(ETH).nextFundingRate, -0.0001);
  assert.equal(market(ETH).lastPrice, null);
});

test("keeps the newest trade when rows are late or invalid", () => {
  start([BTC]);
  last().open();
  const batch = trade(BTC, "200", START + 20);
  batch.data.push({ ...batch.data[0], price: "150", timestamp: START + 10 });
  last().push(batch);
  last().push(trade(BTC, "90", START));
  for (const price of ["0", "-1", "", "abc", 300, null]) last().push(trade(BTC, price, START + 100));
  last().push(trade("DOGE_USDT_PERP", "1", START + 100));
  last().push("not json");
  last().push("null");
  last().push({ topic: "TRADE", symbol: BTC, data: null });
  tick(1_000);
  assert.equal(market(BTC).lastPrice, 200);
  assert.equal(latest.markets.length, 1);
});

test("answers heartbeats and marks prices stale when no data follows", () => {
  start([BTC]);
  last().open();
  last().push(trade(BTC, "200", START));
  for (let i = 0; i < 3; i += 1) {
    tick(15_000);
    last().push({ op: "PING", timestamp: Date.now() });
  }
  assert.equal(last().sent.filter(message => message.op === "PONG").length, 3);
  tick(1_000);
  assert.equal(FakeSocket.all.length, 1);
  assert.equal(latest.status, "STALE");
  assert.equal(market(BTC).lastPrice, 200);
});

test("replaces a silent connection and ignores the old one", () => {
  start([BTC]);
  const old = last();
  old.open();
  old.push(trade(BTC, "200", START));
  tick(50_000);
  assert.equal(old.closed, true);
  assert.equal(FakeSocket.all.length, 2);
  old.push(trade(BTC, "999", START + 60_000));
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
  last().open();
  last().push(trade(BTC, "200", START));
  tick(1_000);
  assert.equal(latest.status, "LIVE");
});

test("closes in the background and resumes when visible", () => {
  start([BTC]);
  last().open();
  setHidden(true);
  tick(29_000);
  setHidden(false);
  tick(5_000);
  assert.equal(last().closed, false);
  last().push({ op: "PING", timestamp: Date.now() });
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
  last().open();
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

test("rejects symbols outside the USDT perpetual format", () => {
  for (const symbols of [[], ["BTC_USDT"], ["btc_usdt_perp"], Array.from({ length: 11 }, (_, i) => `A${i}_USDT_PERP`)]) {
    assert.throws(() => start(symbols));
  }
  assert.equal(FakeSocket.all.length, 0);
});
