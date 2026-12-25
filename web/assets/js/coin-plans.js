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
  LEVELS_NOT_POSSIBLE: "波動太大，算不出合理的停損或目標。",
  NONE_FITS: "測試過的策略在這種狀況下都不合格，先不要交易。",
  NO_SIGNAL: "有合格的策略，但還沒出現進場訊號。"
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
const planClock = new Intl.DateTimeFormat("zh-TW", {
  timeZone: "Asia/Taipei", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23"
});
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

// How far the price has moved from the entry: 1 is the target, −1 is the stop.
function planMoved(plan, price) {
  const goal = price - plan.entry;
  const level = Math.sign(goal) === Math.sign(plan.target - plan.entry) ? plan.target : plan.stop;
  return level === plan.target ? goal / (level - plan.entry) : -goal / (level - plan.entry);
}
const PLAN_NEAR = 0.25;

// Where the price stands now, as a bar from the stop to the target and one sentence.
function planPosition(plan, price) {
  if (plan.status !== "PLAN" || !Number.isFinite(price)) return [];
  const place = value => Math.min(Math.max((value - plan.stop) / (plan.target - plan.stop), 0), 1) * 100;
  const entry = place(plan.entry);
  const bar = homeNode("div", "plan-track", homeNode("i", "to-stop"), homeNode("i", "to-target"), homeNode("b", ""),
    ...[["停損", 0], ["進場", entry], ["目標", 100]].map(([name, left]) => {
      const label = homeNode("span", "", name);
      label.style.left = `${left}%`;
      label.style.transform = `translateX(-${left}%)`;
      return label;
    }));
  bar.setAttribute("aria-hidden", "true");
  bar.style.setProperty("--entry", `${entry}%`);
  bar.style.setProperty("--price", `${place(price)}%`);
  const moved = planMoved(plan, price);
  const share = `${Math.round(Math.abs(moved) * 100)}%`;
  const away = Math.abs(price / plan.entry - 1) * 100;
  const where = `現價比進場價${price < plan.entry ? "低" : "高"} ${away.toFixed(2)}%`;
  const ratio = Math.abs(plan.target - price) / Math.abs(price - plan.stop);
  const text = planEnding(plan, price) ? `${planEnding(plan, price)}，這個方案已結束，不要追價。`
    : Math.abs(moved) <= PLAN_NEAR ? `${where}，還在進場價附近。`
      : moved < 0 ? `${where}，往停損走了 ${share}。`
        : `${where}，往目標走了 ${share}。以現價計算，報酬／風險只剩 ${ratio.toFixed(1)} 倍。`;
  return [bar, homeNode("p", "", text)];
}

