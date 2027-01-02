# 回測與統計驗證

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [研究索引](index.json)

保留當時可取得的資訊，事先定義比較基準和試驗次數，讓結果能重算。

<a id="note-label_cutoff"></a>

## 決策早於切點就能拿去訓練嗎？

**定義與計算** · [回導讀](paths.md#path-basics)

每列記錄輸入可得時間、決策時間、答案完整可得時間。只用當時已知輸入，且答案在訓練截止前已確定的列。掛單等待時間不固定，不能只刪除最後一根。

> 09:00 產生訊號，09:15 成交，09:45 才平倉。09:30 訓練時應排除這列。若 09:48 才收到退出資料，09:46 仍不能使用。

**核對方式**　把資料截短至決策當下再重算，先前特徵和預測應保持不變。答案期限未到的樣本不可用零補齊。

**判讀限制**　預測時間雖早於切點，答案若晚於切點才完整，該折仍不能用這個答案。

延伸查閱　[時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html) · [成交模擬的兩種假設](https://note.com/btcml/n/n9f730e59848c)

<a id="note-walk_forward"></a>

## 如何分開訓練、選參與驗證？

**定義與計算** · [回導讀](paths.md#path-basics)

依時間向前移動。每輪只在訓練段估計縮放、缺值處理與模型，另用較晚的時段選參，鎖定後才評估再下一段。切點遇到未結束的標籤就剔除。

> 示意分割為 1 至 3 月訓練、4 月選參、5 月評估。若再依 5 月結果改動，5 月便屬已用資料，不能繼續當作獨立檢驗。

**核對方式**　同時列出各窗結果、樣本量和最差時段。時間有缺口時依實際時長比較。此處只示範切法，未開啟專案封存資料。

**判讀限制**　在後續窗口看過結果才回頭修改前一折，會污染前推比較。

延伸查閱　[時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-trial_budget"></a>

## 試了很多組參數，如何避免只留下巧合？

**定義與計算** · [回導讀](paths.md#path-basics)

先定義一批嘗試的範圍，保留失敗版本、參數和使用的日期。預先寫下比較門檻、主要指標與停止條件，同一段歷史的反覆嘗試須一併計入。

> 若採 Bonferroni 示意，整體顯著水準 0.05，10 個假設各用 0.005。單次 p 值 0.02 在這個例子不夠。此算例不替換專案既有門檻。

**核對方式**　不能事後換主要指標、挑最好的一年，或把相同策略改名後重新計次。報酬有時間相依性時，需說明抽樣方法。整段 p 值很小也要分段看。教材回測整段約 7.6×10⁻¹³，切五段後平均卻約 0.20，而且只看平均無法知道哪一段失效，要列出每段結果。p 值也不能換算成獲利機率。

**判讀限制**　未留存失敗組合時，無法由勝出版本反推出完整嘗試次數。

延伸查閱　[策略生成與篩選](../../docs/STRATEGY_GENERATION_V0_1.md) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

相關紀錄　[多模型挑選與隨機贏家](reviews.md#reviews-model_paired_controls) · [單一最佳參數守不住](reviews.md#reviews-rej_peak) · [單一幣種反覆調整](reviews.md#reviews-rej_one_coin)

<a id="note-matched_control"></a>

## 模型篩選是否真的多帶來收益？

**定義與計算** · [回導讀](paths.md#path-basics)

鎖定相同時段、商品池、可用資金、成交規則與成本，對照每次都提出委託與只選預測為正的機會。比較每次機會淨報酬、成交率、資金占用與最大回撤。

> 100 次訊號只選 20 次，其中 10 次成交共賺 50。按成交計為 5，按已選機會為 2.5，按所有訊號為 0.5。三者分母不同。

**核對方式**　對照組也要受相同部位上限約束。檢查下架標的、成本加壓及去除最大獲利來源後，結論是否仍成立。

**判讀限制**　比較組若能使用不同資金或資料時間，差額無法單獨歸給新增模型。

延伸查閱　[策略生成與篩選](../../docs/STRATEGY_GENERATION_V0_1.md) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

相關紀錄　[回撤比例的特殊性](reviews.md#reviews-retracement_placebo)

<a id="note-conditional_lift"></a>

## 增加一層確認後勝率變高，真的有增益嗎？

**待驗證假說** · [回導讀](paths.md#path-basics)

把原訊號分成有確認和無確認兩組。先在同市場狀態、流動性、方向與持有期內比較，另報整體覆蓋率和每個原始機會的淨收益。缺資料的樣本另列。

> 原有 100 個機會，加入放量條件後留下 20 個，平均淨利 0.3R，另 80 個平均 0.1R。若資金不衝突，全部共 14R，篩選後只剩 6R。每筆改善不代表每段時間賺更多。

**核對方式**　在後續時間段鎖定條件，逐一移除確認來源。比較相同風險、次數和曝險下的基準，記錄最差月份和未觸發比例。

**判讀限制**　篩選大幅減少機會時，單筆平均改善不保證整段淨利提高。

延伸查閱　[驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md) · [策略生成與篩選](../../docs/STRATEGY_GENERATION_V0_1.md) · [相對成交量](../entries/indicator/relative_volume.md)

<a id="note-ranking_cohort"></a>

## 什麼樣的兩筆研究結果可以排在一起？

**定義與計算** · [回導讀](paths.md#path-basics)

先固定資料源、可交易幣種集合、方向、週期、樣本外日期、成本與資金分配。按不同候選版本分列試驗次數和實際成交數。通過原資格且有可追溯同條件證據才進比較組。

> 一份日線報告測了 200 種參數，最後只有 18 筆交易。另一份小時線報告有 200 筆成交。兩個 200 的分母不同，日期和持倉時間也不同，不能合成同一排行榜。

**核對方式**　核對每筆淨利、虧損、打平、最大回撤與樣本外紀錄。缺資料留空，沒通過的保留原因，不以教材示意、近似策略或同名其他幣種補值。

**判讀限制**　期間、成本與市場範圍不同時，不能只取報酬欄直接排高低。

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

延伸查閱　[Coinbase 成交方向欄位](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproducttrades) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md) · [成交後價格變化的衡量](https://www.acadian-asset.com/investment-insights/equities/conflicts-of-interest-in-us-equity-order-routing)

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

相關紀錄　[時間序列模型未超過基準](reviews.md#reviews-historical_forecast_gate)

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

<a id="note-realize_bias"></a>

## 處分效果與實現比例

**定義與計算** · [回導讀](paths.md#path-behavior)

相同決策時點用已賣獲利部位除以所有獲利機會，虧損側同算。

> 教學算例｜獲利賣 4 留 6，虧損賣 1 留 9，實現比例各 40%、10%。

**核對方式**　按持有天數和幣種配對。

**判讀限制**　強平及預設到期退出不能當自主偏好。

延伸查閱　[Odean 處分效果研究](https://faculty.haas.berkeley.edu/odean/papers%20current%20versions/areinvestorsreluctant.pdf) · [CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals)

<a id="note-selective_search"></a>

## 是否只查支持持倉的資料

**待驗證假說** · [回導讀](paths.md#path-behavior)

事前列出正反條件，分側記錄實際查閱的來源占比。

> 教學算例｜正反各 4 項，分別查 4 和 1 項，覆蓋率為 100% 和 25%。

**核對方式**　記下被駁回證據及理由。

**判讀限制**　反方資料尚未公開時，缺席不能歸因於選擇性查閱。

延伸查閱　[CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-sunk_cost"></a>

## 投入工時與停止研究的決定

**待驗證假說** · [回導讀](paths.md#path-behavior)

隱去已耗工時，以相同標準重審未通過的策略。

> 教學算例｜兩版都未過成本關卡，保留耗時 80 小時版，放棄 2 小時版。

**核對方式**　只列未來可驗證價值及追加成本。

**判讀限制**　既有元件有不同可重用價值時須分開評估。

延伸查閱　[CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-herd_origin"></a>

## 社群共識有幾份獨立證據

**待驗證假說** · [回導讀](paths.md#path-behavior)

按首發者、引用鏈及時間還原消息的共同源頭。

> 教學算例｜10 則有 8 則轉自同圖，其餘 2 則各有來源，最多 3 份證據。

**核對方式**　核對原始圖表所用資料快照。

**判讀限制**　不同作者也可能引用同一上游資料。

延伸查閱　[投資人教育網與錯失恐懼](https://www.investor.gov/additional-resources/spotlight/formerdirectorlorischock-directors-take/say-no-go-fomo) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-attention_bias"></a>

## 上榜是否影響選幣

**待驗證假說** · [回導讀](paths.md#path-behavior)

記錄榜單何時可見，與相近漲幅、成交量及幣齡的榜外幣配對。

> 教學算例｜榜內 20 枚選 8，榜外 20 枚選 4，相差 20 個百分點。

**核對方式**　同時觀察榜單更新前的選擇。

**判讀限制**　入榜條件本身若是既定策略就混入策略效果。

延伸查閱　[BIS 加密市場衝擊與散戶](https://www.bis.org/publications/bulletin-69-crypto-shocks-and-retail-losses) · [選幣與隨機對照設計](../../config/coin_rotation_plan_v0_1.json)

<a id="note-hindsight_revision"></a>

## 事後改寫預測的時間線

**定義與計算** · [回導讀](paths.md#path-behavior)

封存原始說法、機率和期限，每次修改保留新版本。

> 教學算例｜9 時給 40%，11 時改 70%，12 時揭曉，早盤評分仍用 40%。

**核對方式**　依各版可讀時點分別結算。

**判讀限制**　缺原始時間戳無法驗證修改先後。

延伸查閱　[CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals) · [ALFRED 歷次發布資料](https://fred.stlouisfed.org/docs/api/fred/alfred.html)

<a id="note-outcome_blind"></a>

## 賺錢是否掩蓋違規

**待驗證假說** · [回導讀](paths.md#path-behavior)

遮住損益，先按決策時的資料完整性和規則一致性評分。

> 教學算例｜甲違規賺 3%，乙守規虧 1%，流程分和報酬分開記。

**核對方式**　揭露結果後重評並比較分差。

**判讀限制**　若交易描述已暗示結局，盲評會受污染。

延伸查閱　[CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals) · [Fernando 的交易日誌原表](https://prishanfernando.com/posts/ai-micro-trading-experiment/)

<a id="note-missed_winner"></a>

## 只記得錯過的大漲

**待驗證假說** · [回導讀](paths.md#path-behavior)

記下每筆主動略過的候選和原期限，再與事後回想清單比較。

> 教學算例｜略過 30 次有 6 次大漲，記得的 5 次全漲，原比率只有 20%。

**核對方式**　事前定義大漲幅度和持有時間。

**判讀限制**　沒有完整略過名單就找不到可靠分母。

延伸查閱　[CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-rule_exception"></a>

## 規則例外如何區分違規與改版

**定義與計算** · [回導讀](paths.md#path-behavior)

把當日有效規則、交易日誌和事後修訂分開，幣圈則核對當時允許跨幾次結算。

> 跨市場自述｜Fernando 日誌有 1,287.67 的跨日部位，作者說事後收緊規則。

**核對方式**　核實交易日、原表幣別與規則生效時間，與幣圈樣本分開。

**判讀限制**　不能把後來記載的 1,000 上限倒推為早期一定違規。

延伸查閱　[Fernando 的交易日誌原表](https://prishanfernando.com/posts/ai-micro-trading-experiment/) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-clock_excess"></a>

## 同時段相對 BTC 的差額

**定義與計算** · [回導讀](paths.md#path-attribution)

按模擬交易起訖秒數估算基準，兩邊淨報酬相減。

> 教學算例｜ETH 賺 3%，同段 BTC 賺 5%，相差 −2 個百分點。

**核對方式**　保留截點前最後有效報價及延遲。

**判讀限制**　整日收盤對照盤中交易會混入持倉外波動。

延伸查閱　[CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation) · [逐筆與基準比較案例](https://shipwithmuse.live/builds/trade-alpha-dashboard-from-confirmation-emails)

<a id="note-sell_counter"></a>

## 提早賣出避開多少損失

**定義與計算** · [回導讀](paths.md#path-attribution)

固定評價時點，比較賣出後的現金和繼續持有的期末清算值。

> 教學算例｜賣 2 ETH 淨得 6,000，持有到期值 5,700，差額 300。

**核對方式**　兩側都計出場費。

**判讀限制**　賣出資金再投入的損益應獨立處理。

延伸查閱　[CFA 交易執行與成本分解](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/trade-strategy-execution) · [CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation)

<a id="note-flow_twr"></a>

## 入金前後的時間加權報酬

**定義與計算** · [回導讀](paths.md#path-attribution)

每次外部資金流切一段，將各段總報酬因子相乘減一。

> 教學算例｜100 漲到 110，入金 90 後由 200 跌至 180，合計 −1%。

**核對方式**　合併帳戶先沖銷內部轉帳。

**判讀限制**　缺入金前淨值無法精確切段。

延伸查閱　[GIPS 績效衡量手冊](https://www.gipsstandards.org/wp-content/uploads/2021/04/gips-standards-handbook-firms.pdf) · [CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation)

<a id="note-dietz_weight"></a>

## 修正 Dietz 法如何估計期中本金

**定義與計算** · [回導讀](paths.md#path-attribution)

以扣除外部淨入金的增值除以期初本金加按剩餘時間加權的資金流。

> 教學算例｜期初 100，半途入金 40，期末 152，估算 12 ÷ 120＝10%。

**核對方式**　與逐次估值結果對照。

**判讀限制**　大額入金碰上劇烈波動會降低近似精度。

延伸查閱　[GIPS 績效衡量手冊](https://www.gipsstandards.org/wp-content/uploads/2021/04/gips-standards-handbook-firms.pdf) · [CFA Institute 績效歸因](https://www.cfainstitute.org/sites/default/files/-/media/documents/book/rf-lit-review/2019/rflr-performance-attribution.pdf#page=17)

<a id="note-capital_mix"></a>

## 逐筆平均與實際本金報酬

**定義與計算** · [回導讀](paths.md#path-attribution)

按同步持有部位的期初本金權重加總報酬。

> 教學算例｜九成賺 1%，一成虧 5%，等權 −2%，本金加權 0.4%。

**核對方式**　包含現金後權重總和應為一。

**判讀限制**　重複使用同筆資金不能當作多份期初本金。

延伸查閱　[CFA Institute 績效歸因](https://www.cfainstitute.org/sites/default/files/-/media/documents/book/rf-lit-review/2019/rflr-performance-attribution.pdf#page=17) · [GIPS 績效衡量手冊](https://www.gipsstandards.org/wp-content/uploads/2021/04/gips-standards-handbook-firms.pdf)

相關紀錄　[急跌反彈與資金擁擠](reviews.md#reviews-cluster_loss)

<a id="note-compound_active"></a>

## 多期相對財富

**定義與計算** · [回導讀](paths.md#path-attribution)

策略累積淨值倍數除以基準累積倍數再減一。

> 教學算例｜策略由 100 到 110，基準由 100 到 105，相對增加 4.76%。

**核對方式**　另列直接相減的 5 個百分點。

**判讀限制**　基準期末淨值為零時比值無定義。

延伸查閱　[CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation) · [GIPS 績效衡量手冊](https://www.gipsstandards.org/wp-content/uploads/2021/04/gips-standards-handbook-firms.pdf)

<a id="note-plan_size"></a>

## 臨時放大數量的影響

**定義與計算** · [回導讀](paths.md#path-attribution)

固定價格路徑，以實際量和計畫量之差乘單位損益。

> 教學算例｜原訂 2 枚，模擬買 5 枚，每枚虧 4，多虧 12。

**核對方式**　另估不同下單量的成交價格。

**判讀限制**　兩種數量穿越不同檔位時僅能作靜態分解。

延伸查閱　[CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation) · [成交模擬的兩種假設](https://note.com/btcml/n/n9f730e59848c)

<a id="note-factor_residual"></a>

## 扣掉 BTC 方向曝險後剩多少

**待驗證假說** · [回導讀](paths.md#path-attribution)

以前段估對 BTC 的斜率，以組合報酬減斜率乘當期 BTC 報酬。

> 教學算例｜斜率 1.4，BTC 漲 2%，組合漲 3.1%，扣截距前差 0.3 個百分點。

**核對方式**　在後續月份檢查斜率穩定性。

**判讀限制**　遺漏規模和動能時剩餘部分仍可能來自因子曝險。

延伸查閱　[耶魯大學收錄的加密資產共同因子研究](https://economics.yale.edu/research/common-risk-factors-cryptocurrency) · [CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation)

<a id="note-pnl_bridge"></a>

## 永續合約帳戶損益對帳

**定義與計算** · [回導讀](paths.md#path-attribution)

已實現損益加未實現變動及帶正負號的資金費，再扣交易費。

> 教學算例｜已實現 30，浮損增加 8，付資金費 3 及交易費 2，淨增 17。

**核對方式**　比對權益差扣外部入金後的結果。

**判讀限制**　平台已含費用時不能再扣一次。

延伸查閱　[Bybit 線性合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-USDT-Contract) · [資金費率資料規格](../../docs/SIMULATION_FUNDING_ADMISSION_V0_1.md)

<a id="note-exit_clock"></a>

## 主動出場相對固定持有期

**待驗證假說** · [回導讀](paths.md#path-attribution)

同批入場分別在模擬出場與預先指定的第 12 根收盤結算。

> 教學算例｜同筆 SOL 提早出場賺 8，固定到期賺 12，差額 −4。

**核對方式**　一併計算持有期間的資金費。

**判讀限制**　下架後仍假設能交易的固定終點無效。

延伸查閱　[驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md) · [CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation)

<a id="note-cash_effect"></a>

## 穩定幣留倉的配置貢獻

**定義與計算** · [回導讀](paths.md#path-attribution)

現金權重乘現金實際報酬與全投基準報酬之差。

> 教學算例｜四成留在報酬 0% 的 USDC，BTC 漲 5%，配置貢獻 −2 個百分點。

**核對方式**　以當期 USDC 兌美元重估。

**判讀限制**　穩定幣固定按一美元計會漏掉折價。

延伸查閱　[CFA Institute 績效歸因](https://www.cfainstitute.org/sites/default/files/-/media/documents/book/rf-lit-review/2019/rflr-performance-attribution.pdf#page=17) · [穩定幣與擠兌風險](https://www.bis.org/publications/working-paper-1164-public-information-and-stablecoin-runs)

<a id="note-numeraire"></a>

## 計價幣匯率連動

**定義與計算** · [回導讀](paths.md#path-attribution)

把代幣兌 USDT 與 USDT 兌美元的總報酬因子相乘減一。

> 教學算例｜幣價漲 10%，USDT 兌美元跌 2%，美元報酬 7.8%。

**核對方式**　對照同時刻直接美元交易對。

**判讀限制**　不同匯率截點會引入換匯時差。

延伸查閱　[CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation) · [穩定幣與擠兌風險](https://www.bis.org/publications/working-paper-1164-public-information-and-stablecoin-runs)

<a id="note-exposure_hour"></a>

## 單位曝險時間的損益

**定義與計算** · [回導讀](paths.md#path-attribution)

加總每段絕對名目本金乘小時，再用損益除以該總額。

> 教學算例｜1,000 持有 2 小時、500 持有 4 小時，賺 8，每單位每小時 0.2%。

**核對方式**　按多空分報並對照帳戶本金報酬。

**判讀限制**　忽略閒置時間不能直接當作全年收益。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation)

<a id="note-floating_book"></a>

## 平倉報表漏掉多少浮動損益

**定義與計算** · [回導讀](paths.md#path-attribution)

把期末浮動損益減期初浮動損益，加到已實現結果。

> 教學算例｜已平倉賺 40，浮動損益由 −5 到 −65，合計虧 20。

**核對方式**　核對所有未平倉識別碼和估值時點。

**判讀限制**　部位拆分後若成本遺失會破壞可比性。

延伸查閱　[Bybit 線性合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-USDT-Contract) · [GIPS 績效衡量手冊](https://www.gipsstandards.org/wp-content/uploads/2021/04/gips-standards-handbook-firms.pdf)

<a id="note-selection_cell"></a>

## 類別內的選幣貢獻

**定義與計算** · [回導讀](paths.md#path-attribution)

用基準類別權重乘該類組合與類別基準的報酬差。

> 教學算例｜基準公鏈占 30%，所選公鏈漲 6%，類別漲 2%，貢獻 1.2 個百分點。

**核對方式**　鎖定分類快照，再對回總超額。

**判讀限制**　同一枚幣完整計入多類會重複歸因。

延伸查閱　[CFA Institute 績效歸因](https://www.cfainstitute.org/sites/default/files/-/media/documents/book/rf-lit-review/2019/rflr-performance-attribution.pdf#page=17) · [CoinGecko 類別與幣種識別欄位](https://docs.coingecko.com/demo/reference/coins-markets)

<a id="note-interaction_cell"></a>

## 加碼與選幣的交互作用

**定義與計算** · [回導讀](paths.md#path-attribution)

類別權重差乘類別報酬差，和配置、選擇兩項分列。

> 教學算例｜實配 50%，基準 30%，多賺 4 個百分點，交互項 0.8 個百分點。

**核對方式**　核實採用的歸因模型有幾項。

**判讀限制**　選擇項已含交互效果時不可再加。

延伸查閱　[CFA Institute 績效歸因](https://www.cfainstitute.org/sites/default/files/-/media/documents/book/rf-lit-review/2019/rflr-performance-attribution.pdf#page=17) · [CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation)

<a id="note-cohort_cut"></a>

## 跨月部位的績效切分

**定義與計算** · [回導讀](paths.md#path-attribution)

日曆報酬按月末估值切段，入場批次另記完整生命週期。

> 教學算例｜月底前從 100 漲到 110，次月賣 99，兩月 +10%、−10%，整筆 −1%。

**核對方式**　用同一時區的月界線重建淨值。

**判讀限制**　只在平倉月認列會掩蓋前月波動。

延伸查閱　[GIPS 績效衡量手冊](https://www.gipsstandards.org/wp-content/uploads/2021/04/gips-standards-handbook-firms.pdf) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-veto_payoff"></a>

## 反方否決省下多少

**待驗證假說** · [回導讀](paths.md#path-falsification)

為被擋事件保留同條件模擬，用避開淨損減錯過淨利。

> 教學算例｜避開 8 和 4 的損失，放棄 15 的獲利，否決效果 −3。

**核對方式**　保存每次事前理由及到期價。

**判讀限制**　只留擋對的事件會抹去否決代價。

延伸查閱　[驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md) · [專案績效回饋門檻](../../docs/STRATEGY_FEEDBACK_V0_1.md)

<a id="note-veto_overlap"></a>

## 第二個理由額外攔下哪些交易

**定義與計算** · [回導讀](paths.md#path-falsification)

比較兩份否決清單的交集和各自獨有事件。

> 教學算例｜流動性擋 12 筆，波動擋 9 筆，重合 7 筆，後者多擋 2 筆。

**核對方式**　交換次序核對聯集為 14 筆。

**判讀限制**　同一訊號用不同時間戳會低估重合。

延伸查閱　[策略生成與篩選](../../docs/STRATEGY_GENERATION_V0_1.md) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-remove_component"></a>

## 移除一項特徵的代價

**待驗證假說** · [回導讀](paths.md#path-falsification)

固定切分和搜尋預算，刪掉鏈上欄位後重新估計。

> 教學算例｜完整版得分 0.62，刪除後 0.61，差 0.01。

**核對方式**　以同一種子改移除成交量作對照。

**判讀限制**　兩版調參次數不同會混入搜尋優勢。

延伸查閱　[scikit-learn 資料洩漏與前處理](https://scikit-learn.org/stable/common_pitfalls.html) · [專案滾動預測比較設計](../../config/forecast_history_trial_v0_1.json)

<a id="note-local_surface"></a>

## 最佳參數是否孤立

**待驗證假說** · [回導讀](paths.md#path-falsification)

比較扣費後中心值與兩側鄰近參數的平均績效。

> 教學算例｜19、20、21 根各報酬 1%、8%、−1%，中心高出鄰點平均 8 個百分點。

**核對方式**　固定鄰距換月重算。

**判讀限制**　週期跨過結算時點可能另有機制。

延伸查閱　[Bailey 等人的回測過度擬合研究](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) · [策略生成與篩選](../../docs/STRATEGY_GENERATION_V0_1.md)

相關紀錄　[單一最佳參數守不住](reviews.md#reviews-rej_peak) · [單一幣種反覆調整](reviews.md#reviews-rej_one_coin)

<a id="note-fee_ceiling"></a>

## 單邊成本損益兩平點

**定義與計算** · [回導讀](paths.md#path-falsification)

固定原成交，毛利減固定開銷後除以雙向成交金額。

> 教學算例｜毛利 60，固定支出 10，成交 100,000，可容納 5 個基點。

**核對方式**　按委託規模分別估算。

**判讀限制**　費用會改變成交決策時，固定成交假設失效。

延伸查閱　[CFA 交易執行與成本分解](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/trade-strategy-execution) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

相關紀錄　[跨平台費率差與交易成本](reviews.md#reviews-cost_reversal) · [冷清漲跌反轉每年都虧](reviews.md#reviews-rej_quiet)

<a id="note-lag_break"></a>

## 晚一根執行還剩多少優勢

**待驗證假說** · [回導讀](paths.md#path-falsification)

同批訊號改下一根可成交價，原定出場時點不變。

> 教學算例｜即時淨賺 24，延後只賺 6，保留 25%。

**核對方式**　另列超過出場期限的訊號。

**判讀限制**　同時平移進出兩端會測到不同市場區間。

延伸查閱　[跨週期資料的確認時點](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/) · [既有回放規則](../../src/crypto_autopilot/knowledge/rules.py)

<a id="note-quote_jitter"></a>

## 一個跳動單位會翻轉幾次判斷

**待驗證假說** · [回導讀](paths.md#path-falsification)

價格上下各移一格，計算至少翻轉一次的訊號比率。

> 教學算例｜80 次有 12 次翻轉，比率 15%。

**核對方式**　沿用當日商品格距。

**判讀限制**　擾動後高低價關係不合理的 K 線不能用。

延伸查閱　[Coinbase 商品交易單位](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-single-product) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-missing_bounds"></a>

## 缺失結果的最好與最壞界線

**定義與計算** · [回導讀](paths.md#path-falsification)

事件總數已知時，把未知結果分別全算失敗及成功。

> 教學算例｜100 筆有 55 勝、35 敗、10 筆不明，勝率 55% 至 65%。

**核對方式**　按斷線和下架拆出未知筆數。

**判讀限制**　整段漏收且訊號總數未知時無法界定。

延伸查閱　[驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-venue_replica"></a>

## 換場所能否重現方向

**待驗證假說** · [回導讀](paths.md#path-falsification)

各交易所用原生資料獨立重播，取共同可交易時段對照。

> 教學算例｜甲所七天賺 18，乙所同段虧 6，方向相反且差 24。

**核對方式**　核對交易量限制和費率。

**判讀限制**　把甲所行情拿來填乙所缺口會破壞獨立性。

延伸查閱　[跨市場費差檢驗設計](../../config/venue_funding_gap_plan_v0_1.json) · [既有回放規則](../../src/crypto_autopilot/knowledge/rules.py)

<a id="note-winner_removal"></a>

## 移除最大贏家後的淨利

**定義與計算** · [回導讀](paths.md#path-falsification)

依事件合併拆單，總淨利減最大單一事件貢獻。

> 教學算例｜總淨利 36，最大事件賺 52，餘下虧 16。

**核對方式**　逐月移除當月最大事件比較。

**判讀限制**　連動前期損益的部位需另重建權益路徑。

延伸查閱　[CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-leave_month"></a>

## 逐月剔除的穩定度

**待驗證假說** · [回導讀](paths.md#path-falsification)

等本金下依次移除一個月，列出剩餘平均損益範圍。

> 教學算例｜三個月淨損益 9、−2、1，剔除後平均介於 −0.5 和 5。

**核對方式**　檢查月份長度與事件密度。

**判讀限制**　刪除後重選參數會混入再最佳化效果。

延伸查閱　[驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md) · [CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation)

<a id="note-block_sample"></a>

## 保留連續波動的重抽樣

**定義與計算** · [回導讀](paths.md#path-falsification)

以連續時間區塊有放回取樣後串接，觀察績效統計分布。

> 教學算例｜30 天資料每塊 5 天，抽 6 塊得到一條 30 天路徑。

**核對方式**　比較不同塊長時的尾端分位數。

**判讀限制**　相關性跨多塊時仍會低估連虧。

延伸查閱　[區塊重抽樣](https://otexts.com/fpp3/bootstrap.html) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-family_error"></a>

## 一批假說的整體誤判率

**定義與計算** · [回導讀](paths.md#path-falsification)

Bonferroni 法將整批容許的第一類錯誤率除以完整檢定數。

> 教學算例｜整批 5%，20 個假說各以 0.25% 比較，單項 1% 未通過。

**核對方式**　計入試過但放棄發表的項目。

**判讀限制**　原始 p 值若忽略時序相依，修正次數也無法補救。

延伸查閱　[選擇偏誤與夏普比率修正](https://davidhbailey.com/dhbpapers/deflated-sharpe.pdf) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-selection_rank"></a>

## 訓練冠軍在樣本外落入後半的頻率

**定義與計算** · [回導讀](paths.md#path-falsification)

預定對稱切分，統計訓練冠軍在互補測試段低於中位排名的比例。

> 教學算例｜10 組切分有 6 次在後半，簡化估計 60%。

**核對方式**　固定並列規則且保留候選矩陣。

**判讀限制**　只留冠軍無法重建相對排名。

延伸查閱　[Bailey 等人的回測過度擬合研究](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) · [選擇偏誤與夏普比率修正](https://davidhbailey.com/dhbpapers/deflated-sharpe.pdf)

<a id="note-negative_input"></a>

## 無關輸入也能改善預測嗎

**待驗證假說** · [回導讀](paths.md#path-falsification)

以預先固定的隨機數列替換新增特徵，比較同預算改善幅度。

> 教學算例｜鏈上特徵改善 0.4 分，噪音改善 0.5 分，前者少 0.1 分。

**核對方式**　保留所有預定種子結果。

**判讀限制**　挑最弱的隨機對照會偏袒原特徵。

延伸查閱　[scikit-learn 資料洩漏與前處理](https://scikit-learn.org/stable/common_pitfalls.html) · [Bailey 等人的回測過度擬合研究](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf)

<a id="note-schedule_break"></a>

## 費率制度變動前後的相對差異

**待驗證假說** · [回導讀](paths.md#path-falsification)

以公開變更日為界，計算受影響與對照市場前後變動的差。

> 教學算例｜甲所淨利降 7，對照所降 2，相對變動 −5。

**核對方式**　檢查事件前兩所趨勢是否近似。

**判讀限制**　若同期僅甲所下架大幣就難以單獨歸因。

延伸查閱　[跨市場費差檢驗設計](../../config/venue_funding_gap_plan_v0_1.json) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-counter_cost"></a>

## 反向訊號能否檢驗方向

**待驗證假說** · [回導讀](paths.md#path-falsification)

同組可雙向研究合約模擬正反兩側，分列毛利與各自成本。

> 教學算例｜兩邊毛利 2 和 −2，各花 3，淨值為 −1 和 −5。

**核對方式**　獨立核對兩方資金費方向。

**判讀限制**　不能放空的現貨樣本不適用對稱對照。

延伸查閱　[資金費率資料規格](../../docs/SIMULATION_FUNDING_ADMISSION_V0_1.md) · [既有回放規則](../../src/crypto_autopilot/knowledge/rules.py)

<a id="note-pause_reply"></a>

## 暫停是否錯過復原

**待驗證假說** · [回導讀](paths.md#path-falsification)

固定暫停長度，保留原應發生的模擬交易，算跳過整段的效果。

> 教學算例｜暫停三筆避開 −5，錯過 +3 和 +6，相對持續模擬少 4。

**核對方式**　對照等長的固定日曆暫停。

**判讀限制**　看到反彈才選暫停終點會誇大效果。

延伸查閱　[專案績效回饋門檻](../../docs/STRATEGY_FEEDBACK_V0_1.md) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

相關紀錄　[2025-02-21　Bybit 冷錢包遭竊約 15 億美元](cases.md#cases-bybit_theft)

<a id="note-mechanism_chain"></a>

## 中間機制沒有出現時怎麼解讀

**待驗證假說** · [回導讀](paths.md#path-falsification)

事前分列流出、深度下降及隨後跌價三個階段，計算連續出現比率。

> 教學算例｜20 次流出有 8 次深度下降，其中 3 次再跌價，兩段皆中 15%。

**核對方式**　列出未降深度也跌價的次數。

**判讀限制**　先按跌幅挑事件會倒置條件。

延伸查閱　[委託流與價格衝擊研究](https://arxiv.org/abs/1011.6402) · [交易所錢包標籤與修訂](https://docs.glassnode.com/further-information/exchange-data-transparency-notice)

<a id="note-funding_position"></a>

## 分批減倉後的資金費

**定義與計算** · [回導讀](paths.md#path-derivatives)

每次結算用當下符合條件的名目部位乘該期費率，按收支加總。

> 教學算例｜多倉 10,000 付 0.02%，後剩 4,000 收 0.01%，淨付 1.6。

**核對方式**　確認減倉成交早於第二次結算。

**判讀限制**　期末部位乘全期費率會低估早期曝險。

延伸查閱　[派網資金費率與結算](https://www.pionex.com/blog/zh/funding-rate/) · [Bybit 線性合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-USDT-Contract)

<a id="note-roll_gap"></a>

## 換月造成的人工跳點

**定義與計算** · [回導讀](paths.md#path-derivatives)

分別記錄舊約平倉價與新約建倉價，價差作序列銜接調整。

> 教學算例｜舊約收 99，新約接 102，拼接跳 3，新約未變時持倉損益 0。

**核對方式**　逐合約對照調整後的損益。

**判讀限制**　跨合約價差不能直接列為已實現收益。

延伸查閱　[CME 期貨曲線](https://www.cmegroup.com/education/courses/introduction-to-base-metals/what-is-contango-and-backwardation) · [CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation)

<a id="note-track_record"></a>

## 交易自述能核對到哪一層

**定義與計算** · [回導讀](paths.md#path-professionals)

依資產、時刻、方向、數量和識別碼配對日誌與成交憑證。

> 教學算例｜自述 30 筆能配對 24 筆，覆蓋 80%。

**核對方式**　另核期初期末餘額和資金移動。

**判讀限制**　單筆截圖不足以證明已揭露所有虧損。

延伸查閱　[Fernando 的交易日誌原表](https://prishanfernando.com/posts/ai-micro-trading-experiment/) · [逐筆與基準比較案例](https://shipwithmuse.live/builds/trade-alpha-dashboard-from-confirmation-emails) · [美國 SEC 績效呈現與模擬揭露](https://www.sec.gov/resources-small-businesses/small-business-compliance-guides/investment-adviser-marketing)

<a id="note-performance_origin"></a>

## 實績、回測和模擬各有幾個月

**定義與計算** · [回導讀](paths.md#path-professionals)

逐月標記績效生成方式，重疊日期另存序列。

> 教學算例｜36 個月含 24 月回測、12 月模擬，實際管理月數可核對 0 月。

**核對方式**　查定版日和首次事前記錄時間。

**判讀限制**　拼接歷史與模擬會誇大持續運行時間。

延伸查閱　[NFA 模擬績效呈現指引](https://www.nfa.futures.org/rulebooksql/rules.aspx?RuleID=9025&Section=9) · [美國 SEC 績效呈現與模擬揭露](https://www.sec.gov/resources-small-businesses/small-business-compliance-guides/investment-adviser-marketing) · [專案獨立研究帳戶](../../docs/RESEARCH_TRADERS_V0_1.md)

<a id="note-backfill_manager"></a>

## 加入資料庫前補登的績效

**定義與計算** · [回導讀](paths.md#path-professionals)

依首次公開可取得績效日切開補登及持續揭露期。

> 教學算例｜36 個月中 15 月事後補登，當時能追蹤的只有 21 月。

**核對方式**　比較各資料庫初次收錄及修訂日。

**判讀限制**　最早有報酬的月份未必是首次公開月份。

延伸查閱　[CFA 避險基金報酬資料偏誤研究](https://rpc.cfainstitute.org/research/financial-analysts-journal/2009/measurement-biases-in-hedge-fund-performance-data-an-update) · [Glassnode 歷史時點版本](https://docs.glassnode.com/data/point-in-time-metrics)

<a id="note-closed_managers"></a>

## 退出榜單的帳戶是否被忽略

**定義與計算** · [回導讀](paths.md#path-professionals)

依期初名單追蹤至退出，分列清算、停報和存續。

> 教學算例｜原有 20 戶，退出 4 戶，期末 8 戶獲利，占存續者 50%，原母體至少 40% 已知獲利。

**核對方式**　查退出原因和最後淨值。

**判讀限制**　停報不能直接算成零報酬或全損。

延伸查閱　[CFA 避險基金報酬資料偏誤研究](https://rpc.cfainstitute.org/research/financial-analysts-journal/2009/measurement-biases-in-hedge-fund-performance-data-an-update) · [CFA 經理人選擇](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/investment-manager-selection)

<a id="note-composite_scope"></a>

## 只展示旗艦帳戶的偏差

**定義與計算** · [回導讀](paths.md#path-professionals)

固定同類帳戶範圍，按期初資本加權後對照展示案例。

> 教學算例｜旗艦 100 萬賺 12%，其餘 300 萬虧 4%，整組報酬 0%。

**核對方式**　記錄事前排除條件。

**判讀限制**　授權範圍不同的帳戶不能硬合成同一策略群。

延伸查閱　[GIPS 績效衡量手冊](https://www.gipsstandards.org/wp-content/uploads/2021/04/gips-standards-handbook-firms.pdf) · [美國 SEC 績效呈現與模擬揭露](https://www.sec.gov/resources-small-businesses/small-business-compliance-guides/investment-adviser-marketing)

<a id="note-fund_expense"></a>

## 信託每股對應幣量的變化

**定義與計算** · [回導讀](paths.md#path-professionals)

持幣數除流通股數，分開費用和申贖影響。

> 教學算例｜股數 10,000 不變，100 降為 99 BTC，每股由 0.01 到 0.0099 BTC，少 1%。

**核對方式**　按年報核實費用支付方式。

**判讀限制**　股數改變時不能只看總持幣下降。

延伸查閱　[比特幣信託年報與管理費用](https://www.sec.gov/Archives/edgar/data/1980994/000143774926006058/bit20251231_10k.htm) · [GIPS 績效衡量手冊](https://www.gipsstandards.org/wp-content/uploads/2021/04/gips-standards-handbook-firms.pdf)

<a id="note-high_water"></a>

## 高水位條款的績效費

**定義與計算** · [回導讀](paths.md#path-professionals)

假設只對高過上次計費高點的每份增值計費。

> 教學算例｜高點 120，從 90 回到 125，費率 20%，收 1。

**核對方式**　核實重設、計費日及申購調整。

**判讀限制**　契約有補提機制時簡化公式不適用。

延伸查閱　[Investor.gov 避險基金費用與贖回條款](https://www.investor.gov/introduction-investing/investing-basics/investment-products/private-investment-funds/hedge-funds) · [GIPS 績效衡量手冊](https://www.gipsstandards.org/wp-content/uploads/2021/04/gips-standards-handbook-firms.pdf)

<a id="note-fee_hurdle"></a>

## 軟門檻與硬門檻

**定義與計算** · [回導讀](paths.md#path-professionals)

比較超標後只對超過部分和對全部收益提費的差別。

> 教學算例｜本金 100 賺 12，門檻 5，費率 20%，硬門檻費 1.4、軟門檻費 2.4。

**核對方式**　查是否另有高水位。

**判讀限制**　期中資金流和追補條款可能改變費基。

延伸查閱　[Investor.gov 避險基金費用與贖回條款](https://www.investor.gov/introduction-investing/investing-basics/investment-products/private-investment-funds/hedge-funds) · [CFA 經理人選擇](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/investment-manager-selection)

<a id="note-valuation_smoothing"></a>

## 低頻估值是否讓績效過度平滑

**待驗證假說** · [回導讀](paths.md#path-professionals)

比較淨值和同期可執行估值更新次數，再看報酬自相關。

> 教學算例｜30 天中淨值有 12 天不變，占 40%，參考市場僅 1 天。

**核對方式**　核對估值政策與獨立管理人資料。

**判讀限制**　低頻資料展開成日資料會產生人工零變動。

延伸查閱　[CFA 經理人選擇](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/investment-manager-selection) · [預測殘差診斷](https://otexts.com/fpp3/diagnostics.html) · [GIPS 績效衡量手冊](https://www.gipsstandards.org/wp-content/uploads/2021/04/gips-standards-handbook-firms.pdf)

<a id="note-capacity_frontier"></a>

## 放大資本後的策略容量

**待驗證假說** · [回導讀](paths.md#path-professionals)

固定參與時段，按不同本金重新估算市場影響和淨利率。

> 教學算例｜本金 10 萬賺 1,000，放至 50 萬賺 2,000，淨利率由 1% 到 0.4%。

**核對方式**　依流動性分組比較邊際收益。

**判讀限制**　舊成交等比例放大會忽略自身衝擊。

延伸查閱　[CFA 交易執行與成本分解](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/trade-strategy-execution) · [委託流與價格衝擊研究](https://arxiv.org/abs/1011.6402)

<a id="note-style_drift"></a>

## 交易風格是否漂移

**待驗證假說** · [回導讀](paths.md#path-professionals)

預定持有時間與交易類型，追蹤每月成交金額分布。

> 教學算例｜自稱日內交易，跨日成交占比從 5% 升到 35%，增 30 個百分點。

**核對方式**　檢查授權範圍及策略版本。

**判讀限制**　切換交易日界線也會改變跨日比例。

延伸查閱　[CFA 經理人選擇](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/investment-manager-selection) · [專案行情與策略適配](../../docs/STRATEGY_FIT_V0_1.md)

<a id="note-active_risk"></a>

## 超額報酬與追蹤誤差

**定義與計算** · [回導讀](paths.md#path-professionals)

同頻超額平均除以樣本標準差得到資訊比率。

> 教學算例｜三期超額 0%、1%、2%，平均 1%，樣本標準差 1%，資訊比率 1。

**核對方式**　核對基準的幣種及曝險範圍。

**判讀限制**　追蹤誤差為零時不能給有限比率。

延伸查閱　[CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation) · [CFA 經理人選擇](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/investment-manager-selection)

<a id="note-champion_lock"></a>

## 事前選人與事後冠軍

**待驗證假說** · [回導讀](paths.md#path-professionals)

先在早期資料選定個人，再用後期相同成本比較該人、全體與投票組。

> 教學算例｜入選者賺 4%，投票組賺 5%，事後最佳賺 12%，事前比較差 −1 個百分點。

**核對方式**　保留落選者同期表現。

**判讀限制**　看完整段才選冠軍會混入選人運氣。

延伸查閱　[Bailey 等人的回測過度擬合研究](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) · [專案評分模型規格](../../docs/SCORE_MODELS_V0_1.md) · [專案獨立研究帳戶](../../docs/RESEARCH_TRADERS_V0_1.md)

<a id="note-vote_abstain"></a>

## 棄權與失聯如何改變多數決

**定義與計算** · [回導讀](paths.md#path-professionals)

預先指定有效方向票和全體席次兩種分母，分開缺席與棄權。

> 教學算例｜七人三贊成、一反對、二棄權、一失聯，有效票贊成 75%，占全體 42.86%。

**核對方式**　同列到齊率與最低參與人數。

**判讀限制**　把失聯自動補成反對會掩蓋資料問題。

延伸查閱　[多模型預測合併](https://otexts.com/fpp3/combinations.html) · [專案獨立研究帳戶](../../docs/RESEARCH_TRADERS_V0_1.md)

<a id="note-shared_origin"></a>

## 多名分析師共用訊號的重複票

**待驗證假說** · [回導讀](paths.md#path-professionals)

同一訊號和模型版本先併為一組，再對照一人一票。

> 教學算例｜三票同源看多，兩票各自看空，人頭 3 比 2，按來源 1 比 2。

**核對方式**　保存資料版本和引用鏈。

**判讀限制**　同一價格來源仍可能有不同判讀邏輯。

延伸查閱　[多模型預測合併](https://otexts.com/fpp3/combinations.html) · [專案評分模型規格](../../docs/SCORE_MODELS_V0_1.md)

<a id="note-desk_roles"></a>

## 多人分工比投票多抓到哪些錯誤

**待驗證假說** · [回導讀](paths.md#path-professionals)

固定測例，比對資料、反方及風險審查額外攔下的已知錯誤。

> 教學算例｜放入 12 處錯誤，投票組抓 7 處，分工組抓 10 處，多 3 處。

**核對方式**　並列誤攔正常資料次數與耗時。

**判讀限制**　其中一組預先看過答案會破壞公平性。

延伸查閱　[專案績效回饋門檻](../../docs/STRATEGY_FEEDBACK_V0_1.md) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md) · [Meta 財務助理的權限與限制](https://www.meta.com/en-gb/help/superintelligence/2184026205560808/)

<a id="note-desk_budget"></a>

## 獨立模擬帳戶績效能否相加

**定義與計算** · [回導讀](paths.md#path-professionals)

依事前資本權重合成帳戶損益，另記重疊部位。

> 教學算例｜七人各用 100，各賺 2，合計本金 700 賺 14，報酬 2%。

**核對方式**　檢查有無重用現金與可成交量。

**判讀限制**　各自能成交不保證合併後仍能照價成交。

延伸查閱　[專案獨立研究帳戶](../../docs/RESEARCH_TRADERS_V0_1.md) · [投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md)

<a id="note-alert_dedupe"></a>

## 同一成交收到多則通知

**定義與計算** · [回導讀](paths.md#path-professionals)

依帳戶、委託和成交識別碼合併回報，保留更正及分批成交。

> 教學算例｜2 筆成交各有電郵與推播，共 4 則通知，帳戶計 2 筆。

**核對方式**　以累計成交量對帳。

**判讀限制**　按同秒同價去重會誤刪真正不同的成交。

延伸查閱　[逐筆與基準比較案例](https://shipwithmuse.live/builds/trade-alpha-dashboard-from-confirmation-emails) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-money_weight"></a>

## 投資人的實際資金報酬為何和策略不同？

**定義與計算** · [回導讀](paths.md#path-account_audit)

對每期等距且沒有中途分配的現金流，找出令各筆投入的期末複利價值加總等於贖回額的內部報酬率。

> 教學算例｜期初投 100，一期後再投 100，兩期末收 231，100×1.1²＋100×1.1＝231，每期 10%。

**核對方式**　把解代回現金流等式。

**判讀限制**　不規則日期須按實際間距計算，現金流多次換號可能多解。

延伸查閱　[GIPS｜外部現金流與報酬串接](https://www.gipsstandards.org/wp-content/uploads/2021/03/gips-handbook-3rd-edition.pdf#page=333) · [CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation)

相關紀錄　[急跌反彈與資金擁擠](reviews.md#reviews-cluster_loss)

<a id="note-linked_effects"></a>

## 多日貢獻為何不能直接相加？

**定義與計算** · [回導讀](paths.md#path-account_audit)

採前期財富倍數調整每日貢獻，讓分項相加能回到整段累積報酬。

> 教學算例｜首日組合漲 20%，次日甲貢獻 5 個百分點，折回初始財富為 6 個百分點。

**核對方式**　所有日期與資產合計核對期末財富變化。

**判讀限制**　混用兩種跨期連結方法會留下無法解釋的差額。

延伸查閱　[GIPS｜外部現金流與報酬串接](https://www.gipsstandards.org/wp-content/uploads/2021/03/gips-handbook-3rd-edition.pdf#page=333) · [CFA Institute 績效歸因](https://www.cfainstitute.org/sites/default/files/-/media/documents/book/rf-lit-review/2019/rflr-performance-attribution.pdf#page=17)

<a id="note-decision_funnel"></a>

## 從研究訊號到可評價成交，損耗集中在哪一步？

**定義與計算** · [回導讀](paths.md#path-account_audit)

按唯一決策編號逐層計數，分開資格、送達、成交與可結算比例。

> 教學算例｜100 個候選有 60 個合格、48 個送達、36 個成交，送達後成交率 75%，全程 36%。

**核對方式**　每一層保留拒絕與重試代碼。

**判讀限制**　把同一委託的多次重試當成新候選。

延伸查閱　[成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-sleeve_fees"></a>

## 不同經理人各自收績效費，整體打平還會付費嗎？

**定義與計算** · [回導讀](paths.md#path-account_audit)

在相同費率下比較各帳獲利獨立計提和合併損益後計提，先排除其他費用。

> 教學算例｜甲賺 20、乙虧 20，假設只對各自正收益收取 15%，分開計費須付 3，若合併後計費則為 0。

**核對方式**　核對虧損能否互抵及費用結算日期。

**判讀限制**　若已經按合併權益計提，就不能再把分帳估算當成實收費用。

延伸查閱　[CFA Institute｜基金成本與淨績效](https://rpc.cfainstitute.org/blogs/enterprising-investor/2025/beyond-the-hype-do-hedge-funds-deliver-value) · [SEC｜基金費用、鎖定與風險](https://www.sec.gov/files/investor/alerts/ib_hedgefunds.pdf#page=1)

<a id="note-clock_placebo"></a>

## 整點效應能否冒充突破優勢？

**待驗證假說** · [回導讀](paths.md#path-sample_audit)

保留星期與小時分布，改用相同時刻未突破樣本作對照。

> 教學算例｜突破組均值 12 基點，同小時未突破組 11 基點，差只剩 1 基點。

**核對方式**　再匹配波動及成交量。

**判讀限制**　兩組跨過不同結算時點。

延伸查閱　[Arnott 等｜回測研究流程](https://people.duke.edu/~charvey/Research/Published_Papers/G138_A_backtesting_protocol.pdf#page=2) · [跨週期資料的確認時點](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/)

相關紀錄　[市場狀態切換與錯時對照](reviews.md#reviews-state_placebo)

<a id="note-event_cluster"></a>

## 同時觸發的幣種能當獨立試驗嗎？

**定義與計算** · [回導讀](paths.md#path-sample_audit)

以共同市場衝擊切成事件群，同列逐幣與每群等權結果。

> 教學算例｜一天 9 幣各賺 1，另一天 1 幣虧 3，逐幣平均 +0.6。兩天分別先取組內平均再等權，結果為 −1。

**核對方式**　列出群大小與群內方向。

**判讀限制**　事件群由事後盈虧正負來切分。

延伸查閱　[區塊重抽樣](https://otexts.com/fpp3/bootstrap.html) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-overlap_horizon"></a>

## 每小時做一天預測能拿到幾段不重疊結果？

**定義與計算** · [回導讀](paths.md#path-sample_audit)

把每個結果的起迄時間畫在同一時間軸，另取互不重疊的起點。

> 教學算例｜連續 48 個整點各預測 24 小時，從第 1 與第 25 個起點可取兩段相鄰窗口。假設後續資料足夠，最多保留 2 段不重疊結果。

**核對方式**　輪換起始小時並檢查最後標籤是否完整。

**判讀限制**　不重疊仍不保證市場狀態獨立。

延伸查閱　[預測原理與實務｜時間序列交叉驗證](https://otexts.com/fpp3/tscv.html) · [時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)

<a id="note-vote_disagreement"></a>

## 團隊錯過最佳機會，如何用逐筆記錄查證？

**待驗證假說** · [回導讀](paths.md#path-ensemble_audit)

將共同採納、只有單模型採納、只有團隊採納、兩者皆放棄分組，用相同成本模型重估差額。

> 教學算例｜假設四組可各自結算，共同採納淨賺 4，單模型獨有 +7、−6，團隊獨有 +2，皆放棄記 0。單模型合計 5、團隊合計 6。

**核對方式**　核對共同資金限制、覆蓋率與最大損失。

**判讀限制**　只展示錯過的 +7 會隱去避開的 −6。

延伸查閱　[scikit-learn｜投票與堆疊](https://scikit-learn.org/stable/modules/ensemble.html) · [CFA Institute 績效歸因](https://www.cfainstitute.org/sites/default/files/-/media/documents/book/rf-lit-review/2019/rflr-performance-attribution.pdf#page=17)

<a id="note-pair_order"></a>

## 整合階數（Order of integration）

**定義與計算** · [回導讀](paths.md#path-pair_stats)

檢查水準與一階差分是否有單根，明列截距、趨勢與落後期。

> 計算示例｜水準檢定p值0.42，一階差分0.01，在5%下結果與一階整合相容。

**核對方式**　改變合理落後期後比較判定。

**判讀限制**　水準未拒絕單根並不證明一定存在單根。

延伸查閱　[statsmodels｜擴充 Dickey–Fuller 檢定](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.adfuller.html) · [statsmodels｜共整合檢定](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html)

<a id="note-pair_log"></a>

## 對數價差（Log spread）

**定義與計算** · [回導讀](paths.md#path-pair_stats)

使用甲對數價格減截距及乙對數價格乘斜率。斜率對應比例變動的長期關係。

> 計算示例｜乙對數價增2%，斜率1.5，甲對數價增4%，殘差擴大1個百分點。

**核對方式**　核對報價幣、重定面額及對數底數。

**判讀限制**　對數模型的斜率不能直接當作持幣數量比。

延伸查閱　[Engle 與 Granger｜共整合與誤差修正](https://doi.org/10.2307/1913236) · [statsmodels｜共整合檢定](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html)

<a id="note-pair_eg"></a>

## 兩階段共整合檢定（Engle–Granger）

**定義與計算** · [回導讀](paths.md#path-pair_stats)

先估價格長期關係，再用共整合專用臨界值檢定估計殘差的單根。

> 計算示例｜統計量−3.2，假設專用臨界值−3.4，未落入左側拒絕區。

**核對方式**　保存樣本長度、變數數目和趨勢設定。

**判讀限制**　直接套一般單序列ADF臨界值會錯估顯著性。

延伸查閱　[Engle 與 Granger｜共整合與誤差修正](https://doi.org/10.2307/1913236) · [statsmodels｜共整合檢定](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html)

<a id="note-pair_rank"></a>

## 共整合秩（Johansen rank）

**定義與計算** · [回導讀](paths.md#path-pair_stats)

依序檢定秩至多為r的虛無假設，首個未拒絕的秩作為估計。

> 計算示例｜三序列在秩0時拒絕、秩1時未拒絕，估計有1個共整合關係及2個共同趨勢。

**核對方式**　比對跡統計與最大特徵值結果。

**判讀限制**　落後期不足造成的殘差自相關會影響秩判定。

延伸查閱　[statsmodels｜Johansen 秩檢定](https://www.statsmodels.org/stable/generated/statsmodels.tsa.vector_ar.vecm.coint_johansen.html) · [statsmodels｜向量誤差修正模型](https://www.statsmodels.org/stable/generated/statsmodels.tsa.vector_ar.vecm.VECM.html)

<a id="note-pair_half"></a>

## 價差半衰期（Half-life）

**定義與計算** · [回導讀](paths.md#path-pair_stats)

偏離均值的價差符合一階自迴歸且0＜φ＜1時，以ln(0.5)÷ln(φ)求期數。

> 計算示例｜每小時係數0.8，半衰期約3.11小時。

**核對方式**　使用係數區間兩端換算時間範圍。

**判讀限制**　係數達1時沒有有限的幾何回歸半衰期。

延伸查閱　[Engle 與 Granger｜共整合與誤差修正](https://doi.org/10.2307/1913236) · [statsmodels｜擴充 Dickey–Fuller 檢定](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.adfuller.html)

<a id="note-pair_osc"></a>

## 振盪式均值回歸（Oscillatory reversion）

**定義與計算** · [回導讀](paths.md#path-pair_stats)

負的一階係數會使預測偏離交替變號，需分開絕對幅度與首次穿越。

> 計算示例｜初始偏離8，係數−0.5，期望路徑為−4、2、−1。

**核對方式**　比較穿越次數和絕對偏離衰減率。

**判讀限制**　頻繁穿越可能反映報價彈跳，不能推論可實現獲利。

延伸查閱　[statsmodels｜擴充 Dickey–Fuller 檢定](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.adfuller.html) · [SEC｜成交品質的比較基準](https://www.sec.gov/rules-regulations/staff-guidance/trading-markets-frequently-asked-questions/frequently-asked-questions-rule-605-regulation-nms)

<a id="note-pair_ecm"></a>

## 誤差修正速度（ECM speed）

**定義與計算** · [回導讀](paths.md#path-pair_stats)

將價差變化對上期偏離迴歸，無其他落後項時，水準係數等於1加修正係數。

> 計算示例｜修正係數−0.2，上期偏離5，預期變化−1，剩餘偏離4。

**核對方式**　區分差分式的係數與水準式的係數。

**判讀限制**　有額外動態項時不能只靠單一係數描述完整路徑。

延伸查閱　[Engle 與 Granger｜共整合與誤差修正](https://doi.org/10.2307/1913236) · [statsmodels｜向量誤差修正模型](https://www.statsmodels.org/stable/generated/statsmodels.tsa.vector_ar.vecm.VECM.html)

<a id="note-pair_asym"></a>

## 回歸方向敏感度（Normalization）

**待驗證假說** · [回導讀](paths.md#path-pair_stats)

交換因變數重估，將兩種斜率轉到同一方向比較。

> 計算示例｜甲對乙斜率2，乙對甲0.4，反向換算為2.5，相差0.5。

**核對方式**　預先指定正規化方向並同列兩套殘差。

**判讀限制**　事後選較顯著方向會增加選擇偏誤。

延伸查閱　[statsmodels｜共整合檢定](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html) · [Bailey 等人的回測過度擬合研究](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf)

<a id="note-pair_beta"></a>

## 避險比漂移（Hedge ratio drift）

**定義與計算** · [回導讀](paths.md#path-pair_stats)

在同一新觀測上並列凍結參數與滾動參數的殘差，分解重估造成的位移。

> 計算示例｜截距不動，乙價格50，斜率從1.1升到1.2，甲減乙加權值的殘差下降5。

**核對方式**　保存當時的係數版本與估計終點。

**判讀限制**　把重估後的跳變算為市場收斂會高估回歸。

延伸查閱　[Engle 與 Granger｜共整合與誤差修正](https://doi.org/10.2307/1913236) · [預測原理與實務｜時間序列交叉驗證](https://otexts.com/fpp3/tscv.html)

<a id="note-pair_z"></a>

## 價差的外樣本標準化（Spread z-score）

**定義與計算** · [回導讀](paths.md#path-pair_stats)

以觀測前凍結的殘差均值與標準差將新殘差標準化。

> 計算示例｜歷史均值2、標準差1.5，當期殘差5，標準分數2。

**核對方式**　比較一般尺度與抗離群尺度的差異。

**判讀限制**　樣本標準差近零時，微小誤差可放大為極端分數。

延伸查閱　[scikit-learn 資料洩漏與前處理](https://scikit-learn.org/stable/common_pitfalls.html) · [statsmodels｜共整合檢定](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html)

<a id="note-pair_universe"></a>

## 配對搜尋的檢定家族（Pair multiplicity）

**定義與計算** · [回導讀](paths.md#path-pair_stats)

無方向配對使用n乘(n−1)再除以2，另記每對實際嘗試的模型版本。

> 計算示例｜20個商品產生190對，若每對嘗試兩種方向，共380次檢定。

**核對方式**　保存未入選配對和無法估計的原因。

**判讀限制**　共享商品使配對彼此相關，檢定數不等於獨立試驗數。

延伸查閱　[statsmodels｜多重檢定校正](https://www.statsmodels.org/stable/generated/statsmodels.stats.multitest.multipletests.html) · [Bailey 等人的回測過度擬合研究](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf)

<a id="note-pair_carry"></a>

## 雙腿持有成本（Pair carry）

**定義與計算** · [回導讀](paths.md#path-pair_stats)

將兩腿費用及借貸或資金收支換成同一現金單位，對照價差收斂的毛額。

> 計算示例｜毛額18，兩腿交易成本各4，借貸7，收到資金費2，淨額5。

**核對方式**　逐腿對照持有時間及費用正負號。

**判讀限制**　一腿借貸不可得時，完整配對是假設情境。

延伸查閱　[BIS 加密資產期現價差](https://www.bis.org/publications/working-paper-1087-crypto-carry) · [Bybit｜資金費用結算](https://www.bybit.com/en/help-center/article/Funding-fee-calculation)

<a id="note-stat_psr"></a>

## 機率夏普比率（PSR）

**定義與計算** · [回導讀](paths.md#path-stat_power)

以樣本夏普減同頻率基準，再除以考慮偏度與峰度的估計標準誤，取標準常態累積機率。

> 計算示例｜基準0.1、估值0.3、標準誤0.1，標準化差2，PSR約97.72%。

**核對方式**　確認峰度採一般峰度或已扣3的超額峰度。

**判讀限制**　短樣本下高階動差不穩定，數值不是未來賺錢的機率。

延伸查閱　[選擇偏誤與夏普比率修正](https://davidhbailey.com/dhbpapers/deflated-sharpe.pdf) · [Lo｜夏普比率的統計性質](https://doi.org/10.2469/faj.v58.n4.2453)

<a id="note-stat_dsr"></a>

## 修正夏普比率（Deflated Sharpe Ratio）

**定義與計算** · [回導讀](paths.md#path-stat_power)

以虛無情境下搜尋所得最大夏普的期望取代固定基準，使用試驗分散程度及有效試驗數估計。

> 計算示例｜假設搜尋基準由0升為0.2，估值0.3、標準誤0.1，標準化差由3降至1，修正機率約84.13%。

**核對方式**　保存所有候選及相關性估計，另列基準敏感度。

**判讀限制**　遺漏失敗試驗會低估搜尋造成的膨脹。

延伸查閱　[選擇偏誤與夏普比率修正](https://davidhbailey.com/dhbpapers/deflated-sharpe.pdf) · [Bailey 等人的回測過度擬合研究](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf)

<a id="note-stat_auto"></a>

## 夏普跨期換算（Serial correlation）

**定義與計算** · [回導讀](paths.md#path-stat_power)

對平穩等長報酬，兩期和的變異為單期變異乘2(1＋一階自相關)，均值乘2。

> 計算示例｜單期夏普1，自相關0.25，兩期夏普約1.265，低於獨立假設的1.414。

**核對方式**　長週期須納入各階自共變異及相應權重。

**判讀限制**　報酬分布跨期改變時，平穩換算失去基礎。

延伸查閱　[Lo｜夏普比率的統計性質](https://doi.org/10.2469/faj.v58.n4.2453) · [statsmodels｜異質變異與自相關穩健估計](https://www.statsmodels.org/stable/generated/statsmodels.stats.sandwich_covariance.cov_hac.html)

<a id="note-stat_power_n"></a>

## 最小樣本需求（Power analysis）

**定義與計算** · [回導讀](paths.md#path-stat_power)

已知變異、獨立常態樣本的雙側均值檢定，以臨界值與目標檢定力分位數之和除以標準化效果，再平方上取整作近似。

> 計算示例｜取1.96與0.84，效果0.2，近似需要196筆獨立觀測。

**核對方式**　未知變異時用非中心t分布重新求解。

**判讀限制**　重疊報酬的原始筆數不能當作獨立樣本量。

延伸查閱　[statsmodels｜檢定力與樣本量](https://www.statsmodels.org/stable/generated/statsmodels.stats.power.TTestPower.solve_power.html) · [區塊重抽樣](https://otexts.com/fpp3/bootstrap.html)

<a id="note-stat_mde"></a>

## 最小可偵測效果（MDE）

**定義與計算** · [回導讀](paths.md#path-stat_power)

在固定顯著水準與檢定力下，以分位數之和乘標準差再除以樣本量平方根估算可辨幅度。

> 計算示例｜分位數和2.8、標準差5%、樣本400，最小可偵測效果約0.7個百分點。

**核對方式**　將可偵測幅度與研究上有意義的最小差異比較。

**判讀限制**　未達顯著不能排除更小的真實效果。

延伸查閱　[statsmodels｜檢定力與樣本量](https://www.statsmodels.org/stable/generated/statsmodels.stats.power.TTestPower.solve_power.html) · [Arnott 等｜回測研究流程](https://people.duke.edu/~charvey/Research/Published_Papers/G138_A_backtesting_protocol.pdf#page=2)

<a id="note-stat_wilson"></a>

## 命中率的威爾遜區間（Wilson interval）

**定義與計算** · [回導讀](paths.md#path-stat_power)

反解二項比例的分數檢定，用修正中心與半寬避免極端命中率出現零寬區間。

> 計算示例｜10次全中，取1.96，95%下界為10÷(10＋1.96²)，約72.25%。

**核對方式**　同列成功數、總數及單雙側設定。

**判讀限制**　大量同源訊號違反獨立二項試驗假設。

延伸查閱　[statsmodels｜比例信賴區間](https://www.statsmodels.org/stable/generated/statsmodels.stats.proportion.proportion_confint.html) · [scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html)

<a id="note-stat_zero"></a>

## 零次失敗的風險上界（Rule of three）

**定義與計算** · [回導讀](paths.md#path-stat_power)

在獨立且同失敗率的假設下，零失敗的單側95%精確上界為1−(0.05)^(1/n)。

> 計算示例｜100次無失敗，上界約2.95%，簡化估計3÷100為3%。

**核對方式**　按相同暴露長度重新定義一次試驗。

**判讀限制**　未回報的失敗若被剔除，零事件上界不可信。

延伸查閱　[statsmodels｜比例信賴區間](https://www.statsmodels.org/stable/generated/statsmodels.stats.proportion.proportion_confint.html) · [Arnott 等｜回測研究流程](https://people.duke.edu/~charvey/Research/Published_Papers/G138_A_backtesting_protocol.pdf#page=2)

<a id="note-stat_hac"></a>

## 自相關穩健標準誤（Newey–West）

**定義與計算** · [回導讀](paths.md#path-stat_power)

以Bartlett權重合併各階樣本自共變異，長期變異除以樣本量後開根號估計均值標準誤。

> 計算示例｜零階4、一階2，截到一階且權重0.5，長期變異6，150筆的標準誤0.2。

**核對方式**　列出頻率、截斷階數及是否做小樣本修正。

**判讀限制**　不規則時間間隔會改變相同落後階的實際意義。

延伸查閱　[statsmodels｜異質變異與自相關穩健估計](https://www.statsmodels.org/stable/generated/statsmodels.stats.sandwich_covariance.cov_hac.html) · [Lo｜夏普比率的統計性質](https://doi.org/10.2469/faj.v58.n4.2453)

<a id="note-stat_bh"></a>

## 錯誤發現率控制（Benjamini–Hochberg）

**定義與計算** · [回導讀](paths.md#path-stat_power)

將p值升序排列，找最大符合p值不大於排名乘目標率除以總數的位置，拒絕至該排名。

> 計算示例｜四值0.01、0.02、0.06、0.2，目標5%，第2位界線0.025，前2項通過。

**核對方式**　列出完整檢定家族及依賴假設。

**判讀限制**　任意相依時原始BH控制條件未必成立。

延伸查閱　[statsmodels｜多重檢定校正](https://www.statsmodels.org/stable/generated/statsmodels.stats.multitest.multipletests.html) · [Bailey 等人的回測過度擬合研究](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf)

<a id="note-stat_equiv"></a>

## 等效性檢定（TOST）

**定義與計算** · [回導讀](paths.md#path-stat_power)

事前指定可忽略差異的上下界，兩個單側檢定都拒絕才支持等效。

> 計算示例｜各側顯著水準5%，90%信賴區間為−0.2至0.3，完全位於預設±0.5內。

**核對方式**　確認區間與兩側檢定使用相同估計模型。

**判讀限制**　事後放寬等效界線會使結論失去預設意義。

延伸查閱　[statsmodels｜兩個單側等效性檢定](https://www.statsmodels.org/stable/generated/statsmodels.stats.weightstats.ttost_ind.html) · [statsmodels｜檢定力與樣本量](https://www.statsmodels.org/stable/generated/statsmodels.stats.power.TTestPower.solve_power.html)

<a id="note-etf_basket"></a>

## 實物申購能換算成多少 BTC 交付量？

**定義與計算** · [回導讀](paths.md#path-fund_flows)

按當日公布的籃子數乘每籃 BTC，將現金差額與純現金申購分列。

> 計算示例｜每籃含 12.4 BTC，實物交付 8 籃即 99.2 BTC。另 2 籃現金申購不併入此數。

**核對方式**　確認產品、司法管轄區、機制生效日及每日籃子內容。

**判讀限制**　授權參與人可能早有庫存，交付量無法換算成當刻現貨買量。

延伸查閱　[美國 SEC｜加密資產 ETP 實物申贖](https://www.sec.gov/newsroom/press-releases/2025-101-sec-permits-kind-creations-redemptions-crypto-etps) · [iShares｜IBIT 股份與籃子資料](https://www.ishares.com/us/products/333011/ishares-bitcoin-trust-etf)

<a id="note-heat_real"></a>

## 亮區被碰到，真的有清算發生嗎？

**定義與計算** · [回導讀](paths.md#path-heatmap)

鎖定平台、合約、價帶與時間窗，逐筆配對清算回報。另列觸及但回報缺漏的區間。

> 計算示例｜觸及 12 區，8 區有回報、2 區確認無事件、2 區資料中斷。可觀測的確認率 80%。

**核對方式**　重查來源是否只取時間窗內最後一筆，同一價帶重疊觸及只算一次。

**判讀限制**　回報被抽樣時，沒有回報的區間應保留未知。

延伸查閱　[CoinGlass｜清算熱力圖的估計方式](https://www.coinglass.com/legend/indicators/liquidation-heatmap) · [清算方向與資料覆蓋](../../docs/LIQUIDATION_QUALITY_CONTEXT_V0_1.md) · [Hyblock｜清算熱力圖方法](https://academy.hyblockcapital.com/tools/liquidation-levels-1)

相關紀錄　[2020-03-12　全球流動性緊縮與 BTC 急跌](cases.md#cases-black_thursday) · [2024-08-05　日圓套利交易平倉與跨市場急跌](cases.md#cases-yen_unwind) · [2025-10-10　史上最大清算與平台內脫鉤](cases.md#cases-october_cascade) · [2026-02-05　跌到 6 萬美元附近，原因沒有定論](cases.md#cases-february_flush) · [估計熱區與實際事件](relations.md#relations-heat_test)

<a id="note-heat_baseline"></a>

## 熱區比一樣遠的普通價帶更常被碰到嗎？

**待驗證假說** · [回導讀](paths.md#path-heatmap)

事前配對距離、方向、波動及帶寬相同的普通價帶，按相同觀察時間比較首次觸及率。

> 計算示例｜各 40 組中，亮帶碰到 18 組、對照碰到 16 組，差 5 個百分點。

**核對方式**　保留未命中與失效快照，以不重疊日期做成對檢驗。

**判讀限制**　若圖商事後重繪舊圖，歷史命中率會摻入未來資訊。

延伸查閱　[Hyblock｜清算熱力圖方法](https://academy.hyblockcapital.com/tools/liquidation-levels-1) · [CoinGlass｜清算熱力圖的估計方式](https://www.coinglass.com/legend/indicators/liquidation-heatmap) · [時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)

相關紀錄　[回撤比例的特殊性](reviews.md#reviews-retracement_placebo)

<a id="note-dealer_refresh"></a>

## 報價定期重掛會讓撤單統計失真嗎？

**待驗證假說** · [回導讀](paths.md#path-dealer_quotes)

按預先設定的時間容差，配對同側近價近量的新舊委託，另列無法配對的部分。

> 計算示例｜100 次取消中 72 次很快出現近似替代單，未配對比例 28%。

**核對方式**　改用較短容差並平移時間當對照，估計純巧合配對率。

**判讀限制**　沒有參與者代碼就不能把替代單歸給同一做市商。

延伸查閱　[Hummingbot｜報價刷新容許差](https://hummingbot.org/strategies/v1-strategies/strategy-configs/order-refresh-tolerance/) · [美國商品交易法第4c條｜擾亂市場行為](https://www.law.cornell.edu/uscode/text/7/6c)

相關紀錄　[撤單異常與例行刷新](relations.md#relations-cancel_screen)

<a id="note-meme_attention"></a>

## 搜尋暴增有多少轉成新的持幣者？

**待驗證假說** · [回導讀](paths.md#path-meme_launch)

同批查詢固定地區、期間與比較詞，用相對熱度及首次非空投買家數各自計算成長倍數。

> 計算示例｜熱度指數由 20 到 80 變 4 倍，首次買家由 100 到 130 只變 1.3 倍。

**核對方式**　排除同名詞、機器人與重複錢包，並對照無熱搜的相似代幣。

**判讀限制**　不同查詢各自正規化，兩張圖上的 80 不保證相同搜尋量。

延伸查閱　[Google 新聞實驗室｜相對搜尋熱度](https://newsinitiative.withgoogle.com/resources/trainings/data-journalism/google-trends-understanding-the-data/) · [Chainalysis｜新代幣流動性及可疑交易研究](https://www.chainalysis.com/blog/crypto-market-manipulation-wash-trading-pump-and-dump-2025/)

<a id="note-global_credit"></a>

## 海外美元信用增加，會不會只是匯率換算？

**定義與計算** · [回導讀](paths.md#path-world_liquidity)

固定借款人地區與計價幣別。混合幣別時先用同一匯率重估，再另外處理統計斷點。

> 計算示例｜歐元信用維持 100 億歐元，每歐元從 1.05 變 1.10 美元，換算後增 5 億美元，固定匯率增量為零。

**核對方式**　對照 BIS 經調整變動，分開非銀行借款人的銀行貸款與債券。

**判讀限制**　純美元計價的信用不用再做一次歐元調整，季度統計也不能當即時資金流。

延伸查閱　[BIS｜全球流動性統計範圍](https://data.bis.org/help/glossary?item=Global+liquidity) · [聯準會｜美元指數權重與修訂](https://www.federalreserve.gov/econres/notes/ifdp-notes/Revisions_to_the_Federal_Reserve_Dollar_Indexes_Jan_2019.pdf)

<a id="note-por_window"></a>

## 查核日的餘額高點能撐幾天？

**待驗證假說** · [回導讀](paths.md#path-venue_solvency)

比較同一地址集在查核日前後的每日餘額，以查核日減兩側平常水準來標記短暫增加。

> 計算示例｜查核前後兩週的日餘額中位數各為 80、84，查核日 110，高於兩者平均 28。

**核對方式**　比對錢包輪替、冷熱錢包移動及同期間的負債變化。

**判讀限制**　暫時高點可能來自正常大額入金，單靠走勢不能證明借幣裝飾帳面。

延伸查閱　[Glassnode｜交易所公開儲備範圍](https://research.glassnode.com/proof-of-reserves/) · [PCAOB｜儲備證明的限制](https://pcaobus.org/resources/information-for-investors/investor-advisories/investor-advisory-exercise-caution-with-third-party-verification-proof-of-reserve-reports)

相關紀錄　[2025-02-21　Bybit 冷錢包遭竊約 15 億美元](cases.md#cases-bybit_theft)

<a id="note-custody_split"></a>

## 不同品牌共用保管錢包時怎麼避免重算？

**定義與計算** · [回導讀](paths.md#path-venue_solvency)

先按鏈、地址和資產去重，再查客戶分戶簿能否將代管資產分配給不同法人。

> 計算示例｜甲列 70 枚、乙列 60 枚，其中同一地址的 40 枚重複列入，唯一可見餘額為 90 枚。

**核對方式**　核對第三方保管人、法定實體及客戶帳簿對帳日期。

**判讀限制**　地址聯集只能說明已見資產的去重總額，不能據此分配個別客戶受償權。

延伸查閱　[ESMA｜加密資產保管及客戶紀錄](https://www.esma.europa.eu/publications-and-data/interactive-single-rulebook/mica/article-75-providing-custody-and) · [Glassnode｜交易所公開儲備範圍](https://research.glassnode.com/proof-of-reserves/)

<a id="note-auction_revision"></a>

## 試撮價穩定代表可成交量也穩定嗎？

**待驗證假說** · [回導讀](paths.md#path-listing)

在相同倒數秒數擷取試撮價與可配對量，計算最後一次相對首次的留存比例。

> 計算示例｜兩次試撮都報 10，可成交數從 900 變 360，留存 40%，實際撮合量仍待確認。

**核對方式**　記錄更新頻率及暫停訊息，將舊報價與真實不變區別。

**判讀限制**　更新間隔內的取消和補單不可由兩張快照完整還原。

延伸查閱　[Coinbase｜開盤集合競價](https://help.coinbase.com/en/exchange/trading-and-funding/what-is-auction-mode-) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)

相關紀錄　[試撮修訂與開盤偏離](relations.md#relations-opening)

<a id="note-abuse_close"></a>

## 收盤附近的異常移動只在單一市場出現嗎？

**待驗證假說** · [回導讀](paths.md#path-abuse_review)

固定基準定價窗和其他市場的同步報酬，計算本地相對移動，再與一般時段的分布比較。

> 計算示例｜本地漲 80 基點，同資產對照中位數漲 65 基點，剩餘偏離 15 基點。

**核對方式**　查結算基準採樣規則、指數成分及是否公布新消息。

**判讀限制**　薄量、正常再平衡和時間差都能造成偏離，不能直接指認操作收盤價。

延伸查閱　[FINRA｜市場操縱監測實例](https://www.finra.org/sites/default/files/2025-01/2025-annual-regulatory-oversight-report.pdf) · [CME｜比特幣期貨結算基準](https://www.cmegroup.com/education/courses/event-contracts-underlying-markets/what-are-bitcoin-futures)

<a id="note-abuse_cancel"></a>

## 大量撤單究竟是異常掛單還是行情重建？

**定義與計算** · [回導讀](paths.md#path-abuse_review)

將連線重設、序號缺口及平台批次取消相鄰的區段另分組，僅用連續資料推估委託壽命。

> 計算示例｜看到 250 筆消失，重播快照解釋 180 筆，平台統一取消 40 筆，兩組互斥，餘 30 筆待查。

**核對方式**　比對逐筆事件和狀態通知，再找是否有明確的取消識別碼。

**判讀限制**　只看深度總量減少，無法區別已成交和主動撤單。

延伸查閱　[Coinbase 商品交易單位](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-single-product) · [FINRA｜市場操縱監測實例](https://www.finra.org/sites/default/files/2025-01/2025-annual-regulatory-oversight-report.pdf) · [美國商品交易法第4c條｜擾亂市場行為](https://www.law.cornell.edu/uscode/text/7/6c)

相關紀錄　[撤單異常與例行刷新](relations.md#relations-cancel_screen)

<a id="note-abuse_dex"></a>

## 鏈上買回原幣的循環都屬洗量嗎？

**定義與計算** · [回導讀](paths.md#path-abuse_review)

先依交易雜湊重建完整路由，將路由中繼、增減流動性及多跳交換與獨立來回交易分開。

> 計算示例｜觀察 42 段代幣移動，其中 24 段組成 6 條多跳路由，另 8 段屬池子操作，剩 10 段待配對。

**核對方式**　以最終受益地址的淨餘額與池子事件交叉確認。

**判讀限制**　套利與流動性再平衡也能產生循環，資金返回原址不足以定性。

延伸查閱　[Chainalysis｜新代幣流動性及可疑交易研究](https://www.chainalysis.com/blog/crypto-market-manipulation-wash-trading-pump-and-dump-2025/) · [Uniswap v2 交易池定價](https://docs.uniswap.org/contracts/v2/concepts/advanced-topics/pricing) · [以太坊交易排序與 MEV](https://ethereum.org/developers/docs/mev/)

<a id="note-abuse_audit"></a>

## 只覆核高分警報會漏掉多少可疑樣本？

**定義與計算** · [回導讀](paths.md#path-abuse_review)

從未觸發群體隨機抽樣，按抽樣率放大確認需複核的個案，再與已複核警報對照。

> 計算示例｜900 筆未警示中抽 90 筆，3 筆需追查，估計未警示群約 30 筆需查，另報抽樣不確定性。

**核對方式**　固定複核標準，讓審查者不知道原先分數並交叉判讀。

**判讀限制**　抽樣偏向熱門商品時，放大後的估計無法代表全體。

延伸查閱　[FINRA｜市場操縱監測實例](https://www.finra.org/sites/default/files/2025-01/2025-annual-regulatory-oversight-report.pdf) · [Chainalysis｜可疑代幣的篩選限制](https://www.chainalysis.com/blog/crypto-crime-2024-pump-and-dump/) · [CFTC｜2021 年 Coinbase 交易回報與洗量處分](https://www.cftc.gov/PressRoom/PressReleases/8369-21)

<a id="note-weekend_sync"></a>

## 週末 BTC 行情要對照美股哪一段？

**定義與計算** · [回導讀](paths.md#path-cross_asset)

分開美股週五收盤到週一開盤的缺口與週一盤中報酬，BTC 各自取同一段起訖。

> 計算示例｜美股從 100 跳至 97，當日收 99，開盤缺口負 3%，盤中卻回升約 2.06%。

**核對方式**　依交易所時區處理夏令時間及連假，期貨與現貨分開。

**判讀限制**　週一開盤才形成的缺口不可當作週日已知訊號。

延伸查閱　[IMF｜加密資產與股票市場的相互影響](https://www.imf.org/en/publications/global-financial-stability-notes/issues/2022/01/10/cryptic-connections-511776) · [BIS｜2024 年 8 月套利交易平倉](https://www.bis.org/publications/bulletin-90-market-turbulence-and-carry-trade-unwind-august-2024) · [Hayashi 與 Yoshida｜非同步取樣共變異](https://doi.org/10.3150/bj/1116340299)

相關紀錄　[2024-08-05　日圓套利交易平倉與跨市場急跌](cases.md#cases-yen_unwind) · [跨市場時差與可預測性](relations.md#relations-cross_lead)

<a id="note-rotation_flow"></a>

## 資產權重上升有多少只是漲得快？

**待驗證假說** · [回導讀](paths.md#path-cross_asset)

先固定數量重估組合，再按同一時點價格估計實際期末權重與被動漂移的差。

> 計算示例｜BTC 和黃金各 100 元，BTC 漲 25%、黃金持平，沒有換倉時 BTC 已占 55.56%。

**核對方式**　將數量變化、估值變化和新存入資金的來源分列。

**判讀限制**　只有總市值，缺少份額或資金帳，就無法還原投資組合調倉。

延伸查閱　[CFA Institute 績效歸因](https://www.cfainstitute.org/sites/default/files/-/media/documents/book/rf-lit-review/2019/rflr-performance-attribution.pdf#page=17) · [世界黃金協會｜黃金與比特幣的跨資產對照](https://www.gold.org/goldhub/gold-focus/2024/08/why-bitcoin-isnt-new-gold) · [ICI｜基金發行、贖回及次級交易](https://www.ici.org/faqs/faqs_etfs)

<a id="note-cycle_censor"></a>

## 只計已經回本的熊市會漏掉什麼？

**定義與計算** · [回導讀](paths.md#path-cycle_history)

先固定觀察期限，把期末仍未收復的事件保留為未完成，報告所有事件累積等待時間下限。

> 計算示例｜兩次已回本各 30 和 60 天，第三次仍在第 180 天，完整三次平均至少 90 天，已完成平均僅 45 天。

**核對方式**　按事件起點列出追蹤長度及資料截止日，保留未完成標記。

**判讀限制**　下限無法直接當作下一次回復日期的預測。

延伸查閱　[Glassnode｜歷次減半區間比較](https://research.glassnode.com/the-week-onchain-week-17-2024/) · [時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)

<a id="note-cycle_overlap"></a>

## 減半前後的年度樣本真的相互獨立嗎？

**定義與計算** · [回導讀](paths.md#path-cycle_history)

將每次減半視為一個事件，列出每條前後比較窗實際共用的日數，另做逐次排除。

> 計算示例｜同次減半兩個 365 日窗起點相差 30 日，共用 335 日，占單窗約 91.78%。

**核對方式**　先按區塊高度定位，再固定日線時區，將樣本數同時報成事件數與視窗數。

**判讀限制**　從同一輪走勢取大量起點，無法增加獨立減半次數。

延伸查閱　[Glassnode｜歷次減半區間比較](https://research.glassnode.com/the-week-onchain-week-17-2024/) · [Bitcoin.org｜區塊補貼減半](https://bitcoin.org/en/halving)

相關紀錄　[2024-04-20　第四次減半與手續費激增](cases.md#cases-fourth_halving)

<a id="note-wallet_basis"></a>

## 早期地址轉入的幣沒有成本，獲利怎麼算？

**定義與計算** · [回導讀](paths.md#path-wallet_follow)

按時間排序批次，先進先出配對。將缺成本的批次單獨列示，對未知成本給出情境區間。

> 計算示例｜先買 4 枚各 5 元，再轉入 3 枚。賣 6 枚每枚 8 元，已知部分賺 12 元，另 2 枚成本未知。

**核對方式**　同時核對橋接前的來源、空投、手續費和自轉帳。

**判讀限制**　若未知成本設成零，會把無法判斷的轉入誤作全部獲利。

延伸查閱　[Nansen｜錢包損益資料定義](https://docs.nansen.ai/api/profiler/address-pnl-and-trade-performance) · [Glassnode｜實體與地址](https://docs.glassnode.com/basic-api/endpoints/entities)

<a id="note-wallet_fund"></a>

## 基金標籤下的地址轉幣代表經理人加碼嗎？

**待驗證假說** · [回導讀](paths.md#path-wallet_follow)

先區分基金受益持有人、保管人與作業錢包，按同一已知控制範圍合併對外淨流入。

> 計算示例｜三個標記地址收到 500 枚，其中內部調撥 420 枚，對外只增加 80 枚，買入數量仍未知。

**核對方式**　查當期標籤依據、官方披露與交換事件，保留無法識別的分戶。

**判讀限制**　代客保管、歸還借款和新增申購都可能增加餘額。

延伸查閱　[Nansen｜錢包標籤與篩選](https://docs.nansen.ai/api/smart-money) · [Glassnode｜實體與地址](https://docs.glassnode.com/basic-api/endpoints/entities) · [ESMA｜加密資產保管及客戶紀錄](https://www.esma.europa.eu/publications-and-data/interactive-single-rulebook/mica/article-75-providing-custody-and)

<a id="note-news_roots"></a>

## 二十篇快訊相互確認了幾次？

**定義與計算** · [回導讀](paths.md#path-news_timeline)

逐篇回溯首發文件，將翻譯、轉載和引用同一匿名消息的報導按原始來源分組。

> 計算示例｜20 篇中 14 篇轉述甲、5 篇轉述乙、1 篇無來源，可追溯來源至多 2 個。

**核對方式**　檢查甲乙有無共同上游，另列原始文件是否已取得。

**判讀限制**　不同媒體名稱無法保證消息相互獨立，無來源的報導也不能當作確認。

延伸查閱　[GDELT｜事件提及與記錄時間](https://data.gdeltproject.org/documentation/GDELT-Event_Codebook-V2.0.pdf) · [美國 SEC｜社群帳號未授權發文時間線](https://www.sec.gov/newsroom/speeches-statements/gensler-x-account)

相關紀錄　[2025-04-07　關稅急跌與一小時後被否認的假消息](cases.md#cases-tariff_rumor) · [消息來源與澄清效果](relations.md#relations-correction)

<a id="note-news_residual"></a>

## 新聞後漲幅有多少超出同類幣正常反應？

**待驗證假說** · [回導讀](paths.md#path-news_timeline)

事件前估計市場敏感度，在事件窗逐段扣除截距和同類幣因子預期報酬，合計異常報酬。

> 計算示例｜假設截距為零，敏感度 1.2，同類幣漲 3%、標的漲 5%，異常報酬為正 1.4 個百分點。

**核對方式**　對照籃子排除事件幣，另查同期重大政策和上市公告。

**判讀限制**　若整個板塊也受事件影響，扣除同業會一起扣掉部分事件效果。

延伸查閱　[MacKinlay｜事件研究法](https://www.bu.edu/econ/files/2011/01/MacKinlay-1996-Event-Studies-in-Economics-and-Finance.pdf) · [耶魯大學收錄的加密資產共同因子研究](https://economics.yale.edu/research/common-risk-factors-cryptocurrency)

<a id="note-ai_cite"></a>

## AI 給的連結打得開，就代表主張有根據嗎？

**定義與計算** · [回導讀](paths.md#path-ai_reliability)

把輸出拆成最小可核對主張，逐項核對來源是否真的支持同一幣種、期間、數值與方向。

> 計算示例｜12 項主張中 10 項有引用，只有 7 項獲原文支持。引用涵蓋 83.33%，整體支持率 58.33%。

**核對方式**　記錄原文位置和版本，將來源反駁與證據缺漏分開。

**判讀限制**　一篇真實報告仍可能被模型錯引，逐句支持也不保證報告本身無誤。

延伸查閱　[NIST｜生成式 AI 風險與引用查核](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.600-1.pdf) · [ACL｜生成內容的引用支持度](https://aclanthology.org/2023.emnlp-main.398/)

相關紀錄　[模型引用與共同錯誤](relations.md#relations-consensus)

<a id="note-ai_duplicates"></a>

## 同篇新聞換標題後，會跨到測試集嗎？

**定義與計算** · [回導讀](paths.md#path-ai_reliability)

先依事件與原始文件分群，再比對正規化段落的近似重複，跨時間切分時保留最早可見版本。

> 計算示例｜測試 300 篇，有 42 篇和訓練資料同源，其中 30 篇標題不同，只比標題會漏 30 篇。

**核對方式**　人工抽查重複群及同期不同事件，另列排除後的有效樣本數。

**判讀限制**　資料庫去重無法排除基礎模型在預訓練時讀過結果。

延伸查閱　[Google｜訓練與測試資料去重](https://developers.google.com/machine-learning/crash-course/overfitting/dividing-datasets) · [語言模型與金融文本前視偏誤研究](https://arxiv.org/abs/2309.17322)

<a id="note-reg_news"></a>

## 法規消息對價格的影響怎麼檢查？

**待驗證假說** · [回導讀](paths.md#path-regulation)

表決前市場已經有預期，所以只看通過或沒過不夠。先記下消息第一次可以看到的時間和當時的預期，再比較同時段沒有受影響的資產。

> 計算示例｜預期通過機率 40%，通過值 120、沒過值 95，事前合理價是 105。結果沒過時約跌 9.52%。

**核對方式**　用官方公告時間，不用事後報導時間。樣本很少時只描述，不算勝率。

**判讀限制**　事件前已經走漏，或同一天還有其他大消息，不能把漲跌都算給法規。

延伸查閱　[CLARITY 法案進度與表決](https://defirate.com/odds/clarity-act/) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

相關紀錄　[2025-04-07　關稅急跌與一小時後被否認的假消息](cases.md#cases-tariff_rumor) · [法規預期與市場反應](relations.md#relations-news_expect)

<a id="note-trend_factor_gap"></a>

## 學術上的幣圈趨勢因子，扣掉成本還剩多少？

**待驗證假說** · [回導讀](paths.md#path-uptrend)

一篇重做的研究發現，修正資料後，趨勢因子在扣掉各種手續費後平均是負的。只有拿掉一個異常幣，而且用最低的手續費，結果才明顯大於零。

> 計算示例｜每週毛報酬 2.7%，來回換手成本 1.5%，只剩 1.2%。成本升到 2.7% 就完全沒有獲利。

**核對方式**　查有沒有單一幣撐起全部成績，也查放空那一邊真的借得到、賣得掉。

**判讀限制**　只引用原始論文的結論，沒有看後來的重做結果。

延伸查閱　[幣圈趨勢因子重做檢查｜arXiv](https://arxiv.org/pdf/2611.01951) · [Catching Crypto Trends 論文](https://abarbon.com/papers/catching-crypto-trends)

<a id="note-grid_zero"></a>

## 沒有方向優勢時，網格的期望值是多少？

**定義與計算** · [回導讀](paths.md#path-grid_rules)

假設漲跌機率各半又不計手續費，網格會用很多次小賺換一次大虧，平均剛好是零。加上手續費就變成負的。

> 計算示例｜80% 的機會賺 1、20% 的機會虧 4，期望值是 0。每次再付 0.1 的成本，期望值變成 −0.1。

**核對方式**　用隨機漫步的假資料先跑一次。程式若在假資料上賺錢，多半是成交假設寫錯。

**判讀限制**　把高勝率當成有優勢，沒有看虧一次要幾次才賺得回來。

延伸查閱　[動態網格論文｜arXiv](https://arxiv.org/html/2506.11921v1) · [區間網格原研究](../../docs/CHANNEL_2140_METHODS_RESEARCH_V0_1.md)

<a id="note-list_dead"></a>

## 研究上市表現時，已經下市的幣怎麼算？

**定義與計算** · [回導讀](paths.md#path-launch_unlock)

樣本要用當時上市的全部幣。如果只用現在還在的幣，表現會看起來好很多。

> 計算示例｜上市 100 個，80 個平均漲 10%，20 個下市前跌 95%。全部平均是虧 11%，只看留下來的卻是賺 10%。

**核對方式**　名單要含下市日期和最後成交價。查不到最後價格時，分別用最好與最壞的情況算。

**判讀限制**　用今天的交易對清單回推過去，卻沒有說明少了哪些幣。

延伸查閱　[交易所上市效果｜AFT 2025](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.AFT.2025.11) · [最強幣輪動原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第十五筆真實輸入)

<a id="note-unlock_actual"></a>

## 公告的解鎖時間和實際領取一樣嗎？

**定義與計算** · [回導讀](paths.md#path-launch_unlock)

分開保存公告時間、合約可以領取的時間和真正領走的數量。可以領取不代表已經賣出。

> 計算示例｜公告解鎖 1,000 萬枚，第一天只領走 620 萬枚，實際進入流通的最多是 62%。

**核對方式**　直接看合約或官方文件。第三方日曆改過日期時，兩個版本都留下。

**判讀限制**　用現在的日曆重建過去，沒有發現日期後來改過。

延伸查閱　[OpenZeppelin 代幣歸屬](https://docs.openzeppelin.com/contracts/5.x/api/finance) · [DefiLlama｜API 文件](https://api-docs.defillama.com/)

<a id="note-liq_units"></a>

## 三個流動性數字的單位一樣嗎？

**定義與計算** · [回導讀](paths.md#path-liquidity_call)

聯準會資產與財政部帳戶以百萬美元表示，逆回購以十億美元表示。相減前要先換成同一個單位。

> 計算示例｜資產 6,600,000 百萬、財政部帳戶 900,000 百萬、逆回購 22 十億，換算後淨額 5,678,000 百萬美元。忘記換算會多算 21,978 百萬美元。

**核對方式**　程式讀取時檢查來源標示的單位，單位改變就停止計算。

**判讀限制**　圖上看起來合理就不查單位，逆回購很小時錯誤不容易發現。

延伸查閱　[FRED｜財政部帳戶餘額](https://fred.stlouisfed.org/series/WTREGEN) · [FRED｜隔夜逆回購餘額](https://fred.stlouisfed.org/series/RRPONTSYD) · [聯準會｜H.4.1 每週資產負債表](https://www.federalreserve.gov/Releases/h41)

相關紀錄　[單位換算與流動性方向](relations.md#relations-liquidity_bridge)

<a id="note-liq_release"></a>

## 每週的流動性資料，最早哪一天能用？

**定義與計算** · [回導讀](paths.md#path-liquidity_call)

資料記到星期三，聯準會在星期四下午四點半左右公布。回測時要用公布時間，不是用資料日期。

> 計算示例｜美東星期四 16:30，冬天是台北星期五 05:30，離星期三收盤已超過一天。提早用一天就是偷看未來。

**核對方式**　用 FRED 的當時可見版本取值，並保留修訂後的版本作比較。

**判讀限制**　用星期三的日期對齊同一天的幣價。

延伸查閱　[聯準會｜H.4.1 每週資產負債表](https://www.federalreserve.gov/Releases/h41) · [FRED API｜當時可見的數值](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html)

<a id="note-liq_samples"></a>

## 流動性和幣價高度相關，樣本真的夠嗎？

**待驗證假說** · [回導讀](paths.md#path-liquidity_call)

兩條都往上的長期曲線很容易高度相關。要改看變化量，並計算不重疊的期間有幾個。

> 計算示例｜五年約 260 週，用 13 週變化看似有 248 個重疊樣本，真正不重疊的只有 20 個。

**核對方式**　把時間錯開當對照，再看前半段和後半段是否都成立。

**判讀限制**　直接用價格和總額的水準算相關，或自己挑領先幾週最好看。

延伸查閱　[FRED API｜當時可見的數值](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html) · [statsmodels｜異質變異與自相關穩健估計](https://www.statsmodels.org/stable/generated/statsmodels.stats.sandwich_covariance.cov_hac.html)

<a id="note-stable_mint"></a>

## 穩定幣增發會讓比特幣上漲嗎？

**待驗證假說** · [回導讀](paths.md#path-stablecoin_use)

一份用 2017 至 2019 年資料的研究沒有發現增發後 20 天內幣價有明顯變化，增發比較像是在回應價格偏離一美元。先把增發、已經流通和轉入交易所分開。

> 計算示例｜公告增發 20 億，其中 15 億只是先印好或換鏈，真正新增流通只有 5 億。

**核對方式**　檢查增發前幣價是不是已經上漲。用已流通的變化，不用公告金額。

**判讀限制**　比特幣先漲、之後才增發，卻說是增發推升價格。

延伸查閱　[穩定幣發行與幣價｜CEPR](https://cepr.org/voxeu/columns/stable-coins-dont-inflate-crypto-markets) · [DefiLlama｜API 文件](https://api-docs.defillama.com/)

相關紀錄　[穩定幣增發與外部流通](relations.md#relations-mint_cause)

<a id="note-stable_chains"></a>

## 同一枚穩定幣跨到別的鏈，會被算兩次嗎？

**定義與計算** · [回導讀](paths.md#path-stablecoin_use)

鎖在原鏈、再到另一條鏈發行的憑證，只能算一次。看每條鏈的數字時可以分開，加總時要扣掉被鎖住的部分。

> 計算示例｜原鏈共 100 枚，其中 40 枚鎖住，另一條鏈有 40 枚憑證。總流通是 100 枚，不是 140 枚。

**核對方式**　分清官方直接發行和橋接憑證，再核對各鏈加總和發行人公告。

**判讀限制**　把換鏈當成資金流入，或重複扣掉官方直接發行的數量。

延伸查閱　[DefiLlama｜API 文件](https://api-docs.defillama.com/) · [跨鏈鎖定與釋放](https://notes.ethereum.org/%40MarioHavel/bridges)

<a id="note-cal_moved"></a>

## 官方改期後，舊的回測還對嗎？

**定義與計算** · [回導讀](paths.md#path-event_calendar)

事件日要保存當時公布的日期和後來真正公布的日期。改期公告前後，市場知道的事情不同。

> 計算示例｜原訂 10 日、後來改到 13 日。用舊日期看前後一天，會完全錯過真正公布的 13 日。

**核對方式**　每週保存一次官方日曆，並標出取得時間。

**判讀限制**　用現在的日曆回填過去，看不出曾經改期。

延伸查閱　[美國 CPI 官方發布日曆](https://www.bls.gov/schedule/news_release/cpi.htm) · [ALFRED 歷次發布資料](https://fred.stlouisfed.org/docs/api/fred/alfred.html)

<a id="note-cost_listed"></a>

## 上市礦工的平均成本能代表全網嗎？

**定義與計算** · [回導讀](paths.md#path-miner_cost)

上市公司只占一部分算力，成本也可能比較高或比較低。用算力占比加權，並把不知道的部分留成範圍。

> 計算示例｜上市礦工占 30%、成本 80,000，其他占 70%、假設 60,000，加權後是 66,000 美元。

**核對方式**　對不知道的部分分別用高低兩個假設，結論若改變就不要下判斷。

**判讀限制**　把上市公司的平均直接寫成全網損益兩平點。

延伸查閱　[CoinShares 礦工成本報導｜The Block](https://www.theblock.co/news/business/2026-03-26-bitcoin-miners-face-breakeven-pressure-as-ai-pivot-accelerates-coinshares-says-395259) · [Glassnode｜比特幣挖礦指標](https://docs.glassnode.com/basic-api/endpoints/mining)

<a id="note-class_asof"></a>

## 分類改過之後，過去的板塊績效要重算嗎？

**定義與計算** · [回導讀](paths.md#path-coin_classes)

CoinDesk 依主要用途把每個幣放進一個產業，再歸到 7 大類，每季調整一次。回測要用當時的分類，不能用今天的分類回推。

> 計算示例｜某幣 6 月從甲類改到乙類。1 到 5 月的漲幅仍屬甲類，6 月起才算乙類。

**核對方式**　保存每次調整的生效日。查不到舊分類時，標明是用現在的分類回推。

**判讀限制**　用今天的熱門題材命名過去的幣，讓題材看起來早就很強。

延伸查閱　[CoinDesk｜數位資產分類方法](https://downloads.coindesk.com/cd3/CDI/Digital-Asset-Classification-Standard-Methodology.pdf) · [ALFRED 歷次發布資料](https://fred.stlouisfed.org/docs/api/fred/alfred.html)

<a id="note-data_first_seen"></a>

## 怎麼分清資料的日期和看得到的日期？

**定義與計算** · [回導讀](paths.md#path-free_data)

每筆資料存三個時間：說的是哪一天、第一次看到是什麼時候、後來什麼時候改過。回測只能用第二個時間。

> 計算示例｜以世界協調時間計，ETF 星期一的流入在星期二 02:00 才更新。美股冬天在星期一 21:00 收盤，當時就使用等於提早 5 小時知道。

**核對方式**　隨機抽幾天，用存檔確認當時真的看得到。

**判讀限制**　只存一個日期，之後無法分辨是偷看還是當時已知。

延伸查閱　[外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md) · [FRED API｜當時可見的數值](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html)

<a id="note-data_paid"></a>

## 只有付費來源的資料，能不能寫成策略？

**定義與計算** · [回導讀](paths.md#path-free_data)

DefiLlama 的鎖倉量與穩定幣資料免費，解鎖時間和 ETF 流量則屬於付費方案。專案不花錢，所以解鎖先當背景知識。

> 計算示例｜每月 300 美元，一年是 3,600 美元，超出專案每月 0 元的限制。

**核對方式**　先找官方文件或合約能不能直接查到。找不到免費而且會更新的來源，就不進入策略。

**判讀限制**　用試用帳號或網頁截圖建立策略，之後資料卻停止更新。

延伸查閱　[DefiLlama｜API 文件](https://api-docs.defillama.com/) · [Keyrock｜一萬六千次代幣解鎖](https://keyrock.com/from-locked-to-liquidity-what-16000-token-unlocks-teach-us/)

<a id="note-call_ledger"></a>

## 交易者公開說的預測，怎麼算準不準？

**定義與計算** · [回導讀](paths.md#path-trade_habits)

看到發言當下就記下時間、幣種、方向、目標、失效價和期限，之後不能改。期限到了再用當時的價格判定，沒說中、沒寫期限和後來刪掉的都要留在表上。

> 計算示例｜12 次發言中，5 次沒有寫期限或失效價，不能判定。其餘 7 次說中 4 次，命中率約 57%。同樣 7 次一律猜漲會中 5 次，約 71%，所以這次看不出預測能力。

**核對方式**　同時比較發言後 1、10、30、90 天的報酬。一份研究看了 180 位網紅約 3.6 萬則推文，平均第 1 天漲 1.83%，30 天後卻是 −6.5%。

**判讀限制**　只收錄說中的發言，或等結果出來才決定期限和目標。

延伸查閱　[加密貨幣網紅推文研究摘要](https://ideas.repec.org/a/spr/reaccs/v29y2024i3d10.1007_s11142-024-09838-4.html) · [哈佛商學院｜跟著網紅買幣的報酬](https://www.library.hbs.edu/working-knowledge/when-celebrity-crypto-influencers-rake-in-cash-investors-lose-big)
