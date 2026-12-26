// Leveraged accounts with virtual money. The return always stands beside the share of
// liquidations. Research display only. Nothing here reaches the simulated account.

// The accounts are calculated once a day.
const RISK_LATE_MS = 36 * 60 * 60 * 1000;
const RISK_IDEAS = {
  "btc-long": "不管行情，每天都做多 BTC。",
  "btc-trend": "BTC 比 14 天前高就做多，否則放空。",
  strongest: "每天做多過去 14 天漲最多的幣。"
};
const riskView = { data: null, id: null };

const riskSafe = data => data?.schema === "qookey-high-risk-contracts-view-v0.1" && data.authority === false
  && data.mode === "RESEARCH_PAPER_ONLY" && Array.isArray(data.accounts)
  && Object.values(data.safetyBoundary || { missing: true }).every(value => value === false);

const riskRows = data => [...data.accounts, data.fixedRisk?.account, data.mix].filter(Boolean);
const riskPercent = (value, options) => value === null ? "還沒有" : paperPercent(value, options);
const riskTone = value => `<span class="${value < 0 ? "cell-loss" : "cell-pass"}">${paperPercent(value, { signed: true })}</span>`;

function riskStatus(data) {
  if (data.status === "WAITING") {
    return `${formatTrustedTime(data.startMs)}開始模擬。規則在開始前就固定，之後不會照著成績修改。`;
  }
  const best = data.accounts.reduce((one, other) => other.returnPct > one.returnPct ? other : one);
  const late = Date.now() - data.generatedAtMs > RISK_LATE_MS && Date.now() < data.endMs;
  const early = data.accounts.some(row => row.closedCount < data.minimumClosedTrades);
  return `從 ${formatTrustedTime(data.startMs)}開始，行情更新到 ${formatTrustedTime(data.dataThroughMs)}。`
    + `高槓桿中目前最好的是「${best.name}」，報酬 ${paperPercent(best.returnPct, { signed: true })}`
    + (best.closedCount ? `，結束的 ${number(best.closedCount, 0)} 筆中有 ${paperPercent(best.liquidatedPct)} 爆倉。` : "。")
    + (early ? `結束的交易未滿 ${data.minimumClosedTrades} 筆前，還不能比較好壞。` : "")
    + (data.worthATest ? riskReview(data) : "")
    + (late ? "超過 36 小時沒有更新，排程可能延遲。" : "");
}

function riskReview(data) {
  const names = data.worthATest.map(id => data.accounts.find(row => row.direction === id).name.replace(/ \d+ 倍$/, ""));
  return names.length ? `${formatTradeTime(data.reviewAtMs).slice(0, 10)}檢查時，${names.join("、")}值得再做一次正式測試。`
    : `${formatTradeTime(data.reviewAtMs).slice(0, 10)}檢查時，沒有玩法值得再做正式測試。`;
}

// The account with a small fixed risk started later and has its own review.
function pullbackText({ status, startMs, reviewAtMs, worthATest, account }) {
  return `過去 20 天漲 30% 以上的幣，拉回碰到 9 日均線、再站回去時買進。停損在拉回的最低點，每筆最多虧資金的 0.5%（另加成本），所有部位合計不超過資金的 2.8 倍。日線收盤跌破 9 日均線就出場。做法取自 2025 年美國投資大賽冠軍的公開說法，他交易美股，還沒有人在幣圈驗證過。`
    + (status === "WAITING" ? `${formatTrustedTime(startMs)}開始模擬。` : `已扣手續費 ${paperUsd(account.feesUsd)}，${account.fundingUsd < 0 ? "已收" : "已付"}資金費 ${paperUsd(Math.abs(account.fundingUsd))}。`)
    + (worthATest === null ? "" : `${formatTradeTime(reviewAtMs).slice(0, 10)}檢查時，${worthATest ? "值得" : "不值得"}再做一次正式測試。`);
}

