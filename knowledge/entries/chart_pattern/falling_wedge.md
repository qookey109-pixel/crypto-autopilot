# 下降楔形（Falling wedge）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，反轉
- **方向：** 做多
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

高點和低點都往下，但高點降得更快，兩條線收斂。我們的程式要求五個轉折都貼著線，收盤站上上緣才算完成。

## 代表什麼

每一波跌的都比前一波少，視為看漲。來源沒有給目標價，我們用型態最寬處的高度。

## 什麼時候失效

收盤跌破最後一個低點。StockCharts 提醒，突破沒有放量時容易失敗。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 下跌。下跌後當反轉，上升中的回檔當續漲。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：向上突破後約 62% 走到型態高度的目標價；整體表現排 31（共 39，1 最好）。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- ThePatternSite：<https://thepatternsite.com/id75.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/falling-wedge.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000697938/>（延伸閱讀，寫這條時沒有讀這一頁）