// A plan also has a mark, so colour is not the only sign of its direction.
function planState(plan, price) {
  if (plan.status === "PLAN" && !plan.strategy) {
    // The shape of the chart alone. No strategy was tested here, so it counts as no plan.
    return { tone: "none", mark: "",
      text: `線圖偏${plan.direction === "LONG" ? "多" : "空"}，未測試${planEnding(plan, price) ? "（已結束）" : ""}` };
  }
  if (plan.status === "PLAN") {
    const side = plan.direction === "LONG" ? "long" : "short";
    const text = `${side === "long" ? "做多" : "做空"} · ${globalThis.QookeyStrategyFit.strategyName(plan.strategy)}`;
    return planEnding(plan, price)
      ? { tone: "ended", mark: "×", text: `${text}（已結束）` }
      : { tone: side, mark: side === "long" ? "▲" : "▼", text };
  }
  if (plan.status === "WAIT") {
    return { tone: "wait", mark: "", text: { NONE_FITS: "先不要交易", NO_SIGNAL: "等訊號" }[plan.reason] ?? "觀望" };
  }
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

// The side of the averages in the present situation. It is a trend, not a plan.
const planTrend = plan => ({ UP: "long", DOWN: "short", MIXED: "wait" })[plan.situation?.split("_")[0]];

// How many coins stand in a rising or falling order, and how many have a plan, by period.
function planCounts() {
  const coins = planView.index.coins.filter(coin => PLAN_FILTERS[planView.filter].includes(coin.class));
  return Object.keys(PLAN_PERIODS).map(period => {
    const count = { long: 0, wait: 0, short: 0 };
    let plans = 0;
    coins.forEach(coin => {
      const plan = coin.plans[period];
      const trend = planTrend(plan);
      if (trend) count[trend] += 1;
      if (["long", "short"].includes(planState(plan, coin.price).tone)) plans += 1;
    });
    return { period, count, plans };
  });
}

function renderPlanPeriods(counts = planCounts()) {
  const root = document.getElementById("plan-periods");
  const focused = [...root.children].indexOf(document.activeElement);
  planView.counts = JSON.stringify(counts);
  root.replaceChildren(...counts.map(({ period, count, plans }) => {
    const bar = homeNode("span", "plan-share");
    Object.entries(count).filter(([, value]) => value).forEach(([tone, value]) => {
      const part = homeNode("i", tone);
      part.style.flexGrow = value;
      bar.append(part);
    });
    const button = homeNode("button", "plan-period",
      homeNode("span", "", homeNode("strong", "", period), homeNode("small", "", "看這個週期")), bar,
      homeNode("small", "", homeNode("b", "long", `▲ ${count.long}`), homeNode("i", "plan-period-dot", " · "), homeNode("b", "short", `▼ ${count.short}`)));
    button.type = "button";
    button.setAttribute("aria-pressed", String(period === planView.period));
    button.setAttribute("aria-label",
      `${PLAN_PERIODS[period].label}：多頭排列 ${count.long}、空頭排列 ${count.short}、方向不明 ${count.wait}，有合格方案 ${plans}`);
    button.addEventListener("click", () => {
      planView.period = period;
      planView.periodChosen = true;
      planView.rows = PLAN_PAGE_ROWS;
      renderCoinPlans();
      document.querySelector("#plan-periods [aria-pressed='true']").focus();
    });
    return button;
  }));
  root.children[focused]?.focus({ preventScroll: true });
}

// Everything in a row that changes with the price.
function fillPlanRow(button, coin) {
  const plan = coin.plans[planView.period];
  const state = planState(plan, coin.price);
  const { situationName } = globalThis.QookeyStrategyFit;
  const chips = homeNode("span", "plan-chips", ...Object.keys(PLAN_PERIODS).map(period => {
    const item = coin.plans[period];
    const trend = planTrend(item);
    const chip = homeNode("i", `plan-chip ${trend ?? "none"}`, `${period}${{ long: "▲", short: "▼" }[trend] ?? ""}`);
    chip.title = `${period}：${trend ? situationName(item.situation) : planState(item, coin.price).text}`;
    return chip;
  }));
  const text = plan.situation && ["NONE_FITS", "NO_SETUP"].includes(plan.reason) ? situationName(plan.situation) : state.text;
  const away = state.mark && state.tone !== "ended" ? ` · 離進場 ${planPercent(coin.price, plan.entry)}` : "";
  button.replaceChildren(button.firstChild,
    homeNode("span", "plan-row-name", homeNode("strong", "", coin.id),
      ` ${coin.market === "PERP" ? "合約" : "現貨"}`),
    homeNode("span", "plan-row-price", planPrice(coin.price), planChange(coin)),
    homeNode("span", `plan-row-state ${state.tone}`, `${text}${away}`), chips);
}

function renderPlanList() {
  const coins = planCoins();
  const list = document.getElementById("plan-list");
  list.replaceChildren(...coins.slice(0, planView.rows).map(coin => {
    const button = homeNode("button", "plan-row coin-row", globalThis.QookeyLiveMarket.coinMark(coin.id));
    fillPlanRow(button, coin);
    button.type = "button";
    button.dataset.coin = coin.id;
    button.setAttribute("aria-pressed", String(coin.id === planView.coin));
    button.addEventListener("click", () => {
      planView.coin = coin.id;
      // A reload or a bookmark opens the same coin.
      window.history.replaceState(window.history.state, "", `#plans/${encodeURIComponent(coin.id)}`);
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
  watchPlanCoins();
  const more = document.getElementById("plan-more");
  more.hidden = coins.length <= planView.rows;
  document.getElementById("plan-count").textContent = coins.length
    ? `${coins.length} 個幣種，依 24 小時成交額排列`
    : planView.onlyPlans ? "目前沒有幣種有合格的方案。" : "找不到符合的幣種。";
}

// Returns a function that moves the line of the current price.
// trades: [{ enteredAtMs, entryPrice, exitedAtMs?, exitPrice, short, won, chosen }] draws where a
// simulated trade began and ended. Without an exit time it is still open.
function renderPlanChart(root, { id, period, data, plan, price, trades = [] }) {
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
    .concat(levels.map(([, value]) => value), trades.flatMap(trade => [trade.entryPrice, trade.exitPrice]), data.ema20, data.ema50, price).filter(Number.isFinite);
  const margin = (Math.max(...values) - Math.min(...values)) * 0.05 || Math.max(...values) * 0.005;
  const low = Math.max(Math.min(...values) - margin, 0);
  const high = Math.max(...values) + margin;
  const slot = 100 / candles.length;
  const x = index => (index + 0.5) * slot;
  const y = value => ((high - value) / (high - low)) * 100;

  const plot = homeNode("div", "plan-chart-plot");
  plot.tabIndex = 0;
  plot.setAttribute("role", "img");
  plot.setAttribute("aria-label", `${id} ${PLAN_PERIODS[period].label} K 線圖，左右鍵可逐根查看`);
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
  const now = homeNode("div", "plan-now-line", homeNode("span", ""));
  plot.append(svg, cursor, now);
  const showNow = value => {
    now.hidden = !Number.isFinite(value);
    now.style.top = `${Math.min(Math.max(y(value), 0), 100)}%`;
    now.firstChild.textContent = `現價 ${planPrice(value)}`;
  };
  showNow(price);
  // Labels keep their distance when two levels are close to each other.
  let previous = -Infinity;
  levels.slice().sort((left, right) => right[1] - left[1]).forEach(([name, value, tone]) => {
    svg.append(shape("path", { class: `level ${tone}`, d: `M0 ${y(value)} H100` }));
    previous = Math.max(y(value), previous + 8);
    const label = homeNode("span", `plan-level ${tone}`, `${name} ${planPrice(value)}`);
    label.style.top = `${previous}%`;
    plot.append(label);
  });

  const step = candles[1].time - candles[0].time;
  const at = time => x(Math.min(Math.max(Math.floor((time - candles[0].time) / step), 0), candles.length - 1));
  const mark = (name, left, value, text) => {
    const sign = homeNode("i", `trade-mark ${name}`, text);
    sign.style.left = `${left}%`;
    sign.style.top = `${y(value)}%`;
    sign.setAttribute("aria-hidden", "true");
    plot.append(sign);
  };
  // The chosen trade comes last, so it lies above the others.
  trades.slice().sort((one, other) => one.chosen - other.chosen).forEach(trade => {
    const [from, to] = [at(trade.enteredAtMs), trade.exitedAtMs ? at(trade.exitedAtMs) : x(candles.length - 1)];
    const chosen = trade.chosen ? " chosen" : "";
    svg.append(shape("path", { class: `trade ${trade.won ? "won" : "lost"}${chosen}`,
      d: `M${from} ${y(trade.entryPrice)} L${to} ${y(trade.exitPrice)}` }));
    mark(`${trade.short ? "short" : "long"}${chosen}`, from, trade.entryPrice, trade.short ? "▼" : "▲");
    if (trade.exitedAtMs) mark(`exit${chosen}`, to, trade.exitPrice, "✕");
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
    ...[["rise", "上漲"], ["fall", "下跌"], ...(data.ema20.length ? [["ema20", "EMA20"], ["ema50", "EMA50"]] : [])].map(([tone, text]) =>
      homeNode("span", "", homeNode("i", tone), text)));
  root.replaceChildren(readout, plot, axis, legend);
  return showNow;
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
  const answer = globalThis.QookeyStrategyFit.sentence(period, plan);
  if (answer && (plan.strategy || plan.reason === "NONE_FITS")) {
    text = [answer];
  } else if (plan.status === "PLAN") {
    text = [answer, `線圖目前符合「${PLAN_FAMILIES[plan.family]}」的條件，以下價位只供參考。`, planVerdict(plan.family)];
  } else if (planBreaks(plan)) {
    text = [`${answer || PLAN_WAIT_REASONS.NO_SETUP}線圖上，收盤突破 `, number(plan.range.high, "long"), " 或跌破 ",
      number(plan.range.low, "short"), "，且成交量達到平均，才算突破。"];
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

// The details of one coin, read once for each refresh. Nothing when they cannot be read.
async function readPlanPeriods(coin) {
  const { index, details } = planView;
  if (!details.has(coin.file)) {
    try {
      const response = await fetch(`./data/coin-plans/${coin.file}.json`, { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const { periods } = await response.json();
      if (planView.index !== index) return periods;
      details.set(coin.file, periods);
    } catch {
      return null;
    }
  }
  return details.get(coin.file);
}

async function renderPlanDetail() {
  const root = document.getElementById("plan-detail");
  const { period, coin: id, index } = planView;
  const coin = index.coins.find(item => item.id === id) || index.coins[0];
  if (!coin) return;
  root.setAttribute("aria-busy", "true");
  const periods = await readPlanPeriods(coin);
  // Another coin or period was chosen while this one was loading.
  if (planView.period !== period || planView.coin !== id || planView.index !== index) return;
  const plan = periods ? periods[period] || { status: "PENDING" } : { status: "UNREADABLE" };
  document.getElementById("plan-detail-heading").textContent = `${coin.id} 的方案`;
  const chart = homeNode("div", "plan-chart");
  const quote = homeNode("div", "");
  const position = homeNode("div", "plan-position");
  let judgement = planJudgement(coin, period, plan);
  let showNow = () => {};
  // The parts that follow the price. A trade fills them again.
  planView.fillDetail = () => {
    quote.replaceChildren(homeNode("strong", "", planPrice(coin.price)), homeNode("p", "", planChange(coin), "24 小時"),
      homeNode("small", coin.tradeMs ? "live" : "", coin.tradeMs
        ? `即時成交 ${planClock.format(coin.tradeMs)}` : `每小時更新 ${homeTime(index.pricesAtMs)}`));
    position.replaceChildren(...planPosition(plan, coin.price));
    const next = planJudgement(coin, period, plan);
    if (next.textContent !== judgement.textContent) { judgement.replaceWith(next); judgement = next; }
    showNow(coin.price);
  };
  planView.fillDetail();
  const chartLink = homeNode("a", "", "K 線圖");
  chartLink.href = `#chart/${encodeURIComponent(coin.id)}`;
  chartLink.setAttribute("aria-label", `在 K 線圖打開 ${coin.id}`);
  const parts = [
    homeNode("div", "plan-coin", globalThis.QookeyLiveMarket.coinMark(coin.id),
      homeNode("div", "", homeNode("h3", "", `${coin.id} / USDT`),
        homeNode("p", "", `${coin.market === "PERP" ? "永續合約" : "現貨"} · ${PLAN_CLASSES[coin.class]} `, chartLink)),
      quote),
    judgement, position,
    ...planSummary(plan)
  ];
  if (plan.candles?.length > 1) parts.push(chart);
  parts.push(...globalThis.QookeyStrategyFit.panel(coin, period, plan));
  if (plan.facts) {
    parts.push(homeNode("h4", "", "判斷依據"), homeNode("dl", "plan-facts", ...planFacts(plan.facts, coin).map(([name, value, tone]) =>
      homeNode("div", "", homeNode("dt", "", name), homeNode("dd", tone, value)))));
  }
  if (plan.barCloseMs) {
    const behind = Math.floor((Date.now() - plan.barCloseMs) / PLAN_PERIODS[period].step);
    parts.push(homeNode("p", "chart-source",
      `K 線到 ${homeTime(plan.barCloseMs)} 收盤${behind > 0 ? `，比現在晚 ${behind} 根` : ""}。台北時間，來源 Pionex 公開行情。${period === "1D" || period === "1W" ? "日線與週線在台北時間 08:00 換日。" : ""}`));
  }
  root.replaceChildren(...parts);
  if (chart.isConnected) showNow = renderPlanChart(chart, { id: coin.id, period, data: plan, plan, price: coin.price });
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
    for (const id of ["plan-total", "plan-examples", "plan-coverage"]) set(id, "—");
    return;
  }
  const age = Date.now() - index.generatedAtMs;
  const missing = index.coins.filter(coin => Object.values(coin.plans).every(plan => plan.status === "NO_DATA")).length;
  const held = index.coins.filter(coin => coin.plans[planView.period].reason === "REGIME_UNAVAILABLE").length;
  const planned = index.coins.filter(coin => PLAN_FILTERS[planView.filter].includes(coin.class) && Object.values(coin.plans)
    .some(plan => ["long", "short"].includes(planState(plan, coin.price).tone)));
  status.textContent = `${age > PLAN_STALE_MS ? `資料已經 ${Math.floor(age / 3_600_000)} 小時沒有更新。` : ""}${
    held ? `${planView.period} 有 ${held} 個幣種因市場狀態資料過期，暫時不列方案。` : ""}${
    missing ? `${missing} 個幣種沒有 K 線。` : ""}`;
  set("plan-total", `${number(index.coins.length, 0)} 個`);
  set("plan-examples", planned.length
    ? `${planned.slice(0, 3).map(coin => coin.id).join("、")}${planned.length > 3 ? ` 等 ${planned.length} 個` : ""}` : "目前沒有");
  const { all, fitting } = globalThis.QookeyStrategyFit.coverage();
  set("plan-coverage", all ? `${all} 種裡有 ${fitting} 種` : "—");
  renderPlanPeriods();
  renderPlanList();
  return renderPlanDetail();
}

// The newest trade of a pair replaces its hourly price. Returns the coins that changed.
function takeLivePrices(symbols) {
  return planView.index.coins.filter(coin => {
    const trade = !symbols || symbols.has(coin.symbol) ? globalThis.QookeyLiveMarket.livePrice(coin.symbol) : null;
    if (!trade || trade.timeMs <= (coin.tradeMs ?? planView.index.pricesAtMs)) return false;
    Object.assign(coin, { price: trade.price, tradeMs: trade.timeMs });
    return true;
  });
}

// Only the coins on the screen get live prices: the open one and the rows of the list.
const planSeen = new Set();
const planSight = new IntersectionObserver(entries => {
  for (const { target, isIntersecting } of entries) planSeen[isIntersecting ? "add" : "delete"](target);
  followPlanCoins();
});
function followPlanCoins() {
  const ids = new Set([...planSeen].map(element => element.dataset.coin ?? planView.coin));
  globalThis.QookeyLiveMarket.follow("plans",
    planView.index.coins.filter(coin => ids.has(coin.id)).map(coin => coin.symbol));
}
function watchPlanCoins() {
  planSight.disconnect();
  planSeen.clear();
  for (const element of document.querySelectorAll("#plan-detail, #plan-list .plan-row")) planSight.observe(element);
}
document.addEventListener("qookey-prices", ({ detail }) => {
  if (!planView.index) return;
  const changed = takeLivePrices(detail);
  for (const coin of changed) {
    const row = document.querySelector(`#plan-list [data-coin="${CSS.escape(coin.id)}"]`);
    if (row) fillPlanRow(row, coin);
  }
  if (changed.some(coin => coin.id === planView.coin)) planView.fillDetail?.();
  // A plan that has just ended leaves the counts.
  const counts = planCounts();
  if (JSON.stringify(counts) !== planView.counts) renderPlanPeriods(counts);
});

// Opens the page, on one coin when the address names it.
async function openCoinPlans(id) {
  await loadCoinPlans();
  const coin = planView.index?.coins.find(item => item.id === id);
  if (!coin) return;
  Object.assign(planView, { coin: coin.id, query: "", onlyPlans: false });
  document.getElementById("plan-search").value = "";
  document.getElementById("plan-only").checked = false;
  const filter = Object.keys(PLAN_FILTERS).find(name => PLAN_FILTERS[name].includes(coin.class)) ?? planView.filter;
  choosePlanFilter(filter);
  // A period in which this coin has a plan, if there is one.
  planView.period = [planView.period, ...Object.keys(PLAN_PERIODS)].find(period =>
    ["long", "short"].includes(planState(coin.plans[period], coin.price).tone)) ?? planView.period;
  planView.rows = Math.max(PLAN_PAGE_ROWS, planCoins().indexOf(coin) + 10);
  await renderCoinPlans();
  const list = document.getElementById("plan-list");
  const row = list.querySelector("[aria-pressed='true']");
  if (row) list.scrollTop += row.getBoundingClientRect().top - list.getBoundingClientRect().top;
  document.querySelector("#view-plans .plan-detail").scrollIntoView({ block: "start", behavior: "instant" });
}

// The page loads its data when it is first opened, because the list is large.
async function loadCoinPlans({ again = false } = {}) {
  if (planView.loading || (planView.index && !again)) return planView.loading;
  const read = path => fetch(path, { cache: "no-store" }).then(response => {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  });
  planView.loading = Promise.allSettled([
    read("./data/coin-plans/index.json"), read("./data/strategy.json"), globalThis.QookeyStrategyFit.load()
  ]).then(([plans, strategy]) => {
    planView.index = coinPlansAreSafe(plans.value) ? plans.value : null;
    planView.details.clear();
    planView.verdicts = new Map((strategy.value?.qualification?.records || [])
      .filter(record => record.latest).map(record => [record.strategyId, record.research]));
    if (planView.index) {
      takeLivePrices();
      openPeriodWithPlans();
    }
    renderCoinPlans();
  }).finally(() => { planView.loading = null; });
  return planView.loading;
}

document.getElementById("plan-search").addEventListener("input", event => {
  planView.query = event.target.value;
  planView.rows = PLAN_PAGE_ROWS;
  if (planView.index) renderPlanList();
});
function choosePlanFilter(filter) {
  planView.filter = filter;
  for (const tab of document.getElementById("plan-filter").children) {
    tab.setAttribute("aria-pressed", String(tab.dataset.kind === filter));
  }
}
document.getElementById("plan-filter").addEventListener("click", event => {
  const chosen = event.target.closest("[data-kind]");
  if (!chosen) return;
  choosePlanFilter(chosen.dataset.kind);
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
