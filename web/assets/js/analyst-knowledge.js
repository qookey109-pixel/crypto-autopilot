// Knowledge beside the analysts, for reading only. The lists come from the knowledge base and were
// chosen by fixed rules when the site was built. Nothing here changes a trade, an account or a rank:
// when the file is missing, only this block goes away.

const KNOWLEDGE_PAGES = "https://github.com/qookey109-pixel/crypto-autopilot/blob/main/";
const knowledgeView = { data: null, loading: null, analyst: null, use: null, all: false };
// How many moves the sentence about the prices before a trade looks back.
const KNOWLEDGE_MOVES = 20;

function knowledgeSafe(data) {
  return data?.schema === "qookey-analyst-knowledge-v0.1" && data.authority === false
    && data.mode === "REFERENCE_ONLY" && data.affectsDecision === false
    && Array.isArray(data.analysts) && data.analysts.length > 0
    && data.analysts.every(({ lists }) => Object.values(lists).every(rows => rows.every(({ id }) => data.items[id])));
}

function knowledgeLink(id, text) {
  const link = homeNode("a", "", text);
  link.href = KNOWLEDGE_PAGES + knowledgeView.data.items[id].path;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function knowledgeCard({ id, why }) {
  const { items, names } = knowledgeView.data;
  const item = items[id];
  const parts = [["內容", item.text], ["什麼時候不能用", item.limit]];
  if (item.data) parts.push(["資料", `${item.data.what}：${names.access[item.data.access]}。${item.data.note}`]);
  return homeNode("li", why === "COUNTER" ? "counter" : "",
    homeNode("p", "knowledge-tags", homeNode("b", "", names.why[why]), homeNode("span", "", names.status[item.status])),
    homeNode("h3", "", knowledgeLink(id, item.title)),
    homeNode("dl", "", ...parts.flatMap(([name, text]) => [homeNode("dt", "", name), homeNode("dd", "", text)])));
}

function knowledgeTabs(id, choices, chosen, key) {
  document.getElementById(id).replaceChildren(...choices.map(([value, name]) => {
    const button = homeNode("button", "", name);
    button.type = "button";
    button.dataset[key] = value;
    button.setAttribute("aria-pressed", String(value === chosen));
    return button;
  }));
}

function renderAnalystKnowledge() {
  const { data, all } = knowledgeView;
  const person = data.analysts.find(({ id }) => id === knowledgeView.analyst) ?? data.analysts[0];
  knowledgeView.analyst = person.id;
  if (!person.lists[knowledgeView.use]) [knowledgeView.use] = Object.keys(person.lists);
  const rows = person.lists[knowledgeView.use];
  knowledgeTabs("knowledge-analysts", data.analysts.map(({ id, name }) => [id, name]), person.id, "analyst");
  knowledgeTabs("knowledge-uses", Object.keys(person.lists).map(use => [use, data.names.use[use]]), knowledgeView.use, "use");
  document.getElementById("knowledge-list").replaceChildren(...(all ? rows : rows.slice(0, data.shown)).map(knowledgeCard));
  const more = document.getElementById("knowledge-more");
  more.hidden = rows.length <= data.shown;
  more.textContent = all ? `只看前 ${data.shown} 筆` : `看全部 ${rows.length} 筆`;
  more.setAttribute("aria-expanded", String(all));
}

async function loadAnalystKnowledge() {
  knowledgeView.loading ??= fetchJson("./data/analyst-knowledge.json").then(data => {
    if (!knowledgeSafe(data)) throw new Error("unexpected content");
    knowledgeView.data = data;
    renderAnalystKnowledge();
  }).catch(error => {
    console.warn("Analyst knowledge unavailable", error);
    knowledgeView.loading = null;
  });
  await knowledgeView.loading;
  document.getElementById("analyst-knowledge").hidden = !knowledgeView.data;
}

// The block follows the analyst that the reader opens above it.
function followAnalyst(id) {
  const { data } = knowledgeView;
  if (data && !data.analysts.some(analyst => analyst.id === id)) return;
  Object.assign(knowledgeView, { analyst: id, all: false });
  if (data) renderAnalystKnowledge();
}

// How straight the price ran before the entry: the change from end to end, divided by the sum of
// all moves. Only bars that had closed by the entry count. Null when one of them is missing.
function directionBefore(bars, step, enteredAtMs) {
  const closed = (bars ?? []).filter(([openedAtMs]) => openedAtMs + step <= enteredAtMs).slice(-KNOWLEDGE_MOVES - 1);
  if (closed.length <= KNOWLEDGE_MOVES || enteredAtMs - (closed.at(-1)[0] + step) >= step) return null;
  const closes = closed.map(bar => bar[4]);
  if (!closes.every(Number.isFinite)) return null;
  const path = closes.slice(1).reduce((sum, close, index) => sum + Math.abs(close - closes[index]), 0);
  if (!path) return null;
  const change = closes.at(-1) - closes[0];
  return { efficiency: change / path, change: change / closes[0] * 100, path: path / closes[0] * 100 };
}

async function renderTradeMarket(trade, chosen) {
  const block = document.getElementById("trader-trade-market");
  block.hidden = true;
  await loadAnalystKnowledge();
  const found = {};
  try {
    await loadCoinPlans();
    const coin = planView.index?.coins.find(item => item.id === trade.coin);
    for (const period of ["1H", "4H"]) {
      found[period] = directionBefore(await readTradeBars(coin, period), PLAN_PERIODS[period].step, trade.enteredAtMs);
    }
  } catch (error) {
    console.warn("Prices before the trade unavailable", trade.coin, error);
  }
  // Another trade was chosen while this one was loading.
  if (!chosen() || !knowledgeView.data || !(found["1H"] || found["4H"])) return;
  const lines = Object.entries({ "1H": null, "4H": null, ...found }).map(([period, result]) => homeNode("li", "",
    homeNode("b", "", `${PLAN_PERIODS[period].label}　`), result
      ? `前 ${KNOWLEDGE_MOVES} 根的淨變動 ${paperPercent(result.change, { signed: true })}，來回加起來走了 ${paperPercent(result.path)}，方向效率 ${number(result.efficiency, 2)}。`
      : "已收盤的 K 線不夠，算不出來。"));
  const { marketNotes, items } = knowledgeView.data;
  block.replaceChildren(homeNode("h4", "", "進場前的行情"), homeNode("ul", "", ...lines),
    homeNode("p", "chart-source", "方向效率越接近 1 或 −1，價格走得越直。越接近 0，來回越多。這是事後用已收盤的 K 線算的，不是這筆交易的進場理由，也不能拿來猜漲跌。相關知識：",
      ...marketNotes.flatMap((id, index) => [index ? "、" : "", knowledgeLink(id, items[id].title)]), "。"));
  block.hidden = false;
}

document.getElementById("analyst-knowledge").addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  const { analyst, use } = button.dataset;
  if (analyst) Object.assign(knowledgeView, { analyst, all: false });
  else if (use) Object.assign(knowledgeView, { use, all: false });
  else knowledgeView.all = !knowledgeView.all;
  renderAnalystKnowledge();
  const again = analyst ? "#knowledge-analysts" : use ? "#knowledge-uses" : null;
  if (again) document.querySelector(`${again} [aria-pressed="true"]`).focus();
});
