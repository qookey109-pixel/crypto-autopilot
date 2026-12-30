# 流動性掃單（Liquidity sweep and reclaim）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，反轉
- **方向：** 做多、放空
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

這根 K 的低點跌破前 20 根的最低點，收盤又回到那個低點之上，就看漲；高點那邊相反。同一根兩邊都掃過就不算。

## 代表什麼

把停損單掃掉之後價格又回來。

## 什麼時候失效

收盤再次越過這根 K 的極值。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在停損距離的 2 倍，最多 20 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在停損距離的 2 倍，最多 20 根。

來源沒有寫、由本專案補上的部分：停損、最長持有、停利。

## 適合的行情

- **教科書說法：** 盤整。區間的邊緣。
- **實測：** 還沒有。

## 證據

- 這是 crypto 10/6 自己定下的研究定義，不在你給的網站裡。沒有測過能不能賺錢。
- 紀錄：[docs/DETERMINISTIC_TECHNICAL_DETECTORS_V0_1.md](../../../docs/DETERMINISTIC_TECHNICAL_DETECTORS_V0_1.md)

## 來源

- crypto-autopilot：<https://github.com/qookey109-pixel/crypto-autopilot/blob/main/docs/DETERMINISTIC_TECHNICAL_DETECTORS_V0_1.md>
