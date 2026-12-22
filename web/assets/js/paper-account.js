// Read-only view of the recurring simulated account. Loaded before app.js, which
// supplies escapeHtml, number and formatTrustedTime by the time these run.

// The account decides every two hours. Later than this means a run was missed.
const PAPER_ACCOUNT_LATE_MS = 5 * 60 * 60 * 1000;

// Label and badge class.
const PAPER_DECISIONS = {
  NO_TRADE: ["不交易", "neutral"],
  REVIEW_REQUIRED: ["需要檢查", "pending"],
  COMMITTED: ["模擬交易中", "pass"]
};
const PAPER_DAY_STATES = { COMMITTED: "交易", REVIEW_REQUIRED: "需要檢查" };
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
  MAXIMUM_HOLDING_TIME: "到達持有時間上限",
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

// The account judges the market once a day (UTC), and only that decision holds the result.
function paperDayRegime(decision, decisions) {
  const day = value => new Date(value).toISOString().slice(0, 10);
  return decisions.recent.find(row => row.regime !== null && row.decidedAtMs <= decision.decidedAtMs
    && day(row.decidedAtMs) === day(decision.decidedAtMs)) ?? null;
}

function paperDecisionReason(decision, decisions) {
  const judged = paperDayRegime(decision, decisions);
  const reasons = decision.reasonCodes.map(code => (code === "REGIME_UNAVAILABLE" && judged
    ? `大盤狀態一天判斷一次，已在 ${formatTradeTime(judged.decidedAtMs).slice(-5)} 判斷過`
    : paperLabel(PAPER_REASONS, code)));
  const failure = decision.marketFailure ? `（${decision.marketFailure}）` : "";
  return `${reasons.join("；")}${failure}`;
}

