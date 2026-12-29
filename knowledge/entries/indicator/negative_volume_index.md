# 負成交量指數（Negative volume index）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，成交量
- **方向：** 做多、放空
- **用到的指標：** 負成交量指數
- **TA-Lib：** `NVI`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

只在成交量比前一根少時才累計漲跌。規則檔用它和 50 根前比，來源是和 255 日均線比。

## 代表什麼

說法是量縮時的走勢代表有耐心的錢。

## 什麼時候失效

震盪時假訊號多。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 不限。不限，看你拿它配什麼。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/nvi.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/negative-volume-index-nvi.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000773005/>（延伸閱讀，寫這條時沒有讀這一頁）
