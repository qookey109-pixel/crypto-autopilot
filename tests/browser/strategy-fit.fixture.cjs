// A small table of past results: one strategy fits quiet rises on 4H, nothing fits elsewhere.
const cell = (status, trades, mean, extra = {}) => ({
  checks: { enough_trades: status !== "TOO_FEW", profit_every_year: status !== "LOSS", clear_of_chance: status === "FIT",
    most_settings_profit: true, profit_after_stress_costs: true, profit_with_delisted_coins: true },
  status, trades, mean_r: mean, low_r: mean - 0.05, win_rate: 0.41, weeks: 90, stress_mean_r: mean - 0.03,
  years: [[trades / 2, mean + 0.02], [trades / 2, mean - 0.02]], settings_with_profit: [9, 12], delisted: null, ...extra,
});
const strategy = (name, direction = "LONG") => ({ name, direction, trades: 5000, trades_per_coin_month: 2.4, mean_cost_r: 0.08 });
const names = ["UP_ACTIVE", "UP_QUIET", "DOWN_ACTIVE", "DOWN_QUIET", "MIXED_ACTIVE", "MIXED_QUIET"];
const row = {
  provider: "pionex_public_futures", coins: 175,
  learning_years: ["2023-08-01T00:00:00Z", "2024-08-01T00:00:00Z", "2025-08-01T00:00:00Z"],
  bars_share: Object.fromEntries(names.map(name => [name, 0.17])),
  strategies: { "volume-thrust": strategy("放量上漲"), breakout: strategy("突破"), fade: strategy("假突破做空", "SHORT") },
  situations: Object.fromEntries(names.map(name => [name, {
    choice: name === "UP_QUIET" ? "volume-thrust" : null, closest: name === "UP_QUIET" ? null : "volume-thrust",
    results: {
      breakout: cell("LOSS", 2400, -0.08),
      fade: cell("TOO_FEW", 40, 0.2),
      "volume-thrust": name === "UP_QUIET" ? cell("FIT", 1800, 0.12) : cell("UNCERTAIN", 900, 0.03),
    },
  }])),
};
const TABLE = {
  schema: "qookey-strategy-fit-table-v0.1", version: "v0.1", validated: false, authority: false,
  valid_from_utc: "2026-12-24T00:00:00Z", periods: { "4H": row, "1D": row },
};
const signal = { strategy: "volume-thrust", direction: "LONG", barsAgo: 2, entry: 100, stop: 95, target: 110, chosenThen: true };
const FIT = {
  reason: "FITS", version: "v0.1", situation: "UP_QUIET", strategy: "volume-thrust",
  signals: [signal], ownTrades: { "volume-thrust": [14, 0.31] },
};
const NONE = {
  reason: "NONE_FITS", version: "v0.1", situation: "DOWN_ACTIVE", strategy: null,
  signals: [{ ...signal, strategy: "breakout", barsAgo: 0, chosenThen: false }], ownTrades: {},
};
const UNTESTED = { reason: "NO_TABLE", version: "v0.1", situation: "MIXED_QUIET" };
module.exports = { TABLE, FIT, NONE, UNTESTED };
