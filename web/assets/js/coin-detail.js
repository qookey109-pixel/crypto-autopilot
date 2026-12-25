// The details of one coin, in a window over the market table. The address names the coin
// (#market/BTC), so a link opens it and the Back button closes it. Loaded before app.js,
// which calls open() on every change of page. Display only: nothing here can place an order.
globalThis.QookeyCoinDetail = (() => {
  const CHANGES = [["hour", "1 小時"], ["fourHours", "4 小時"], ["day", "1 天"], ["week", "1 週"]];
  const SOURCES = { binance: "Binance 現貨", spot: "派網現貨", perp: "派網永續合約" };
  const market = globalThis.QookeyLiveMarket;
  const dialog = document.getElementById("coin-dialog");
  const body = document.getElementById("coin-dialog-body");
  let shown = "";
  let period = "4H";
  // True when the reader opened the window from the table, so Back returns to the table.
  let overTable = false;
  // These fill the parts that follow the price.
  let fill = () => {};
  let fillPeriod = () => {};

  const facts = rows => homeNode("dl", "plan-facts", ...rows.map(([name, value, tone = ""]) =>
    homeNode("div", "", homeNode("dt", "", name), homeNode("dd", tone, value))));

  function marketFacts(quote) {
    if (!quote) return [];
    const week = [...quote.closes, quote.price];
    return [
      [`24 小時成交額（${SOURCES[quote.source]}）`, quote.turnover ? QookeyMarketOverview.usd(quote.turnover) : "—"],
      ["24 小時前價格", quote.open === null ? "—" : market.formatPrice(quote.open)],
      ...(quote.closes.length > 1 ? [
        ["近 7 日最高（4 小時收盤）", market.formatPrice(Math.max(...week))],
        ["近 7 日最低（4 小時收盤）", market.formatPrice(Math.min(...week))]
      ] : [])
    ];
  }

  function link(className, text, address) {
    const item = homeNode("a", className, text);
    item.href = `${address}/${encodeURIComponent(shown)}`;
    return item;
  }

  function periodTabs() {
    const tabs = homeNode("div", "tabs", ...Object.entries(PLAN_PERIODS).map(([name, { label }]) => {
      const button = homeNode("button", "", name);
      button.type = "button";
      button.setAttribute("aria-label", label);
      button.setAttribute("aria-pressed", String(name === period));
      button.addEventListener("click", () => {
        period = name;
        for (const other of tabs.children) other.setAttribute("aria-pressed", String(other === button));
        showPeriod();
      });
      return button;
    }));
    tabs.setAttribute("role", "group");
    tabs.setAttribute("aria-label", "週期");
    return tabs;
  }

  function show() {
    const heading = homeNode("h3", "", `${shown} / USDT`);
    heading.id = "coin-dialog-name";
    const about = homeNode("p", "");
    const value = homeNode("strong", "");
    const time = homeNode("small", "");
    const tags = CHANGES.map(([key, label]) => [key, label, homeNode("span", "change")]);
    const figures = homeNode("div", "");
    const parts = homeNode("div", "coin-dialog-period");
    parts.setAttribute("aria-busy", "true");
    body.replaceChildren(
      homeNode("div", "plan-coin", market.coinMark(shown), homeNode("div", "", heading, about), homeNode("div", "", value, homeNode("br", ""), time)),
      homeNode("dl", "coin-changes", ...tags.map(([, label, tag]) =>
        homeNode("div", "", homeNode("dt", "", label), homeNode("dd", "", tag)))),
      homeNode("div", "coin-dialog-tools", periodTabs(), homeNode("div", "coin-dialog-links",
        link("text-action", "看交易方案", "#plans"), link("main-button", "打開 K 線圖畫線", "#chart"))),
      parts, homeNode("h4", "", "市場數據"), figures);
    fill = () => {
      const quote = market.quote(shown);
      value.textContent = quote ? market.formatPrice(quote.price) : "—";
      time.className = quote?.live ? "live" : "";
      time.textContent = !quote ? "目前沒有報價"
        : quote.live ? `即時成交 ${planClock.format(market.livePrice(quote.symbol).timeMs)}` : `每小時更新 ${homeTime(quote.listAtMs)}`;
      about.textContent = quote ? `${SOURCES[quote.source]} · ${PLAN_CLASSES[quote.kind] ?? PLAN_CLASSES.unclassified} · 派網成交額第 ${quote.rank} 名` : "";
      for (const [key, , tag] of tags) market.showChange(tag, quote?.[key] ?? null);
      figures.replaceChildren(facts(marketFacts(quote)));
      // The plan below belongs to the perpetual, which has a price of its own.
      const planned = planView.index?.coins.find(item => item.id === shown);
      if (quote) market.follow("detail", new Set([quote.symbol, ...(planned ? [planned.symbol] : [])]));
    };
    fill();
    showPeriod();
  }

  // The chart, the plan and the state of the averages for the chosen period.
  async function showPeriod() {
    const [id, chosen] = [shown, period];
    const root = body.querySelector(".coin-dialog-period");
    root.setAttribute("aria-busy", "true");
    await loadCoinPlans();
    const coin = planView.index?.coins.find(item => item.id === id);
    const periods = coin && await readPlanPeriods(coin);
    // Another coin or period was chosen, or the window was closed, while this one was loading.
    if (shown !== id || period !== chosen || !root.isConnected) return;
    root.removeAttribute("aria-busy");
    fill();
    if (!coin) {
      root.replaceChildren(homeNode("p", "", planView.index || market.quote(id)
        ? "這個幣種目前沒有 K 線和方案。" : "目前讀不到這個幣種，請稍後再試。"));
      return;
    }
    const plan = periods ? periods[chosen] || { status: "PENDING" } : { status: "UNREADABLE" };
    const chart = homeNode("div", "plan-chart");
    const position = homeNode("div", "plan-position");
    let judgement = planJudgement(coin, chosen, plan);
    root.replaceChildren(...(plan.candles?.length > 1 ? [chart] : []), judgement, position, ...planSummary(plan),
      ...(plan.facts ? [homeNode("h4", "", `技術狀態（${PLAN_PERIODS[chosen].label}）`), facts(planFacts(plan.facts, coin))] : []),
      ...(plan.barCloseMs ? [homeNode("p", "chart-source", `K 線到 ${homeTime(plan.barCloseMs)} 收盤。台北時間，來源 Pionex 公開行情。${coin.market === "PERP" ? "這張圖和方案的價位是派網永續合約，和上面的價格會差一點。" : ""}只供參考，不會下單。`)] : []));
    const showNow = chart.isConnected
      ? renderPlanChart(chart, { id, period: chosen, data: plan, plan, price: coin.price }) : () => {};
    fillPeriod = () => {
      const next = planJudgement(coin, chosen, plan);
      if (next.textContent !== judgement.textContent) { judgement.replaceWith(next); judgement = next; }
      position.replaceChildren(...planPosition(plan, coin.price));
      showNow(coin.price);
    };
    fillPeriod();
  }

  // An empty name closes the window. app.js calls this twice for one step in the history.
  function open(id, { overTable: fromTable = false } = {}) {
    if (!id) {
      if (dialog.open) dialog.close();
      return;
    }
    if (dialog.open && id === shown) return;
    shown = id;
    fillPeriod = () => {};
    show();
    if (!dialog.open) {
      overTable = fromTable;
      dialog.showModal();
    }
    dialog.scrollTop = 0;
  }

  document.getElementById("coin-dialog-close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", event => {
    // The window itself is the target only where its content does not cover it: the backdrop.
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener("close", () => {
    shown = "";
    fill = fillPeriod = () => {};
    market.follow("detail", []);
    body.replaceChildren();
    // The reader closed it, so the address still names the coin.
    if (viewFromLocation() !== "market" || !coinFromLocation()) return;
    if (overTable) window.history.back();
    else window.history.replaceState(window.history.state, "", "#market");
  });
  document.addEventListener("qookey-prices", () => { fill(); fillPeriod(); });

  return Object.freeze({ open });
})();
