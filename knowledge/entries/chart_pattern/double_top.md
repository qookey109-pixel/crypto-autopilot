# 雙頂（M 頭）（Double top）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，反轉
- **方向：** 放空
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

上升後出現兩個差不多高的高點，中間隔一個回檔低點（頸線）。StockCharts 的說法是兩個高點相差約 3% 以內、中間回檔 10% 以上。我們的程式改用比例：高點差距不超過型態高度的 20%，高度至少 3 倍 ATR，漲進來的起點要低於頸線。收盤跌破頸線才算完成。

## 代表什麼

同一個價位兩次都過不去，視為看跌反轉。目標價是頸線減掉型態高度。

## 什麼時候失效

收盤站上較高的那個高點。頸線沒跌破之前，型態不成立。

## 規則檔怎麼做

- **放空：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 上漲。需要先有一段上升。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：向下突破後約 43% 到 64% 走到型態高度的目標價；整體表現排 10 到 19（共 36，1 最好）。名次依兩個頂的寬窄分成四種。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- ThePatternSite：<https://thepatternsite.com/id75.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/double-top-reversal.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000653211/>
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/technical-patterns-reversals>
