# 旗形（Flag）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，續勢
- **方向：** 做多、放空
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

一段又急又長的走勢（旗桿）後，出現一小段平行、稍微逆勢的整理。我們的程式要求旗桿在 8 根內走至少 4 倍 ATR，整理 4 到 19 根、回吐不超過旗桿一半、高低範圍沒有明顯變窄，收盤突破整理區才算完成。

## 代表什麼

走勢中途休息，視為續勢。目標價是突破點加上旗桿長度。StockCharts 說旗桿要放量、整理時量縮。

## 什麼時候失效

整理回吐超過旗桿一半，或整理太久。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 上漲、下跌。有明確快速走勢時。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：上升和下降旗形都約有 46% 走到整根旗桿的目標價，也就是不到一半。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/flag-pennant.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000653209/>（延伸閱讀，寫這條時沒有讀這一頁）
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/trend-and-continuation-patterns>
