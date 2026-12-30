# 隨機 RSI（StochRSI）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，動能
- **方向：** 做多、放空
- **用到的指標：** 隨機 RSI
- **TA-Lib：** `STOCHRSI`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

RSI 在自己最近範圍裡的位置。

## 代表什麼

比 RSI 更敏感，80 以上和 20 以下是極端。

## 什麼時候失效

非常跳動，要用其他東西確認。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 盤整。盤整比較有用，強趨勢中容易太早反手。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/stochrsi.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/stochrsi.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000502333/>（延伸閱讀，寫這條時沒有讀這一頁）
