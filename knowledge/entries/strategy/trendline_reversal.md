# 趨勢線反轉加 RSI（Trendline reversal with RSI）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 基底策略，趨勢、回歸
- **方向：** 做多、放空
- **用到的指標：** 趨勢線、RSI
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 測過，不合格

## 怎麼認

高低點一路降低時，收盤突破連接兩個高點的下降線，而且 RSI 比 10 根前高。放空相反。

## 代表什麼

走勢放緩、動能先轉，再用突破確認。

## 什麼時候失效

收盤跌破這段走勢的低點。

## 進場

突破趨勢線的下一根開盤做多。crypto 原本的條件是 RSI 低點墊高，這裡簡化成 RSI 比 10 根前高。

## 出場

這段跌幅的一半，最多 60 根。crypto 測過 78.6% 和 100%。

## 停損

這段走勢的最低點再讓 0.1 倍 ATR。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：放空方向、參數、最長持有。

## 適合的行情

- **教科書說法：** 下跌、上漲。趨勢末端。
- **實測：** 只測過做多的原版，不合格。

## 證據

- 來自 2140 頻道的做法。crypto 測過做多的原版，沒有候選兩年都賺。這條是簡化版，細節不同。
- 紀錄：[docs/STRATEGY_INDEX_V0_1.md](../../../docs/STRATEGY_INDEX_V0_1.md)
- 紀錄：[config/trendline_reversal_evaluation_plan_v0_1.json](../../../config/trendline_reversal_evaluation_plan_v0_1.json)

## 來源

- crypto-autopilot：<https://github.com/qookey109-pixel/crypto-autopilot/blob/main/web/assets/js/trader-guide.js>
