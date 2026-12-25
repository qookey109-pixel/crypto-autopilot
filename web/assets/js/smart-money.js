// The smart-money part of the overview: what traders with a record of early entries hold, and
// what well-known people and companies published. Display only. Nothing here reaches a strategy
// or the simulated account. Loaded before app.js, which supplies fetchJson and formatTradeTime.

const SMART_SIDES = { LONG: ["做多", "long"], SHORT: ["做空", "short"] };
// The view is refreshed every hour. Later than this means that several runs were missed.
const SMART_LATE_MS = 6 * 60 * 60 * 1000;
const SMART_LINK = /^https:\/\/(www\.sec\.gov|cryptohayes\.substack\.com)\//;

const smartIsSafe = data => data?.schema === "qookey-smart-money-view-v0.1" && data.authority === false
  && data.mode === "RESEARCH_DISPLAY_ONLY" && Array.isArray(data.publications)
  && Object.values(data.safetyBoundary || { missing: true }).every(value => value === false);

const smartUsd = value => (value >= 1e8 ? `$${(value / 1e8).toFixed(1)} 億`
  : `$${(value / 1e4).toLocaleString("en-US", { maximumFractionDigits: 0 })} 萬`);
const smartPercent = value => `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value).toFixed(1)}%`;
const smartPrice = value => globalThis.QookeyLiveMarket.formatPrice(value);
const smartAddress = address => `${address.slice(0, 6)}…${address.slice(-4)}`;

function smartSide(side) {
  const [label, tone] = SMART_SIDES[side];
  return homeNode("span", `smart-side ${tone}`, label);
}

// How far the price has moved in the direction of the position since the entry.
function smartGain(side, entry, price) {
  if (!entry || !price) return "";
  const gain = (price / entry - 1) * (side === "LONG" ? 100 : -100);
  return homeNode("span", `change ${gain < 0 ? "fall" : gain > 0 ? "rise" : ""}`, smartPercent(gain));
}

// Only a coin that Pionex lists has details to open.
function smartCoinRow(row, title, note, end) {
  const parts = [globalThis.QookeyLiveMarket.coinMark(row.coin),
    homeNode("span", "smart-what", homeNode("strong", "", row.coin, " ", ...title), homeNode("small", "", note)), end];
  if (!row.listed) return homeNode("li", "", ...parts);
  const link = homeNode("a", "", ...parts);
  link.href = `#market/${encodeURIComponent(row.coin)}`;
  return homeNode("li", "", link);
}

function smartShared(row) {
  const side = row.long.traders === row.short.traders
    ? (row.long.usd >= row.short.usd ? "LONG" : "SHORT") : row.long.traders > row.short.traders ? "LONG" : "SHORT";
  const main = side === "LONG" ? row.long : row.short;
  const other = side === "LONG" ? row.short : row.long;
  const count = homeNode("span", `smart-side ${SMART_SIDES[side][1]}`, `${main.traders} 人${SMART_SIDES[side][0]}`);
  return smartCoinRow(row, [count],
    `${other.traders ? `${other.traders} 人${side === "LONG" ? "做空" : "做多"}，` : ""}均價 ${smartPrice(main.entryPrice)}，共 ${smartUsd(main.usd)}`,
    smartGain(side, main.entryPrice, row.price));
}

const smartEntry = row => smartCoinRow(row, [smartSide(row.side)],
  `${homeTime(row.atMs)}　${smartPrice(row.price)}　${smartUsd(row.usd)}　${row.trader} 號`,
  smartGain(row.side, row.price, row.priceNow));

function smartPublication(row) {
  const amount = value => value.toLocaleString("en-US");
  const { purchase } = row;
  const text = row.kind === "ARTICLE" ? `新文章：${row.title}`
    : purchase ? `公司買入 ${amount(purchase.bought)} ${row.coin}${purchase.averagePrice
      ? `，均價 $${amount(purchase.averagePrice)}` : ""}，共持有 ${amount(purchase.held)}`
      : `最新公司公告（持有 ${row.coin}）`;
  const what = homeNode("span", "smart-what", homeNode("strong", "", row.name), homeNode("small", "", text),
    homeNode("small", "", homeTime(row.atMs)));
  if (!SMART_LINK.test(row.url)) return homeNode("li", "", what);
  const link = homeLink("", row.url);
  link.append(what, homeNode("span", "", "↗"));
  return homeNode("li", "", link);
}

