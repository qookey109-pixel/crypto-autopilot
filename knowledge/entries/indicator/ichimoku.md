# 一目均衡表（Ichimoku cloud）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，趨勢
- **方向：** 做多、放空
- **用到的指標：** 一目均衡表
- **TA-Lib：** `ICHIMOKU`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

轉換線（9）、基準線（26）和往前移 26 根的雲。看價格在雲的上面、裡面還是下面。

## 代表什麼

雲上偏多，雲下偏空，雲裡沒有方向。

## 什麼時候失效

強趨勢中轉換線和基準線很少交叉。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時比較有用，盤整會來回打臉。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 用在加密貨幣要注意

TA-Lib 輸出的雲沒有往前移，本專案的程式已經移好，不會用到未來資料。

## 來源

- TA-Lib：<https://ta-lib.org/functions/ichimoku.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/ichimoku-cloud.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000589152/>（延伸閱讀，寫這條時沒有讀這一頁）
