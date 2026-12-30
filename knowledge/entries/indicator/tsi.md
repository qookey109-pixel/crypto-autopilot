# 真實強弱指數（True strength index）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，動能
- **方向：** 做多、放空
- **用到的指標：** 真實強弱指數
- **TA-Lib：** `TSI`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

漲跌幅做兩次平滑後的比例。

## 代表什麼

大於零偏多，也看背離。

## 什麼時候失效

訊號線交叉太多，需要過濾。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時比較有用，盤整會來回打臉。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/tsi.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/true-strength-index.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000592290/>（延伸閱讀，寫這條時沒有讀這一頁）
