// Indicators for the chart page. The averages, bands, RSI and MACD use the formulas of
// src/crypto_autopilot/technical.py, so the chart and the trading plans show the same numbers.
// Every function takes the closing prices, oldest first, and returns null until it has enough bars.
(() => {
  const mean = values => values.reduce((total, value) => total + value, 0) / values.length;

  function sma(values, period) {
    return values.map((_, index) => (index < period - 1 ? null : mean(values.slice(index - period + 1, index + 1))));
  }

  // The first value is a simple average. That is why the first bars of the chart have no line.
  function ema(values, period) {
    const out = values.map(() => null);
    if (values.length < period) return out;
    let last = out[period - 1] = mean(values.slice(0, period));
    for (let index = period; index < values.length; index += 1) {
      last += (values[index] - last) * (2 / (period + 1));
      out[index] = last;
    }
    return out;
  }

  function bollinger(values, period, width) {
    return sma(values, period).map((middle, index) => {
      if (middle === null) return { middle: null, upper: null, lower: null };
      const spread = Math.sqrt(mean(values.slice(index - period + 1, index + 1).map(value => (value - middle) ** 2)));
      return { middle, upper: middle + width * spread, lower: middle - width * spread };
    });
  }

  function rsi(values, period) {
    const out = values.map(() => null);
    if (values.length <= period) return out;
    const moves = values.slice(1).map((value, index) => value - values[index]);
    let gain = mean(moves.slice(0, period).map(move => Math.max(move, 0)));
    let loss = mean(moves.slice(0, period).map(move => Math.max(-move, 0)));
    const strength = () => (loss === 0 ? (gain === 0 ? 50 : 100) : 100 - 100 / (1 + gain / loss));
    out[period] = strength();
    for (let index = period; index < moves.length; index += 1) {
      gain = (gain * (period - 1) + Math.max(moves[index], 0)) / period;
      loss = (loss * (period - 1) + Math.max(-moves[index], 0)) / period;
      out[index + 1] = strength();
    }
    return out;
  }

  function macd(values, fast, slow, smooth) {
    const [quick, late] = [ema(values, fast), ema(values, slow)];
    const line = values.map((_, index) => (quick[index] === null || late[index] === null ? null : quick[index] - late[index]));
    const known = line.filter(value => value !== null);
    const signal = [...Array(line.length - known.length).fill(null), ...ema(known, smooth)];
    return line.map((value, index) => ({
      line: value, signal: signal[index], bar: signal[index] === null ? null : value - signal[index]
    }));
  }

  // Nine-count: how many closes in a row are above (or below) the close four bars earlier.
  // Only counts that reached nine, and the one still running, are kept. Below zero counts a fall.
  function nineCount(values) {
    const counts = values.map(() => 0);
    let run = 0;
    values.forEach((value, index) => {
      const side = index < 4 ? 0 : Math.sign(value - values[index - 4]);
      run = side === 0 ? 0 : Math.sign(run) === side ? run + side : side;
      const length = Math.abs(run);
      if (length === 9 || (index === values.length - 1 && length < 9)) {
        for (let back = 0; back < length; back += 1) counts[index - back] = side * (length - back);
      }
    });
    return counts;
  }

  // The start of the period that holds this time. Days and longer periods follow UTC, weeks begin
  // on Monday, and three-day periods count from 1970-01-02, as those of Binance do.
  const DAY_MS = 86_400_000;
  const steps = ms => time => Math.floor(time / ms) * ms;
  const months = count => (time, ahead = 0) => {
    const date = new Date(time);
    return Date.UTC(date.getUTCFullYear(), (Math.floor(date.getUTCMonth() / count) + ahead) * count);
  };
  const STARTS = {
    "15M": steps(DAY_MS / 96), "30M": steps(DAY_MS / 48), "1H": steps(DAY_MS / 24), "4H": steps(DAY_MS / 6),
    "1D": steps(DAY_MS), "3D": time => steps(3 * DAY_MS)(time - DAY_MS) + DAY_MS, "1W": time => steps(7 * DAY_MS)(time + 3 * DAY_MS) - 3 * DAY_MS,
    "1MO": months(1), "3MO": months(3)
  };
  const LENGTHS = { "15M": 1 / 96, "30M": 1 / 48, "1H": 1 / 24, "4H": 1 / 6, "1D": 1, "3D": 3, "1W": 7 };
  const periodStart = (period, time) => STARTS[period](time);
  const periodEnd = (period, time) => (period in LENGTHS ? STARTS[period](time) + LENGTHS[period] * DAY_MS : STARTS[period](time, 1));

  // Longer bars from shorter ones. The first can begin late and the last can still be open.
  function joinBars(bars, period) {
    const out = [];
    for (const bar of bars) {
      const timestamp = periodStart(period, bar.timestamp);
      const last = out.at(-1);
      if (last?.timestamp === timestamp) {
        last.high = Math.max(last.high, bar.high);
        last.low = Math.min(last.low, bar.low);
        last.close = bar.close;
        last.volume += bar.volume;
      } else {
        out.push({ ...bar, timestamp });
      }
    }
    return out;
  }

  globalThis.QookeyChartMath = Object.freeze({ sma, ema, bollinger, rsi, macd, nineCount, periodStart, periodEnd, joinBars });
})();
