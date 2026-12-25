const { test, expect } = require("@playwright/test");
const { TABLE, FIT, NONE, UNTESTED } = require("./strategy-fit.fixture.cjs");

const HOUR = 3_600_000;
const now = Date.now();
const closed = Math.floor(now / HOUR) * HOUR;
const wait = { status: "WAIT", reason: "NO_SETUP", bars: 499, barCloseMs: closed, situation: UNTESTED.situation, fit: UNTESTED };
const long = {
  status: "PLAN", strategy: "volume-thrust", direction: "LONG", entry: 100, stop: 95, target: 110,
  rewardRisk: 2, barsAgo: 2, bars: 499, barCloseMs: closed, situation: FIT.situation, fit: FIT,
};
const short = { ...long, strategy: "fade", direction: "SHORT", stop: 105, target: 90, situation: "DOWN_ACTIVE" };
const none = { ...wait, reason: "NONE_FITS", situation: NONE.situation, fit: NONE };
// The router finds a shape of the chart. No strategy was tested there.
const { strategy, barsAgo, ...shape } = { ...long, family: "BREAKOUT", fit: { ...UNTESTED, situation: FIT.situation } };
const coin = (id, plans, extra = {}) => ({
  id, file: id, symbol: `${id}_USDT_PERP`, market: "PERP", class: "crypto", price: 101,
  open24h: 100, amount24h: 5, spreadBps: 1.2, plans: { "1H": wait, "4H": wait, "1D": wait, "1W": wait, ...plans }, ...extra,
});
const COINS = [
  coin("BTC", { "4H": long, "1D": { ...short, stop: 100.5 }, "1W": { status: "SHORT_HISTORY", bars: 120, barCloseMs: closed } }),
  coin("ETH", { "4H": short }),
  coin("NVDAX", { "4H": shape }, { class: "stock" }),
  coin("QUIET", Object.fromEntries(["1H", "4H", "1D", "1W"].map(period => [period, { status: "NO_DATA", bars: 0, barCloseMs: null }])), { market: "SPOT", price: null, open24h: null, spreadBps: null }),
];
const INDEX = {
  schema: "qookey-coin-plans-v0.1", authority: false, mode: "RESEARCH_DISPLAY_ONLY", status: "READY",
  source: "PIONEX_PUBLIC", generatedAtMs: now - 60_000, pricesAtMs: now - 120_000, coins: COINS,
  safetyBoundary: { strategyValidated: false, realMoneyOrderAuthorized: false },
};

const facts = {
  bias: "LONG_BIAS", ema20: 99, ema50: 98, ema200: 97, ema20SlopeAtr: .2, macdHistogram: 1.2,
  rsi14: 63.2, bollingerPosition: .9, volumeRatio: 1.4, atrFraction: .02, structure: "UP",
};
function detail(id) {
  const candles = Array.from({ length: 90 }, (_, index) => {
    const open = 95 + Math.sin(index / 5) * 3;
    return [closed - (90 - index) * HOUR, open, open + 2, open - 2, open + (index % 2 ? 1 : -1)];
  });
  const line = candles.map(candle => candle[1]);
  const periods = Object.fromEntries(Object.entries([...COINS, coin("NONE", { "4H": none, "1D": { ...none, reason: "NO_SIGNAL", strategy: "volume-thrust", situation: "UP_QUIET", fit: { ...FIT, signals: [] } } })].find(item => item.id === id).plans)
    .map(([period, plan]) => [period, plan.status === "NO_DATA" ? plan : {
      ...plan, candles, ema20: line, ema50: line.map((value, index) => (index < 10 ? null : value - 1)),
      ...(plan.status === "SHORT_HISTORY" ? {} : { facts, range: { high: 104, low: 92 }, ...(plan.family ? { alsoMatches: ["MOMENTUM"] } : {}) }),
    }]));
  return { schema: INDEX.schema, id, periods };
}

async function open(page, index = INDEX) {
  await page.route("**/data/coin-plans/*.json", route => {
    const name = new URL(route.request().url()).pathname.split("/").at(-1).replace(".json", "");
    // The overview's coin table reads its own files.
    if (["market", "binance"].includes(name)) return route.fallback();
    return route.fulfill({ json: name === "index" ? index : detail(name) });
  });
  await page.route("**/data/strategy-fit.json", route => route.fulfill({ json: TABLE }));
  await page.route("**/data/strategy.json", route => route.fulfill({ json: { qualification: { records: [
    { strategyId: "BREAKOUT", latest: true, research: { state: "REJECTED", reason: "驗證年度未過關", evaluatedOn: "2026-12-22" } },
  ] } } }));
  await page.goto("./#plans");
}

