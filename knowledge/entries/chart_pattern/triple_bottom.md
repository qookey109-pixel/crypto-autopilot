# 三重底（Triple bottom）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，反轉
- **方向：** 做多
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

下跌後三個差不多深的低點，中間兩個反彈高點。我們的程式要求三個低點的差距不超過型態高度的 20%，收盤站上兩個反彈高點中較高的那個才算完成。

## 代表什麼

支撐被測試三次都守住。目標價是突破點加上型態高度。

## 什麼時候失效

收盤跌破最低的低點。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 下跌。需要先有一段下跌。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：向上突破後約 74% 走到型態高度的目標價；整體表現排 12（共 39，1 最好）。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- ThePatternSite：<https://thepatternsite.com/id75.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/triple-bottom-reversal.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000690660/>（延伸閱讀，寫這條時沒有讀這一頁）
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/technical-patterns-reversals>
