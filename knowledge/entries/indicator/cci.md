# 順勢指標（Commodity channel index）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，動能
- **方向：** 做多、放空
- **用到的指標：** 順勢指標
- **TA-Lib：** `CCI`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

價格離平均多遠，用平均偏差當單位。規則檔記錄穿越 +100 和 −100。

## 代表什麼

高於 +100 是強勢，低於 −100 是弱勢。

## 什麼時候失效

沒有上下限，過熱標準很主觀。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時比較有用，盤整會來回打臉。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/cci.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/commodity-channel-index-cci.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000502001/>（延伸閱讀，寫這條時沒有讀這一頁）
