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
const traderView = { sources: {}, group: null, data: null, horizon: "ALL", id: null, trades: [], trade: 0, period: null };
// A trade is drawn with bars before it, so that the reason for the entry can be seen.
const TRADE_BARS = { before: 40, after: 8, fewest: 60, most: 150 };

function tradersSafe(data, group) {
  return data?.schema === TRADER_GROUPS[group].schema && data.authority === false
    && data.mode === "RESEARCH_PAPER_ONLY" && Array.isArray(data.traders)
    && Object.values(data.safetyBoundary || { missing: true }).every(value => value === false);
}

const traderMoney = value =>
  `<span class="${value < 0 ? "cell-loss" : "cell-pass"}">${paperUsd(value, { signed: true })}</span>`;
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

// Only the league has names. A fixed strategy can share its id with an analyst.
const traderPerson = (row, group = traderView.group) => (group === "LEAGUE" ? TRADER_PEOPLE[row.id] : null) ?? null;

const traderRows = data => [...data.traders, ...(data.headTraders || []), ...(data.lateTraders || []), data.control].filter(Boolean);

// The published candles of one period, or null when this coin has none.
async function readTradeBars(coin, period) {
  if (!coin?.charts?.includes(period)) return null;
  const { schema, authority, startMs, stepMs, bars } =
    await fetchJson(`./data/coin-plans/bars/${encodeURIComponent(coin.file)}-${period}.json`);
  if (schema !== "qookey-coin-bars-v0.1" || authority !== false || !(bars?.length > 1)) return null;
  return bars.map(([open, high, low, close], index) => [startMs + index * stepMs, open, high, low, close]);
}

// Hourly bars for a short trade, longer ones when it would not fit on the chart.
function tradePeriod(trade, now) {
  const hours = ((trade.exitedAtMs ?? now) - trade.enteredAtMs) / 3_600_000;
  return hours <= 72 ? "1H" : hours <= 20 * 24 ? "4H" : "1D";
}

function tradeStory(trade) {
  const side = trade.side === "SHORT" ? "放空" : trade.side === "HEDGED" ? "買現貨並放空合約" : "買進";
  const change = trade.netPnlUsd / trade.notionalUsd * 100;
  const result = `${paperUsd(trade.netPnlUsd, { signed: true })}（部位的 ${paperPercent(change, { signed: true })}）`;
  return `${formatTradeTime(trade.enteredAtMs)}以 ${number(trade.entryPrice, 6)} ${side}，用了 ${paperUsd(trade.notionalUsd)}。`
    + (trade.exitedAtMs
      ? `${formatTradeTime(trade.exitedAtMs)}以 ${number(trade.exitPrice, 6)} 出場，原因是${paperLabel(TRADER_EXITS, trade.exitReason)}，淨損益 ${result}。`
      : `還沒出場，目前損益 ${result}。`);
}

