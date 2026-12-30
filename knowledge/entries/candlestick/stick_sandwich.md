# 三明治（Stick sandwich）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** K 線型態，反轉
- **方向：** 做多
- **用到的指標：** EMA、ATR
- **TA-Lib：** `CDLSTICKSANDWICH`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

兩根黑 K 夾一根白 K，兩根黑 K 的收盤價幾乎一樣。

## 代表什麼

同一個收盤價守住兩次，教科書視為看漲。

## 什麼時候失效

收盤跌破那個價位。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在最近 3 根的極值再讓 0.1 倍 ATR，停利在停損距離的 2 倍，最多 10 根。

來源沒有寫、由本專案補上的部分：停損、停利、最長持有、用 EMA10 判斷先前走勢。

## 適合的行情

- **教科書說法：** 下跌。需要先有一段下跌才有東西可以反轉。盤整時不適用。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：下跌後出現，62% 繼續往下；整體表現排 14（共 103 種，1 最好）。
- Bulkowski 的數字來自股票歷史，不是加密貨幣，而且是方向的比例，不是獲利。他的結果和教科書方向相反，分類時請特別留意。

## 用在加密貨幣要注意

這個型態要靠跳空。加密貨幣全天交易，下一根開盤通常等於前一根收盤：在 30 萬根開盤等於前收的合成 K 線裡，TA-Lib 的定義出現 0 次，所以實際上很少會出現。

## 來源

- TA-Lib：<https://ta-lib.org/functions/cdlsticksandwich.html>（延伸閱讀，寫這條時沒有讀這一頁）
- ThePatternSite：<https://thepatternsite.com/StickSandwich.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/candlestick-charts/candlestick-pattern-dictionary.md>
