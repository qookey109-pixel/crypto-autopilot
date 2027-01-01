# 布林帶寬（Bollinger bandwidth）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，波動
- **方向：** 不分方向
- **用到的指標：** 布林帶寬
- **TA-Lib：** `BBW`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

布林帶上下軌的距離除以中線。規則檔記錄它縮到最近 100 根最窄的 10%。

## 代表什麼

很窄代表波動縮小，之後可能放大。

## 什麼時候失效

不告訴你方向，第一次突破常常是假的。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 波動小。波動縮小時。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 用在加密貨幣要注意

**待驗證的用法：極度縮量時先不做趨勢單。** 寬度縮到很窄時，突破容易來回假動作，可以用它擋掉新單。這和[布林收縮突破](../strategy/bollinger_squeeze.md)正好相反，兩種用法不能同時套在同一個策略上。門檻要事先定好。

## 來源

- TA-Lib：<https://ta-lib.org/functions/bbw.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/bollinger-bandwidth.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000501972/>（延伸閱讀，寫這條時沒有讀這一頁）
