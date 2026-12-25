const { test, expect } = require("@playwright/test");

const HOUR = 3_600_000;
const FALSE_BOUNDARY = { providerReadsPerformed: false, realMoneyOrderAuthorized: false };

function decision(index, decidedAtMs, overrides = {}) {
  return {
    slot: String(index), decidedAtMs, state: "NO_TRADE",
    reasonCodes: ["REGIME_UNAVAILABLE", "NO_ELIGIBLE_STRATEGY"], marketFailure: null,
    regime: null, marketCount: 1, equityUsd: 10_000, openPositionCount: 0,
    githubRunId: String(100 + index), ...overrides,
  };
}

function cashOnly(latestMs = Date.now() - HOUR) {
  return {
    schema: "qookey-paper-account-projection-v0.1", authority: false, mode: "PAPER_ONLY",
    status: "READY", source: { branch: "paper-continuous-v0-1", commit: "a".repeat(40) },
    generatedAtUtc: new Date(latestMs).toISOString(),
    account: {
      state: "ACCOUNT_ACTIVE", initialEquityUsd: 10_000, equityUsd: 10_000, cashUsd: 10_000,
      realizedPnlUsd: 0, unrealizedPnlUsd: 0, openPositionCount: 0,
    },
    performance: {
      hasTraded: false, totalPnlUsd: 0, returnPct: 0, closedTradeCount: 0, winCount: 0,
      winRatePct: null, profitFactor: null, maxDrawdownPct: null, feesUsd: 0,
    },
    positions: [], trades: [],
    equity: [{ atMs: latestMs - 2 * HOUR, equityUsd: 10_000 }, { atMs: latestMs, equityUsd: 10_000 }],
    decisions: {
      total: 2, byState: { NO_TRADE: 2 }, firstDecidedAtMs: latestMs - 2 * HOUR,
      recent: [decision(2, latestMs), decision(1, latestMs - 2 * HOUR)],
    },
    latestMarkets: [{
      symbol: "BTC_USDT_PERP", close: 44_832.7, closedAtMs: latestMs, rsi14: 41.3, ema20: 45_215.5,
      inputStatus: "ANALYZED", opportunityStatus: "NOT_EVALUATED_REGIME_UNAVAILABLE", matches: [],
    }],
    safetyBoundary: FALSE_BOUNDARY,
  };
}

function traded() {
  const view = cashOnly();
  const latestMs = view.equity[1].atMs;
  view.account = {
    ...view.account, equityUsd: 10_064.2, cashUsd: 10_051.1,
    realizedPnlUsd: 53.4, unrealizedPnlUsd: 13.1, openPositionCount: 1,
  };
  view.performance = {
    hasTraded: true, totalPnlUsd: 64.2, returnPct: 0.642, closedTradeCount: 2, winCount: 1,
    winRatePct: 50, profitFactor: 2.41, maxDrawdownPct: 0.9, feesUsd: 6.9,
  };
  view.positions = [{
    id: "a", symbol: "ETH_USDT_PERP", side: "LONG", strategyFamily: "BREAKOUT",
    enteredAtMs: latestMs - 6 * HOUR, quantity: 1.2, entryPrice: 1454.76, markPrice: 1465.7,
    markedAtMs: latestMs, stopPrice: 1430.2, targetPrice: 1510.5, notionalUsd: 1758.84,
    unrealizedPnlUsd: 13.1,
  }];
  view.trades = [["SOL_USDT_PERP", -37.8, "STOP"], ["BTC_USDT_PERP", 91.2, "TARGET"]].map(
    ([symbol, netPnlUsd, exitReason]) => ({
      id: symbol, symbol, side: "LONG", strategyFamily: "TREND_FOLLOWING",
      enteredAtMs: latestMs - 20 * HOUR, exitedAtMs: latestMs - 10 * HOUR, entryPrice: 57.2,
      exitPrice: 56.1, notionalUsd: 1500, feesUsd: 1.5, netPnlUsd, exitReason,
    }));
  view.equity = [10_000, 10_091.2, 10_000.4, 10_064.2].map((equityUsd, index) => ({
    atMs: latestMs - (3 - index) * 2 * HOUR, equityUsd,
  }));
  return view;
}

const serve = (page, body) =>
  page.route("**/data/paper-account.json", route => route.fulfill(body));
