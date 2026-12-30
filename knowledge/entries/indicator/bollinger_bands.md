# 布林帶（Bollinger bands）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，波動
- **方向：** 做多、放空
- **用到的指標：** 布林帶
- **TA-Lib：** `BBANDS`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

SMA20 上下各 2 個標準差。規則檔記錄收盤穿出上軌或下軌。

## 代表什麼

穿出代表相對偏高或偏低，不是自動的買賣訊號。

## 什麼時候失效

強趨勢會沿著軌道走很久。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 不限。不限，看你拿它配什麼。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/bbands.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/bollinger-bands.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000501840/>（延伸閱讀，寫這條時沒有讀這一頁）
- Fidelity：<https://www.fidelity.com/bin-public/060_www_fidelity_com/documents/learning-center/Understanding-Indicators-TA.pdf>
