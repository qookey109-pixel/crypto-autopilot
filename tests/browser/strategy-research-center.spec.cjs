const { test, expect } = require("@playwright/test");

const sample = require("../../web/data/strategy.json");
const route = (page, body) => page.route("**/data/strategy.json", request => request.fulfill(body));
const clone = () => JSON.parse(JSON.stringify(sample));

test("strategy research center shows recorded decisions and keeps gaps visible", async ({ page }) => {
  await page.goto("./#strategy");
  const center = page.locator("#strategy-research-center");
  await expect(center.getByRole("heading", { name: "策略研究中心" })).toBeVisible();
  await expect(page.locator("#strategy-paper-admission")).toHaveText("無已准入策略");
  const rows = page.locator("#strategy-qualification-records tr");
  await expect(rows).toHaveCount(sample.qualification.records.length);
  const rejected = rows.filter({ hasText: "v0.4" });
  await expect(rejected).toContainText("不合格");
  await expect(rejected).toContainText("6 個候選中 0 個達標");
  await expect(rejected.getByRole("link")).toHaveAttribute("href", /zec-v0-4-development-completion/);
  await expect(page.locator("#strategy-qualification-metrics tr").filter({ hasText: "v0.4" })).toContainText("未取得");
  await expect(page.locator("#strategy-qualification-directions li")).toHaveCount(8);
  await expect(page.locator("#strategy-qualification-directions")).toContainText("策略庫尚未登記");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("research resources stay separate from admission and link to the shared hub", async ({ page }) => {
  await page.goto("./#strategy");
  const center = page.locator("#strategy-research-center");
  const items = page.locator("#strategy-research-resources li");
  await expect(items).toHaveCount(8);
  await expect(items.filter({ hasText: "TradingAgents" })).toContainText("暫停接入");
  await expect(items.filter({ hasText: "Kronos mini" })).toContainText("需要額外權限");
  await expect(items.filter({ hasText: "AxisFlow" })).toContainText("僅供參考");
  await expect(center.getByRole("link", { name: "開啟共用資源庫" })).toHaveAttribute("href", "https://qookey109-pixel.github.io/ai-resource-hub/");
  await expect(center.getByRole("link", { name: "查看每次決策" })).toHaveAttribute("href", /commits\/paper-continuous-v0-1$/);
  await expect(page.locator("#strategy-paper-admission")).toHaveText("無已准入策略");
});

for (const [name, mutate] of [
  ["missing resource data", data => { delete data.researchResources; }],
  ["an unsafe resource link", data => { data.researchResources.items[0].url = "javascript:alert(1)"; }],
  ["an unknown resource state", data => { data.researchResources.items[0].state = "ADMITTED"; }],
]) {
  test(`strategy research center hides resources on ${name}`, async ({ page }) => {
    const data = clone();
    mutate(data);
    await route(page, { json: data });
    await page.goto("./#strategy");
    await expect(page.locator("#strategy-research-resources-status")).toContainText("無法取得或核對");
    await expect(page.locator("#strategy-research-resources li")).toHaveCount(0);
    await expect(page.locator("#strategy-qualification-records tr")).toHaveCount(sample.qualification.records.length);
  });
}

test("saved yearly results are drawn with their numbers and stay out of the account", async ({ page }) => {
  await page.goto("./#backtests");
  const results = page.locator(".yearly-result");
  await expect(results).toHaveCount(sample.qualification.records.filter(record => record.yearlyResults).length);
  const named = name => results.filter({ has: page.locator(".panel-header h4", { hasText: name }) });
  const trend = named("趨勢追蹤");
  await expect(trend).toContainText("不合格");
  await expect(trend.locator(".line-chart-plot")).toHaveCount(3);
  await expect(trend.locator(".band")).toHaveCount(3);
  const readout = trend.locator(".line-chart-readout").first();
  await expect(readout).toContainText("8 個候選中 0 個獲利");
  await expect(readout).toContainText("2024/08 起一年");
  await trend.locator(".line-chart-plot").first().focus();
  await page.keyboard.press("ArrowLeft");
  await expect(readout).toContainText("2023/08 起一年");
  await trend.getByText("看數字").click();
  await expect(trend.locator("tbody tr")).toHaveCount(9);
  await expect(trend.getByRole("link", { name: "查看報告" })).toHaveAttribute("href", /trend-family-evaluation-v0-1-report\.json$/);
  const breakout = named("突破交易");
  await expect(breakout.locator(".line-chart-plot")).toHaveCount(4);
  await expect(breakout.locator(".line-chart-readout").first()).toContainText("−3.8%");
  await expect(breakout.locator(".line-chart-readout").first()).toContainText("驗證年度：BTC −10.1%，ETH +1.2%，SOL −2.6%");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("yearly results that cannot be checked are not drawn", async ({ page }) => {
  const data = clone();
  data.qualification.authority = true;
  await route(page, { json: data });
  await page.goto("./#backtests");
  await expect(page.locator("#yearly-results-status")).toContainText("未取得可以核對");
  await expect(page.locator(".yearly-result")).toHaveCount(0);
});

test("strategy research center is readable and keyboard reachable on a 390px phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("./#strategy");
  await expect(page.locator("#strategy-paper-admission")).toHaveText("無已准入策略");
  const wrap = page.locator("#strategy-research-center .table-wrap").first();
  await wrap.focus();
  await expect(wrap).toBeFocused();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("missing qualification data is not shown as zero", async ({ page }) => {
  await route(page, { status: 404, body: "" });
  await page.goto("./#strategy");
  await expect(page.locator("#strategy-qualification-status")).toContainText("無法取得或核對");
  await expect(page.locator("#strategy-paper-admission")).toHaveText("未取得決策");
  await expect(page.locator("#strategy-qualification-summary")).toBeEmpty();
});

for (const [name, mutate] of [
  ["authority claim", data => { data.qualification.authority = true; }],
  ["unknown state", data => { data.qualification.records[0].research.state = "PASS"; }],
  ["mismatched admission count", data => { data.qualification.summary.paperAdmittedCount = 1; }],
  ["unsafe evidence path", data => { data.qualification.records[0].research.evidence = "javascript:alert(1)"; }],
]) {
  test(`strategy research center rejects ${name}`, async ({ page }) => {
    const data = clone();
    mutate(data);
    await route(page, { json: data });
    await page.goto("./#strategy");
    await expect(page.locator("#strategy-qualification-status")).toContainText("無法取得或核對");
    await expect(page.locator("#strategy-qualification-records tr")).toHaveCount(1);
  });
}

test("an old projection asks the reader to check the evidence", async ({ page }) => {
  await route(page, { json: { ...clone(), generatedAtUtc: "2026-01-01T00:00:00Z" } });
  await page.goto("./#strategy");
  await expect(page.locator("#strategy-qualification-status")).toContainText("超過 72 小時未重新發布");
});