const field = (page, view, name) => page.locator(`#view-${view} [data-account="${name}"]`);
const opening = (page, name) => page.locator(`.opening [data-account="${name}"]`);

test("published account loads from the ledger or says that it could not be checked", async ({ page, request, baseURL }) => {
  const view = await (await request.get(new URL("data/paper-account.json", baseURL).href)).json();
  await page.goto("./");
  if (view.status === "READY") {
    await expect(field(page, "overview", "equity")).toContainText("US$");
    await expect(field(page, "overview", "headline")).toContainText("持倉");
  } else {
    await expect(field(page, "overview", "equity")).toHaveText("—");
    await expect(field(page, "overview", "headline")).toContainText("帳本");
  }
});

test("an account without trades shows its cash and no performance claims", async ({ page }) => {
  await serve(page, { json: cashOnly() });
  await page.goto("./#performance");
  const lead = page.locator('[data-opening="account"]');
  await expect(lead.getByRole("heading")).toHaveText("US$10,000.00，一筆都還沒下。");
  await expect(lead.locator(".opening-list dd")).toHaveText(["US$10,000.00", "US$0.00 · 0.00%", "尚無交易", "尚無交易"]);
  await expect(page.locator(".figure-row dd")).toHaveText(["US$10,000.00", "US$0.00", "US$0.00", "US$0.00", "尚無交易"]);
  await expect(field(page, "performance", "latest-tag")).toContainText("· 不交易");
  await expect(field(page, "performance", "latest")).toContainText("還沒有通過驗證的策略");
  // A decision without a trade is a hollow dot.
  await expect(page.locator("#view-performance .line-chart-mark.hollow")).toHaveCount(2);
  await expect(page.locator("#view-performance .account-curve-note")).toContainText("還沒有任何模擬交易");
  await expect(page.locator("#view-performance .line-chart-readout")).toContainText("與起始資金相差 US$0.00");

  // The figures of the account stand on its first page only.
  await page.goto("./#positions");
  await expect(lead).toBeHidden();
  await expect(page.locator("#view-positions .empty-block")).toContainText("目前沒有持倉。策略通過驗證");
  await expect(page.locator("#view-positions table")).toBeHidden();
  await page.goto("./#trades");
  await expect(page.locator("#view-trades .empty-block").first()).toContainText("還沒有任何模擬交易。");
  const rows = page.locator("#account-decision-table tr");
  await expect(rows).toHaveCount(2);
  await expect(page.locator("#account-decision-more")).toBeHidden();
  await expect(rows.first()).toContainText("還沒有通過驗證的策略");
  await expect(rows.first()).toContainText("未取得");
  await expect(rows.first().getByRole("link")).toHaveAttribute("href", /\/actions\/runs\/102$/);
  await expect(page.locator("#account-market")).toContainText("沒有大盤狀態，未評估");
});

test("the decisions start with the newest twelve, and one button shows the others", async ({ page }) => {
  const view = cashOnly();
  const [newest] = view.decisions.recent;
  view.decisions.recent = Array.from({ length: 30 }, (_, index) => ({
    ...newest, decidedAtMs: newest.decidedAtMs - index * 2 * HOUR,
  }));
  await serve(page, { json: view });
  await page.goto("./#trades");
  const shown = page.locator("#account-decision-table tr:visible");
  await expect(shown).toHaveCount(12);
  const more = page.locator("#account-decision-more");
  await more.click();
  await expect(shown).toHaveCount(30);
  await expect(more).toHaveText("收起");
  await more.click();
  await expect(shown).toHaveCount(12);
});

test("trades, positions and the equity curve come from the ledger", async ({ page }) => {
  await serve(page, { json: traded() });
  await page.goto("./#performance");
  await expect(opening(page, "title")).toHaveText("US$10,064.20，");
  await expect(opening(page, "subtitle")).toHaveText("持倉 1 筆，已結束 2 筆。");
  await expect(opening(page, "pnl")).toHaveText("+US$64.20 · +0.64%");
  await expect(opening(page, "win-rate")).toHaveText("50.00% · 2 筆中 1 筆");
  const plot = page.locator("#view-performance .line-chart-plot");
  await expect(plot).toHaveAttribute("aria-label", /4 次決策/);
  const readout = page.locator("#view-performance .line-chart-readout");
  await expect(readout).toContainText("US$10,064.20");
  await plot.focus();
  await page.keyboard.press("ArrowLeft");
  await expect(readout).toContainText("US$10,000.40");
  await plot.hover({ position: { x: 1, y: 40 } });
  await expect(readout).toContainText("US$10,000.00");

  await page.goto("./#trades");
  await expect(page.locator("#account-trade-table tr").first()).toContainText("−US$37.80");
  await expect(page.locator("#account-trade-table tr").first()).toContainText("停損");
  await page.goto("./#positions");
  await expect(page.locator("#view-positions .empty-block")).toHaveCount(0);
  await expect(page.locator("#account-position-table")).toContainText("ETH");
  await expect(page.locator("#account-position-table")).toContainText("+US$13.10");
});

