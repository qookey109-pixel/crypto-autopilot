# MACD（MACD）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，動能、趨勢
- **方向：** 做多、放空
- **用到的指標：** MACD
- **TA-Lib：** `MACD`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

EMA12 減 EMA26，再和自己的 9 期平均比。規則檔記錄柱狀圖穿越零。

## 代表什麼

零線看大方向，訊號線交叉看動能轉折，也可以看背離。

## 什麼時候失效

沒有上下限，不適合判斷過熱。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時比較有用，盤整會來回打臉。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/macd.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/macd-moving-average-convergence-divergence-oscillator.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000502344/>（延伸閱讀，寫這條時沒有讀這一頁）
- Fidelity：<https://www.fidelity.com/bin-public/060_www_fidelity_com/documents/learning-center/Understanding-Indicators-TA.pdf>
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/oscillators-macd-rsi-stochastics>
