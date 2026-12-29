# 波動標準化 MACD（MACD-V）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，動能、趨勢
- **方向：** 做多、放空
- **用到的指標：** 波動標準化 MACD
- **TA-Lib：** `MACDV`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

把 MACD 除以 ATR，讓不同幣種可以比較。

## 代表什麼

高於 150 過熱，低於 −150 過冷，正負 50 之間是盤整。

## 什麼時候失效

門檻是照原作者的市場定的。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時比較有用，盤整會來回打臉。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/macdv.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/macd-v.md>
