# 累積派發線（Accumulation / distribution line）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，成交量
- **方向：** 做多、放空
- **用到的指標：** 累積派發線
- **TA-Lib：** `AD`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

依收盤在高低範圍的位置分配成交量，再累計。

## 代表什麼

往上代表買盤累積，和價格背離時要注意。

## 什麼時候失效

和價格隔了兩層，有時會脫節。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 不限。不限，看你拿它配什麼。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/ad.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/accumulation-distribution-line.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000501770/>（延伸閱讀，寫這條時沒有讀這一頁）
- Fidelity：<https://www.fidelity.com/bin-public/060_www_fidelity_com/documents/learning-center/Understanding-Indicators-TA.pdf>
