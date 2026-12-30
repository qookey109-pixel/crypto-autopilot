# 擠壓動能（Squeeze momentum）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，波動、動能
- **方向：** 做多、放空
- **用到的指標：** 擠壓動能
- **TA-Lib：** `SQZMOM`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

布林帶縮進肯特納通道裡叫擠壓，另外用柱狀圖看動能方向。規則檔只記錄動能穿越零。

## 代表什麼

擠壓解除時，順著動能的方向。

## 什麼時候失效

解除後不一定走得遠。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 波動小。波動縮小時。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/sqzmom.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/ttm-squeeze.md>
