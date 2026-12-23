const { test, expect } = require("@playwright/test");

const sample = require("../../web/data/research-evidence.json");
test("the addresses of the two former pages open their sections of the strategy page", async ({ page }) => {
  await page.goto("./#strategy");
  await expect(page.locator('.sub-nav[data-group="strategy"] button')).toHaveText(["策略", "策略比較", "預測"]);
  await expect(page.locator("#strategy-evidence")).not.toHaveAttribute("open");
  for (const [address, section] of [["backtests", "backtests-evidence"], ["signals", "signals"], ["backtests-evidence", "backtests-evidence"]]) {
    await page.goto(`./#${address}`);
    await expect(page.locator("#view-strategy")).toBeVisible();
    await expect(page.locator(`#${section}`)).toBeFocused();
    await expect(page.locator(`#${section} h3`)).toBeInViewport();
  }
  await page.reload();
  await expect(page.locator("#backtests-evidence")).toBeFocused();
  await expect(page.locator("#backtests-evidence h3")).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
  // A press on the tab leads back to the top of the page address.
  await page.locator('.sub-nav-item[data-view="traders"]').click();
  await expect(page.locator("#view-traders")).toBeVisible();
  await page.goBack();
  await expect(page.locator("#backtests-evidence")).toBeFocused();
});

test("empty evidence is not zero; unsupported evidence never displays a row", async ({ page }) => {
  let payload = { ...sample };
  await page.route("**/data/research-evidence.json", route => route.fulfill({ json: payload }));
  const status = page.locator("#backtests-evidence-summary");
  await page.goto("./#backtests-evidence");
  await expect(status).toHaveText("未產生回測證據", { timeout: 1800 });
  await expect(page.locator("#backtests-projected-at")).toHaveText("尚未提供");
  await expect(page.locator("#backtests-data-through")).toHaveText("尚未提供");
  const row = { name: "synthetic QA row", provider: "Synthetic", datasetAuthority: "SYNTHETIC",
    period: "Synthetic", strategyVersion: "fixture-v1", runSha: "a".repeat(64), admission: "NOT_AUTHORIZED", resultStatus: "SYNTHETIC" };
  payload = { ...sample, authority: true, backtests: [row] };
  await page.reload();
  await expect(status).toHaveText("證據無法驗證");
  await expect(page.locator("#backtest-table")).not.toContainText(row.name);
  payload = { ...sample, backtests: [row], projectedAtUtc: "2026-12-18T08:00:00Z" };
  await page.reload();
  await expect(status).toHaveText("已有研究證據，未授權執行回測");
  await expect(page.locator("#backtest-table")).toContainText(row.name);
  await expect(page.locator("#backtests-projected-at")).not.toHaveText("尚未提供");
  await expect(page.locator("#backtests-data-through")).toHaveText("尚未提供");
});
