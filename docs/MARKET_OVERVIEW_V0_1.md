# Market overview V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0. The owner asked for live market-wide
figures on 2026-12-22. They stand at the top of the overview page and are for display
only: no strategy and no simulated account reads them. The
[scope](../config/market_overview_v0_1.json) lists the sources and limits.

| Figures | Source | Changes |
| --- | --- | --- |
| BTC, ETH, coins up and down, average change, turnover | Pionex: the hourly coin list, with live trades for the 20 coins with the most turnover | live, others hourly |
| Total market cap, BTC share, turnover of all markets | [CoinLore](https://www.coinlore.com/cryptocurrency-data-api) | every few minutes |
| Fear and greed index | [Alternative.me](https://alternative.me/crypto/fear-and-greed-index/) | once a day |

The average counts every coin the same. Coins without a known price of a day ago are left
out of both counts. CoinLore counts other coins than the daily chart further down the page,
whose figures come from the ledger, so the two BTC shares differ.

## Path

`/v1/market` of the [price relay's Worker](PIONEX_PRICE_RELAY_V0_2.md) reads both sources,
checks each figure and passes on eight numbers and one label. If one source fails, the
page keeps its last figures with their time. If a figure was never read, the page shows a
dash. No other source fills in.

## Free limits

- **Cloudflare:** the page asks every two minutes, only while the overview is open and its
  tab is visible. That is at most 720 requests a day for one page that is always open, of
  the [100,000](https://developers.cloudflare.com/workers/platform/limits/) that all
  Workers of the account share. A cached answer counts as a request too.
- **Sources:** [Workers Cache](https://developers.cloudflare.com/workers/cache/) keeps an
  answer for two minutes, so more readers do not mean more requests to the sources.
- **CoinLore** needs no key, has no monthly quota and allows any use. It asks for about one
  request a second at most and a visible link.
- **Alternative.me** needs no key and allows any use with its name beside the figure.
- CoinGecko and CoinPaprika were not chosen. CoinGecko's steady free plan needs a key.
  CoinPaprika's free plan excludes commercial use.
