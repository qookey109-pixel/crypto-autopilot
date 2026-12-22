// The plan that fits each coin now, by period. Loaded before app.js, which opens
// the page and supplies the time format. Display only: nothing here can place an order.

const PLAN_PERIODS = {
  "1H": { step: 3_600_000, label: "1 小時" },
  "4H": { step: 14_400_000, label: "4 小時" },
  "1D": { step: 86_400_000, label: "日線" },
  "1W": { step: 604_800_000, label: "週線" }
};
const PLAN_FAMILIES = {
  TREND_FOLLOWING: "趨勢追蹤",
  BREAKOUT: "突破",
  MOMENTUM: "動能",
  MEAN_REVERSION: "均值回歸",
  HIGH_VOLATILITY_TREND: "高波動趨勢",
  LOW_VOLATILITY_RANGE: "低波動區間"
};
const PLAN_WAIT_REASONS = {
  NO_SETUP: "目前沒有符合任何策略的條件。",
  SPREAD_TOO_WIDE: "買賣價差超過 0.3%，交易成本太高。",
  NO_ACTIVITY: "近期成交太少，無法判斷。",
  REGIME_UNAVAILABLE: "市場狀態資料過期，暫時不列方案。",
  CONFLICTING_SETUPS: "做多和做空的條件同時出現，方向不明。",
  LEVELS_NOT_POSSIBLE: "波動太大，算不出合理的停損或目標。"
};
const PLAN_CLASSES = {
  crypto: "加密貨幣", stock: "股票", fund: "基金", commodity: "商品", unclassified: "未分類"
};
const PLAN_FILTERS = {
  crypto: ["crypto"],
  traditional: ["stock", "fund", "commodity"]
};
const PLAN_PAGE_ROWS = 60;
const PLAN_STALE_MS = 4 * 3_600_000;

const planView = {
  index: null, verdicts: new Map(), details: new Map(), loading: null,
  period: "4H", periodChosen: false, coin: "BTC", filter: "crypto", query: "", onlyPlans: false, rows: PLAN_PAGE_ROWS
};

const planPrice = value => (Number.isFinite(value)
  ? value.toLocaleString("en-US", { maximumSignificantDigits: 6 }) : "—");
const planPercent = (value, base) => {
  if (!Number.isFinite(value) || !Number.isFinite(base) || base <= 0) return "—";
  const change = (value / base - 1) * 100;
  return `${change > 0 ? "+" : ""}${change.toFixed(Math.abs(change) < 10 ? 2 : 1)}%`;
};
const planChange = coin => {
  const tag = homeNode("span", "");
  const known = Number.isFinite(coin.price) && coin.open24h > 0;
  globalThis.QookeyLiveMarket.showChange(tag, known ? (coin.price / coin.open24h - 1) * 100 : null);
  return tag;
};
const planTime = (value, period) => (period === "1D" || period === "1W"
  ? new Date(value).toISOString().slice(0, 10).replaceAll("-", "/") : homeTime(value));

function coinPlansAreSafe(index) {
  const boundary = Object.values(index?.safetyBoundary || {});
  return index?.schema === "qookey-coin-plans-v0.1" && index.authority === false
    && index.mode === "RESEARCH_DISPLAY_ONLY" && index.status === "READY"
    && boundary.length > 0 && boundary.every(value => value === false)
    && Array.isArray(index.coins);
}

// A plan ends once the latest price has passed its stop or its target.
function planEnding(plan, price) {
  if (plan.status !== "PLAN" || !Number.isFinite(price)) return null;
  const sign = plan.direction === "LONG" ? 1 : -1;
  if (sign * (price - plan.stop) <= 0) return "現價已越過停損";
  if (sign * (price - plan.target) >= 0) return "現價已到達目標";
  return null;
}

// A plan also has a mark, so colour is not the only sign of its direction.
function planState(plan, price) {
  if (plan.status === "PLAN") {
    const side = plan.direction === "LONG" ? "long" : "short";
    const text = `${side === "long" ? "做多" : "做空"} · ${PLAN_FAMILIES[plan.family]}`;
    return planEnding(plan, price)
      ? { tone: "ended", mark: "×", text: `${text}（已結束）` }
      : { tone: side, mark: side === "long" ? "▲" : "▼", text };
  }
  if (plan.status === "WAIT") return { tone: "wait", mark: "", text: "觀望" };
  if (plan.status === "SHORT_HISTORY") {
    return { tone: "none", mark: "", text: `歷史不足（${plan.bars}／200 根）` };
  }
  if (plan.status === "NO_DATA") return { tone: "none", mark: "", text: "無行情" };
  return { tone: "none", mark: "", text: "等待第一次更新" };
}

