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

const figure = (page, name) => page.locator(".opening-facts > div").filter({ hasText: name }).locator("dd");

test("the overview says how many jobs run well and what the health check found", async ({ page }) => {
  const view = report();
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: view }));
  await page.goto("./");
  // One of the four jobs is expired and does not count.
  await expect(figure(page, "排程")).toHaveText("1 / 3 正常");
  await expect(figure(page, "排程")).toHaveClass("warn");
  await expect(figure(page, "健康檢查")).toHaveText("上次失敗");
  await expect(page.locator("#bar-jobs")).toHaveText("1 / 3 正常");

  view.items[0] = job("research-automation-health-v0-2.yml", "STALE",
    [3, 2, 1].map(id => run(id, "WORKFLOW_FAILED")), { failureStreak: { count: 20, sinceUtc: "2026-10-04T10:43:33Z",
      latestUtc: "2026-12-20T10:20:45Z", mayBeLonger: true, laterManualSuccessUtc: null } });
  await page.locator("#refresh-button").click();
  await expect(figure(page, "健康檢查")).toHaveText("連續失敗 20 次");

  // The check worked and found trouble elsewhere. It is not broken itself.
  Object.assign(view.items[0], { freshnessState: "FRESH" });
  view.items[0].failureStreak.foundTroubleElsewhere = true;
  await page.locator("#refresh-button").click();
  await expect(figure(page, "健康檢查")).toHaveText("檢查到別的問題");
  await expect(figure(page, "健康檢查")).toHaveClass("warn");
  await expect(figure(page, "排程")).toHaveText("2 / 3 正常");

  view.items[0] = job("research-automation-health-v0-2.yml", "FRESH", [run(3, "WORKFLOW_SUCCESS")]);
  view.items.splice(2, 1);
  await page.locator("#refresh-button").click();
  await expect(figure(page, "健康檢查")).toHaveText("正常");
  await expect(figure(page, "健康檢查")).not.toHaveClass("warn");
  await expect(figure(page, "排程")).toHaveText("2 / 2 正常");
  await expect(figure(page, "排程")).not.toHaveClass("warn");
});

test("the overview claims nothing about jobs that it cannot check", async ({ page }) => {
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: { ...report(), authority: true } }));
  await page.route("**/data/strategy.json", route => route.fulfill({ status: 503, body: "" }));
  await page.goto("./");
  await expect(figure(page, "排程")).toHaveText("無法核對");
  await expect(figure(page, "健康檢查")).toHaveText("無法核對");
  await expect(page.locator("#home-strategy-states")).toHaveText("暫時無法核對");
  await expect(page.locator("#home-strategy-bar")).toBeHidden();
});

test("the overview shows the share of strategies in each research state", async ({ page }) => {
  await page.goto("./");
  const { strategyCount, latestResearchCounts } = strategy.qualification.summary;
  await expect(page.locator("#home-strategy-total")).toHaveText(`${strategyCount} 個策略`);
  await expect(page.locator("#home-strategy-states")).toContainText(`${latestResearchCounts.REJECTED} 不合格`);
  await expect(page.locator("#home-strategy-bar")).toHaveAttribute("aria-label", new RegExp(`^${strategyCount} 個策略：`));
});

test("a phone shows the four figures first and fits the overview in a few screens", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: report() }));
  await page.goto("./", { waitUntil: "networkidle" });
  await expect(page.locator(".opening-facts")).toBeInViewport({ ratio: 1 });
  await expect(page.getByRole("button", { name: "看模擬帳戶" })).toBeInViewport({ ratio: 1 });
  expect(await page.evaluate(() => [
    document.documentElement.scrollHeight / innerHeight < 5, document.documentElement.scrollWidth <= innerWidth,
  ])).toEqual([true, true]);
  await page.getByRole("button", { name: "看模擬帳戶" }).click();
  await expect(page).toHaveURL(/#performance$/);
  await expect(page.locator('[data-opening="overview"]')).toBeHidden();
  await expect(page.locator('[data-opening="account"]')).toBeVisible();
});

test("the system page lists research runs apart from the scheduled jobs", async ({ page }) => {
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: report() }));
  await page.goto("./#system");
  const research = page.locator("#home-research-runs > li");
  await expect(research.nth(0).locator(".badge")).toHaveText("已完成");
  await expect(research.nth(0).getByRole("link")).toHaveAttribute("href", /\/actions\/runs\/81$/);
  await expect(research.nth(1).locator(".badge")).toHaveText("執行中");
  await expect(research.nth(1).getByRole("link")).toHaveCount(0);
});

test("the system page explains one job at a time, trouble first", async ({ page }) => {
  const view = report();
  view.items[1] = job("github-paper-continuous-v0-1.yml", "FRESH", [3, 2, 1].map(id => run(id, "WORKFLOW_FAILED")),
    { failureStreak: { count: 3, sinceUtc: "2026-10-04T10:43:33Z", latestUtc: minutesAgo(210), mayBeLonger: true,
      laterManualSuccessUtc: null } });
  view.items[1].latestAutomaticRun.sourceUrl = "https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/83";
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: view }));
  await page.goto("./#system");
  await expect(page.locator('[data-opening="system"]').getByRole("heading")).toHaveText("3 項排程，0 項正常。");
  await expect(page.locator("#system-summary")).toHaveText("失敗：模擬帳戶決策、排程健康檢查。比預期晚：研究訊號。");
  await expect(page.locator('[data-opening="system"] dd').first()).toHaveText("2 項");
  await expect(page.locator("#system-share .run-cell")).toHaveCount(2);
  const jobs = page.locator("#system-jobs button");
  await expect(jobs.locator("strong")).toHaveText(["模擬帳戶決策", "排程健康檢查", "研究訊號"]);
  const detail = page.locator("#system-job");
  await jobs.nth(1).focus();
  await page.keyboard.press("Enter");
  await expect(detail).toContainText("檢查其他排程有沒有準時完成。");
  await jobs.first().click();
  await expect(detail.locator("h3")).toHaveText("模擬帳戶決策");
  await expect(detail).toContainText("至少 3 次，從 10/04");
  await expect(detail).toContainText("最近 3 次，成功 0 次");
  await expect(detail.getByRole("link")).toHaveAttribute("href", /actions\/runs\/83$/);
  // Codes and run numbers wait behind one closed section.
  await expect(page.locator("#view-system > details")).toHaveCount(1);
  await expect(page.locator("#cloud-run-list")).toBeHidden();
  await page.locator("#system-technical > summary").click();
  await expect(page.locator("#cloud-run-list")).toContainText("Job ");
});

