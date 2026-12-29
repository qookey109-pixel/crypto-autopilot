# 諧波型態（Harmonic patterns）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，反轉
- **方向：** 做多、放空
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

五個轉折 X、A、B、C、D，各段長度符合固定的費波納契比例。沿用 crypto 現有程式的比例表，包含 Gartley、Bat、Butterfly 和 Crab 四種。D 點要等右邊三根 K 收完才確認。

## 代表什麼

D 點附近可能是反轉的位置。它只給位置，不是進場訊號。目標價抓 A 到 D 的 61.8%。

## 什麼時候失效

收盤越過 D 點和 X 點較遠的那個。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 盤整、上漲、下跌。來源沒有限定行情。
- **實測：** 還沒有。

## 證據

- 來源只列出 Gartley 的比例，其他三種用的是 crypto 既有的比例表。沒有統計數字。
- 紀錄：[docs/DETERMINISTIC_TECHNICAL_DETECTORS_V0_1.md](../../../docs/DETERMINISTIC_TECHNICAL_DETECTORS_V0_1.md)

## 來源

- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/harmonic-patterns.md>
- crypto-autopilot：<https://github.com/qookey109-pixel/crypto-autopilot/blob/main/docs/DETERMINISTIC_TECHNICAL_DETECTORS_V0_1.md>