function paperRegimeOf(decision, decisions) {
  if (decision.regime !== null) return paperLabel(PAPER_REGIMES, decision.regime);
  const judged = paperDayRegime(decision, decisions);
  return judged ? `沿用當天判斷：${paperLabel(PAPER_REGIMES, judged.regime)}` : "未取得";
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

// A table without rows gives its place to one line in large type and one sentence.
function setPaperRows(id, rows, title, text = "") {
  const body = document.getElementById(id);
  const wrap = body.closest(".table-wrap");
  body.innerHTML = rows.map(cells => `<tr>${cells.map(cell => `<td>${cell}</td>`).join("")}</tr>`).join("");
  wrap.hidden = !rows.length;
  if (wrap.nextElementSibling?.classList.contains("empty-block")) wrap.nextElementSibling.remove();
  if (!rows.length) {
    wrap.after(homeNode("div", "empty-block", homeNode("i"), homeNode("strong", "", title), ...(text ? [homeNode("p", "", text)] : [])));
  }
}

function renderPaperAccountUnavailable(projection) {
  const reason = projection?.status === "NOT_BUILT"
    ? "這個版本沒有帶入模擬帳戶的帳本。"
    : "模擬帳戶的帳本沒有通過核對，暫不顯示數字。";
  setPaperBadge("無法核對", "danger");
  showPageTime("無法核對", "account");
  setPaperFields(Object.fromEntries(
    [...document.querySelectorAll("[data-account]")]
      .map(element => [element.dataset.account, "—"])
      .filter(([key]) => key !== "badge")));
  setPaperFields({ latest: reason, headline: reason, "regime-day": "無法核對", "day-summary": "無法核對",
    subtitle: "暫時無法核對。", story: reason });
  const day = document.getElementById("home-day");
  day.replaceChildren();
  day.removeAttribute("role");
  day.removeAttribute("aria-label");
  document.getElementById("home-paper-observed").textContent = "最近模擬決策：時間未提供";
  document.getElementById("account-decision-summary").textContent = reason;
  document.getElementById("home-market-regime").textContent = "無法核對";
  document.getElementById("home-market-source").textContent = reason;
  document.getElementById("home-market-charts").replaceChildren();
  document.getElementById("market-cells").replaceChildren();
  document.getElementById("market-note").textContent = reason;
  document.getElementById("account-markets").replaceChildren();
  document.getElementById("account-market").replaceChildren(homeNode("p", "", reason));
  document.querySelectorAll(".account-curve-note").forEach(element => {
    element.textContent = reason;
    element.hidden = false;
  });
  document.querySelectorAll(".account-chart").forEach(element => { element.hidden = true; });
  for (const id of ["account-position-table", "account-trade-table", "account-decision-table"]) {
    setPaperRows(id, [], "暫時無法核對。", reason);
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
  const judged = decisions.recent.find(row => row.regime !== null);
  const closed = performance.closedTradeCount;
  const noTrades = "尚無交易";

  if (late) setPaperBadge("比排定時間晚", "pending");
  else if (positions.length) setPaperBadge(`持倉 ${positions.length} 筆`, "pass");
  else setPaperBadge("沒有持倉", "neutral");

  const [decision] = PAPER_DECISIONS[latest.state] || [latest.state];
  showPageTime(`${homeTime(latest.decidedAtMs)} 最後決策`, "account");
  setPaperFields({
    "last-time": homeTime(latest.decidedAtMs),
    regime: judged ? paperLabel(PAPER_REGIMES, judged.regime) : "未取得",
    "regime-day": judged ? `${paperLabel(PAPER_REGIMES, judged.regime)} · ${paperDay(judged.decidedAtMs)}` : "未取得",
    headline: `${late ? "超過 5 小時沒有新紀錄，排程可能延遲。" : ""}${
      paperPercent(performance.returnPct, { signed: true })}，${
      positions.length ? `持倉 ${positions.length} 筆` : "沒有持倉"}。`,
    equity: paperUsd(account.equityUsd),
    title: `${paperUsd(account.equityUsd)}，`,
    subtitle: performance.hasTraded ? `${[positions.length ? `持倉 ${positions.length} 筆` : "",
      closed ? `已結束 ${closed} 筆` : ""].filter(Boolean).join("，")}。` : "一筆都還沒下。",
    story: performance.hasTraded
      ? "帳戶每 2 小時判斷一次。損益已扣手續費與滑價，還沒有模擬資金費率和強制平倉。"
      : "帳戶從起始資金開始，到現在沒有任何模擬交易。策略通過驗證之前，系統每 2 小時判斷一次，但都選擇不交易。",
    initial: paperUsd(account.initialEquityUsd),
    cash: paperUsd(account.cashUsd),
    pnl: `${paperUsd(performance.totalPnlUsd, { signed: true })} · ${paperPercent(performance.returnPct, { signed: true })}`,
    realized: paperUsd(account.realizedPnlUsd, { signed: true }),
    unrealized: paperUsd(account.unrealizedPnlUsd, { signed: true }),
    fees: paperUsd(performance.feesUsd),
    "win-rate": closed ? `${paperPercent(performance.winRatePct)} · ${closed} 筆中 ${performance.winCount} 筆` : noTrades,
    drawdown: performance.hasTraded ? paperPercent(performance.maxDrawdownPct) : noTrades,
    "profit-factor": performance.profitFactor !== null ? number(performance.profitFactor, 2)
      : closed ? "沒有虧損交易" : noTrades,
    "latest-tag": `${homeTime(latest.decidedAtMs)} · ${decision}`,
    latest: `${paperDecisionReason(latest, decisions)}。${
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
  ]), "目前沒有持倉。", "策略通過驗證、系統下第一筆模擬單之後，這裡會列出來。");

  setPaperRows("account-trade-table", trades.map(row => [
    symbol(row.symbol), side(row.side), time(row.enteredAtMs), time(row.exitedAtMs),
    price(row.entryPrice), price(row.exitPrice), escapeHtml(paperLabel(PAPER_EXITS, row.exitReason)),
    paperUsd(row.feesUsd), pnl(row.netPnlUsd)
  ]), "還沒有任何模擬交易。", "策略通過驗證、系統下第一筆模擬單之後，這裡會列出來。");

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
      escapeHtml(paperDecisionReason(row, decisions)),
      escapeHtml(paperRegimeOf(row, decisions)),
      paperUsd(row.equityUsd), number(row.openPositionCount, 0), run
    ];
  }), "還沒有決策紀錄。");

  renderPaperDay(decisions.recent);
  document.querySelectorAll(".account-chart").forEach(root => renderPaperAccountCurve(projection, root));
  renderPaperMarketCharts(projection);
  renderPaperMarkets(projection);
}

const PAPER_DAY_MS = 24 * 60 * 60 * 1000;
// Two times closer than this share of the line would overlap.
const PAPER_DAY_LABEL_GAP = 14;

// The decisions of the last 24 hours on one line. A hollow dot is a decision without a trade.
function renderPaperDay(recent) {
  const now = Date.now();
  const rows = recent.filter(row => now - row.decidedAtMs < PAPER_DAY_MS);
  const line = document.getElementById("home-day");
  const count = state => rows.filter(row => row.state === state).length;
  const other = ["COMMITTED", "REVIEW_REQUIRED"].filter(count)
    .map(state => `${count(state)} 次${paperLabel(PAPER_DAY_STATES, state)}`);
  setPaperFields({ "day-summary": !rows.length ? "沒有決策紀錄"
    : `${rows.length} 次，${other.length ? other.join("、") : "都不交易"}` });
  line.setAttribute("role", "img");
  const time = row => formatTradeTime(row.decidedAtMs).slice(-5);
  const label = row => `${time(row)} ${(PAPER_DECISIONS[row.state] || [row.state])[0]}`;
  line.setAttribute("aria-label", rows.length
    ? `近 24 小時 ${rows.length} 次決策：${[...rows].reverse().map(label).join("、")}` : "近 24 小時沒有決策紀錄");
  let labelled = Infinity;
  line.replaceChildren(...rows.flatMap((row, index) => {
    // The clock of the reader can be a little behind the clock of the ledger.
    const place = Math.min(100, 100 - ((now - row.decidedAtMs) / PAPER_DAY_MS) * 100);
    const dot = homeNode("i", `day-dot ${{ NO_TRADE: "idle", COMMITTED: "traded" }[row.state] ?? "review"}`);
    dot.title = label(row);
    dot.style.left = `${place}%`;
    dot.style.setProperty("--turn", rows.length - 1 - index);
    if (labelled - place < PAPER_DAY_LABEL_GAP) return [dot];
    labelled = place;
    const text = homeNode("span", "", time(row));
    text.style.left = `${place}%`;
    return [dot, text];
  }), homeNode("small", "", rows.length ? "近 24 小時的決策。空心點是「不交易」。" : "近 24 小時沒有決策紀錄。"));
}

// More dots than this would touch each other.
const PAPER_CURVE_MARKS = 60;

function renderPaperAccountCurve({ account, performance, equity, decisions }, root) {
  const note = root.parentElement.querySelector(".account-curve-note");
  const drawable = equity.length > 1;
  root.hidden = !drawable;
  note.hidden = drawable && performance.hasTraded;
  // Say why the line is flat, so that it does not read as a result.
  note.textContent = performance.hasTraded
    ? "只有一次決策紀錄，還畫不出曲線。"
    : `還沒有任何模擬交易，淨值維持在起始的 ${paperUsd(account.initialEquityUsd)}。`;
  if (!drawable) return;
  const initial = account.initialEquityUsd;
  const states = new Map(decisions.recent.map(row => [row.decidedAtMs, row.state]));
  renderLineChart(root, {
    points: equity.map(point => ({ atMs: point.atMs, value: point.equityUsd })),
    label: `帳戶淨值曲線，${equity.length} 次決策，從 ${paperUsd(equity[0].equityUsd)} 到 ${paperUsd(equity.at(-1).equityUsd)}。每次決策的淨值列在模擬交易頁。`,
    describe: point => [paperUsd(point.value),
      `${formatTrustedTime(point.atMs)}　與起始資金相差 ${paperUsd(point.value - initial, { signed: true })}`],
    axisTime: formatTradeTime,
    reference: initial,
    marks: equity.length > PAPER_CURVE_MARKS ? null
      : point => ({ NO_TRADE: "hollow", COMMITTED: "solid" }[states.get(point.atMs)] ?? null),
    note: `淨值只在每次決策時記錄，兩次決策之間的漲跌不會出現在曲線上。空心點是「不交易」，虛線是起始資金 ${paperUsd(initial)}。`
  });
}

// The licence asks for the source and a link. An unknown text stays as the ledger has it.
function paperAttribution(text) {
  const url = "https://creativecommons.org/licenses/by-nc/4.0/";
  if (text !== `Coin Metrics Community data, CC BY-NC 4.0 (${url}). TOTAL3 and BTC dominance are sums over a fixed list of coins.`) {
    return [text];
  }
  const licence = homeNode("a", "", "CC BY-NC 4.0 授權");
  Object.assign(licence, { href: url, target: "_blank", rel: "noopener noreferrer" });
  return ["Coin Metrics 社群資料（", licence, "）。山寨幣總市值和 BTC 市占率由固定的幣種清單加總。"];
}

// Prices keep about five significant digits, so BTC and DOGE both stay readable.
const paperPrice = value => value.toLocaleString("en-US", {
  maximumFractionDigits: Math.max(0, 5 - Math.ceil(Math.log10(value)))
});
const paperDay = value => formatTradeTime(value).slice(5, 10);

function renderPaperMarketCharts({ marketContext, marketHistory, decisions }) {
  const daily = document.getElementById("home-market-charts");
  const source = document.getElementById("home-market-source");
  const regime = document.getElementById("home-market-regime");
  daily.replaceChildren();
  const judged = decisions.recent.find(row => row.regime !== null);
  regime.textContent = judged
    ? `${paperLabel(PAPER_REGIMES, judged.regime)}（${paperDay(judged.decidedAtMs)} 判斷）` : "還沒有大盤狀態";
  const days = marketContext?.days || [];
  renderPaperMarketCells(days, marketContext?.attribution);
  if (days.length > 1) {
    const change = (first, value) => paperPercent((value / first - 1) * 100, { signed: true });
    for (const [title, key, scale, format] of [
      ["BTC 收盤價", "btcClose", 1, value => `US$${paperPrice(value)}`],
      ["ETH 收盤價", "ethClose", 1, value => `US$${paperPrice(value)}`],
      ["山寨幣總市值", "altMarketCapUsd", 1e8, value => `${number(value, 0)} 億美元`],
      ["BTC 市占率", "btcDominancePct", 1, value => `${value.toFixed(1)}%`]
    ]) {
      const points = days.map(row => ({ atMs: Date.parse(`${row.day}T00:00:00Z`), value: row[key] / scale }));
      const first = points[0].value;
      appendLineChart(daily, title, {
        points,
        label: `${title}，${days[0].day} 到 ${days.at(-1).day}，從 ${format(first)} 到 ${format(points.at(-1).value)}`,
        describe: point => [format(point.value), `${paperDay(point.atMs)}　比 ${paperDay(points[0].atMs)} ${
          key === "btcDominancePct"
            ? `${point.value < first ? "−" : "+"}${Math.abs(point.value - first).toFixed(1)} 個百分點`
            : change(first, point.value)}`],
        axisTime: paperDay
      });
    }
    source.replaceChildren("每日收盤（UTC）。資料來源：", ...paperAttribution(marketContext.attribution));
  } else {
    source.textContent = "帳本裡還沒有每日大盤資料。";
  }
}

// A bar is full at this change. The exact number stands above it.
const PAPER_CELL_FULL_PCT = 30;

// The last daily close of the four market figures against the first one in the ledger.
function renderPaperMarketCells(days, attribution) {
  const note = document.getElementById("market-note");
  const root = document.getElementById("market-cells");
  root.replaceChildren();
  if (days.length < 2) {
    note.textContent = "帳本裡還沒有每日大盤資料。";
    return;
  }
  const [first, last] = [days[0], days.at(-1)];
  const percent = key => (last[key] / first[key] - 1) * 100;
  root.append(...[
    ["btc", "BTC", `$${number(last.btcClose, 0)}`, percent("btcClose")],
    ["eth", "ETH", `$${number(last.ethClose, 1)}`, percent("ethClose")],
    ["alts", "山寨幣總市值", `${number(last.altMarketCapUsd / 1e8, 0)} 億`, percent("altMarketCapUsd")],
    ["share", "BTC 市占率", `${last.btcDominancePct.toFixed(1)}%`, last.btcDominancePct - first.btcDominancePct]
  ].map(([key, name, value, change]) => {
    const share = key === "share" ? last.btcDominancePct : Math.min(100, Math.abs(change) / PAPER_CELL_FULL_PCT * 100);
    const bar = homeNode("i", "cell-bar", homeNode("i", ""));
    bar.firstChild.style.width = `${share}%`;
    const figure = homeNode("strong", "", value);
    figure.dataset.count = "";
    return homeNode("div", `market-cell ${key}`,
      homeNode("span", "", name), figure,
      homeNode("small", change < 0 ? "fall" : "rise", key === "share"
        ? `${change < 0 ? "−" : "+"}${Math.abs(change).toFixed(1)} 個百分點` : paperPercent(change, { signed: true })),
      bar);
  }));
  const day = row => row.day.slice(5).replace("-", "/");
  note.replaceChildren(`${day(last)} 收盤對比 ${day(first)}（UTC）。資料來源：`, ...paperAttribution(attribution));
}

// The markets of the latest decision, one at a time with its price at the recent decisions.
function renderPaperMarkets({ latestMarkets, marketHistory }) {
  const name = row => row.symbol.replace(/_USDT_PERP$/, "");
  const history = new Map((marketHistory || []).map(({ symbol, points }) => [symbol, points]));
  const detail = document.getElementById("account-market");
  if (!latestMarkets.length) detail.replaceChildren(homeNode("p", "", "這次決策沒有取得可用的市場資料。"));
  renderPicker(document.getElementById("account-markets"), detail, latestMarkets.map(row => [row.symbol, row]),
    row => [homeNode("strong", "", name(row)), homeNode("span", "plan-row-price", paperPrice(row.close))],
    row => {
      const points = history.get(row.symbol) || [];
      const chart = homeNode("div", "line-chart");
      if (points.length > 1) {
        renderLineChart(chart, {
          points: points.map(point => ({ atMs: point.atMs, value: point.close, reference: point.ema20 })),
          label: `${name(row)} 在最近 ${points.length} 次決策時的價格，從 ${paperPrice(points[0].close)} 到 ${paperPrice(points.at(-1).close)}`,
          describe: point => [`US$${paperPrice(point.value)}`,
            `${formatTradeTime(point.atMs).slice(5)}　20 期均線 ${paperPrice(point.reference)}`],
          axisTime: value => formatTradeTime(value).slice(5),
          note: "每一點是一次決策時的收盤價，虛線是 20 期均線（60 分 K 線）。"
        });
      }
      return [
        homeNode("h3", "", name(row)),
        homeNode("p", "", `${paperMarketResult(row)}。`),
        points.length > 1 ? chart : homeNode("p", "panel-intro", "累積兩個不同時段的決策後，這裡會畫出價格線圖。"),
        pickerFacts([
          ["收盤價", `US$${paperPrice(row.close)}`],
          ["RSI 14", number(row.rsi14, 1)],
          ["20 期均線", Number.isFinite(row.close) && Number.isFinite(row.ema20)
            ? (row.close >= row.ema20 ? "價格在均線上方" : "價格在均線下方") : "—"]
        ]),
        homeNode("p", "panel-intro", "符合型態不代表會交易，策略必須先通過驗證。")
      ];
    });
}

async function loadPaperAccount() {
  try {
    renderPaperAccount(await fetchJson("./data/paper-account.json"));
  } catch (error) {
    console.warn("Paper account projection unavailable", error);
    renderPaperAccountUnavailable(null);
  }
}
