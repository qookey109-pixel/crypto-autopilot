# 各幣種交易方案 V0.1

2026-12-22 台北時間 · CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER · 每月額外費用 USD 0

網站對每個可用 USDT 交易的 Pionex 幣種，顯示目前最符合條件的方案，可選 1H、4H、1D、1W。沒有符合的就顯示觀望。

**這是研究畫面，不是交易建議。** 所有策略類型都還沒通過驗證。方案不會送進模擬帳戶、回測或訓練，也不能讓策略取得資格。

## 方案怎麼來

1. 每小時從 Pionex 公開目錄找出全部 USDT 永續合約和現貨。同一幣種優先用合約。
2. 讀取最近一根已收盤 K 線為止的歷史，交給現有的指標、結構與策略路由計算。沒有新增策略，也沒有改門檻。
3. 同時符合多種策略時，依突破、高波動趨勢、趨勢跟隨、動能、低波動區間、均值回歸的順序選一個，其餘一併列出。這只是顯示順序，不代表哪一種較好。
4. 價位沿用歷史驗證的出場規則：停損是 2.5 倍 ATR14，目標是 2R。區間類的目標是布林中線。參考進場價是訊號 K 線的收盤價。

| 顯示 | 原因 |
| --- | --- |
| 觀望 | 沒有符合的策略、買賣價差超過 30 bps、近期沒有成交、訊號方向互相矛盾，或停損與目標算不出合理價格 |
| 觀望（市場狀態過期） | 模擬帳戶最近一次核對過的市場狀態超過 48 小時。股票、基金與商品不看加密市場狀態 |
| 歷史不足 | 已收盤 K 線少於 200 根，算不出 EMA200 |
| 無行情 | Pionex 目錄有這個幣種，但沒有提供 K 線 |

做空方案從未驗證過，模擬帳戶也只做多。

## 交易對清單

[pionex_usdt_pairs_v0_1.json](../config/pionex_usdt_pairs_v0_1.json) 只記錄目錄沒有的資訊：

- `exclude`：不想看到的幣種。
- `classes`：股票、基金、商品，以及名稱以 X 結尾的加密貨幣。
- 沒列出、名稱又以 X 結尾的新幣種標為「未分類」，直到有人歸類。

程式用 `crypto_autopilot.exchanges.pionex_usdt_pairs.load_pair_rules()` 讀取清單，模擬帳戶也可以共用。大盤狀態用的 23 個固定市場不受影響。

## 幣種行情表的資料

同一次更新也寫出 `market.json`，給總覽的幣種行情表用。它只用上面已經讀到的報價和 K 線，不多送任何請求：

- `price`、`open24h`：這次更新讀到的最新價，以及 Pionex 提供的 24 小時前價格。
- `recent`：最近 6 小時的價格，每筆是時間（分鐘）和價格，用來算 1 小時和 4 小時漲跌。來源是 1H 收盤價，還沒讀新 K 線的幣種改用前幾次更新的報價。
- `week`、`weekEndMs`：最近 7 天的 4H 收盤價，以及最後一根的收盤時間，用來算 1 週漲跌和畫走勢線。

Pionex 目錄裡有些幣種沒有報價，也沒有 K 線。這些幣種不列入，只在 `withoutPrice` 記錄數量。

## 更新頻率與免費額度

| 週期 | 更新 |
| --- | --- |
| 1H | 成交額前 200 名每小時，其餘每 4 小時 |
| 4H、1D、1W | 每根 K 線收盤後一次 |

平均約每小時 500 次請求。每次執行最多 900 次、每秒最多 3 次，Pionex 的上限是每個 IP 每秒 10 次。沒讀完的留到下一次，等最久的先讀。收到 429 或連續 20 次失敗就停止，並保留舊方案與原本的資料時間。

GitHub Actions 在公開專案不收費。結果只存在 Actions 快取，不進 Git 歷史，也不使用 R2。網站會標出每份方案的資料時間。

### 怎麼做到每小時

GitHub 的排程在這個專案不準時。2026-09-04 至 09-12 有一個每 30 分鐘的排程，實際平均 3.3 小時才執行一次，最長 6.4 小時。所以每次更新完成後，會直接要求下一次更新，並由 GitHub 環境 `hourly-timer` 的等待計時器延後約一小時。等待期間不佔用執行機器，也不需要金鑰。

- 計時器只有專案擁有者能設定：[Settings → Environments](https://github.com/qookey109-pixel/crypto-autopilot/settings/environments) 的 `hourly-timer`，Wait timer 填 50 分鐘。
- 還沒設定時，下一次更新會自己停下，改由 GitHub 排程接手，資料通常每 3 至 6 小時更新一次。
- 每次更新後也會啟動[模擬帳戶](GITHUB_PAPER_CONTINUOUS_V0_1.md)，讓兩邊共用一個計時器。模擬帳戶每兩小時最多記錄一次，也不讀取這裡的方案。它結束後才更新策略回饋和網站，因為由 workflow 權杖啟動的執行不會再觸發其他 workflow。
- 同一時間只留一個等待中的更新。中斷時由 GitHub 排程重新接上。
- 要停止更新，停用 `Coin plans V0.1` workflow 即可。

## 保留的那一週

2026-08-28 至 09-03 的 15M、60M、4H K 線仍是 `FROZEN_UNOPENED`，1H 和 4H 只讀 2026-09-04 之後的資料。1D 和 1W 需要連續日線才能算 EMA200。Q 在 2026-12-22 同意讀取那七天的日線，[只用於顯示](../research/receipts/2026-12-22-coin-plan-view-v0-1-authority.json)。

Pionex 沒有提供週線，所以 1W 由完整的週一至週日日線合成，優先用歷史較長的現貨。多數幣種上市未滿 200 週，1W 會顯示歷史不足。

## 檔案

| 用途 | 位置 |
| --- | --- |
| 範圍與規則 | [coin_plan_view_v0_1.json](../config/coin_plan_view_v0_1.json) |
| 計算 | [coin_plans_v0_1.py](../src/crypto_autopilot/research/coin_plans_v0_1.py)、[coin_market_v0_1.py](../src/crypto_autopilot/research/coin_market_v0_1.py) |
| 更新 | [run_coin_plans_v0_1.py](../scripts/run_coin_plans_v0_1.py)、[workflow](../.github/workflows/coin-plans-v0-1.yml) |