function planCoins() {
  const query = planView.query.trim().toUpperCase();
  return planView.index.coins.filter(coin => (query
    ? coin.id.toUpperCase().includes(query)
    : PLAN_FILTERS[planView.filter].includes(coin.class))
    && (!planView.onlyPlans || ["long", "short"].includes(
      planState(coin.plans[planView.period], coin.price).tone)));
}

// Until a period is chosen, open one that has plans in this category.
function openPeriodWithPlans() {
  if (planView.periodChosen) return;
  const coins = planView.index.coins.filter(coin => PLAN_FILTERS[planView.filter].includes(coin.class));
  planView.period = [planView.period, ...Object.keys(PLAN_PERIODS)].find(period => coins.some(coin =>
    ["long", "short"].includes(planState(coin.plans[period], coin.price).tone))) || planView.period;
}

// The four period buttons also show how many coins lean each way.
function renderPlanPeriods() {
  const coins = planView.index.coins.filter(coin => PLAN_FILTERS[planView.filter].includes(coin.class));
  document.getElementById("plan-periods").replaceChildren(...Object.keys(PLAN_PERIODS).map(period => {
    const count = { long: 0, wait: 0, short: 0 };
    coins.forEach(coin => {
      const { tone } = planState(coin.plans[period], coin.price);
      if (tone === "ended") count.wait += 1;
      else if (tone in count) count[tone] += 1;
    });
    const bar = homeNode("span", "plan-share");
    Object.entries(count).filter(([tone, value]) => tone !== "wait" && value).forEach(([tone, value]) => {
      const part = homeNode("i", tone);
      part.style.flexGrow = value;
      bar.append(part);
    });
    const button = homeNode("button", "plan-period",
      homeNode("span", "", homeNode("strong", "", period), homeNode("small", "", "看這個週期")), bar,
      homeNode("small", "", homeNode("b", "long", `多 ${count.long}`), " · ", homeNode("b", "short", `空 ${count.short}`)));
    button.type = "button";
    button.setAttribute("aria-pressed", String(period === planView.period));
    button.setAttribute("aria-label",
      `${PLAN_PERIODS[period].label}：做多 ${count.long}、做空 ${count.short}、觀望 ${count.wait}`);
    button.addEventListener("click", () => {
      planView.period = period;
      planView.periodChosen = true;
      planView.rows = PLAN_PAGE_ROWS;
      renderCoinPlans();
      document.querySelector("#plan-periods [aria-pressed='true']").focus();
    });
    return button;
  }));
}

function renderPlanList() {
  const coins = planCoins();
  const list = document.getElementById("plan-list");
  list.replaceChildren(...coins.slice(0, planView.rows).map(coin => {
    const state = planState(coin.plans[planView.period], coin.price);
    const chips = homeNode("span", "plan-chips", ...Object.keys(PLAN_PERIODS).map(period => {
      const item = planState(coin.plans[period], coin.price);
      const chip = homeNode("i", `plan-chip ${item.tone}`, `${period}${item.mark}`);
      chip.title = `${period}：${item.text}`;
      return chip;
    }));
    const button = homeNode("button", "plan-row coin-row", globalThis.QookeyLiveMarket.coinMark(coin.id),
      homeNode("span", "plan-row-name", homeNode("strong", "", coin.id),
        ` ${coin.market === "PERP" ? "合約" : "現貨"}`),
      homeNode("span", "plan-row-price", planPrice(coin.price), planChange(coin)),
      homeNode("span", `plan-row-state ${state.tone}`, state.text), chips);
    button.type = "button";
    button.dataset.coin = coin.id;
    button.setAttribute("aria-pressed", String(coin.id === planView.coin));
    button.addEventListener("click", () => {
      planView.coin = coin.id;
      list.querySelectorAll(".plan-row").forEach(row =>
        row.setAttribute("aria-pressed", String(row === button)));
      renderPlanDetail();
      // On a phone the detail stands above the list.
      const detail = document.querySelector("#view-plans .plan-detail");
      const { top, bottom } = detail.getBoundingClientRect();
      if (top > window.innerHeight * 0.6 || bottom < window.innerHeight * 0.4) detail.scrollIntoView({ block: "start" });
    });
    return homeNode("li", "", button);
  }));
  const more = document.getElementById("plan-more");
  more.hidden = coins.length <= planView.rows;
  document.getElementById("plan-count").textContent = coins.length
    ? `${coins.length} 個幣種，依 24 小時成交額排列`
    : "找不到符合的幣種。";
}

