# 聰明錢動態 V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0。放在總覽頁，只供觀察。策略和模擬帳戶都不讀取。

- 設定：`config/smart_money_v0_1.json`
- 授權：`research/receipts/2026-12-25-smart-money-v0-1-authority.json`
- 計算：`src/crypto_autopilot/research/smart_money_v0_1.py`
- 執行：`scripts/run_smart_money_v0_1.py`、`.github/workflows/smart-money-v0-1.yml`

Q 在 2026-12-25 說明：聰明錢指有名字的人，想看他們最近進場了哪個幣，人數六位以內。原本的 Hyperliquid 匿名帳戶已移除。

## 名單

挑選標準：最近有買賣、公開來源查得到、更新夠快、過去的動作值得注意。

| 對象 | 為什麼 | 要注意 |
| --- | --- | --- |
| Arthur Hayes | 12 月持續買小幣，買進後 30 天[平均比平常走勢好約 10%](https://beincrypto.com/is-arthur-hayes-cryptos-jim-cramer/) | 同一份分析估計他整體虧損，90 天後落後。錢包由 Arkham 等標記 |
| Garrett Jin | 金額大，2025 年 10 月大跌前做空 | 2026 年[大賠](https://airdropalert.com/blogs/who-is-garrett-jin-guide/)。他說資金屬於客戶 |
| Kyle Samani | 11 月 18 日起錢包持續賣 SOL，公開說法卻看多 | Forward Industries [否認公司在賣](https://solanacompass.com/news/forward-industries-says-it-is-not-selling-sol-after-on-chain-tracker-flags-53m-of-transfers-linked-to-chairman-kyle-samani) |
| Michael Saylor（Strategy） | 公司幾乎每週公布買進數量 | 公司買入，不看時機 |
| 川普家族公司 | World Liberty 自己公布賣 ETH 還債 | 不是川普本人的買賣 |

沒有放進來：

- 川普本人：[申報](https://open-cabinet.org/officials/trump-donald-j)晚一到兩個月。查到的是 Strategy、Coinbase 等股票，沒有查到直接買幣。
- Tom Lee（BitMine）：2026-12-21 宣布[停止買 ETH](https://www.coindesk.com/business/2026/12/21/bitmine-s-eth-buying-spree-is-done-tom-lee-says-leaving-firm-with-usd11-billion-in-paper-loss)。
- James Wynn、Machi Big Brother：公開錢包已接近歸零。
- Cathie Wood（ARK）：近期買的是股票，不是幣。
- 薩爾瓦多：每天固定買 1 顆比特幣，看不出時機。

## 怎麼讀

1. 每小時讀一次 Lookonchain 公開給搜尋引擎的新聞地圖，和五家媒體的 RSS。只讀標題、時間和連結，不讀 X，因為 X 的 API 要付費。
2. 標題裡要有名單上的名字、後面有明確的買賣動詞、數量和幣種，才算一筆。有「可能」「否認」「計畫」或問號的不算。
3. 同一人同一個幣 24 小時內數量相同，或不同媒體報導同一件事，只算一次，保留最早的。
4. 價格是消息發布那個小時的 Hyperliquid 開盤價，漲跌從那時算，不是當事人的成本。
5. 紀錄保留 60 天。`known_events` 和 `known_warnings` 是上線前人工查證的起始資料，附原文連結，時間只準到日。

「避雷」只列標題提到 ZachXBT 的新聞。那是他的指控，不是法院或主管機關的結論。

## 用量

每個來源每小時 1 個請求。Hyperliquid 每次最多約 420 權重，官方上限是[每分鐘 1,200](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/rate-limits-and-user-limits)。公開儲存庫的標準 GitHub 執行機免費，額外費用是 US$0。

## 限制

- 錢包屬於誰是追蹤者的說法，本人大多沒有證實。轉到交易商也不等於已賣出。
- 只看標題，可能漏掉或讀錯，所以每筆都留原文標題和連結。
- 不尋找也不使用未公開的內部消息。
