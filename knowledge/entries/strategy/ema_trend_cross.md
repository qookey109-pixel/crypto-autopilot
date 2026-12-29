# 均線趨勢跟隨（EMA trend cross）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 基底策略，趨勢
- **方向：** 做多、放空
- **用到的指標：** EMA、ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 測過，不合格

## 怎麼認

快的 EMA20 穿過慢的 EMA100。

## 代表什麼

短期平均走到長期平均的另一邊，當成新趨勢開始。

## 什麼時候失效

快線很快又穿回去，盤整時會連續被來回洗。

## 進場

EMA20 由下往上穿過 EMA100 的那根收盤後，下一根開盤做多；相反放空。

## 出場

停利是停損距離的 2 倍，或均線反向穿回。

## 停損

離訊號收盤 2.5 倍 ATR14。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 2.5 倍 ATR14，停利在停損距離的 2 倍，出場條件成立就在下一根開盤離場。
- **放空：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 2.5 倍 ATR14，停利在停損距離的 2 倍，出場條件成立就在下一根開盤離場。

來源沒有寫、由本專案補上的部分：放空方向。

## 適合的行情

- **教科書說法：** 上漲、下跌。有明顯長趨勢時。盤整最差。
- **實測：** 只測過做多，不合格。

## 證據

- crypto 的趨勢跟隨家族（EMA10/20 配 EMA50/100、確認 1 或 2 根，只做多）在 BTC、ETH、SOL 和全部 Pionex 幣種都測過，沒有任何一組參數通過。放空沒測過。
- 紀錄：[research/receipts/2026-12-22-trend-family-evaluation-v0-1-completion.json](../../../research/receipts/2026-12-22-trend-family-evaluation-v0-1-completion.json)
- 紀錄：[research/receipts/2026-12-22-pionex-all-coin-evaluation-v0-1-completion.json](../../../research/receipts/2026-12-22-pionex-all-coin-evaluation-v0-1-completion.json)
- 紀錄：[docs/STRATEGY_INDEX_V0_1.md](../../../docs/STRATEGY_INDEX_V0_1.md)

## 來源

- TradingView：<https://tw.tradingview.com/support/solutions/43000599886/>（延伸閱讀，寫這條時沒有讀這一頁）
- crypto-autopilot：<https://github.com/qookey109-pixel/crypto-autopilot/blob/main/docs/STRATEGY_INDEX_V0_1.md>
