const { test, expect } = require("@playwright/test");

const RELAY = "https://qookey-pionex-relay.*.workers.dev/**";
const START = Date.parse("2026-12-22T09:00:00Z");
const COLUMNS = ["symbol", "last", "open24h", "high24h", "low24h", "turnover24hUsdt", "timeMs"];

async function useRelay(page, answer) {
  await page.clock.install({ time: START });
  await page.route(RELAY, route => route.fulfill({
    headers: { "access-control-allow-origin": "*" }, ...answer(),
  }));
}
function prices(sourceTimeMs) {
  const others = Array.from({ length: 20 }, (_, index) => [`C${index}_USDT_PERP`, 1, 1, 1, 1, 20 - index, START]);
  return { json: {
    schema: "qookey-pionex-relay-v0.1", source: "PIONEX_PUBLIC_REST", authority: false, sourceTimeMs, columns: COLUMNS,
    markets: [
      ["PEPE_USDT_PERP", 0.0000071234, 0.0000072, 0.0000074, 0.000007, 21, START],
      ["BTC_USDT_PERP", 45531.24, 45000, 46000, 44000, 4343915579.8, START],
      ["币安人生_USDT_PERP", 0.7477, 0.7616, 0.77, 0.73, 361000, START], ...others],
  } };
}

test("shows Pionex prices, finds any pair and marks prices old when updates stop", async ({ page }) => {
  let failing = false;
  let time = START;
  await useRelay(page, () => (failing ? { status: 503, json: { error: "PIONEX_HTTP_429" } } : prices(time)));
  await page.goto("./");
  const panel = page.locator("#live-market");
  const row = name => panel.getByRole("row").filter({ has: page.getByRole("rowheader", { name, exact: true }) });
  await expect(panel.getByRole("status")).toHaveText("即時");
  await expect(row("BTC")).toContainText("45,531.24");
  await expect(row("BTC")).toContainText("+1.18%");
  await expect(row("币安人生")).toContainText("−1.83%");
  await expect(row("PEPE")).toContainText("0.0000071234");
  await expect(panel.locator("tbody tr")).toHaveCount(10);
  await expect(panel.locator("tbody th").first()).toHaveText("BTC");
  await expect(panel.locator(".live-market-count")).toHaveText("顯示 10／23 個，依 24 小時成交額排序。");
  await expect(panel.locator(".live-market-time")).toContainText("Pionex 資料時間：12/22 17:00:00（台北）");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);

  await panel.getByRole("button", { name: "顯示全部 23 個" }).click();
  await expect(panel.locator("tbody tr")).toHaveCount(23);
  await panel.getByRole("searchbox").fill("c19");
  await expect(panel.locator("tbody th")).toHaveText(["C19"]);
  await panel.getByRole("searchbox").fill("nothing");
  await expect(panel.locator(".live-market-count")).toHaveText("找不到這個幣種。");
  await panel.getByRole("searchbox").fill("");

  time += 10_000;
  await page.clock.runFor(10_500);
  await expect(panel.locator(".live-market-time")).toContainText("17:00:10");
  failing = true;
  await page.clock.runFor(10_500);
  await page.clock.runFor(35_000);
  await expect(panel).toHaveClass(/is-old/);
  await expect(panel.getByRole("status")).not.toHaveText("即時");
  await expect(panel.locator(".live-market-time")).toHaveText("上面是舊價格，停在 12/22 17:00:10（台北）。");
  await expect(row("BTC")).toContainText("45,531.24");
});

test("shows no price when the relay never answers", async ({ page }) => {
  await useRelay(page, () => ({ status: 503, json: { error: "PIONEX_UNREACHABLE" } }));
  await page.goto("./");
  const panel = page.locator("#live-market");
  for (let i = 0; i < 8; i += 1) await page.clock.runFor(5_000);
  await expect(panel.getByRole("status")).toHaveText("連不上 Pionex");
  await expect(panel.locator(".live-market-time")).toHaveText("還沒有收到價格。");
  await expect(panel.locator("tbody tr")).toHaveCount(0);
});
