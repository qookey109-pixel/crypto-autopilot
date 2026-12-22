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

test("published account loads from the ledger or says that it could not be checked", async ({ page, request, baseURL }) => {
  const view = await (await request.get(new URL("data/paper-account.json", baseURL).href)).json();
  await page.goto("./");
  if (view.status === "READY") {
    await expect(field(page, "overview", "decision-count")).toHaveText(`${view.decisions.total.toLocaleString("zh-TW")} 次`);
    await expect(field(page, "overview", "latest")).toContainText("最近一次決策");
  } else {
    await expect(field(page, "overview", "badge")).toHaveText("無法核對");
  }
});

test("an account without trades shows its cash and no performance claims", async ({ page }) => {
  await serve(page, { json: cashOnly() });
  await page.goto("./#performance");
  await expect(field(page, "performance", "equity")).toHaveText("US$10,000.00");
  await expect(field(page, "performance", "pnl")).toHaveText("US$0.00");
  for (const name of ["win-rate", "drawdown", "profit-factor"]) {
    await expect(field(page, "performance", name)).toHaveText("尚無交易");
  }
  await expect(page.locator("#account-chart")).toBeHidden();
  await expect(page.locator("#account-curve-empty")).toContainText("還沒有任何模擬交易");

  await page.goto("./#positions");
  await expect(page.locator("#account-position-table")).toContainText("目前沒有持倉");
  await page.goto("./#trades");
  await expect(page.locator("#account-trade-table")).toContainText("還沒有任何模擬交易");
  const rows = page.locator("#account-decision-table tr");
  await expect(rows).toHaveCount(2);
  await expect(rows.first()).toContainText("還沒有通過驗證的策略");
  await expect(rows.first()).toContainText("未取得");
  await expect(rows.first().getByRole("link")).toHaveAttribute("href", /\/actions\/runs\/102$/);
  await expect(page.locator("#account-market-table")).toContainText("沒有大盤狀態，未評估");
});

test("trades, positions and the equity curve come from the ledger", async ({ page }) => {
  await serve(page, { json: traded() });
  await page.goto("./#performance");
  await expect(field(page, "performance", "pnl")).toHaveText("+US$64.20");
  await expect(field(page, "performance", "win-rate")).toHaveText("50.00%");
  const plot = page.locator(".account-chart-plot");
  await expect(plot).toHaveAttribute("aria-label", /4 次決策/);
  const readout = page.locator(".account-chart-readout");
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
  await expect(page.locator("#account-position-table")).toContainText("ETH");
  await expect(page.locator("#account-position-table")).toContainText("+US$13.10");
});

test("a late account asks the reader to expect a delay", async ({ page }) => {
  await serve(page, { json: cashOnly(Date.now() - 6 * HOUR) });
  await page.goto("./");
  await expect(field(page, "overview", "badge")).toHaveText("比排定時間晚");
  await expect(field(page, "overview", "latest")).toContainText("超過 5 小時沒有新紀錄");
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
    await expect(field(page, "overview", "badge")).toHaveText("無法核對");
    await expect(field(page, "overview", "equity")).toHaveText("—");
    await expect(page.locator("#account-position-table")).toContainText("沒有通過核對");
  });
}

test("the account stays visible when the research snapshot fails", async ({ page }) => {
  await serve(page, { json: cashOnly() });
  await page.route("**/data/dashboard.json", route => route.fulfill({ status: 503, body: "" }));
  await page.goto("./");
  await expect(field(page, "overview", "equity")).toHaveText("US$10,000.00");
});

test("account views fit a 390px phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await serve(page, { json: traded() });
  for (const view of ["", "#positions", "#trades", "#performance"]) {
    await page.goto(`./${view}`);
    await expect(field(page, view.slice(1) || "overview", "badge").first()).toHaveText("持倉 1 筆");
    expect(await page.evaluate(() =>
      document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  }
});
