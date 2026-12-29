# 等距上漲（Measured move up）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，續勢
- **方向：** 做多
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

漲一段、回檔 33% 到 67%、再漲。我們的程式要求前面有過下跌，收盤站上第一段的高點就算完成。

## 代表什麼

假設第二段和第一段一樣長：目標價是回檔低點加上第一段的長度。

## 什麼時候失效

收盤跌破回檔低點。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 上漲。剛由跌轉漲的走勢。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：第二段約有 60% 走到和第一段一樣長。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/measured-move-bullish.md>
