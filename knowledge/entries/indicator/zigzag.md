# 之字線（ZigZag）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，價格
- **方向：** 做多、放空
- **用到的指標：** 之字線
- **TA-Lib：** `ZIGZAG`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

只連接超過 5% 的轉折，把小波動濾掉。規則檔記錄方向翻轉的那一根。

## 代表什麼

看清楚波段結構。

## 什麼時候失效

一般圖上的之字線最後一段會重畫，是事後諸葛。TA-Lib 的輸出不會改動過去的值，但確認比較晚。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 不限。不限，看你拿它配什麼。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/zigzag.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/zigzag.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000591664/>（延伸閱讀，寫這條時沒有讀這一頁）
