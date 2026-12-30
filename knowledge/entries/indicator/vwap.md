# 成交量加權平均價（Volume-weighted average price）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，成交量、價格
- **方向：** 做多、放空
- **用到的指標：** 成交量加權平均價
- **TA-Lib：** `VWAP`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

用成交量加權的平均成交價。規則檔用最近 24 根滾動計算。

## 代表什麼

在上面代表多數人賺錢，偏多。

## 什麼時候失效

資料越積越多就越慢。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 不限。不限，看你拿它配什麼。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 用在加密貨幣要注意

原本每個交易日重算。加密貨幣沒有收盤，所以用固定根數滾動，數字會和看盤軟體不同。TA-Lib 的版本從第一根一路累計。

## 來源

- TA-Lib：<https://ta-lib.org/functions/vwap.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/volume-weighted-average-price-vwap.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000502018/>（延伸閱讀，寫這條時沒有讀這一頁）
