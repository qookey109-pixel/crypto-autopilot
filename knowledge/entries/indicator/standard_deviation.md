# 標準差（Standard deviation）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，波動、統計
- **方向：** 不分方向
- **用到的指標：** 標準差
- **TA-Lib：** `STDDEV`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

收盤離平均的典型距離。規則檔記錄短期升過長期。

## 代表什麼

大代表波動大。

## 什麼時候失效

隨價格高低改變，不能跨幣比較，也不分方向。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 不限。不限，看你拿它配什麼。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/stddev.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/standard-deviation-volatility.md>
