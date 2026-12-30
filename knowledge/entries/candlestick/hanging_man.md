# 吊人線（Hanging man）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** K 線型態，反轉
- **方向：** 放空
- **用到的指標：** EMA、ATR
- **TA-Lib：** `CDLHANGINGMAN`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

外形和錘子線一樣，但出現在上升之後。

## 代表什麼

盤中出現過大賣壓，教科書視為見頂警訊，要下一根收低才算確認。

## 什麼時候失效

收盤站上吊人線的高點。

## 規則檔怎麼做

- **放空：** 訊號收盤後的下一根開盤進場，停損在這根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 10 根。

來源沒有寫、由本專案補上的部分：停損、停利、最長持有、用 EMA10 判斷先前走勢。

## 適合的行情

- **教科書說法：** 上漲。需要先有一段上升才有東西可以反轉。盤整時不適用。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：上升後出現，59% 繼續往上；整體表現排 87（共 103 種，1 最好）。
- Bulkowski 的數字來自股票歷史，不是加密貨幣，而且是方向的比例，不是獲利。他的結果和教科書方向相反，分類時請特別留意。

## 用在加密貨幣要注意

不靠跳空也會出現：30 萬根開盤等於前收的合成 K 線裡出現 10,139 次。這是次數，和賺不賺無關。

## 來源

- TA-Lib：<https://ta-lib.org/functions/cdlhangingman.html>（延伸閱讀，寫這條時沒有讀這一頁）
- ThePatternSite：<https://thepatternsite.com/HangingMan.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/candlestick-charts/candlestick-pattern-dictionary.md>
