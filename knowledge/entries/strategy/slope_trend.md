# 斜率趨勢（Slope performance trend）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 基底策略，趨勢
- **方向：** 做多、放空
- **用到的指標：** 線性迴歸斜率、ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

最近 100 根收盤的線性迴歸斜率由負轉正；放空相反。

## 代表什麼

長期方向改變。

## 什麼時候失效

斜率在零附近來回。

## 進場

斜率轉正的下一根開盤做多。原文用月線 12 個月，還要求相對大盤的斜率也為正；這裡只有單一幣種，拿掉了相對強弱。

## 出場

斜率反向穿過零。

## 停損

離訊號收盤 3 倍 ATR14，是本專案補的。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 3 倍 ATR14，出場條件成立就在下一根開盤離場。
- **放空：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 3 倍 ATR14，出場條件成立就在下一根開盤離場。

來源沒有寫、由本專案補上的部分：停損、參數、放空方向。

## 適合的行情

- **教科書說法：** 上漲、下跌。長期趨勢。
- **實測：** 還沒有。

## 證據

- 原文是美股類股輪動的長線模型。crypto 測過以強弱輪動幣種（買最強的幣），不合格，那是另一種規則。
- 紀錄：[docs/STRATEGY_INDEX_V0_1.md](../../../docs/STRATEGY_INDEX_V0_1.md)

## 來源

- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/slope-performance-trend.md>
