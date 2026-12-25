// The smart-money part of the overview: which coins a few well-known people bought or sold,
// what they said, and whom ZachXBT warned about. Display only. Nothing here reaches a strategy
// or the simulated account. Loaded before app.js, which supplies fetchJson and formatTradeTime.

const SMART_ACTIONS = {
  BUY: ["買進", "long"], SELL: ["賣出", "short"], LONG: ["做多", "long"], SHORT: ["做空", "short"],
  TO_EXCHANGE: ["轉到交易商", ""], FROM_EXCHANGE: ["從交易所提出", ""],
};
const SMART_BASIS = {
  TRACKED_WALLET: "追蹤者標記的錢包，本人未證實",
  COMPANY: "公司的買賣，不是個人",
};
// The view is refreshed every hour. Later than this means that several runs were missed.
const SMART_LATE_MS = 6 * 60 * 60 * 1000;
const SMART_DAY_MS = 24 * 60 * 60 * 1000;

const smartIsSafe = data => data?.schema === "qookey-smart-money-view-v0.2" && data.authority === false
  && data.mode === "RESEARCH_DISPLAY_ONLY"
  && ["events", "people", "statements", "warnings"].every(part => Array.isArray(data[part]))
  && Object.values(data.safetyBoundary || { missing: true }).every(value => value === false);

const smartCount = value => (value >= 1e8 ? `${(value / 1e8).toFixed(2)} 億`
  : value >= 1e5 ? `${(value / 1e4).toLocaleString("en-US", { maximumFractionDigits: 1 })} 萬`
    : value.toLocaleString("en-US", { maximumFractionDigits: 2 }) + " ");
const smartPercent = value => `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value).toFixed(1)}%`;
const smartPrice = value => `$${globalThis.QookeyLiveMarket.formatPrice(value)}`;

function smartRow(url, ...parts) {
  if (!/^https:\/\//.test(url)) return homeNode("li", "", ...parts);
  const link = homeLink("", url);
  link.append(...parts);
  return homeNode("li", "", link);
}

function smartHeadline(row) {
  const title = homeNode("small", "", row.title);
  title.lang = "en";
  return title;
}

// How far the price of the coin moved since the news, whoever was right.
function smartEvent(row) {
  const [action, tone] = SMART_ACTIONS[row.action];
  const stable = row.coin === "USD";
  const coin = stable ? "穩定幣" : row.coin;
  const size = [row.amount && `${smartCount(row.amount)}枚`, row.usd && `約 ${smartCount(row.usd)}美元`];
  const facts = [homeTime(row.atMs), ...size, row.price && `當時 ${smartPrice(row.price)}`].filter(Boolean).join("　");
  const change = row.price && row.priceNow ? (row.priceNow / row.price - 1) * 100 : null;
  return smartRow(row.url, ...(stable ? [] : [globalThis.QookeyLiveMarket.coinMark(row.coin)]),
    homeNode("span", "smart-what",
      homeNode("strong", "", `${row.name} `, homeNode("span", `smart-side ${tone}`, action), ` ${coin}`),
      homeNode("small", "", facts), smartHeadline(row),
      homeNode("small", "", `${row.source} ↗　${SMART_BASIS[row.basis]}${stable || row.listed ? "" : "　Pionex 沒有合約"}`)),
    change === null ? "" : homeNode("span", `change ${change < 0 ? "fall" : change > 0 ? "rise" : ""}`, smartPercent(change)));
}

function smartPerson(row) {
  const days = row.lastAtMs ? Math.floor((Date.now() - row.lastAtMs) / SMART_DAY_MS) : null;
  const last = days === null ? "目前查不到最近的買賣" : days < 1 ? "24 小時內有動作" : `${days} 天前有動作`;
  return homeNode("li", "", homeNode("span", "smart-what", homeNode("strong", "", row.name),
    homeNode("small", "", row.style), homeNode("small", "", last)));
}

const smartArticle = row => smartRow(row.url, homeNode("span", "smart-what",
  ...(row.name ? [homeNode("strong", "", row.name)] : []), smartHeadline(row),
  homeNode("small", "", `${homeTime(row.atMs)}　${row.source} ↗`)));

function renderSmartMoney(data) {
  const safe = smartIsSafe(data);
  const ready = safe && Boolean(data.readAtMs);
  const waiting = !safe ? "暫時讀不到。" : "第一次資料還在準備。";
  const fill = (id, rows, show, empty) => document.getElementById(id)
    .replaceChildren(...(ready && rows.length ? rows.map(show) : [homeNode("li", "", ready ? empty : waiting)]));
  const late = ready && Date.now() - data.readAtMs > SMART_LATE_MS;
  document.getElementById("smart-money-time").textContent = ready
    ? `${late ? "目前讀不到新的，停在 " : ""}${homeTime(data.readAtMs)}${late ? "" : " 更新"}` : waiting;
  fill("smart-events", data?.events, smartEvent, "最近 60 天查不到買賣。");
  fill("smart-people", data?.people, smartPerson, "還沒有名單。");
  fill("smart-statements", data?.statements, smartArticle, "最近 60 天沒有新的。");
  fill("smart-warnings", data?.warnings, smartArticle, "最近 60 天沒有新的。");
}

// A phone starts with the short form of the long blocks of the overview.
for (const more of document.querySelectorAll(".smart-more")) {
  const label = more.textContent;
  more.addEventListener("click", () => {
    const open = more.getAttribute("aria-expanded") !== "true";
    more.setAttribute("aria-expanded", String(open));
    more.textContent = open ? "收起" : label;
  });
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
