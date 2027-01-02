# Q 研究 (Crypto Autopilot dashboard)

This directory contains the read-only Traditional Chinese dashboard shell defined by `docs/DASHBOARD_V0_1.md`.

## Local preview

From the repository root:

```bash
python -m http.server 4173 -d web
```

Then open:

```text
http://127.0.0.1:4173/
```

A local HTTP server is required because the dashboard loads `web/data/dashboard.json` with `fetch()`.

## Authority boundary

`web/data/dashboard.json` is a checked-in **safe fixture** for local/static testing. It explicitly declares `authority=false`; it is not a Repository authority and must never be interpreted as one.

The deployed GitHub Pages site is different: CI copies the static shell, rebuilds a normalized snapshot from frozen Repository authorities, then applies the latest authority overlay before deployment:

```text
frozen receipts/configs + workflow topology + PROJECT_STATUS.md
                 |
                 v
scripts/build_dashboard_authority_snapshot.py
                 |
                 v
scripts/apply_dashboard_latest_authority.py
                 |
                 v
_site/data/dashboard.json
```

CI also rebuilds the non-authoritative research calendar from the current
versioned Repository sources before publishing:

```text
V0.10 cutover + Crypto Core 100 V0.1.2 + prepared Paper successor
       + Strategy Research Loop / Edge configs
       + continuous-learning roadmap + SState evidence boundary
                 |
                 v
scripts/build_research_calendar_projection.py
                 |
                 v
_site/data/research-calendar.json
```

The Data Health view also rebuilds a safe aggregate alternative-assets
projection from the V0.1 candidate registry plus the current V0.2 authority:

```text
125-candidate registry + V0.2 observability config/receipt
                 |
                 v
scripts/build_alternative_assets_projection.py
                 |
                 v
_site/data/alternative-assets.json
```

The checked-in and deployed projection begins as `WAITING_FIRST_RUN`. It shows
candidate counts and a planning-only capacity estimate, never raw symbol rows.
The scheduled catalog workflow stores its sanitized run projection in R2 and a
short-lived Actions artifact but is not allowed to deploy Pages. A future site
refresh from actual evidence needs a reviewed Repository change; no browser R2
access or schedule-driven Pages mutation is implied.

The Strategy view is rebuilt from the six current Repository strategy and
analysis configs rather than from copied or hard-coded UI values:

```text
baseline + technical + shadow + research loop + edge + parameter sweep
                 |
                 v
scripts/build_strategy_projection.py
                 |
                 v
_site/data/strategy.json
```

Both generated projections contain an explicit UTC generation time. The UI
converts only that supplied value to Asia/Taipei. It never substitutes the
browser load time when the source timestamp is missing. The latest simulated
decision comes only from the account ledger. A missing value remains visibly
unavailable.

The generated deployed snapshot also declares `authority=false`. It is a **read-only normalized view** of Repository authority, not a new authority source. If the dashboard conflicts with `PROJECT_STATUS.md` or a frozen receipt/config, the Repository authority wins.

Current generated status includes Funding V0.2 materialization PASS, frozen R2 usage inventory, Equivalence V0.1 definitive FAIL, Render V0.5/V0.6 transport evidence, V0.8 shared-secret PASS, V0.9 authenticated relay-smoke PASS, **V0.10 effective metadata-capture cutover**, the current Strategy Research Loop / Edge Validation `PREPARED_RESEARCH_ONLY` state, metadata stability `NOT_YET_RUN`, replacement holdout `FROZEN_UNOPENED`, and PAPER-ONLY trading boundaries.

V0.11 metadata-stability evaluator rules are already **PREPARED / FROZEN BEFORE PRODUCTION EVIDENCE**, but production R2 evaluation is still unauthorized. Therefore the dashboard must continue to show metadata stability as `NOT_YET_RUN`; evaluator readiness is not a stability result.

V0.10 metadata capture being `AUTHORIZED` on the dashboard means only the frozen public-provider metadata collection path is authorized. It does not mean holdout access, source switching, trade-plan authorization or live trading is authorized.