function renderPlanChart(root, { period, data, plan }) {
  const shape = (name, attributes) => {
    const element = document.createElementNS("http://www.w3.org/2000/svg", name);
    Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value));
    return element;
  };
  const candles = data.candles.map(([time, open, high, low, close]) => ({ time, open, high, low, close }));
  const levels = plan.status === "PLAN"
    ? [["目標", plan.target, "target"], ["進場", plan.entry, "entry"], ["停損", plan.stop, "stop"]]
    : planBreaks(plan) ? [["突破", plan.range.high, "breakout"], ["跌破", plan.range.low, "breakdown"]] : [];
  const values = candles.flatMap(candle => [candle.high, candle.low])
    .concat(levels.map(([, value]) => value), data.ema20, data.ema50).filter(Number.isFinite);
  const margin = (Math.max(...values) - Math.min(...values)) * 0.05 || Math.max(...values) * 0.005;
  const low = Math.max(Math.min(...values) - margin, 0);
  const high = Math.max(...values) + margin;
  const slot = 100 / candles.length;
  const x = index => (index + 0.5) * slot;
  const y = value => ((high - value) / (high - low)) * 100;

  const plot = homeNode("div", "plan-chart-plot");
  plot.tabIndex = 0;
  plot.setAttribute("role", "img");
  plot.setAttribute("aria-label", `${planView.coin} ${PLAN_PERIODS[period].label} K 線圖，左右鍵可逐根查看`);
  const svg = shape("svg", { viewBox: "0 0 100 100", preserveAspectRatio: "none", "aria-hidden": "true" });
  chartTicks(low, high, 5).ticks.forEach(tick => {
    svg.append(shape("path", { class: "grid", d: `M0 ${y(tick)} H100` }));
    const text = homeNode("span", "line-chart-tick", planPrice(Number(tick.toPrecision(6))));
    text.style.top = `${y(tick)}%`;
    plot.append(text);
  });
  // A rising candle is hollow and a falling one is solid, so colour is not the only sign.
  candles.forEach((candle, index) => {
    const rising = candle.close >= candle.open;
    const top = y(Math.max(candle.open, candle.close));
    const bottom = y(Math.min(candle.open, candle.close));
    const tone = rising ? "rise" : "fall";
    svg.append(
      shape("path", { class: `wick ${tone}`, d: `M${x(index)} ${y(candle.high)} V${top} M${x(index)} ${bottom} V${y(candle.low)}` }),
      shape("rect", { class: `body ${tone}`, x: x(index) - slot * 0.34, width: slot * 0.68, y: top, height: Math.max(bottom - top, 0.25) })
    );
  });
  [["ema20", data.ema20], ["ema50", data.ema50]].forEach(([name, line]) => {
    const drawn = line.map((value, index) => [value, index]).filter(([value]) => Number.isFinite(value));
    if (drawn.length > 1) {
      svg.append(shape("path", { class: name, d: drawn.map(([value, index], order) =>
        `${order ? "L" : "M"}${x(index).toFixed(3)} ${y(value).toFixed(3)}`).join(" ") }));
    }
  });
  const cursor = homeNode("div", "line-chart-cursor");
  plot.append(svg, cursor);
  // Labels keep their distance when two levels are close to each other.
  let previous = -Infinity;
  levels.slice().sort((left, right) => right[1] - left[1]).forEach(([name, value, tone]) => {
    svg.append(shape("path", { class: `level ${tone}`, d: `M0 ${y(value)} H100` }));
    previous = Math.max(y(value), previous + 8);
    const label = homeNode("span", `plan-level ${tone}`, `${name} ${planPrice(value)}`);
    label.style.top = `${previous}%`;
    plot.append(label);
  });

  const readout = homeNode("p", "plan-chart-readout");
  readout.setAttribute("aria-live", "polite");
  let selected = candles.length - 1;
  const select = index => {
    selected = Math.min(Math.max(index, 0), candles.length - 1);
    const candle = candles[selected];
    cursor.style.left = `${x(selected)}%`;
    readout.replaceChildren(homeNode("strong", "", planTime(candle.time, period)),
      ` 開 ${planPrice(candle.open)}　高 ${planPrice(candle.high)}　低 ${planPrice(candle.low)}　收 ${planPrice(candle.close)}（${planPercent(candle.close, candle.open)}）`);
  };
  plot.addEventListener("pointermove", event => {
    const box = plot.getBoundingClientRect();
    select(Math.floor(((event.clientX - box.left) / box.width) * candles.length));
  });
  plot.addEventListener("pointerleave", () => select(candles.length - 1));
  plot.addEventListener("keydown", event => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step) return;
    event.preventDefault();
    select(selected + step);
  });
  select(selected);
  const axis = homeNode("div", "line-chart-axis plan-chart-axis",
    homeNode("span", "", planTime(candles[0].time, period)),
    homeNode("span", "", planTime(candles.at(-1).time, period)));
  const legend = homeNode("p", "plan-legend",
    ...[["rise", "上漲"], ["fall", "下跌"], ["ema20", "EMA20"], ["ema50", "EMA50"]].map(([tone, text]) =>
      homeNode("span", "", homeNode("i", tone), text)));
  root.replaceChildren(readout, plot, axis, legend);
}

