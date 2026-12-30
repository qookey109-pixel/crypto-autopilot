# 頭肩頂（Head and shoulders top）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，反轉
- **方向：** 放空
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

上升後三個高點，中間（頭）最高，兩邊（肩）較低而且差不多。連接兩個回檔低點就是頸線，可以傾斜。我們的程式要求肩比頭低至少頭高的 20%，兩肩相差不超過 30%，收盤跌破頸線才算完成。

## 代表什麼

最後一次創高後，買方已經推不出新高。目標價是頸線減掉頭到頸線的距離。

## 什麼時候失效

收盤站上右肩的高點。TradingView 也用這一點判定型態失敗。

## 規則檔怎麼做

- **放空：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 上漲。需要先有一段上升。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：向下突破後約 51% 走到型態高度的目標價；整體表現排 9（共 36，1 最好）。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- ThePatternSite：<https://thepatternsite.com/id75.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/head-and-shoulders-top.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000653213/>
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/technical-patterns-reversals>
