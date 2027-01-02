const { test, expect } = require("@playwright/test");

const HOUR = 3_600_000;
const START = Date.parse("2026-12-23T00:00:00Z");
const ENTERED = START + 48 * HOUR;
// Made-up numbers that only exercise the page.
const SEVEN = {
  schema: "qookey-research-seven-view-v0.1", authority: false, mode: "RESEARCH_PAPER_ONLY", status: "READY",
  source: "PIONEX_PUBLIC", generatedAtMs: START + 72 * HOUR, startMs: START, endMs: START + 4320 * HOUR,
  dataThroughMs: START + 72 * HOUR, coins: ["BTC"], failedCoins: [], lateCoins: [], initialEquityUsd: 10_000,
  costsBpsPerSide: { fee: 5, slippage: 5 }, minimumClosedTrades: 30, buyAndHoldPct: 1,
  overview: { openPositions: 0, tradersWithPosition: 0, exposurePct: 0, mostHeldCoin: null, mostHeldBy: 0 },
  accountLimits: { risk_per_plan: 0.005, money_per_plan: 0.2, daily_loss: 0.02 }, failedAnalysts: [], preparing: [],
  traders: [["cryptocred", "CryptoCred", 10_100], ["aoa-borrowed", "AOA", 9_900]].map(([id, inspiredBy, equityUsd]) => ({
    id, name: `${id} 的做法`, inspiredBy, horizon: "SHORT", candidateId: id, maximumHoldingHours: 24, equityUsd,
    returnPct: (equityUsd / 10_000 - 1) * 100, maxDrawdownPct: 1, closedCount: 1, winCount: 1, averageR: 1, feesUsd: 1,
    fundingUsd: 0, ordersPlaced: 1, ordersUnfilled: 0, waiting: [], knowledge: { uses: [], changed: [], private: [] },
    open: [], days: [{ atMs: START + 24 * HOUR, equityUsd }],
    closed: [{ coin: "BTC", side: "LONG", enteredAtMs: ENTERED, exitedAtMs: ENTERED + 2 * HOUR, entryPrice: 110,
      exitPrice: 112, exitReason: "target", notionalUsd: 250, feesUsd: 0.3, fundingUsd: 0, netPnlUsd: 5, r: 1 }] })),
  safetyBoundary: { strategyValidated: false, paperAccountInput: false },
};
// Up 3, down 2, ten times over: the price gains 10 and travels 50, so the efficiency is 0.2.
const CLOSES = Array.from({ length: 21 }, (_, i) => 100 + Math.ceil(i / 2) * 3 - Math.floor(i / 2) * 2);

async function open(page, knowledge) {
  await page.route("**/data/research-seven.json", route => route.fulfill({ json: SEVEN }));
  const plan = { status: "WAIT", reason: "NO_SETUP" };
  await page.route("**/data/coin-plans/index.json", route => route.fulfill({ json: {
    schema: "qookey-coin-plans-v0.1", authority: false, mode: "RESEARCH_DISPLAY_ONLY", status: "READY", source: "PIONEX_PUBLIC",
    generatedAtMs: START, pricesAtMs: START, regime: null, safetyBoundary: { strategyValidated: false },
    coins: [{ id: "BTC", symbol: "BTC_USDT_PERP", market: "PERP", class: "crypto", file: "btc", price: 110, open24h: 100,
      charts: ["1H"], plans: { "1H": plan, "4H": plan, "1D": plan, "1W": plan } }] } }));
  // The bars after the entry jump. They must not reach the sentence about the time before it.
  const closes = [...CLOSES, 200, 50, 300];
  await page.route("**/data/coin-plans/bars/btc-1H.json", route => route.fulfill({ json: {
    schema: "qookey-coin-bars-v0.1", authority: false, source: "PIONEX_PUBLIC", id: "BTC", period: "1H", complete: true,
    startMs: ENTERED - CLOSES.length * HOUR, stepMs: HOUR, bars: closes.map(close => [close, close + 1, close - 1, close, 10]) } }));
  if (knowledge) await page.route("**/data/analyst-knowledge.json", knowledge);
  await page.goto("./#traders");
  await expect(page.locator("#trader-name")).toContainText("CryptoCred");
}

test("shows three notes of the chosen analyst, one of them a counterexample", async ({ page }, testInfo) => {
  await open(page);
  const block = page.locator("#analyst-knowledge");
  const cards = block.locator("#knowledge-list > li");
  await expect(block.locator("#knowledge-analysts button")).toHaveCount(7);
  await expect(block.locator("#knowledge-analysts [aria-pressed=true]")).toHaveText("CryptoCred");
  await block.locator("#knowledge-uses button", { hasText: "進場" }).click();
  await expect(cards).toHaveCount(3);
  await expect(block.locator("li.counter")).toHaveCount(1);
  await expect(block.locator("li.counter")).toContainText("測過，不合格");
  await expect(cards.first()).toContainText("什麼時候不能用");
  await expect(cards.first().locator("h3 a")).toHaveAttribute("href", /^https:\/\/github\.com\/.+\/knowledge\//);
  await testInfo.attach("knowledge", { body: await block.screenshot(), contentType: "image/png" });
  await block.locator("#knowledge-more").click();
  expect(await cards.count()).toBeGreaterThan(3);
  // The block follows the analyst that the reader opens, and also shows one that has not started.
  await page.locator("#trader-table button", { hasText: "AOA" }).click();
  await expect(block.locator("#knowledge-analysts [aria-pressed=true]")).toHaveText("AOA");
  await expect(cards).toHaveCount(3);
  await block.locator("#knowledge-analysts button", { hasText: "GCR" }).click();
  await block.locator("#knowledge-uses button", { hasText: "風險控制" }).click();
  await expect(block.locator("#knowledge-list")).toContainText("沒有可用的免費資料，只當背景");
  await expect(page.locator("#trader-name")).toContainText("AOA");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("measures the prices before a trade with closed bars only and names what is missing", async ({ page }, testInfo) => {
  await open(page);
  const market = page.locator("#trader-trade-market");
  await expect(market.locator("li").nth(0)).toContainText("淨變動 +10.00%，來回加起來走了 50.00%，方向效率 0.2。");
  await expect(market.locator("li").nth(1)).toContainText("4 小時　已收盤的 K 線不夠，算不出來。");
  await expect(market).toContainText("不是這筆交易的進場理由");
  await expect(market.locator("a")).toHaveCount(2);
  await testInfo.attach("market", { body: await page.locator("#trader-trade").screenshot(), contentType: "image/png" });
});

test("leaves trades, equity and ranks alone when the knowledge cannot be used", async ({ page }) => {
  const read = () => page.evaluate(() => ["trader-table", "trader-summary", "trader-trade-story", "trader-closed-table"]
    .map(id => document.getElementById(id).textContent));
  await open(page);
  await expect(page.locator("#analyst-knowledge")).toBeVisible();
  const before = await read();
  for (const answer of [
    route => route.fulfill({ status: 404, body: "" }),
    route => route.fulfill({ json: { schema: "qookey-analyst-knowledge-v0.1", authority: false, mode: "REFERENCE_ONLY", affectsDecision: true, analysts: [], items: {} } }),
  ]) {
    await page.unrouteAll();
    await page.goto("about:blank");
    await open(page, answer);
    await expect(page.locator("#trader-trade-story")).toContainText("出場");
    await expect(page.locator("#analyst-knowledge")).toBeHidden();
    await expect(page.locator("#trader-trade-market")).toBeHidden();
    expect(await read()).toEqual(before);
  }
});
