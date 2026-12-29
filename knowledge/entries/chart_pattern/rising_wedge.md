# 上升楔形（Rising wedge）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，反轉
- **方向：** 放空
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

高點和低點都往上，但低點升得更快，兩條線收斂。我們的程式要求五個轉折都貼著線（偏離不超過 15% 高度），收盤跌破下緣才算完成。

## 代表什麼

每一波漲的都比前一波少，視為看跌。StockCharts 沒有給目標價，我們用型態最寬處的高度。

## 什麼時候失效

收盤站上最後一個高點。

## 規則檔怎麼做

- **放空：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 上漲。上升後當反轉，下跌中的反彈當續跌。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：向下突破後約 32% 走到型態高度的目標價；整體表現排 36（共 36，1 最好）。這是向下突破裡最差的一名，失敗率也最高。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- ThePatternSite：<https://thepatternsite.com/id75.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/rising-wedge.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000653219/>（延伸閱讀，寫這條時沒有讀這一頁）
