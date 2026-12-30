# 成交量分佈（Volume profile）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，成交量、價格
- **方向：** 做多、放空
- **用到的指標：** 成交量分佈
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

最近 100 根的成交量分到 24 個價格區間。量最多的價位叫 POC，涵蓋七成成交量的範圍叫價值區。規則檔記錄收盤穿出價值區。

## 代表什麼

量大的價位常當支撐壓力，量小的價位容易快速通過。

## 什麼時候失效

只描述過去。K 線不知道裡面每筆成交的價位，所以這是用典型價估計的。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 不限。不限，看你拿它配什麼。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/volume-by-price.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000502040/>
