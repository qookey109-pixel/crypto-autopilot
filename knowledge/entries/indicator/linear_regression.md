# 線性迴歸線（Linear regression）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，趨勢、統計
- **方向：** 做多、放空
- **用到的指標：** 線性迴歸線
- **TA-Lib：** `LINEARREG`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

對最近 N 根收盤畫最適合的直線，取最後一點。

## 代表什麼

價格離這條線很遠代表走得太急。

## 什麼時候失效

只看過去，價格轉彎時線要一段時間才跟上。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時比較有用，盤整會來回打臉。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/linearreg.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/linear-regression-forecast.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000644936/>（延伸閱讀，寫這條時沒有讀這一頁）
