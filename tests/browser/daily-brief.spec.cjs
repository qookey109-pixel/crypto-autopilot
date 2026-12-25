const { test, expect } = require("@playwright/test");

const empty = require("../../web/data/daily-brief.json");
const strategy = require("../../web/data/strategy.json");

const HOUR = 3_600_000;
const NOW = Date.parse("2026-12-25T01:00:00Z"); // 09:00 in Taipei
const IDS = ["LEAGUE", "SCORES", "FIXED", "PLANS", "PAPER", "SMART"];
// Made-up numbers that only exercise the page.
const view = (at = NOW) => ({
  ...empty, status: "READY", generatedAtMs: at,
  sources: IDS.map(id => ({ id, state: "READY", updatedAtMs: at - HOUR })),
  league: {
    analysts: 13, startMs: NOW - 25 * HOUR, dayEndsAtMs: NOW - HOUR, controlReturnPct: -.1, aboveControl: 5,
    minimumClosedTrades: 30, tooFewTrades: 13, last: { name: "假突破做空 4 小時", returnPct: -2.6 },
    best: [{ id: "range-bounce-4h", name: "區間低點反彈 4 小時", returnPct: 2.39, dayPct: 3.94 }, { id: "trendline-1d", name: "趨勢線突破日線", returnPct: .04, dayPct: null },
      { id: "other", name: "<b>三</b>", returnPct: 0, dayPct: -1 }],
  },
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
  await page.route("**/data/daily-brief.json", route => (answer.brief
    ? route.fulfill({ json: answer.brief }) : route.fulfill({ status: 503, body: "" })));
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: answer.jobs ?? jobs(null) }));
  await page.route("**/data/strategy.json", route => route.fulfill({ json: answer.strategy ?? strategy }));
  await page.goto("./");
}

