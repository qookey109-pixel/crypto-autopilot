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

test("the system page explains one job at a time, trouble first", async ({ page }) => {
  const view = report();
  view.items[1] = job("github-paper-continuous-v0-1.yml", "FRESH", [3, 2, 1].map(id => run(id, "WORKFLOW_FAILED")),
    { failureStreak: { count: 3, sinceUtc: "2026-10-04T10:43:33Z", latestUtc: minutesAgo(210), mayBeLonger: true,
      laterManualSuccessUtc: "2026-12-22T09:18:50Z" } });
  view.items[1].latestAutomaticRun.sourceUrl = "https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/83";
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: view }));
  await page.goto("./#system");
  await expect(page.locator("#system-summary")).toContainText("3 項排程，0 項正常。2 項失敗，1 項比預期晚。");
  const jobs = page.locator("#system-jobs button");
  await expect(jobs.locator("strong")).toHaveText(["模擬帳戶決策", "排程健康檢查", "研究訊號"]);
  const detail = page.locator("#system-job");
  await jobs.nth(1).focus();
  await page.keyboard.press("Enter");
  await expect(detail).toContainText("檢查其他排程有沒有準時完成。");
  await jobs.first().click();
  await expect(detail.locator("h3")).toHaveText("模擬帳戶決策");
  await expect(detail).toContainText("至少 3 次，從 10/04");
  await expect(detail).toContainText("12/22 手動執行已經成功");
  await expect(detail).toContainText("最近 3 次，成功 0 次");
  await expect(detail.getByRole("link")).toHaveAttribute("href", /actions\/runs\/83$/);
  // Codes and run numbers wait behind one closed section.
  await expect(page.locator("#view-system > details")).toHaveCount(1);
  await expect(page.locator("#cloud-run-list")).toBeHidden();
  await page.locator("#system-technical > summary").click();
  await expect(page.locator("#cloud-run-list")).toContainText("Job ");
});

test("the risk page states the limits in plain words and drops them when a gate changes", async ({ page }) => {
  await page.goto("./#gates");
  const gates = page.locator("#plain-gates .gate");
  await expect(gates.first()).toContainText("真實下單");
  await expect(gates.first().locator(".badge")).toHaveText("停用");
  await expect(page.locator("#all-gates")).toBeHidden();
  await page.locator("#view-gates > details > summary").click();
  await expect(page.locator("#all-gates")).toBeVisible();
  // A tag shows words. Its code stays in the title.
  await expect(page.locator("#all-gates .badge", { hasText: /[A-Z]_[A-Z]/ })).toHaveCount(0);

  await page.route("**/data/dashboard.json", async route => {
    const response = await route.fetch();
    const data = await response.json();
    data.gates.find(gate => gate.name === "策略自動晉升").status = "REVIEW_REQUIRED";
    await route.fulfill({ response, json: data });
  });
  await page.locator("#refresh-button").click();
  const changed = gates.filter({ hasText: "策略自動晉升" });
  await expect(changed.locator(".badge")).toHaveText("需要審查");
  await expect(changed).not.toContainText("再由人決定");
});

test("the data page counts the pairs and names those that need a review", async ({ page }) => {
  await page.goto("./#data-health");
  const rows = page.locator("#market-table tr");
  await expect(rows.first()).toContainText("已就緒");
  const review = rows.filter({ hasText: "需要審查" });
  await expect(page.locator("#market-summary"))
    .toContainText(`${await rows.count()} 個交易對，${await rows.count() - await review.count()} 個已就緒`);
  await page.locator("#view-data-health > details > summary").click();
  await expect(page.locator("#alternative-assets-note")).toContainText("已過，沒有新的排程");
});

test("the tab bar fades at the right edge only while more tabs are hidden", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto("./#strategy");
  const bar = page.locator('.sub-nav[data-group="strategy"]');
  const hidden = () => bar.evaluate(el => el.scrollWidth - el.clientWidth);
  await bar.evaluate(el => { el.style.width = "160px"; window.dispatchEvent(new Event("resize")); });
  expect(await hidden()).toBeGreaterThan(4);
  await expect(bar).toHaveClass(/is-cut/);
  await bar.evaluate(el => { el.scrollLeft = el.scrollWidth; });
  await expect(bar).not.toHaveClass(/is-cut/);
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
  await expect(page.getByRole("img", { name: "5 個策略：2 待驗證、2 不合格、1 研究合格" })).toBeVisible();
  await expect(page.locator("#home-strategy-bar .run-cell")).toHaveCount(3);
  await expect(page.locator("#home-strategy-note"))
    .toHaveText("另計：影子觀察（Shadow）通過 1 個，獲准進入模擬帳戶 1 個。");
});
