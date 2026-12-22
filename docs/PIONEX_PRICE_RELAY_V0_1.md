# Pionex price relay V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0. The owner approved a relay on
their Cloudflare free plan on 2026-12-22. The
[scope](../config/pionex_price_relay_v0_1.json) covers public prices for the
dashboard only.

Pionex refuses requests that come from a page on another site: no CORS permission
for REST and HTTP 403 for the WebSocket. The
[Worker](../workers/pionex-relay/index.mjs) reads the public REST tickers instead and
passes them to the dashboard. It holds no key and no storage, has no schedule and
cannot reach an account or an order. The simulated account does not use it, and its
own rule against Cloudflare is unchanged.

## What it returns

`GET /v1/pionex/usdt-perp` returns every USDT perpetual pair in one answer, 481 on
2026-12-22. Each row follows `columns`: symbol, last price, open, high, low and
turnover over 24 hours, and Pionex's time. A missing number is `null`.
`sourceTimeMs` is Pionex's time for the whole answer. If Pionex refuses or cannot be
reached, the answer is HTTP 503 with a fixed error code and no price.

## Free limits

[Workers Free](https://developers.cloudflare.com/workers/platform/limits/) allows
100,000 requests per day for the whole account and 10 ms of CPU time per request.
Above the daily limit Cloudflare returns an error. It does not bill a free account
for more. The project ceiling is
[75,000](../config/cloud_free_tier_policy_v0_1.json).

- All pairs come in one request, so more pairs do not add requests.
- A page that asks every 10 seconds all day uses 8,640 requests. The page must stop
  while its tab is hidden, and slow down after a daily share.
- Requests to Pionex are not counted by Cloudflare. Visitors on the same Worker
  instance share one answer for 10 seconds. After a refusal the instance waits 120
  seconds, after another failure 30 seconds.
- Any visitor can call the address, and a refused call still counts. The check of
  the site's origin protects Pionex, not the daily allowance.

## Deployment

Cloudflare builds the Worker from this public repository, so no Cloudflare key is
stored in GitHub or given to an agent. The connection uses the root directory
`workers/pionex-relay` and the default deploy command `npx wrangler deploy`. Two
settings keep other work from starting a build:

- Build watch path `workers/pionex-relay/*`
- Preview builds off

The owner deployed it on 2026-12-22 at `qookey-pionex-relay.q-oo109.workers.dev`.
The dashboard's script and its content security policy name this address.

To stop the relay, delete the Worker `qookey-pionex-relay` in Cloudflare or turn off
its `workers.dev` address. The simulated account keeps running.
