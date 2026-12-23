# Pionex price relay V0.2

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0. The owner approved a relay on
their Cloudflare free plan on 2026-12-22 and deployed it that day at
`qookey-pionex-relay.q-oo109.workers.dev`. The
[scope](../config/pionex_price_relay_v0_2.json) covers public prices for the
dashboard only.

Pionex refuses requests that come from a page on another site: no CORS permission
for REST and HTTP 403 for the WebSocket. The
[Worker](../workers/pionex-relay/index.mjs) opens Pionex's public WebSocket instead
and joins it to the dashboard's connection. It holds no key and no storage, has no
schedule and cannot reach an account or an order. The simulated account does not use
it, and its own rule against Cloudflare is unchanged.

## Why V0.1 was replaced

V0.1 read the REST tickers. On 2026-12-22 Pionex answered all 20 checks of the
deployed Worker with HTTP 429, from 09:41 to 09:50 UTC and again at 10:51. The same
request worked from a GitHub-hosted machine. Pionex
[limits each address](https://pionex-doc.gitbook.io/apidocs/restful/general/rate-limit)
and extends the ban with every further request. Workers of all Cloudflare customers
appear to share one address, so waiting longer does not help. The REST route is
removed.

## What it passes on

`/v2/pionex/stream` is Pionex's own public stream. The overview page subscribes to
the `TRADE` topic of the pairs on the screen, and of 20 more for the
[market overview](MARKET_OVERVIEW_V0_1.md), at most 40, and answers Pionex's `PING`
with `PONG`. The [hourly coin list](../config/coin_plan_view_v0_1.json) supplies the
other pairs, the earlier prices and the turnover. If Pionex refuses the
connection, the relay answers HTTP 503 with a fixed error code and the page keeps the
hourly prices, marked as old.

Pionex closes a connection that sends too many requests at once: 120 failed, five or
ten a second worked. The page sends five a second. Pionex also documents at most
[10 connections per address](https://pionex-doc.gitbook.io/apidocs/websocket/general-info).
Cloudflare customers may share that address, so a refusal is possible at busy times.

The same Worker also answers `/v1/market` for the market overview.

## Check of the deployed stream

On 2026-12-22 at 11:02 UTC the deployed relay delivered BTC and ETH trades from
Pionex. Once the deployment had reached all of Cloudflare's servers, every further
connection was accepted. The page itself then showed live prices for its ten pairs in
a desktop and a phone browser, with the real relay and the site's origin.

## Free limits

[Workers Free](https://developers.cloudflare.com/workers/platform/limits/) allows
100,000 requests per day for the whole account. Above that Cloudflare returns an
error. It does not bill a free account for more. The project ceiling is
[75,000](../config/cloud_free_tier_policy_v0_1.json).

- One connection counts as one request. Its messages and its duration
  [do not count](https://developers.cloudflare.com/workers/platform/pricing/).
- The page must close the connection while its tab is hidden, and wait longer after
  each failed attempt.
- Any visitor can call the address, and a refused call still counts. The check of
  the site's origin protects Pionex, not the daily allowance.

## Deployment

Cloudflare builds the Worker from this public repository, so no Cloudflare key is
stored in GitHub or given to an agent. The connection uses the root directory
`workers/pionex-relay` and the default deploy command `npx wrangler deploy`. Settings
under Build, read in Cloudflare on 2026-12-22:

- Preview builds are off. While they were on, `npx wrangler preview` failed on every
  pull request.
- The build watch path is `workers/pionex-relay/*` since 2026-12-23, so only a change to
  the relay deploys it again. Before that, every merge made open pages reconnect.

To stop the relay, delete the Worker `qookey-pionex-relay` in Cloudflare or turn off
its `workers.dev` address. The simulated account keeps running.
