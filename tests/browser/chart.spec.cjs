const { test, expect } = require("@playwright/test");
const { TABLE, NONE } = require("./strategy-fit.fixture.cjs");

const HOUR = 3_600_000;
const STEPS = { "15M": HOUR / 4, "1H": HOUR, "4H": 4 * HOUR, "1D": 24 * HOUR, "1W": 168 * HOUR };
const now = Date.now();
const coin = (id, extra = {}) => ({
  id, file: id, symbol: `${id}_USDT_PERP`, market: "PERP", class: "crypto", price: 101.5, open24h: 100, spot: null,
  amount24h: 5, spreadBps: 1, plans: Object.fromEntries(Object.keys(STEPS).map(period => [period, { status: "WAIT", reason: "NO_SETUP" }])),
  charts: Object.keys(STEPS), ...extra,
});
const INDEX = {
  schema: "qookey-coin-plans-v0.1", authority: false, mode: "RESEARCH_DISPLAY_ONLY", status: "READY",
  source: "PIONEX_PUBLIC", generatedAtMs: now - 60_000, pricesAtMs: now - 120_000,
  coins: [coin("BTC"), coin("ETH"), coin("NEW", { charts: [] }), coin("牛来", { file: "u-725b-6765" })],
  safetyBoundary: { realMoneyOrderAuthorized: false },
};
// A slow wave, so the averages, bands and counts all have something to draw.
const prices = Array.from({ length: 300 }, (_, index) => {
  const open = 100 + Math.sin(index / 9) * 5;
  const close = 100 + Math.sin((index + 1) / 9) * 5;
  return [open, Math.max(open, close) + 1, Math.min(open, close) - 1, close].map(value => Number(value.toFixed(2)));
});

const answered = new WeakSet();

async function open(page, address = "#chart/BTC", coins = INDEX.coins) {
  await page.route("**/data/coin-plans/**", route => {
    const name = decodeURIComponent(new URL(route.request().url()).pathname.split("/coin-plans/")[1]).replace(".json", "");
    if (name === "market") return route.fallback();
    if (name === "index") return route.fulfill({ json: { ...INDEX, coins } });
    const [, file, spot, period] = name.match(/^bars\/(.+?)-(SPOT-)?(\w+)$/) ?? [];
    if (file && file !== "NEW") {
      const step = STEPS[period];
      return route.fulfill({ json: {
        schema: "qookey-coin-bars-v0.1", authority: false, source: "PIONEX_PUBLIC", id: file, period, stepMs: step,
        startMs: Math.floor(now / step) * step - 300 * step, bars: prices.map(row => [...row.map(price => (spot ? price + 0.5 : price)), 10]),
      } });
    }
    if (name === "NEW") {
      const candles = prices.slice(0, 90).map((row, index) => [now - (90 - index) * 4 * HOUR, ...row]);
      return route.fulfill({ json: { schema: INDEX.schema, id: "NEW", periods: { "4H": { status: "SHORT_HISTORY", candles } } } });
    }
    if (name === "FIT") {
      const waits = { status: "WAIT", reason: "NONE_FITS", fit: NONE };
      return route.fulfill({ json: { schema: INDEX.schema, id: "FIT", periods: { "4H": waits, "1W": { status: "SHORT_HISTORY", bars: 90 } } } });
    }
    return route.fulfill({ status: 404, body: "" });
  });
  await page.route("**/data/strategy-fit.json", route => route.fulfill({ json: TABLE }));
  // Binance has no coin here unless the test calls binance() first.
  if (!answered.has(page)) await binance(page, { status: 400 });
  await page.goto(`./${address}`);
}
// Binance answers with a page of bars that ends now, and sends what the test asks it to.
async function binance(page, { price = 102, status = 200, slow = 0, since = 0 } = {}) {
  answered.add(page);
  const asked = [];
  const sockets = [];
  await page.route("https://data-api.binance.vision/**", async route => {
    const query = Object.fromEntries(new URL(route.request().url()).searchParams);
    asked.push(query);
    // A real answer takes a moment, and in it the reader can choose something else.
    if (slow) await new Promise(resolve => setTimeout(resolve, slow));
    if (status !== 200) return route.fulfill({ status, json: { code: -1121, msg: "Invalid symbol." } });
    const step = { "30m": HOUR / 2, "1h": HOUR, "4h": 4 * HOUR, "1d": 24 * HOUR, "3d": 72 * HOUR }[query.interval];
    // Three days at Binance begin one day after a multiple of three.
    const shift = query.interval === "3d" ? 24 * HOUR : 0;
    const last = Math.floor((Number(query.endTime) - shift) / step) * step + shift;
    const first = Math.max(last - 999 * step, Number(query.startTime ?? 0), since);
    const rows = [];
    for (let at = Math.ceil((first - shift) / step) * step + shift; at <= last; at += step) rows.push([at, `${price}`, `${price + 1}`, `${price - 1}`, `${price}`, "7", at + step - 1]);
    return route.fulfill({ json: rows });
  });
  await page.routeWebSocket("wss://data-stream.binance.vision/**", socket => { sockets.push(socket); });
  return { asked, sockets };
}
const last = page => page.evaluate(() => QookeyChart.chart.getDataList().at(-1));
const ready = page => expect(page.locator("#chart-source")).toContainText("收盤");
const lines = page => page.evaluate(() => JSON.parse(localStorage.getItem("qookey-chart-lines") ?? "{}"));
const drawn = page => page.evaluate(() => QookeyChart.chart.getOverlays({ groupId: "drawn" }).map(line => line.name));
const indicators = page => page.evaluate(() => QookeyChart.chart.getIndicators().map(item => item.name.replace("qookey-", "")).sort());
// Clicks at shares of the canvas, inside the candle area.
async function place(page, ...points) {
  const box = await page.locator("#chart-canvas").boundingBox();
  for (const [across, down] of points) {
    await page.mouse.move(box.x + box.width * across, box.y + box.height * down, { steps: 3 });
    await page.mouse.click(box.x + box.width * across, box.y + box.height * down);
  }
}

