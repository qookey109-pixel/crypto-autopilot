const { test, expect } = require("@playwright/test");

const DAY = 86_400_000;
const START = Date.parse("2026-12-23T00:00:00Z");
// Made-up numbers that only exercise the page.
const trader = (id, name, horizon, hours, equityUsd, closedCount) => ({
  id, name, horizon, candidateId: id, maximumHoldingHours: hours, equityUsd,
  returnPct: (equityUsd / 10_000 - 1) * 100, maxDrawdownPct: 1.25, closedCount,
  winCount: Math.floor(closedCount / 2), averageR: 0.1, feesUsd: 12.5, fundingUsd: -1.5,
  open: [{ coin: "BTC", enteredAtMs: START + DAY, entryPrice: 100_000, notionalUsd: 250,
    feesUsd: 0.2, fundingUsd: 0, netPnlUsd: 3.4, r: 0.4, markPrice: 101_000 }],
  closed: closedCount ? [{ coin: "ETH", enteredAtMs: START + DAY, exitedAtMs: START + 2 * DAY,
    entryPrice: 3_000, exitPrice: 2_950, exitReason: "stop", notionalUsd: 250, feesUsd: 0.3,
    fundingUsd: 0, netPnlUsd: -5.1, r: -1 }] : [],
  days: [{ atMs: START + DAY, equityUsd: 10_020 }, { atMs: START + 2 * DAY, equityUsd }],
});
const SAMPLE = {
  schema: "qookey-research-traders-view-v0.1", authority: false, mode: "RESEARCH_PAPER_ONLY",
  status: "READY", source: "PIONEX_PUBLIC", generatedAtMs: START + 3 * DAY, startMs: START,
  endMs: START + 180 * DAY, dataThroughMs: START + 3 * DAY, coins: ["BTC", "ETH"], failedCoins: [],
  lateCoins: ["ETH"], initialEquityUsd: 10_000, costsBpsPerSide: { fee: 5, slippage: 2 },
  minimumClosedTrades: 30, buyAndHoldPct: -0.8,
  overview: { openPositions: 3, tradersWithPosition: 3, exposurePct: 2.5, mostHeldCoin: "BTC", mostHeldBy: 3 },
  traders: [trader("a", "突破 15 分鐘", "SHORT", 24, 9_900, 40),
    trader("b", "趨勢拉回 1 小時", "SWING", 120, 10_050, 4),
    trader("c", "突破 4 小時", "LONG", 480, 10_010, 0)],
  safetyBoundary: { strategyValidated: false, paperAccountInput: false },
};

const LEAGUE = {
  ...SAMPLE, schema: "qookey-research-league-view-v0.1",
  accountRules: { signals: { maximum_open_positions: 10, position_share_of_equity: 0.2, maximum_new_positions_per_day: 10 } },
  traders: [{ ...trader("x", "突破 1 小時", "SWING", 120, 9_700, 12), fundingUsd: 2.5 },
    { ...trader("y", "做多最強、做空最弱", "LONG", null, 10_300, 3),
      open: [{ ...trader("z", "", "LONG", 1, 0, 0).open[0], coin: "DOGE", side: "SHORT" }] }],
  headTraders: [{ ...trader("head-bold", "主管（大膽）：用未合格但最接近的策略", null, null, 10_100, 1),
    coinsNow: { "1D": { STRATEGY: 60, NONE: 36, SHORT_HISTORY: 4 }, "4H": { NONE: 100 }, "1H": { STRATEGY: 20, NONE: 80 } },
    open: [{ ...trader("z", "", "LONG", 1, 0, 0).open[0], coin: "SOL", side: "LONG", timeFrame: "4H",
      situation: "UP_QUIET", strategy: "breakout", strategyName: "突破", fits: false, pastTrades: 412, pastMeanR: 0.06 }] }],
  control: { ...trader("equal-split", "對照組：平均分給所有分析師", null, null, 10_000, 0), open: [] },
};

