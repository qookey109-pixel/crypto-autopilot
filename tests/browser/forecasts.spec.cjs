const { test, expect } = require("@playwright/test");

const HOUR = 3_600_000;
const START = Date.parse("2026-07-31T00:00:00Z");
const horizons = (errors, coverage) => [1, 6, 24].map((hours, index) => ({
  hours, errorVsUnchangedPct: errors[index], failedPct: 0, passed: errors[index] < -3,
  coveragePct: coverage, rangePassed: coverage === null ? null : false,
}));
// Made-up numbers that only exercise the page. They are marked as sample data.
const SAMPLE = {
  schema: "qookey-forecast-trial-projection-v0.1", authority: false, mode: "RESEARCH_DISPLAY_ONLY",
  synthetic: true, safetyBoundary: { modelPromoted: false }, status: "READY",
  outcome: "NO_MODEL_BEATS_THE_BASELINE", ensembleUsed: false, forecastsPerModel: 588,
  firstForecastMs: START, lastPriceMs: START + 24 * HOUR, symbols: ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
  provider: "範例", runUrl: "https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/1",
  models: [
    { name: "TimesFM 2.5", horizons: horizons([1.2, -0.4, 2.1], 78.4) },
    { name: "Kronos mini", horizons: horizons([20.5, 9, null], null) },
  ],
  charts: [["BTCUSDT", 100_000], ["ETHUSDT", 3_000], ["SOLUSDT", 150]].map(([symbol, base]) => ({
    model: "TimesFM 2.5", symbol, forecastStartMs: START, dataUntilMs: START, expired: true, scored: true,
    forecastErrorPct: 0.61, unchangedErrorPct: 0.72,
    history: Array.from({ length: 72 }, (_, i) => [START - (71 - i) * HOUR, base * (1 + 0.01 * Math.sin(i / 7))]),
    forecast: Array.from({ length: 24 }, (_, i) => [START + (i + 1) * HOUR,
      base * (1 - 0.008 * Math.sin(i / 5)), base * (1 - 0.0002 * i), base * (0.997 - 0.0005 * i), base * (1.003 + 0.0004 * i)]),
  })),
};

async function open(page, data) {
  await page.route("**/data/forecasts.json", route => route.fulfill({ json: data }));
  await page.goto("./#forecasts");
  return page.locator("#view-forecasts");
}

test("compares forecasts with an unchanged price and marks sample data", async ({ page }, testInfo) => {
  const view = await open(page, SAMPLE);
  await expect(view.locator("#forecast-sample")).toBeVisible();
  await expect(view.locator("#forecast-status")).toHaveText("兩個模型都沒有穩定贏過「假設價格不變」，所以不會用在交易上。");
  await expect(view.getByText("研究用，不影響模擬交易")).toBeVisible();
  const rows = view.locator("#forecast-table tr");
  await expect(rows).toHaveCount(6);
  await expect(rows.nth(0)).toContainText("+1.2%");
  await expect(rows.nth(1)).toContainText("−0.4%");
  await expect(rows.nth(5)).toContainText("—");
  const charts = view.locator("#forecast-charts .line-chart");
  await expect(charts).toHaveCount(3);
  // The forecast starts three quarters of the way along, after 72 hours of history.
  const starts = await charts.first().evaluate(chart => ["line", "reference", "band"].map(name =>
    Number(chart.querySelector(`path.${name}`).getAttribute("d").match(/^M([\d.]+)/)[1])));
  expect(starts[0]).toBe(0);
  expect(starts[1]).toBeCloseTo(7200 / 95, 1);
  expect(starts[2]).toBeCloseTo(7200 / 95, 1);
  await expect(charts.first().locator(".line-chart-readout")).toContainText("預測 99,540");
  await charts.first().locator(".line-chart-plot").focus();
  for (let i = 0; i < 24; i += 1) await page.keyboard.press("ArrowLeft");
  await expect(charts.first().locator(".line-chart-readout")).toContainText("預測開始前");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await testInfo.attach("forecasts", { body: await view.screenshot(), contentType: "image/png" });
});

test("shows no numbers before a result exists or when the data is not read-only", async ({ page }) => {
  const view = await open(page, { ...SAMPLE, status: "WAITING_RESULT", charts: undefined, models: undefined });
  await expect(view.locator("#forecast-status")).toHaveText("真實價格的比較還沒有結果，完成後會顯示在這裡。");
  await expect(view.locator("#forecast-result")).toBeHidden();
  // The newest route wins. Removing the first one would stop the interception while the page
  // still loads its other files, and one of those requests could then hang.
  await page.route("**/data/forecasts.json", route => route.fulfill({
    json: { ...SAMPLE, safetyBoundary: { modelPromoted: true } } }));
  await page.locator("#refresh-button").click();
  await expect(view.locator("#forecast-status")).toHaveText("目前讀不到可以核對的預測結果。");
  await expect(view.locator("#forecast-result")).toBeHidden();
});
