const { test, expect } = require("@playwright/test");

const empty = require("../../web/data/smart-money.json");

const hoursAgo = hours => Date.now() - hours * 3_600_000;
const event = changes => ({ person: "hayes", name: "海耶斯 Arthur Hayes", basis: "TRACKED_WALLET", action: "BUY", coin: "VVV",
  amount: 15_625, usd: null, atMs: hoursAgo(3), price: 30, priceNow: 33, listed: false, title: "Arthur Hayes added 15,625 VVV",
  source: "Lookonchain", url: "https://www.lookonchain.com/feeds/1", ...changes });
const view = () => ({
  ...empty, status: "READY", readAtMs: hoursAgo(1),
  events: [event(), event({ name: "Kyle Samani", action: "SELL", coin: "SOL", amount: 1e5, price: 60, priceNow: 57, listed: true }),
    event({ name: "Garrett Jin", action: "FROM_EXCHANGE", coin: "USD", amount: null, usd: 6.831e7, price: null, priceNow: null,
      title: "<b>Jin</b>", url: "javascript:alert(1)" })],
  people: [{ id: "hayes", name: "海耶斯 Arthur Hayes", style: "先寫文章再買。", basis: "TRACKED_WALLET", lastAtMs: hoursAgo(3) },
    { id: "jin", name: "Garrett Jin", style: "大額押方向。", basis: "TRACKED_WALLET", lastAtMs: null }],
  statements: [{ person: "hayes", name: "海耶斯 Arthur Hayes", title: "Santa Baby", atMs: hoursAgo(200), source: "Medium",
    url: "https://cryptohayes.medium.com/a" }],
  warnings: [{ title: "ZachXBT accuses a team", atMs: hoursAgo(50), source: "Decrypt", url: "https://decrypt.co/a" }],
});

test("the overview shows which coin a named person bought or sold, with the source", async ({ page }) => {
  await page.route("**/data/smart-money.json", route => route.fulfill({ json: view() }));
  await page.goto("./");
  const events = page.locator("#smart-events > li");
  await expect(events.first()).toContainText("海耶斯 Arthur Hayes 買進 VVV");
  await expect(events.first()).toContainText("15,625 枚");
  await expect(events.first()).toContainText("本人未證實");
  await expect(events.first()).toContainText("Pionex 沒有合約");
  await expect(events.first().locator(".change")).toHaveText("+10.0%");
  await expect(events.first().getByRole("link")).toHaveAttribute("href", "https://www.lookonchain.com/feeds/1");
  await expect(events.nth(1)).toContainText("Kyle Samani 賣出 SOL");
  await expect(events.nth(1).locator(".change")).toHaveText("−5.0%");
  await expect(events.nth(2)).toContainText("從交易所提出 穩定幣");
  await expect(events.nth(2)).toContainText("<b>Jin</b>");
  await expect(events.nth(2).getByRole("link")).toHaveCount(0);
  const more = page.locator("#smart-more");
  if (await more.isVisible()) await more.click();
  await expect(page.locator("#smart-people > li").nth(1)).toContainText("查不到最近的買賣");
  await expect(page.locator("#smart-statements")).toContainText("Santa Baby");
  await expect(page.locator("#smart-warnings")).toContainText("ZachXBT accuses a team");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("a phone shows the three newest trades until the rest is asked for", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const full = view();
  full.events = Array.from({ length: 8 }, () => event({ title: "Arthur Hayes adds another 15,625 VVV tokens to his position, at an average entry price of $31.08." }));
  await page.route("**/data/smart-money.json", route => route.fulfill({ json: full }));
  await page.goto("./", { waitUntil: "networkidle" });
  await expect(page.locator("#smart-events > li:visible")).toHaveCount(3);
  await expect(page.locator("#smart-people")).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollHeight / innerHeight)).toBeLessThan(5);
  await page.getByRole("button", { name: "看全部動態" }).click();
  await expect(page.locator("#smart-events > li:visible")).toHaveCount(8);
  await expect(page.locator("#smart-warnings")).toBeVisible();
  await page.getByRole("button", { name: "收起" }).click();
  await expect(page.locator("#smart-people")).toBeHidden();
});

test("smart money that is old, missing or claims authority is never shown as new", async ({ page }) => {
  let answer = { ...view(), readAtMs: hoursAgo(9) };
  await page.route("**/data/smart-money.json", route => route.fulfill({ json: answer }));
  await page.goto("./");
  await expect(page.locator("#smart-money-time")).toContainText("停在");
  answer = { ...view(), authority: true };
  await page.locator("#refresh-button").click();
  await expect(page.locator("#smart-events")).toHaveText("暫時讀不到。");
  await expect(page.locator("#smart-warnings")).toHaveText("暫時讀不到。");
  answer = empty;
  await page.locator("#refresh-button").click();
  await expect(page.locator("#smart-events")).toHaveText("第一次資料還在準備。");
});
