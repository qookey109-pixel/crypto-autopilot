// The strategies in one chart and the test of choosing a strategy by market state.
// Every figure is recorded in a saved report. Loaded before app.js, after home.js.

const STRATEGY_STATE_ORDER = ["RESEARCH_QUALIFIED", "IN_RESEARCH", "REJECTED", "PENDING_VERIFICATION"];
const MARKET_STATE_NAMES = { UP: "上漲", DOWN: "下跌", RANGE: "其他時間" };
const strategyKey = record => `${record.strategyId} ${record.version}`;

// Signed, with one digit. A value that rounds to zero has no sign.
function signedPercent(value) {
  const size = Math.abs(value).toFixed(1);
  return `${size === "0.0" ? "" : value > 0 ? "+" : "−"}${size}%`;
}

// Strategies with a result first, the best on top, then the ones without a test.
function strategiesInOrder(records) {
  const figure = record => record.metrics?.netReturnPct ?? -Infinity;
  const rank = record => STRATEGY_STATE_ORDER.indexOf(record.research.state);
  return records.slice().sort((left, right) => rank(left) - rank(right) || figure(right) - figure(left));
}

// One scale for all bars, with zero inside it and a mark at every fifth percent.
function percentScale(values) {
  const low = Math.min(0, ...values) * 1.06;
  const high = Math.max(0, ...values) * 1.06;
  const at = value => (value - low) / ((high - low) || 1) * 100;
  const step = [1, 2, 5, 10, 20, 50].find(size => (high - low) / size <= 6) ?? 100;
  const ticks = [];
  for (let tick = Math.ceil(low / step) * step; tick <= high; tick += step) ticks.push(tick || 0);
  return { at, ticks };
}

function percentBar(value, scale) {
  const bar = homeNode("span", "percent-bar");
  bar.setAttribute("aria-hidden", "true");
  bar.style.setProperty("--zero", `${scale.at(0)}%`);
  if (Number.isFinite(value)) {
    const part = homeNode("i", value > 0 ? "rise" : "fall");
    part.style.left = `${scale.at(Math.min(0, value))}%`;
    part.style.width = `${Math.abs(scale.at(value) - scale.at(0))}%`;
    bar.append(part);
  }
  return bar;
}

function drawPercentAxis(axis, scale) {
  axis.replaceChildren(...scale.ticks.map(tick => {
    const label = homeNode("span", "", `${tick > 0 ? "+" : tick < 0 ? "−" : ""}${Math.abs(tick)}%`);
    label.style.left = `${scale.at(tick)}%`;
    return label;
  }));
}

// The tested years, such as 2022–2025, and where the prices came from.
function strategySource(metrics) {
  const years = String(metrics.period).match(/\d{4}/g) ?? [];
  return `${providerName(metrics.provider).split(" ")[0]} ${years[0]}–${years.at(-1)}`;
}

function strategyScale(records) {
  const scale = percentScale(records.map(record => record.metrics?.netReturnPct).filter(Number.isFinite));
  drawPercentAxis(document.getElementById("strategy-axis"), scale);
  return scale;
}

function strategyRow(record, scale) {
  const notes = [record.metrics && ["strategy-source", strategySource(record.metrics)],
    !record.latest && ["", `舊版 ${record.version}`]].filter(Boolean);
  const value = record.metrics?.netReturnPct;
  const known = Number.isFinite(value);
  return [
    homeNode("span", "strategy-name", homeNode("strong", "", record.name),
      ...notes.map(([name, text]) => homeNode("small", name, text))),
    percentBar(value, scale),
    homeNode("span", `strategy-value${known && Math.abs(value) >= .05 ? value > 0 ? " rise" : " fall" : ""}`,
      homeNode("span", "sr-only", "最差一年 "), known ? signedPercent(value) : "—"),
    homeNode("span", "strategy-why", record.research.reason),
    homeBadge(QUALIFICATION_STATES[record.research.state])
  ];
}

document.getElementById("strategy-back").addEventListener("click", event => {
  event.preventDefault();
  const row = document.querySelector("#strategy-qualification-records [aria-pressed='true']");
  row?.focus({ preventScroll: true });
  (row ?? document.getElementById("strategy-chart")).scrollIntoView({ block: "center" });
});

