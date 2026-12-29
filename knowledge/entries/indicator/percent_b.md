# 布林帶 %B（Bollinger %B）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，波動
- **方向：** 做多、放空
- **用到的指標：** 布林帶 %B
- **TA-Lib：** `PERCENTB`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

價格在布林帶裡的位置：0 是下軌、0.5 是中線、1 是上軌。

## 代表什麼

把布林帶變成一個數字，方便寫條件。

## 什麼時候失效

極端值不一定代表過熱。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 盤整。盤整比較有用，強趨勢中容易太早反手。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/percentb.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/b-indicator.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000501971/>（延伸閱讀，寫這條時沒有讀這一頁）
