# Live market view V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0. The owner asked for live prices
on 2026-12-22. The [scope](../config/live_market_view_v0_1.json) is display only.

An open dashboard page connects straight to Binance's public
[market-data-only WebSocket](https://developers.binance.com/en/docs/products/spot/faqs/market_data_only)
and shows spot prices about once a second. It needs no key and no server. The
client is [`live-market.js`](../web/assets/js/live-market.js). It has no order,
account or write path.

## Binance here, Pionex in the account

The simulated account trades and values its positions on Pionex public data only.
This view never feeds it. The page labels these prices as Binance spot, and they
differ slightly from the Pionex perpetual prices in the account.

Pionex does not serve its data to pages on other sites. On 2026-12-22:

| Check from the site's origin | Result |
| --- | --- |
| Pionex REST in Chromium | Blocked, no CORS permission. The same as in draft PR #1037 |
| Pionex WebSocket | HTTP 403. The same request without an origin was accepted |
| Binance market-data REST in Chromium | HTTP 200, any origin allowed |
| Binance market-data WebSocket in Chromium | Accepted. 169 messages for five markets in 40 seconds |

A Pionex price would therefore need a relay.

## Data format

```js
const live = QookeyLiveMarket.start({ symbols: ["BTCUSDT"], onUpdate });
live.stop();
```

`onUpdate` receives one snapshot about once a second:

| Field | Meaning |
| --- | --- |
| `schema`, `source`, `authority` | `qookey-live-market-v0.1`, `BINANCE_SPOT_PUBLIC_WEBSOCKET`, `false` |
| `status` | `CONNECTING`, `LIVE`, `STALE`, `PAUSED`, `OFFLINE` or `UNAVAILABLE` |
| `receivedAtMs` | Browser time of the last valid price |
| `markets[].lastPrice`, `eventAtMs` | Last price and Binance's time for it |
| `markets[].change24hPct`, `high24h`, `low24h` | Rolling 24 hours |

A value that has not arrived is `null`. The last known price stays in place when
the status is no longer `LIVE`, so the page must show the status next to it.

## Limits

- One connection per visible page and at most 10 symbols.
- A tab in the background disconnects after 30 seconds.
- 30 seconds without a price is `STALE`, 45 seconds starts a new connection.
  Failed attempts wait 2, 5, 15, 60 and then 300 seconds.
- If Binance refuses the page, the view shows `UNAVAILABLE`. It does not switch to
  another exchange.
- Nothing is recorded, and nothing runs while no page is open.

## If the owner wants Pionex prices instead

That needs a relay on Cloudflare, the owner's approval and a new version of this
scope. The estimate, with limits read on 2026-12-22:

| Option | Daily use | Free limit | Project ceiling |
| --- | --- | --- | --- |
| Worker that caches the REST tickers for 10 seconds | 8,640 requests per page open all day | [100,000 requests](https://developers.cloudflare.com/workers/platform/limits/) | [75,000](../config/cloud_free_tier_policy_v0_1.json), about 8 such pages |
| Durable Object that holds one stream all day | 10,800 GB-s (128 MB) | [13,000 GB-s](https://developers.cloudflare.com/durable-objects/platform/pricing/) | Not allowed by the policy. 83% of the free limit |
