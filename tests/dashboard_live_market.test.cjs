const { test, beforeEach, afterEach, mock } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
require("../web/assets/js/live-market.js");

const relay = JSON.parse(fs.readFileSync("config/pionex_price_relay_v0_2.json", "utf8"));
const START = Date.parse("2026-12-22T09:00:00Z");

let client;
let sockets;
let trades;
let status;
class FakeSocket extends EventTarget {
  constructor(url) {
    super();
    Object.assign(this, { url, sent: [], closed: false });
    sockets.push(this);
  }
  send(text) { this.sent.push(JSON.parse(text)); }
  close() { this.closed = true; }
  open() { this.dispatchEvent(new Event("open")); }
  fail() { this.dispatchEvent(new Event("close")); }
  // Pionex sends binary messages, which a browser hands over in the chosen type.
  say(message) {
    assert.equal(this.binaryType, "arraybuffer");
    const event = new Event("message");
    event.data = new TextEncoder().encode(typeof message === "string" ? message : JSON.stringify(message)).buffer;
    this.dispatchEvent(event);
  }
}
const last = () => sockets.at(-1);
const trade = (symbol, price, timestamp = Date.now(), tradeId = "1") => ({
  topic: "TRADE", symbol, data: [{ symbol, tradeId, price, size: "1", side: "BUY", timestamp }], timestamp,
});
function tick(ms) {
  for (let left = ms; left > 0; left -= 100) mock.timers.tick(Math.min(left, 100));
}
// Pionex's heartbeat keeps the connection alive while time passes.
function live(ms) {
  for (let left = ms; left > 0; left -= 15_000) {
    tick(Math.min(left, 15_000));
    last().say({ op: "PING", timestamp: Date.now() });
  }
}
function setHidden(hidden) {
  document.hidden = hidden;
  document.dispatchEvent(new Event("visibilitychange"));
}
function begin(...symbols) {
  client = globalThis.QookeyLiveMarket.start({
    onStatus: value => { status = value; }, onTrade: (...values) => trades.push(values),
  });
  client.watch(symbols);
}

