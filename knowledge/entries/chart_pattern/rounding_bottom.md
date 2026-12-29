# 圓弧底（Rounding bottom）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，反轉
- **方向：** 做多
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

下跌、走平、再慢慢漲回起跌點，像一個碗。我們的程式要求 20 到 150 根、低點在中間一半、至少四成時間在下面三分之一，收盤站上左邊的起跌點才算完成。停損放在碗的中間，因為碗底太遠。

## 代表什麼

賣壓慢慢換成買盤。目標價是突破點加上碗的深度。

## 什麼時候失效

收盤跌回碗的一半以下。V 形反彈不算。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有、停損。

## 適合的行情

- **教科書說法：** 下跌。長期下跌之後。StockCharts 說週線最適合看。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：向上突破後約 65% 走到型態高度的目標價；整體表現排 7（共 39，1 最好）。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- ThePatternSite：<https://thepatternsite.com/id75.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/rounding-bottom.md>