// A coin without a plan gets one when the price leaves this range.
const planBreaks = plan => plan.status === "WAIT" && plan.reason === "NO_SETUP" && Number.isFinite(plan.range?.high);

function planFacts(facts, coin) {
  const { ema20, ema50, ema200, rsi14, volumeRatio, bollingerPosition } = facts;
  const stack = ema20 > ema50 && ema50 > ema200 ? ["多頭排列", "long"]
    : ema20 < ema50 && ema50 < ema200 ? ["空頭排列", "short"] : ["沒有明確排列", ""];
  const structure = {
    UP: ["高低點墊高", "long"], DOWN: ["高低點下移", "short"], RANGE: ["區間整理", ""]
  }[facts.structure] || ["資料不足", ""];
  return [
    ["均線 EMA20／50／200", ...stack],
    ["市場結構", ...structure],
    ["MACD 動能", facts.macdHistogram > 0 ? "偏多" : "偏空", facts.macdHistogram > 0 ? "long" : "short"],
    ["RSI 14", `${rsi14.toFixed(1)}${rsi14 >= 70 ? "，偏熱" : rsi14 <= 30 ? "，偏冷" : ""}`, ""],
    ["布林通道位置", `${Math.round(bollingerPosition * 100)}%（0% 下緣，100% 上緣）`, ""],
    ["成交量", `近 20 根平均的 ${volumeRatio.toFixed(2)} 倍`, ""],
    ["平均波動 ATR", `${(facts.atrFraction * 100).toFixed(2)}%／根`, ""],
    ["買賣價差", Number.isFinite(coin.spreadBps) ? `${(coin.spreadBps / 100).toFixed(3)}%` : "—", ""]
  ];
}

function planVerdict(family) {
  const research = planView.verdicts.get(family);
  if (research?.state === "REJECTED") return `歷史驗證不合格（${research.evaluatedOn}）：${research.reason}。`;
  if (research?.state === "RESEARCH_QUALIFIED") return "歷史驗證合格，但還沒獲准進入模擬帳戶。";
  return "還沒有歷史驗證結果。";
}

