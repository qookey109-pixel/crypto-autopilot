const { test, expect } = require("@playwright/test");

const strategy = require("../../web/data/strategy.json");

const minutesAgo = minutes => new Date(Date.now() - minutes * 60_000).toISOString();
const run = (runId, state) => ({ runId, state, startedAtUtc: minutesAgo(30 * (10 - runId)) });
const job = (workflow, freshnessState, recentAutomaticRuns, extra = {}) => ({
  workflow, title: workflow, freshnessState, recentAutomaticRuns, businessResult: {},
  latestAutomaticRun: {
    state: recentAutomaticRuns[0]?.state ?? "UNVERIFIED",
    evidenceTimeUtc: recentAutomaticRuns[0]?.startedAtUtc ?? null,
  },
  ...extra,
});

function report() {
  const items = [
    job("research-automation-health-v0-2.yml", "FRESH", [run(3, "WORKFLOW_FAILED"), run(2, "WORKFLOW_SUCCESS")],
      { failureStreak: { count: 1, sinceUtc: minutesAgo(210), latestUtc: minutesAgo(210), mayBeLonger: false, laterManualSuccessUtc: null } }),
    job("github-paper-continuous-v0-1.yml", "FRESH", [run(5, "WORKFLOW_SUCCESS")]),
    job("research-signal-layer-v0-2.yml", "STALE", [run(1, "WORKFLOW_SUCCESS")]),
    job("github-paper-market-pilot-v0-1.yml", "EXPIRED_WINDOW", [run(4, "WORKFLOW_FAILED")]),
  ];
  return {
    schema: "qookey-cloud-run-status-v0.2", authority: false, mode: "GITHUB_ACTIONS_METADATA_ONLY",
    observedAtUtc: minutesAgo(5), items,
    summary: {
      repositoryCronDeclarationCount: items.length, monitoredCronDeclarationCount: items.length,
      currentEffectiveScheduleCount: 3, expiredScheduleCount: 1, pendingScheduleCount: 0,
      expiredFrozenCronDeclarationCount: 0,
    },
    researchRuns: [
      { id: "trend", title: "趨勢跟隨：歷史驗證", latestRun: {
        state: "WORKFLOW_SUCCESS", createdAtUtc: minutesAgo(40),
        sourceUrl: "https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/81" } },
      { id: "trial", title: "AI 預測模型：合成資料試驗", latestRun: {
        state: "RUNNING", createdAtUtc: minutesAgo(10), sourceUrl: "https://example.com/82" } },
    ],
    safetyBoundary: { realMoneyOrderAuthorized: false },
  };
}

// Sections start closed on a phone.
const openSections = page => page.locator(".home-section").evaluateAll(sections =>
  sections.forEach(section => { section.open = true; }));

test("consecutive failures come first and say since when", async ({ page }) => {
  const view = report();
  const failed = [3, 2, 1].map(id => run(id, "WORKFLOW_FAILED"));
  const streak = (count, extra = {}) => ({ failureStreak: { count, sinceUtc: "2026-10-04T10:43:33Z",
    latestUtc: "2026-12-20T10:20:45Z", mayBeLonger: false, laterManualSuccessUtc: null, ...extra } });
  view.items[0] = job("research-automation-health-v0-2.yml", "STALE", failed, streak(20, { mayBeLonger: true }));
  view.items[1] = job("github-paper-continuous-v0-1.yml", "FRESH", failed,
    streak(3, { laterManualSuccessUtc: "2026-12-22T09:18:50Z" }));
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: view }));
  await page.goto("./");
  const alert = page.getByRole("region", { name: "2 項雲端排程連續失敗" });
  await expect(alert).toBeInViewport();
  await expect(alert.locator("li")).toHaveText([
    "模擬帳戶決策：連續 3 次，從 10/04 起。12/22 手動執行已經成功，等下一次排程確認。",
    "排程健康檢查：至少連續 20 次，從 10/04 起。它負責監看其他排程，有任何一項異常就會回報失敗。",
  ]);
  await expect(page.locator("#home-system-value")).toContainText("0 / 3");
  await expect(page.locator("#home-jobs .badge").first()).toHaveText("連續失敗 3 次");
  await alert.getByRole("button").click();
  await expect(page).toHaveURL(/#system$/);
});

