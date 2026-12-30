# 回測與統計驗證

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [研究索引](index.json)

保留當時可取得的資訊，事先定義比較基準和試驗次數，讓結果能重算。

## 決策早於切點就能拿去訓練嗎？

每列記錄輸入可得時間、決策時間、答案完整可得時間。只用當時已知輸入，且答案在訓練截止前已確定的列。掛單等待時間不固定，不能只刪除最後一根。

> 09:00 產生訊號，09:15 成交，09:45 才平倉。09:30 訓練時應排除這列。若 09:48 才收到退出資料，09:46 仍不能使用。

**核對方式**　把資料截短至決策當下再重算，先前特徵和預測應保持不變。答案期限未到的樣本不可用零補齊。

延伸查閱　[時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html) · [成交模擬的兩種假設](https://note.com/btcml/n/n9f730e59848c)

## 如何分開訓練、選參與驗證？

依時間向前移動。每輪只在訓練段估計縮放、缺值處理與模型，另用較晚的時段選參，鎖定後才評估再下一段。切點遇到未結束的標籤就剔除。

> 示意分割為 1 至 3 月訓練、4 月選參、5 月評估。若再依 5 月結果改動，5 月便屬已用資料，不能繼續當作獨立檢驗。

**核對方式**　同時列出各窗結果、樣本量和最差時段。時間有缺口時依實際時長比較。此處只示範切法，未開啟專案封存資料。

延伸查閱　[時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

## 試了很多組參數，如何避免只留下巧合？

先定義一批嘗試的範圍，保留失敗版本、參數和使用的日期。預先寫下比較門檻、主要指標與停止條件，同一段歷史的反覆嘗試須一併計入。

> 若採 Bonferroni 示意，整體顯著水準 0.05，10 個假設各用 0.005。單次 p 值 0.02 在這個例子不夠。此算例不替換專案既有門檻。

**核對方式**　不能事後換主要指標、挑最好的一年，或把相同策略改名後重新計次。報酬有時間相依性時，需說明抽樣方法。

延伸查閱　[策略生成與篩選](../../docs/STRATEGY_GENERATION_V0_1.md) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

## 模型篩選是否真的多帶來收益？

鎖定相同時段、商品池、可用資金、成交規則與成本，對照每次都提出委託與只選預測為正的機會。比較每次機會淨報酬、成交率、資金占用與最大回撤。

> 100 次訊號只選 20 次，其中 10 次成交共賺 50。按成交計為 5，按已選機會為 2.5，按所有訊號為 0.5。三者分母不同。

**核對方式**　對照組也要受相同部位上限約束。檢查下架標的、成本加壓及去除最大獲利來源後，結論是否仍成立。

延伸查閱　[策略生成與篩選](../../docs/STRATEGY_GENERATION_V0_1.md) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

## 增加一層確認後勝率變高，真的有增益嗎？

把原訊號分成有確認和無確認兩組。先在同市場狀態、流動性、方向與持有期內比較，另報整體覆蓋率和每個原始機會的淨收益。缺資料的樣本另列。

> 原有 100 個機會，加入放量條件後留下 20 個，平均淨利 0.3R，另 80 個平均 0.1R。若資金不衝突，全部共 14R，篩選後只剩 6R。每筆改善不代表每段時間賺更多。

**核對方式**　在後續時間段鎖定條件，逐一移除確認來源。比較相同風險、次數和曝險下的基準，記錄最差月份和未觸發比例。

延伸查閱　[驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md) · [策略生成與篩選](../../docs/STRATEGY_GENERATION_V0_1.md) · [相對成交量](../entries/indicator/relative_volume.md)

## 什麼樣的兩筆研究結果可以排在一起？

先固定資料源、可交易幣種集合、方向、週期、樣本外日期、成本與資金分配。按不同候選版本分列試驗次數和實際成交數。通過原資格且有可追溯同條件證據才進比較組。

> 一份日線報告測了 200 種參數，最後只有 18 筆交易。另一份小時線報告有 200 筆成交。兩個 200 的分母不同，日期和持倉時間也不同，不能合成同一排行榜。

**核對方式**　核對每筆淨利、虧損、打平、最大回撤與樣本外紀錄。缺資料留空，沒通過的保留原因，不以教材示意、近似策略或同名其他幣種補值。

延伸查閱　[策略研究索引](../../docs/STRATEGY_INDEX_V0_1.md) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-large_trade_threshold"></a>

## 大單門檻怎麼避免把幣價上漲誤認成大戶增加？

**定義與計算** · [回導讀](paths.md#path-participants)

同時報三種口徑。用標的數量看規模，用成交價乘數量看名目金額，再對同場所前一段逐筆金額求分位數。既定門檻和分位門檻需分開追蹤。

> 一筆 50 枚的成交，單價從 100 到 200 時名目金額從 5,000 變 10,000。固定 8,000 的門檻只會納入後者，數量卻一樣。

**核對方式**　另列大單筆數占比與名目金額占比。用成交識別碼去重，檢查一筆母單拆成多筆後的敏感度。

**判讀限制**　用未來全期分位數回選早期交易，或將每筆大額成交都當作一個獨立大戶。

延伸查閱　[Coinbase 成交方向欄位](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproducttrades) · [百分位排名](../entries/indicator/percent_rank.md) · [CME 逐筆委託與冰山單](https://www.cmegroup.com/articles/faqs/market-by-order-mbo.html)

<a id="note-ob_gap_overlap"></a>

## 訂單塊和 FVG 同時出現，重疊有額外資訊嗎？

**待驗證假說** · [回導讀](paths.md#path-structure)

分別依原規則先畫兩區。重疊長度為兩上界較小者減兩下界較大者，負值歸零。以交集長度除聯集長度衡量重疊，另存是否來自同一段突破。

> 訂單塊 98 至 103，缺口 101 至 105。交集寬 2，聯集寬 7，重疊約 28.6%。若兩區只在 103 接觸，交集寬度為零。

**核對方式**　以同波動和相近突破幅度比較只有訂單塊、只有缺口和兩者同時出現三組，統一從兩者都可知時起算。

**判讀限制**　兩個標籤源於同一段價格跳動，卻直接把成功機率相乘或加倍。

延伸查閱　[訂單塊](../entries/chart_pattern/order_block.md) · [公允價值缺口（FVG）](../entries/chart_pattern/fair_value_gap.md) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-flow_markout"></a>

## 成交後價格往哪邊走，怎麼衡量被動成交的逆向選擇？

**定義與計算** · [回導讀](paths.md#path-flow)

從被動方角度量固定秒數後的中間價。被動買入用 (後續中間價−成交價) ÷ 成交價，被動賣出反向。乘一萬換成基點，分開短期價格變動和費用。

> 在 100 被動買進，1 秒後中間價 99.96，30 秒後 100.03。兩個觀察值為 −4 和 ＋3 基點。只取有利的秒數會改變結論。

**核對方式**　預先指定觀察期限，按成交量加權，同時保留未加權值、缺報比例及成交前價差。用新鮮的雙邊報價重算。

**判讀限制**　以整段後來的最佳價取代固定時點，或把中間價變動直接當成可實現的平倉利潤。

延伸查閱　[Coinbase 成交方向欄位](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproducttrades) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md) · [成交後價格變化的衡量](https://www.acadian-asset.com/au/-/media/files/perspective-pdfs/acadian---perspectives---coi-in-order-routing.pdf#page=4)

<a id="note-topk_precision"></a>

## 選前三名中了兩枚，和隨機選幣差多少？

**定義與計算** · [回導讀](paths.md#path-rotation)

在決策時固定可選集合與 K。用被選集合和事後前 K 名交集數除以 K，作前 K 命中率。若等機率不重複抽樣且無平手，期望命中率為 K ÷ 幣數。

> 十枚中選三枚，命中兩枚是 66.7%。等機率抽三枚，期望交集為 3×3 ÷ 10＝0.9 枚，期望命中率 30%。單期差距無法證明穩定。

**核對方式**　事先決定同分排序和下架處理。另看前 K 名費後等權報酬，因為選中兩枚仍可能被第三枚的大跌抵銷。

**判讀限制**　基準從不同幣池抽取，或移除預測後才下架的幣，導致分母改變。

延伸查閱　[選幣與隨機對照設計](../../config/coin_rotation_plan_v0_1.json) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-rotation_attribution"></a>

## 收益究竟來自選對板塊，還是在板塊裡選對幣？

**定義與計算** · [回導讀](paths.md#path-rotation)

把組合減基準報酬拆為兩部分。配置效果＝各板塊權重差乘該板塊基準報酬後加總。選幣效果＝組合板塊權重乘板塊內超額報酬後加總，這種寫法把交互項併入選幣。

> 兩板塊基準各半，報酬 10% 與 0%。組合權重 80%、20%，板塊內報酬 12%、−1%。組合 9.4% 減基準 5% 得 4.4 個百分點，其中配置 3，選幣 1.4。

**核對方式**　先對帳兩部分之和是否等於同一期超額報酬，保留現金類別。多期先逐期計算，另處理複利。

**判讀限制**　把重疊板塊重複加權，或用期末權重解釋已經發生的上漲。

延伸查閱　[相對強度比值](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/price-relative-relative-strength) · [CoinGecko 類別與幣種識別欄位](https://docs.coingecko.com/demo/reference/coins-markets) · [投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md) · [CFA Institute 績效歸因](https://www.cfainstitute.org/sites/default/files/-/media/documents/book/rf-lit-review/2019/rflr-performance-attribution.pdf#page=17)

<a id="note-forecast_missingness"></a>

## 模型只在容易的行情回傳結果，如何公平比較？

**定義與計算** · [回導讀](paths.md#path-forecast)

以所有預先排定的起點為母體，先報成功數和失敗原因。再對兩者皆有輸出的交集計算誤差，另列事前約定的缺報處理。兩種結果分開呈現。

> 100 次中模型成功 80 次，成功時 MAE 為 1。其餘 20 次若按事前規則改用基準且這組 MAE 為 5，全流程 MAE 為 1.8。不能用 1 代表全部。

**核對方式**　區分執行錯誤、超時、輸入不足和主動不預測。把高波動區與平靜區的缺報率並列。

**判讀限制**　看完真實答案才替缺報挑最有利的估值，或把失敗次數從母體直接刪掉。

延伸查閱　[專案滾動預測比較設計](../../config/forecast_history_trial_v0_1.json) · [九項預測比較原表](https://github.com/qookey109-pixel/crypto-autopilot/blob/e0ebcdd809aa12500ef6e48db13dc812e25578cb/research/receipts/2026-12-22-forecast-history-trial-v0-1-report.json) · [樸素預測基準](https://otexts.com/fpp3/simple-methods.html)

<a id="note-breadth_divergence"></a>

## 指數創高但廣度沒有創高，怎麼驗證背離有沒有用？

**待驗證假說** · [回導讀](paths.md#path-breadth)

先限定基準指數、創高窗口和廣度定義。每次指數創高時，只比同一時點與上一次已知高點的廣度。連續多根創高按事前規則合併，避免重複取樣。

> 指數從 100 升至 105，同一幣池站上 50 日線的比例從 72% 降至 54%，減少 18 個百分點。這只建立一個待驗證事件。

**核對方式**　與同樣創高但廣度同步上升的事件比較後續五日報酬、回落與樣本數，控制起始波動及幣池變更。

**判讀限制**　只挑發生崩跌之前的背離，忽略背離持續很久而價格仍走高的事件。

延伸查閱　[價格在均線之上的比例](https://chartschool.stockcharts.com/table-of-contents/market-indicators/percent-above-moving-average) · [市場廣度指標](https://chartschool.stockcharts.com/table-of-contents/market-indicators/introduction-to-market-indicators) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-fomc_windows"></a>

## FOMC 聲明、記者會和會議紀錄應該共用一個時間點嗎？

**定義與計算** · [回導讀](paths.md#path-macro)

按官方時間將政策聲明、記者會和後續會議紀錄分為不同事件。固定每段起訖，以同一市場的有效中間價算區段報酬。例行會議的紀錄通常在決策後三週公布。

> 假設聲明前價格 100，記者會前 103，會後 99。兩段報酬為 ＋3% 與約 −3.88%，合併為 −1%。只看最後一個數字會漏掉反向過程。

**核對方式**　以實際會議日曆和時間戳確認事件。若發布資料重疊，標成共同事件。連續報酬需複合計算。

**判讀限制**　將數週後才發布的紀錄文字加入決策當刻的特徵，或把同一分鐘的波動分別歸功於兩個消息。

延伸查閱　[聯準會決策與會議紀錄](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) · [聯準會的總體消息研究](https://www.federalreserve.gov/econres/feds/how-markets-process-macro-news-the-importance-of-investor-attention.htm) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-vintage_event_control"></a>

## 公告後漲了 2%，如何判斷是不是消息效果？

**待驗證假說** · [回導讀](paths.md#path-macro)

先指定事件前後窗口與正常報酬基準。找同星期、同時段且公告前波動接近的無事件窗口。用事件報酬減對照平均作異常報酬估計，另記同時發生的其他新聞。

> 六十分鐘內 BTC 漲 2%，配對時段平均漲 0.5%，估計差是 ＋1.5 個百分點。若同時另一個數據也意外公布，不能單獨歸因於 CPI。

**核對方式**　使用事件當時的發布版本與事前規則。抽換假日期檢查平常是否也常見這個幅度，重疊窗口按事件群處理。

**判讀限制**　看完結果才挑最有利的分鐘數，或用最終修訂值重建當時的市場反應。

延伸查閱　[消息的意外成分與反應](https://www.federalreserve.gov/econres/ifdp/the-reaction-of-exchange-rates-and-interest-rates-to-news-releases.htm) · [聯準會的總體消息研究](https://www.federalreserve.gov/econres/feds/how-markets-process-macro-news-the-importance-of-investor-attention.htm) · [ALFRED 歷次發布資料](https://fred.stlouisfed.org/docs/api/fred/alfred.html)
