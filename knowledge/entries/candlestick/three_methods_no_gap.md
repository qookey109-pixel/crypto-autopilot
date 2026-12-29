# 三法（無跳空版）（Three methods without gaps）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** K 線型態，續勢
- **方向：** 做多、放空
- **用到的指標：** ATR、EMA
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

長 K 實體至少 0.7 倍 ATR，接著三根都留在它的高低範圍內（容許超出 0.1 倍 ATR）並且往回收，第五根順原方向收過長 K 的極值。

## 代表什麼

中途休息後繼續。

## 什麼時候失效

收盤越過長 K 的另一端。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在最近 5 根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 10 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在最近 5 根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 10 根。

來源沒有寫、由本專案補上的部分：停損、停利、最長持有、用 EMA10 判斷先前走勢。

## 適合的行情

- **教科書說法：** 上漲、下跌。需要先有一段明確走勢。盤整時不適用。
- **實測：** 還沒有。

## 證據

- 放寬後就不再是原本統計的那個型態，所以來源的數字不能套用在這裡。

## 用在加密貨幣要注意

這是本專案替沒有跳空的市場放寬的版本，不是教科書定義。嚴格版是 candlestick.rising_falling_three_methods。

## 來源

- ThePatternSite：<https://thepatternsite.com/Rising3Methods.html>
- ThePatternSite：<https://thepatternsite.com/Falling3Methods.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/candlestick-charts/candlestick-pattern-dictionary.md>
