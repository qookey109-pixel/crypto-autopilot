// The strategy comparison: strategies that have not passed validation, each with its own
// virtual money. Research display only. Nothing here reaches the simulated account.

const TRADER_HORIZONS = { SHORT: "短線", SWING: "中線", LONG: "長線" };
// The traders run every hour. Later than this means that several runs were missed.
const TRADERS_LATE_MS = 6 * 60 * 60 * 1000;
const TRADER_EXITS = {
  stop: "停損", stop_gap: "停損（跳空）", stop_same_bar_collision: "停損（同一根 K 線也觸及停利）",
  target: "停利", target_same_bar_collision: "停利（同一根 K 線也觸及停損）",
  max_holding_time: "到達持有時間上限", ranking: "強弱排名改變", funding_ranking: "資金費率排名改變",
  funding: "資金費率變低", liquidation: "合約那一邊被強制平倉", new_listing: "放空滿 14 天"
};
const TRADER_PERIODS = { "1H": "1 小時", "4H": "4 小時", "1D": "1 天" };
const TRADER_SITUATIONS = {
  UP: "上漲", DOWN: "下跌", MIXED: "方向不明", ACTIVE: "波動放大", QUIET: "波動縮小"
};
const TRADER_SIDES = { SHORT: "（做空）", HEDGED: "（對沖）" };
// The analysts compete, so they are ranked. The fixed strategies keep their order.
const TRADER_GROUPS = {
  LEAGUE: { file: "research-league.json", schema: "qookey-research-league-view-v0.1", noun: "分析師" },
  SCORES: { file: "research-score-models.json", schema: "qookey-score-models-view-v0.1", noun: "模型" },
  FIXED: { file: "research-traders.json", schema: "qookey-research-traders-view-v0.1", noun: "策略" }
};
const traderView = { sources: {}, group: null, data: null, horizon: "ALL", id: null };

function tradersSafe(data, group) {
  return data?.schema === TRADER_GROUPS[group].schema && data.authority === false
    && data.mode === "RESEARCH_PAPER_ONLY" && Array.isArray(data.traders)
    && Object.values(data.safetyBoundary || { missing: true }).every(value => value === false);
}

const traderMoney = value =>
  `<span class="${value < 0 ? "cell-pending" : "cell-pass"}">${paperUsd(value, { signed: true })}</span>`;
const traderTime = value => `<time>${escapeHtml(formatTradeTime(value))}</time>`;

// A head trader keeps, for each trade, what it saw and which strategy it chose for that.
function traderReason(trade) {
  if (trade.score) return `<small class="trader-reason">${number(trade.score, 1)} 分</small>`;
  if (!trade.situation) return "";
  const situation = trade.situation.split("_").map(part => TRADER_SITUATIONS[part]).join("、");
  return `<small class="trader-reason">${TRADER_PERIODS[trade.timeFrame]}，${situation}<br>${escapeHtml(trade.strategyName)}（過去 ${number(trade.pastTrades, 0)} 筆，平均 ${number(trade.pastMeanR, 2)}R${trade.fits ? "" : "，未合格"}）</small>`;
}

function traderHeadNow(row) {
  const periods = Object.values(row.coinsNow);
  const total = periods.reduce((sum, item) => sum + Object.values(item).reduce((a, b) => a + b, 0), 0);
  const usable = periods.reduce((sum, item) => sum + (item.STRATEGY || 0), 0);
  return `先看每個幣在 1 小時、4 小時、1 天線的狀況，再從對照表選策略。目前 ${number(total, 0)} 組幣種和週期中，${number(usable, 0)} 組有策略可用。`;
}

