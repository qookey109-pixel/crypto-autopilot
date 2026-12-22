const { defineConfig, devices } = require("@playwright/test");

const baseURL = process.env.PLAYWRIGHT_BASE_URL;
if (!baseURL) {
  throw new Error("PLAYWRIGHT_BASE_URL is required");
}

module.exports = defineConfig({
  testDir: "./tests/browser",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  outputDir: "playwright-results",
  reporter: [["line"]],
  use: {
    baseURL,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
    video: "off",
    // The tests read the page at rest. motion.spec.cjs turns the movement on.
    contextOptions: { reducedMotion: "reduce" },
    // Tests never reach the price relay. The live market tests answer for it.
    launchOptions: { args: ["--host-resolver-rules=MAP *.workers.dev ~NOTFOUND"] },
  },
  projects: [
    {
      name: "desktop-chromium",
      use: {
        ...devices["Desktop Chrome"],
        browserName: "chromium",
      },
    },
    {
      name: "mobile-chromium",
      use: {
        ...devices["Pixel 7"],
        browserName: "chromium",
      },
    },
  ],
});