// What the plan says now, in the dark box: one tag and one sentence.
function planJudgement(coin, period, plan) {
  const state = planState(plan, coin.price);
  const number = (value, tone) => homeNode("b", tone, planPrice(value));
  let text;
  if (plan.status === "PLAN") {
    const ending = planEnding(plan, coin.price);
    text = [ending ? `${ending}，這個方案已結束，不要追價。` : "", planVerdict(plan.family),
      plan.direction === "SHORT" ? "做空從未驗證過，模擬帳戶也只做多。" : ""];
  } else if (planBreaks(plan)) {
    text = [`${PLAN_WAIT_REASONS.NO_SETUP}收盤突破 `, number(plan.range.high, "long"), " 或跌破 ",
      number(plan.range.low, "short"), "，且成交量達到平均，才可能出現突破方案。"];
  } else {
    text = [{
      WAIT: PLAN_WAIT_REASONS[plan.reason] || "目前沒有方案。",
      SHORT_HISTORY: `至少需要 200 根已收盤的${PLAN_PERIODS[period].label}，目前只有 ${plan.bars} 根。`,
      NO_DATA: "Pionex 列出這個幣種，但目前沒有提供 K 線。",
      UNREADABLE: "這個幣種的明細暫時無法讀取，請稍後重新整理。"
    }[plan.status] || "這個週期還在等待第一次更新。"];
  }
  return homeNode("div", "plan-judgement",
    homeNode("strong", `plan-now ${state.tone}`, [period, "·", state.mark, state.text].filter(Boolean).join(" ")), homeNode("p", "", ...text));
}

function planSummary(plan) {
  if (plan.status !== "PLAN") return [];
  const figures = [
    ["參考進場價", planPrice(plan.entry), "訊號 K 線收盤價"],
    ["停損", planPrice(plan.stop), planPercent(plan.stop, plan.entry)],
    ["目標", planPrice(plan.target), planPercent(plan.target, plan.entry)],
    ["報酬／風險", `${plan.rewardRisk} 倍`, "目標距離 ÷ 停損距離"]
  ];
  const parts = [homeNode("dl", "plan-figures", ...figures.map(([name, value, note]) =>
    homeNode("div", "", homeNode("dt", "", name), homeNode("dd", "", value, homeNode("small", "", note)))))];
  if (plan.alsoMatches?.length) {
    parts.push(homeNode("p", "", `同時符合：${plan.alsoMatches.map(name => PLAN_FAMILIES[name]).join("、")}`));
  }
  return parts;
}