## Simulated account

```text
paper-continuous-v0-1 branch (append-only ledger)
                 |
                 v
scripts/build_paper_account_projection.py
                 |
                 v
_site/data/paper-account.json
```

Pages rebuilds this view after each run of the recurring Paper account and in
every other build. The script checks the digest, state and order of every recorded
decision with the ledger's own reader. If one check fails, the view says so and
shows no number. It reads no market data and writes nothing back.

Win rate, profit factor and drawdown stay empty until the account has traded.
Until then the curve is flat, and the text above it says why. A hollow dot on the curve is
a decision without a trade. A table without rows shows one sentence instead. Equity is known only
at decision times, so the drawdown and the curve miss moves in between. The
checked-in file is an empty fixture with status `NOT_BUILT`.

The daily market charts show the closes that the account stored to judge the
market regime, with the source and licence that the ledger records. The price
charts under Paper Trades have one point per decision hour.

## Secret and execution boundary

The browser and generated fixture must never receive:

- Pionex or Binance API secrets;
- Render relay token values;
- R2 S3 credentials;
- Cloudflare account credentials;
- unrestricted private R2 access;
- live-order credentials or endpoints.

The dashboard is display-only. It has no authority or control surface to trigger V0.10 capture, run V0.11 production evaluation, change schedules, write R2, open holdout data, switch providers, create trade plans or enable live execution.

The site publishes `data/paper-training.json`, but no page shows it. That
training on public market data was never activated, so its empty sections were
removed on 2026-12-25. The simulated account has its own ledger and view.

Persistent generated historical datasets are kept online in the authorized R2
namespaces; GitHub Actions runner files are disposable and removed after
verified publication. Raw training history is not copied into the dashboard and
must remain provider-separated from Pionex evidence.

## Interface direction

The look follows the design that Q handed over on 2026-12-22: three themes, a coloured
opening, square blocks with a thin dark border and a name bar, and one status bar at the
bottom of the screen. The pages of a section stand on the line at the top. Its first page
opens with one sentence and up to four figures, so that content is on the first screen. The
other pages start with their content.

The addresses of two former pages, `#signals`, `#backtests` and
`#backtests-evidence`, open the strategy page. A phone lists ten strategies
first, and one button shows the rest.

The original generated cloud-garden artwork at
`web/assets/images/cloud-garden-v4.jpg` is decorative only and has no authority
or model-input role. The three unused predecessor images were removed from the
current tree during V0.1 project convergence; Git history retains them.

The overview shows what is running now. The other views preserve the complete
read-only inspection surface.
The research calendar is rendered from the safe, non-authoritative
`web/data/research-calendar.json` projection. That file records its Repository
lineage, exact Asia/Taipei windows and safety boundary. Client-side time logic
may label a stage as upcoming, in progress or past its window, but it never
infers that evidence passed. `docs/CONTINUOUS_LEARNING_ROADMAP_V0_1.md` remains
the roadmap source and Repository authorities still win every conflict.

The [48 versions of the 100-point score](../docs/SCORE_MODELS_V0_1.md) were
stopped on 2027-01-01 and are no longer shown, like the old score and its SState
gate. The Strategy view shows the current research layer: 120 pre-registered candidates
across four families and three horizons, six Edge validation methods, Shadow
feature-group ablations and the still-undefined parameter-sweep framework.
That projection remains synthetic/research-only and cannot promote a model.

`web/data/research-evidence.json` defines the fail-closed display contract for
Backtest Evidence. No page shows it while it is empty. Its `positions` array stays empty, because positions come from
the simulated account below. The checked-in fixture contains no
positions or backtests and keeps backtest admission false. Future generated
evidence may populate those arrays only when its Repository lineage and
paper-only safety boundary are supplied.

