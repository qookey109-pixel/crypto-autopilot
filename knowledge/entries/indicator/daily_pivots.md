# 日樞軸點（Daily pivot points）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，價格
- **方向：** 做多、放空
- **用到的指標：** 日樞軸點
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

用前一個 UTC 日的高、低、收算出中心 P，以及 R1、R2、S1、S2。只能用在比一天短的 K 線。

## 代表什麼

在 P 上面偏多，R1、S1 當目標或支撐壓力。

## 什麼時候失效

只看前一天，不管現在發生什麼事。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 不限。不限，看你拿它配什麼。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 用在加密貨幣要注意

股票用交易日，這裡用 UTC 日，也就是台灣早上 8 點換日。

## 來源

- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/pivot-points.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000521824/>（延伸閱讀，寫這條時沒有讀這一頁）
