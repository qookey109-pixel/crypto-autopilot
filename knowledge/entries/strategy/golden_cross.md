# 黃金交叉／死亡交叉（Golden / death cross）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 基底策略，趨勢
- **方向：** 做多、放空
- **用到的指標：** SMA、ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

SMA50 穿過 SMA200。

## 代表什麼

長期走勢可能轉向。訊號很慢，常常已經走了一大段。

## 什麼時候失效

交叉後價格馬上回到 SMA200 的另一邊。

## 進場

SMA50 由下往上穿過 SMA200，下一根開盤做多；死亡交叉放空。來源說它可以當進場的一部分，沒有給精確規則。

## 出場

收盤反向穿過 SMA50。

## 停損

離訊號收盤 3 倍 ATR14，是本專案補的。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 3 倍 ATR14，出場條件成立就在下一根開盤離場。
- **放空：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 3 倍 ATR14，出場條件成立就在下一根開盤離場。

來源沒有寫、由本專案補上的部分：進場細節。

## 適合的行情

- **教科書說法：** 上漲、下跌。長期下跌打底後，或盤整後轉強。
- **實測：** 還沒有。

## 證據

- 來源只說明做法，沒有提供可以查證的績效。

## 來源

- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/moving-average-trading-strategies/trading-using-the-golden-cross.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000599879/>（延伸閱讀，寫這條時沒有讀這一頁）
