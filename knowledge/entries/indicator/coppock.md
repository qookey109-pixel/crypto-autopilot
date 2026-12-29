# 估波曲線（Coppock curve）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，動能
- **方向：** 做多、放空
- **用到的指標：** 估波曲線
- **TA-Lib：** `COPPOCK`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

兩個長期變動率相加再平滑。原本用月線找大底。

## 代表什麼

由負轉正是買進訊號。

## 什麼時候失效

賣出訊號不可靠。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時比較有用，盤整會來回打臉。
- **實測：** 還沒有。

## 證據

- 來源沒有提供統計數字。

## 來源

- TA-Lib：<https://ta-lib.org/functions/coppock.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/coppock-curve.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000589114/>（延伸閱讀，寫這條時沒有讀這一頁）
