# 上升三角（Ascending triangle）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，續勢、突破
- **方向：** 做多
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

上緣是差不多水平的壓力，至少碰兩次；下緣是一路墊高的低點，至少兩個。我們的程式把 15% 型態高度以內的傾斜當成水平，收盤站上上緣才算完成。跌破下緣不給訊號。

## 代表什麼

買方願意越買越高，等壓力被吃掉。目標價是突破點加上三角形最寬處的高度。

## 什麼時候失效

低點不再墊高，跌到前一個低點或更低。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 上漲。教科書當成上升中的休息。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：向上突破後約 70% 走到型態高度的目標價；整體表現排 16（共 39，1 最好）。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- ThePatternSite：<https://thepatternsite.com/id75.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/ascending-triangle.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000653217/>（延伸閱讀，寫這條時沒有讀這一頁）
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/trend-and-continuation-patterns>