`web/data/research-evidence.schema.json` freezes that browser contract. It
requires `authority=false`, provider and dataset lineage for backtests, a
64-character run SHA, and an all-false safety boundary. The schema does not
authorize a producer, R2 access, holdout access, backtest admission, trade plans
or live trading. Until a separately versioned Repository authority exists, CI
publishes only the fail-closed empty fixture.

## Views

The main menu has seven sections. The pages of a section are tabs inside it, and
each page keeps its own address, such as `#positions`. A phone opens the menu with one
button. The time beside the page name is the time of that section's own records, and
pressing it reads them again.

- Overview: four state figures, the market, the simulated account, and the
  coins that moved most
- Market: the table of all coins. A click opens the details of a coin. See the section below
- Trading plans: the plan that fits each coin on 1H, 4H, 1D and 1W. See the section below
- K 線圖: the bars of one coin with indicators and drawing tools. See the section below
- Simulated account: Performance Center, Paper Positions, and Paper Trades with
  every decision. The coloured part above the three tabs is the same for all of them:
  the equity, the result so far, the win rate and the largest drawdown
- Strategy research: the coloured part shows how many strategies there are, how many
  passed each stage and one bar by research state. The stages are never added up. Below is
  a list on the
  left and the chosen strategy on the right with its reason, saved figures and
  yearly returns. Signals and backtest evidence are
  one closed section at the end. Forecasts have their own tab.
  A line is the median return of all tested
  candidates, the shaded area runs from the worst to the best, and a table
  repeats the numbers. A selected candidate gets its own line into the year
  that tested it.
  `build_strategy_projection.py` reads them from the saved evaluation reports as
  `yearlyResults`. They are never mixed with the Paper account.
- System: the coloured part shows how many jobs are fine and names those that are not. Below
  is every scheduled job in plain words, the ones that need attention first, the
  latest run of each research task that has no schedule, and the verified data and
  model facts. Codes, run ids and history records wait
  in one closed section, 技術細節. Data Health and Risk & Gates have their own tabs.
  Each starts with a plain summary and keeps the original records in a closed section.

A tag has a coloured dot only when its state means something for the reader: red
for a failure, yellow for waiting, green for good. All other states are grey words.

## Market

`#market` holds the table of every coin that Pionex lists with a price. A click on a coin,
there or in the gainers and losers of the overview, opens its details in a window over the
table (`coin-detail.js`). `#market/BTC` opens the same window, and the Back button closes it.
It shows the live price, the changes, the candles, the state of the averages, the turnover and
the answer of the trading plans page, and it links to that page and to the K 線圖 page, where
the reader can draw. It reads the files that these pages read already, so it asks no provider
for anything.

## Themes

The reader picks one of three themes in the header of every page: 晴黃, 青檸 and
暗色. `theme.js` keeps the choice in the browser and changes the other open tabs with it. A
first visit follows the system: 暗色 in dark mode, otherwise 晴黃. The script loads before
the styles, so no other theme shows first.

`variables.css` holds every colour. Some colours keep one meaning in all themes: electric
blue for the main button and the selected item, cyan for long, magenta for short, yellow for
a warning. `tests/test_dashboard_themes.py` and `tests/browser/theme.spec.cjs` check that
each text has a contrast of at least 4.5 to 1 in every theme on every page.

## Movement

`motion.js` and `motion.css` move the page: the texts at the top rise in turn, figures count
up, lines are drawn, rows follow each other when a block first comes on the screen, and the
ticker runs. Blocks, rows, links and buttons answer a mouse.

The movement is always on. The page is still only when the system asks for less motion. No
content waits out of sight for a
movement, so the page is complete without the script. A figure always ends on exactly the text
that the page shows without movement.

The browser tests ask for less motion, so they read the page at rest. `motion.spec.cjs` turns
the movement on and checks it, together with the system setting.


## Fonts

