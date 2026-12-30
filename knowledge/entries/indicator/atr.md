# 平均真實波幅（Average true range）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，波動
- **方向：** 不分方向
- **用到的指標：** 平均真實波幅
- **TA-Lib：** `ATR`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

平均一根會走多遠，包含跳空。規則檔記錄 ATR14 升過 ATR50。

## 代表什麼

用來決定停損要放多遠、部位要多大。不分方向。

## 什麼時候失效

是價格單位，不同幣不能直接比，要除以價格。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 不限。不限，看你拿它配什麼。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/atr.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/average-true-range-atr.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000501823/>（延伸閱讀，寫這條時沒有讀這一頁）
- Fidelity：<https://www.fidelity.com/bin-public/060_www_fidelity_com/documents/learning-center/Understanding-Indicators-TA.pdf>