beforeEach(() => {
  mock.timers.enable({ apis: ["setTimeout", "setInterval", "Date"], now: START });
  sockets = [];
  trades = [];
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

test("reads trades of the shown pairs from the reviewed relay path", () => {
  begin("BTC_USDT_PERP", "币安人生_USDT_PERP");
  assert.equal(status, "CONNECTING");
  assert.equal(new URL(last().url).pathname, relay.path);
  assert.equal(new URL(last().url).protocol, "wss:");
  last().open();
  tick(1_000);
  assert.equal(status, "LIVE");
  assert.deepEqual(last().sent, ["BTC_USDT_PERP", "币安人生_USDT_PERP"]
    .map(symbol => ({ op: "SUBSCRIBE", topic: "TRADE", symbol })));
  last().say(trade("BTC_USDT_PERP", "45531.2", START, "9"));
  assert.deepEqual(trades, [["BTC_USDT_PERP", 45531.2, START, "9"]]);
  assert.equal(sockets.length, 1);
});

test("answers the heartbeat of Pionex", () => {
  begin("BTC_USDT_PERP");
  last().open();
  last().say({ op: "PING", timestamp: 1 });
  assert.deepEqual(last().sent.at(-1), { op: "PONG", timestamp: START });
});

test("sends at most five requests a second and follows forty pairs", () => {
  const all = Array.from({ length: 60 }, (_, index) => `C${index}_USDT_PERP`);
  begin(...all);
  last().open();
  tick(900);
  assert.equal(last().sent.length, 5);
  tick(20_000);
  assert.equal(last().sent.length, 40);
  client.watch(all.slice(20));
  tick(20_000);
  const followed = new Set();
  for (const { op, symbol } of last().sent) {
    if (op === "SUBSCRIBE") followed.add(symbol);
    else followed.delete(symbol);
    assert.ok(followed.size <= 40);
  }
  assert.deepEqual([...followed].sort(), all.slice(20).sort());
});

test("ignores pairs it did not ask for and unusable trades", () => {
  begin("BTC_USDT_PERP", "<b>_USDT_PERP", "BTC_USD");
  last().open();
  tick(2_000);
  assert.equal(last().sent.length, 1);
  for (const message of ["not json", "null", trade("ETH_USDT_PERP", "5"), trade("BTC_USDT_PERP", "0"),
    trade("BTC_USDT_PERP", "x"), trade("BTC_USDT_PERP", "5", "now"), { ...trade("BTC_USDT_PERP", "5"), data: null },
    { ...trade("ETH_USDT_PERP", "5"), symbol: "BTC_USDT_PERP" }]) last().say(message);
  assert.deepEqual(trades, []);
});

test("closes the connection when nothing is shown, but not for a short look away", () => {
  begin("BTC_USDT_PERP");
  last().open();
  setHidden(true);
  assert.equal(status, "PAUSED");
  tick(20_000);
  setHidden(false);
  assert.equal(status, "LIVE");
  live(30_000);
  assert.equal(last().closed, false);
  client.watch([]);
  live(31_000);
  assert.equal(last().closed, true);
  assert.equal(status, "WAITING");
  tick(600_000);
  assert.equal(sockets.length, 1);
  client.watch(["BTC_USDT_PERP"]);
  assert.equal(sockets.length, 2);
});

test("waits longer after each failed connection", () => {
  begin("BTC_USDT_PERP");
  for (const [index, seconds] of [5, 15, 60, 300, 300].entries()) {
    assert.equal(sockets.length, index + 1);
    last().fail();
    assert.equal(status, index ? "UNAVAILABLE" : "CONNECTING");
    // Scrolling does not shorten the wait.
    client.watch(["ETH_USDT_PERP"]);
    tick(seconds * 1_000 - 100);
    assert.equal(sockets.length, index + 1);
    tick(100);
  }
  last().open();
  assert.equal(status, "LIVE");
  live(60_000);
  last().fail();
  assert.equal(status, "CONNECTING");
  tick(5_000);
  assert.equal(sockets.length, 7);
});

test("replaces a connection that Pionex closes or leaves silent", () => {
  begin("BTC_USDT_PERP");
  last().open();
  last().say({ op: "CLOSE", timestamp: 1 });
  assert.equal(last().closed, true);
  assert.notEqual(status, "LIVE");
  tick(5_000);
  last().open();
  assert.equal(status, "LIVE");
  tick(55_000);
  assert.equal(sockets[1].closed, true);
  assert.notEqual(status, "LIVE");
  sockets[1].say(trade("BTC_USDT_PERP", "5"));
  assert.deepEqual(trades, []);
});

test("does not connect offline and stops completely", () => {
  navigator.onLine = false;
  begin("BTC_USDT_PERP");
  assert.equal(status, "OFFLINE");
  tick(60_000);
  assert.equal(sockets.length, 0);
  navigator.onLine = true;
  window.dispatchEvent(new Event("online"));
  last().open();
  client.stop();
  assert.equal(last().closed, true);
  status = null;
  setHidden(false);
  tick(600_000);
  assert.equal(sockets.length, 1);
  assert.equal(status, null);
});

const HOUR = 3_600_000;
const coin = {
  id: "BTC", symbol: "BTC_USDT_PERP", market: "PERP", class: "crypto", price: 110, open24h: 100, amount24h: 5,
  recent: [[(START - 4 * HOUR) / 60_000, 91], [(START - HOUR) / 60_000, 104]],
  weekEndMs: START, week: [...Array.from({ length: 42 }, (_, place) => 50 + place), 110],
};
const table = {
  schema: "qookey-coin-market-v0.1", authority: false, status: "READY", source: "PIONEX_PUBLIC", pricesAtMs: START,
  withoutPrice: 43, coins: [coin, { ...coin, id: "NEW", symbol: "NEW_USDT", market: "SPOT", open24h: null, amount24h: 9,
    recent: [], week: [], weekEndMs: null }, { ...coin, id: "GONE", price: null }, { id: "X" }],
};

test("reads only the published coin list", () => {
  const { readList } = globalThis.QookeyLiveMarket;
  const list = readList(table);
  assert.deepEqual(list.coins.map(({ id, source, turnover }) => [id, source, turnover]), [["NEW", "spot", 9], ["BTC", "perp", 5]]);
  assert.deepEqual([list.atMs, list.withoutPrice], [START, 43]);
  for (const change of [{ status: "NOT_BUILT" }, { authority: true }, { source: "OTHER" }, { pricesAtMs: null },
    { coins: [] }, { schema: "x" }]) assert.equal(readList({ ...table, ...change }), null);
  assert.equal(readList(null), null);
});

test("takes the prices of Binance first, unless they are old", () => {
  const { readList, readBinance } = globalThis.QookeyLiveMarket;
  const other = {
    schema: "qookey-binance-spot-prices-v0.1", authority: false, source: "BINANCE_SPOT_PUBLIC", status: "READY", pricesAtMs: START + 60_000,
    coins: [{ id: "BTC", symbol: "BTCUSDT", class: "crypto", price: 101, open24h: 90, amount24h: 700, recent: [], week: [] },
      { id: "NEW", symbol: "NEW/USDT", class: "crypto", price: 1, recent: [], week: [] }],
  };
  const rows = file => readList(table, readBinance(file)).coins.map(({ id, source, symbol, turnover }) => [id, source, symbol, turnover]);
  const own = rows(null);
  assert.deepEqual(rows(other), own.map(row => (row[0] === "BTC" ? ["BTC", "binance", "binance:BTCUSDT", 700] : row)));
  for (const change of [{ status: "NOT_BUILT" }, { authority: true }, { source: "PIONEX" }, { schema: "x" },
    { pricesAtMs: START - 24 * 3_600_000 }]) assert.deepEqual(rows({ ...other, ...change }), own);
});

test("compares a price only with one from about the right time before it", () => {
  const { readList, changes } = globalThis.QookeyLiveMarket;
  const [fresh, known] = readList(table).coins;
  const round = values => Object.fromEntries(Object.entries(values).map(([name, value]) =>
    [name, value === null ? null : Number(value.toFixed(2))]));
  assert.deepEqual(round(changes(known, 110, START, START)), { hour: 5.77, fourHours: 20.88, day: 10, week: 120 });
  assert.deepEqual(changes(fresh, 110, START, START), { hour: null, fourHours: null, day: null, week: null });
  // A live price is newer than the list, so the price of an hour before it moves along.
  assert.equal(round(changes(known, 110, START + HOUR / 3, START)).hour, 5.77);
  assert.equal(round(changes(known, 121, START + HOUR, START)).hour, 10);
  assert.equal(changes(known, 121, START + 2 * HOUR, START).hour, null);
  assert.equal(changes(known, 121, START + 5 * HOUR, START).day, null);
});

test("ships every coin logo it names, and no other", () => {
  const source = fs.readFileSync("web/assets/js/live-market.js", "utf8");
  const named = source.match(/ICONS = new Set\(`([^`]+)`/)[1].trim().split(/\s+/);
  const files = fs.readdirSync("web/assets/icons/coins").filter(name => name.endsWith(".svg"));
  assert.deepEqual(files.sort(), named.map(name => `${name}.svg`).sort());
  for (const name of files) {
    const svg = fs.readFileSync(`web/assets/icons/coins/${name}`, "utf8");
    assert.match(svg, /^<svg xmlns="http:\/\/www\.w3\.org\/2000\/svg"/);
    assert.doesNotMatch(svg, /<script|<foreignObject|<image|\son\w+=|href="(?!#)/i);
  }
});
