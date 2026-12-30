# 頭肩底（Head and shoulders bottom）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，反轉
- **方向：** 做多
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

下跌後三個低點，中間（頭）最深，兩邊（肩）較淺而且差不多。連接兩個反彈高點就是頸線，可以傾斜。我們的程式要求肩比頭淺至少頭深的 20%，兩肩相差不超過 30%，收盤站上頸線才算完成。

## 代表什麼

最後一次破底後，賣方已經推不出新低。目標價是頸線加上頭到頸線的距離。StockCharts 說突破時應該放量。

## 什麼時候失效

收盤跌破右肩的低點。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 下跌。需要先有一段下跌。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：向上突破後約 71% 走到型態高度的目標價；整體表現排 13（共 39，1 最好）。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- ThePatternSite：<https://thepatternsite.com/id75.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/head-and-shoulders-bottom.md>
- ThePatternSite：<https://thepatternsite.com/hsb.html>
- TradingView：<https://tw.tradingview.com/support/solutions/43000690666/>（延伸閱讀，寫這條時沒有讀這一頁）
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/technical-patterns-reversals>
