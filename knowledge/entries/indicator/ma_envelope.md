# 均線包絡線（Moving average envelope）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，波動
- **方向：** 做多、放空
- **用到的指標：** 均線包絡線
- **TA-Lib：** `MAENV`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

SMA20 上下固定百分比，規則檔用 5%。

## 代表什麼

超出包絡線代表離平均太遠。

## 什麼時候失效

百分比固定，不會跟著波動改，每個幣都要自己調。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 盤整。盤整比較有用，強趨勢中容易太早反手。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/maenv.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/moving-average-envelopes.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000502260/>（延伸閱讀，寫這條時沒有讀這一頁）