const row = (page, id) => page.locator(`.plan-row[data-coin="${id}"]`);
const period = (page, name) => page.locator("#plan-periods button", { hasText: name });

test("a coin names its situation, the strategy that fits and the levels of its plan", async ({ page }) => {
  await open(page);
  await expect(page.locator("#page-title")).toHaveText("交易方案");
  const opening = page.locator('[data-opening="plans"]');
  await expect(opening.getByRole("heading")).toHaveText("眼前這個狀況，適合哪個策略。");
  await expect(opening.locator(".opening-list dd")).toHaveText(["4 個", "BTC、ETH", "12 種裡有 2 種"]);
  await expect(page.locator("#plan-status")).toContainText("1 個幣種沒有 K 線。");
  const panel = page.locator("#plan-detail");
  await expect(panel).toContainText("BTC / USDT");
  await expect(page.locator("#plan-detail-heading")).toHaveText("BTC 的方案");
  await expect(panel.locator(".plan-now")).toHaveText("4H · ▲ 做多 · 放量上漲");
  await expect(panel.locator(".plan-judgement p")).toHaveText("眼前狀況是多頭排列、波動比平常小。適合的是「放量上漲」：過去 1,800 筆交易，扣掉成本後平均每筆 +0.12R。訊號出現在 2 根 K 線前，那時的進場價是 100，現在才進場和測試的條件不同。");
  await expect(panel.locator(".plan-figures")).toContainText("95-5.00%");
  await expect(panel.locator(".plan-figures")).toContainText("110+10.0%");
  await expect(panel.locator("rect.body")).toHaveCount(90);
  await expect(panel.locator(".plan-level")).toHaveText(["目標 110", "進場 100", "停損 95"]);
  // What fits comes first, although another strategy has a higher average of a few trades.
  await expect(panel.locator(".fit-table tbody tr")).toHaveText([
    "放量上漲2 根 K 線前出現做多訊號：進場 100、停損 95、目標 1101,800 筆+0.12R合格",
    "假突破做空40 筆+0.20R次數太少", "突破2,400 筆−0.08R平均虧錢"]);
  await expect(panel).toContainText("沒有策略通過驗證");
  await panel.locator(".fit-more summary").click();
  await expect(panel.locator(".fit-more thead")).toContainText("2023/08 起2024/08 起");
  await expect(panel.locator(".fit-more tbody tr").first()).toContainText("+0.31R（14 筆）");
  await expect(panel.locator(".fit-more tbody tr").last()).toContainText("有一年虧錢、分不出是不是運氣");

  await panel.locator(".plan-chart-plot").focus();
  const latest = await panel.locator(".plan-chart-readout").textContent();
  await page.keyboard.press("ArrowLeft");
  await expect(panel.locator(".plan-chart-readout")).not.toHaveText(latest);
});

const NOTHING_FITS = coin("NONE", { "4H": none, "1D": { ...none, reason: "NO_SIGNAL", strategy: "volume-thrust", situation: FIT.situation } });

test("where nothing fits, the page says so and names what came closest", async ({ page }) => {
  await open(page, { ...INDEX, coins: [NOTHING_FITS, ...COINS] });
  const panel = page.locator("#plan-detail");
  await row(page, "NONE").click();
  await expect(panel.locator(".plan-now")).toHaveText("4H · 先不要交易");
  await expect(panel.locator(".plan-judgement p")).toHaveText("眼前狀況是空頭排列、波動比平常大。測試過的 3 個策略，在這種狀況下都不合格，先不要交易。最接近的是「放量上漲」：過去 900 筆交易，扣掉成本後平均每筆 +0.03R，但分不出是不是運氣。");
  await expect(panel.locator(".fit-table tr.chosen")).toHaveCount(0);
  await expect(panel.locator(".fit-table tbody tr").first()).toHaveText("放量上漲900 筆+0.03R不合格最接近");
  await expect(panel.locator(".fit-table tbody tr").last()).toContainText("剛出現做多訊號");
  await expect(panel.locator(".plan-figures")).toHaveCount(0);
  await expect(row(page, "NONE").locator(".plan-row-state")).toHaveText("空頭排列、波動比平常大");
  await expect(row(page, "NONE").locator(".plan-chip")).toHaveText(["1H", "4H▼", "1D▲", "1W"]);
  await period(page, "1D").click();
  await expect(panel.locator(".plan-now")).toHaveText("1D · 等訊號");
  await expect(panel.locator(".plan-judgement")).toContainText("現在還沒有進場訊號，先等。");
});

