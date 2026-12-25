const { test, expect } = require("@playwright/test");

const RELAY = /^wss:\/\/qookey-pionex-relay\..*\.workers\.dev\/v2\/pionex\/stream$/;
const START = Date.parse("2026-12-22T09:00:00Z");
const MINUTE = 60_000;

const MARKET = "https://qookey-pionex-relay.q-oo109.workers.dev/v1/market";
const market = (readAtMs, change = {}) => ({ headers: { "Access-Control-Allow-Origin": "*" }, json: {
  schema: "qookey-market-overview-v0.1", readAtMs,
  totals: { marketCapUsd: 1.2134e12, marketCapChangePct: -1.25, volumeUsd: 6.1e10, volumeChangePct: 12.5, btcPct: 55.61, ethPct: 9.4 },
  mood: { value: 24, label: "Extreme Fear", atMs: START - 9 * 60 * MINUTE }, ...change,
} });

// Answers for the relay. The test sends trades through the returned object.
async function openPanel(page, { refuse = false, address = "./#market", binance = null } = {}) {
  const relay = { sockets: [], followed: new Set() };
  await page.clock.install({ time: START });
  await page.route("**/data/coin-plans/market.json", route => route.fulfill({ json: {
    schema: "qookey-coin-market-v0.1", authority: false, mode: "RESEARCH_DISPLAY_ONLY", status: "READY",
    source: "PIONEX_PUBLIC", pricesAtMs: START - MINUTE, withoutPrice: 43,
    coins: [
      ["PEPE", "PERP", 0.0000071234, 0.0000072, 21], ["BTC", "SPOT", 45000, 45000, 4343915579.8],
      ["币安人生", "PERP", 0.7477, 0.7616, 361000], ["NEW", "SPOT", 2, null, 300],
      ["NVDAX", "PERP", 170, 165, 9e6, "stock"], ["XAU", "PERP", 4000, 4100, 8e6, "commodity"],
      ...Array.from({ length: 60 }, (_, index) => [`C${index}`, "PERP", 1, 1, 60 - index]),
    ].map(([id, market, price, open24h, amount24h, kind = "crypto"]) => ({
      id, symbol: `${id}_USDT${market === "PERP" ? "_PERP" : ""}`, market, class: kind, price, open24h, amount24h,
      // The spot market is on the page, and the perpetual of the same coin adds to the turnover.
      turnover24h: id === "BTC" ? amount24h + 1e9 : amount24h,
      ...(open24h === null ? { recent: [], weekEndMs: null, week: [] } : {
        recent: [[START / MINUTE - 240, price / 1.02], [START / MINUTE - 60, price * 1.01]],
        weekEndMs: START - 180 * MINUTE, week: Array.from({ length: 43 }, (_, place) => price * (0.8 + place / 215)),
      }),
    })),
  } }));
  // Without the prices of Binance the page shows Pionex.
  await page.route("**/data/coin-plans/binance.json", route => (binance
    ? route.fulfill({ json: binance }) : route.fulfill({ status: 404, body: "" })));
  relay.streams = [];
  await page.routeWebSocket("wss://data-stream.binance.vision/**", socket => {
    const stream = { socket, names: new Set() };
    relay.streams.push(stream);
    socket.onMessage(text => {
      const { method, params } = JSON.parse(text);
      for (const name of params) stream.names[method === "SUBSCRIBE" ? "add" : "delete"](name);
    });
  });
  await page.routeWebSocket(RELAY, socket => {
    relay.sockets.push(socket);
    if (refuse) { socket.close(); return; }
    socket.onMessage(text => {
      const { op, symbol } = JSON.parse(text);
      if (op === "SUBSCRIBE") relay.followed.add(symbol);
      if (op === "UNSUBSCRIBE") relay.followed.delete(symbol);
    });
  });
  relay.trade = (symbol, price, timestamp) => relay.sockets.at(-1).send(Buffer.from(JSON.stringify({
    topic: "TRADE", symbol, data: [{ symbol, tradeId: "1", price, size: "1", side: "BUY", timestamp }], timestamp,
  })));
  await page.goto(address);
  const panel = page.locator("#live-market");
  if (address === "./#market") await panel.scrollIntoViewIfNeeded();
  return { panel, relay, row: name => panel.locator("tbody tr").filter({ has: page.locator(`xpath=.//th//text()[.="${name}"]/..`) }) };
}

