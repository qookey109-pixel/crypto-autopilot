# 杯柄（Cup with handle）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，續勢
- **方向：** 做多
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

一個圓弧形的杯子，兩邊杯緣差不多高，右邊再接一段小回檔（柄）。我們的程式要求杯子 20 到 150 根、低點在中間一半的位置、至少四成時間待在下面三分之一、杯緣相差不超過 15% 深度、柄回檔不超過一半，收盤站上右杯緣才算完成。

## 代表什麼

慢慢換手後再往上。目標價是突破點加上杯子深度。

## 什麼時候失效

收盤跌破柄的低點。V 形急跌急漲不算杯子。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 上漲。教科書要求先有一段上升。我們的程式沒有檢查這一點。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計（913 筆）：61% 走到目標價，5% 沒漲過 5%，平均漲 54%，62% 突破後會先回測；整體表現排 3（共 39，1 最好）。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/cup.html>
- ThePatternSite：<https://thepatternsite.com/measure.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/cup-with-handle.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000732556/>（延伸閱讀，寫這條時沒有讀這一頁）