test("where no strategy was tested, the shape of the chart is no plan", async ({ page }) => {
  await open(page);
  await page.getByRole("button", { name: "股票與商品", exact: true }).click();
  const panel = page.locator("#plan-detail");
  await row(page, "NVDAX").click();
  await expect(panel.locator(".plan-now")).toHaveText("4H · 線圖偏多，未測試");
  await expect(panel.locator(".plan-judgement")).toContainText("這裡沒有測試過任何策略，先不要交易。線圖目前符合「突破」的條件，以下價位只供參考。歷史驗證不合格（2026-12-22）：驗證年度未過關。");
  await expect(panel).toContainText("同時符合：動能");
  await expect(panel.locator(".fit-table")).toHaveCount(0);
  await expect(period(page, "4H")).toHaveAttribute("aria-label", "4 小時：多頭排列 1、空頭排列 0、方向不明 0，有合格方案 0");
  await expect(page.locator("#plan-examples")).toHaveText("目前沒有");
  await page.locator("#plan-only").check();
  await expect(page.locator("#plan-count")).toHaveText("目前沒有幣種有合格的方案。");
});

test("without a readable comparison the plan still waits", async ({ page }) => {
  await open(page, { ...INDEX, coins: [NOTHING_FITS] });
  await page.route("**/data/strategy-fit.json", route => route.fulfill({ json: { ...TABLE, authority: true } }));
  await page.reload();
  await row(page, "NONE").click();
  await expect(page.locator("#plan-detail .plan-judgement")).toContainText("測試過的策略在這種狀況下都不合格，先不要交易。");
  await expect(page.locator("#plan-detail .fit-table")).toHaveCount(0);
});

test("the period switch changes the list, the counts and the open coin", async ({ page }) => {
  await open(page);
  await expect(period(page, "4H")).toHaveAttribute("aria-label", "4 小時：多頭排列 1、空頭排列 1、方向不明 0，有合格方案 2");
  await period(page, "1D").click();
  await expect(period(page, "1D")).toHaveAttribute("aria-pressed", "true");
  // The price has already passed this stop, so the plan is over and is not counted.
  await expect(row(page, "BTC")).toContainText("做空 · 假突破做空（已結束）");
  await expect(page.locator("#plan-detail .plan-position")).toContainText("現價已越過停損，這個方案已結束");
  await expect(period(page, "1D")).toHaveAttribute("aria-label", /有合格方案 0$/);
  await period(page, "1H").click();
  await expect(page.locator("#plan-detail")).toContainText("這裡沒有測試過任何策略，先不要交易。");
  await expect(page.locator("#plan-detail")).toContainText("收盤突破 104 或跌破 92");
  await expect(page.locator("#plan-detail .plan-level")).toHaveText(["突破 104", "跌破 92"]);
  await period(page, "1W").click();
  await expect(page.locator("#plan-detail")).toContainText("目前只有 120 根");
});

test("coins can be filtered and searched, and a missing market is named", async ({ page }) => {
  await open(page);
  await expect(page.locator("#plan-list .plan-row")).toHaveCount(3);
  await page.locator("#plan-only").check();
  await expect(page.locator("#plan-list .plan-row")).toHaveCount(2);
  await page.locator("#plan-only").uncheck();
  await page.getByRole("button", { name: "股票與商品", exact: true }).click();
  await expect(page.locator("#plan-list .plan-row")).toHaveCount(1);
  // A search looks at every class.
  await page.locator("#plan-search").fill("quiet");
  await expect(page.locator("#plan-list .plan-row")).toHaveCount(1);
  await row(page, "QUIET").click();
  await expect(page.locator("#plan-detail")).toContainText("目前沒有提供 K 線");
  await page.locator("#plan-search").fill("zzz");
  await expect(page.locator("#plan-count")).toHaveText("找不到符合的幣種。");
});

for (const [name, index] of [
  ["not built yet", { ...INDEX, status: "NOT_BUILT", coins: [] }],
  ["claiming authority", { ...INDEX, safetyBoundary: { realMoneyOrderAuthorized: true } }],
]) {
  test(`data ${name} shows no plan`, async ({ page }) => {
    await open(page, index);
    await expect(page.locator("#plan-status")).toContainText("還沒有可以顯示的方案");
    await expect(page.locator("#plan-body")).toBeHidden();
  });
}

test("the page opens on a period that has plans until one is chosen", async ({ page }) => {
  const held = { status: "WAIT", reason: "REGIME_UNAVAILABLE", bars: 499, barCloseMs: closed };
  const coins = [
    coin("BTC", { "1H": held, "4H": held, "1D": short }),
    coin("NVDAX", { "1H": long }, { class: "stock" }),
  ];
  await open(page, { ...INDEX, coins });
  await expect(period(page, "1D")).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "股票與商品", exact: true }).click();
  await expect(period(page, "1H")).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#plan-status")).toContainText("1H 有 1 個幣種因市場狀態資料過期");
  await period(page, "4H").click();
  await page.locator("#plan-filter").getByRole("button", { name: "加密貨幣" }).click();
  await expect(period(page, "4H")).toHaveAttribute("aria-pressed", "true");
});