async function renderPlanDetail() {
  const root = document.getElementById("plan-detail");
  const { period, coin: id, index } = planView;
  const coin = index.coins.find(item => item.id === id) || index.coins[0];
  if (!coin) return;
  root.setAttribute("aria-busy", "true");
  let periods = planView.details.get(coin.file);
  if (!periods) {
    try {
      const response = await fetch(`./data/coin-plans/${coin.file}.json`, { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      ({ periods } = await response.json());
      if (planView.index === index) planView.details.set(coin.file, periods);
    } catch {
      periods = null;
    }
  }
  // Another coin or period was chosen while this one was loading.
  if (planView.period !== period || planView.coin !== id || planView.index !== index) return;
  const plan = periods ? periods[period] || { status: "PENDING" } : { status: "UNREADABLE" };
  document.getElementById("plan-detail-heading").textContent = `${coin.id} 的方案`;
  const chart = homeNode("div", "plan-chart");
  const parts = [
    homeNode("div", "plan-coin", globalThis.QookeyLiveMarket.coinMark(coin.id),
      homeNode("div", "", homeNode("h3", "", `${coin.id} / USDT`),
        homeNode("p", "", `${coin.market === "PERP" ? "永續合約" : "現貨"} · ${PLAN_CLASSES[coin.class]}`)),
      homeNode("div", "", homeNode("strong", "", planPrice(coin.price)), homeNode("p", "", planChange(coin), "24 小時"))),
    planJudgement(coin, period, plan),
    ...planSummary(plan)
  ];
  if (plan.candles?.length > 1) parts.push(chart);
  if (plan.facts) {
    parts.push(homeNode("h4", "", "判斷依據"), homeNode("dl", "plan-facts", ...planFacts(plan.facts, coin).map(([name, value, tone]) =>
      homeNode("div", "", homeNode("dt", "", name), homeNode("dd", tone, value)))));
  }
  if (plan.barCloseMs) {
    const behind = Math.floor((Date.now() - plan.barCloseMs) / PLAN_PERIODS[period].step);
    parts.push(homeNode("p", "chart-source",
      `K 線到 ${homeTime(plan.barCloseMs)} 收盤${behind > 0 ? `，比現在晚 ${behind} 根` : ""}。價格為 ${homeTime(index.pricesAtMs)}。台北時間，來源 Pionex 公開行情。${period === "1D" || period === "1W" ? "日線與週線在台北時間 08:00 換日。" : ""}`));
  }
  root.replaceChildren(...parts);
  if (chart.isConnected) renderPlanChart(chart, { period, data: plan, plan });
  root.removeAttribute("aria-busy");
}

function renderCoinPlans() {
  const status = document.getElementById("plan-status");
  const { index } = planView;
  const set = (id, text) => { document.getElementById(id).textContent = text; };
  document.getElementById("plan-body").hidden = !index;
  document.getElementById("plan-periods-note").hidden = !index;
  showPageTime(index ? `${homeTime(index.generatedAtMs)} 更新` : "無法核對", "plans");
  if (!index) {
    status.textContent = "還沒有可以顯示的方案。雲端每小時更新一次，請稍後重新整理。";
    document.getElementById("plan-periods").replaceChildren();
    for (const id of ["plan-total", "plan-missing", "plan-examples"]) set(id, "—");
    return;
  }
  const age = Date.now() - index.generatedAtMs;
  const missing = index.coins.filter(coin => Object.values(coin.plans).every(plan => plan.status === "NO_DATA")).length;
  const held = index.coins.filter(coin => coin.plans[planView.period].reason === "REGIME_UNAVAILABLE").length;
  const planned = index.coins.filter(coin => PLAN_FILTERS[planView.filter].includes(coin.class) && Object.values(coin.plans)
    .some(plan => ["long", "short"].includes(planState(plan, coin.price).tone)));
  status.textContent = `${age > PLAN_STALE_MS ? `資料已經 ${Math.floor(age / 3_600_000)} 小時沒有更新。` : ""}${
    held ? `${planView.period} 有 ${held} 個幣種因市場狀態資料過期，暫時不列方案。` : ""}`;
  set("plan-total", `${index.coins.length} 個 USDT 幣種`);
  set("plan-missing", `${missing} 個`);
  set("plan-examples", planned.length
    ? `${planned.slice(0, 3).map(coin => coin.id).join("、")}${planned.length > 3 ? ` 等 ${planned.length} 個` : ""}` : "目前沒有");
  renderPlanPeriods();
  renderPlanList();
  renderPlanDetail();
}

// The page loads its data when it is first opened, because the list is large.
async function loadCoinPlans({ again = false } = {}) {
  if (planView.loading || (planView.index && !again)) return planView.loading;
  const read = path => fetch(path, { cache: "no-store" }).then(response => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  });
  planView.loading = Promise.allSettled([
    read("./data/coin-plans/index.json"), read("./data/strategy.json")
  ]).then(([plans, strategy]) => {
    planView.index = coinPlansAreSafe(plans.value) ? plans.value : null;
    planView.details.clear();
    planView.verdicts = new Map((strategy.value?.qualification?.records || [])
      .filter(record => record.latest).map(record => [record.strategyId, record.research]));
    if (planView.index) openPeriodWithPlans();
    renderCoinPlans();
  }).finally(() => { planView.loading = null; });
  return planView.loading;
}

document.getElementById("plan-search").addEventListener("input", event => {
  planView.query = event.target.value;
  planView.rows = PLAN_PAGE_ROWS;
  if (planView.index) renderPlanList();
});
document.getElementById("plan-filter").addEventListener("click", event => {
  const chosen = event.target.closest("[data-kind]");
  if (!chosen) return;
  planView.filter = chosen.dataset.kind;
  for (const tab of event.currentTarget.children) tab.setAttribute("aria-pressed", String(tab === chosen));
  planView.rows = PLAN_PAGE_ROWS;
  if (planView.index) { openPeriodWithPlans(); renderCoinPlans(); }
});
document.getElementById("plan-only").addEventListener("change", event => {
  planView.onlyPlans = event.target.checked;
  planView.rows = PLAN_PAGE_ROWS;
  if (planView.index) renderPlanList();
});
document.getElementById("plan-more").addEventListener("click", () => {
  planView.rows += PLAN_PAGE_ROWS;
  renderPlanList();
});
