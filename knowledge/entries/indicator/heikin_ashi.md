# 平均 K 線（Heikin-Ashi）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，價格、趨勢
- **方向：** 做多、放空
- **用到的指標：** 平均 K 線
- **TA-Lib：** `HA`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

把開高低收平均後重畫的 K 線。規則檔記錄顏色改變。

## 代表什麼

連續同色代表趨勢順，沒有反向影線更強。

## 什麼時候失效

畫出來的價格不是真的成交價，不能拿來算進場和停損。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時比較有用，盤整會來回打臉。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/ha.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-types/heikin-ashi-candlesticks.md>
