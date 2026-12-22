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
    job("research-automation-health-v0-2.yml", "FRESH", [run(3, "WORKFLOW_FAILED"), run(2, "WORKFLOW_SUCCESS")]),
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

test("the overview shows each running job with its recent runs", async ({ page }) => {
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: report() }));
  await page.goto("./");
  const jobs = page.locator("#home-jobs > li");
  await expect(jobs).toHaveCount(3);
  await expect(jobs.nth(0)).toContainText("模擬帳戶決策");
  await expect(jobs.nth(0).locator(".badge")).toHaveText("正常");
  await expect(jobs.nth(1).locator(".badge")).toHaveText("上次失敗");
  await expect(jobs.nth(1).getByRole("img", { name: "最近 2 次執行，1 次成功" })).toBeVisible();
  await expect(jobs.nth(1).locator(".run-cell").last()).toHaveClass("run-cell bad");
  await expect(jobs.nth(2).locator(".badge")).toHaveText("比預期晚");
  await expect(page.locator("#home-status")).toContainText("3 項雲端排程");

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
  await expect(page.getByRole("img", { name: "5 個策略：待驗證 2、研究中 0、不合格 2、研究合格 1" })).toBeVisible();
  await expect(page.locator("#home-strategy-bar .run-cell")).toHaveCount(3);
  await expect(page.locator("#home-strategy-note"))
    .toHaveText("共 5 個策略。另計：Shadow 通過 1 個，獲准進入模擬帳戶 1 個。");
});