const SEVEN = {
  ...SAMPLE, schema: "qookey-research-seven-view-v0.1",
  bitcoinHoldPct: 2.5, overlap: [{ ids: ["cryptocred", "aoa"], sharedPositions: 3, correlation: null }],
  accountLimits: { risk_per_plan: 0.005, money_per_plan: 0.2, daily_loss: 0.02 }, failedAnalysts: [],
  preparing: [{ id: "sam", name: "現貨區間網格", inspiredBy: "2140 Sam", reason: "網格要先寫好什麼行情才開。" }],
  traders: [{ ...trader("cryptocred", "掃過昨日低點後收回", "SHORT", 24, 10_120, 5), inspiredBy: "CryptoCred",
    review: { status: "LOOK_AT_ONE_METHOD", lookAt: "強趨勢買淺回檔", beatsCash: true, beatsBitcoin: false, nextAtMs: START },
    ordersPlaced: 9, ordersUnfilled: 4, candidateId: "cryptocred-84442b4a4627",
    waiting: [{ coin: "SOL", side: "SHORT", limitPrice: 108, stopPrice: 111.4, targetPrice: 100, expiresAtMs: START }],
    knowledge: { uses: ["平均真實波幅"], changed: [], private: ["不追價。"], notWritten: ["週線版（歷史不夠長）"] }, liquidity: { state: "FALLING", publishedMs: 1798752600000, changePct: -1.24 },
    closed: [{ ...trader("z", "", "LONG", 1, 0, 1).closed[0], side: "LONG", play: "強趨勢買淺回檔", situation: "UP_ACTIVE", exits: [
      { atMs: START + DAY + 3_600_000, price: 3_100, share: 0.5, reason: "target" },
      { atMs: START + 2 * DAY, price: 2_950, share: 0.5, reason: "stop" }] }] },
  { ...trader("aoa", "箱子邊緣放量後收回", "SHORT", 6, 9_950, 2), inspiredBy: "AOA", ordersPlaced: 2,
    ordersUnfilled: 0, waiting: [], knowledge: { uses: [], changed: [], private: [] } }],
};

// The published site holds real analysts, which would open first.
async function open(page, data, league = { status: "NOT_BUILT", traders: [] }, seven = { status: "NOT_BUILT", traders: [] }) {
  await page.route("**/data/research-seven.json", route => route.fulfill({ json: seven }));
  await page.route("**/data/research-league.json", route => route.fulfill({ json: league }));
  await page.route("**/data/research-traders.json", route => route.fulfill({ json: data }));
  await page.goto("./#traders");
  return page.locator("#view-traders");
}

test("a phone shows the return of each strategy without scrolling sideways", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const view = await open(page, SAMPLE);
  const result = await view.locator("#trader-table tr").first().locator("td:nth-child(4) > span").first().boundingBox();
  expect(result.x + result.width).toBeLessThan(390);
});

