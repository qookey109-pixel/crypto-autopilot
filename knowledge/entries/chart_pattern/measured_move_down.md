# 等距下跌（Measured move down）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，續勢
- **方向：** 放空
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

跌一段、反彈 33% 到 67%、再跌。我們的程式要求前面有過上漲，收盤跌破第一段的低點就算完成。

## 代表什麼

假設第二段和第一段一樣長：目標價是反彈高點減掉第一段的長度。

## 什麼時候失效

收盤站上反彈高點。

## 規則檔怎麼做

- **放空：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 下跌。剛由漲轉跌的走勢。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：第二段約有 43% 走到和第一段一樣長。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/measured-move-bearish.md>
