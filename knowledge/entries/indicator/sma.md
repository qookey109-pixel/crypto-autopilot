# 簡單移動平均（Simple moving average）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，趨勢
- **方向：** 做多、放空
- **用到的指標：** 簡單移動平均
- **TA-Lib：** `SMA`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

最近 N 根收盤的平均。常看價格在線上或線下、線往上或往下，以及兩條線交叉。規則檔記錄收盤穿越 SMA20。

## 代表什麼

平均成本的方向。

## 什麼時候失效

落後，盤整時會連續給假訊號。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時比較有用，盤整會來回打臉。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/sma.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/moving-averages-simple-and-exponential.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000696841/>（延伸閱讀，寫這條時沒有讀這一頁）
- Fidelity：<https://www.fidelity.com/bin-public/060_www_fidelity_com/documents/learning-center/Understanding-Indicators-TA.pdf>
