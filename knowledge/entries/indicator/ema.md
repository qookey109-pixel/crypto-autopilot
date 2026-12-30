# 指數移動平均（Exponential moving average）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，趨勢
- **方向：** 做多、放空
- **用到的指標：** 指數移動平均
- **TA-Lib：** `EMA`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

越近的價格權重越大的平均，反應比 SMA 快。規則檔記錄收盤穿越 EMA20。

## 代表什麼

比 SMA 早一點看到方向改變。

## 什麼時候失效

反應快，盤整時假訊號也更多。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時比較有用，盤整會來回打臉。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/ema.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/moving-averages-simple-and-exponential.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000592270/>（延伸閱讀，寫這條時沒有讀這一頁）
- Fidelity：<https://www.fidelity.com/bin-public/060_www_fidelity_com/documents/learning-center/Understanding-Indicators-TA.pdf>
