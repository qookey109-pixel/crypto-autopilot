# 相對強弱指標（Relative strength index）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，動能
- **方向：** 做多、放空
- **用到的指標：** 相對強弱指標
- **TA-Lib：** `RSI`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

把最近漲跌幅度換成 0 到 100。規則檔記錄從 30 以下回升、從 70 以上回落。

## 代表什麼

70 以上過熱，30 以下過冷，50 是多空分界。

## 什麼時候失效

強趨勢中會長時間停在極端區。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 盤整。盤整比較有用，強趨勢中容易太早反手。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/rsi.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/relative-strength-index-rsi.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000502338/>（延伸閱讀，寫這條時沒有讀這一頁）
- Fidelity：<https://www.fidelity.com/bin-public/060_www_fidelity_com/documents/learning-center/Understanding-Indicators-TA.pdf>
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/oscillators-macd-rsi-stochastics>
