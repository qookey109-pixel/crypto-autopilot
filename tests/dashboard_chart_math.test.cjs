const assert = require("node:assert/strict");
const test = require("node:test");

require("../web/assets/js/chart-math.js");
const { sma, ema, bollinger, rsi, macd, nineCount, joinBars, periodEnd, periodStart } = globalThis.QookeyChartMath;
// Written by the Python indicators that the trading plans use. tests/test_chart_indicators_v0_1.py checks it.
const { closes, at } = require("./fixtures/chart_indicators_v0_1.json");

test("the chart shows the same indicator values as the trading plans", () => {
  const bands = bollinger(closes, 20, 2);
  const swings = macd(closes, 12, 26, 9);
  const lines = {
    ema20: ema(closes, 20), ema50: ema(closes, 50), ema200: ema(closes, 200), rsi14: rsi(closes, 14),
    macd: swings.map(row => row.line), macd_signal: swings.map(row => row.signal), macd_histogram: swings.map(row => row.bar),
    bollinger_mid: bands.map(row => row.middle), bollinger_upper: bands.map(row => row.upper), bollinger_lower: bands.map(row => row.lower)
  };
  for (const [index, expected] of Object.entries(at)) {
    for (const [name, value] of Object.entries(expected)) {
      const shown = lines[name][index];
      if (value === null) assert.equal(shown, null, `${name} ${index}`);
      else assert.ok(Math.abs(shown - value) < 1e-8, `${name} ${index}: ${shown} ${value}`);
    }
  }
});

test("short histories have no line instead of a wrong one", () => {
  assert.deepEqual(sma([1, 2, 3], 2), [null, 1.5, 2.5]);
  assert.deepEqual(ema([1, 2], 3), [null, null]);
  assert.deepEqual(rsi([1, 2], 14), [null, null]);
  assert.deepEqual(rsi([5, 5, 5], 2), [null, null, 50]);
  assert.deepEqual(macd([1, 2], 12, 26, 9), Array(2).fill({ line: null, signal: null, bar: null }));
});

test("the nine-count keeps finished counts and the one still running", () => {
  const rising = Array.from({ length: 15 }, (_, index) => index);
  assert.deepEqual(nineCount(rising), [0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0, 0]);
  // Five higher closes that a fall ends before nine are not shown. The two falls run on.
  assert.deepEqual(nineCount([0, 1, 2, 3, 4, 5, 6, 7, 8, 1, 0]), [0, 0, 0, 0, 0, 0, 0, 0, 0, -1, -2]);
  assert.deepEqual(nineCount([5, 5, 5, 5, 5]), [0, 0, 0, 0, 0]);
});

test("longer periods begin where those of common charting sites do", () => {
  const starts = (period, day) => new Date(periodStart(period, Date.parse(day))).toISOString().slice(0, 16);
  const ends = (period, day) => new Date(periodEnd(period, Date.parse(day))).toISOString().slice(0, 16);
  const day = "2026-12-25T13:47:00Z";
  assert.deepEqual(["15M", "30M", "1H", "4H", "1D", "3D", "1W", "1MO", "3MO"].map(period => [starts(period, day), ends(period, day)]), [
    ["2026-12-25T13:45", "2026-12-25T14:00"], ["2026-12-25T13:30", "2026-12-25T14:00"],
    ["2026-12-25T13:00", "2026-12-25T14:00"], ["2026-12-25T12:00", "2026-12-25T16:00"],
    ["2026-12-25T00:00", "2026-12-26T00:00"], ["2026-12-25T00:00", "2026-12-28T00:00"],
    ["2026-12-21T00:00", "2026-12-28T00:00"], ["2026-12-01T00:00", "2027-01-01T00:00"],
    ["2026-10-01T00:00", "2027-01-01T00:00"]
  ]);
});

test("joined bars keep a first and a last group that are not complete", () => {
  const day = 86_400_000;
  const bar = (number, open, high, low, close) => ({ timestamp: number * day, open, high, low, close, volume: number });
  assert.deepEqual(joinBars([
    bar(2, 1, 1, 1, 1), bar(3, 10, 12, 9, 11), bar(4, 11, 15, 10, 14), bar(5, 14, 14, 7, 8), bar(6, 8, 9, 8, 9)
  ], "3D"), [
    { timestamp: day, open: 1, high: 12, low: 1, close: 11, volume: 5 },
    { timestamp: 4 * day, open: 11, high: 15, low: 7, close: 9, volume: 15 }
  ]);
});
