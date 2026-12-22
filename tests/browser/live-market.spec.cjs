const { test, expect } = require("@playwright/test");

const RELAY = /^wss:\/\/qookey-pionex-relay\..*\.workers\.dev\/v2\/pionex\/stream$/;
const START = Date.parse("2026-12-22T09:00:00Z");

// Answers for the relay. The test sends trades through the returned object.
async function openPanel(page, { refuse = false } = {}) {
  const relay = { sockets: [], followed: new Set() };
  await page.clock.install({ time: START });
  await page.route("**/data/coin-plans/index.json", route => route.fulfill({ json: {
    schema: "qookey-coin-plans-v0.1", authority: false, mode: "RESEARCH_DISPLAY_ONLY", status: "READY",
    source: "PIONEX_PUBLIC", generatedAtMs: START, pricesAtMs: START - 60_000, regime: null, safetyBoundary: { a: false },
    coins: [
      ["PEPE", "PERP", 0.0000071234, 0.0000072, 21], ["BTC", "PERP", 45000, 45000, 4343915579.8],
      ["币安人生", "PERP", 0.7477, 0.7616, 361000], ["NEW", "SPOT", 2, null, 300],
      ...Array.from({ length: 20 }, (_, index) => [`C${index}`, "PERP", 1, 1, 20 - index]),
    ].map(([id, market, price, open24h, amount24h]) => ({
      id, file: id, symbol: `${id}_USDT${market === "PERP" ? "_PERP" : ""}`, market, class: "crypto",
      price, open24h, amount24h, spreadBps: 1, plans: {},
    })),
  } }));
  await page.routeWebSocket(RELAY, socket => {
    relay.sockets.push(socket);
    if (refuse) { socket.close(); return; }
    socket.onMessage(text => {
      const { op, symbol } = JSON.parse(text);
      if (op === "SUBSCRIBE") relay.followed.add(symbol);
      if (op === "UNSUBSCRIBE") relay.followed.delete(symbol);
    });
  });
  relay.trade = (symbol, price, timestamp) => relay.sockets.at(-1).send(Buffer.from(JSON.stringify({
    topic: "TRADE", symbol, data: [{ symbol, tradeId: "1", price, size: "1", side: "BUY", timestamp }], timestamp,
  })));
  await page.goto("./");
  const panel = page.locator("#live-market");
  await panel.scrollIntoViewIfNeeded();
  return { panel, relay, row: name => panel.locator("tbody tr").filter({ has: page.locator(`th:text-is("${name}")`) }) };
}

test("shows live Pionex prices for the pairs on the screen and marks them old when the stream ends", async ({ page }) => {
  const { panel, relay, row } = await openPanel(page);
  await expect(panel.locator("tbody tr")).toHaveCount(10);
  await expect(panel.locator("tbody th").first()).toHaveText("BTC");
  await expect(row("BTC")).toContainText("45,000.00");
  await expect(row("BTC")).toHaveClass("is-hourly");
  await expect(row("币安人生")).toContainText("−1.83%");
  await expect(row("PEPE")).toContainText("0.0000071234");
  await expect(panel.locator("tbody tr").nth(2)).toContainText("NEW 現貨");
  await expect(panel.locator(".live-market-count")).toHaveText("顯示 10／24 個，依 24 小時成交額排序。");
  await expect(panel.locator(".live-market-basis")).toContainText("12/22 16:59（台北）");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);

  await row("BTC").scrollIntoViewIfNeeded();
  await expect(async () => {
    await page.clock.runFor(1_000);
    expect(relay.followed.has("BTC_USDT_PERP")).toBe(true);
  }).toPass();
  await expect(panel.getByRole("status")).toHaveText("即時");
  relay.trade("BTC_USDT_PERP", "45531.24", START + 5_000);
  await expect(async () => {
    await page.clock.runFor(1_000);
    await expect(row("BTC")).toContainText("45,531.24", { timeout: 200 });
  }).toPass();
  await expect(row("BTC")).toContainText("+1.18%");
  await expect(row("BTC")).not.toHaveClass("is-hourly");
  await expect(panel.locator(".live-market-time")).toHaveText("最新成交：12/22 17:00:05（台北）");

  await panel.getByRole("button", { name: "顯示全部 24 個" }).click();
  await expect(panel.locator("tbody tr")).toHaveCount(24);
  await panel.getByRole("searchbox").fill("c19");
  await expect(panel.locator("tbody th")).toHaveText(["C19"]);
  await expect(async () => {
    await page.clock.runFor(1_000);
    expect([...relay.followed]).toEqual(["C19_USDT_PERP"]);
  }).toPass();
  await panel.getByRole("searchbox").fill("nothing");
  await expect(panel.locator(".live-market-count")).toHaveText("找不到這個幣種。");
  await panel.getByRole("searchbox").fill("");

  relay.sockets.at(-1).close();
  await expect(panel).toHaveClass(/is-old/);
  await expect(panel.getByRole("status")).not.toHaveText("即時");
  await expect(panel.locator(".live-market-time")).toHaveText("即時價格停在：12/22 17:00:05（台北）");
  await expect(row("BTC")).toContainText("45,531.24");
});

test("keeps the hourly prices when the relay never answers", async ({ page }) => {
  const { panel, relay, row } = await openPanel(page, { refuse: true });
  await expect(async () => {
    await page.clock.runFor(2_000);
    await expect(panel.getByRole("status")).toHaveText("連不上 Pionex", { timeout: 200 });
  }).toPass();
  await expect(panel.locator(".live-market-time")).toHaveText("還沒有收到即時價格，先顯示每小時的價格。");
  await expect(row("BTC")).toContainText("45,000.00");
  expect(relay.sockets.length).toBeLessThan(4);
});
