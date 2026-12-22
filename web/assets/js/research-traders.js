// The strategy comparison: strategies that have not passed validation, each with its own
// virtual money. Research display only. Nothing here reaches the simulated account.

const TRADER_HORIZONS = { SHORT: "短線", SWING: "中線", LONG: "長線" };
// The traders run every hour. Later than this means that several runs were missed.
const TRADERS_LATE_MS = 6 * 60 * 60 * 1000;
const TRADER_EXITS = {
  stop: "停損", stop_gap: "停損（跳空）", stop_same_bar_collision: "停損（同一根 K 線也觸及停利）",
  target: "停利", target_same_bar_collision: "停利（同一根 K 線也觸及停損）",
  max_holding_time: "到達持有時間上限"
};
const traderView = { data: null, horizon: "ALL", id: null };

function tradersSafe(data) {
  return data?.schema === "qookey-research-traders-view-v0.1" && data.authority === false
    && data.mode === "RESEARCH_PAPER_ONLY" && Array.isArray(data.traders)
    && Object.values(data.safetyBoundary || { missing: true }).every(value => value === false);
}

const traderMoney = value =>
  `<span class="${value < 0 ? "cell-pending" : "cell-pass"}">${paperUsd(value, { signed: true })}</span>`;
const traderTime = value => `<time>${escapeHtml(formatTradeTime(value))}</time>`;

function traderWinRate(row, minimum) {
  if (row.closedCount < minimum) return `未滿 ${minimum} 筆`;
  return paperPercent(row.winCount / row.closedCount * 100);
}

function renderTraderDetail() {
  const { data, id } = traderView;
  const row = data.traders.find(item => item.id === id);
  document.getElementById("trader-name").textContent = row.name;
  document.getElementById("trader-summary").textContent =
    `${TRADER_HORIZONS[row.horizon]}，一筆最多持有 ${row.maximumHoldingHours < 48
      ? `${number(row.maximumHoldingHours, 0)} 小時` : `${number(row.maximumHoldingHours / 24, 0)} 天`}。`
    + `目前淨值 ${paperUsd(row.equityUsd)}，已扣手續費 ${paperUsd(row.feesUsd)}，資金費 ${paperUsd(row.fundingUsd, { signed: true })}。`;
  const chart = document.getElementById("trader-chart");
  const points = [{ atMs: data.startMs, value: data.initialEquityUsd },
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
  const coin = value => `<strong>${escapeHtml(value)}</strong>`;
  setPaperRows("trader-open-table", row.open.map(trade => [
    coin(trade.coin), traderTime(trade.enteredAtMs), number(trade.entryPrice, 6),
    number(trade.markPrice, 6), paperUsd(trade.notionalUsd), traderMoney(trade.netPnlUsd)
  ]), "目前沒有持倉。");
  setPaperRows("trader-closed-table", row.closed.map(trade => [
    coin(trade.coin), traderTime(trade.enteredAtMs), traderTime(trade.exitedAtMs),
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
  // The order stays fixed. A ranking would present luck as skill.
  const rows = data.traders.filter(row => horizon === "ALL" || row.horizon === horizon);
  if (!rows.some(row => row.id === traderView.id)) traderView.id = rows[0].id;
  document.getElementById("trader-table").innerHTML = rows.map(row => `<tr>
    <th scope="row"><button class="trader-select" type="button" data-trader="${escapeHtml(row.id)}"
      aria-pressed="${row.id === traderView.id}">${escapeHtml(row.name)}</button></th>
    <td>${TRADER_HORIZONS[row.horizon]}</td><td>${paperUsd(row.equityUsd)}</td>
    <td><span class="${row.returnPct < 0 ? "cell-pending" : "cell-pass"}">${paperPercent(row.returnPct, { signed: true })}</span></td>
    <td>${paperPercent(row.maxDrawdownPct)}</td><td>${number(row.closedCount, 0)} 筆</td>
    <td>${traderWinRate(row, data.minimumClosedTrades)}</td><td>${number(row.open.length, 0)} 筆</td></tr>`).join("");
  renderTraderDetail();
}

function tradersStatus(data) {
  if (data.status === "WAITING") {
    return `${formatTrustedTime(data.startMs)}開始模擬。在那之前每個策略都是起始資金 ${paperUsd(data.initialEquityUsd)}。`;
  }
  const late = Date.now() - data.generatedAtMs > TRADERS_LATE_MS && Date.now() < data.endMs;
  const short = data.traders.filter(row => row.closedCount < data.minimumClosedTrades).length;
  return `從 ${formatTrustedTime(data.startMs)}開始，行情更新到 ${formatTrustedTime(data.dataThroughMs)}。`
    + (short ? `${data.traders.length} 個策略中有 ${short} 個平倉未滿 ${data.minimumClosedTrades} 筆，還不能比較好壞。` : "")
    + (late ? "之後超過 6 小時沒有更新，排程可能延遲。" : "");
}

function renderResearchTraders(data) {
  const ready = tradersSafe(data) && ["READY", "WAITING"].includes(data.status) && data.traders.length > 0;
  document.querySelectorAll("[data-trader-result]").forEach(part => { part.hidden = !ready; });
  document.getElementById("trader-status").textContent = ready ? tradersStatus(data)
    : tradersSafe(data) && data.status === "NOT_BUILT" ? "這個版本還沒有帶入研究區的結果。"
      : "目前讀不到可以核對的研究區結果。";
  if (!ready) return;
  traderView.data = data;
  renderTraderTable();
  const { overview, coins } = data;
  document.getElementById("trader-overview").textContent = overview.openPositions
    ? `目前共有 ${overview.openPositions} 筆持倉，分布在 ${overview.tradersWithPosition} 個策略，平均用了 ${paperPercent(overview.exposurePct)} 的資金。最多策略同時持有的是 ${overview.mostHeldCoin}，有 ${overview.mostHeldBy} 個。`
    : "目前所有策略都沒有持倉。";
  document.getElementById("trader-benchmark").textContent =
    `同一段時間，什麼都不做、平均買進同樣 ${coins.length} 個幣的報酬是 ${paperPercent(data.buyAndHoldPct, { signed: true })}（未扣成本）。`;
  document.getElementById("trader-source").textContent =
    `每個策略的資金平均分給 ${coins.length} 個 Pionex 永續合約：${coins.join("、")}。每邊扣 ${number((data.costsBpsPerSide.fee + data.costsBpsPerSide.slippage) / 100, 2)}% 手續費與滑價，並計入資金費，目前只做多。`
    + (data.lateCoins.length ? `行情較舊的幣：${data.lateCoins.join("、")}。` : "");
}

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
  try {
    renderResearchTraders(await fetchJson("./data/research-traders.json"));
  } catch (error) {
    console.warn("Research traders unavailable", error);
    renderResearchTraders(null);
  }
}