test("daily and decision prices are drawn from the ledger with their source", async ({ page }) => {
  const view = cashOnly();
  const day = (name, btcClose, btcDominancePct) =>
    ({ day: name, btcClose, ethClose: 1_500, altMarketCapUsd: 5.4e11, btcDominancePct });
  view.marketContext = {
    attribution: "Example source, CC BY-NC 4.0",
    days: [day("2026-12-19", 50_000, 57), day("2026-12-20", 47_000, 56), day("2026-12-21", 45_000, 55.6)],
  };
  view.marketHistory = [
    { symbol: "BTC_USDT_PERP", points: [
      { atMs: view.equity[0].atMs, close: 45_100, ema20: 45_300 },
      { atMs: view.equity[1].atMs, close: 44_832.7, ema20: 45_215.5 }] },
    { symbol: "NEW_USDT_PERP", points: [{ atMs: view.equity[1].atMs, close: 1.2, ema20: 1.1 }] },
  ];
  view.latestMarkets = [view.latestMarkets[0], { ...view.latestMarkets[0], symbol: "NEW_USDT_PERP" }];
  await serve(page, { json: view });
  await page.goto("./");
  const charts = page.locator("#home-market-charts > section");
  await expect(charts).toHaveCount(4);
  await expect(charts.nth(0)).toContainText("US$45,000");
  await expect(charts.nth(0)).toContainText("比 12/19 −10.00%");
  await expect(charts.nth(3)).toContainText("−1.4 個百分點");
  await expect(page.locator("#home-market-source")).toContainText("Example source, CC BY-NC 4.0");
  const more = page.locator("[aria-controls=home-market-body]");
  if (await more.isVisible()) await more.click();
  await charts.nth(0).locator(".line-chart-plot").focus();
  await page.keyboard.press("ArrowLeft");
  await expect(charts.nth(0)).toContainText("US$47,000");

  await page.goto("./#trades");
  const market = page.locator("#account-market");
  await expect(market.locator("h3")).toHaveText("BTC");
  await expect(market.locator(".line-chart-readout")).toContainText("20 期均線 45,216");
  await page.locator("#account-markets button", { hasText: "NEW" }).click();
  await expect(market.locator("h3")).toHaveText("NEW");
  await expect(market).toContainText("累積兩個不同時段的決策後");
});

test("the overview shows each decision of the last day and the daily market state", async ({ page }) => {
  const judgedAt = Date.parse("2026-12-22T07:56:00Z");
  const view = cashOnly(judgedAt + 6 * HOUR);
  const [latest, earlier] = view.decisions.recent;
  Object.assign(earlier, { decidedAtMs: judgedAt, regime: "MIXED", reasonCodes: ["NO_ELIGIBLE_STRATEGY"] });
  Object.assign(latest, { regime: null, reasonCodes: ["REGIME_UNAVAILABLE", "NO_ELIGIBLE_STRATEGY"] });
  await page.clock.setFixedTime(judgedAt + 7 * HOUR);
  await serve(page, { json: view });
  await page.goto("./");
  await expect(field(page, "overview", "headline")).toHaveText("0.00%，沒有持倉。");
  await expect(opening(page, "day-summary")).toHaveText("2 次，都不交易");
  await expect(opening(page, "regime-day")).toHaveText("方向不一 · 12/22");
  const day = page.getByRole("img", { name: "近 24 小時 2 次決策：15:56 不交易、21:56 不交易" });
  await expect(day.locator(".day-dot.idle")).toHaveCount(2);
  await expect(day.locator("span")).toHaveText(["21:56", "15:56"]);
  // A decision that is ahead of the clock of the reader stays on the line.
  await page.clock.setFixedTime(judgedAt + 5 * HOUR);
  await page.reload();
  await expect(day.locator(".day-dot").first()).toHaveAttribute("style", /^left: 100%;/);
  // The time of a decision stays on one line at the end of the day too.
  expect(await day.locator("span").first().evaluate(label => label.scrollHeight)).toBeLessThan(25);
  await page.clock.setFixedTime(judgedAt + 7 * HOUR);
  await expect(page.locator("#home-market-regime")).toHaveText("方向不一（12/22 判斷）");
  await page.goto("./#trades");
  const row = page.locator("#account-decision-table tr").first();
  await expect(row).toContainText("大盤狀態一天判斷一次，已在 15:56 判斷過；還沒有通過驗證的策略");
  await expect(row).toContainText("沿用當天判斷：方向不一");

  await serve(page, { json: traded() });
  await page.goto("./");
  await page.reload();
  await expect(field(page, "overview", "headline")).toHaveText("+0.64%，持倉 1 筆。");
});