test("the brief ranks the analysts and lists the tests of yesterday", async ({ page }) => {
  await open(page, { brief: view() });
  await expect(page.locator("#brief-alert")).toBeHidden();
  const ranks = page.locator("#brief-ranking > li");
  await expect(ranks).toHaveCount(3);
  await expect(ranks.first()).toContainText("第 1 名　阿彈");
  await expect(ranks.first()).toContainText("區間低點反彈 4 小時");
  await expect(ranks.first().getByRole("link")).toHaveAttribute("href", "#traders/range-bounce-4h");
  await expect(ranks.first()).toContainText("前一天 +3.94%");
  await expect(ranks.first().locator(".change")).toHaveText("+2.39%");
  await expect(ranks.nth(2)).toContainText("<b>三</b>");
  await expect(page.locator("#brief-ranking-note")).toContainText("名次只是暫定");
  const on = day => strategy.qualification.records.filter(record => record.research.evaluatedOn === day);
  await expect(page.locator("#brief-tests > li", { hasText: "昨天：" })).toHaveCount(on("2026-12-24").length);
  await expect(page.locator("#brief-tests > li", { hasText: "今天：" })).toHaveCount(on("2026-12-25").length);
  await expect(page.locator("#brief-lead")).toContainText(`昨天測了 ${on("2026-12-24").length} 個策略`);
  await expect(page.locator("#brief-lead")).toContainText("資料都有更新，沒有發現異常。");
  await expect(page.locator("#brief-system > li")).toHaveCount(2);
  await expect(page.locator("#brief-system > li").first()).toContainText("6 項資料有準時更新");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("button", { name: "看排名" }).click();
  await expect(page).toHaveURL(/#traders$/);
});

test("the alert says what is wrong and since when, and leaves when it is repaired", async ({ page }) => {
  const answer = { brief: view(), jobs: jobs({ count: 3, sinceUtc: "2026-12-24T20:00:00Z" }) };
  answer.brief.sources[4].updatedAtMs = NOW - 9 * HOUR;
  answer.brief.anomalies = [
    { source: "LEAGUE", kind: "RECALCULATED", names: ["甲", "乙", "丙", "丁"], sinceMs: Date.parse("2026-12-24T00:00:00Z") },
    { source: "SCORES", kind: "PRICE", names: ["均衡"], sinceMs: NOW - 2 * HOUR }];
  await open(page, answer);
  const alert = page.locator("#brief-alert");
  await expect(alert.getByRole("heading")).toHaveText("有 4 個地方出問題");
  await expect(alert.locator("li").nth(0)).toHaveText("模擬帳戶停止更新，資料停在 12/25 00:00（9 小時前）。");
  await expect(alert.locator("li").nth(1)).toContainText("「甲」「乙」「丙」等 4 個的成績重算後，和當時存下的紀錄不同，從 12/24 的紀錄起");
  await expect(alert.locator("li").nth(2)).toContainText("「均衡」用的成交價和真實行情對不起來，可能算錯。從 12/25 07:00 起");
  await expect(page.locator("#brief-system > li").nth(4)).toContainText("3 項資料有準時更新");
  await expect(alert.locator("li").nth(3)).toContainText("排程連續失敗 3 次，從 12/25 04:00 起");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  Object.assign(answer, { brief: view(), jobs: jobs(null) });
  await page.locator("#refresh-button").click();
  await expect(alert).toBeHidden();
});

test("a site that is no longer built is noticed by the page", async ({ page }) => {
  const answer = { brief: view(NOW - 7 * HOUR) };
  await open(page, answer);
  const alert = page.locator("#brief-alert li");
  await expect(alert).toHaveCount(1);
  await expect(alert).toHaveText("整個網站停止更新，資料停在 12/25 02:00（7 小時前）。");
  answer.brief = null;
  await page.locator("#refresh-button").click();
  await expect(alert).toContainText("無法確認有沒有停更");
  answer.brief = { ...view(), authority: true };
  await page.locator("#refresh-button").click();
  await expect(alert).toContainText("無法確認有沒有停更");
  answer.brief = empty;
  await page.locator("#refresh-button").click();
  await expect(page.locator("#brief-alert")).toBeHidden();
  await expect(page.locator("#brief-ranking")).toHaveText("這個版本還沒有帶入排名。");
});

test("a page that stays open reads the brief again instead of reporting its own age", async ({ page }) => {
  const answer = { brief: view() };
  await open(page, answer);
  await expect(page.locator("#brief-time")).toHaveText("12/25 09:00 更新");
  answer.brief = view(NOW + HOUR);
  await page.clock.runFor(22 * 60_000);
  await expect(page.locator("#brief-time")).toHaveText("12/25 10:00 更新");
  await expect(page.locator("#brief-alert")).toBeHidden();
});

test("a day without tests names the newest one", async ({ page }) => {
  const quiet = structuredClone(strategy);
  for (const record of quiet.qualification.records) if (record.research.evaluatedOn) record.research.evaluatedOn = "2026-12-20";
  await open(page, { brief: view(), strategy: quiet });
  await expect(page.locator("#brief-tests > li").first()).toHaveText("昨天沒有新的測試結果。");
  await expect(page.locator("#brief-tests > li").nth(1)).toContainText("最近一次 12/20");
});

test("a phone folds the two long lists and opens them with one tap", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, { brief: view() });
  await expect(page.locator("#brief-ranking > li").first()).toBeVisible();
  for (const [title, list] of [["昨天測了什麼", "#brief-tests"], ["有沒有東西壞掉", "#brief-system"]]) {
    await expect(page.locator(list)).toBeHidden();
    await page.locator("summary", { hasText: title }).click();
    await expect(page.locator(list)).toBeVisible();
  }
});

test("a phone opens the analysts and the market charts with one tap", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, { brief: view() });
  const charts = page.locator("#home-market-body");
  await expect(charts).toBeHidden();
  await page.getByRole("button", { name: "看走勢圖" }).click();
  await expect(charts).toBeVisible();
  await page.locator("[aria-controls=home-market-body]").click();
  await expect(charts).toBeHidden();
});
