# 聰明錢動態 V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0。放在總覽頁，只供觀察。策略和模擬帳戶都不讀取。

- 設定：`config/smart_money_v0_1.json`
- 授權：`research/receipts/2026-12-25-smart-money-v0-1-authority.json`
- 計算：`src/crypto_autopilot/research/smart_money_v0_1.py`
- 執行：`scripts/run_smart_money_v0_1.py`、`.github/workflows/smart-money-v0-1.yml`

Q 在 2026-12-25 希望名單大約六人或更少，所以頁面上最多六位：4 個交易員、Strategy 和 Arthur Hayes。200 個帳戶只是篩選範圍，不會顯示。

## 怎麼挑交易員

Hyperliquid 公開每個帳戶的持倉和成交，所以可以用紀錄挑人，不看名氣。

1. 從公開排行榜取帳戶至少 25 萬美元、歷史獲利至少 100 萬美元、最近一個月賺錢、而且成交量是帳戶 1 到 40 倍的帳戶，獲利最大的 200 個。
2. 讀每個帳戶 90 天的成交，找出從空手或反手建立的新部位。一天內的加碼算同一次。
3. 看進場 3 天後的價格，再減去那個幣平常 3 天的漲跌。整段時間都在漲的幣，任何時候買都會賺，所以不算領先。
4. 至少 12 次進場、分布在至少 8 天、55% 以上領先、中位數大於 0，前後兩半也都大於 0，才算通過。
5. 通過的人依結果的穩定程度排序，取前 4 個，每週重選。沒有那麼多人通過時就更少。

評分門檻在看到真實結果前就固定，之後沒有改。第一次試跑只看 80 個最大的帳戶，其中 42 個交易太頻繁，其餘大多很久沒有新進場，只有 1 個通過，所以把搜尋範圍放大一次。檢查 200 個帳戶時，總有人只靠運氣通過，所以網站另外統計「入選後」的新進場。只有這個數字能說明挑法有沒有用。快取遺失時，這個統計會從頭開始。

交易太頻繁、超過 4 頁成交的帳戶會略過，因為沒有人能跟著看。

## 公開人物與公司

| 對象 | 來源 | 顯示 |
| --- | --- | --- |
| Strategy（Michael Saylor） | SEC EDGAR 的 8-K | 最新公告的時間和連結。SEC 只讓留下聯絡方式的程式讀公告內文，所以不顯示買入數量 |
| Arthur Hayes | 本人的 Substack | 新文章標題，不算成交 |

公司買入不等於 Michael Saylor 個人買入。

沒有放進來的人：

- James Wynn、AguilaTrades：公開報導的高槓桿交易虧損很大，不是提早進場的紀錄。
- Garrett Jin 關聯錢包：[Bubblemaps 估計](https://crypto.news/trader-linked-to-whale-now-down-128-million-after-eth-wipeout/)整體虧損約 1.28 億美元，錢包歸屬也有爭議。
- Arthur Hayes 的錢包：[BeInCrypto 重建 124 筆交易](https://beincrypto.com/is-arthur-hayes-cryptos-jim-cramer/)，估計整體虧損約 247 萬美元，所以只看文章，不看跟單。
- GCR、Andrew Kang、Doctor Profit：沒有免費、可核實、能自動讀取的近期持倉。
- BitMine、Forward Industries：固定買同一個幣，看不出進場時機。
- 川普家族、Metaplanet、Capital B：申報太舊，或更新太少。

## 用量

| 來源 | 官方上限 | 這裡的用量 |
| --- | --- | --- |
| [Hyperliquid](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/rate-limits-and-user-limits) | 每個 IP 每分鐘權重 1,200 | 最多 800。每小時約 200，每週重選一次需要較久 |
| [SEC EDGAR](https://www.sec.gov/os/accessing-edgar-data) | 每秒 10 個請求 | 每秒最多 2 個，每 3 小時讀一次 |
| Substack | 沒有公布 | 每 3 小時 1 個請求 |

每小時的幣種更新會啟動它。公開儲存庫的標準 GitHub 執行機免費，額外費用是 US$0。

## 限制

- 只看得到 Hyperliquid 主市場的永續合約。同一個人可能在別的地方有相反的部位。
- 帳戶是地址，不知道背後是誰。
- 進場均價是交易所回報的平均價，看到時價格可能已經走遠。
- 不尋找也不使用未公開的內部消息。
