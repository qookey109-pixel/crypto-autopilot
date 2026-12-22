const { test, expect } = require("@playwright/test");

const sample = require("../../web/data/research-evidence.json");
test("backtest shortcuts retain the evidence section after reloading", async ({ page }) => {
  await page.goto("./");
  const menu = page.locator("#menu-button");
  if (await menu.isVisible()) await menu.click();
  await page.locator(".nav-item", { hasText: "策略研究" }).click();
  await page.locator('.sub-nav-item[data-view="backtests"]').click();
  const panel = page.locator("#view-backtests");
  const shortcuts = panel.getByRole("navigation", { name: "回測快速導覽" });
  await expect(shortcuts).toBeVisible({ timeout: 1800 });
  const requests = [];
  page.on("request", request => {
    if (["fetch", "xhr"].includes(request.resourceType())) requests.push(request.url());
  });
  await page.waitForLoadState("networkidle");
  requests.length = 0;
  const link = panel.getByRole("link", { name: "查看本次回測證據" });
  await link.focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#backtests-evidence$/);
  await expect(page.locator("#backtests-evidence")).toBeFocused();
  expect(requests).toEqual([]);
  await page.reload();
  await expect(panel).toBeVisible();
  await expect(page.locator("#backtests-evidence")).toBeFocused();
  expect(await panel.evaluate(el => el.getBoundingClientRect().right <= innerWidth + 1)).toBe(true);
  await shortcuts.getByRole("link", { name: "資料缺口" }).click();
  await expect(page.locator("#view-data-health")).toBeVisible();
  await page.goBack();
  await expect(page.locator("#backtests-evidence")).toBeFocused();
  await shortcuts.getByRole("link", { name: "運行狀態" }).click();
  await expect(page.locator("#system")).toBeVisible();
  await expect(page.locator("#system")).toBeFocused();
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
