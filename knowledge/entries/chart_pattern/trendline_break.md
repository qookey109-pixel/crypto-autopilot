# 趨勢線突破（Trendline break）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，反轉
- **方向：** 做多、放空
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 測過，不合格

## 怎麼認

高點和低點都越來越低時，連接最近兩個高點畫下降線，收盤站上這條線就做多。上升時相反。我們的程式的停損在這段走勢的極值，停利抓這段幅度的一半。

## 代表什麼

走勢的節奏被打破，可能反轉。

## 什麼時候失效

收盤越過這段走勢的極值。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。
- **放空：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：停利、最長持有。

## 適合的行情

- **教科書說法：** 下跌、上漲。有明確走勢、開始放緩的時候。
- **實測：** 還沒有。

## 證據

- 這個專案測過很接近的規則：2140 頻道的趨勢線反轉，以及不看 RSI 的日線趨勢線突破，兩次都不合格。那兩次只做多，細節也和這條不同。
- 紀錄：[docs/STRATEGY_INDEX_V0_1.md](../../../docs/STRATEGY_INDEX_V0_1.md)
- 紀錄：[config/trendline_reversal_evaluation_plan_v0_1.json](../../../config/trendline_reversal_evaluation_plan_v0_1.json)
- 紀錄：[config/trendline_break_earlier_years_plan_v0_1.json](../../../config/trendline_break_earlier_years_plan_v0_1.json)

## 來源

- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/trend-lines.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000741165/>（延伸閱讀，寫這條時沒有讀這一頁）