const cells = row => row.locator("td").allTextContents();

test("shows live Pionex prices for the pairs on the screen and marks them old when the stream ends", async ({ page }) => {
  const { panel, relay, row } = await openPanel(page);
  await expect(panel.locator("tbody tr")).toHaveCount(50);
  await expect(panel.locator("h2")).toHaveText("行情 · 50 / 64 個幣種");
  const list = panel.getByRole("region", { name: "行情清單，可以往下滑看 50 個幣種" });
  await expect(panel.locator("tbody th").first()).toContainText("BTC");
  await expect(row("BTC")).toHaveClass("is-hourly");
  expect(await cells(row("BTC"))).toEqual(["01", "45,000.00", "−0.99%", "+2.00%", "0.00%", "+24.28%", ""]);
  await expect(row("BTC").locator(".change.fall")).toHaveText(["−0.99%"]);
  await expect(row("BTC").locator(".change.rise")).toHaveText(["+2.00%", "+24.28%"]);
  await expect(row("BTC").locator(".week-line.rise .line")).toHaveAttribute("d", /^M1\.0 30\.0(L[\d. ]+){43}$/);
  await expect(row("币安人生").locator(".change.fall").last()).toHaveText("−1.83%");
  await expect(row("PEPE")).toContainText("0.0000071234");
  await expect(row("PEPE").locator("small", { hasText: "合約" })).toBeVisible();
  await expect(row("BTC").locator("small", { hasText: "派網" })).toBeVisible();
  expect((await cells(row("NEW"))).slice(2, 6)).toEqual(["—", "—", "—", "—"]);
  await expect(panel.locator(".live-market-count")).toHaveText(
    "價格是 Binance 現貨，和 TradingView 的 BINANCE 相同。標「派網」的是派網現貨，標「合約」的是派網永續合約。粗體是即時價格，細字每小時更新。名次依派網的 24 小時成交額。另有 43 個在 Pionex 沒有報價，沒有列出。");
  await expect(panel.locator(".live-market-time")).toHaveText("每小時價格是 12/22 16:59 的資料（台北）。");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);

  await row("BTC").scrollIntoViewIfNeeded();
  await expect(async () => {
    await page.clock.runFor(1_000);
    expect(relay.followed.has("BTC_USDT")).toBe(true);
  }).toPass();
  await expect(panel.getByRole("status")).toHaveText("即時");
  relay.trade("BTC_USDT", "45531.24", START + 5_000);
  await expect(async () => {
    await page.clock.runFor(1_000);
    await expect(row("BTC")).toContainText("45,531.24", { timeout: 200 });
  }).toPass();
  await expect(row("BTC").locator("td").nth(4)).toHaveText("+1.18%");
  // The ticker follows the same trade.
  await expect(page.locator("#ticker li").first()).toHaveText("BTC+1.18%");
  // Only the rows inside the list are followed, not all 50.
  expect(relay.followed.size).toBeLessThanOrEqual(15);
  await list.focus();
  await expect(list).toBeFocused();
  await list.evaluate(element => { element.scrollTop = 1_400; });
  await expect(panel.locator('th[data-sort="id"]')).toBeInViewport();
  await expect(async () => {
    await page.clock.runFor(1_000);
    expect(relay.followed.has("BTC_USDT")).toBe(false);
    expect(relay.followed.has("C22_USDT_PERP")).toBe(true);
  }).toPass();
  await expect(row("BTC")).not.toHaveClass("is-hourly");
  await expect(panel.locator(".live-market-time")).toHaveText("最新成交 12/22 17:00:05，每小時價格是 12/22 16:59 的資料（台北）。");

  await panel.getByRole("button", { name: "顯示全部 64 個" }).click();
  await expect(panel.locator("tbody tr")).toHaveCount(64);
  await panel.getByRole("searchbox").fill("c19");
  await expect(panel.locator("tbody th .coin-name > span:not(.coin-mark)")).toHaveText(["C19合約"]);
  await row("C19").scrollIntoViewIfNeeded();
  await expect(async () => {
    await page.clock.runFor(1_000);
    expect([...relay.followed]).toEqual(["C19_USDT_PERP"]);
  }).toPass();
  await panel.getByRole("searchbox").fill("nothing");
  await expect(panel.locator(".live-market-count")).toHaveText("找不到這個幣種。");
  await panel.getByRole("searchbox").fill("");

  relay.sockets.at(-1).close();
  await expect(panel).toHaveClass(/is-old/);
  await expect(panel.getByRole("status")).not.toHaveText("即時");
  await expect(panel.locator(".live-market-time")).toContainText("即時價格停在 12/22 17:00:05");
  await expect(row("BTC")).toContainText("45,531.24");
});

