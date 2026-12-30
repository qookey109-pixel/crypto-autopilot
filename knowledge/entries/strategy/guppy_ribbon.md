# 顧比均線（Guppy multiple moving average）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 基底策略，趨勢
- **方向：** 做多、放空
- **用到的指標：** EMA、ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

短期組 EMA 3、5、8、10、12、15 整組走到長期組 EMA 30、35、40、45、50、60 的另一邊。

## 代表什麼

短線交易者和長線投資人的方向一致。兩組分得越開，趨勢越強。

## 什麼時候失效

短期組又縮回長期組裡面。

## 進場

短期六條第一次全部站上長期組時，下一根開盤做多；相反放空。來源沒有寫精確的觸發點。

## 出場

EMA15 反向穿過 EMA30。

## 停損

離訊號收盤 2.5 倍 ATR14，和 crypto 現有策略的預設一樣。來源沒寫停損。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 2.5 倍 ATR14，出場條件成立就在下一根開盤離場。
- **放空：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 2.5 倍 ATR14，出場條件成立就在下一根開盤離場。

來源沒有寫、由本專案補上的部分：進場細節、出場條件、停損。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時。兩組黏在一起代表盤整，不要用。
- **實測：** 還沒有。

## 證據

- 來源只說明做法，沒有提供可以查證的績效。

## 來源

- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/moving-average-trading-strategies/guppy-multiple-moving-average-an-ma-ribbon-designed-to-tip-the-markets-hand.md>
