# 價格穿越均線（Price / moving average cross）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 基底策略，趨勢
- **方向：** 做多、放空
- **用到的指標：** SMA
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

收盤從 SMA20 的一邊走到另一邊。

## 代表什麼

價格重新站上（或跌破）最近的平均成本。

## 什麼時候失效

收盤又回到均線另一邊。

## 進場

收盤站上 SMA20 的下一根開盤做多，跌破放空。來源列的長度是短線 5 到 10、中期 20 到 50、長期 100 到 200。

## 出場

收盤反向穿過 SMA20。

## 停損

SMA20 外側 1 倍 ATR。來源只說放在均線稍微外面。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在規則檔指定的價位線，出場條件成立就在下一根開盤離場。
- **放空：** 訊號收盤後的下一根開盤進場，停損在規則檔指定的價位線，出場條件成立就在下一根開盤離場。

來源沒有寫、由本專案補上的部分：停損。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時。來源明說要避開盤整和劇烈震盪。
- **實測：** 還沒有。

## 證據

- 來源只說明做法，沒有提供可以查證的績效。

## 來源

- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/moving-average-trading-strategies/how-to-trade-price-to-moving-average-crossovers.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000599885/>（延伸閱讀，寫這條時沒有讀這一頁）
