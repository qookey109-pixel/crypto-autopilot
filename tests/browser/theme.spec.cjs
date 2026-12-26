const { test, expect } = require("@playwright/test");

const VIEWS = ["overview", "market", "plans", "chart", "performance", "positions", "trades", "strategy", "traders", "high-risk",
  "forecasts", "system", "data-health", "gates"];
const pressed = page => page.locator('button[data-theme][aria-pressed="true"]');
const barColour = page => page.locator('meta[name="theme-color"]');

test("a first visit follows the system setting", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("./");
  await expect(pressed(page)).toHaveText("晴黃");
  await page.emulateMedia({ colorScheme: "dark" });
  await page.reload();
  await expect(pressed(page)).toHaveText("暗色");
  await expect(barColour(page)).toHaveAttribute("content", "#15171c");
});

test("the chosen theme stays after a reload and changes the other open tabs", async ({ page, context }) => {
  await page.goto("./");
  const other = await context.newPage();
  await other.goto(new URL("#system", page.url()).href);
  await page.getByRole("button", { name: "青檸" }).click();
  await expect(pressed(page)).toHaveText("青檸");
  await expect(barColour(page)).toHaveAttribute("content", "#b2efd6");
  await expect(pressed(other)).toHaveText("青檸");
  await expect(other.locator("html")).toHaveClass("th-lime");
  // The class is on the page before the body exists, so no other theme flashes first.
  await page.addInitScript(() => {
    new MutationObserver((_, watcher) => {
      if (!document.body) return;
      window.firstTheme = document.documentElement.className;
      watcher.disconnect();
    }).observe(document, { childList: true, subtree: true });
  });
  await page.reload();
  expect(await page.evaluate(() => window.firstTheme)).toBe("th-lime");
  await expect(pressed(page)).toHaveText("青檸");
});

test("an unknown saved theme is ignored", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("qookey-theme", "constructor"));
  await page.goto("./");
  await expect(pressed(page)).toHaveText("晴黃");
});

// Measures each visible text against the colours that are really behind it.
const unreadable = () => {
  const read = colour => {
    const [red, green, blue, alpha = 1] = colour.match(/[\d.]+/g).map(Number);
    return [red, green, blue, alpha];
  };
  const over = ([red, green, blue, alpha], below) =>
    [red, green, blue].map((part, index) => part * alpha + below[index] * (1 - alpha));
  const luminance = colour => colour.map(part => part / 255)
    .map(part => (part <= .04045 ? part / 12.92 : ((part + .055) / 1.055) ** 2.4))
    .reduce((sum, part, index) => sum + part * [.2126, .7152, .0722][index], 0);
  const behind = element => {
    const layers = [];
    for (let at = element; at; at = at.parentElement) layers.push(read(getComputedStyle(at).backgroundColor));
    return layers.reverse().reduce((below, layer) => over(layer, below), [255, 255, 255]);
  };
  const bad = [];
  for (const element of document.querySelectorAll("main *, .site-footer *, .status-bar *")) {
    const text = [...element.childNodes].filter(node => node.nodeType === 3).map(node => node.textContent.trim()).join("");
    if (!text || !element.checkVisibility() || element.closest("option, .sr-only")) continue;
    const below = behind(element);
    const [light, dark] = [luminance(over(read(getComputedStyle(element).color), below)), luminance(below)]
      .sort((left, right) => right - left);
    const ratio = (light + .05) / (dark + .05);
    if (ratio < 4.5) bad.push(`${element.className || element.tagName} “${text.slice(0, 20)}” ${ratio.toFixed(2)}`);
  }
  return [...new Set(bad)];
};

for (const theme of ["sun", "lime", "dark"]) {
  test(`every text of the ${theme} theme is readable on every page`, async ({ page }) => {
    await page.addInitScript(name => localStorage.setItem("qookey-theme", name), theme);
    for (const view of VIEWS) {
      await page.goto(`./#${view}`, { waitUntil: "networkidle" });
      await page.locator(`#view-${view} details`).evaluateAll(all => all.forEach(one => { one.open = true; }));
      expect.soft(await page.evaluate(unreadable), view).toEqual([]);
    }
  });
}

test("a phone opens the menu with one button and closes it again", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("./");
  const button = page.getByRole("button", { name: "選單", exact: true });
  const menu = page.getByRole("navigation", { name: "主選單" });
  await expect(menu).toBeHidden();
  await button.click();
  await expect(button).toHaveAttribute("aria-expanded", "true");
  await expect(menu.getByRole("button")).toHaveCount(7);
  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
  await expect(button).toBeFocused();
  await button.click();
  await menu.getByRole("button", { name: "模擬帳戶" }).click();
  await expect(page.locator("#view-performance")).toBeVisible();
  await expect(menu).toBeHidden();
  // The themes stand in the header, and each is large enough for a finger.
  await expect(page.locator(".site-header .theme-choice button:visible")).toHaveCount(3);
  for (const box of await page.locator(".theme-choice button").evaluateAll(all => all.map(one => one.getBoundingClientRect().height))) {
    expect(box).toBeGreaterThanOrEqual(44);
  }
});

test("the header holds the themes at every width and PAPER is always named once", async ({ page }) => {
  await page.goto("./");
  for (const width of [320, 390, 901, 1100, 1241, 1440]) {
    await page.setViewportSize({ width, height: 800 });
    await expect(page.locator(".site-header .theme-choice button:visible")).toHaveCount(3);
    await expect(page.locator(".paper-pill:visible, .bar-paper:visible")).toHaveCount(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${width}px`).toBe(true);
    // The header stays on one line below the marks of a phone.
    expect((await page.locator(".site-header").boundingBox()).height).toBeLessThan(100);
  }
});

test("the bottom bar stays on screen and shows the state and how far the page is read", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("./", { waitUntil: "networkidle" });
  const bar = page.getByRole("region", { name: "網站狀態" });
  await expect(bar).toBeInViewport({ ratio: 1 });
  await expect(page.locator("#read-share")).toHaveText("0%");
  await page.evaluate(() => window.scrollTo({ top: document.body.scrollHeight, behavior: "instant" }));
  await expect(page.locator("#read-share")).toHaveText("100%");
  await expect(bar).toBeInViewport({ ratio: 1 });
  // The last line of the page is above the bar, not under it.
  const [footer, top] = [await page.locator(".site-footer").boundingBox(), await bar.boundingBox()];
  expect(footer.y + footer.height).toBeLessThanOrEqual(top.y + 1);
});

test("each page shows the time of its own records", async ({ page }) => {
  const runs = { ...require("../../web/data/cloud-runs.json"), observedAtUtc: "2026-12-22T17:07:00Z" };
  await page.route("**/data/cloud-runs.json", route => route.fulfill({ json: runs }));
  await page.goto("./", { waitUntil: "networkidle" });
  await expect(page.locator("#page-time")).toHaveText("12/23 01:07 更新");
  await page.goto("./#performance");
  await expect(page.locator("#page-time")).toHaveText(/^\d\d\/\d\d \d\d:\d\d 最後決策$/);
});
