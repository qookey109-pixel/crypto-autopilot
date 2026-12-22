// Read-only view of the recurring simulated account. Loaded before app.js, which
// supplies escapeHtml, number and formatTrustedTime by the time these run.

// The account decides every two hours. Later than this means a run was missed.
const PAPER_ACCOUNT_LATE_MS = 5 * 60 * 60 * 1000;

const PAPER_DECISIONS = {
  NO_TRADE: ["不交易", "neutral"],
  REVIEW_REQUIRED: ["需要檢查", "pending"],
  COMMITTED: ["模擬交易中", "pass"]
};
const PAPER_REASONS = {
  NO_ELIGIBLE_STRATEGY: "還沒有通過驗證的策略",
  NO_QUALIFIED_CANDIDATE: "沒有符合條件的交易",
  NO_QUALIFIED_STRATEGY_OUTPUT: "合格策略沒有給出交易",
  QUALIFIED_CANDIDATES: "有符合條件的交易",
  REGIME_UNAVAILABLE: "這次沒有大盤狀態",
  MARKET_CONTEXT_UNAVAILABLE: "沒有大盤資料",
  MARKET_INPUT_REVIEW_REQUIRED: "行情資料不完整",
  CANDIDATE_SELECTION_REVIEW_REQUIRED: "候選交易需要檢查"
};
const PAPER_REGIMES = {
  ALT_EXPANSION: "山寨幣走強",
  BTC_CONCENTRATION: "資金集中 BTC",
  BROAD_RISK_OFF: "全面避險",
  MIXED: "方向不一",
  INSUFFICIENT: "資料不足"
};
const PAPER_FAMILIES = {
  TREND_FOLLOWING: "趨勢跟隨",
  BREAKOUT: "突破",
  MOMENTUM: "動能",
  MEAN_REVERSION: "均值回歸",
  HIGH_VOLATILITY_TREND: "高波動趨勢",
  LOW_VOLATILITY_RANGE: "低波動區間"
};
const PAPER_EXITS = {
  STOP: "停損",
  STOP_GAP: "停損（跳空）",
  STOP_SAME_BAR_COLLISION: "停損（同一根 K 線也觸及停利）",
  TARGET: "停利",
  TARGET_GAP: "停利（跳空）",
  TARGET_SAME_BAR_COLLISION: "停利（同一根 K 線也觸及停損）",
  END_OF_DATA: "資料結束"
};
const PAPER_SIDES = { LONG: "做多", SHORT: "做空" };

// An unknown code stays visible instead of being guessed.
const paperLabel = (labels, code) => (Object.hasOwn(labels, code) ? labels[code] : String(code));

function paperUsd(value, { signed = false } = {}) {
  if (!Number.isFinite(value)) return "—";
  const amount = Math.abs(value).toLocaleString("en-US", {
    minimumFractionDigits: 2, maximumFractionDigits: 2
  });
  const isZero = Number(Math.abs(value).toFixed(2)) === 0;
  const sign = isZero ? "" : value < 0 ? "−" : signed ? "+" : "";
  return `${sign}US$${amount}`;
}

function paperPercent(value, { signed = false } = {}) {
  if (!Number.isFinite(value)) return "—";
  const isZero = Number(Math.abs(value).toFixed(2)) === 0;
  const sign = isZero ? "" : value < 0 ? "−" : signed ? "+" : "";
  return `${sign}${Math.abs(value).toFixed(2)}%`;
}

function paperAccountIsSafe(projection) {
  const boundary = projection?.safetyBoundary || {};
  const { account, performance, decisions } = projection || {};
  return projection?.schema === "qookey-paper-account-projection-v0.1"
    && projection.authority === false
    && projection.mode === "PAPER_ONLY"
    && projection.status === "READY"
    && Object.keys(boundary).length > 0
    && Object.values(boundary).every(value => value === false)
    && ["initialEquityUsd", "equityUsd", "cashUsd", "realizedPnlUsd", "unrealizedPnlUsd"]
      .every(key => Number.isFinite(account?.[key]))
    && typeof performance?.hasTraded === "boolean"
    && Array.isArray(projection.positions)
    && projection.positions.length === account.openPositionCount
    && Array.isArray(projection.trades)
    && projection.trades.length === performance.closedTradeCount
    && Array.isArray(projection.equity)
    && Array.isArray(projection.latestMarkets)
    && Array.isArray(decisions?.recent)
    && decisions.recent.length > 0
    && Number.isInteger(decisions.total);
}