async function renderTraderTrade() {
  const { trades, trade: place, id, data } = traderView;
  const block = document.getElementById("trader-trade");
  const chosen = trades[place];
  block.hidden = !chosen;
  document.querySelectorAll("#trader-trades [data-trade]").forEach(button =>
    button.setAttribute("aria-pressed", String(Number(button.dataset.trade) === place)));
  if (!chosen) return;
  const now = data.dataThroughMs;
  const period = traderView.period ?? tradePeriod(chosen, now);
  document.getElementById("trader-trade-name").textContent = `${chosen.coin} 的進出場`;
  document.getElementById("trader-trade-place").textContent = `第 ${place + 1} 筆，共 ${trades.length} 筆`;
  document.getElementById("trader-trade-story").textContent = tradeStory(chosen);
  document.querySelectorAll("#trader-trade-periods button").forEach(button =>
    button.setAttribute("aria-pressed", String(button.dataset.tradePeriod === period)));
  const link = document.getElementById("trader-trade-link");
  link.href = `#chart/${encodeURIComponent(chosen.coin)}`;
  const chart = document.getElementById("trader-trade-chart");
  const note = document.getElementById("trader-trade-note");
  chart.setAttribute("aria-busy", "true");
  let bars = null;
  try {
    await loadCoinPlans();
    bars = await readTradeBars(planView.index?.coins.find(item => item.id === chosen.coin), period);
  } catch (error) {
    console.warn("Trade chart unavailable", chosen.coin, period, error);
  }
  // Another trade was chosen while this one was loading.
  if (traderView.trades !== trades || traderView.trade !== place || traderView.id !== id
    || (traderView.period ?? tradePeriod(chosen, now)) !== period) return;
  chart.removeAttribute("aria-busy");
  const { step } = PLAN_PERIODS[period];
  const end = bars && bars.at(-1)[0] + step;
  chart.hidden = !bars || bars[0][0] > chosen.enteredAtMs || end <= chosen.enteredAtMs;
  if (chart.hidden) {
    chart.replaceChildren();
    note.textContent = bars && end <= chosen.enteredAtMs
      ? "這個週期的 K 線還沒更新到進場時間，通常幾小時內會補上。可以先換別的週期。"
      : "這個週期目前沒有這個幣的 K 線，可以換別的週期。";
    return;
  }
  const index = time => Math.floor((time - bars[0][0]) / step);
  const last = Math.min(chosen.exitedAtMs ? index(chosen.exitedAtMs) + TRADE_BARS.after : bars.length - 1, bars.length - 1);
  let first = Math.max(Math.min(index(chosen.enteredAtMs) - TRADE_BARS.before, last - TRADE_BARS.fewest), 0);
  if (last - first > TRADE_BARS.most) first = Math.max(Math.min(index(chosen.enteredAtMs) - 5, last - TRADE_BARS.most), 0);
  const candles = bars.slice(first, last + 1);
  const until = candles.at(-1)[0] + step;
  const inside = trades.filter(trade => trade.coin === chosen.coin
    && trade.enteredAtMs >= candles[0][0] && trade.enteredAtMs < until);
  renderPlanChart(chart, {
    id: chosen.coin, period, data: { candles, ema20: [], ema50: [] }, plan: {},
    price: chosen.exitedAtMs ? null : chosen.markPrice,
    trades: inside.map(trade => {
      const left = trade.exitedAtMs && trade.exitedAtMs < until;
      return {
        enteredAtMs: trade.enteredAtMs, entryPrice: trade.entryPrice, exitedAtMs: left ? trade.exitedAtMs : null,
        exitPrice: left ? trade.exitPrice : trade.markPrice ?? candles.at(-1)[4],
        short: trade.side === "SHORT", won: trade.netPnlUsd >= 0, chosen: trade === chosen
      };
    })
  });
  chart.querySelector(".plan-legend").append(...[["long", "▲", "買進"], ["short", "▼", "放空"], ["exit", "✕", "出場"]]
    .map(([tone, sign, text]) => homeNode("span", "", homeNode("b", `trade-sign ${tone}`, sign), text)));
  note.textContent = (inside.length > 1 ? `圖上有這位在 ${chosen.coin} 的 ${inside.length} 筆交易，粗的是現在看的這一筆。` : "")
    + `綠線是賺錢，紅線是虧損。`
    + (!chosen.exitedAtMs && until < now ? `K 線到 ${formatTradeTime(until)}，比最新成績早一點。` : "")
    + (chosen.side === "HEDGED" ? "圖上是合約的價格。" : "");
}

function chooseTrade(place, { scroll = false } = {}) {
  traderView.trade = place;
  traderView.period = null;
  renderTraderTrade();
  if (scroll) document.getElementById("trader-trade").scrollIntoView({ block: "start" });
}