test("old data says how old it is", async ({ page }) => {
  await open(page, { ...INDEX, generatedAtMs: now - 9.5 * HOUR });
  await expect(page.locator("#plan-status")).toContainText("資料已經 9 小時沒有更新");
});

test("plans fit narrow and wide screens", async ({ page }) => {
  await open(page);
  for (const width of [320, 390, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(page.locator("#plan-detail rect.body")).toHaveCount(90);
    const overflow = await page.evaluate(() =>
      document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `${width}px`).toBeLessThanOrEqual(1);
  }
});

test("the plan shows where the price stands and follows live trades", async ({ page }) => {
  const followed = new Set();
  let relay;
  await page.routeWebSocket(/\.workers\.dev\/v2\/pionex\/stream$/, socket => {
    relay = socket;
    socket.onMessage(text => {
      const { op, symbol } = JSON.parse(text);
      if (op === "SUBSCRIBE") followed.add(symbol);
    });
  });
  const trade = (symbol, price) => relay.send(JSON.stringify({ topic: "TRADE", symbol,
    data: [{ symbol, tradeId: "1", price: String(price), size: "1", side: "BUY", timestamp: Date.now() }] }));
  await open(page);
  const panel = page.locator("#plan-detail");
  const position = panel.locator(".plan-position p");
  await expect(position).toHaveText("現價比進場價高 1.00%，還在進場價附近。");
  await expect(panel.locator(".plan-coin small")).toHaveText(/^每小時更新 \d\d\/\d\d \d\d:\d\d$/);
  await expect(row(page, "BTC").locator(".plan-row-state")).toHaveText("做多 · 放量上漲 · 離進場 +1.00%");
  await expect(row(page, "ETH").locator(".plan-row-state")).toHaveText("做空 · 假突破做空 · 離進場 +1.00%");

  // The open coin and the rows on the screen share the one connection of the site.
  await position.scrollIntoViewIfNeeded();
  await expect.poll(() => followed.has("BTC_USDT_PERP")).toBe(true);
  expect(followed.has("NVDAX_USDT_PERP")).toBe(false);
  trade("BTC_USDT_PERP", 106);
  await expect(position).toHaveText("現價比進場價高 6.00%，往目標走了 60%。以現價計算，報酬／風險只剩 0.4 倍。");
  await expect(panel.locator(".plan-coin strong")).toHaveText("106");
  await expect(panel.locator(".plan-coin small")).toHaveText(/^即時成交 \d\d:\d\d:\d\d$/);
  await expect(panel.locator(".plan-now-line")).toHaveText("現價 106");
  await expect(row(page, "BTC")).toContainText("106+6.00%");
  trade("BTC_USDT_PERP", 97);
  await expect(position).toHaveText("現價比進場價低 3.00%，往停損走了 60%。");
  await expect(period(page, "4H")).toHaveAttribute("aria-label", /有合格方案 2$/);
  trade("BTC_USDT_PERP", 94);
  await expect(position).toHaveText("現價已越過停損，這個方案已結束，不要追價。");
  await expect(panel.locator(".plan-now")).toHaveText("4H · × 做多 · 放量上漲（已結束）");
  await expect(period(page, "4H")).toHaveAttribute("aria-label", /有合格方案 1$/);
});

test("an address opens the plan of one coin", async ({ page }) => {
  await open(page);
  await page.evaluate(() => { window.location.hash = "#plans/NVDAX"; });
  const heading = page.locator("#plan-detail-heading");
  await expect(heading).toHaveText("NVDAX 的方案");
  // The plan stands at the top of the screen, on a phone too.
  await expect.poll(async () => Math.round((await heading.boundingBox()).y)).toBeLessThan(60);
  await expect(row(page, "NVDAX")).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator('#plan-filter [aria-pressed="true"]')).toHaveText("股票與商品");
  await page.locator('#plan-filter [data-kind="crypto"]').click();
  await row(page, "ETH").click();
  await expect(page).toHaveURL(/#plans\/ETH$/);
  await page.reload();
  await expect(heading).toHaveText("ETH 的方案");
  // A period without a plan gives way to one that has a plan for this coin.
  await expect(page.locator("#plan-detail .plan-now")).toContainText("4H · ▼ 做空");
  await page.evaluate(() => { window.location.hash = "#plans/NOPE%"; });
  await expect(page.locator("#view-plans")).toBeVisible();
  await expect(heading).toHaveText("ETH 的方案");
});
