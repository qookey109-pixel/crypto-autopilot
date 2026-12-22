const { test, expect } = require("@playwright/test");

// The other tests ask for less motion, see playwright.config.cjs.
test.beforeEach(({ page }) => page.emulateMedia({ reducedMotion: "no-preference" }));

const COINS = 20;
const serveCoins = page => page.route("**/data/coin-plans/market.json", route => route.fulfill({ json: {
  schema: "qookey-coin-market-v0.1", authority: false, mode: "RESEARCH_DISPLAY_ONLY", status: "READY",
  source: "PIONEX_PUBLIC", pricesAtMs: Date.now(), withoutPrice: 0,
  coins: Array.from({ length: COINS + 5 }, (_, place) => ({
    id: `C${place}`, symbol: `C${place}_USDT_PERP`, market: "PERP", class: "crypto",
    price: 1, open24h: 1.1, amount24h: 100 - place, recent: [], weekEndMs: null, week: [],
  })),
} }));
const root = page => page.locator("html");
const motionSwitch = page => page.getByRole("button", { name: "動態" });
const track = page => page.locator("#ticker ul");
// The names of the animations that run now.
const running = page => page.evaluate(() => document.getAnimations()
  .filter(one => one.animationName && one.playState === "running").map(one => one.animationName));
const moves = async (page, wait = 400) => {
  const place = () => track(page).evaluate(list => getComputedStyle(list).transform);
  const before = await place();
  await page.waitForTimeout(wait);
  return before !== await place();
};

test("the reader turns the movement off and it stays off", async ({ page, context }) => {
  await serveCoins(page);
  await page.goto("./");
  await expect(motionSwitch(page)).toHaveAttribute("aria-pressed", "true");
  await expect(motionSwitch(page)).toHaveText("動態開");
  await expect(page.locator("#ticker li:visible")).toHaveCount(2 * COINS);
  await expect(page.locator("#ticker li:not([aria-hidden])")).toHaveCount(COINS);
  expect(await moves(page)).toBe(true);
  const other = await context.newPage();
  await other.emulateMedia({ reducedMotion: "no-preference" });
  await other.goto(new URL("#system", page.url()).href);

  await motionSwitch(page).click();
  await expect(motionSwitch(page)).toHaveAttribute("aria-pressed", "false");
  await expect(motionSwitch(page)).toHaveText("動態關");
  await expect(root(other)).not.toHaveClass(/moving/);
  await other.close();
  await page.reload();
  await expect(motionSwitch(page)).toHaveAttribute("aria-pressed", "false");
  await expect(page.locator("#ticker li:visible")).toHaveCount(COINS);
  expect(await running(page)).toEqual([]);
  await motionSwitch(page).click();
  await expect(root(page)).toHaveClass(/moving/);
  expect(await moves(page)).toBe(true);
});

test("nothing moves for a reader whose system asks for less motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await serveCoins(page);
  await page.goto("./");
  await expect(page.locator("#ticker li:visible")).toHaveCount(COINS);
  await expect(root(page)).not.toHaveClass(/moving/);
  await expect(page.locator(".enter")).toHaveCount(0);
  expect(await running(page)).toEqual([]);
  await expect(motionSwitch(page)).toBeDisabled();
  await expect(motionSwitch(page)).toHaveAttribute("title", "系統已設定減少動態");
  // The setting of the system can change while the page is open.
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await expect(motionSwitch(page)).toBeEnabled();
  await expect(root(page)).toHaveClass(/moving/);
});

test("the ticker waits while a mouse or the keyboard is on it", async ({ page, isMobile }) => {
  await serveCoins(page);
  await page.goto("./");
  await expect(page.locator("#ticker li").first()).toBeVisible();
  await page.locator("#ticker").focus();
  expect(await moves(page)).toBe(false);
  await page.locator("#ticker").blur();
  expect(await moves(page)).toBe(true);
  if (isMobile) return;
  await page.locator("#ticker").hover();
  expect(await moves(page)).toBe(false);
});

test("a figure counts up to exactly the text that stands there without movement", async ({ page }) => {
  await page.addInitScript(() => {
    window.titles = [];
    requestAnimationFrame(function look() {
      window.titles.push(document.querySelector("#strategy-title")?.textContent);
      requestAnimationFrame(look);
    });
  });
  for (const view of ["performance", "strategy", "system"]) {
    const title = page.locator(".opening:visible .opening-title");
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(`./?still#${view}`, { waitUntil: "networkidle" });
    const text = await title.textContent();
    await page.emulateMedia({ reducedMotion: "no-preference" });
    await page.goto(`./?moving#${view}`, { waitUntil: "networkidle" });
    await expect(page.locator(".enter")).toHaveCount(0);
    await expect(title).toHaveText(text);
    if (view !== "strategy") continue;
    const numbers = (await page.evaluate(() => window.titles)).map(value => Number.parseInt(value, 10)).filter(Number.isFinite);
    expect(numbers[0]).toBeLessThan(numbers.at(-1));
    expect(new Set(numbers).size).toBeGreaterThan(3);
    expect(numbers).toEqual([...numbers].sort((left, right) => left - right));
  }
});

test("each block comes in once and the page ends complete and still", async ({ page }) => {
  await page.goto("./#data-health");
  await expect(page.locator(".hero")).toHaveClass("hero enter");
  await expect(page.locator(".enter")).toHaveCount(0);
  const last = page.locator("#view-data-health .block").last();
  await last.scrollIntoViewIfNeeded();
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  await expect(page.locator(".enter")).toHaveCount(0);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(200);
  await last.scrollIntoViewIfNeeded();
  await page.waitForTimeout(200);
  await expect(page.locator(".enter")).toHaveCount(0);
  // Only the ticker and the dot of the update time go on.
  expect((await running(page)).filter(name => !["ticker", "pulse"].includes(name))).toEqual([]);
  // Another tab of the section moves only the page, not the top.
  await page.locator('.sub-nav-item[data-view="gates"]').click();
  await expect(page.locator("#view-gates")).toHaveClass(/enter/);
  await expect(page.locator(".hero")).not.toHaveClass(/enter/);
});
