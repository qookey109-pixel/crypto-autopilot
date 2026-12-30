# 假突破反向（Failed breakout reversal）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 基底策略，回歸
- **方向：** 做多、放空
- **用到的指標：** 波段高低點、ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 測過，不合格

## 怎麼認

收盤突破最近的波段高點，但 5 根內又收回高點之下，就放空；跌破低點又收回來就做多。

## 代表什麼

跟著突破進場的人被套，會反向平倉。

## 什麼時候失效

收盤再次站上那個波段高點。

## 進場

收回波段點內的下一根開盤反向進場。

## 出場

達到停損距離的 2 倍，最多 30 根。crypto 原版抓突破前那段漲幅的 78.6%。

## 停損

最近 6 根的極值再讓 0.1 倍 ATR，也就是這次突破的最高價。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在最近 6 根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 30 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在最近 6 根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 30 根。

來源沒有寫、由本專案補上的部分：停利、最長持有、放空方向。

## 適合的行情

- **教科書說法：** 盤整。區間上下緣。
- **實測：** 只測過放空，不合格。

## 證據

- 分析師小疑用的想法。crypto 測過放空：4 小時線扣成本前就虧，日線第二年虧。做多方向沒測過，是照鏡像補的。
- 紀錄：[docs/CHANNEL_2140_METHODS_RESEARCH_V0_1.md](../../../docs/CHANNEL_2140_METHODS_RESEARCH_V0_1.md)
- 紀錄：[config/channel_2140_methods_evaluation_plan_v0_1.json](../../../config/channel_2140_methods_evaluation_plan_v0_1.json)

## 來源

- crypto-autopilot：<https://github.com/qookey109-pixel/crypto-autopilot/blob/main/docs/CHANNEL_2140_METHODS_RESEARCH_V0_1.md>