function paperDecisionReason(decision) {
  const reasons = decision.reasonCodes.map(code => paperLabel(PAPER_REASONS, code));
  const failure = decision.marketFailure ? `（${decision.marketFailure}）` : "";
  return `${reasons.join("；")}${failure}`;
}

function paperMarketResult(row) {
  if (row.inputStatus !== "ANALYZED") return "資料不足，未評估";
  if (row.matches.length) {
    const names = row.matches.map(match =>
      `${paperLabel(PAPER_FAMILIES, match.family)}（${paperLabel(PAPER_SIDES, match.direction)}）`);
    return `符合型態：${names.join("、")}`;
  }
  return paperLabel({
    NOT_EVALUATED_REGIME_UNAVAILABLE: "沒有大盤狀態，未評估",
    NOT_EVALUATED: "未評估",
    ATTENTION_GATE_REJECTED: "訊號不夠明顯",
    ELIGIBLE_NOT_SELECTED_BY_LIMIT: "超過這次的觀察數量",
    SELECTED: "沒有符合的策略型態"
  }, row.opportunityStatus);
}

function setPaperFields(values) {
  document.querySelectorAll("[data-account]").forEach(element => {
    const key = element.dataset.account;
    if (Object.hasOwn(values, key)) element.textContent = values[key];
  });
}

function setPaperBadge(text, className) {
  document.querySelectorAll('[data-account="badge"]').forEach(element => {
    element.textContent = text;
    element.className = `badge ${className}`;
  });
}

function setPaperRows(id, rows, emptyText) {
  const body = document.getElementById(id);
  const columns = body.closest("table").querySelectorAll("th").length;
  body.innerHTML = rows.length
    ? rows.map(cells => `<tr>${cells.map(cell => `<td>${cell}</td>`).join("")}</tr>`).join("")
    : `<tr><td colspan="${columns}">${escapeHtml(emptyText)}</td></tr>`;
}

function renderPaperAccountUnavailable(projection) {
  const reason = projection?.status === "NOT_BUILT"
    ? "這個版本沒有帶入模擬帳戶的帳本。"
    : "模擬帳戶的帳本沒有通過核對，暫不顯示數字。";
  setPaperBadge("無法核對", "danger");
  setPaperFields(Object.fromEntries(
    [...document.querySelectorAll("[data-account]")]
      .map(element => [element.dataset.account, "—"])
      .filter(([key]) => key !== "badge")));
  setPaperFields({ latest: reason });
  document.getElementById("home-paper-observed").textContent = "最近模擬決策：時間未提供";
  document.getElementById("account-decision-summary").textContent = reason;
  document.getElementById("account-curve-empty").textContent = reason;
  document.getElementById("account-curve-empty").hidden = false;
  document.getElementById("account-chart").hidden = true;
  for (const id of ["account-position-table", "account-trade-table",
    "account-decision-table", "account-market-table"]) {
    setPaperRows(id, [], reason);
  }
}

