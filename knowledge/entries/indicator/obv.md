# 能量潮（On-balance volume）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，成交量
- **方向：** 做多、放空
- **用到的指標：** 能量潮
- **TA-Lib：** `OBV`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

漲的那根加上成交量，跌的減掉，一路累計。規則檔用它和 20 根前比。

## 代表什麼

看方向和背離，不看數字大小。

## 什麼時候失效

一根爆量會讓它跳一大段。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 不限。不限，看你拿它配什麼。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/obv.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/on-balance-volume-obv.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000502593/>（延伸閱讀，寫這條時沒有讀這一頁）
- Fidelity：<https://www.fidelity.com/bin-public/060_www_fidelity_com/documents/learning-center/Understanding-Indicators-TA.pdf>
