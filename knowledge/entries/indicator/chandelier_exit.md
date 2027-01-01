# 吊燈停損（Chandelier exit）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，趨勢、波動
- **方向：** 做多、放空
- **用到的指標：** 吊燈停損
- **TA-Lib：** `CE`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

從最近 22 根最高點往下掛 3 倍 ATR，當多單的停損；空單相反。

## 代表什麼

收盤越過它，表示該重新檢查這個部位。

## 什麼時候失效

盤整時價格會來回越過。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時比較有用，盤整會來回打臉。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 用在加密貨幣要注意

**拿來當追蹤停損時要多記一個值。** 這條線本身不會只往有利的方向走：ATR 變大，或舊的高點離開 22 根視窗，多單的線就會往下移。想要停損只收緊不放寬，要另外記住進場後出現過的最高線（空單記最低線）。這是外加的規則，和原版要分開比較。

## 來源

- TA-Lib：<https://ta-lib.org/functions/ce.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/chandelier-exit.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000773013/>（延伸閱讀，寫這條時沒有讀這一頁）
