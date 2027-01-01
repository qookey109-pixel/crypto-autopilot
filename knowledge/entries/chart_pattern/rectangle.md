# 矩形（箱型）（Rectangle）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，續勢、突破
- **方向：** 做多、放空
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

高點差不多高、低點差不多低，至少各兩個。我們的程式把 15% 型態高度以內的傾斜當成水平，往哪邊收盤突破就跟哪邊。

## 代表什麼

買賣雙方在固定區間換手，突破哪邊就是哪邊贏。目標價是突破點加減箱子高度。

## 什麼時候失效

收盤回到箱子另一側的最後一個轉折之外。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 盤整。盤整末端。沒突破之前沒有方向。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：向上突破後約 78% 到 79% 走到型態高度的目標價；整體表現排 4 到 8（共 39，1 最好）。
- Bulkowski 的歷史統計：向下突破後約 54% 到 55% 走到型態高度的目標價；整體表現排 14 到 32（共 36，1 最好）。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 用在加密貨幣要注意

**待驗證的出場法：分兩批。** 靈感來自 Peter Brandt 2023 年的文件，這裡依專案收到的研究報告整理，沒有附成績。

- **快單：** 用三日移動停損。先找創新高的那一天，收盤跌破那天的低點後，再跌破收盤日的低點才出場。做空相反。
- **波段單：** 等型態高度推算的目標價。

規則檔不支援分批出場，所以只記文字。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- ThePatternSite：<https://thepatternsite.com/id75.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/rectangle.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000653216/>（延伸閱讀，寫這條時沒有讀這一頁）
- ThePatternSite：<https://thepatternsite.com/ppRectBot.html>
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/trend-and-continuation-patterns>
