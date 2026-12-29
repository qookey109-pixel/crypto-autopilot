# MACD 穿越訊號線（MACD signal cross）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 基底策略，動能、趨勢
- **方向：** 做多、放空
- **用到的指標：** MACD、ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 測過，不合格

## 怎麼認

MACD（12、26）穿過它的 9 期訊號線，也就是柱狀圖由負轉正或由正轉負。

## 代表什麼

短期動能開始強過長期動能。

## 什麼時候失效

柱狀圖馬上又翻回去。

## 進場

柱狀圖由負轉正的下一根開盤做多，由正轉負放空。

## 出場

反向穿越，或達到停損距離的 2 倍。

## 停損

離訊號收盤 2.5 倍 ATR14，和 crypto 現有策略的預設一樣。來源沒寫停損。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 2.5 倍 ATR14，停利在停損距離的 2 倍，出場條件成立就在下一根開盤離場。
- **放空：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 2.5 倍 ATR14，停利在停損距離的 2 倍，出場條件成立就在下一根開盤離場。

來源沒有寫、由本專案補上的部分：停損、停利。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時。
- **實測：** 只測過做多和 ZEC 的 30 分鐘版，不合格。

## 證據

- crypto 測過兩次。全 Pionex 幣種做多：日線四組參數兩年都賺，但只有 40% 的幣獲利，沒通過；4 小時的也沒通過。另外 ZEC 的 30 分鐘 MACD 測了 2,304 組，最好的 24 組在確認期全部虧錢，原始 12/26/9 整段虧 81%。
- 紀錄：[docs/STRATEGY_GENERATION_V0_1.md](../../../docs/STRATEGY_GENERATION_V0_1.md)
- 紀錄：[docs/BITGET_MACD_ZEC_VALIDATION_V0_2_EVIDENCE.md](../../../docs/BITGET_MACD_ZEC_VALIDATION_V0_2_EVIDENCE.md)

## 來源

- TradingView：<https://tw.tradingview.com/support/solutions/43000644943/>
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/oscillators-macd-rsi-stochastics>
