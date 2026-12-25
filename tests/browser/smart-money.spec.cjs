const { test, expect } = require("@playwright/test");

const empty = require("../../web/data/smart-money.json");

const hoursAgo = hours => Date.now() - hours * 3_600_000;
const address = `0x${"ab".repeat(20)}`;
const held = { coin: "SOL", side: "LONG", usd: 2_400_000, entryPrice: 100, price: 112, gainPct: 12, accountShare: .4,
  openedAtMs: hoursAgo(30), listed: true };
const view = () => ({
  ...empty, status: "READY",
  traders: {
    readAtMs: hoursAgo(1), selectedAtMs: hoursAgo(40), checked: 80, passed: 9,
    traders: [{ number: 1, address, sinceMs: hoursAgo(40), positionCount: 3, positions: [held],
      record: { entries: 21, days: 15, hitRate: .71, medianGain: .018, meanGain: .02 } }],
    coins: [
      { coin: "SOL", price: 112, listed: true, long: { traders: 4, usd: 9_000_000, entryPrice: 100 },
        short: { traders: 1, usd: 500_000, entryPrice: 120 } },
      { coin: "kPEPE", price: 1, listed: false, long: { traders: 0, usd: 0, entryPrice: null },
        short: { traders: 2, usd: 300_000, entryPrice: 1.1 } }],
    entries: [{ trader: 1, coin: "SOL", side: "SHORT", atMs: hoursAgo(3), price: 110, usd: 250_000, priceNow: 112, listed: true }],
    afterChoice: { entries: 0, hitRate: null, medianGain: null },
  },
  publications: [
    { id: "strategy", kind: "FILING", name: "Strategy", coin: "BTC", atMs: hoursAgo(90),
      url: "https://www.sec.gov/Archives/a.htm", purchase: { bought: 1500, averagePrice: 45551, usd: 68300000, held: 855000 } },
    { id: "hayes", kind: "ARTICLE", name: "Arthur Hayes", coin: null, atMs: hoursAgo(200), title: "<b>Santa</b>",
      url: "javascript:alert(1)" }],
});

test("the overview shows what early traders hold, where they entered and who published", async ({ page }) => {
  await page.route("**/data/smart-money.json", route => route.fulfill({ json: view() }));
  await page.goto("./");
  const coins = page.locator("#smart-coins > li");
  await expect(coins.first()).toContainText("4 人做多");
  await expect(coins.first()).toContainText("1 人做空，均價 100");
  await expect(coins.first().locator(".change")).toHaveText("+12.0%");
  await expect(coins.first().getByRole("link")).toHaveAttribute("href", "#market/SOL");
  await expect(coins.nth(1)).toContainText("2 人做空");
  await expect(coins.nth(1).getByRole("link")).toHaveCount(0);
  // The price rose after a short sale, so the entry stands at a loss.
  await expect(page.locator("#smart-entries .change")).toHaveText("−1.8%");
  const people = page.locator("#smart-public > li");
  await expect(people.first()).toContainText("公司買入 1,500 BTC，均價 $45,551，共持有 855,000");
  await expect(people.nth(1)).toContainText("新文章：<b>Santa</b>");
  await expect(people.nth(1).getByRole("link")).toHaveCount(0);
  await expect(page.locator("#smart-note")).toContainText("還不知道這個挑法準不準");
  await expect(page.locator("#smart-trader-list")).toBeHidden();
  await page.locator("#smart-traders > summary").click();
  await expect(page.locator(".smart-trader")).toContainText("進場 21 次，71%");
  await expect(page.locator(".smart-trader tbody tr")).toContainText("40%");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("smart money that is old, missing or claims authority is never shown as new", async ({ page }) => {
  let answer = view();
  answer.traders.readAtMs = hoursAgo(9);
  await page.route("**/data/smart-money.json", route => route.fulfill({ json: answer }));
  await page.goto("./");
  await expect(page.locator("#smart-money-time")).toContainText("停在");
  answer = { ...view(), authority: true };
  await page.locator("#refresh-button").click();
  await expect(page.locator("#smart-coins")).toHaveText("暫時讀不到。");
  await expect(page.locator("#smart-public")).toHaveText("暫時讀不到。");
  await expect(page.locator("#smart-traders")).toBeHidden();
  answer = empty;
  await page.locator("#refresh-button").click();
  await expect(page.locator("#smart-coins")).toHaveText("第一次資料還在準備。");
});
