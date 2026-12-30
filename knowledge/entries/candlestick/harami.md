# 孕線（Harami）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** K 線型態，反轉
- **方向：** 做多、放空
- **用到的指標：** EMA、ATR
- **TA-Lib：** `CDLHARAMI`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

長 K 之後，一根反向小 K 的實體完全縮在前一根實體裡面。

## 代表什麼

走勢突然縮手，教科書視為可能反轉，力道比吞噬弱。

## 什麼時候失效

收盤越過第一根長 K 的極值。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在最近 2 根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 10 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在最近 2 根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 10 根。

來源沒有寫、由本專案補上的部分：停損、停利、最長持有、用 EMA10 判斷先前走勢。

## 適合的行情

- **教科書說法：** 上漲、下跌。需要先有一段明確走勢才有東西可以反轉。盤整時不適用。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：下跌後出現，53% 往上反轉；整體表現排 38（共 103 種，1 最好）。接近丟硬幣。
- Bulkowski 的歷史統計：上升後出現，53% 繼續往上；整體表現排 72（共 103 種，1 最好）。接近丟硬幣。
- Bulkowski 的數字來自股票歷史，不是加密貨幣，而且是方向的比例，不是獲利。

## 用在加密貨幣要注意

不靠跳空也會出現：30 萬根開盤等於前收的合成 K 線裡出現 34,971 次。這是次數，和賺不賺無關。

## 來源

- TA-Lib：<https://ta-lib.org/functions/cdlharami.html>（延伸閱讀，寫這條時沒有讀這一頁）
- ThePatternSite：<https://thepatternsite.com/HaramiBull.html>
- ThePatternSite：<https://thepatternsite.com/HaramiBear.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/candlestick-charts/candlestick-pattern-dictionary.md>
