# 通道突破（唐奇安）（Donchian channel breakout）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 基底策略，突破、趨勢
- **方向：** 做多、放空
- **用到的指標：** 唐奇安通道、ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 測過，不合格

## 怎麼認

收盤突破前 20 根的最高點或最低點。

## 代表什麼

創新高的東西常常繼續創新高，賭少數大趨勢。

## 什麼時候失效

突破後收盤回到通道內。假突破很常見。

## 進場

收盤高過前 20 根最高點的下一根開盤做多，低於最低點放空。TradingView 的「通道突破」預設 5 根、用掛單成交；「價格通道」是同一個想法；StockCharts 引用的唐奇安四週規則也是。

## 出場

收盤反向突破前 10 根的極值。

## 停損

離訊號收盤 2.5 倍 ATR14，和 crypto 現有策略的預設一樣。來源沒寫停損。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 2.5 倍 ATR14，出場條件成立就在下一根開盤離場。
- **放空：** 訊號收盤後的下一根開盤進場，停損在離訊號收盤 2.5 倍 ATR14，出場條件成立就在下一根開盤離場。

來源沒有寫、由本專案補上的部分：停損、出場條件、參數。

## 適合的行情

- **教科書說法：** 上漲、下跌、波動大。趨勢啟動時。盤整最差。
- **實測：** 只測過做多，不合格。

## 證據

- 這是 crypto 現有的突破家族（20 或 55 根，可加放量），也是分析師小衝、大山和多個固定策略用的想法。做多在三種歷史上都測過，沒有任何一組參數通過。日線突破在 Binance 2020-08 到 2023-07 只有第一年賺。
- 紀錄：[research/receipts/2026-12-22-price-family-evaluation-v0-2-completion.json](../../../research/receipts/2026-12-22-price-family-evaluation-v0-2-completion.json)
- 紀錄：[research/receipts/2026-12-22-pionex-all-coin-evaluation-v0-1-completion.json](../../../research/receipts/2026-12-22-pionex-all-coin-evaluation-v0-1-completion.json)
- 紀錄：[docs/STRATEGY_INDEX_V0_1.md](../../../docs/STRATEGY_INDEX_V0_1.md)
- 紀錄：[research/receipts/2026-12-22-daily-breakout-earlier-years-v0-1-completion.json](../../../research/receipts/2026-12-22-daily-breakout-earlier-years-v0-1-completion.json)

## 用在加密貨幣要注意

**待驗證的變化版：未平倉量增加才做突破。** 原版的突破已經測過不合格，這版只多了過濾條件，而且跟[未平倉量急增](open_interest_surge.md)用的是同一種資料。做多的寫法：

- **進場：** 4 小時收盤高過前 20 根最高點，而且同一份合約的未平倉量（用幣的數量算，不用美元）比 24 小時前多，下一根開盤進場。未平倉量在收盤後才公布或有缺口，就不做。
- **出場：** 收盤跌破前 10 根最低點，或抱滿 10 根。
- **再加一層：** 買賣價差超過 0.1%，或賣單數量不夠一次買完，就不進場。要有當時的掛單深度資料才能測這一層。

比較時，要用同一批突破、同樣的出場和成本，看過濾後整體有沒有變好，也要列出被擋掉的交易。出自專案收到的網站研究報告，數字是報告自訂的例子，沒有附成績。

## 來源

- TradingView：<https://tw.tradingview.com/support/solutions/43000599828/>
- TradingView：<https://tw.tradingview.com/support/solutions/43000601862/>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/swing-charting.md>
