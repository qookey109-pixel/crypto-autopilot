# 晨星／夜星（無跳空版）（Morning / evening star without gaps）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** K 線型態，反轉
- **方向：** 做多、放空
- **用到的指標：** ATR、EMA
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

第一根實體至少 0.5 倍 ATR，第二根實體不到 0.3 倍 ATR，第三根反向、實體至少 0.5 倍 ATR，而且收過第一根實體的一半。不要求跳空。

## 代表什麼

走勢、停頓、反轉三步，和晨星、夜星的想法相同。

## 什麼時候失效

收盤越過這三根的極值。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在最近 3 根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 10 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在最近 3 根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 10 根。

來源沒有寫、由本專案補上的部分：停損、停利、最長持有、用 EMA10 判斷先前走勢。

## 適合的行情

- **教科書說法：** 上漲、下跌。需要先有一段明確走勢。盤整時不適用。
- **實測：** 還沒有。

## 證據

- 放寬後就不再是原本統計的那個型態，所以來源的數字不能套用在這裡。

## 用在加密貨幣要注意

這是本專案替沒有跳空的市場放寬的版本，不是教科書定義。嚴格版是 candlestick.morning_star 和 candlestick.evening_star。

## 來源

- ThePatternSite：<https://thepatternsite.com/MorningStar.html>
- ThePatternSite：<https://thepatternsite.com/EveningStar.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/candlestick-charts/candlestick-pattern-dictionary.md>
