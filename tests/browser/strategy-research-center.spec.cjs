const { test, expect } = require("@playwright/test");

const sample = require("../../web/data/strategy.json");
const route = (page, body) => page.route("**/data/strategy.json", request => request.fulfill(body));
const clone = () => JSON.parse(JSON.stringify(sample));

const RECORDS = sample.qualification.records;
const strategies = page => page.locator("#strategy-qualification-records li button");
const openGroup = (page, name) => page.locator("#view-strategy details.home-details > summary", { hasText: name }).click();

test("the strategy page opens with one line, one bar and the first strategy", async ({ page }) => {
  await page.goto("./#strategy");
  const { strategyCount, latestResearchCounts: counts } = sample.qualification.summary;
  const opening = page.locator('[data-opening="strategy"]');
  await expect(opening.getByRole("heading")).toHaveText(`${strategyCount} 個策略，還沒有一個通過驗證。`);
  const share = page.locator("#strategy-share");
  await expect(share).toHaveAttribute("aria-label", new RegExp(`^${strategyCount} 個策略：.*${counts.REJECTED} 不合格`));
  await expect(share).not.toHaveAttribute("aria-label", /研究中/);
  await expect(page.locator("#strategy-paper-admission")).toHaveText("0 個");
  await expect(strategies(page)).toHaveCount(RECORDS.length);
  await expect(strategies(page).first()).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#strategy-detail h3")).toHaveText(RECORDS[0].name);
});

test("a chosen strategy shows its reason, its saved figures and keeps gaps visible", async ({ page }) => {
  await page.goto("./#strategy");
  const detail = page.locator("#strategy-detail");
  await strategies(page).filter({ hasText: "v0.4" }).click();
  await expect(detail).toContainText("不合格");
  await expect(detail).toContainText("6 個候選中 0 個達標");
  await expect(detail.getByRole("link", { name: "查看依據" })).toHaveAttribute("href", /zec-v0-4-development-completion/);
  await expect(detail).toContainText("Binance 永續合約");
  await expect(detail).toContainText("不是模擬帳戶的績效");
  await expect(detail).not.toContainText("Sharpe");
  await expect(detail).not.toContainText("勝率");
  await expect(detail.locator(".plan-facts > div", { hasText: "影子觀察" })).toContainText("未取得");
  await expect(detail.locator(".plan-facts > div", { hasText: "模擬帳戶" })).toContainText("未准入");
  await strategies(page).filter({ hasText: "動能交易" }).click();
  await expect(detail).toContainText("還沒有保存的績效");
  await expect(detail.locator(".plan-figures")).toHaveCount(0);
  // A refresh keeps the chosen strategy.
  await page.locator("#refresh-button").click();
  await expect(page.locator("#refresh-button")).toBeEnabled();
  await expect(detail.locator("h3")).toHaveText("動能交易");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("win rate and Sharpe appear when a report has them", async ({ page }) => {
  const data = clone();
  Object.assign(data.qualification.records[0].metrics, { winRatePct: 54.321, sharpe: 1.2 });
  await route(page, { json: data });
  await page.goto("./#strategy");
  const figures = page.locator("#strategy-detail .plan-figures");
  await expect(figures).toContainText("54.32%");
  await expect(figures).toContainText("Sharpe");
});

test("research resources stay separate from admission and link to the shared hub", async ({ page }) => {
  await page.goto("./#strategy");
  await openGroup(page, "研究方向與參考資源");
  await expect(page.locator("#strategy-qualification-directions li")).toHaveCount(8);
  await expect(page.locator("#strategy-qualification-directions")).toContainText("策略庫尚未登記");
  const items = page.locator("#strategy-research-resources li");
  await expect(items).toHaveCount(8);
  await expect(items.filter({ hasText: "TradingAgents" })).toContainText("暫停接入");
  await expect(items.filter({ hasText: "Kronos mini" })).toContainText("需要額外權限");
  await expect(items.filter({ hasText: "AxisFlow" })).toContainText("僅供參考");
  await expect(page.getByRole("link", { name: "開啟共用資源庫" })).toHaveAttribute("href", "https://qookey109-pixel.github.io/ai-resource-hub/");
  await expect(page.locator("#strategy-paper-admission")).toHaveText("0 個");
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
    await expect(strategies(page)).toHaveCount(RECORDS.length);
  });
}

test("saved yearly results are drawn with their numbers beside the strategy", async ({ page }) => {
  await page.goto("./#strategy");
  const detail = page.locator("#strategy-detail");
  await strategies(page).filter({ hasText: "趨勢追蹤" }).click();
  await expect(detail.locator(".line-chart-plot")).toHaveCount(3);
  await expect(detail.locator(".band")).toHaveCount(3);
  const readout = detail.locator(".line-chart-readout").first();
  await expect(readout).toContainText("8 個候選中 0 個獲利");
  await expect(readout).toContainText("2024/08 起一年");
  await detail.locator(".line-chart-plot").first().focus();
  await page.keyboard.press("ArrowLeft");
  await expect(readout).toContainText("2023/08 起一年");
  await detail.getByText("看數字").click();
  await expect(detail.locator("tbody tr")).toHaveCount(9);
  await expect(detail.getByRole("link", { name: "查看報告" })).toHaveAttribute("href", /trend-family-evaluation-v0-1-report\.json$/);
  await strategies(page).filter({ hasText: "突破交易" }).click();
  await expect(detail.locator(".line-chart-plot")).toHaveCount(4);
  await expect(readout).toContainText("−3.8%");
  await expect(readout).toContainText("驗證年度：BTC −10.1%，ETH +1.2%，SOL −2.6%");
  await strategies(page).filter({ hasText: "動能交易" }).click();
  await expect(detail.locator(".yearly-result")).toHaveCount(0);
});

test("strategy research center is readable and keyboard reachable on a 390px phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("./#strategy");
  const second = strategies(page).nth(1);
  await second.focus();
  await page.keyboard.press("Enter");
  await expect(second).toHaveAttribute("aria-pressed", "true");
  // The detail is below the list on a phone, so choosing one moves to it.
  await expect(page.locator("#strategy-detail h3")).toHaveText(RECORDS[1].name);
  await expect(page.locator("#strategy-detail h3")).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("missing qualification data is not shown as zero", async ({ page }) => {
  await route(page, { status: 404, body: "" });
  await page.goto("./#strategy");
  await expect(page.locator("#strategy-qualification-status")).toContainText("無法取得或核對");
  await expect(page.locator('[data-opening="strategy"] dd')).toHaveText(["未取得", "未取得", "未取得", "未取得"]);
  await expect(page.locator("#strategy-share")).toBeHidden();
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
    await expect(strategies(page)).toHaveCount(0);
    await expect(page.locator("#strategy-detail")).toHaveText("未取得策略資格資料。");
  });
}

test("an old projection asks the reader to check the evidence", async ({ page }) => {
  await route(page, { json: { ...clone(), generatedAtUtc: "2026-01-01T00:00:00Z" } });
  await page.goto("./#strategy");
  await expect(page.locator("#strategy-qualification-status")).toContainText("超過 72 小時未重新發布");
});