test("the chart has its own page and opens a coin from the address", async ({ page }) => {
  const problems = [];
  page.on("pageerror", error => problems.push(error.message));
  page.on("console", message => { if (/Content Security Policy/.test(message.text())) problems.push(message.text()); });
  await open(page, `#chart/${encodeURIComponent("牛来")}`);
  await ready(page);
  await expect(page.locator("#page-title")).toHaveText("K 線圖");
  await expect(page.locator("#chart-heading")).toHaveText("牛来 / USDT");
  await expect(page.locator("#chart-price")).toHaveText("101.50");
  await page.locator("#chart-coin").fill("et");
  await page.locator("#chart-coin").press("Enter");
  await expect(page.locator("#chart-heading")).toHaveText("ETH / USDT");
  await expect(page).toHaveURL(/#chart\/ETH$/);
  await page.locator("#chart-coin").fill("nothing");
  await page.locator("#chart-coin").press("Enter");
  await expect(page.locator("#chart-message")).toHaveText("找不到這個幣種。");
  expect(problems).toEqual([]);
});

test("indicators, their numbers, the scale and the period stay after a reload", async ({ page }) => {
  await open(page);
  await ready(page);
  expect(await indicators(page)).toEqual(["boll", "ema", "rsi", "volume"]);
  await page.locator("summary", { hasText: "指標" }).click();
  for (const name of ["MACD", "九轉", "布林通道"]) await page.locator("#chart-indicators label", { hasText: name }).click();
  await page.getByLabel("EMA 均線 第 1 個數字").fill("12");
  await page.getByLabel("EMA 均線 第 1 個數字").blur();
  await page.getByLabel("RSI 第 1 個數字").fill("0");
  await page.getByLabel("RSI 第 1 個數字").blur();
  await expect(page.getByLabel("RSI 第 1 個數字")).toHaveValue("14");
  await page.keyboard.press("Escape");
  await expect(page.locator("#chart-indicators")).toBeHidden();
  await page.locator("#chart-type").selectOption("ohlc");
  await page.locator("#chart-log").click();
  await page.locator('[data-period="3D"]').click();
  await expect(page.locator("#chart-source")).toContainText("（三日線）");
  await page.reload();
  await ready(page);
  expect(await indicators(page)).toEqual(["ema", "macd", "nine", "rsi", "volume"]);
  expect(await page.evaluate(() => QookeyChart.chart.getIndicators({ name: "qookey-ema" })[0].calcParams)).toEqual([12, 50, 200]);
  await expect(page.locator("#chart-log")).toHaveAttribute("aria-pressed", "true");
  expect(await page.evaluate(() => QookeyChart.chart.getStyles().candle.type)).toBe("ohlc");
  await expect(page.locator('[data-period="3D"]')).toHaveAttribute("aria-pressed", "true");
  // 300 daily bars and the open day are 101 or 102 groups of three, open ones included.
  expect(await page.evaluate(() => QookeyChart.chart.getDataList().length)).toBeGreaterThanOrEqual(99);
});

test("a drawn line stays with its coin, also after a reload and on another period", async ({ page }) => {
  await open(page);
  await ready(page);
  await page.locator('[data-tool="segment"]').click();
  await expect(page.locator("#chart-message")).toContainText("點 2 個位置");
  await place(page, [.2, .2], [.5, .35]);
  await expect(page.locator("#chart-message")).toBeHidden();
  await page.locator('[data-tool="qookeyFibonacci"]').click();
  await place(page, [.3, .4], [.6, .15]);
  await page.locator('[data-tool="horizontalStraightLine"]').click();
  await place(page, [.5, .3]);
  expect((await lines(page)).BTC.map(line => [line.name, line.points.length])).toEqual([
    ["segment", 2], ["qookeyFibonacci", 2], ["horizontalStraightLine", 1]]);

  const before = await lines(page);
  await page.locator('[data-period="1D"]').click();
  await ready(page);
  expect(await drawn(page)).toHaveLength(3);
  await page.locator("#chart-coin").fill("ETH");
  await page.locator("#chart-coin").press("Enter");
  await expect(page.locator("#chart-heading")).toHaveText("ETH / USDT");
  await expect.poll(() => drawn(page)).toEqual([]);
  await page.goto("./#chart/BTC");
  await page.reload();
  await ready(page);
  await expect.poll(() => drawn(page)).toHaveLength(3);
  expect(await lines(page)).toEqual(before);
});

test("lines can be cancelled, deleted, cleared and brought back", async ({ page }) => {
  await open(page);
  await ready(page);
  await page.locator('[data-tool="rayLine"]').click();
  await place(page, [.2, .2]);
  await page.keyboard.press("Escape");
  expect(await drawn(page)).toEqual([]);
  for (const height of [.2, .35]) {
    await page.locator('[data-tool="horizontalStraightLine"]').click();
    await place(page, [.4, height]);
  }
  await place(page, [.6, .2]);
  await page.locator("#chart-delete").click();
  expect((await lines(page)).BTC).toHaveLength(1);
  await expect(page.locator("#chart-delete")).toBeDisabled();
  await page.locator("#chart-clear").click();
  expect(await lines(page)).toEqual({});
  await page.locator("#chart-undo").click();
  expect((await lines(page)).BTC).toHaveLength(1);
  await page.keyboard.press("Control+z");
  expect((await lines(page)).BTC).toHaveLength(2);
  await page.keyboard.press("Control+Shift+z");
  expect((await lines(page)).BTC).toHaveLength(1);
  await page.locator("#chart-redo").click();
  expect(await lines(page)).toEqual({});
  await expect(page.locator("#chart-redo")).toBeDisabled();
});

test("a coin without a chart file shows the bars of its plan, and says when there are none", async ({ page }) => {
  const asked = [];
  page.on("request", request => { if (request.url().includes("/bars/")) asked.push(request.url()); });
  await open(page, "#chart/NEW");
  await ready(page);
  expect(asked).toEqual([]);
  await expect(page.locator("#chart-source")).toContainText("先顯示最近 90 根");
  await page.locator('[data-period="1W"]').click();
  await expect(page.locator("#chart-empty")).toHaveText("Pionex 沒有提供 NEW 的週線 K 線。");
});

test("the plan of the period stands beside the chart and its prices are drawn until it ends", async ({ page }) => {
  const plan = { status: "PLAN", direction: "LONG", family: "BREAKOUT", strategy: "volume-thrust", entry: 101, stop: 90, target: 123, rewardRisk: 2, barCloseMs: now - 5 * 4 * HOUR };
  await open(page, "#chart/BTC", [coin("BTC", { plans: { ...coin("BTC").plans, "4H": plan } }),
    coin("ETH", { price: 124, plans: { ...coin("ETH").plans, "4H": plan } })]);
  await ready(page);
  const planDrawn = async () => (await indicators(page)).includes("plan");
  const side = page.locator("#chart-plan");
  await expect(side).toContainText("做多 · 放量上漲");
  await expect(side).toContainText("123");
  expect(await planDrawn()).toBe(true);
  // The axis leaves room for the target, far above the candles.
  const top = await page.evaluate(() => QookeyChart.chart.convertToPixel([{ value: 123 }], { paneId: "candle_pane" })[0].y);
  expect(top).toBeGreaterThan(0);
  const toggle = page.locator("#chart-plan-lines");
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-pressed", "false");
  expect(await planDrawn()).toBe(false);
  await toggle.click();
  expect(await planDrawn()).toBe(true);
  await page.locator("summary", { hasText: "指標" }).click();
  await page.locator('[data-indicator="macd"]').click();
  await page.keyboard.press("Escape");
  expect(await planDrawn()).toBe(true);
  await page.locator('[data-period="1D"]').click();
  await expect(side).toContainText("觀望");
  expect(await planDrawn()).toBe(false);
  await page.locator('[data-period="3D"]').click();
  await expect(side).toContainText("三日線沒有交易方案");
  await page.locator('[data-period="4H"]').click();
  await expect(side).toContainText("做多 · 放量上漲");

  await page.evaluate(() => { window.location.hash = "#chart/ETH"; });
  await expect(side).toContainText("已結束");
  expect(await planDrawn()).toBe(false);
  await expect(toggle).toBeDisabled();
});

test("the chart says which strategy fits the situation of its coin", async ({ page }) => {
  const plan = { status: "PLAN", direction: "LONG", family: "BREAKOUT", entry: 101, stop: 90, target: 123, rewardRisk: 2, barCloseMs: now - 4 * HOUR };
  await open(page, "#chart/FIT", [coin("FIT"), coin("ETH", { plans: { ...coin("ETH").plans, "4H": plan } })]);
  await ready(page);
  const side = page.locator("#chart-plan");
  const best = page.locator("#chart-strategy-fit");
  await expect(side).toContainText("眼前狀況是空頭排列、波動比平常大。測試過的 3 個策略，在這種狀況下都不合格，先不要交易。");
  await expect(best.locator("tbody tr")).toHaveText([/放量上漲900 筆\+0\.03R/, /假突破做空次數太少40 筆\+0\.20R/, /突破2,400 筆−0\.08R/]);
  await expect(best).toContainText("這幾個都不合格");
  await page.locator('#chart-periods [data-period="1W"]').click();
  await expect(side).toContainText("目前只有 90 根");
  await expect(best).toBeEmpty();
  // The shape of the chart alone is not a tested strategy.
  await page.evaluate(() => { window.location.hash = "#chart/ETH"; });
  await page.locator('#chart-periods [data-period="4H"]').click();
  await expect(side).toContainText("線圖偏多，未測試");
  await expect(best).toBeEmpty();
});

test("broken saved settings and lines are ignored", async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem("qookey-chart", '{"period":"constructor","shown":["constructor","rsi"],"numbers":{"rsi":[-3]}}');
    localStorage.setItem("qookey-chart-lines", '{"BTC":[{"name":"constructor","points":[]},{"name":"segment","points":[{"timestamp":1}]},null]}');
  });
  await open(page);
  await ready(page);
  await expect(page.locator('[data-period="4H"]')).toHaveAttribute("aria-pressed", "true");
  expect(await indicators(page)).toEqual(["rsi"]);
  expect(await drawn(page)).toEqual([]);
});