test("a late account asks the reader to expect a delay", async ({ page }) => {
  await serve(page, { json: cashOnly(Date.now() - 6 * HOUR) });
  await page.goto("./");
  await expect(field(page, "overview", "headline")).toContainText("超過 5 小時沒有新紀錄，排程可能延遲。");
  await page.goto("./#performance");
  await expect(field(page, "performance", "badge")).toHaveText("比排定時間晚");
});

for (const [name, change] of [
  ["unverified evidence", view => { view.status = "UNVERIFIED"; }],
  ["an authority claim", view => { view.authority = true; }],
  ["a real-money boundary", view => { view.safetyBoundary = { ...FALSE_BOUNDARY, realMoneyOrderAuthorized: true }; }],
  ["positions that do not match the account", view => { view.account.openPositionCount = 1; }],
]) {
  test(`the account view hides its numbers on ${name}`, async ({ page }) => {
    const view = cashOnly();
    change(view);
    await serve(page, { json: view });
    await page.goto("./");
    await expect(field(page, "overview", "headline")).toHaveText("模擬帳戶的帳本沒有通過核對，暫不顯示數字。");
    await expect(field(page, "overview", "equity")).toHaveText("—");
    await expect(opening(page, "day-summary")).toHaveText("無法核對");
    await expect(page.locator(".day-dot")).toHaveCount(0);
    await expect(page.locator("#view-positions .empty-block")).toContainText("沒有通過核對");
  });
}

test("the account stays visible when the research snapshot fails", async ({ page }) => {
  await serve(page, { json: cashOnly() });
  await page.route("**/data/dashboard.json", route => route.fulfill({ status: 503, body: "" }));
  await page.goto("./");
  await expect(field(page, "overview", "equity")).toHaveText("US$10,000.00");
});

test("another tab of the account keeps the tabs in place", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await serve(page, { json: cashOnly() });
  await page.goto("./#performance");
  const tab = page.locator('.sub-nav-item[data-view="trades"]');
  await page.evaluate(() => window.scrollTo({ top: 150, behavior: "instant" }));
  const before = await tab.boundingBox();
  await tab.click();
  await expect(page.locator("#view-trades")).toBeVisible();
  expect(await tab.boundingBox()).toEqual(before);
  await page.locator("#menu-button").click();
  await page.locator(".nav-item", { hasText: "交易方案" }).click();
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
});

test("a phone opens the last tab of the account in full, without showing the overview first", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await serve(page, { json: cashOnly() });
  let release;
  const held = new Promise(resolve => { release = resolve; });
  await page.route("**/assets/js/app.js*", async route => { await held; await route.continue(); });
  const opened = page.goto("./#traders");
  await expect(page.locator("#today")).toBeAttached();
  await expect(page.locator("#today")).toBeHidden();
  release();
  await opened;
  await expect(page.locator("#view-traders")).toBeVisible();
  const bar = await page.locator('.sub-nav[data-group="account"]').boundingBox();
  const tab = await page.locator('.sub-nav-item[data-view="traders"]').boundingBox();
  expect(tab.x + tab.width).toBeLessThanOrEqual(bar.x + bar.width + 1);
});

test("account views fit a 390px phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await serve(page, { json: traded() });
  for (const view of ["", "#positions", "#trades", "#performance"]) {
    await page.goto(`./${view}`);
    await expect(view ? field(page, view.slice(1), "badge").first() : field(page, "overview", "headline"))
      .toContainText("持倉 1 筆");
    expect(await page.evaluate(() =>
      document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  }
});