function smartTrader(trader) {
  const { record } = trader;
  const table = homeNode("table", "");
  const head = homeNode("tr", "", ...["幣種", "部位", "占帳戶", "進場均價", "現價", "漲跌"].map(text => {
    const cell = homeNode("th", "", text);
    cell.scope = "col";
    return cell;
  }));
  table.append(homeNode("thead", "", head), homeNode("tbody", "", ...trader.positions.map(row => homeNode("tr", "",
    homeNode("td", "", homeNode("strong", "", row.coin), " ", smartSide(row.side)),
    homeNode("td", "", smartUsd(row.usd)),
    homeNode("td", "", row.accountShare === null ? "—" : `${(row.accountShare * 100).toFixed(0)}%`),
    homeNode("td", "", smartPrice(row.entryPrice), ...(row.openedAtMs
      ? [homeNode("br", ""), homeNode("small", "", homeTime(row.openedAtMs))] : [])),
    homeNode("td", "", smartPrice(row.price)),
    homeNode("td", "", smartGain(row.side, row.entryPrice, row.price))))));
  const wrap = homeNode("div", "table-wrap", table);
  wrap.tabIndex = 0;
  wrap.setAttribute("role", "region");
  wrap.setAttribute("aria-label", `${trader.number} 號的持倉`);
  const more = trader.positionCount - trader.positions.length;
  return homeNode("article", "smart-trader",
    homeNode("h4", "", `${trader.number} 號　`, homeLink(`${smartAddress(trader.address)} ↗`,
      `https://app.hyperliquid.xyz/explorer/address/${trader.address}`)),
    homeNode("small", "", `過去 90 天進場 ${record.entries} 次，${Math.round(record.hitRate * 100)}% 在 3 天後比那個幣平常的走勢好，中位數多 ${(record.medianGain * 100).toFixed(1)}%。`),
    trader.positions.length ? wrap : homeNode("p", "", "目前沒有 1 萬美元以上的永續合約持倉。"),
    ...(more > 0 ? [homeNode("small", "", `還有 ${more} 個較小的持倉。`)] : []));
}

function smartNote(traders) {
  if (!traders) return "只供參考，不是買賣建議，也不會影響模擬帳戶。";
  const after = traders.afterChoice;
  return `從 Hyperliquid 公開排行榜檢查 ${traders.checked} 個大帳戶，${traders.passed} 個過去進場後常領先，選出最好的 ${traders.traders.length} 個，每週重選。`
    + (after.entries ? `入選後的新進場已滿 3 天的有 ${after.entries} 次，${Math.round(after.hitRate * 100)}% 領先。`
      : "入選後的新進場還沒有滿 3 天的，所以還不知道這個挑法準不準。")
    + "過去領先可能只是運氣。他們也可能在別的地方有相反的部位。只供參考，不是買賣建議，也不會影響模擬帳戶。";
}

function renderSmartMoney(data) {
  const fill = (id, rows, empty) => document.getElementById(id)
    .replaceChildren(...(rows.length ? rows : [homeNode("li", "", empty)]));
  const safe = smartIsSafe(data);
  const traders = safe ? data.traders : null;
  const waiting = !safe ? "暫時讀不到。" : traders ? "" : "第一次資料還在準備。";
  const late = traders && Date.now() - traders.readAtMs > SMART_LATE_MS;
  document.getElementById("smart-money-time").textContent = traders
    ? `${late ? "目前讀不到新的，停在 " : ""}${homeTime(traders.readAtMs)}${late ? "" : " 更新"}` : waiting;
  const none = traders && !traders.traders.length ? "目前沒有帳戶通過挑選。" : "";
  fill("smart-coins", (traders?.coins ?? []).slice(0, 6).map(smartShared), waiting || none || "目前沒有共同持有的幣種。");
  fill("smart-entries", (traders?.entries ?? []).slice(0, 6).map(smartEntry), waiting || none || "7 天內沒有新進場。");
  fill("smart-public", (safe ? data.publications : []).map(smartPublication), safe ? "還沒有公告。" : waiting);
  document.getElementById("smart-traders").hidden = !traders?.traders.length;
  document.getElementById("smart-trader-list").replaceChildren(...(traders?.traders ?? []).map(smartTrader));
  document.getElementById("smart-note").textContent = smartNote(traders);
}

async function loadSmartMoney() {
  let data = null;
  try { data = await fetchJson("./data/smart-money.json"); }
  catch (error) { console.warn("Smart money view unavailable", error); }
  try { renderSmartMoney(data); }
  catch (error) {
    console.warn("Smart money view rejected", error);
    renderSmartMoney(null);
  }
}
