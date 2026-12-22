# Live market view V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0. The owner asked for live prices
on 2026-12-22. The [scope](../config/live_market_view_v0_1.json) is display only.

An open dashboard page connects straight to Pionex's documented
[public WebSocket](https://www.pionex.com/docs/api-docs/futures-websocket/public-stream.md)
and shows the last trade, mark price, index price and next funding rate. The feed
needs no key. The client is
[`live-market.js`](../web/assets/js/live-market.js). It has no order, account or
write path. The simulated account keeps its own REST snapshots and never reads
this view.

## Why no relay

Draft PR #1037 read Pionex's REST API from the page. The browser blocks that,
because the response does not allow the site's origin (CORS). CORS does not apply
to WebSocket connections, so the page can use the public stream without a server in
between.

## Data format

```js
const live = QookeyLiveMarket.start({ symbols: ["BTC_USDT_PERP"], onUpdate });
live.stop();
```

`onUpdate` receives one snapshot about once a second:

| Field | Meaning |
| --- | --- |
| `schema`, `source`, `authority` | `qookey-live-market-v0.1`, `PIONEX_PUBLIC_WEBSOCKET`, `false` |
| `status` | `CONNECTING`, `LIVE`, `STALE`, `PAUSED`, `OFFLINE` or `UNAVAILABLE` |
| `receivedAtMs` | Browser time of the last valid price message |
| `markets[].lastPrice`, `lastTradeAtMs` | Newest public trade |
| `markets[].markPrice`, `markPriceAtMs`, `indexPrice` | Newest index message |
| `markets[].nextFundingRate`, `nextFundingAtMs` | Estimate, as a fraction |

A value that has not arrived is `null`. The last known price stays in place when
the status is no longer `LIVE`, so the page must show the status next to it.

## Limits

- One connection per visible page and at most 10 symbols. Pionex allows
  [10 connections per IP address and 5 messages per second](https://www.pionex.com/docs/api-docs/futures-websocket/general-info/limits.md).
- A tab in the background disconnects after 30 seconds.
- 30 seconds without a price is `STALE`. 45 seconds without any message starts a
  new connection. Failed attempts wait 2, 5, 15, 60 and then 300 seconds.
- Nothing is recorded while no page is open. The stream has no 24-hour change.

## If Pionex stops accepting the page

The view then shows `UNAVAILABLE`. It does not switch to another exchange. A relay
on Cloudflare needs the owner's approval, because the project's
[free-tier policy](../config/cloud_free_tier_policy_v0_1.json) and Paper rules do
not cover it. The estimate for that case, with limits read on 2026-12-22:

| Option | Daily use | Free limit | Project ceiling |
| --- | --- | --- | --- |
| Worker that caches the REST tickers for 10 seconds | 8,640 requests per page open all day | [100,000 requests](https://developers.cloudflare.com/workers/platform/limits/) | 75,000, about 8 such pages |
| Durable Object that holds one stream all day | 10,800 GB-s (128 MB) | [13,000 GB-s](https://developers.cloudflare.com/durable-objects/platform/pricing/) | Not allowed by the policy. 83% of the free limit |