test("compares unvalidated strategies by horizon without ranking them", async ({ page }, testInfo) => {
  const view = await open(page, SAMPLE);
  await expect(view.getByText("未通過驗證，只供研究")).toBeVisible();
  await expect(view.locator("#trader-status")).toContainText("3 個策略中有 2 個平倉未滿 30 筆，還不能比較好壞。");
  const rows = view.locator("#trader-table tr");
  await expect(rows).toHaveCount(4);
  await expect(rows.nth(3)).toContainText("什麼都不做平均買進同樣 2 個幣，未扣成本");
  await expect(rows.nth(3)).toContainText("−0.80%");
  await expect(rows.nth(0)).toContainText("50.00%");
  await expect(rows.nth(1)).toContainText("未滿 30 筆");
  await expect(view.locator("#trader-benchmark")).toContainText("−0.80%");
  await expect(view.locator("#trader-source")).toContainText("行情較舊的幣：ETH");
  await expect(view.locator("#trader-name")).toHaveText("突破 15 分鐘");
  await expect(view.locator("#trader-closed-table")).toContainText("停損");
  await testInfo.attach("traders", { body: await view.screenshot(), contentType: "image/png" });

  await view.locator("#trader-table button", { hasText: "突破 4 小時" }).click();
  await expect(view.locator("#trader-name")).toHaveText("突破 4 小時");
  await expect(view.locator("#trader-summary")).toContainText("長線，一筆最多持有 20 天");
  await expect(view.locator(".trader-detail .empty-block")).toContainText(["還沒有平倉的交易。"]);
  await view.locator("#trader-horizons button", { hasText: "中線" }).click();
  await expect(rows).toHaveCount(2);
  await expect(view.locator("#trader-name")).toHaveText("趨勢拉回 1 小時");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("says when the simulation has not started and hides unsafe data", async ({ page }) => {
  const view = await open(page, { ...SAMPLE, status: "WAITING", dataThroughMs: START - DAY,
    traders: SAMPLE.traders.map(row => ({ ...row, equityUsd: 10_000, open: [], closed: [], closedCount: 0, days: [] })) });
  await expect(view.locator("#trader-status")).toContainText("開始模擬");
  await expect(view.locator("#trader-chart")).toBeHidden();
  await page.unroute("**/data/research-traders.json");
  await page.route("**/data/research-traders.json", route => route.fulfill({
    json: { ...SAMPLE, safetyBoundary: { strategyValidated: true } } }));
  await page.locator("#refresh-button").click();
  await expect(view.locator("#trader-status")).toHaveText("目前讀不到可以核對的研究區結果。");
  await expect(view.locator("#trader-result")).toBeHidden();
});

test("ranks the analysts around the control account", async ({ page }, testInfo) => {
  const view = await open(page, SAMPLE, LEAGUE);
  await expect(view.locator("#trader-status")).toContainText("2 個分析師中有 2 個平倉未滿 30 筆，名次只是暫定。");
  const rows = view.locator("#trader-table tr");
  await expect(rows).toHaveCount(5);
  await expect(rows.nth(0)).toContainText("第 1 名做多最強、做空最弱");
  await expect(rows.nth(1).locator("th")).toHaveText("敢敢主管（大膽）：用未合格但最接近的策略");
  await expect(rows.nth(2)).toContainText("對照組");
  await expect(rows.nth(2)).not.toContainText("名對照組");
  // The market stands where its return belongs, without a place of its own.
  await expect(rows.nth(3)).toContainText("什麼都不做");
  await expect(rows.nth(3)).not.toContainText("名");
  await expect(rows.nth(4)).toContainText("第 2 名突破 1 小時");
  await expect(view.locator("#trader-summary")).toContainText("已收資金費 US$1.50");
  await testInfo.attach("league", { body: await view.screenshot(), contentType: "image/png" });

  await rows.nth(0).locator("button").click();
  await expect(view.locator("#trader-summary")).toContainText("每天依強弱調整一次持有的幣。");
  await expect(view.locator("#trader-open-table")).toContainText("DOGE（做空）");
  await rows.nth(1).locator("button").click();
  await expect(view.locator("#trader-summary")).toContainText("300 組幣種和週期中，80 組有策略可用");
  await expect(view.locator("#trader-open-table")).toContainText("4 小時，上漲、波動縮小突破（過去 412 筆，平均 0.06R，未合格）");
  await testInfo.attach("head", { body: await view.screenshot(), contentType: "image/png" });
  await rows.nth(4).locator("button").click();
  await expect(view.locator("#trader-summary")).toContainText("已付資金費 US$2.50");
  await rows.nth(2).locator("button").click();
  await expect(view.locator("#trader-trades")).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

  await view.locator(".trader-records summary").click();
  await view.locator("#trader-groups button", { hasText: "固定策略" }).click();
  await expect(view.locator("#trader-name")).toHaveText("突破 15 分鐘");
  await expect(rows.nth(0)).not.toContainText("第 1 名");
});

test("explains a position that is bought on spot and sold as a contract", async ({ page }, testInfo) => {
  const row = trader("hedged-funding", "資金費率對沖", "LONG", null, 10_040, 1);
  const league = { ...LEAGUE, traders: [{
    ...row, style: "HEDGED", open: [{ ...row.open[0], side: "HEDGED" }],
    closed: [{ ...row.closed[0], side: "HEDGED", exitReason: "funding" }] }] };
  const view = await open(page, SAMPLE, league);
  await view.locator("#trader-table button", { hasText: "穩穩" }).click();
  await expect(view.locator("#trader-summary")).toContainText("買現貨，同時放空一樣多的合約");
  await expect(view.locator("#trader-open-table")).toContainText("BTC（對沖）");
  await expect(view.locator("#trader-closed-table")).toContainText("資金費率變低");
  await testInfo.attach("hedged", { body: await view.screenshot(), contentType: "image/png" });
});

test("explains an analyst that ranks the coins by their funding", async ({ page }) => {
  const row = trader("funding-rank", "做多低費率、放空高費率", "LONG", null, 10_020, 1);
  const league = { ...LEAGUE, traders: [{
    ...row, style: "FUNDING_RANKING", closed: [{ ...row.closed[0], exitReason: "funding_ranking" }] }] };
  const view = await open(page, SAMPLE, league);
  await view.locator("#trader-table button", { hasText: "阿算" }).click();
  await expect(view.locator("#trader-summary")).toContainText("買最低的三分之一，放空最高的三分之一");
  await expect(view.locator("#trader-closed-table")).toContainText("資金費率排名改變");
});

test("draws the entry and the exit of a trade and opens an analyst from the overview", async ({ page }, testInfo) => {
  const HOUR = 3_600_000;
  const analyst = trader("breakout-1h", "突破 1 小時", "SWING", 120, 9_700, 1);
  const league = { ...LEAGUE, dataThroughMs: START + 3 * DAY, traders: [{ ...analyst, candidateId: "sr-v0-1-0080-db342e6b888e",
    open: [], closed: [{ ...analyst.closed[0], exitedAtMs: START + DAY + 10 * HOUR, side: "LONG" },
      { ...analyst.closed[0], enteredAtMs: START + DAY + 5 * HOUR, exitedAtMs: START + DAY + 9 * HOUR, side: "SHORT", netPnlUsd: 5 }] }] };
  const plan = { status: "WAIT", reason: "NO_SETUP" };
  await page.route("**/data/coin-plans/index.json", route => route.fulfill({ json: {
    schema: "qookey-coin-plans-v0.1", authority: false, mode: "RESEARCH_DISPLAY_ONLY", status: "READY", source: "PIONEX_PUBLIC",
    generatedAtMs: START, pricesAtMs: START, regime: null, safetyBoundary: { strategyValidated: false },
    coins: [{ id: "ETH", symbol: "ETH_USDT_PERP", market: "PERP", class: "crypto", file: "eth-file", price: 2950, open24h: 2900,
      charts: ["1H"], plans: { "1H": plan, "4H": plan, "1D": plan, "1W": plan } }] } }));
  await page.route("**/data/coin-plans/bars/eth-file-1H.json", route => route.fulfill({ json: {
    schema: "qookey-coin-bars-v0.1", authority: false, source: "PIONEX_PUBLIC", id: "ETH", period: "1H", complete: true,
    startMs: START - 3 * DAY, stepMs: HOUR,
    bars: Array.from({ length: 144 }, (_, i) => [2900 + i, 2910 + i, 2890 + i, 2902 + i, 10]) } }));
  await page.route("**/data/research-seven.json", route => route.fulfill({ json: { ...SEVEN, status: "WAITING" } }));
  await page.route("**/data/research-league.json", route => route.fulfill({ json: league }));
  await page.goto("./");
  const first = page.locator("#home-analyst-list li").first();
  await expect(first).toContainText("小衝突破 1 小時");
  await expect(page.locator("#home-analyst-market")).toContainText("−0.80%。1 位中有 0 位贏過它。");
  const more = page.locator("[aria-controls=home-analyst-list]");
  if (await more.isVisible()) await more.click();
  await first.locator("a").click();
  await expect(page).toHaveURL(/#traders\/breakout-1h$/);
  await expect(page.locator('.sub-nav[data-group="account"] .active')).toHaveText("分析師 PK");
  await expect(page.locator("#trader-name")).toHaveText("小衝：突破 1 小時");
  await expect(page.locator("#trader-character")).toContainText("急性子");
  await expect(page.locator("#trader-guide-entry")).toContainText("前 55 根的最高價");
  const chart = page.locator("#trader-trade-chart");
  await expect(chart.locator(".trade-mark.long")).toHaveCount(1);
  await expect(chart.locator(".trade-mark.short")).toHaveCount(1);
  await expect(chart.locator(".trade-mark.exit")).toHaveCount(2);
  await expect(chart.locator(".trade.chosen")).toHaveClass(/lost/);
  for (const theme of ["", "th-lime", "th-dark"]) {
    const contrasts = await chart.evaluate((element, name) => {
      const root = document.documentElement;
      const before = root.className;
      root.className = name;
      const luminance = colour => colour.match(/[\d.]+/g).slice(0, 3).map(part => part / 255)
        .map(part => (part <= .04045 ? part / 12.92 : ((part + .055) / 1.055) ** 2.4))
        .reduce((sum, part, index) => sum + part * [.2126, .7152, .0722][index], 0);
      const found = [...element.querySelectorAll(".trade-mark")].map(mark => {
        const { color, backgroundColor } = getComputedStyle(mark);
        const [dark, light] = [luminance(color), luminance(backgroundColor)].sort((a, b) => a - b);
        return (light + .05) / (dark + .05);
      });
      root.className = before;
      return found;
    }, theme);
    expect(contrasts, theme).toHaveLength(4);
    expect(Math.min(...contrasts), theme).toBeGreaterThanOrEqual(4.5);
  }
  await expect(page.locator("#trader-trade-story")).toContainText("原因是停損");
  await testInfo.attach("trade", { body: await page.locator("#trader-trade").screenshot(), contentType: "image/png" });
  await page.locator('#trader-trade-steps [data-step="1"]').click();
  await expect(page.locator("#trader-trade-place")).toHaveText("第 2 筆，共 2 筆");
  await expect(chart.locator(".trade.chosen")).toHaveClass(/won/);
  await page.locator('#trader-trade-periods [data-trade-period="4H"]').click();
  await expect(page.locator("#trader-trade-note")).toContainText("這個週期目前沒有這個幣的 K 線");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("does not rank an analyst that joined later", async ({ page }, testInfo) => {
  const row = trader("new-listing-short", "放空剛上市的新幣", "LONG", null, 10_500, 1);
  const league = { ...LEAGUE, lateTraders: [{ ...row, style: "NEW_LISTING_SHORT", startMs: START + 2 * DAY,
    hedgePnlUsd: -12.5, days: [], open: [{ ...row.open[0], coin: "NEWCOIN", side: "SHORT" }],
    closed: [{ ...row.closed[0], side: "SHORT", exitReason: "new_listing" }] }] };
  const view = await open(page, SAMPLE, league);
  const rows = view.locator("#trader-table tr");
  await expect(rows.nth(0)).toContainText("12/25 加入冷水放空剛上市的新幣");
  await expect(rows.nth(1)).toContainText("第 1 名");
  await rows.nth(0).locator("button").click();
  await expect(view.locator("#trader-summary")).toContainText("不和其他分析師排名次");
  await expect(view.locator("#trader-summary")).toContainText("舊幣那一邊目前損益 −US$12.50");
  await expect(view.locator("#trader-open-table")).toContainText("NEWCOIN（做空）");
  await expect(view.locator("#trader-closed-table")).toContainText("放空滿 14 天");
  await testInfo.attach("late", { body: await view.screenshot(), contentType: "image/png" });
});

test("no longer shows the score models", async ({ page }) => {
  const view = await open(page, SAMPLE);
  await expect(view.locator("#trader-groups button")).toHaveText(["新的分析師", "先前的分析師", "固定策略"]);
  await page.goto("./#strategy");
  await page.locator("summary", { hasText: "策略規則與參數" }).click();
  await expect(page.locator(".strategy-risk-panel")).toContainText("3x");
  await expect(page.locator("#score-models")).toHaveCount(0);
});

test("shows the new analysts first and keeps the earlier ones in the records", async ({ page }, testInfo) => {
  const view = await open(page, SAMPLE, LEAGUE, { ...SEVEN, failedAnalysts: [
    { id: "brandt", name: "日線大箱子突破", inspiredBy: "Peter Brandt", step: "CALCULATE" }] });
  const rows = view.locator("#trader-table tr");
  await expect(rows).toHaveCount(3);
  await expect(rows.nth(0)).toContainText("第 1 名CryptoCred（單招版）掃過昨日低點後收回參考其公開做法的模擬策略，非本人操作或背書");
  await expect(rows.nth(2)).toContainText("什麼都不做");
  await expect(view.locator("#trader-horizons")).toBeHidden();
  await expect(view.locator("#trader-preparing li")).toContainText([/Peter Brandt.*非本人操作或背書.*這次計算失敗/, /Sam.*非本人操作或背書.*準備中/]);
  await expect(view.locator("#trader-groups")).toBeHidden();
  await rows.nth(0).locator("button").click();
  await expect(view.locator("#trader-summary")).toContainText("非本人操作或背書");
  await expect(view.locator("#trader-summary")).toContainText("送出 9 張單，其中 4 張沒等到價格，不算交易。正在等的單：SOL 放空 108。");
  await expect(view.locator("#trader-summary")).toContainText("建議先看這一招。要改就另開新版本並排比較，這個帳戶不變。到那時贏過不交易，沒贏過持有比特幣。");
  await expect(view.locator("#trader-benchmark")).toContainText("只買比特幣是 +2.50%。做法很像、只能當成一種意見的：CryptoCred（單招版）和AOA（單招版）。");
  await expect(view.locator("#trader-guide-own")).toHaveText("不追價。");
  await expect(view.locator("#trader-guide-knowledge")).toHaveText("平均真實波幅");
  await expect(view.locator("#trader-guide-missing")).toHaveText("週線版（歷史不夠長）");
  await expect(view.locator("#trader-summary")).toContainText("美元流動性比 13 週前少 1.2%");
  await expect(view.locator("#trader-summary")).toContainText("算錢被抽走，只拿現金。");
  await view.locator("#trader-closed-table button").click();
  await expect(view.locator("#trader-trade-story")).toContainText("先以 3,100 出場 50%（停利）");
  await expect(view.locator("#trader-closed-table")).toContainText("強趨勢買淺回檔進場時 4 小時線：上漲、波動放大");
  await testInfo.attach("seven", { body: await view.screenshot(), contentType: "image/png" });
  await rows.nth(1).locator("button").click();
  await expect(view.locator("#trader-guide-own")).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await view.locator(".trader-records summary").click();
  await view.locator("#trader-groups button", { hasText: "先前的分析師" }).click();
  await expect(rows).toHaveCount(5);
  await expect(view.locator("#trader-preparing")).toBeHidden();
  await page.goto("./#overview");
  await expect(page.locator("#home-analyst-list li")).toHaveCount(2);
  await expect(page.locator("#home-analyst-list li").first()).toContainText("非本人操作或背書");
  await expect(page.locator("#home-analyst-market")).toContainText("另外 1 位準備中。");
});

test("shows what top earned by hearing the others and by its own ideas", async ({ page }) => {
  const view = await open(page, SAMPLE, LEAGUE, { ...SEVEN, overlap: [], traders: [{ ...SEVEN.traders[1],
    ...trader("top", "聽七位，也有自己的想法", "LONG", 4320, 10_050, 2), inspiredBy: "top", main: true, waiting: [], parts: [
      { name: "聽七位", tradeCount: 3, closedCount: 2, netPnlUsd: 80, averageR: 0.4 },
      { name: "自己想的", tradeCount: 0, closedCount: 0, netPnlUsd: 0, averageR: null }] }] });
  await view.locator('[data-trader="top"]').click();
  await expect(view.locator("#trader-summary")).toContainText("top 是這個專案自己設計的第八位");
  await expect(view.locator("#trader-summary")).toContainText("聽七位：3 筆，淨損益 +US$80.00。自己想的：還沒有交易。");
  await expect(view.locator("#trader-table")).not.toContainText("非本人操作或背書");
});

test("says how much of a trade is borrowed and where it would be taken away", async ({ page }) => {
  await open(page);
  const story = await page.evaluate(() => tradeStory({ coin: "BTC", side: "LONG", enteredAtMs: 1, entryPrice: 100,
    notionalUsd: 3000, netPnlUsd: 30, leverage: 3, ownMoneyUsd: 1000, liquidationPrice: 67.4 }));
  expect(story).toContain("其中押自己的");
  expect(story).toContain("（3 倍合約），強制平倉價 67.4。");
});

test("ranks only the main account of each analyst and keeps the others beside it", async ({ page }) => {
  const row = (id, equity, more = {}) => ({ ...SEVEN.traders[1], ...trader(id, "箱子", "SHORT", 6, equity, 2), inspiredBy: "AOA", waiting: [], ...more });
  const view = await open(page, SAMPLE, LEAGUE, { ...SEVEN, overlap: [], preparing: [], traders: [
    row("aoa-main", 9_900, { main: true, sizing: "比特幣和以太幣各最多用一半資金。" }),
    row("brandt-main", 10_200, { main: true, inspiredBy: "Peter Brandt" }), row("aoa-full", 10_900)] });
  const rows = view.locator("#trader-table tr");
  await expect(rows).toHaveCount(4);
  await expect(rows.nth(0)).toContainText("第 1 名Peter Brandt");
  await expect(rows.nth(3)).toContainText("比較用AOA（共同 0.5% 對照）");
  await view.locator('[data-trader="aoa-main"]').click();
  await expect(view.locator("#trader-summary")).toContainText("資金做法：比特幣和以太幣各最多用一半資金。");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.goto("./#overview");
  await expect(page.locator("#home-analyst-list li")).toHaveCount(2);
});
