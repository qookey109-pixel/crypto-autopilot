# 碰撞反轉底（Bump-and-run reversal bottom）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，反轉
- **方向：** 做多
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

碰撞反轉頂的顛倒：先沿下降線慢跌，再加速急跌遠離這條線，最後收盤站上這條線。我們的程式用相同的條件。

## 代表什麼

恐慌殺低後回到原本的線上面。目標價是突破點加上導入段的高度。

## 什麼時候失效

收盤又跌回線下，並跌破最近的低點。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 下跌、波動大。急跌之後。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：向上突破後約 76% 走到型態高度的目標價；整體表現排 1（共 39，1 最好）。他的目標價算到型態的最高點，我們的規則只算導入段高度，所以比例不能直接套用。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- ThePatternSite：<https://thepatternsite.com/id75.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/bump-and-run-reversal.md>
