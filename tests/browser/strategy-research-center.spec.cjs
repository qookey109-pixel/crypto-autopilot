const { test, expect } = require("@playwright/test");

const sample = require("../../web/data/strategy.json");
const route = (page, body) => page.route("**/data/strategy.json", request => request.fulfill(body));
const clone = () => JSON.parse(JSON.stringify(sample));

const RECORDS = sample.qualification.records;
const FAMILY = name => RECORDS.find(record => record.name === name);
const strategies = page => page.locator("#strategy-qualification-records li button");
// A phone lists ten strategies first.
const openList = async page => {
  await page.goto("./#strategy");
  await expect(strategies(page).first()).toBeAttached();
  const more = page.locator("#strategy-more");
  if (await more.isVisible()) await more.click();
};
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
  // The best of the tested strategies stands on top.
  await expect(page.locator("#strategy-detail h3")).toHaveText("突破交易");
});

test("a chosen strategy shows its reason, its saved figures and keeps gaps visible", async ({ page }) => {
  await openList(page);
  const detail = page.locator("#strategy-detail");
  await strategies(page).filter({ hasText: "ZEC 趨勢 MACD" }).filter({ hasNotText: "舊版" }).click();
  await expect(detail).toContainText("不合格");
  await expect(detail).toContainText("試了 6 種設定，沒有一種每年都賺錢");
  await expect(detail.getByRole("link", { name: "查看依據" })).toHaveAttribute("href", /zec-v0-4-development-completion/);
  await expect(detail).toContainText("Binance 永續合約");
  await expect(detail).toContainText("不是模擬帳戶的績效");
  await expect(detail).not.toContainText("Sharpe");
  await expect(detail).not.toContainText("勝率");
  await expect(detail.locator(".plan-facts > div", { hasText: "影子觀察" })).toContainText("未取得");
  await expect(detail.locator(".plan-facts > div", { hasText: "模擬帳戶" })).toContainText("未准入");
  await expect(detail.locator(".plan-facts > div", { hasText: "分市況的紀錄" })).toContainText("沒有");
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
  Object.assign(data.qualification.records.find(record => record.name === "突破交易").metrics, { winRatePct: 54.321, sharpe: 1.2 });
  await route(page, { json: data });
  await page.goto("./#strategy");
  await strategies(page).filter({ hasText: "突破交易" }).click();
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
  await openList(page);
  const detail = page.locator("#strategy-detail");
  await strategies(page).filter({ hasText: "趨勢追蹤" }).click();
  await expect(detail.locator(".line-chart-plot")).toHaveCount(3);
  await expect(detail.locator(".band")).toHaveCount(3);
  const readout = detail.locator(".line-chart-readout").first();
  await expect(readout).toContainText("8 種設定中 0 種獲利");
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
  await expect(page.locator("#strategy-detail h3")).toHaveText(await second.locator("strong").textContent());
  await expect(page.locator("#strategy-detail h3")).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("one chart compares every strategy and says why it did not pass", async ({ page }) => {
  await openList(page);
  const row = name => strategies(page).filter({ has: page.locator("strong", { hasText: new RegExp(`^${name}$`) }) });
  const box = locator => locator.evaluate(node => { const { left, right } = node.getBoundingClientRect(); return { left, right }; });
  for (const name of ["突破交易", "均值回歸"]) {
    await expect(row(name)).toContainText(FAMILY(name).research.reason);
  }
  await expect(row("突破交易").locator(".strategy-value")).toContainText("+5.0%");
  await expect(row("均值回歸").locator(".strategy-value")).toContainText("−4.4%");
  // Profit stands right of zero and loss left of it, on one scale.
  const [gain, loss] = [await box(row("突破交易").locator(".percent-bar i")), await box(row("均值回歸").locator(".percent-bar i"))];
  expect(Math.abs(gain.left - loss.right)).toBeLessThan(1);
  expect((gain.right - gain.left) / (loss.right - loss.left)).toBeCloseTo(
    FAMILY("突破交易").metrics.netReturnPct / -FAMILY("均值回歸").metrics.netReturnPct, 1);
  // The values fall from the top, and what has no result stands below with no bar.
  const values = await strategies(page).evaluateAll(rows => rows.map(one => one.querySelector(".strategy-value").lastChild.textContent));
  const tested = values.filter(value => value !== "—").map(value => parseFloat(value.replace("−", "-")));
  expect(tested).toEqual(tested.slice().sort((left, right) => right - left));
  expect(values.slice(tested.length)).toEqual(Array(values.length - tested.length).fill("—"));
  await expect(strategies(page).last().locator(".percent-bar i")).toHaveCount(0);
  await expect(page.locator("#strategy-chart .chart-source")).toContainText("只能粗略比較");

  const chosen = row("輪動持有最強的幣");
  await chosen.click();
  await expect(page.locator("#strategy-detail h3")).toHaveText("輪動持有最強的幣");
  await expect(page.locator("#strategy-detail h3")).toBeInViewport();
  await page.locator("#strategy-back").click();
  await expect(chosen).toBeInViewport({ ratio: 1 });
  await expect(chosen).toBeFocused();
  await expect(page).toHaveURL(/#strategy$/);
});

test("the test of changing the strategy with the market is answered before its counts", async ({ page }) => {
  await page.goto("./#strategy");
  const block = page.locator("#market-states");
  await expect(block.locator("#market-states-answer")).toHaveText("測過了，依市況換策略沒有比較好。");
  await expect(block.locator("#market-states-story")).toContainText("依市況換策略是 +12.1%，一直用同一個是 +15.5%");
  await expect(block.locator("#market-states-story")).toContainText("只贏過其中 23%，至少要 95%");
  await expect(block.locator("#market-states-story")).toContainText("30 組策略再比一次，18 種週期和狀況的組合裡，都沒有合格的策略");
  await expect(block.locator("dd strong")).toHaveText(["+10.0%", "+15.5%", "+2.1%", "0.0%"]);
  await expect(block.locator("thead th")).toHaveText(["策略", /上漲.*7–9%/, /下跌.*2–4%/, /其他時間.*86%/]);
  await expect(block.locator("tbody tr").filter({ hasText: "突破交易" }).locator("td strong")).toHaveText(["13 / 36", "2 / 36", "11 / 36"]);
  await expect(block).toContainText("不能證明哪個策略適合哪種市況");
  const table = block.locator(".table-wrap");
  expect(await table.evaluate(node => node.scrollWidth <= node.clientWidth)).toBe(true);
});

test("the page leaves the market states out when their report is incomplete", async ({ page }) => {
  const data = clone();
  delete data.qualification.marketStates.switching;
  await route(page, { json: data });
  await page.goto("./#strategy");
  await expect(strategies(page)).toHaveCount(RECORDS.length);
  await expect(page.locator("#market-states")).toBeHidden();
});

test("missing qualification data is not shown as zero", async ({ page }) => {
  await route(page, { status: 404, body: "" });
  await page.goto("./#strategy");
  await expect(page.locator("#strategy-qualification-status")).toContainText("無法取得或核對");
  await expect(page.locator('[data-opening="strategy"] dd')).toHaveText(["未取得", "未取得", "未取得"]);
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

test("the addresses of the two former pages open the strategy page", async ({ page }) => {
  for (const address of ["signals", "backtests", "backtests-evidence"]) {
    await page.goto(`./#${address}`);
    await expect(page.locator("#view-strategy")).toBeVisible();
    await expect(page.locator('.sub-nav-item[data-view="strategy"]')).toHaveClass(/active/);
    await page.goto("./#market");
    await expect(page.locator("#view-market")).toBeVisible();
  }
});

test("a phone lists ten strategies first and keeps the chosen one in sight", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("./#strategy");
  const rows = page.locator("#strategy-qualification-records li:visible");
  const more = page.locator("#strategy-more");
  await expect(rows).toHaveCount(10);
  await more.click();
  await expect(rows).toHaveCount(RECORDS.length);
  await strategies(page).last().click();
  const chosen = await page.locator("#strategy-detail h3").textContent();
  await more.click();
  await expect(rows).toHaveCount(11);
  await expect(rows.last()).toContainText(chosen);
  await page.locator("#strategy-back").click();
  await expect(strategies(page).last()).toBeFocused();
  await page.setViewportSize({ width: 1280, height: 900 });
  await expect(rows).toHaveCount(RECORDS.length);
  await expect(more).toBeHidden();
});

test("a short list has no button for the rest", async ({ page }) => {
  const data = clone();
  data.qualification.records = data.qualification.records.slice(0, 10);
  await route(page, { json: data });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("./#strategy");
  await expect(strategies(page).first()).toBeVisible();
  await expect(page.locator("#strategy-more")).toBeHidden();
});