The site serves its own copies of three open fonts, because it loads nothing from other
sites: Geist and Geist Mono for Latin letters and numbers, Noto Sans TC for Chinese. The
licences (SIL OFL 1.1) are in `web/assets/fonts/`. The Chinese file holds only the
characters in `characters.txt` beside it, which keeps it below 400 KB. A character that it
does not hold shows in a font of the system, which looks out of place in a heading.
`tests/test_dashboard_fonts.py` fails when the site writes a character that is not in the
list. Then add it to `characters.txt` and make the file again from the
[Google Fonts source](https://github.com/google/fonts/tree/main/ofl/notosanstc):

```bash
fonttools varLib.instancer NotoSansTC.ttf wght=300:700 -o tc.ttf
pyftsubset tc.ttf --text-file=web/assets/fonts/characters.txt --flavor=woff2 \
  --layout-features='*' --output-file=web/assets/fonts/noto-sans-tc.woff2
```

## Deployment shape

The `web/` directory is intentionally static. GitHub Actions builds the normalized authority view and deploys it to GitHub Pages. No client-side private API or secret-bearing backend is required.

GitHub Pages does not apply the Netlify/Cloudflare-style rules in
`web/_headers`. That file is retained only as a defense-in-depth template for a
future header-aware static host. The Pages deployment instead enforces the
policies that HTML can enforce directly: a restrictive Content Security Policy
meta element and `Referrer-Policy: no-referrer` through the document's referrer
meta element. Response-header-only controls such as `frame-ancestors`,
`X-Frame-Options`, `X-Content-Type-Options` and `Permissions-Policy` are not
claimed as enforced on GitHub Pages.

The active cloud-garden image is the only large visual asset in the current
tree and Pages artifact. Styles, scripts and images live under typed
`web/assets/` subdirectories; Repository projections remain under `web/data/`
because several frozen V0.10/V0.11 contracts reference those exact paths.

## Safety

The dashboard contains no real-money order action, no private exchange execution endpoint and no live-trading control. `PAPER-ONLY` is visible in the interface and provider provenance remains explicit.


## Overview

The overview answers what is running now and how it is going. The coloured part shows
the market state, the decisions of the last 24 hours, the number of healthy jobs and
the result of the health check. The health check watches the other jobs, so it fails as
long as one of them has trouble. Below it stand eight live figures of the
[whole market](../docs/MARKET_OVERVIEW_V0_1.md), four from Pionex and four from other
sources. The page reads these projections and adds no result of its own:

- `paper-account.json` for the account, its decisions and the daily market closes. A
  hollow dot is a decision without a trade.
- `coin-plans/market.json` for the ticker, the coins that moved most and the coin
  table: the hourly price, the prices behind the 1 hour, 4 hour, 1 day and 1 week change,
  and the 7-day line. The list shows the 50 coins with the most turnover, and one
  button shows the others. The [relay](../docs/PIONEX_PRICE_RELAY_V0_2.md) adds live
  prices for the rows on the screen, and for the 20 coins of the ticker while the
  figures at the top are on the screen. Coins without a price at Pionex are only counted.
  Since 2026-12-25 a row shows a spot market, as the owner asked, with its own changes and
  turnover: Binance first (`coin-plans/binance.json`), as on TradingView, then Pionex, marked
  「派網」. A coin without a spot market shows its perpetual, marked 「合約」. The rank and the
  turnover of the whole market add both markets of Pionex. Live prices of Binance come from
  `binance-spot.js` over one connection, for the same rows, with the price of a day ago in
  each message. Trading plans keep the prices of the perpetual, and
  the details of a coin say so.
- `coin-plans/index.json` for the tab with the coins that have a plan. The page reads it
  when that tab is opened. Each row links to the plan of its coin.
- `cloud-runs.json` for the scheduled jobs. The System page shows the last 12
  automatic runs of each job and how many failed in a row. A job whose later manual run
  succeeded is 「已修好，等下次執行」. The health check ends red when it finds trouble in another
  job; its steps at GitHub tell that apart from a check that broke.
- `site-check.json` for the red alert at the top of the overview.
  `scripts/build_site_check.py` makes it in the Pages build from the other files: when each
  source was last updated and results that contradict themselves. These are
  an account that changes by more than 30% in a day, money that is not the sum of its trades,
  trade prices outside the four-hour bar of their time in `coin-plans/bars`, and a stored day that comes out differently when it is
  calculated again. The page itself compares the times with the clock, so it also notices when
  the whole site stops. The alert is worked out on every load and leaves when the fault is
  gone. It sends no message. A calculation that is wrong but consistent can still pass.
  On a phone the analysts, the market charts and most of the smart money open with one tap.
  A source without any data is a fault too, except a contest within 30 hours of its start.
- `smart-money.json` for which coins a few well-known people and their companies
  bought or sold, what they said, and news about warnings by ZachXBT. It is empty in the repository. The Pages build
  replaces it with the newest view of `smart-money-v0-1.yml`. See `docs/SMART_MONEY_V0_1.md`.
- `strategy.json` for the number of strategies in each research state. The Strategy page
  shows the Shadow and Paper counts apart from them.
  It draws every strategy in one chart by the worst year of its best setting, with the
  recorded reason beside it, and answers from `marketStates` whether changing the strategy
  with the market helped. Only one saved report splits its results by market state.

## Trading plans

The page reads `coin-plans/index.json` and one small file for the chosen coin. The four
period cards count the coins of the chosen class whose averages stand in a rising or falling
order. A coin row names the present situation and marks each period with ▲ or ▼, so colour is
not the only sign. These marks are trends, not plans. The candlestick chart draws the entry,
stop and target of a plan. On a phone the chosen coin stands above the list. Nothing on this
page reaches the simulated account.

For crypto on 1H, 4H and 1D the dark box names the situation of the coin, the tested strategy
that fits it and what that strategy earned there after costs, or says that none fits.
`strategy-fit.js` writes that sentence and the table of all strategies below the chart, from
`strategy-fit.json` and the `fit` part of the coin's own file. Weekly bars and tokenized
stocks, funds and commodities were never compared. There the box says so, and a shape of the
chart counts as no plan.

Prices are hourly until the page has a trade of the pair. The open coin and the rows on the
screen then follow the live prices of the same relay connection as the overview:
`QookeyLiveMarket.follow(name, symbols)` names the pairs of one part of the page,
`livePrice(symbol)` returns the last trade, and the event `qookey-prices` tells once a second
which pairs changed. A bar shows the price between the stop and the target of a plan, and one
sentence says how far it has moved. A plan ends when the price passes its stop or its target.

`#plans/BTC` opens the plan of one coin. The part after the slash is the coin id, URL-encoded.

## Chart

`#chart/BTC` opens the chart of one coin. It uses
[KLineChart](https://github.com/klinecharts/KLineChart) 10.1.1 (Apache-2.0), kept in
`web/assets/vendor` with its licence and loaded only when the page is opened.

- The source is the spot market of Binance unless the reader picks another, since the owner
  asked on 2026-12-25 for the live price of TradingView, where they watch BINANCE:BTCUSDT. A
  coin that Binance does not have shows the spot market of Pionex, or else its perpetual, and
  the page says so. The price and the open bar follow every trade, drawn at most five times a
  second, with all decimals of the market. Closed Pionex bars come from
  `coin-plans/bars/`: 15M, 1H and 4H since 2026-09-04, 1D since the listing, and 1W. 30M joins
  the 15M bars; 3D and 1M join the daily bars. The owner did
  not want 15m and 3M, so the page has neither; 15M is only a file. From 4H on, the hourly bars and the live
  price add the bar that is still open. Spot files are named `SPOT-15M` and so on. A coin without a file shows the 90 bars of its plan,
  without volume.
- Every bar is later than the one before it and stands once. The library starts the chart anew
  for the loader, the coin and the period, so older bars are added only for the last start and
  only when they are older than the first bar. After a break of the connection, the missed bars
  are read before a newer one is added.
- Binance spot is there for crypto only. `binance-spot.js` reads it
  from the browser of the reader, without a key: up to 1,000 bars at a time from
  `data-api.binance.vision`, more when the reader scrolls back, and the open bar and the price
  from `data-stream.binance.vision`. Binance
  [allows](https://developers.binance.com/docs/binance-spot-api-docs/websocket-api/rate-limits)
  a weight of 6,000 a minute for one address, and a page of bars costs 2. It
  [allows](https://github.com/binance/binance-spot-api-docs/blob/master/web-socket-streams.md)
  300 connections in five minutes; the page holds one, waits longer after each failure and
  closes it when the tab is hidden. When a coin is missing there, or its price is more than 10%
  from Pionex, the chart shows Pionex and says so.
- Binance is for looking only: the chart, the market pages and the overview. Plans, strategies and the simulated account read
  Pionex, and the prices of a plan are those of its perpetual. They are drawn on every source, and
  the plan says whose prices they are. Bars shorter than a day of
  2026-08-28 to 2026-09-03 are never requested from either source.
- `chart-math.js` holds the indicators: EMA, SMA, Bollinger Bands, RSI, MACD and a
  nine-count. `tests/fixtures/chart_indicators_v0_1.json` holds them to the formulas of
  `technical.py`. They are for reading a chart. None of them is a validated signal.
- The page fills the screen between the header and the bar at the bottom. `chart-page.js`
  measures both. The row at the top shows the coin: price, change, highest and lowest price
  of the last 24 closed hourly bars, turnover and spread.
- The way to draw follows common charting sites: a new line is selected and a small bar
  changes its colour, width and dashes; undo and redo keep up to 100 steps for the open coin.
  Fibonacci has one colour for each level from 0 to 4.236. The colours are `--draw-*` in
  `variables.css`.
- The list beside the chart holds the starred coins (`qookey-watchlist`), then the largest
  turnover, 30 in all. It gives up its live prices when the page is left, because one
  connection carries 40 pairs for the whole site.
- Lines, periods and settings stay in the browser of the reader, under `qookey-chart` and
  `qookey-chart-lines`. They are never sent anywhere.
- The plan of the chosen period stands beside the chart, and its entry, stop and target are
  drawn on it from the bar that gave it. A plan that has ended is not drawn. Only 1H, 4H, 1D
  and 1W have plans.
  Below it stand the five strategies that did best in the present situation of the coin.
- The latest price follows the live relay as on the plans page.

## Coin logos

Coin logos are local files, because the page loads nothing from other sites. Their
sources and licences are in `web/assets/icons/coins/LICENSE.txt`. A coin gets a logo
only when its name can mean one coin. The others show their first letter.

A run that succeeded only means that the workflow finished. It says nothing
about a strategy, so the page says that next to the runs. A failed run carries a
cross as well as a colour.

Refresh reloads these same-origin projections. It does not query GitHub or R2.
The page shows the time of the last check, because a run that started after it is
not visible until the next Pages build.

The charts follow the guidance of
[Hallmark](https://github.com/Nutlope/hallmark) and Emil Kowalski's
[UI cheatsheet](https://github.com/emilkowalski/skills), both MIT. No code, font
or library from them is included.

## Forecast page

`web/data/forecasts.json` is built by `scripts/build_forecast_projection.py` from the saved
real-price comparison. Until that report exists, the page says that there is no result. The
builder refuses synthetic or unfinished forecasts. The page is research display only.

## Strategy comparison

`web/data/research-traders.json` is empty in the repository. The Pages build replaces it with
the newest view of `research-traders-v0-1.yml`. The strategies have not passed validation and
the page never ranks them. See `docs/RESEARCH_TRADERS_V0_1.md`.

`web/data/analyst-knowledge.json` is written by `scripts/build_knowledge_base.py` from the
knowledge base. `analyst-knowledge.js` shows it below the analysts, for reading only. Without the
file only that block goes away. Below each trade it also says how straight the price ran in the 20
closed bars before the entry, from the candles that the site already has.
