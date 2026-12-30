# 相對成交量（Relative volume）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，成交量
- **方向：** 不分方向
- **用到的指標：** 相對成交量
- **TA-Lib：** `RVOL`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

這根的量是平均的幾倍。規則檔用前 20 根的平均，不含這一根，記錄它超過 2 倍。

## 代表什麼

2 倍以上通常算明顯，4 倍以上有時是反轉。

## 什麼時候失效

不能單獨使用。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 不限。不限，看你拿它配什麼。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/rvol.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/relative-volume-rvol.md>