test("keeps the hourly prices when the relay never answers", async ({ page }) => {
  const { panel, relay, row } = await openPanel(page, { refuse: true });
  await expect(async () => {
    await page.clock.runFor(2_000);
    await expect(panel.getByRole("status")).toHaveText("連不上即時價格", { timeout: 200 });
  }).toPass();
  await expect(panel.locator(".live-market-time")).toHaveText("每小時價格是 12/22 16:59 的資料（台北）。");
  await expect(row("BTC")).toContainText("45,000.00");
  expect(relay.sockets.length).toBeLessThan(4);
});

test("sorts by any column and changes the kind of coins with the tabs", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const { panel, row } = await openPanel(page);
  const names = () => panel.locator("tbody tr").evaluateAll(rows => rows.map(item => item.dataset.symbol.split("_")[0]));
  const header = name => panel.locator(`th[data-sort="${name}"]`);
  await expect(header("rank")).toHaveAttribute("aria-sort", "ascending");
  await expect(row("BTC").locator("img")).toHaveAttribute("src", "./assets/icons/coins/BTC.svg");
  await expect(row("BTC").locator("img")).toHaveJSProperty("complete", true);
  expect(await row("BTC").locator("img").evaluate(image => image.naturalWidth)).toBeGreaterThan(0);

  await header("price").getByRole("button").click();
  await expect(header("price")).toHaveAttribute("aria-sort", "descending");
  await expect(header("rank")).not.toHaveAttribute("aria-sort", /./);
  expect((await names()).slice(0, 2)).toEqual(["BTC", "NEW"]);
  await expect(row("BTC").locator("td").first()).toHaveText("01");
  await header("price").getByRole("button").press("Enter");
  expect((await names())[0]).toBe("PEPE");
  await header("day").getByRole("button").click();
  await panel.getByRole("button", { name: "顯示全部 64 個" }).click();
  // A coin without a known change stays last in both directions.
  expect((await names()).at(-1)).toBe("NEW");
  await header("day").getByRole("button").click();
  expect((await names()).at(-1)).toBe("NEW");

  const tab = name => panel.getByRole("button", { name, exact: true });
  await expect(tab("全部加密貨幣")).toHaveAttribute("aria-pressed", "true");
  await tab("股票與商品").click();
  await expect(tab("股票與商品")).toHaveAttribute("aria-pressed", "true");
  await expect(tab("全部加密貨幣")).toHaveAttribute("aria-pressed", "false");
  expect((await names()).sort()).toEqual(["NVDAX", "XAU"]);
  await expect(panel.locator("h2")).toHaveText("行情 · 2 / 2 個");
  // A search looks at every coin, whatever the tab.
  await panel.getByRole("searchbox").fill("pepe");
  expect(await names()).toEqual(["PEPE"]);
});

