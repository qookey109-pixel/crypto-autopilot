# 均勢指標（Balance of power）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，動能
- **方向：** 做多、放空
- **用到的指標：** 均勢指標
- **TA-Lib：** `BOP`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

收盤減開盤，除以高低範圍。

## 代表什麼

大於零買方掌控，小於零賣方掌控。

## 什麼時候失效

零線穿越太頻繁，要平滑或確認。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 不限。不限，看你拿它配什麼。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/bop.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/balance-of-power-bop.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000589100/>（延伸閱讀，寫這條時沒有讀這一頁）
