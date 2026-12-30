# 雙指數移動平均（Double EMA）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，趨勢
- **方向：** 做多、放空
- **用到的指標：** 雙指數移動平均
- **TA-Lib：** `DEMA`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

用兩層 EMA 抵銷一部分落後。規則檔記錄收盤穿越 20 期線。

## 代表什麼

用法和 EMA 一樣，訊號更早。

## 什麼時候失效

越快就越容易被雜訊騙。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時比較有用，盤整會來回打臉。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/dema.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/double-exponential-moving-average-dema.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000589132/>（延伸閱讀，寫這條時沒有讀這一頁）
