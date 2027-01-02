# 七位分析師的歷史檢查 V0.1

用幣安歷史看七位分析師的**每一招，在哪種行情賺錢、哪種行情賠錢、資料夠不夠**。規則在 2027-01-02 寫好，當時還沒有任何一招跑過真實歷史。

**狀態：七位都定稿，2027-01-02 開啟執行。** 每個版本的規則跑一次，結果在分支 `seven-history-check-v0-1`。

- 設定：`config/seven_history_check_v0_1.json`
- 授權：`research/receipts/2027-01-02-seven-history-check-v0-1-authority.json`，開啟執行見 `v0-2`
- 計算：`src/crypto_autopilot/research/seven_history_check_v0_1.py`
- 執行：`scripts/run_seven_history_check_v0_1.py`，由 `.github/workflows/seven-history-check-v0-1.yml` 在 GitHub 上執行

## 結果怎麼用

Q 在 2027-01-02 提醒：「歷史會賠的，現在不一定會賠」。所以：

- 結果不會停掉、刪除或擋住任何一位。要不要刪由 Q 決定。
- 每一招都分年列出，並比較最近兩年和之前兩年。
- 歷史賺錢也不算通過驗證，正式模擬帳戶的標準不變。

## 怎麼檢查

| 項目 | 規則 |
|---|---|
| 做法 | 直接呼叫七位現有的程式，不另寫一份 |
| 資料 | 幣安 USDT 合約 15 分鐘 K 線和資金費，463 個幣，包含後來下架的 |
| 期間 | 2021-08 到 2025-07，七位都用同一段。2020-08 起的一年另外列出，不算進判斷 |
| 不碰的資料 | 2025-08 之後全部不讀，留給最後考試。這條線寫死在程式裡 |
| 每月的幣 | 當時前 30 天成交量最大的 100 個，不用現在的名單 |
| 成本 | 每次成交 0.05% 手續費加 0.05% 滑價，再加資金費 |
| 行情 | 專案既有的 6 種，用下單當時已收完的 4 小時 K 線判斷 |

算兩次：先讓每一招單獨交易，看它在各種行情的成績；再讓每位用一個帳戶跑全部招式，和「一直抱著比特幣」及「不交易」比較，也看七位是不是其實都在押同一件事。單招檢查時，不同帳戶共用的同一招只算一次。帳戶檢查時，槓桿、強制平倉和連虧縮小都照即時帳戶的規則。

Arthur Hayes 只用當時已經公布的聯準會數字。richmanbtc 每一年只用當年那個模型，程式會先確認訓練在檢查前一個月就結束，不符就不執行。

### 怎麼下結論

成績用「每冒 1 元風險，平均賺或賠多少」表示。

| 結論 | 條件 |
|---|---|
| 資料不夠 | 少於 30 筆，或分布少於 12 個月 |
| 歷史有賺 | 以月份為單位重複抽樣，95% 的結果都大於 0 |
| 歷史有賠 | 反過來，95% 都小於 0 |
| 分不清 | 其他情況 |

試得越多，越容易有幾招碰巧好看。所以另外標出「把試過的次數算進去還站得住」的招式，次數會把以前試過的每個版本都算進來。

## 會學習的做法（richmanbtc）

模型每年重訓一次，只用過去的資料，而且訓練結束和檢查開始之間空 31 天。

| 訓練資料 | 檢查期間 |
|---|---|
| 2020-01 到 2021-06 | 2021-08 到 2022-07 |
| 2020-01 到 2022-06 | 2022-08 到 2023-07 |
| 2020-01 到 2023-06 | 2023-08 到 2024-07 |
| 2020-01 到 2024-06 | 2024-08 到 2025-07 |

## 自動執行

七位都在、而且開啟執行之後，新增或修改一招並合併到 `main` 就會自動重跑。規則沒變就不會重跑。結果存進分支 `seven-history-check-v0-1`，只新增、不覆蓋，網站之後可以直接讀。

## 額度

費用 US$0。程式庫是公開的，GitHub 的標準執行機器不收費。一次約讀 1.8 GB 幣安公開檔案，估計約 40 分鐘，上限 3 小時。不用快取，也不用 R2。

## 限制

- 這些年份被專案的其他測試用過，大漲大跌也是大家都知道的事，不能當成未來的證明。
- Sam、GCR 和 AOA 指定的幣是 2026 年寫下的，都是活下來的幣，成績會偏好。
- 幣安的成交量比派網大，實際成交會比這裡難。

## The first result is not used

Result `c4a15edd5a4f2a67` (2027-01-02) is wrong for Peter Brandt and for the strong trend method
of CryptoCred. Where a short measured a target below zero, the program read it as a price far
above the entry and closed the trade there at once. One short of OM lost 61 times its risk that
way. A price below zero now becomes the smallest possible price, which is not reached, so the stop
or the time ends the trade. No number of a rule changed. The program refuses an order with a stop
or target on the wrong side, and every result counts them in `ordersWithImpossiblePrices`, which
must be 0. The corrected result has another identity and is the one to read.

## The average of orders in shares

Until result `ce42298cc59dc245` the result of a trade was divided by the risk of the shares that
were filled. A small win of one share and a loss of all shares then counted the same, and the
average looked better than the account. Every later result divides by the risk of the whole plan.
This touches the ladders of AOA and 2140 Sam and the grid of Sam. It changes no order and no
account. Every later result also gives the fees, the funding and the result before both for each
method of an account.