function traderHolding(row, control) {
  if (row.coinsNow) return traderHeadNow(row);
  if (control) return traderView.data.luck
    ? "每個模型都有一個隨機對照：同樣的進場，晚 3 天、換成另一個幣。這裡是全部對照的平均。"
    : "一開始把資金平均分給所有分析師，之後不調整。";
  if (row.style === "HEDGED") return "買現貨，同時放空一樣多的合約，賺取資金費。只做 Pionex 也有現貨的幣，每天檢查一次。";
  if (row.style === "FUNDING_RANKING") return "每天比較所有幣過去 7 天的資金費率，買最低的三分之一，放空最高的三分之一。";
  if (row.style === "NEW_LISTING_SHORT") return `${formatTradeTime(row.startMs)}才加入，所以不和其他分析師排名次。Pionex 有新的幣上市時，在第一個完整交易日之後放空 14 天，同時買進同樣金額的 100 個舊幣，抵銷大盤漲跌。它的五年歷史測試賺錢，但八項只過五項，沒有合格。這種機會大約一個月一次，其他時間持有現金。舊幣那一邊目前損益 ${paperUsd(row.hedgePnlUsd, { signed: true })}。`;
  if (row.style === "SCORE") return `六個項目合計 ${number(row.minimumScore, 0)} 分以上才進場，看 ${TRADER_PERIODS[row.period]} K 線，${row.sides === "BOTH" ? "多空都做" : "只做多"}，一筆最多持有 ${number(row.maximumHoldingHours / 24, 0)} 天。`;
  if (row.maximumHoldingHours === null) return "每天依強弱調整一次持有的幣。";
  return `${TRADER_HORIZONS[row.horizon]}，一筆最多持有 ${row.maximumHoldingHours < 48
    ? `${number(row.maximumHoldingHours, 0)} 小時` : `${number(row.maximumHoldingHours / 24, 0)} 天`}。`;
}

function traderWinRate(row, minimum) {
  if (row.closedCount < minimum) return `未滿 ${minimum} 筆`;
  return paperPercent(row.winCount / row.closedCount * 100);
}

function renderTraderDetail() {
  const { data, id } = traderView;
  const row = [...data.traders, ...(data.headTraders || []), ...(data.lateTraders || []), data.control].find(item => item?.id === id);
  const control = row === data.control;
  document.getElementById("trader-name").textContent = row.name;
  document.getElementById("trader-summary").textContent =
    `${traderHolding(row, control)}目前淨值 ${paperUsd(row.equityUsd)}`
    + (control ? "。" : `，已扣手續費 ${paperUsd(row.feesUsd)}，${row.fundingUsd < 0 ? "已收" : "已付"}資金費 ${paperUsd(Math.abs(row.fundingUsd))}。`);
  document.getElementById("trader-trades").hidden = control;
  const chart = document.getElementById("trader-chart");
  const points = [{ atMs: row.startMs ?? data.startMs, value: data.initialEquityUsd },
    ...row.days.map(day => ({ atMs: day.atMs, value: day.equityUsd }))];
  if (data.dataThroughMs > points.at(-1).atMs) points.push({ atMs: data.dataThroughMs, value: row.equityUsd });
  chart.hidden = points.length < 2;
  chart.replaceChildren();
  if (!chart.hidden) {
    renderLineChart(chart, {
      points,
      label: `${row.name} 的虛擬淨值，從 ${paperUsd(points[0].value)} 到 ${paperUsd(points.at(-1).value)}。可用左右方向鍵查看每天的數字。`,
      describe: point => [paperUsd(point.value),
        `${formatTradeTime(point.atMs)}　與起始資金相差 ${paperUsd(point.value - data.initialEquityUsd, { signed: true })}`],
      axisTime: value => formatTradeTime(value).slice(5, 10),
      reference: data.initialEquityUsd,
      note: `虛線是起始資金 ${paperUsd(data.initialEquityUsd)}。`
    });
  }
  const coin = trade => `<strong>${escapeHtml(trade.coin)}</strong>${TRADER_SIDES[trade.side] || ""}${traderReason(trade)}`;
  setPaperRows("trader-open-table", row.open.map(trade => [
    coin(trade), traderTime(trade.enteredAtMs), number(trade.entryPrice, 6),
    number(trade.markPrice, 6), paperUsd(trade.notionalUsd), traderMoney(trade.netPnlUsd)
  ]), "目前沒有持倉。");
  setPaperRows("trader-closed-table", row.closed.map(trade => [
    coin(trade), traderTime(trade.enteredAtMs), traderTime(trade.exitedAtMs),
    number(trade.entryPrice, 6), number(trade.exitPrice, 6),
    escapeHtml(paperLabel(TRADER_EXITS, trade.exitReason)), traderMoney(trade.netPnlUsd)
  ]), "還沒有平倉的交易。");
  document.getElementById("trader-closed-note").textContent = row.closedCount > row.closed.length
    ? `共 ${number(row.closedCount, 0)} 筆，這裡列出最近 ${row.closed.length} 筆。` : "";
}

