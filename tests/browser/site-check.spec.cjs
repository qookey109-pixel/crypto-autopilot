const { test, expect } = require("@playwright/test");

const empty = require("../../web/data/site-check.json");

const HOUR = 3_600_000;
const NOW = Date.parse("2026-12-25T01:00:00Z"); // 09:00 in Taipei
const IDS = ["SEVEN", "LEAGUE", "FIXED", "PLANS", "PAPER", "SMART"];
// Made-up numbers that only exercise the page.
const view = (at = NOW) => ({
  ...empty, status: "READY", generatedAtMs: at,
  sources: IDS.map(id => ({ id, state: "READY", updatedAtMs: at - HOUR })),
});
const jobs = (...streaks) => ({
  schema: "qookey-cloud-run-status-v0.2", authority: false, mode: "GITHUB_ACTIONS_METADATA_ONLY",
  observedAtUtc: new Date(NOW - HOUR).toISOString(),
  items: streaks.map(failureStreak => ({ workflow: "coin-plans-v0-1.yml", title: "x", freshnessState: "FRESH", businessResult: {},
    latestAutomaticRun: { state: failureStreak ? "WORKFLOW_FAILED" : "WORKFLOW_SUCCESS" }, recentAutomaticRuns: [], failureStreak })),
  summary: {}, researchRuns: [], safetyBoundary: { realMoneyOrderAuthorized: false },
});

async function open(page, answer) {
  await page.clock.install({ time: NOW });
  await page.route("**/data/site-check.json", route => (answer.check
    ? route.fulfill({ json: answer.check }) : route.fulfill({ status: 503, body: "" })));
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: answer.jobs ?? jobs(null) }));
  await page.goto("./");
}

test("the alert says what is wrong and since when, and leaves when it is repaired", async ({ page }) => {
  const answer = { check: view(), jobs: jobs({ count: 3, sinceUtc: "2026-12-24T20:00:00Z" }) };
  answer.check.sources.find(row => row.id === "PAPER").updatedAtMs = NOW - 9 * HOUR;
  answer.check.anomalies = [
    { source: "LEAGUE", kind: "RECALCULATED", names: ["甲", "乙", "丙", "丁"], sinceMs: Date.parse("2026-12-24T00:00:00Z") },
    { source: "FIXED", kind: "PRICE", names: ["均衡"], sinceMs: NOW - 2 * HOUR }];
  await open(page, answer);
  const alert = page.locator("#site-alert");
  await expect(alert.getByRole("heading")).toHaveText("有 4 個地方出問題");
  await expect(alert.locator("li").nth(0)).toHaveText("模擬帳戶停止更新，資料停在 12/25 00:00（9 小時前）。");
  await expect(alert.locator("li").nth(1)).toContainText("「甲」「乙」「丙」等 4 個的成績重算後，和當時存下的紀錄不同，從 12/24 的紀錄起");
  await expect(alert.locator("li").nth(2)).toContainText("「均衡」用的成交價和真實行情對不起來，可能算錯。從 12/25 07:00 起");
  await expect(alert.locator("li").nth(3)).toContainText("排程連續失敗 3 次，從 12/25 04:00 起");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  Object.assign(answer, { check: view(), jobs: jobs(null) });
  await page.locator("#refresh-button").click();
  await expect(alert).toBeHidden();
});

test("a site that is no longer built is noticed by the page", async ({ page }) => {
  const answer = { check: view(NOW - 7 * HOUR) };
  await open(page, answer);
  const alert = page.locator("#site-alert li");
  await expect(alert).toHaveCount(1);
  await expect(alert).toHaveText("整個網站停止更新，資料停在 12/25 02:00（7 小時前）。");
  answer.check = null;
  await page.locator("#refresh-button").click();
  await expect(alert).toContainText("無法確認有沒有停更");
  answer.check = { ...view(), authority: true };
  await page.locator("#refresh-button").click();
  await expect(alert).toContainText("無法確認有沒有停更");
  answer.check = empty;
  await page.locator("#refresh-button").click();
  await expect(page.locator("#site-alert")).toBeHidden();
});

test("a page that stays open reads the check again", async ({ page }) => {
  const answer = { check: view() };
  await open(page, answer);
  await expect(page.locator("#site-alert")).toBeHidden();
  answer.check = view(NOW + HOUR);
  answer.check.sources.find(row => row.id === "PLANS").state = "UNREADABLE";
  await page.clock.runFor(22 * 60_000);
  await expect(page.locator("#site-alert li")).toHaveText("行情和交易方案這次更新讀不到資料。");
});

test("a phone opens the analysts and the market charts with one tap", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, { check: view() });
  const charts = page.locator("#home-market-body");
  await expect(charts).toBeHidden();
  await page.getByRole("button", { name: "看走勢圖" }).click();
  await expect(charts).toBeVisible();
  await page.locator("[aria-controls=home-market-body]").click();
  await expect(charts).toBeHidden();
});