test("lists the coins that have a plan and says so when the plans cannot be read", async ({ page }) => {
  const wait = { status: "WAIT", reason: "NO_SETUP", bars: 499 };
  const plan = (direction, stop, target) => ({ status: "PLAN", strategy: "breakout", direction, stop, target, bars: 499 });
  const coin = (id, price, plans) => ({ id, symbol: `${id}_USDT_PERP`, market: "PERP", class: "crypto", price, open24h: price,
    amount24h: 1, plans: { "1H": wait, "4H": wait, "1D": wait, "1W": wait, ...plans } });
  let answer = { json: {
    schema: "qookey-coin-plans-v0.1", authority: false, mode: "RESEARCH_DISPLAY_ONLY", status: "READY",
    generatedAtMs: START, pricesAtMs: START, regime: null, refresh: {}, run: {}, safetyBoundary: { realMoneyOrderAuthorized: false },
    coins: [coin("BTC", 45_000, { "1D": plan("LONG", 44_000, 48_000) }),
      // This plan is over, because the price has passed its stop.
      coin("PEPE", 0.0000071234, { "4H": plan("LONG", 0.0000072, 0.000008) }), 
      // The shape of the chart alone is no plan.
      coin("C0", 1, { "4H": { ...plan("LONG", 0.9, 1.2), strategy: undefined, family: "BREAKOUT" } })],
  } };
  await page.route("**/data/coin-plans/index.json", route => route.fulfill(answer));
  const { panel } = await openPanel(page);
  const button = panel.getByRole("button", { name: "有方案的幣種" });
  await button.click();
  await expect(panel.locator("tbody tr")).toHaveCount(1);
  await expect(panel.locator("tbody tr")).toHaveAttribute("data-symbol", "BTC_USDT");
  await expect(panel.locator("h2")).toHaveText("行情 · 1 / 1 個幣種");

  answer = { status: 503, body: "" };
  await page.reload();
  await button.click();
  await expect(panel.locator(".live-market-count")).toHaveText("目前讀不到交易方案，稍後再試。");
  await expect(panel.locator("tbody tr")).toHaveCount(0);
});

test("the ticker and the movers repeat the day change of the coins with the most turnover", async ({ page }) => {
  await openPanel(page, { address: "./" });
  await expect(page.locator("#ticker li:visible")).toHaveCount(20);
  // The commodity and the stock have more turnover than most coins, but this list is about coins.
  await expect(page.locator("#ticker")).not.toContainText("NVDAX");
  await expect(page.locator("#gainers li")).toHaveText(["今天沒有上漲的幣種。"]);
  await expect(page.locator("#losers li")).toHaveCount(2);
  await expect(page.locator("#losers .change")).toHaveText(["−1.83%", "−1.06%"]);
  // A larger change has a deeper colour behind it.
  const depth = await page.locator("#losers .change").evaluateAll(tags => tags.map(tag => Number(tag.style.getPropertyValue("--depth"))));
  expect(depth[0]).toBeGreaterThanOrEqual(depth[1]);
  await page.goto("./#system");
  await expect(page.locator("#ticker")).toBeVisible();
});

// Two coins with candles. The others of the table have no plan file.
async function servePlans(page) {
  const step = 4 * 60 * MINUTE;
  const candles = Array.from({ length: 90 }, (_, place) => [START - (90 - place) * step, 100, 103 + place / 30, 98, 101]);
  const flat = Array(90).fill(100);
  const wait = { status: "WAIT", reason: "NO_SETUP", bars: 499, barCloseMs: START };
  const facts = { ema20: 3, ema50: 2, ema200: 1, rsi14: 55, volumeRatio: 1, bollingerPosition: .5, macdHistogram: 1, atrFraction: .02, structure: "UP" };
  const periods = { "1H": { status: "PENDING" }, "4H": { ...wait, candles, ema20: flat, ema50: flat, facts }, "1D": wait, "1W": wait };
  const coin = id => ({ id, file: id, symbol: `${id}_USDT_PERP`, market: "PERP", class: "crypto", price: 45_000,
    open24h: 45_000, amount24h: 1, spreadBps: 2, plans: Object.fromEntries(Object.keys(periods).map(name => [name, wait])) });
  await page.route("**/data/coin-plans/*.json", route => route.fulfill({ json: { periods } }));
  await page.route("**/data/coin-plans/index.json", route => route.fulfill({ json: {
    schema: "qookey-coin-plans-v0.1", authority: false, mode: "RESEARCH_DISPLAY_ONLY", status: "READY",
    generatedAtMs: START, pricesAtMs: START - MINUTE, coins: ["BTC", "币安人生"].map(coin),
    safetyBoundary: { realMoneyOrderAuthorized: false },
  } }));
}

