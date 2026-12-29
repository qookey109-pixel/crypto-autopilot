# 下降通道突破（Descending price channel break）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，反轉
- **方向：** 做多
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

高點和低點沿著兩條往下的平行線走，至少五次碰線。我們的程式在收盤站上上緣時給做多訊號。

## 代表什麼

下跌的節奏被打破。目標價是突破點加上通道寬度。

## 什麼時候失效

收盤跌破最後一個低點，或馬上回到通道內。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 下跌。下跌走勢的末端。
- **實測：** 還沒有。

## 證據

- 讀到的來源沒有提供統計數字。

## 來源

- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/price-channel.md>
