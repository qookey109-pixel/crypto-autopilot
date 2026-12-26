const { test, expect } = require("@playwright/test");

const DAY = 86_400_000;
const START = Date.parse("2026-12-28T00:00:00Z");
// Made-up numbers that only exercise the page.
const account = (direction, name, leverage, returnPct, liquidatedPct) => ({
  id: `${direction}-${leverage}x`, name: `${name} ${leverage} 倍`, direction, leverage, returnPct,
  equityUsd: 10_000 + returnPct * 100, maxDrawdownPct: 41.5, closedCount: 8, winCount: 3,
  liquidatedCount: 3, liquidatedPct, medianPositionPct: -12.4, bestPositionPct: 187.2,
  feesUsd: 90, fundingUsd: 12,
  open: [{ coin: "BTC", side: "SHORT", enteredAtMs: START + 8 * DAY, entryPrice: 100_000, markPrice: 99_000,
    marginUsd: 1_400, notionalUsd: 14_000, feesUsd: 7, fundingUsd: 0, netPnlUsd: 120, returnPct: 8.6 }],
  closed: [{ coin: "DOGE", side: "LONG", enteredAtMs: START, exitedAtMs: START + 2 * DAY, entryPrice: 0.1,
    exitPrice: 0.09, exitReason: "liquidation", marginUsd: 1_428.57, notionalUsd: 14_285.7, feesUsd: 7,
    fundingUsd: 0, netPnlUsd: -1_428.57, returnPct: -100 }],
  days: [1, 2, 3].map(day => ({ atMs: START + day * DAY, equityUsd: 10_000 + returnPct * 33 * day })),
});
const SAMPLE = {
  schema: "qookey-high-risk-contracts-view-v0.1", authority: false, mode: "RESEARCH_PAPER_ONLY",
  status: "READY", generatedAtMs: START + 9 * DAY, startMs: START, endMs: START + 175 * DAY,
  dataThroughMs: START + 9 * DAY, initialEquityUsd: 10_000, costsBpsPerSide: { fee: 5, slippage: 5 },
  minimumClosedTrades: 30, reviewAtMs: START + 91 * DAY, worthATest: null,
  accounts: [account("btc-long", "一直做多 BTC", 3, 12, 0), account("btc-trend", "BTC 順勢多空", 10, 64.2, 37.5)],
  random: [3, 5, 10].map(leverage => ({ leverage, accounts: 20, closedCount: 160, medianReturnPct: -9.1,
    bestReturnPct: 71.3, worstReturnPct: -80, liquidatedPct: 22.5 })),
  mix: { id: "three-way-mix", name: "組合：三種不同的策略各三分之一", returnPct: 0.4, equityUsd: 10_040,
    maxDrawdownPct: 0.2, closedCount: 0, days: [{ atMs: START + DAY, equityUsd: 10_040 }], open: [], closed: [],
    parts: [{ id: "hedged-funding", name: "資金費率對沖", returnPct: 0.1 }] },
  fixedRisk: { status: "READY", startMs: START + 2 * DAY, reviewAtMs: START + 93 * DAY, worthATest: null,
    random: { accounts: 20, medianReturnPct: -1, bestReturnPct: 2.5 },
    account: { ...account("", "", 1, 1.1, null), id: "fixed-risk-pullback", name: "冠軍回檔：每筆只冒 0.5% 風險",
      closed: [{ coin: "SOL", side: "LONG", enteredAtMs: START + 3 * DAY, exitedAtMs: START + 4 * DAY, entryPrice: 150,
        exitPrice: 146, exitReason: "stop", notionalUsd: 1_900, feesUsd: 2, fundingUsd: 0, netPnlUsd: -52, r: -1.04 }] } },
  safetyBoundary: { strategyValidated: false, paperAccountInput: false },
};

async function open(page, data) {
  await page.route("**/data/research-high-risk.json", route => route.fulfill({ json: data }));
  await page.goto("./#high-risk");
  return page.locator("#view-high-risk");
}

test("the return stands beside the share of liquidations, also on a phone", async ({ page }, testInfo) => {
  const view = await open(page, SAMPLE);
  const row = view.locator("#risk-table tr").nth(1);
  await expect(row.locator("td").nth(0)).toHaveText("+64.20%");
  await expect(row.locator("td").nth(1)).toHaveText("37.50%");
  await expect(row.locator("td").last()).toHaveText("+71.30%");
  await expect(view.locator("#risk-status")).toContainText("37.50% 爆倉");
  await expect(view.locator("#risk-status")).toContainText("還不能比較好壞");
  await testInfo.attach("high-risk", { body: await view.screenshot(), contentType: "image/png" });
  await page.setViewportSize({ width: 390, height: 844 });
  const lost = await row.locator("td").nth(1).boundingBox();
  expect(lost.x + lost.width).toBeLessThanOrEqual(390);
});

test("an account opens its trades and the mix says how it was chosen", async ({ page }) => {
  const view = await open(page, SAMPLE);
  await view.getByRole("button", { name: "BTC 順勢多空 10 倍" }).click();
  await expect(view.locator("#risk-name")).toHaveText("BTC 順勢多空 10 倍");
  await expect(view.locator("#risk-open-table")).toContainText("BTC（做空）");
  await expect(view.locator("#risk-closed-table")).toContainText("爆倉");
  await expect(view.locator("#risk-chart")).toBeVisible();
  await view.getByRole("button", { name: /^冠軍回檔/ }).click();
  await expect(view.locator("#risk-summary")).toContainText("還沒有人在幣圈驗證過");
  await expect(view.locator("#risk-closed-table")).toContainText("停損");
  await expect(view.locator("#risk-table tr").nth(2)).toContainText("用停損");
  await expect(view.locator("#risk-table tr").nth(2).locator("td").last()).toHaveText("+2.50%");
  await view.getByRole("button", { name: /^組合/ }).click();
  await expect(view.locator("#risk-summary")).toContainText("沒有通過驗證");
  await expect(view.locator("#risk-trades")).toBeHidden();
});

test("before the start and without a safe result no number is shown", async ({ page }) => {
  const idle = { ...account("btc-long", "一直做多 BTC", 3, 0, null), closedCount: 0, maxDrawdownPct: 0,
    medianPositionPct: null, bestPositionPct: null, open: [], closed: [], days: [] };
  const waiting = { ...SAMPLE, status: "WAITING", accounts: [idle], mix: null, fixedRisk: undefined };
  const view = await open(page, waiting);
  await expect(view.locator("#risk-status")).toContainText("開始模擬");
  await expect(view.locator("#risk-table tr td").nth(1)).toHaveText("還沒有");
  await page.unrouteAll();
  for (const data of [{ ...SAMPLE, authority: true }, { ...SAMPLE, safetyBoundary: { paperAccountInput: true } }]) {
    await open(page, data);
    await page.reload();
    await expect(view.locator("#risk-status")).toContainText("讀不到可以核對");
    await expect(view.locator("#risk-table")).toBeHidden();
    await page.unrouteAll();
  }
});
