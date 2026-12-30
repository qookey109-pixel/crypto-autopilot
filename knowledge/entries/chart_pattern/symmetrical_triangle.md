# 對稱三角（Symmetrical triangle）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，續勢、突破
- **方向：** 做多、放空
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

高點越來越低、低點越來越高，至少各兩個，兩條線往同一點收斂。StockCharts 說理想的突破在底邊到頂點的一半到四分之三處。我們的程式往哪邊收盤突破就跟哪邊，過了頂點就作廢。

## 代表什麼

雙方都在等，波動縮小。教科書說多半順著原本的走勢突破，但兩邊都可能。

## 什麼時候失效

突破後收盤又回到三角形另一側的最後一個轉折之外。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 上漲、下跌、波動小。有走勢時當休息，盤整時方向不明。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：向上突破後約 58% 走到型態高度的目標價；整體表現排 36（共 39，1 最好）。
- Bulkowski 的歷史統計：向下突破後約 36% 走到型態高度的目標價；整體表現排 34（共 36，1 最好）。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- ThePatternSite：<https://thepatternsite.com/id75.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/symmetrical-triangle.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000653217/>（延伸閱讀，寫這條時沒有讀這一頁）
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/trend-and-continuation-patterns>
