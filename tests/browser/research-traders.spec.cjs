const { test, expect } = require("@playwright/test");

const DAY = 86_400_000;
const START = Date.parse("2026-12-23T00:00:00Z");
// Made-up numbers that only exercise the page.
const trader = (id, name, horizon, hours, equityUsd, closedCount) => ({
  id, name, horizon, candidateId: id, maximumHoldingHours: hours, equityUsd,
  returnPct: (equityUsd / 10_000 - 1) * 100, maxDrawdownPct: 1.25, closedCount,
  winCount: Math.floor(closedCount / 2), averageR: 0.1, feesUsd: 12.5, fundingUsd: -1.5,
  open: [{ coin: "BTC", enteredAtMs: START + DAY, entryPrice: 100_000, notionalUsd: 250,
    feesUsd: 0.2, fundingUsd: 0, netPnlUsd: 3.4, r: 0.4, markPrice: 101_000 }],
  closed: closedCount ? [{ coin: "ETH", enteredAtMs: START + DAY, exitedAtMs: START + 2 * DAY,
    entryPrice: 3_000, exitPrice: 2_950, exitReason: "stop", notionalUsd: 250, feesUsd: 0.3,
    fundingUsd: 0, netPnlUsd: -5.1, r: -1 }] : [],
  days: [{ atMs: START + DAY, equityUsd: 10_020 }, { atMs: START + 2 * DAY, equityUsd }],
});
const SAMPLE = {
  schema: "qookey-research-traders-view-v0.1", authority: false, mode: "RESEARCH_PAPER_ONLY",
  status: "READY", source: "PIONEX_PUBLIC", generatedAtMs: START + 3 * DAY, startMs: START,
  endMs: START + 180 * DAY, dataThroughMs: START + 3 * DAY, coins: ["BTC", "ETH"], failedCoins: [],
  lateCoins: ["ETH"], initialEquityUsd: 10_000, costsBpsPerSide: { fee: 5, slippage: 2 },
  minimumClosedTrades: 30, buyAndHoldPct: -0.8,
  overview: { openPositions: 3, tradersWithPosition: 3, exposurePct: 2.5, mostHeldCoin: "BTC", mostHeldBy: 3 },
  traders: [trader("a", "突破 15 分鐘", "SHORT", 24, 9_900, 40),
    trader("b", "趨勢拉回 1 小時", "SWING", 120, 10_050, 4),
    trader("c", "突破 4 小時", "LONG", 480, 10_010, 0)],
  safetyBoundary: { strategyValidated: false, paperAccountInput: false },
};

async function open(page, data) {
  await page.route("**/data/research-traders.json", route => route.fulfill({ json: data }));
  await page.goto("./#traders");
  return page.locator("#view-traders");
}

test("compares unvalidated strategies by horizon without ranking them", async ({ page }, testInfo) => {
  const view = await open(page, SAMPLE);
  await expect(view.getByText("未通過驗證，只供研究")).toBeVisible();
  await expect(view.locator("#trader-status")).toContainText("3 個策略中有 2 個平倉未滿 30 筆，還不能比較好壞。");
  const rows = view.locator("#trader-table tr");
  await expect(rows).toHaveCount(3);
  await expect(rows.nth(0)).toContainText("50.00%");
  await expect(rows.nth(1)).toContainText("未滿 30 筆");
  await expect(view.locator("#trader-benchmark")).toContainText("−0.80%");
  await expect(view.locator("#trader-source")).toContainText("行情較舊的幣：ETH");
  await expect(view.locator("#trader-name")).toHaveText("突破 15 分鐘");
  await expect(view.locator("#trader-closed-table")).toContainText("停損");
  await testInfo.attach("traders", { body: await view.screenshot(), contentType: "image/png" });

  await view.locator("#trader-table button", { hasText: "突破 4 小時" }).click();
  await expect(view.locator("#trader-name")).toHaveText("突破 4 小時");
  await expect(view.locator("#trader-summary")).toContainText("長線，一筆最多持有 20 天");
  await expect(view.locator(".trader-detail .empty-block")).toContainText(["還沒有平倉的交易。"]);
  await view.locator("#trader-horizons button", { hasText: "中線" }).click();
  await expect(rows).toHaveCount(1);
  await expect(view.locator("#trader-name")).toHaveText("趨勢拉回 1 小時");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("says when the simulation has not started and hides unsafe data", async ({ page }) => {
  const view = await open(page, { ...SAMPLE, status: "WAITING", dataThroughMs: START - DAY,
    traders: SAMPLE.traders.map(row => ({ ...row, equityUsd: 10_000, open: [], closed: [], closedCount: 0, days: [] })) });
  await expect(view.locator("#trader-status")).toContainText("開始模擬");
  await expect(view.locator("#trader-chart")).toBeHidden();
  await page.unroute("**/data/research-traders.json");
  await page.route("**/data/research-traders.json", route => route.fulfill({
    json: { ...SAMPLE, safetyBoundary: { strategyValidated: true } } }));
  await page.locator("#refresh-button").click();
  await expect(view.locator("#trader-status")).toHaveText("目前讀不到可以核對的研究區結果。");
  await expect(view.locator("#trader-result")).toBeHidden();
});
