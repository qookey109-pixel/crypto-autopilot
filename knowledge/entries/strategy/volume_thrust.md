# 放量上漲（Volume thrust）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 基底策略，動能、成交量
- **方向：** 做多、放空
- **用到的指標：** 成交量、ATR、EMA
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 測過，不合格

## 怎麼認

一根實體至少 1 倍 ATR 的 K，成交量比最近 20 根平均高 1 個標準差以上，而且在 EMA200 的同一側。

## 代表什麼

有量的大動作比沒量的可信。

## 什麼時候失效

下一根就把漲幅吐回去。

## 進場

條件成立的下一根開盤進場。

## 出場

達到停損距離的 3 倍，最多 60 根。

## 停損

離訊號收盤 3 倍 ATR14。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 3 倍 ATR14，停利在停損距離的 3 倍，最多 60 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 3 倍 ATR14，停利在停損距離的 3 倍，最多 60 根。

來源沒有寫、由本專案補上的部分：放空方向、最長持有。

## 適合的行情

- **教科書說法：** 上漲、下跌、波動大。趨勢中的放量。
- **實測：** 只測過做多，不合格。

## 證據

- 分析師大聲用的想法。做多在全 Pionex 幣種 4 小時線四組參數兩年都賺，但差距太大；換到 Binance 2020-08 到 2023-07 再測只有第一年賺，已結案。
- 紀錄：[docs/STRATEGY_GENERATION_V0_1.md](../../../docs/STRATEGY_GENERATION_V0_1.md)
- 紀錄：[config/volume_thrust_earlier_years_plan_v0_1.json](../../../config/volume_thrust_earlier_years_plan_v0_1.json)

## 來源

- crypto-autopilot：<https://github.com/qookey109-pixel/crypto-autopilot/blob/main/docs/STRATEGY_GENERATION_V0_1.md>