function renderPaperAccount(projection) {
  if (!paperAccountIsSafe(projection)) {
    renderPaperAccountUnavailable(projection);
    return;
  }
  const { account, performance, decisions, positions, trades } = projection;
  const latest = decisions.recent[0];
  const late = Date.now() - latest.decidedAtMs > PAPER_ACCOUNT_LATE_MS;
  const closed = performance.closedTradeCount;
  const noTrades = "尚無交易";

  if (late) setPaperBadge("比排定時間晚", "pending");
  else if (positions.length) setPaperBadge(`持倉 ${positions.length} 筆`, "pass");
  else setPaperBadge("沒有持倉", "neutral");

  const [decision] = PAPER_DECISIONS[latest.state] || [latest.state];
  setPaperFields({
    equity: paperUsd(account.equityUsd),
    initial: `起始 ${paperUsd(account.initialEquityUsd)}`,
    cash: paperUsd(account.cashUsd),
    pnl: paperUsd(performance.totalPnlUsd, { signed: true }),
    return: `報酬率 ${paperPercent(performance.returnPct, { signed: true })}`,
    realized: paperUsd(account.realizedPnlUsd, { signed: true }),
    unrealized: paperUsd(account.unrealizedPnlUsd, { signed: true }),
    fees: paperUsd(performance.feesUsd),
    "open-count": `${positions.length} 筆`,
    "decision-count": `${number(decisions.total, 0)} 次`,
    "win-rate": closed ? paperPercent(performance.winRatePct) : noTrades,
    "closed-count": closed ? `${closed} 筆已結束，${performance.winCount} 筆獲利` : "還沒有已結束的交易",
    drawdown: performance.hasTraded ? paperPercent(performance.maxDrawdownPct) : noTrades,
    "profit-factor": performance.profitFactor !== null ? number(performance.profitFactor, 2)
      : closed ? "沒有虧損交易" : noTrades,
    latest: `最近一次決策：${formatTrustedTime(latest.decidedAtMs)}，${decision}。原因：${paperDecisionReason(latest)}。${
      late ? "之後超過 5 小時沒有新紀錄，排程可能延遲。" : ""}`
  });
  document.getElementById("home-paper-observed").textContent =
    `最近模擬決策：${formatTrustedTime(latest.decidedAtMs)}`;

  const symbol = value => `<strong>${escapeHtml(value.replace(/_USDT_PERP$/, ""))}</strong>`;
  const side = value => escapeHtml(paperLabel(PAPER_SIDES, value));
  const time = value => `<time>${escapeHtml(formatTradeTime(value))}</time>`;
  const pnl = value => `<span class="${value < 0 ? "cell-pending" : "cell-pass"}">${paperUsd(value, { signed: true })}</span>`;
  const price = value => number(value, 6);

  setPaperRows("account-position-table", positions.map(row => [
    symbol(row.symbol), side(row.side), time(row.enteredAtMs), price(row.entryPrice),
    price(row.markPrice), paperUsd(row.notionalUsd), pnl(row.unrealizedPnlUsd),
    price(row.stopPrice), price(row.targetPrice)
  ]), "目前沒有持倉，資金全部是現金。");

  setPaperRows("account-trade-table", trades.map(row => [
    symbol(row.symbol), side(row.side), time(row.enteredAtMs), time(row.exitedAtMs),
    price(row.entryPrice), price(row.exitPrice), escapeHtml(paperLabel(PAPER_EXITS, row.exitReason)),
    paperUsd(row.feesUsd), pnl(row.netPnlUsd)
  ]), "還沒有任何模擬交易。策略通過驗證並接上帳戶後，成交會列在這裡。");

  const counts = Object.entries(decisions.byState)
    .map(([state, count]) => `${(PAPER_DECISIONS[state] || [state])[0]} ${number(count, 0)} 次`);
  const shown = decisions.recent.length < decisions.total
    ? `下表是最近 ${decisions.recent.length} 次。` : "";
  document.getElementById("account-decision-summary").textContent =
    `從 ${formatTrustedTime(decisions.firstDecidedAtMs)}起，共 ${number(decisions.total, 0)} 次決策：${counts.join("、")}。${shown}`;
  setPaperRows("account-decision-table", decisions.recent.map(row => {
    const [label, className] = PAPER_DECISIONS[row.state] || [row.state, "neutral"];
    const run = /^\d+$/.test(String(row.githubRunId))
      ? `<a href="https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/${row.githubRunId}" target="_blank" rel="noopener noreferrer">執行紀錄 ↗</a>`
      : "—";
    return [
      time(row.decidedAtMs), `<span class="badge ${className}">${escapeHtml(label)}</span>`,
      escapeHtml(paperDecisionReason(row)),
      row.regime === null ? "未取得" : escapeHtml(paperLabel(PAPER_REGIMES, row.regime)),
      paperUsd(row.equityUsd), number(row.openPositionCount, 0), run
    ];
  }), "還沒有決策紀錄。");

  setPaperRows("account-market-table", projection.latestMarkets.map(row => [
    symbol(row.symbol), price(row.close), number(row.rsi14, 1),
    Number.isFinite(row.close) && Number.isFinite(row.ema20)
      ? (row.close >= row.ema20 ? "在均線上方" : "在均線下方") : "—",
    escapeHtml(paperMarketResult(row))
  ]), "這次決策沒有取得可用的市場資料。");

  renderPaperAccountCurve(projection);
}

function paperTicks(low, high) {
  const rough = (high - low) / 6;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map(factor => factor * power).find(value => value >= rough);
  const ticks = [];
  for (let value = Math.ceil(low / step) * step; value <= high; value += step) ticks.push(value);
  return { ticks, digits: step >= 1 ? 0 : 2 };
}