function renderRiskDetail() {
  const { data, id } = riskView;
  const row = riskRows(data).find(item => item.id === id);
  const mix = row === data.mix;
  const fixed = row === data.fixedRisk?.account;
  document.getElementById("risk-name").textContent = row.name;
  document.getElementById("risk-summary").textContent = (mix
    ? `一開始平均分成三份，之後不調整，也不加槓桿：${row.parts.map(part => `${TRADER_PEOPLE[part.id]?.[0] ?? part.name} ${paperPercent(part.returnPct, { signed: true })}`).join("、")}。這三種是看過歷史成績後挑的，而且各自都沒有通過驗證。`
    : fixed ? pullbackText(data.fixedRisk) : `${RISK_IDEAS[row.direction]}已扣手續費 ${paperUsd(row.feesUsd)}，${row.fundingUsd < 0 ? "已收" : "已付"}資金費 ${paperUsd(Math.abs(row.fundingUsd))}。`)
    + `目前淨值 ${paperUsd(row.equityUsd)}。`;
  const points = [{ atMs: fixed ? data.fixedRisk.startMs : data.startMs, value: data.initialEquityUsd },
    ...row.days.map(day => ({ atMs: day.atMs, value: day.equityUsd }))];
  const chart = document.getElementById("risk-chart");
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
  document.getElementById("risk-trades").hidden = mix;
  const coin = trade => `${escapeHtml(trade.coin)}${TRADER_SIDES[trade.side] || "（做多）"}`;
  const gain = trade => `${traderMoney(trade.netPnlUsd)}${fixed ? "" : `（${paperPercent(trade.returnPct, { signed: true })}）`}`;
  const used = trade => paperUsd(fixed ? trade.notionalUsd : trade.marginUsd);
  const ending = { liquidation: "爆倉", stop: "停損", trend_end: "跌破均線", max_holding_time: "持有滿 7 天" };
  setPaperRows("risk-open-table", row.open.map(trade => [
    coin(trade), traderTime(trade.enteredAtMs), number(trade.entryPrice, 6), number(trade.markPrice, 6),
    used(trade), gain(trade)
  ]), "目前沒有持倉。");
  setPaperRows("risk-closed-table", row.closed.map(trade => [
    coin(trade), traderTime(trade.enteredAtMs), traderTime(trade.exitedAtMs),
    trade.exitReason === "liquidation" ? `<span class="cell-loss">${ending.liquidation}</span>` : ending[trade.exitReason],
    used(trade), gain(trade)
  ]), "還沒有結束的交易。");
}

function renderHighRisk(data) {
  const ready = riskSafe(data) && ["READY", "WAITING"].includes(data.status) && data.accounts.length > 0;
  document.querySelectorAll("[data-risk-result]").forEach(part => { part.hidden = !ready; });
  document.getElementById("risk-status").textContent = ready ? riskStatus(data)
    : riskSafe(data) && data.status === "NOT_BUILT" ? "這個版本還沒有帶入高風險合約的結果。"
      : "目前讀不到可以核對的高風險合約結果。";
  if (!ready) return;
  riskView.data = data;
  const rows = riskRows(data);
  if (!rows.some(row => row.id === riskView.id)) riskView.id = rows[0].id;
  const luck = new Map(data.random.map(item => [item.leverage, item]));
  document.getElementById("risk-table").innerHTML = rows.map(row => {
    const mix = row === data.mix;
    const fixed = row === data.fixedRisk?.account;
    const lost = row.liquidatedPct;
    return `<tr><th scope="row"><button class="trader-select" type="button" data-risk="${escapeHtml(row.id)}" aria-pressed="${row.id === riskView.id}">${escapeHtml(row.name)}</button></th>
    <td>${riskTone(row.returnPct)}</td>
    <td>${mix ? "不加槓桿" : fixed ? "用停損" : lost ? `<span class="cell-loss">${paperPercent(lost)}</span>` : riskPercent(lost)}</td>
    <td>${paperPercent(row.maxDrawdownPct)}</td>
    ${mix ? "<td>不適用</td><td>不適用</td><td>不適用</td><td>不適用</td>" : `<td>${number(row.closedCount, 0)} 筆</td>
    ${fixed ? "<td>不適用</td><td>不適用</td>" : `<td>${riskPercent(row.medianPositionPct, { signed: true })}</td><td>${riskPercent(row.bestPositionPct, { signed: true })}</td>`}
    <td>${paperPercent((fixed ? data.fixedRisk.random : luck.get(row.leverage)).bestReturnPct, { signed: true })}</td>`}</tr>`;
  }).join("");
  document.getElementById("risk-luck").textContent = `隨機進場的對照，每種槓桿 ${data.random[0].accounts} 個帳戶：`
    + data.random.map(item => `${item.leverage} 倍的報酬通常 ${paperPercent(item.medianReturnPct, { signed: true })}，爆倉比例 ${riskPercent(item.liquidatedPct)}`).join("；")
    + "。贏不過隨機帳戶中最好的，賺錢可能只是運氣。";
  document.getElementById("risk-rules").textContent =
    `高槓桿的帳戶每天早上 8 點進場一筆，用七分之一的資金當保證金，持有 7 天。虧到 Pionex 的強制平倉標準時，這一筆的保證金全部賠光。`
    + `每邊扣部位的 ${number((data.costsBpsPerSide.fee + data.costsBpsPerSide.slippage) / 100, 2)}% 手續費與滑價，並計入資金費。爆倉用成交價判斷，和 Pionex 的標記價格可能有小差異。`;
  renderRiskDetail();
}

async function loadHighRisk() {
  let data = null;
  try {
    data = await fetchJson("./data/research-high-risk.json");
  } catch (error) {
    console.warn("High risk accounts unavailable", error);
  }
  renderHighRisk(data);
}

document.getElementById("risk-table").addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  riskView.id = button.dataset.risk;
  document.querySelectorAll("#risk-table button").forEach(item =>
    item.setAttribute("aria-pressed", String(item === button)));
  renderRiskDetail();
  document.getElementById("risk-name").scrollIntoView({ block: "start" });
});
