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

  // Three-day bars from daily bars, counted from 1970-01-01 (UTC). An incomplete group is left out.
  function joinBars(bars, size) {
    const step = 86_400_000;
    const groups = new Map();
    for (const bar of bars) {
      const start = Math.floor(bar.timestamp / step / size) * size * step;
      groups.set(start, [...groups.get(start) ?? [], bar]);
    }
    return [...groups].filter(([, group]) => group.length === size).map(([timestamp, group]) => ({
      timestamp, open: group[0].open, close: group.at(-1).close,
      high: Math.max(...group.map(bar => bar.high)), low: Math.min(...group.map(bar => bar.low)),
      volume: group.reduce((total, bar) => total + bar.volume, 0)
    }));
  }

  globalThis.QookeyChartMath = Object.freeze({ sma, ema, bollinger, rsi, macd, nineCount, joinBars });
})();