function renderTraderTable() {
  const { data, horizon } = traderView;
  document.querySelectorAll("#trader-horizons button").forEach(button =>
    button.setAttribute("aria-pressed", String(button.dataset.horizon === horizon)));
  const rows = data.traders.filter(row => horizon === "ALL" || row.horizon === horizon);
  const ranks = new Map();
  if (data.control) {
    rows.push(data.control, ...(data.headTraders || []), ...(data.lateTraders || []));
    if (data.status === "READY") {
      const best = (one, other) => other.returnPct - one.returnPct;
      [...data.traders].sort(best).forEach((row, index) => ranks.set(row.id, index + 1));
      rows.sort(best);
    }
  }
  if (!rows.some(row => row.id === traderView.id)) traderView.id = rows[0].id;
  document.getElementById("trader-table").innerHTML = rows.map(row => `<tr>
    <th scope="row">${ranks.has(row.id) ? `<span class="trader-rank">第 ${ranks.get(row.id)} 名</span>` : row.startMs ? `<span class="trader-rank">${formatTradeTime(row.startMs).slice(5, 10)} 加入</span>` : ""}<button class="trader-select" type="button" data-trader="${escapeHtml(row.id)}"
      aria-pressed="${row.id === traderView.id}">${escapeHtml(row.name)}</button></th>
    <td>${TRADER_HORIZONS[row.horizon] || (row === data.control ? "對照" : "主管")}</td><td>${paperUsd(row.equityUsd)}</td>
    <td><span class="${row.returnPct < 0 ? "cell-pending" : "cell-pass"}">${paperPercent(row.returnPct, { signed: true })}</span></td>
    <td>${paperPercent(row.maxDrawdownPct)}</td>${row === data.control
      ? "<td>不適用</td><td>不適用</td><td>不適用</td>"
      : `<td>${number(row.closedCount, 0)} 筆</td><td>${traderWinRate(row, data.minimumClosedTrades)}</td><td>${number(row.open.length, 0)} 筆</td>`}</tr>`).join("");
  renderTraderDetail();
}

// Among many models one leads by luck, so the leader is compared with the luckiest random one.
function traderLuck(data) {
  if (!data.luck) return "";
  const { twins, bestReturnPct, modelsAboveBest } = data.luck;
  const best = `${twins} 個隨機對照中最好的是 ${paperPercent(bestReturnPct, { signed: true })}`;
  return modelsAboveBest ? `${best}，有 ${modelsAboveBest} 個模型贏過它。`
    : `${best}，目前沒有模型贏過它，所以領先可能只是運氣。`;
}

function tradersStatus(data) {
  const { noun } = TRADER_GROUPS[traderView.group];
  if (data.status === "WAITING") {
    return `${formatTrustedTime(data.startMs)}開始模擬。在那之前每個${noun}都是起始資金 ${paperUsd(data.initialEquityUsd)}。`;
  }
  const late = Date.now() - data.generatedAtMs > TRADERS_LATE_MS && Date.now() < data.endMs;
  const short = data.traders.filter(row => row.closedCount < data.minimumClosedTrades).length;
  return `從 ${formatTrustedTime(data.startMs)}開始，行情更新到 ${formatTrustedTime(data.dataThroughMs)}。`
    + traderLuck(data)
    + (short ? `${data.traders.length} 個${noun}中有 ${short} 個平倉未滿 ${data.minimumClosedTrades} 筆，${data.control ? "名次只是暫定" : "還不能比較好壞"}。` : "")
    + (late ? "之後超過 6 小時沒有更新，排程可能延遲。" : "");
}

