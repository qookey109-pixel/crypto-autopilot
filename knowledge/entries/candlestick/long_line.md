# 長 K 線（Long line candle）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** K 線型態，動能
- **方向：** 做多、放空
- **用到的指標：** EMA、ATR
- **TA-Lib：** `CDLLONGLINE`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

實體明顯大於最近平均，影線短。顏色決定方向。

## 代表什麼

單邊力道強，常當成其他型態的第一根。

## 什麼時候失效

收盤回到這根 K 的一半。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在這根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 10 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在這根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 10 根。

來源沒有寫、由本專案補上的部分：停損、停利、最長持有、用 EMA10 判斷先前走勢。

## 適合的行情

- **教科書說法：** 不限。有明確走勢時當順勢訊號。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：不限先前走勢（白 K），58% 延續原走勢；整體表現排 53（共 103 種，1 最好）。
- Bulkowski 的歷史統計：不限先前走勢（黑 K），53% 延續原走勢；整體表現排 19（共 103 種，1 最好）。接近丟硬幣。
- Bulkowski 的數字來自股票歷史，不是加密貨幣，而且是方向的比例，不是獲利。

## 用在加密貨幣要注意

不靠跳空也會出現：30 萬根開盤等於前收的合成 K 線裡出現 61,002 次。這是次數，和賺不賺無關。

## 來源

- TA-Lib：<https://ta-lib.org/functions/cdllongline.html>（延伸閱讀，寫這條時沒有讀這一頁）
- ThePatternSite：<https://thepatternsite.com/LongWhiteDay.html>
- ThePatternSite：<https://thepatternsite.com/LongBlack.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/candlestick-charts/candlestick-pattern-dictionary.md>
