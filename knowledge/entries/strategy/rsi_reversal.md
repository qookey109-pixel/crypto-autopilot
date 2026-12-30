# RSI 超賣回升（RSI reversal）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 基底策略，回歸
- **方向：** 做多、放空
- **用到的指標：** RSI、ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 測過，不合格

## 怎麼認

RSI14 從 30 以下回到 30 以上，或從 70 以上回到 70 以下。

## 代表什麼

過度的賣壓或買氣開始退。等它回來才進，比在超賣區裡接刀保守。

## 什麼時候失效

強趨勢中 RSI 會長時間待在極端區，回來一下又繼續。

## 進場

RSI 站回 30 以上的下一根開盤做多；跌回 70 以下放空。TradingView 頁面沒寫預設的 30 和 70，這是 CME 課程用的數字。

## 出場

RSI 走到另一端，或達到停損距離的 2 倍。

## 停損

離訊號收盤 2.5 倍 ATR14，和 crypto 現有策略的預設一樣。來源沒寫停損。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 2.5 倍 ATR14，停利在停損距離的 2 倍，出場條件成立就在下一根開盤離場。
- **放空：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 2.5 倍 ATR14，停利在停損距離的 2 倍，出場條件成立就在下一根開盤離場。

來源沒有寫、由本專案補上的部分：停損、停利、參數。

## 適合的行情

- **教科書說法：** 盤整。盤整。強趨勢中容易逆勢。
- **實測：** 只測過做多，不合格。

## 證據

- crypto 的「RSI 回升」做多測過 4 小時和日線：4 小時扣成本前就虧，日線沒有一組參數兩年都賺。
- 紀錄：[docs/STRATEGY_GENERATION_V0_1.md](../../../docs/STRATEGY_GENERATION_V0_1.md)

## 來源

- TradingView：<https://tw.tradingview.com/support/solutions/43000645066/>
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/oscillators-macd-rsi-stochastics>