test("a click on a coin opens its details over the table, and every way to close them returns there", async ({ page }) => {
  const problems = [];
  page.on("pageerror", error => problems.push(error.message));
  await servePlans(page);
  const { row, relay } = await openPanel(page);
  const dialog = page.getByRole("dialog", { name: "BTC / USDT" });
  await row("BTC").locator("td:visible").first().click();
  await expect(dialog).toBeVisible();
  await expect(page).toHaveURL(/#market\/BTC$/);
  await expect(dialog).toContainText("派網現貨 · 加密貨幣 · 派網成交額第 1 名");
  await expect(dialog.locator(".coin-changes .change")).toHaveText(["−0.99%", "+2.00%", "0.00%", "+24.28%"]);
  await expect(dialog).toContainText("$43.4 億");
  await expect(dialog.getByRole("img", { name: "BTC 4 小時 K 線圖" })).toBeVisible();
  await expect(dialog).toContainText("技術狀態（4 小時）");
  await expect(dialog).toContainText("這張圖和方案的價位是派網永續合約");
  await dialog.getByRole("button", { name: "1 小時" }).click();
  await expect(dialog.getByRole("img")).toHaveCount(0);
  await expect(dialog).toContainText("這個週期還在等待第一次更新。");

  // The open coin is live, and so is the perpetual that its plan belongs to.
  await expect(async () => {
    await page.clock.runFor(1_000);
    expect(relay.followed.has("BTC_USDT")).toBe(true);
    expect(relay.followed.has("BTC_USDT_PERP")).toBe(true);
  }).toPass();
  relay.trade("BTC_USDT", "45900", START + 5_000);
  await expect(async () => {
    await page.clock.runFor(1_000);
    await expect(dialog.locator(".plan-coin strong")).toHaveText("45,900.00", { timeout: 200 });
  }).toPass();
  await expect(dialog).toContainText("即時成交 17:00:05");

  const closed = async () => {
    await expect(page.locator("#coin-dialog")).toBeHidden();
    await expect(page).toHaveURL(/#market$/);
    await expect(page.locator("#live-market")).toBeVisible();
  };
  await page.keyboard.press("Escape");
  await closed();
  await row("BTC").getByRole("link", { name: "BTC" }).press("Enter");
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "關閉" }).click();
  await closed();
  await row("BTC").getByRole("link", { name: "BTC" }).press("Enter");
  await expect(dialog).toBeVisible();
  await page.goBack();
  await closed();
  await row("BTC").getByRole("link", { name: "BTC" }).press("Enter");
  await dialog.getByRole("link", { name: "看交易方案" }).click();
  await expect(page).toHaveURL(/#plans\/BTC$/);
  await expect(page.locator("#coin-dialog")).toBeHidden();
  await expect(page.locator("#plan-detail-heading")).toHaveText("BTC 的方案");
  expect(problems).toEqual([]);
});

test("an address and the movers open the details, also of a coin without a plan", async ({ page }) => {
  await servePlans(page);
  const { row } = await openPanel(page, { address: "./#market/PEPE" });
  const dialog = page.locator("#coin-dialog");
  await expect(dialog).toContainText("PEPE / USDT");
  await expect(dialog).toContainText("0.0000071234");
  await expect(dialog).toContainText("這個幣種目前沒有 K 線和方案。");
  await page.mouse.click(3, 3);
  if (await dialog.isVisible()) await page.keyboard.press("Escape"); // A phone has no backdrop.
  await expect(page).toHaveURL(/#market$/);
  await expect(row("BTC")).toBeVisible();
  await page.goto("./");
  await page.locator("#losers a").first().click();
  await expect(dialog).toContainText("币安人生 / USDT");
  await expect(page).toHaveURL(/#market\//);
  await page.goBack();
  await expect(dialog).toBeHidden();
  await expect(page.locator("#view-overview")).toBeVisible();
  await page.getByRole("button", { name: "看全部行情" }).click();
  await expect(page.locator("#live-market")).toBeVisible();
});

test("a phone lists name, price, change and line without sideways scrolling", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const { panel, row } = await openPanel(page);
  await expect(row("BTC").locator("th")).toContainText("45,000.00");
  await expect(row("BTC").locator("td:visible")).toHaveText(["0.00%", ""]);
  const list = panel.locator(".coin-scroll");
  expect(await list.evaluate(element => [element.scrollWidth <= element.clientWidth, element.clientHeight])).toEqual([true, 520]);
  for (const button of await panel.locator(".tabs button, .live-market-all").all()) {
    expect((await button.boundingBox()).height).toBeGreaterThanOrEqual(44);
  }
});

test("says that the prices are missing when the list cannot be read", async ({ page }) => {
  await page.route("**/data/coin-plans/market.json", route => route.fulfill({ status: 503, body: "" }));
  await page.goto("./");
  await expect(page.locator(".live-market-time")).toHaveText("目前讀不到幣種清單，稍後會再試。");
  for (const list of ["#ticker li", "#gainers li", "#losers li"]) await expect(page.locator(list)).toHaveText("目前讀不到行情。");
});

test("the top of the overview shows the whole market and follows the coins with the most turnover", async ({ page }) => {
  let asked = 0;
  let reply = () => market(START - MINUTE);
  await page.route(MARKET, route => { asked += 1; return route.fulfill(reply()); });
  const { relay } = await openPanel(page, { address: "./" });
  const cell = name => page.locator(".market-cell").filter({ hasText: name });
  await expect(page.locator(".market-cell")).toHaveCount(8);
  // Pionex lists 64 crypto coins here. NEW has no price of a day ago, so it counts in neither.
  await expect(cell("BTC").first()).toHaveText("BTC$45,000.000.00%");
  await expect(cell("漲跌幣種")).toHaveText("漲跌幣種0 漲2 跌　61 平");
  await expect(cell("平均漲跌")).toHaveText("平均漲跌−0.05%成交額 $53.4 億");
  await expect(cell("總市值")).toHaveText("總市值$1.21 兆−1.25%");
  await expect(cell("市占率")).toHaveText("BTC 市占率55.6%ETH 9.4%");
  await expect(cell("恐懼貪婪")).toHaveText("恐懼貪婪指數24極度恐懼");
  await expect(cell("全市場成交額")).toHaveText("全市場成交額$610 億+12.50%");
  await expect(page.locator("#market-note-pionex")).toHaveText(
    "上排是 Pionex 全部 64 個加密貨幣的 1 天漲跌，目前是 12/22 16:59 的價格。價格依序用 Binance 現貨、派網現貨、派網合約。成交額是派網合約加現貨的總和。");
  await expect(page.locator("#market-note-time")).toHaveText("12/22 16:59（台北）。");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);

  await page.evaluate(() => scrollTo({ top: 0, behavior: "instant" }));
  await expect(async () => {
    await page.clock.runFor(1_000);
    expect(relay.followed.size).toBeGreaterThanOrEqual(20);
  }).toPass();
  relay.trade("BTC_USDT", "45900", START + 5_000);
  await expect(async () => {
    await page.clock.runFor(1_000);
    await expect(cell("BTC").first()).toHaveText("BTC$45,900.00+2.00%", { timeout: 200 });
  }).toPass();
  await expect(cell("漲跌幣種")).toHaveText("漲跌幣種1 漲2 跌　60 平");
  await expect(page.locator("#market-note-pionex")).toContainText("成交額前 20 個即時，其他是 12/22 16:59 的價格。");

  // One source is missing: its last figures stay. The other one is renewed.
  const before = asked;
  reply = () => market(START + 2 * MINUTE, { totals: null, mood: { value: 60, label: "Greed", atMs: START } });
  await page.clock.runFor(125_000);
  await expect(cell("恐懼貪婪")).toHaveText("恐懼貪婪指數60貪婪");
  await expect(cell("總市值")).toHaveText("總市值$1.21 兆−1.25%");
  expect(asked - before).toBeLessThanOrEqual(2);
  await expect(page.locator("#market-note-time")).toHaveText("12/22 16:59（台北）。");

  // Nobody sees the figures on another page, so nothing is asked for.
  await page.evaluate(() => { location.hash = "#system"; });
  await expect(page.locator("#market-cells")).toBeHidden();
  const seen = asked;
  await page.clock.runFor(300_000);
  expect(asked).toBe(seen);
});

test("shows dashes and says so when the market figures cannot be read", async ({ page }) => {
  await page.route(MARKET, route => route.fulfill({ ...market(START), json: { schema: "other" } }));
  await page.route("**/data/coin-plans/market.json", route => route.fulfill({ status: 503, body: "" }));
  await page.goto("./");
  await expect(page.locator("#market-note-time")).toHaveText("目前讀不到，稍後會再試。");
  await expect(page.locator("#market-note-pionex")).toHaveText("目前讀不到 Pionex 行情，稍後會再試。");
  await expect(page.locator(".market-cell strong")).toHaveText(Array(8).fill("—"));
});

test("a coin that trades on Binance shows that market, live and named", async ({ page }) => {
  await servePlans(page);
  const binance = {
    schema: "qookey-binance-spot-prices-v0.1", authority: false, mode: "RESEARCH_DISPLAY_ONLY", status: "READY",
    source: "BINANCE_SPOT_PUBLIC", pricesAtMs: START - MINUTE,
    coins: [{
      id: "BTC", symbol: "BTCUSDT", market: "BINANCE_SPOT", class: "crypto", price: 45100, open24h: 44000, amount24h: 1.5e9,
      recent: [[START / MINUTE - 60, 45000]], weekEndMs: START - 180 * MINUTE, week: Array.from({ length: 43 }, () => 41000),
    }],
  };
  const { panel, relay, row } = await openPanel(page, { binance });
  expect((await cells(row("BTC"))).slice(0, 6)).toEqual(["01", "45,100.00", "+0.22%", "—", "+2.50%", "+10.00%"]);
  await expect(row("BTC").locator("small", { hasText: /派網|合約/ })).toHaveCount(0);
  await expect(row("PEPE").locator("small", { hasText: "合約" })).toBeVisible();
  await row("BTC").scrollIntoViewIfNeeded();
  await expect(async () => {
    await page.clock.runFor(1_000);
    expect([...relay.streams.at(-1)?.names ?? []]).toEqual(["btcusdt@miniTicker"]);
    expect(relay.followed.has("币安人生_USDT_PERP")).toBe(true);
  }).toPass();
  expect(relay.followed.has("BTC_USDT")).toBe(false);
  await expect(panel.getByRole("status")).toHaveText("即時");
  // The price of a day ago comes with every message, so the change is the one of Binance.
  relay.streams.at(-1).socket.send(JSON.stringify({ stream: "btcusdt@miniTicker", data: {
    e: "24hrMiniTicker", E: START + 5_000, s: "BTCUSDT", c: "46200.00", o: "44000.00", h: "47000", l: "43000", v: "1", q: "1600000000" } }));
  await expect(async () => {
    await page.clock.runFor(1_000);
    await expect(row("BTC")).toContainText("46,200.00", { timeout: 200 });
  }).toPass();
  await expect(row("BTC").locator("td").nth(4)).toHaveText("+5.00%");
  await row("BTC").locator("td:visible").first().click();
  const dialog = page.getByRole("dialog", { name: "BTC / USDT" });
  await expect(dialog).toContainText("Binance 現貨 · 加密貨幣 · 派網成交額第 1 名");
  await expect(dialog).toContainText("24 小時成交額（Binance 現貨）$16 億");
  await expect(dialog.locator(".plan-coin strong")).toHaveText("46,200.00");
});
