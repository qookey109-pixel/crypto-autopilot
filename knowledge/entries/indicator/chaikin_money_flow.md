# 蔡金資金流（Chaikin money flow）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，成交量
- **方向：** 做多、放空
- **用到的指標：** 蔡金資金流
- **TA-Lib：** `CMF`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

最近 20 根依收盤位置加權的成交量比例。

## 代表什麼

高於 +0.05 有買壓，低於 −0.05 有賣壓。

## 什麼時候失效

震盪時會來回。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 不限。不限，看你拿它配什麼。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/cmf.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/chaikin-money-flow-cmf.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000501974/>（延伸閱讀，寫這條時沒有讀這一頁）
