# 資金流量指標（Money flow index）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，成交量、動能
- **方向：** 做多、放空
- **用到的指標：** 資金流量指標
- **TA-Lib：** `MFI`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

加了成交量的 RSI。

## 代表什麼

80 以上過熱，20 以下過冷。

## 什麼時候失效

強趨勢中極端值會一直維持。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 盤整。盤整比較有用，強趨勢中容易太早反手。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/mfi.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/money-flow-index-mfi.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000502348/>（延伸閱讀，寫這條時沒有讀這一頁）
- Fidelity：<https://www.fidelity.com/bin-public/060_www_fidelity_com/documents/learning-center/Understanding-Indicators-TA.pdf>
