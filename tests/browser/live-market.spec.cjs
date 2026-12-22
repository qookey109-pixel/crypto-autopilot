const { test, expect } = require("@playwright/test");

const RELAY = /^wss:\/\/qookey-pionex-relay\..*\.workers\.dev\/v2\/pionex\/stream$/;
const START = Date.parse("2026-12-22T09:00:00Z");
const MINUTE = 60_000;

// Answers for the relay. The test sends trades through the returned object.
async function openPanel(page, { refuse = false } = {}) {
  const relay = { sockets: [], followed: new Set() };
  await page.clock.install({ time: START });
  await page.route("**/data/coin-plans/market.json", route => route.fulfill({ json: {
    schema: "qookey-coin-market-v0.1", authority: false, mode: "RESEARCH_DISPLAY_ONLY", status: "READY",
    source: "PIONEX_PUBLIC", pricesAtMs: START - MINUTE, withoutPrice: 43,
    coins: [
      ["PEPE", "PERP", 0.0000071234, 0.0000072, 21], ["BTC", "PERP", 45000, 45000, 4343915579.8],
      ["币安人生", "PERP", 0.7477, 0.7616, 361000], ["NEW", "SPOT", 2, null, 300],
      ["NVDAX", "PERP", 170, 165, 9e6, "stock"],
      ...Array.from({ length: 20 }, (_, index) => [`C${index}`, "PERP", 1, 1, 20 - index]),
    ].map(([id, market, price, open24h, amount24h, kind = "crypto"]) => ({
      id, symbol: `${id}_USDT${market === "PERP" ? "_PERP" : ""}`, market, class: kind, price, open24h, amount24h,
      ...(open24h === null ? { recent: [], weekEndMs: null, week: [] } : {
        recent: [[START / MINUTE - 240, price / 1.02], [START / MINUTE - 60, price * 1.01]],
        weekEndMs: START - 180 * MINUTE, week: Array.from({ length: 43 }, (_, place) => price * (0.8 + place / 215)),
      }),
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
  return { panel, relay, row: name => panel.locator("tbody tr").filter({ has: page.locator(`xpath=.//th//text()[.="${name}"]/..`) }) };
}

const cells = row => row.locator("td").allTextContents();

test("shows live Pionex prices for the pairs on the screen and marks them old when the stream ends", async ({ page }) => {
  const { panel, relay, row } = await openPanel(page);
  await expect(panel.locator("tbody tr")).toHaveCount(10);
  await expect(panel.locator("tbody th").first()).toContainText("BTC");
  await expect(row("BTC")).toHaveClass("is-hourly");
  expect(await cells(row("BTC"))).toEqual(["1", "45,000.00", "0.99%", "2.00%", "0.00%", "24.28%", ""]);
  await expect(row("BTC").locator("td.fall")).toHaveText(["0.99%"]);
  await expect(row("BTC").locator("td.rise")).toHaveText(["2.00%", "24.28%"]);
  await expect(row("BTC").locator(".week-line path")).toHaveAttribute("d", /^M1\.0 30\.0(L[\d. ]+){43}$/);
  await expect(row("币安人生").locator("td.fall").last()).toHaveText("1.83%");
  await expect(row("PEPE")).toContainText("0.0000071234");
  await expect(panel.locator("tbody th").nth(2)).toHaveText("NNEW現貨");
  expect((await cells(row("NEW"))).slice(2, 6)).toEqual(["—", "—", "—", "—"]);
  await expect(panel.locator(".live-market-count")).toHaveText(
    "顯示 10／24 個，名次依 24 小時成交額。另有 43 個幣種在 Pionex 沒有報價，沒有列出。");
  await expect(panel.locator(".live-market-time")).toHaveText("每小時價格是 12/22 16:59 的資料（台北）。");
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
  await expect(row("BTC").locator("td").nth(4)).toHaveText("1.18%");
  await expect(row("BTC")).not.toHaveClass("is-hourly");
  await expect(panel.locator(".live-market-time")).toHaveText("最新成交 12/22 17:00:05，每小時價格是 12/22 16:59 的資料（台北）。");

  await panel.getByRole("button", { name: "顯示全部 24 個" }).click();
  await expect(panel.locator("tbody tr")).toHaveCount(24);
  await panel.getByRole("searchbox").fill("c19");
  await expect(panel.locator("tbody th .coin-name")).toHaveText(["CC19"]);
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
  await expect(panel.locator(".live-market-time")).toContainText("即時價格停在 12/22 17:00:05");
  await expect(row("BTC")).toContainText("45,531.24");
});

test("keeps the hourly prices when the relay never answers", async ({ page }) => {
  const { panel, relay, row } = await openPanel(page, { refuse: true });
  await expect(async () => {
    await page.clock.runFor(2_000);
    await expect(panel.getByRole("status")).toHaveText("連不上 Pionex", { timeout: 200 });
  }).toPass();
  await expect(panel.locator(".live-market-time")).toHaveText("每小時價格是 12/22 16:59 的資料（台北）。");
  await expect(row("BTC")).toContainText("45,000.00");
  expect(relay.sockets.length).toBeLessThan(4);
});

test("sorts by any column, filters by kind and keeps the table usable on a phone", async ({ page }) => {
  const { panel, row } = await openPanel(page);
  const names = () => panel.locator("tbody tr").evaluateAll(rows => rows.map(item => item.dataset.symbol.split("_")[0]));
  const header = name => panel.locator(`th[data-sort="${name}"]`);
  await expect(header("rank")).toHaveAttribute("aria-sort", "ascending");
  await expect(row("BTC").locator("img")).toHaveAttribute("src", "./assets/icons/coins/BTC.svg");
  await expect(row("BTC").locator("img")).toHaveJSProperty("complete", true);
  expect(await row("BTC").locator("img").evaluate(image => image.naturalWidth)).toBeGreaterThan(0);

  await header("price").getByRole("button").click();
  await expect(header("price")).toHaveAttribute("aria-sort", "descending");
  await expect(header("rank")).not.toHaveAttribute("aria-sort", /./);
  expect((await names()).slice(0, 2)).toEqual(["BTC", "NEW"]);
  await expect(row("BTC").locator("td").first()).toHaveText("1");
  await header("price").getByRole("button").press("Enter");
  expect((await names())[0]).toBe("PEPE");
  await header("day").getByRole("button").click();
  await panel.getByRole("button", { name: "顯示全部 24 個" }).click();
  // A coin without a known change stays last in both directions.
  expect((await names()).at(-1)).toBe("NEW");
  await header("day").getByRole("button").click();
  expect((await names()).at(-1)).toBe("NEW");

  await panel.getByRole("combobox", { name: "類別" }).selectOption("securities");
  expect(await names()).toEqual(["NVDAX"]);
  await panel.getByRole("combobox", { name: "類別" }).selectOption("all");
  await expect(panel.locator("tbody tr")).toHaveCount(25);
  const wrap = panel.locator(".table-wrap");
  await wrap.evaluate(element => { element.scrollLeft = 9_999; });
  await expect(row("BTC").locator(".week-line")).toBeInViewport();
  await expect(row("BTC").locator(".coin-name")).toBeInViewport({ ratio: 0.9 });
});
