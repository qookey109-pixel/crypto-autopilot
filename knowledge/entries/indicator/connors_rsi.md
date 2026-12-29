# 康納 RSI（Connors RSI）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，動能
- **方向：** 做多、放空
- **用到的指標：** 康納 RSI
- **TA-Lib：** `CRSI`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

短 RSI、連漲連跌天數和漲幅排名三者的平均。

## 代表什麼

10 以下可能是買點，90 以上可能回檔。

## 什麼時候失效

偶爾會給假訊號。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 盤整。盤整比較有用，強趨勢中容易太早反手。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/crsi.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/connorsrsi.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000502017/>（延伸閱讀，寫這條時沒有讀這一頁）
