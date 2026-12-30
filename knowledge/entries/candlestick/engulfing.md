# 吞噬（Engulfing）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** K 線型態，反轉
- **方向：** 做多、放空
- **用到的指標：** EMA、ATR
- **TA-Lib：** `CDLENGULFING`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

兩根顏色相反的 K，第二根的實體完全包住第一根的實體，影線不算。TA-Lib 允許一端剛好相等，這時訊號值是 80，不是 100。

## 代表什麼

一根就把前一根的漲跌全部吃回來。下跌後的白吞黑看漲，上升後的黑吞白看跌。

## 什麼時候失效

收盤越過這兩根的極值；或出現在盤整裡，前面沒有走勢可以反轉。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在最近 2 根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 10 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在最近 2 根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 10 根。

來源沒有寫、由本專案補上的部分：停損、停利、最長持有、用 EMA10 判斷先前走勢。

## 適合的行情

- **教科書說法：** 上漲、下跌。需要先有一段明確走勢才有東西可以反轉。盤整時不適用。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：下跌後出現，63% 往上反轉；整體表現排 84（共 103 種，1 最好）。
- Bulkowski 的歷史統計：上升後出現，79% 往下反轉；整體表現排 91（共 103 種，1 最好）。
- Bulkowski 的數字來自股票歷史，不是加密貨幣，而且是方向的比例，不是獲利。

## 用在加密貨幣要注意

不靠跳空也會出現：30 萬根開盤等於前收的合成 K 線裡出現 74,310 次。這是次數，和賺不賺無關。

## 來源

- TA-Lib：<https://ta-lib.org/functions/cdlengulfing.html>
- ThePatternSite：<https://thepatternsite.com/BullEngulfing.html>
- ThePatternSite：<https://thepatternsite.com/BearEngulfing.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/candlestick-charts/candlestick-pattern-dictionary.md>