function marketStatesAreSafe(report) {
  const count = value => Number.isFinite(value) && value >= 0;
  return Array.isArray(report?.states) && Array.isArray(report.families) && report.families.length > 0
    && ["comparedCount", "strategyCount", "withAFitCount"].every(name => count(report.situations?.[name]))
    && report.states.every(row => Object.hasOwn(MARKET_STATE_NAMES, row.state)
      && count(row.lowestSharePct) && count(row.highestSharePct))
    && report.families.every(family => count(family.settingCount) && family.states.length === report.states.length
      && family.states.every((cell, index) => cell.state === report.states[index].state
        && count(cell.profitableEveryYearCount) && count(cell.medianTradeCount)))
    && Array.isArray(report.switching?.years) && report.switching.years.length > 0
    && report.switching.years.every(year => Number.isFinite(year.byStatePct) && Number.isFinite(year.fixedPct))
    && Number.isFinite(report.switching.shiftPercentile) && typeof report.switching.beatsFixed === "boolean";
}

// Did it help to change the strategy with the market state? The answer comes first,
// then the counts, which alone are no proof that a strategy suits a state.
function renderMarketStates(report) {
  const block = document.getElementById("market-states");
  block.hidden = !marketStatesAreSafe(report);
  if (block.hidden) return;
  const { comparedCount, strategyCount, withAFitCount } = report.situations;
  const { years, beatsFixed, shiftPercentile, requiredShiftPercentile } = report.switching;
  const total = key => years.reduce((sum, year) => sum + year[key], 0);
  document.getElementById("market-states-answer").textContent = beatsFixed
    ? "依市況換策略，比一直用同一個好。"
    : "測過了，依市況換策略沒有比較好。";
  document.getElementById("market-states-story").textContent =
    `${years.length} 個測試年度加起來，依市況換策略是 ${signedPercent(total("byStatePct"))}，一直用同一個是 ${signedPercent(total("fixedPct"))}。`
    + `把市況的時間隨機錯開再測很多次，依市況換策略只贏過其中 ${number(shiftPercentile, 0)}%，至少要 ${number(requiredShiftPercentile, 0)}% 才不像運氣。`
    + `後來用更細的狀況和 ${strategyCount} 組策略再比一次，${comparedCount} 種週期和狀況的組合裡，${withAFitCount ? `${withAFitCount} 種有合格的策略` : "都沒有合格的策略"}。每個幣種的結果在「交易方案」。`;

  const scale = percentScale(years.flatMap(year => [year.byStatePct, year.fixedPct]));
  document.getElementById("market-states-years").replaceChildren(...years.flatMap(year => [
    homeNode("dt", "", `${year.start.slice(0, 7).replace("-", "/")} 起一年`),
    ...[["依市況換", year.byStatePct], ["用同一個", year.fixedPct]].map(([name, value]) =>
      homeNode("dd", "", homeNode("span", "", name), percentBar(value, scale), homeNode("strong", "", signedPercent(value))))
  ]));

  const share = ({ lowestSharePct: low, highestSharePct: high }) =>
    (Math.round(low) === Math.round(high) ? `${Math.round(low)}%` : `${Math.round(low)}–${Math.round(high)}%`);
  document.getElementById("market-states-head").replaceChildren(homeNode("th", "", "策略"),
    ...report.states.map(row => homeNode("th", "", MARKET_STATE_NAMES[row.state], homeNode("small", "", `${share(row)} 時間`))));
  document.getElementById("market-states-table").replaceChildren(...report.families.map(family => {
    const name = homeNode("th", "", family.name);
    name.scope = "row";
    return homeNode("tr", "", name, ...family.states.map(cell => {
      const bar = homeNode("i", "share-bar", homeNode("b", ""));
      bar.setAttribute("aria-hidden", "true");
      bar.firstChild.style.width = `${cell.profitableEveryYearCount / family.settingCount * 100}%`;
      return homeNode("td", "", homeNode("strong", "", `${cell.profitableEveryYearCount} / ${family.settingCount}`), bar,
        homeNode("small", "", `約 ${number(cell.medianTradeCount, 0)} 筆`));
    }));
  }));
}