test("a finger scrolls the page over the chart and moves the chart sideways", async ({ page, isMobile }) => {
  test.skip(!isMobile, "touch only");
  await open(page);
  await ready(page);
  await page.locator(".chart-plot").evaluate(stage => stage.scrollIntoView({ block: "start", behavior: "instant" }));
  const box = await page.locator("#chart-canvas").boundingBox();
  const touch = await page.context().newCDPSession(page);
  const x = Math.round(box.x + box.width / 2);
  let y = Math.round(box.y + 180);
  const send = (type, ...touchPoints) => touch.send("Input.dispatchTouchEvent", { type, touchPoints });
  const swipe = async (across, down) => {
    await send("touchStart", { x, y });
    for (let step = 1; step <= 10; step += 1) await send("touchMove", { x: x + across * step / 10, y: y + down * step / 10 });
    await send("touchEnd");
  };
  const [top, from] = await page.evaluate(() => [window.scrollY, QookeyChart.chart.getVisibleRange().from]);
  await swipe(0, 150);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeLessThan(top - 60);
  expect(await page.evaluate(() => QookeyChart.chart.getVisibleRange().from)).toBe(from);
  // The page glides on after the finger lifts. A touch during the glide only stops it.
  // Wait for scrollend (or 500ms with no scroll movement) so compositor inertia has finished.
  await page.evaluate(() => new Promise(done => {
    let last = window.scrollY;
    let timer;
    const finish = () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("scrollend", onEnd);
      clearTimeout(timer);
      requestAnimationFrame(() => requestAnimationFrame(done));
    };
    const reset = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (window.scrollY === last) finish();
        else { last = window.scrollY; reset(); }
      }, 500);
    };
    const onScroll = () => { last = window.scrollY; reset(); };
    const onEnd = () => finish();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("scrollend", onEnd, { once: true });
    reset();
  }));
  const settled = await page.locator("#chart-canvas").boundingBox();
  const safeTop = Math.max(settled.y, 0);
  const safeBottom = Math.min(settled.y + settled.height, await page.evaluate(() => window.innerHeight));
  y = Math.round((safeTop + safeBottom) / 2);
  await swipe(150, 0);
  await expect.poll(() => page.evaluate(() => QookeyChart.chart.getVisibleRange().from)).toBeLessThan(from);
});