test("the system page tells a repaired job and a check that found trouble from a broken job", async ({ page }) => {
  const view = report();
  Object.assign(view.items[0].failureStreak, { count: 8, foundTroubleElsewhere: true });
  view.items[2] = job("binance-usdm-detailed-training-v0-1.yml", "FRESH", [run(1, "WORKFLOW_FAILED")],
    { failureStreak: { count: 12, sinceUtc: "2026-10-04T10:43:33Z", latestUtc: "2026-12-20T10:20:45Z", mayBeLonger: false,
      laterManualSuccessUtc: "2026-12-22T09:18:50Z", foundTroubleElsewhere: null } });
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: view }));
  await page.goto("./#system");
  await expect(page.locator('[data-opening="system"]').getByRole("heading")).toHaveText("3 項排程，2 項正常。");
  await expect(page.locator("#system-summary")).toHaveText("已修好，等下次執行：模型訓練檢查。檢查到別的問題：排程健康檢查。");
  await expect(page.locator('[data-opening="system"] dd').first()).toHaveText("0 項");
  await expect(page.locator("#system-share .run-cell")).toHaveCount(2);
  await expect(page.locator("#system-share .run-cell").last()).toHaveAttribute("title", "已修好 1");
  const jobs = page.locator("#system-jobs button");
  const detail = page.locator("#system-job");
  await jobs.filter({ hasText: "模型訓練檢查" }).click();
  await expect(detail.locator(".badge")).toHaveText("已修好，等下次執行");
  await expect(detail).toContainText("12/22 手動執行已經成功。下一次自動執行也成功，這裡就會變回正常。");
  await expect(detail).toContainText("12 次，從 10/04");
  await jobs.filter({ hasText: "排程健康檢查" }).click();
  await expect(detail.locator(".badge")).toHaveText("檢查到別的問題");
  await expect(detail).toContainText("這個檢查本身正常，它發現有別的排程沒有成功。目前要注意的是：模型訓練檢查。");
  await expect(detail).toContainText("連續發現問題");
  await expect(detail).not.toContainText("連續失敗");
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
  await expect(changed).not.toContainText("自動進入模擬帳戶");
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

test("every page shows its content on the first screen and its tabs keep their place", async ({ page }) => {
  for (const [width, height, content] of [[390, 844, 640], [1280, 764, 480]]) {
    await page.setViewportSize({ width, height });
    for (const view of ["plans", "performance", "positions", "trades", "strategy", "traders", "high-risk", "forecasts", "system", "data-health", "gates"]) {
      await page.goto(`./#${view}`, { waitUntil: "networkidle" });
      // The plans page also chooses its period in the coloured part.
      const top = (await page.locator(`#view-${view}`).boundingBox()).y;
      expect.soft(top, `${view} at ${width}px`).toBeLessThan(view === "plans" ? content + 90 : content);
    }
  }
  // The summary belongs to the first page of a section. The tabs do not move when it goes.
  const tabs = page.locator('.sub-nav[data-group="system"]');
  await page.goto("./#system");
  const place = await tabs.boundingBox();
  await expect(page.locator('[data-opening="system"]')).toBeVisible();
  await tabs.getByRole("button", { name: "風險與閘門" }).click();
  await expect(page.locator('[data-opening="system"]')).toBeHidden();
  expect(await tabs.boundingBox()).toEqual(place);
});

test("the tab bar fades at the right edge only while more tabs are hidden", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto("./#performance");
  const bar = page.locator('.sub-nav[data-group="account"]');
  const hidden = () => bar.evaluate(el => el.scrollWidth - el.clientWidth);
  await bar.evaluate(el => { el.style.flex = "0 0 160px"; window.dispatchEvent(new Event("resize")); });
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
  view.generatedAtUtc = "2026-12-22T21:26:00Z";
  await page.route("**/data/strategy.json", route => route.fulfill({ json: view }));
  await page.goto("./");
  await expect(page.locator("#home-strategy-total")).toHaveText("5 個策略");
  await expect(page.locator("#home-strategy-states")).toHaveText("2 待驗證 · 2 不合格 · 1 研究合格");
  await expect(page.getByRole("img", { name: "5 個策略：2 待驗證、2 不合格、1 研究合格" })).toBeVisible();
  await expect(page.locator("#home-strategy-bar .run-cell")).toHaveCount(3);
  await page.goto("./#strategy");
  await expect(page.locator('[data-opening="strategy"]').getByRole("heading")).toHaveText("5 個策略，1 個通過歷史驗證。");
  await expect(page.locator('[data-opening="strategy"] dd')).toHaveText(["1 個", "1 個", "1 個"]);
});