function renderPaperAccountCurve({ account, performance, equity }) {
  const empty = document.getElementById("account-curve-empty");
  const root = document.getElementById("account-chart");
  // A flat line without a single trade would look like a result.
  const drawable = performance.hasTraded && equity.length > 1;
  empty.hidden = drawable;
  root.hidden = !drawable;
  root.replaceChildren();
  if (!drawable) {
    empty.textContent = performance.hasTraded
      ? "只有一次決策紀錄，還畫不出曲線。"
      : `還沒有任何模擬交易，淨值維持在起始的 ${paperUsd(account.initialEquityUsd)}。有第一筆交易後，這裡會畫出曲線。`;
    return;
  }

  const initial = account.initialEquityUsd;
  const values = equity.map(point => point.equityUsd);
  const span = Math.max(...values, initial) - Math.min(...values, initial) || initial * 0.001;
  const low = Math.min(...values, initial) - span * 0.08;
  const high = Math.max(...values, initial) + span * 0.08;
  const start = equity[0].atMs;
  const duration = equity.at(-1).atMs - start || 1;
  const x = point => ((point.atMs - start) / duration) * 100;
  const y = value => ((high - value) / (high - low)) * 100;

  const node = (name, className, text = "") => {
    const element = document.createElement(name);
    element.className = className;
    element.textContent = text;
    return element;
  };
  const shape = (name, attributes) => {
    const element = document.createElementNS("http://www.w3.org/2000/svg", name);
    Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value));
    return element;
  };

  const plot = node("div", "account-chart-plot");
  plot.tabIndex = 0;
  plot.setAttribute("role", "img");
  plot.setAttribute("aria-label",
    `帳戶淨值曲線，${equity.length} 次決策，從 ${paperUsd(values[0])} 到 ${paperUsd(values.at(-1))}。每次決策的淨值列在模擬交易頁。`);
  const svg = shape("svg", { viewBox: "0 0 100 100", preserveAspectRatio: "none", "aria-hidden": "true" });
  const { ticks, digits } = paperTicks(low, high);
  for (const tick of ticks) {
    svg.append(shape("path", { class: "grid", d: `M0 ${y(tick)} H100` }));
    const label = node("span", "account-chart-tick", tick.toLocaleString("en-US", {
      minimumFractionDigits: digits, maximumFractionDigits: digits
    }));
    label.style.top = `${y(tick)}%`;
    plot.append(label);
  }
  const line = equity.map((point, index) => `${index ? "L" : "M"}${x(point).toFixed(3)} ${y(point.equityUsd).toFixed(3)}`).join(" ");
  svg.append(
    shape("path", { class: "initial", d: `M0 ${y(initial)} H100` }),
    shape("path", { class: "line", d: line })
  );
  const cursor = node("div", "account-chart-cursor");
  const dot = node("div", "account-chart-dot");
  plot.append(svg, cursor, dot);

  const readout = node("p", "account-chart-readout");
  readout.setAttribute("aria-live", "polite");
  const axis = node("div", "account-chart-axis");
  axis.append(node("span", "", formatTradeTime(start)), node("span", "", formatTradeTime(equity.at(-1).atMs)));

  let selected = equity.length - 1;
  const select = index => {
    selected = Math.min(Math.max(index, 0), equity.length - 1);
    const point = equity[selected];
    cursor.style.left = dot.style.left = `${x(point)}%`;
    dot.style.top = `${y(point.equityUsd)}%`;
    readout.replaceChildren(
      node("strong", "", paperUsd(point.equityUsd)),
      ` ${formatTrustedTime(point.atMs)}　與起始資金相差 ${paperUsd(point.equityUsd - initial, { signed: true })}`);
  };
  plot.addEventListener("pointermove", event => {
    const box = plot.getBoundingClientRect();
    const target = start + ((event.clientX - box.left) / box.width) * duration;
    let nearest = 0;
    equity.forEach((point, index) => {
      if (Math.abs(point.atMs - target) < Math.abs(equity[nearest].atMs - target)) nearest = index;
    });
    select(nearest);
  });
  plot.addEventListener("pointerleave", () => select(equity.length - 1));
  plot.addEventListener("keydown", event => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step) return;
    event.preventDefault();
    select(selected + step);
  });
  select(selected);
  root.append(readout, plot, axis,
    node("p", "account-chart-note", `虛線是起始資金 ${paperUsd(initial)}。`));
}

async function loadPaperAccount() {
  try {
    renderPaperAccount(await fetchJson("./data/paper-account.json"));
  } catch (error) {
    console.warn("Paper account projection unavailable", error);
    renderPaperAccountUnavailable(null);
  }
}