test("a phone starts with one-line summaries and opens a section by tapping", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: report() }));
  await page.goto("./");
  const section = page.locator(".home-section").filter({ has: page.locator("#home-jobs") });
  await expect(section.locator("summary")).toContainText("1 項失敗，1 項比預期晚");
  await expect(page.locator("#home-jobs")).toBeHidden();
  await section.locator("summary").click();
  await expect(page.locator("#home-jobs")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollHeight / innerHeight)).toBeLessThan(5);
});

test("the overview shows each running job with its recent runs", async ({ page }) => {
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: report() }));
  await page.goto("./");
  const jobs = page.locator("#home-jobs > li");
  await expect(jobs).toHaveCount(3);
  await openSections(page);
  await expect(jobs.nth(0)).toContainText("模擬帳戶決策");
  await expect(jobs.nth(0).locator(".badge")).toHaveText("正常");
  await expect(jobs.nth(1).locator(".badge")).toHaveText("上次失敗");
  await expect(jobs.nth(1).getByRole("img", { name: "最近 2 次執行，1 次成功" })).toBeVisible();
  await expect(jobs.nth(1).locator(".run-cell").last()).toHaveClass("run-cell bad");
  await expect(jobs.nth(2).locator(".badge")).toHaveText("比預期晚");
  await expect(page.locator("#home-system-value")).toHaveText("1 / 3項排程正常");
  await expect(page.locator("#home-status")).toContainText("1 項失敗，1 項比預期晚。");
  // One failure is not a streak yet.
  await expect(page.locator("#home-alert")).toBeHidden();

  const research = page.locator("#home-research-runs > li");
  await expect(research.nth(0).locator(".badge")).toHaveText("已完成");
  await expect(research.nth(0).getByRole("link")).toHaveAttribute("href", /\/actions\/runs\/81$/);
  await expect(research.nth(1).locator(".badge")).toHaveText("執行中");
  await expect(research.nth(1).getByRole("link")).toHaveCount(0);
});

test("the overview claims nothing about jobs that it cannot check", async ({ page }) => {
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: { ...report(), authority: true } }));
  await page.route("**/data/strategy.json", route => route.fulfill({ status: 503, body: "" }));
  await page.goto("./");
  await expect(page.locator("#home-status")).toHaveText("雲端執行紀錄暫時無法核對。");
  await expect(page.locator("#home-alert")).toBeHidden();
  await expect(page.locator("#home-system-value")).toHaveText("—");
  await expect(page.locator("#home-jobs .run-cell")).toHaveCount(0);
  await expect(page.locator("#home-strategy-note")).toHaveText("暫時無法核對策略資格。");
  await expect(page.locator("#home-strategy-bar")).toBeHidden();
});

test("strategy states stay separate from Shadow and Paper", async ({ page }) => {
  const view = structuredClone(strategy);
  Object.assign(view.qualification.summary, {
    strategyCount: 5, shadowPassedCount: 1, paperAdmittedCount: 1,
    latestResearchCounts: { PENDING_VERIFICATION: 2, IN_RESEARCH: 0, REJECTED: 2, RESEARCH_QUALIFIED: 1 },
  });
  view.qualification.paperRegistry.admittedCount = 1;
  await page.route("**/data/strategy.json", route => route.fulfill({ json: view }));
  await page.goto("./");
  await expect(page.locator("#home-strategy-summary")).toHaveText("5 個策略：2 待驗證、2 不合格、1 研究合格");
  await openSections(page);
  await expect(page.getByRole("img", { name: "5 個策略：待驗證 2、研究中 0、不合格 2、研究合格 1" })).toBeVisible();
  await expect(page.locator("#home-strategy-bar .run-cell")).toHaveCount(3);
  await expect(page.locator("#home-strategy-note"))
    .toHaveText("另計：影子觀察（Shadow）通過 1 個，獲准進入模擬帳戶 1 個。");
});
