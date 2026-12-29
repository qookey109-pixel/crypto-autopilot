# 急跌回歸（Z 分數）（Z-score reversion）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 基底策略，回歸
- **方向：** 做多、放空
- **用到的指標：** SMA、標準差、ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 測過，不合格

## 怎麼認

收盤第一次掉到最近 40 根平均的 2 個標準差以下。

## 代表什麼

跌得太急，賭它彈回平均。

## 什麼時候失效

繼續往下跌，沒有彈。

## 進場

條件第一次成立的下一根開盤做多。放空方向是本專案照鏡像補的。

## 出場

回到訊號當時的 40 根平均就停利，最多 5 根。

## 停損

離訊號收盤 2.5 倍 ATR14。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 2.5 倍 ATR14，停利在規則檔指定的價位線，最多 5 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 2.5 倍 ATR14，停利在規則檔指定的價位線，最多 5 根。

來源沒有寫、由本專案補上的部分：放空方向。

## 適合的行情

- **教科書說法：** 盤整。盤整。
- **實測：** 只測過做多，不合格。

## 證據

- 這是 crypto 現有的均值回歸家族，也是分析師阿撿用的想法。做多在 BTC、ETH、SOL 和全部 Pionex 幣種都測過，沒有任何一組參數通過。
- 紀錄：[research/receipts/2026-12-22-price-family-evaluation-v0-2-completion.json](../../../research/receipts/2026-12-22-price-family-evaluation-v0-2-completion.json)
- 紀錄：[research/receipts/2026-12-22-pionex-all-coin-evaluation-v0-1-completion.json](../../../research/receipts/2026-12-22-pionex-all-coin-evaluation-v0-1-completion.json)
- 紀錄：[docs/STRATEGY_INDEX_V0_1.md](../../../docs/STRATEGY_INDEX_V0_1.md)

## 來源

- crypto-autopilot：<https://github.com/qookey109-pixel/crypto-autopilot/blob/main/web/assets/js/trader-guide.js>