function renderTraderDetail() {
  const { data, id } = traderView;
  const row = traderRows(data).find(item => item.id === id);
  const control = row === data.control;
  const person = traderPerson(row);
  document.getElementById("trader-name").textContent = person ? `${person[0]}：${row.name}` : row.name;
  const character = document.getElementById("trader-character");
  character.hidden = !person;
  character.textContent = person?.[1] ?? "";
  document.getElementById("trader-summary").textContent =
    `${traderHolding(row, control)}目前淨值 ${paperUsd(row.equityUsd)}`
    + (control ? "。" : `，已扣手續費 ${paperUsd(row.feesUsd)}，${row.fundingUsd < 0 ? "已收" : "已付"}資金費 ${paperUsd(Math.abs(row.fundingUsd))}。`);
  document.getElementById("trader-trades").hidden = control;
  const guide = control ? null : traderGuide(row);
  document.getElementById("trader-guide").hidden = !guide;
  if (guide) ["trader-guide-entry", "trader-guide-exit"].forEach((name, index) => {
    document.getElementById(name).textContent = guide[index];
  });
  // The newest entry first, and what is still held before what has ended.
  const held = row.open.slice().sort((one, other) => other.enteredAtMs - one.enteredAtMs);
  traderView.trades = control ? [] : [...held, ...row.closed];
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
  const coin = trade => `<button class="trader-select" type="button" data-trade="${traderView.trades.indexOf(trade)}" aria-label="在 K 線上看 ${escapeHtml(trade.coin)} 這筆交易">${escapeHtml(trade.coin)}</button>${TRADER_SIDES[trade.side] || ""}${traderReason(trade)}`;
  setPaperRows("trader-open-table", held.map(trade => [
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
  chooseTrade(0);
}

// What the same coins returned without any strategy, or null before there is a price.
function marketRow(data) {
  if (data.status !== "READY" || !Number.isFinite(data.buyAndHoldPct)) return null;
  return {
    name: `平均買進同樣 ${data.coins.length} 個幣，未扣成本`, returnPct: data.buyAndHoldPct,
    equityUsd: data.initialEquityUsd * (1 + data.buyAndHoldPct / 100)
  };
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
  // Holding the same coins is the bar to clear, so it stands in the list and not only below it.
  const held = marketRow(data);
  if (held) rows.splice(data.control ? rows.filter(row => row.returnPct >= held.returnPct).length : rows.length, 0, held);
  const scale = percentScale(rows.map(row => row.returnPct));
  document.getElementById("trader-table").innerHTML = rows.map(row => row === held ? `<tr class="market-row">
    <th scope="row">什麼都不做<small class="trader-strategy">${escapeHtml(row.name)}</small></th>
    <td>大盤</td><td>${paperUsd(row.equityUsd)}</td>
    <td><span class="${row.returnPct < 0 ? "cell-loss" : "cell-pass"}">${paperPercent(row.returnPct, { signed: true })}</span></td>
    <td>不適用</td><td>不適用</td><td>不適用</td><td>不適用</td></tr>` : `<tr>
    <th scope="row">${ranks.has(row.id) ? `<span class="trader-rank">第 ${ranks.get(row.id)} 名</span>` : row.startMs ? `<span class="trader-rank">${formatTradeTime(row.startMs).slice(5, 10)} 加入</span>` : ""}<button class="trader-select" type="button" data-trader="${escapeHtml(row.id)}"
      aria-pressed="${row.id === traderView.id}">${escapeHtml(traderPerson(row)?.[0] ?? row.name)}</button>${traderPerson(row) ? `<small class="trader-strategy">${escapeHtml(row.name)}</small>` : ""}</th>
    <td>${TRADER_HORIZONS[row.horizon] || (row === data.control ? "對照" : "主管")}</td><td>${paperUsd(row.equityUsd)}</td>
    <td><span class="${row.returnPct < 0 ? "cell-loss" : "cell-pass"}">${paperPercent(row.returnPct, { signed: true })}</span></td>
    <td>${paperPercent(row.maxDrawdownPct)}</td>${row === data.control
      ? "<td>不適用</td><td>不適用</td><td>不適用</td>"
      : `<td>${number(row.closedCount, 0)} 筆</td><td>${traderWinRate(row, data.minimumClosedTrades)}</td><td>${number(row.open.length, 0)} 筆</td>`}</tr>`).join("");
  // The page allows no style in the text of an element, so the bars are added as nodes.
  document.querySelectorAll("#trader-table tr").forEach((line, index) =>
    line.children[3].append(percentBar(rows[index].returnPct || null, scale)));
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
  const linked = coinFromLocation();
  const opened = Boolean(linked) && linked !== traderView.id && openTrader(linked);
  renderTraderGroup();
  if (opened) document.getElementById("trader-name").scrollIntoView({ block: "start" });
}

// The address can name an account (#traders/head-bold), so a link opens it.
function openTrader(id) {
  const group = Object.keys(TRADER_GROUPS).find(name =>
    tradersReady(traderView.sources[name], name) && traderRows(traderView.sources[name]).some(row => row.id === id));
  if (!group) return false;
  Object.assign(traderView, { group, horizon: "ALL", id });
  return true;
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
  window.history.replaceState(window.history.state, "", `#traders/${encodeURIComponent(traderView.id)}`);
  document.querySelectorAll("#trader-table button").forEach(item =>
    item.setAttribute("aria-pressed", String(item === button)));
  renderTraderDetail();
  document.getElementById("trader-name").scrollIntoView({ block: "start" });
});
document.getElementById("trader-trades").addEventListener("click", event => {
  const button = event.target.closest("[data-trade]");
  if (button) chooseTrade(Number(button.dataset.trade), { scroll: true });
});
document.getElementById("trader-trade-steps").addEventListener("click", event => {
  const step = Number(event.target.closest("button")?.dataset.step);
  const { trades, trade } = traderView;
  if (step) chooseTrade((trade + step + trades.length) % trades.length);
});
document.getElementById("trader-trade-periods").addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  traderView.period = button.dataset.tradePeriod;
  renderTraderTrade();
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

// The overview: who leads, and what each analyst did last. Every row opens that analyst.
function homeAnalyst(row, place, scale) {
  const trades = [...row.open, ...row.closed].sort((one, other) =>
    (other.exitedAtMs ?? other.enteredAtMs) - (one.exitedAtMs ?? one.enteredAtMs));
  const [last] = trades;
  const what = last && (last.exitedAtMs ? "出場" : { SHORT: "放空", HEDGED: "對沖" }[last.side] ?? "買進");
  const link = homeNode("a", "", homeNode("span", "analyst-place", place),
    homeNode("span", "analyst-name", homeNode("strong", "", TRADER_PEOPLE[row.id]?.[0] ?? row.name), homeNode("span", "", row.name),
      homeNode("small", "", last ? `${homeTime(last.exitedAtMs ?? last.enteredAtMs)} ${what} ${last.coin}，持倉 ${row.open.length} 筆` : "還沒有交易，持有現金")),
    percentBar(row.returnPct || null, scale),
    homeNode("span", `change ${row.returnPct < 0 ? "fall" : row.returnPct > 0 ? "rise" : ""}`, paperPercent(row.returnPct, { signed: true })));
  link.href = `#traders/${encodeURIComponent(row.id)}`;
  return homeNode("li", "", link);
}

async function loadHomeAnalysts() {
  const block = document.getElementById("home-analysts");
  let data = null;
  try { data = await fetchJson(`./data/${TRADER_GROUPS.LEAGUE.file}`); }
  catch (error) { console.warn("Research league unavailable", error); }
  block.hidden = !tradersReady(data, "LEAGUE") || data.status !== "READY";
  if (block.hidden) return;
  const ranked = [...data.traders].sort((one, other) => other.returnPct - one.returnPct);
  const others = [...(data.headTraders || []), ...(data.lateTraders || [])];
  const market = marketRow(data);
  document.getElementById("home-analyst-market").textContent = market
    ? `什麼都不做，${market.name}：${paperPercent(market.returnPct, { signed: true })}。${ranked.length} 位中有 ${ranked.filter(row => row.returnPct > market.returnPct).length} 位贏過它。` : "";
  const scale = percentScale([...ranked, ...others].map(row => row.returnPct));
  document.getElementById("home-analyst-list").replaceChildren(
    ...ranked.map((row, index) => homeAnalyst(row, String(index + 1), scale)),
    ...others.map(row => homeAnalyst(row, row.startMs ? "新" : "主管", scale)));
  document.getElementById("home-analyst-time").textContent = `${homeTime(data.dataThroughMs)} 更新`;
}