test("a trading plan links to the chart of its coin", async ({ page }) => {
  await open(page, "#plans/ETH");
  await page.getByRole("link", { name: "在 K 線圖打開 ETH" }).click();
  await expect(page).toHaveURL(/#chart\/ETH$/);
  await ready(page);
  await expect(page.locator("#view-chart")).toHaveClass(/active/);
});

test("a new line is selected, and its colour, width and dashes stay with it", async ({ page }) => {
  await open(page);
  await ready(page);
  const bar = page.locator("#line-bar");
  await expect(bar).toBeHidden();
  await page.locator('[data-tool="segment"]').click();
  await place(page, [.2, .3], [.5, .45]);
  await bar.getByRole("button", { name: "紅色" }).click();
  await bar.getByRole("button", { name: "粗" }).click();
  await bar.getByRole("button", { name: "虛線" }).click();
  const style = { color: "red", size: 3, dashed: true };
  expect((await lines(page)).BTC[0].style).toEqual(style);
  await page.locator("#chart-undo").click();
  expect((await lines(page)).BTC[0].style).toEqual({ ...style, dashed: false });
  await page.locator("#chart-redo").click();
  await page.reload();
  await ready(page);
  await expect.poll(() => drawn(page)).toEqual(["segment"]);
  expect(await page.evaluate(() => QookeyChart.chart.getOverlays({ groupId: "drawn" })[0].styles.line)).toMatchObject({ size: 3, style: "dashed" });
  // Fibonacci has a colour for each level, so only the delete button is left.
  await page.locator('[data-tool="qookeyFibonacci"]').click();
  await place(page, [.3, .4], [.6, .2]);
  await expect(bar.getByRole("button")).toHaveText(["刪除"]);
  await bar.getByRole("button", { name: "刪除" }).click();
  await expect(bar).toBeHidden();
  expect(await drawn(page)).toEqual(["segment"]);
});

test("the row at the top has the figures of the last day", async ({ page }) => {
  // Without the market list the change comes from the prices of the plans, which this test sets.
  await page.route("**/data/coin-plans/market.json", route => route.fulfill({ status: 404, body: "" }));
  await open(page);
  await ready(page);
  // The waves of the last 24 hourly bars reach one above and below every close.
  const recent = prices.slice(-24);
  await expect(page.locator("#chart-facts")).toContainText("+1.50%");
  await expect(page.locator("#chart-facts")).toContainText(`24 小時最高${Math.max(...recent.map(bar => bar[1]))}`);
  await expect(page.locator("#chart-facts")).toContainText(`24 小時最低${Math.min(...recent.map(bar => bar[2]))}`);
  await expect(page.locator("#chart-kind")).toHaveText("派網永續合約 · 加密貨幣");
});

test("a range shows its bars, and typing a letter looks for a coin", async ({ page, isMobile }) => {
  await open(page);
  await ready(page);
  await page.locator('[data-range="3月"]').click();
  await expect(page.locator('[data-period="1D"]')).toHaveAttribute("aria-pressed", "true");
  const seen = () => page.evaluate(() => { const { chart } = QookeyChart; return chart.getDataList().length - chart.getVisibleRange().realFrom; });
  await expect.poll(async () => Math.abs(await seen() - 92)).toBeLessThan(6);
  await page.locator('[data-range="1年"]').click();
  await expect.poll(async () => Math.abs(await seen() - 300)).toBeLessThan(6);
  await page.locator('[data-range="1天"]').click();
  await expect.poll(async () => Math.abs(await seen() - 24)).toBeLessThan(4);
  test.skip(isMobile, "keyboard only");
  await page.keyboard.type("eth");
  await page.keyboard.press("Enter");
  await expect(page.locator("#chart-heading")).toHaveText("ETH / USDT");
  await page.keyboard.press("Alt+KeyH");
  await expect(page.locator('[data-tool="horizontalStraightLine"]')).toHaveAttribute("aria-pressed", "true");
});

test("starred coins stand first in the list, also after a reload", async ({ page }) => {
  await open(page);
  await ready(page);
  if (await page.locator("#chart-side").isHidden()) await page.locator("#chart-side-toggle").click();
  const names = page.locator("#chart-list b");
  await expect(names).toContainText(["BTC", "ETH", "NEW", "牛来"]);
  await page.getByRole("button", { name: "自選 NEW" }).click();
  await expect(names).toContainText(["NEW", "BTC", "ETH", "牛来"]);
  await page.reload();
  await ready(page);
  await expect(names).toContainText(["NEW", "BTC", "ETH", "牛来"]);
  await page.locator('[data-coin="ETH"] .coin-row-button').click();
  await expect(page.locator("#chart-heading")).toHaveText("ETH / USDT");
  await page.locator('[data-side="plan"]').click();
  await expect(page.locator("#chart-plan")).toContainText("觀望");
  await expect(page.locator("#chart-list")).toBeHidden();
});

test("the chart fills the screen on a computer and never widens the page", async ({ page, isMobile }) => {
  await open(page);
  await ready(page);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
  await expect(page.locator(".hero")).toBeHidden();
  if (isMobile) {
    // The ranges stay within reach of the chart, above the long list.
    const [tools, ranges, side] = await Promise.all(["#chart-tools", "#chart-ranges", "#chart-side"].map(name => page.locator(name).boundingBox()));
    expect(ranges.y).toBeGreaterThanOrEqual(tools.y + tools.height);
    expect(side.y).toBeGreaterThanOrEqual(ranges.y + ranges.height);
    return;
  }
  const [chart, bar] = await Promise.all(["#chart-panel", ".status-bar"].map(name => page.locator(name).boundingBox()));
  expect(Math.abs(chart.y + chart.height - bar.y)).toBeLessThan(2);
});

test("every period has its bars, and the open one is made of closed hours", async ({ page }) => {
  await open(page);
  await ready(page);
  await expect(page.locator("[data-period]")).toHaveText(["30m", "1H", "4H", "1D", "3D", "1W", "1M"]);
  // The hours that closed today are in the open day. In the first hour of a day there is none.
  const closed = Math.floor(now / HOUR) % 24;
  const period = name => page.locator(`[data-period="${name}"]`).click();
  await period("1D");
  await expect(page.locator("#chart-source")).toContainText("（日線）");
  const today = Math.floor(now / (24 * HOUR)) * 24 * HOUR;
  const bar = await last(page);
  expect(bar.timestamp).toBe(closed ? today : today - 24 * HOUR);
  if (closed) {
    expect(bar.open).toBe(prices[300 - closed][0]);
    expect(bar.volume).toBe(closed * 10);
    await expect(page.locator("#chart-source")).toContainText("還沒收盤");
  }
  await period("1MO");
  await expect(page.locator("#chart-source")).toContainText("（月線）");
  expect(new Date((await last(page)).timestamp).getUTCDate()).toBe(1);
  await period("30M");
  await expect(page.locator("#chart-source")).toContainText("（30 分鐘）");
  expect(await page.evaluate(() => { const list = QookeyChart.chart.getDataList(); return list[1].timestamp - list[0].timestamp; })).toBe(HOUR / 2);
});

test("Binance spot comes first, is named and follows every trade", async ({ page }) => {
  const { asked, sockets } = await binance(page, { price: 102.5 });
  const plan = { status: "PLAN", direction: "LONG", family: "BREAKOUT", strategy: "volume-thrust", entry: 101, stop: 90, target: 123, rewardRisk: 2, barCloseMs: now - 5 * 4 * HOUR };
  await open(page, "#chart/BTC", [coin("BTC", { plans: { ...coin("BTC").plans, "4H": plan } })]);
  await ready(page);
  const source = page.locator("#chart-exchange");
  await expect(source).toHaveValue("binance");
  await expect(source.locator("option")).toHaveText(["Binance 現貨", "派網現貨", "派網永續合約"]);
  await expect(page.locator("#chart-kind")).toHaveText("Binance 現貨 · 加密貨幣");
  await expect(page.locator("#chart-source")).toContainText("只用來看圖");
  expect(asked[0].symbol).toBe("BTCUSDT");
  await expect(page.locator("#chart-plan")).toContainText("做多 · 放量上漲");
  await expect(page.locator("#chart-plan")).toContainText("方案的價位是派網永續合約的價格");
  await expect.poll(() => sockets.length).toBe(1);

  const { timestamp } = await last(page);
  const count = await page.evaluate(() => QookeyChart.chart.getDataList().length);
  const candle = (t, c) => sockets[0].send(JSON.stringify({ data: { e: "kline", s: "BTCUSDT", k: { i: "4h", t, o: "102", h: "105", l: "101", c, v: "9" } } }));
  candle(timestamp, "104.5");
  await expect.poll(async () => (await last(page)).close).toBe(104.5);
  candle(timestamp + 4 * HOUR, "103");
  await expect.poll(() => page.evaluate(() => QookeyChart.chart.getDataList().length)).toBe(count + 1);
  sockets[0].send(JSON.stringify({ data: { e: "24hrMiniTicker", s: "BTCUSDT", c: "104.5", o: "100", h: "106", l: "99", v: "1", q: "250000000" } }));
  await expect(page.locator("#chart-price")).toHaveText("104.5");
  await expect(page.locator("#chart-facts")).toContainText("+4.50%");
  // A trade is newer than both. It moves the price and the open bar, and a late bar does not undo it.
  sockets[0].send(JSON.stringify({ data: { e: "aggTrade", s: "BTCUSDT", p: "107.5" } }));
  await expect(page.locator("#chart-price")).toHaveText("107.5");
  await expect.poll(async () => (await last(page)).high).toBeGreaterThanOrEqual(105);
  sockets[0].send(JSON.stringify({ data: { e: "24hrMiniTicker", s: "BTCUSDT", c: "104.5", o: "100", h: "108", l: "99", v: "1", q: "250000000" } }));
  await expect(page.locator("#chart-facts")).toContainText("+7.50%");
  await expect(page.locator("#chart-price")).toHaveText("107.5");
  await source.selectOption("perp");
  await expect(page.locator("#chart-kind")).toHaveText("派網永續合約 · 加密貨幣");
  await expect(page.locator("#chart-price")).not.toHaveText("107.5");
  await page.reload();
  await expect(source).toHaveValue("perp");
});

test("older Binance bars come when the chart goes back, without the week that is kept", async ({ page }) => {
  const { asked } = await binance(page);
  await open(page);
  await ready(page);
  await expect(page.locator("#chart-kind")).toContainText("Binance");
  const count = () => page.evaluate(() => QookeyChart.chart.getDataList().length);
  const first = await count();
  // As many pages as it takes to pass that week, however long ago it is when this test runs.
  await expect.poll(async () => {
    await page.evaluate(() => QookeyChart.chart.scrollToDataIndex(0));
    return page.evaluate(() => QookeyChart.chart.getDataList()[0].timestamp);
  }, { timeout: 20_000 }).toBeLessThan(Date.UTC(2026, 7, 28));
  expect(await count()).toBeGreaterThan(first);
  const from = Date.UTC(2026, 7, 28);
  const until = Date.UTC(2026, 8, 4);
  for (const { startTime, endTime } of asked) {
    expect(Number(endTime) < from || Number(startTime) >= until).toBe(true);
  }
  const times = await page.evaluate(() => QookeyChart.chart.getDataList().map(bar => bar.timestamp));
  expect(times.filter(time => time >= from && time < until)).toEqual([]);
  expect(new Set(times).size).toBe(times.length);
});

for (const [why, answer] of [["does not have the coin", { status: 400 }], ["has another coin of that name", { price: 3 }]]) {
  test(`the chart stays with Pionex when Binance ${why}`, async ({ page }) => {
    await binance(page, answer);
    await open(page);
    await ready(page);
    await expect(page.locator("#chart-message")).toContainText("Binance 現貨沒有 BTC，或是現在讀不到，顯示派網永續合約。");
    await expect(page.locator("#chart-exchange")).toHaveValue("perp");
    await expect(page.locator("#chart-kind")).toHaveText("派網永續合約 · 加密貨幣");
  });
}

test("the chart shows the spot market of Pionex, and the perpetual only by choice or without a spot market", async ({ page }) => {
  await page.route("**/data/coin-plans/market.json", route => route.fulfill({ status: 404, body: "" }));
  const plan = { status: "PLAN", direction: "LONG", family: "BREAKOUT", strategy: "volume-thrust", entry: 101, stop: 90, target: 123, rewardRisk: 2, barCloseMs: now - 5 * 4 * HOUR };
  const spot = { symbol: "BTC_USDT", price: 102, open24h: 100, amount24h: 3 };
  const charts = [...Object.keys(STEPS), ...["15M", "1H", "4H", "1D"].map(name => `SPOT-${name}`)];
  await open(page, "#chart/BTC", [coin("BTC", { spot, charts, plans: { ...coin("BTC").plans, "4H": plan } }), coin("ETH"),
    coin("SOL", { spot: { ...spot, symbol: "SOL_USDT" } })]);
  await ready(page);
  const [source, kind, price] = ["#chart-exchange", "#chart-kind", "#chart-price"].map(name => page.locator(name));
  // Binance does not have this coin, so the spot market of Pionex is next.
  await expect(source).toHaveValue("spot");
  await source.selectOption("perp");
  await source.selectOption("spot");
  await expect(kind).toHaveText("派網現貨 · 加密貨幣");
  await expect(price).toHaveText("102.00");
  await expect(page.locator("#chart-facts")).toContainText("+2.00%");
  await expect(page.locator("#chart-facts")).not.toContainText("買賣價差");
  expect((await last(page)).close).toBeCloseTo(prices.at(-1)[3] + 0.5);
  await expect(page.locator("#chart-plan")).toContainText("方案的價位是派網永續合約的價格");
  expect(await indicators(page)).toContain("plan");
  const row = id => page.locator(`#chart-list li[data-coin="${id}"]`);
  await expect(row("BTC")).not.toContainText("合約");
  await expect(row("ETH")).toContainText("合約");

  await source.selectOption("perp");
  await expect(kind).toHaveText("派網永續合約 · 加密貨幣");
  await expect(price).toHaveText("101.50");
  await expect(row("BTC").locator(".number").first()).toHaveText("101.5");
  expect((await last(page)).close).toBeCloseTo(prices.at(-1)[3]);
  await source.selectOption("spot");
  await expect(price).toHaveText("102.00");

  // A coin without a spot market, and one whose spot bars the cloud has not read yet.
  for (const [id, words] of [["ETH", "派網沒有 ETH 的現貨"], ["SOL", "派網現貨的 K 線還在補"]]) {
    await page.evaluate(name => { window.location.hash = `#chart/${name}`; }, id);
    await expect(page.locator("#chart-message")).toContainText(words);
    await expect(kind).toHaveText("派網永續合約 · 加密貨幣");
    await expect(price).toHaveText("101.50");
  }
  await expect(source.locator("option[value=spot]")).toBeEnabled();
});

// The times of the bars. Each bar follows the one before it by one step, except over the kept week.
const breaks = (page, step) => page.evaluate(size => {
  const times = QookeyChart.chart.getDataList().map(bar => bar.timestamp);
  return times.slice(1).map((time, at) => [times[at], time]).filter(([before, time]) => time - before !== size
    && !(before < Date.UTC(2026, 7, 28) && time === Date.UTC(2026, 8, 4)));
}, step);

test("the bars stay in order, each once, however the chart is moved while older ones load", async ({ page }) => {
  // From 2017, as BTC on Binance.
  const { asked } = await binance(page, { slow: 250, since: Date.UTC(2017, 7, 17) });
  await open(page);
  await ready(page);
  for (const [name, step] of [["1D", 24], ["3D", 72], ["4H", 4], ["1H", 1], ["30M", 0.5], ["1D", 24]].map(([period, hours]) => [period, hours * HOUR])) {
    // So many bars fit that the chart asks for older ones at once.
    await page.evaluate(() => { QookeyChart.chart.setBarSpace(1); QookeyChart.chart.scrollToDataIndex(0); });
    await page.locator(`[data-period="${name}"]`).click();
    await expect.poll(() => page.evaluate(() => { const [one, two] = QookeyChart.chart.getDataList().slice(-2); return two.timestamp - one.timestamp; })).toBe(step);
    for (let round = 0; round < 4; round += 1) {
      await page.evaluate(() => QookeyChart.chart.scrollToDataIndex(0));
      await page.waitForTimeout(150);
      expect(await breaks(page, step)).toEqual([]);
    }
  }
  await expect.poll(async () => {
    await page.evaluate(() => QookeyChart.chart.scrollToDataIndex(0));
    return page.evaluate(() => QookeyChart.chart.getDataList()[0].timestamp);
  }, { timeout: 15_000 }).toBe(Date.UTC(2017, 7, 17));
  expect(await breaks(page, 24 * HOUR)).toEqual([]);
  // Nothing is asked for twice while one period is open.
  const pages = asked.slice(asked.findLastIndex(({ interval }) => interval !== "1d") + 1).map(({ endTime }) => endTime);
  expect(new Set(pages).size).toBe(pages.length);
});

test("bars that were missed while the connection was away are filled in", async ({ page }) => {
  const { sockets } = await binance(page);
  await open(page);
  await ready(page);
  await expect.poll(() => sockets.length).toBe(1);
  // The chart ends three bars ago, as after a sleep of the computer.
  await page.evaluate(() => QookeyChart.chart.getDataList().splice(-3));
  const open4h = Math.floor(Date.now() / (4 * HOUR)) * 4 * HOUR;
  sockets[0].send(JSON.stringify({ data: { e: "aggTrade", s: "BTCUSDT", p: "102.5" } }));
  sockets[0].send(JSON.stringify({ data: { e: "kline", s: "BTCUSDT", k: { i: "4h", t: open4h, o: "102", h: "105", l: "101", c: "103", v: "9" } } }));
  await expect.poll(async () => (await last(page)).timestamp).toBe(open4h);
  expect(await breaks(page, 4 * HOUR)).toEqual([]);
});

for (const [old, name] of [["15M", "30M"], ["3MO", "1MO"]]) {
  test(`a reader who had chosen ${old} gets ${name}`, async ({ page }) => {
    await page.addInitScript(period => localStorage.setItem("qookey-chart", JSON.stringify({ period })), old);
    await open(page);
    await ready(page);
    await expect(page.locator(`[data-period="${name}"]`)).toHaveAttribute("aria-pressed", "true");
  });
}
