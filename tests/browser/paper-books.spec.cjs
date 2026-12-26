const { test, expect } = require("@playwright/test");

const DAY = 86_400_000;
const START = Date.parse("2027-09-08T00:00:00Z");
const legs = [{ market: "PERP", side: "SHORT", notionalUsd: 500 }, { market: "SPOT", side: "LONG", notionalUsd: 500 }];
// Made-up numbers that only exercise the page.
const book = (id, name, change = {}) => ({
  id, name, state: "ACTIVE", startMs: START, dataThroughMs: START + 2 * DAY, recordedAtMs: START + 2 * DAY,
  equityUsd: 10_042, returnPct: 0.42, maxDrawdownPct: 0.1, grossExposureUsd: 1000,
  holdings: [{ coin: "BTC", enteredAtMs: START, netPnlUsd: 12.5, legs }],
  closedCount: 41, closed: [{ coin: "DOGE", enteredAtMs: START, exitedAtMs: START + DAY, netPnlUsd: -3, legs, reason: "new_quarter" }],
  days: [{ atMs: START + DAY, equityUsd: 9_990 }, { atMs: START + 2 * DAY, equityUsd: 10_042 }], ...change,
});
const SAMPLE = {
  schema: "qookey-paper-books-projection-v0.1", authority: false, mode: "PAPER_ONLY", status: "READY",
  initialEquityUsd: 10_000, registered: [], books: [], unverified: [],
  safetyBoundary: { realMoneyOrderAuthorized: false },
};

async function open(page, change) {
  await page.route("**/data/paper-books.json", route => route.fulfill({ json: { ...SAMPLE, ...change } }));
  await page.goto("./#performance");
  return page.locator("#view-performance");
}

test("without a qualified strategy the page says that nothing trades", async ({ page }) => {
  const view = await open(page, {});
  await expect(view.locator("#books-status")).toContainText("還沒有多幣策略通過驗證，所以沒有交易");
  await expect(view.locator("#books-detail")).toBeHidden();
});

test("a book shows both legs, also on a phone", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const view = await open(page, { books: [book("a", "資金費率對沖"), book("b", "第二個", { state: "STOPPED_AT_DRAWDOWN_LIMIT", holdings: [] })] });
  const detail = view.locator("#books-detail");
  await expect(detail).toContainText("合約做空 US$500.00＋現貨做多 US$500.00");
  await expect(detail).toContainText("每季重新開始");
  await expect(detail).toContainText("+0.42%");
  await testInfo.attach("books", { body: await view.screenshot({ path: "/tmp/books.png" }), contentType: "image/png" });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await view.locator("#books-list button").nth(1).click();
  await expect(detail).toContainText("已全部平倉並停止交易");
});

test("a file with any authority is not shown", async ({ page }) => {
  const view = await open(page, { books: [book("a", "x")], safetyBoundary: { realMoneyOrderAuthorized: true } });
  await expect(view.locator("#books-status")).toHaveText("目前讀不到可以核對的子帳戶紀錄。");
  await expect(view.locator("#books-detail")).toBeHidden();
});