const tradersReady = (data, group) =>
  tradersSafe(data, group) && ["READY", "WAITING"].includes(data.status) && data.traders.length > 0;

function renderResearchTraders(sources) {
  traderView.sources = sources;
  traderView.group ??= tradersReady(sources.LEAGUE, "LEAGUE") && sources.LEAGUE.status === "READY" ? "LEAGUE" : "FIXED";
  renderTraderGroup();
}

function renderTraderGroup() {
  const { group } = traderView;
  const { noun } = TRADER_GROUPS[group];
  const data = traderView.sources[group];
  const ready = tradersReady(data, group);
  document.querySelectorAll("#trader-groups button").forEach(button =>
    button.setAttribute("aria-pressed", String(button.dataset.group === group)));
  document.querySelectorAll("[data-trader-result]").forEach(part => { part.hidden = !ready; });
  document.getElementById("trader-status").textContent = ready ? tradersStatus(data)
    : tradersSafe(data, group) && data.status === "NOT_BUILT" ? "這個版本還沒有帶入研究區的結果。"
      : "目前讀不到可以核對的研究區結果。";
  if (!ready) return;
  traderView.data = data;
  renderTraderTable();
  const { overview, coins } = data;
  document.getElementById("trader-overview").textContent = overview.openPositions
    ? `目前共有 ${overview.openPositions} 筆持倉，分布在 ${overview.tradersWithPosition} 個${noun}，平均用了 ${paperPercent(overview.exposurePct)} 的資金。最多${noun}同時持有的是 ${overview.mostHeldCoin}，有 ${overview.mostHeldBy} 個。`
    : `目前所有${noun}都沒有持倉。`;
  document.getElementById("trader-benchmark").textContent =
    `同一段時間，什麼都不做、平均買進同樣 ${coins.length} 個幣的報酬是 ${paperPercent(data.buyAndHoldPct, { signed: true })}（未扣成本）。`;
  document.getElementById("trader-source").textContent =
    (data.luck
      ? `每個模型交易同樣 ${coins.length} 個 Pionex 永續合約，每筆用 ${number(data.accountRules.signals.position_share_of_equity * 100, 0)}% 資金，同時最多 ${data.accountRules.signals.maximum_open_positions} 筆，每天最多開 ${data.accountRules.signals.maximum_new_positions_per_day} 筆，分數高的優先。每天更新一次。`
      : data.control
      ? `每個分析師交易同樣 ${coins.length} 個 Pionex 永續合約。看訊號進場的，每筆用 ${number(data.accountRules.signals.position_share_of_equity * 100, 0)}% 資金，同時最多 ${data.accountRules.signals.maximum_open_positions} 筆，每天最多開 ${data.accountRules.signals.maximum_new_positions_per_day} 筆。比較強弱的，每天調整一次。`
      : `每個策略的資金平均分給 ${coins.length} 個 Pionex 永續合約：${coins.join("、")}。`)
    + `每邊扣 ${number((data.costsBpsPerSide.fee + data.costsBpsPerSide.slippage) / 100, 2)}% 手續費與滑價，並計入資金費${data.control ? "" : "，目前只做多"}。`
    + (data.lateCoins.length ? `行情較舊的幣：${data.lateCoins.join("、")}。` : "");
}

document.getElementById("trader-groups").addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  Object.assign(traderView, { group: button.dataset.group, horizon: "ALL", id: null });
  renderTraderGroup();
});
document.getElementById("trader-horizons").addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  traderView.horizon = button.dataset.horizon;
  renderTraderTable();
});
document.getElementById("trader-table").addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  traderView.id = button.dataset.trader;
  document.querySelectorAll("#trader-table button").forEach(item =>
    item.setAttribute("aria-pressed", String(item === button)));
  renderTraderDetail();
});

async function loadResearchTraders() {
  const loaded = await Promise.all(Object.entries(TRADER_GROUPS).map(async ([group, { file }]) => {
    try {
      return [group, await fetchJson(`./data/${file}`)];
    } catch (error) {
      console.warn("Research traders unavailable", file, error);
      return [group, null];
    }
  }));
  renderResearchTraders(Object.fromEntries(loaded));
}
