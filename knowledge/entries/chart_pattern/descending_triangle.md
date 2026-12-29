# 下降三角（Descending triangle）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，續勢、突破
- **方向：** 放空
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

下緣是差不多水平的支撐，至少碰兩次；上緣是一路降低的高點，至少兩個。我們的程式收盤跌破下緣才算完成，站上上緣不給訊號。

## 代表什麼

賣方願意越賣越低，等支撐被吃掉。目標價是跌破點減掉最寬處的高度。

## 什麼時候失效

高點不再降低，漲到前一個高點或更高。

## 規則檔怎麼做

- **放空：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 下跌。教科書當成下跌中的休息。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：向下突破後約 50% 走到型態高度的目標價；整體表現排 15（共 36，1 最好）。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- ThePatternSite：<https://thepatternsite.com/id75.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/descending-triangle.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000653217/>（延伸閱讀，寫這條時沒有讀這一頁）
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/trend-and-continuation-patterns>
