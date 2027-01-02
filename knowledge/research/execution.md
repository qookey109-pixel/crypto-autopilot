# 交易執行與成交模擬

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [研究索引](index.json)

逐步重建委託、成交、撤單與費用。以下為比較用假設，不會變更專案的模擬成交設定。

<a id="note-limit_life"></a>

## 價格碰到限價就算成交嗎？

**定義與計算** · [回導讀](paths.md#path-basics)

把限價和高低價換成整數跳動單位。教材用收盤價上下各半個 ATR、至少一跳作為距離。買單看下一根低點是否嚴格低於掛價，賣單看高點是否嚴格高於掛價。

> 收盤 10,100、ATR 為 200、一跳為 1。買單 10,000，低點 10,000 只算碰價，9,999 才符合這個簡化條件。未穿價時，可到期撤單，也可在下一次收盤重新報價。

**核對方式**　兩種期限要分開記錄。反覆改價時，每次只拿先前已知的報價比較下一根，留下第一筆符合條件的價格與等待時間。沒有排隊資料時仍無法確認真實成交。是否成交和成交數量要單獨存欄，不能用成本不為零來判斷。掛價改善剛好抵掉手續費時，成本會是零，部位卻已改變。掛單等 10 秒沒成交就撤掉、貼近最佳價重掛，也是一種期限，要有當時的掛單簿才能模擬。撤單前最後一刻的成交也要補查，不能直接當成沒成交。

**判讀限制**　一根棒內價格穿越限價仍無法交代自己在隊列的位置。

延伸查閱　[成交模擬的兩種假設](https://note.com/btcml/n/n9f730e59848c) · [限價模型公開教材](https://github.com/richmanbtc/mlbot_tutorial/blob/227af4bb3b29e756752f83fa9184904224f7cd15/work/tutorial.ipynb) · [平均真實波幅](../entries/indicator/atr.md)

<a id="note-partial_fill"></a>

## 部分成交後還有多少數量可以退出？

**定義與計算** · [回導讀](paths.md#path-basics)

用委託編號與成交編號去重，分開記錄累計成交量、已撤量及剩餘掛單量。退出量以實際持倉為上限，撤單只釋放已確認撤掉的餘額。

> 委託 10 單位，3 單位成交在 100，另 2 單位成交在 101，成交均價為 100.4。其餘 5 單位撤銷後，可平的只有 5 單位。

**核對方式**　驗算原始委託量等於累計成交量、已撤量與未成交掛單量之和。相同成交回報送達兩次，持倉只增加一次。

**判讀限制**　把未確認撤銷的剩餘數量當成可重用資金會低估曝險。

延伸查閱　[成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-bar_path"></a>

## 同一根 K 線同時碰到停損和停利怎麼辦？

**定義與計算** · [回導讀](paths.md#path-basics)

先查已保存的更細資料。若先後順序未知，明示採用的保守假設，並另外統計有歧義的筆數。既有快速回放對已進場部位先檢查跳空及停損。

> 既有多單的保護價 98、目標 104，開 100、高 105、低 97。只看這根無法知道先後，保守回放採 98。若開盤已是 94，則按 94 估算，另計成本。

**核對方式**　新掛單不能把進場前的高點當成進場後的獲利。若改變成交順序就會翻轉結論，應標為對路徑敏感。

**判讀限制**　只有整棒高低點時，不能把最有利的順序寫成已知事實。

延伸查閱　[既有回放規則](../../src/crypto_autopilot/knowledge/rules.py) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-net_cost"></a>

## 價差為正，為什麼結算可能虧損？

**定義與計算** · [回導讀](paths.md#path-basics)

按每次實際成交金額計費。將淨價差、手續費、持有期間的資金收付和借貸成本分欄。若成交價已含滑價，勿再扣同一筆滑價。

> 買一單位 10,000、賣 10,030，兩邊各收 0.05%。費用為 5 加 5.015，淨賺 19.985。若額外持有成本為 22，最終淨損 2.015。同一筆按教材標籤算是 20 個基點，按教材逐根累加的部位回測約 20.69 個基點，逐筆帳務才是 19.985。

**核對方式**　區分模型的雙邊費率近似與逐筆帳務。用當時有效的費率檢驗成本上升後，原先的正值能否保留。比較策略或排名時統一用逐筆帳務。同一根買賣兩邊都成交時，期末部位可能不變，仍要記兩筆成交和兩筆費用。

**判讀限制**　若成交價已含價差和滑價，再全額扣相同摩擦會重算。

延伸查閱　[成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md) · [資金費率資料規格](../../docs/SIMULATION_FUNDING_ADMISSION_V0_1.md) · [成交模擬的兩種假設](https://note.com/btcml/n/n9f730e59848c)

<a id="note-grid_inventory"></a>

## 網格配對賺錢，整體資產也增加了嗎？

**定義與計算** · [回導讀](paths.md#path-basics)

等差網格每格固定價差，等比網格每格固定比例。追蹤每一格實際配對、剩餘庫存與可用現金。比較起訖總權益時，尚未出售的數量按同一時點估值。

> 等差 100、110、120 的間距都是 10。等比 100、110、121 的比例都是 1.1。若已實現淨利 5，剩餘庫存浮虧 12，合計仍為 −7。

**核對方式**　跌出下界後停止掛單不代表持倉已清空。重啟時核對舊庫存、被占用的資金和同一筆資金能否重複使用。

**判讀限制**　未按可退出價格重估庫存時，配對收益無法代表整體權益。

延伸查閱　[區間網格原研究](../../docs/CHANNEL_2140_METHODS_RESEARCH_V0_1.md) · [重啟網格原紀錄](../../docs/STRATEGY_FEEDBACK_V0_1.md#會重新開始的網格)

相關紀錄　[趨勢盤的動態網格](reviews.md#reviews-grid_lock)

<a id="note-book_balance"></a>

## 買盤堆得厚，怎麼分辨深度和實際買力？

**待驗證假說** · [回導讀](paths.md#path-basics)

以同一時刻的中間價為中心，彙總上下相同基點內的掛單名目金額。以 (買深度−賣深度) ÷ (買深度＋賣深度) 描述不平衡。兩側合計為零或快照失效時留空。

> 上下 10 基點內買方 90 萬、賣方 30 萬，不平衡為 0.5。若買方撤掉 60 萬，數值回到零，期間可能完全沒有成交。

**核對方式**　同時計算 5、10、25 基點三個範圍，核對價差和持續時間。若只靠某一檔大單，另標記集中度，不能推論掛單人的意圖。

**判讀限制**　報價隨時可被撤回，厚度不同不能直接解讀為已成交方向。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-trade_vs_cancel"></a>

## 訂單簿少了 80 枚，是成交還是撤單？

**定義與計算** · [回導讀](paths.md#path-basics)

依資料源定義重建快照及後續更新。逐筆成交用成交識別碼去重，先釐清買賣方向代表主動方還是掛單方。只見數量下降，無法把差額全部歸為成交。

> 某賣檔從 100 降為 20，同期間只配到 30 枚主動買成交。在沒有補單且完整對齊的假設下，另有 50 枚淨減量待解釋。有新增委託時，實際撤量可能更多。

**核對方式**　故意移除一段更新，應標成缺資料並等待新快照。把表示新總量的更新錯當增量會讓深度越累越多。

**判讀限制**　交易與報價兩條資料流缺少共同次序時，無法逐筆歸因。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-depth_walk"></a>

## 同一個突破，買 2 枚和買 5 枚的成本差在哪裡？

**定義與計算** · [回導讀](paths.md#path-basics)

按價格由低到高累加賣檔，以各檔可得量乘價格，再除以實際可買到的總量。把相對決策中間價的差額和手續費分開。這是固定快照下的估計。

> 賣一有 2 枚報 100，賣二有 3 枚報 101。買 2 枚均價 100，買 5 枚均價 100.6。若要求 7 枚，眼前只能估 5 枚，另外 2 枚成本未知。

**核對方式**　重算延遲一個快照、撤去最佳檔、深度減半三種情境。分開報告可成交比例和已成交均價，不能用最後可見價補完缺量。

**判讀限制**　顯示數量不足時，只能計算可見部分的均價，餘額維持未知。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-reloaded_quote"></a>

## 一檔只掛 20 枚，為什麼能在同一價成交 85 枚？

**待驗證假說** · [回導讀](paths.md#path-participants)

固定一個價格和連續時間窗，計起始可見量、該檔被動成交量與期末可見量。在事件完整且同一報價側的假設下，成交量＋期末量−起始量是可見補量與隱藏供給合計扣掉撤量後的差。

> 賣檔起始 20，累計成交 85，期末仍有 10。至少要有 75 枚額外供給才能對帳。可能是多人補單，也可能有隱藏量。

**核對方式**　若有逐筆委託識別碼，檢查補量與優先序是否符合該場所的委託機制。只有深度快照時不推斷同一人。

**判讀限制**　混用主動賣與被動賣、統計中斷，或把其他交易所的委託識別碼規則直接套用。

延伸查閱　[CME 逐筆委託與冰山單](https://www.cmegroup.com/articles/faqs/market-by-order-mbo.html) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [Coinbase 成交方向欄位](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproducttrades)

<a id="note-gap_revisit"></a>

## FVG 回訪時，碰邊、中點和完全填補如何分開？

**定義與計算** · [回導讀](paths.md#path-structure)

先引用原三棒規則畫出價格區間。若自上向下回訪，填補比例為 (上界−回訪最低價) ÷ 區間寬度，限制在 0 到 1。向上回訪則從下界算起。

> 區間 100 至 104。回訪最低到 103、102、99，依序為 25%、50%、100%。僅碰 104 是接觸，深入比例仍為零。

**核對方式**　從型態確認後的下一根才開始追蹤。另列觸邊、半填、全填各自的首次時間，跳空越過要單獨記錄。

**判讀限制**　將跳過整段區間當成每一檔都成交，或把形成當根算成首次回訪。

延伸查閱　[公允價值缺口（FVG）](../entries/chart_pattern/fair_value_gap.md) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-aggressor_delta"></a>

## 成交紀錄的買賣標籤怎麼換成 Delta？

**定義與計算** · [回導讀](paths.md#path-flow)

本庫採主動買量減主動賣量。先查 side 指誰。例如 Coinbase Exchange 的逐筆成交欄位表示掛單方，掛單方為賣時，主動方為買。找不到方向的成交另列未知量。

> 同單位三筆，掛單方依序為賣 7、買 4、賣 2。主動買量是 9，主動賣量是 4，Delta＝＋5。若直接照欄位加減會得到 −5。

**核對方式**　用一筆已知撮合核對符號。按同一交易所、商品與成交編號去重，並核對已分類量加未知量等於總量。

**判讀限制**　把同一筆從掛單方和吃單方各記一次，或將另一交易所的方向定義直接套入。

延伸查閱　[Coinbase 成交方向欄位](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproducttrades) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)

<a id="note-cvd_anchor"></a>

## CVD 跨日歸零，線突然下跌代表賣壓嗎？

**定義與計算** · [回導讀](paths.md#path-flow)

累積成交量差 CVD 是從固定起點累加每段 Delta。保存起算時點、重置規則和資料來源。逐筆分類與用小週期漲跌估量的曲線分開。

> 三段量差為 ＋8、−3、＋4。不中斷的累積值是 8、5、9。若第三段重新起算，顯示 4。從 5 跳到 4 是重設基準的結果，該段主動買量仍較多。

**核對方式**　在兩個共同時間點相減前確認中間沒有重置或缺報。對比不同日界線下的區間量差，不比絕對起算值。

**判讀限制**　兩張圖的重置時間或方向估算法不同，卻把折線落差判為市場背離。

延伸查閱　[TradingView 累積成交量差](https://www.tradingview.com/support/solutions/43000725058-cumulative-volume-delta/) · [Coinbase 成交方向欄位](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproducttrades)

<a id="note-footprint_diagonal"></a>

## 足跡圖的對角失衡，分母應取哪一檔？

**定義與計算** · [回導讀](paths.md#path-flow)

這裡沿用 TradingView 的對角比較。某價主動買量除以下一個較低價位的主動賣量。賣方判定反向，與上一個較高價位的買量比較。價位合併寬度須固定。

> 101 元有買量 90，100 元賣量 20，101 元賣量 60。對角比是 4.5，同價比是 1.5。採示範門檻 3 倍時只有前者越過。

**核對方式**　先驗證對角兩檔都存在。分母為零時留旗標，再用最低成交量排除一兩筆小額造成的巨大比值。

**判讀限制**　將缺檔補零再報無限大，或放大圖表後改變合併檔數卻沿用原門檻。

延伸查閱　[成交量足跡圖的計算](https://www.tradingview.com/support/solutions/43000726164-volume-footprint-charts-a-complete-guide/) · [Coinbase 成交方向欄位](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproducttrades)

<a id="note-rank_turnover"></a>

## 排名只差一名，換來換去會消耗多少成本？

**定義與計算** · [回導讀](paths.md#path-rotation)

以前一期部位按最新價格更新後的權重為起點。完全投資且不加槓桿時，單邊換手率為各權重變動絕對值總和的一半。計費要用實際買賣合計。

> A、B 各半改為 A、C 各半。單邊換手為 50%，實際賣出與買入合計為資產的 100%。若每邊按成交額收 8 基點，總成本為資產的 8 基點。

**核對方式**　用相同名單大小比較每期嚴格換榜與允許舊持倉多留幾名的做法，將減少的費用和錯過的報酬並列。

**判讀限制**　忽略價格漂移、現金與資金流，或用已經扣過雙邊費用的報酬再扣一次。

延伸查閱　[選幣與隨機對照設計](../../config/coin_rotation_plan_v0_1.json) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md) · [投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md) · [MSCI 單邊與雙邊換手率](https://www.msci.com/documents/1296102/1336482/Introducing_MSCI_IndexMetrics.pdf/23cbc36f-cf2c-4bf0-96c3-206eecdfdf6d#page=27)

相關紀錄　[冷清漲跌反轉每年都虧](reviews.md#reviews-rej_quiet)

<a id="note-release_clock"></a>

## 美東早上 8:30 的公告，台北每次都是晚上 8:30 嗎？

**定義與計算** · [回導讀](paths.md#path-macro)

保存公告日和 America/New_York 時區，再換算 UTC 及 Asia/Taipei。資料發布、首次接收和第一個可用雙邊報價需分開。只有預定時間時不能當成已收到。

> 假設官方時間 08:30。美東夏令時間 UTC−4 時對應台北 20:30，標準時間 UTC−5 則為台北 21:30。若 21:30:07 才有雙邊報價，不能用 21:30:00 的舊價當成交。

**核對方式**　按事件日期核對官方日曆，另記延後公布與系統延遲。檢查棒的時間代表開盤還是收盤。

**判讀限制**　全年固定加十二小時，或將公佈前最後一筆行情冒充公佈後的可成交價格。

延伸查閱　[美國 CPI 官方發布日曆](https://www.bls.gov/schedule/news_release/cpi.htm) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)

<a id="note-fomo_gap"></a>

## 追突破或受錯失恐懼影響

**待驗證假說** · [回導讀](paths.md#path-behavior)

收到消息前封存可接受上限，用模擬成交價除以上限減一。

> 教學算例｜上限 100，看到貼文後改成 104，成交 103，超出原限 3%。

**核對方式**　比對未收到訊息的同波動突破。

**判讀限制**　原規則若採移動上限，須先還原當時動態門檻。

延伸查閱　[投資人教育網與錯失恐懼](https://www.investor.gov/additional-resources/spotlight/formerdirectorlorischock-directors-take/say-no-go-fomo) · [CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals)

<a id="note-alert_impulse"></a>

## 重複通知是否增加臨時改單

**待驗證假說** · [回導讀](paths.md#path-behavior)

同幣同方向未回到門檻內的連續提醒併為一個事件。

> 教學算例｜12 分鐘連響 6 次，若未離開觸發區，為 1 次事件及 5 次重複。

**核對方式**　對照首則與重送後的改單頻率。

**判讀限制**　若訊息含新資料，不能當作單純重送。

延伸查閱　[投資人教育網與錯失恐懼](https://www.investor.gov/additional-resources/spotlight/formerdirectorlorischock-directors-take/say-no-go-fomo) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-decision_delay"></a>

## 決策到送單的延遲成本

**定義與計算** · [回導讀](paths.md#path-attribution)

買方用（送出中價 − 決策中價）乘預定量，賣方反向。

> 教學算例｜買 3 ETH，決策中價 2,000，送出時 2,004，成本 12。

**核對方式**　分列接收訊息與計算完成時間。

**判讀限制**　決策時間事後補寫會掩蓋實際延遲。

延伸查閱　[CFA 交易執行與成本分解](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/trade-strategy-execution) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)

<a id="note-arrival_cost"></a>

## 抵達撮合端後的執行落差

**定義與計算** · [回導讀](paths.md#path-attribution)

賣方用抵達中價減成交加權均價，再乘成交量。

> 教學算例｜賣 4 枚時抵達中價 101，成交均價 100.5，落差 2。

**核對方式**　對齊交易所時鐘並另列費用。

**判讀限制**　用最後成交代替中價會混入價差。

延伸查閱　[CFA 交易執行與成本分解](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/trade-strategy-execution) · [成交後價格變化的衡量](https://www.acadian-asset.com/investment-insights/equities/conflicts-of-interest-in-us-equity-order-routing)

<a id="note-unfilled_value"></a>

## 未成交部分的機會成本

**定義與計算** · [回導讀](paths.md#path-attribution)

買方用未成交量乘（截止價 − 決策價），保留負值。

> 教學算例｜買 10 枚只成交 6 枚，價格從 50 漲至 53，未成交成本 12。

**核對方式**　分開到期撤單和主動改量。

**判讀限制**　事後挑最高價作截止價會誇大損失。

延伸查閱　[CFA 交易執行與成本分解](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/trade-strategy-execution) · [成交模擬的兩種假設](https://note.com/btcml/n/n9f730e59848c)

<a id="note-mixed_fee"></a>

## 同一委託混合掛單吃單

**定義與計算** · [回導讀](paths.md#path-derivatives)

逐筆成交金額乘實際流動性角色的費率後加總。

> 教學算例｜吃單 600 按 0.05%，掛單 400 按 0.02%，合計 0.38。

**核對方式**　檢查折抵、幣別及會員等級。

**判讀限制**　只知限價單不能認定每筆都是掛單。

延伸查閱　[派網成交費用](https://www.pionex.com/blog/zh/%E6%B4%BE%E7%B6%B2%E5%90%88%E7%B4%84%E6%89%8B%E7%BA%8C%E8%B2%BB%E7%8E%87/) · [Coinbase 撮合規則](https://docs.cdp.coinbase.com/exchange/concepts/matching-engine)

<a id="note-effective_spread"></a>

## 成交實付的有效價差

**定義與計算** · [回導讀](paths.md#path-microstructure)

兩倍主動方帶方向成交偏差除成交前中價，買方用成交減中價。

> 教學算例｜主動買入 100.06，中價 100，有效價差 12 基點。

**核對方式**　比對報價價差和成交改善。

**判讀限制**　被動方欄位當成主動方會顛倒正負號。

延伸查閱　[CFA 交易執行與成本分解](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/trade-strategy-execution) · [Coinbase 成交方向欄位](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproducttrades)

<a id="note-spread_parts"></a>

## 拆解價格移動與剩餘價差

**定義與計算** · [回導讀](paths.md#path-microstructure)

主動買入時，兩倍中價變動和兩倍成交減後續中價的差，分別除以原中價。

> 教學算例｜中價 100，買 100.05，後續中價 100.04，有效價差 10 基點拆成 8 和 2。

**核對方式**　固定觀察秒數及交易方向。

**判讀限制**　後續中價還受其他消息影響，不能證明因果。

延伸查閱　[成交後價格變化的衡量](https://www.acadian-asset.com/investment-insights/equities/conflicts-of-interest-in-us-equity-order-routing) · [委託流與價格衝擊研究](https://arxiv.org/abs/1011.6402)

<a id="note-price_tick"></a>

## 限價的最小跳動誤差

**定義與計算** · [回導讀](paths.md#path-microstructure)

以不突破買入上限為目標向下取價，賣出下限則向上取。

> 教學算例｜買價上限 10.037，跳動 0.01，可用 10.03，差 0.007。

**核對方式**　用整數格點檢查有效價格。

**判讀限制**　分段格距不能一律用固定小數位。

延伸查閱　[Coinbase 商品交易單位](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-single-product) · [Coinbase 委託設定](https://docs.cdp.coinbase.com/coinbase-app/advanced-trade-apis/guides/orders)

<a id="note-size_floor"></a>

## 數量取整後的最低金額

**定義與計算** · [回導讀](paths.md#path-microstructure)

數量向下取至交易單位，再以規定參考價檢查名目金額。

> 教學算例｜欲買 0.109，單位 0.01，取為 0.10，價格 98 時只有 9.8，低於假設門檻 10。

**核對方式**　分查最小數量和金額。

**判讀限制**　以均價判定的市場不能直接用最新成交價。

延伸查閱　[Coinbase 商品交易單位](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-single-product) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-fifo_queue"></a>

## 價格時間優先下何時輪到自己

**待驗證假說** · [回導讀](paths.md#path-microstructure)

假設無撤單，從同價成交扣掉前方掛量後，以自己委託量截頂且不低於零。

> 教學算例｜前方 12 枚，自掛 5，成交 15，輪到 3 枚。

**核對方式**　以委託編號對照前方掛量。

**判讀限制**　比例分配市場不適用先進先出。

延伸查閱　[Coinbase 撮合規則](https://docs.cdp.coinbase.com/exchange/concepts/matching-engine) · [CME 逐筆委託與冰山單](https://www.cmegroup.com/articles/faqs/market-by-order-mbo.html)

<a id="note-queue_cancel"></a>

## 不確定撤單位置的成交範圍

**待驗證假說** · [回導讀](paths.md#path-microstructure)

分別假設撤量全在前方或全在後方，列兩端成交量。

> 教學算例｜前有 10 枚，自掛 4，後面至少 5，先撤 5 再成交 8，可能成交 0 至 3 枚。

**核對方式**　確認撤量在兩種排列下皆可行。

**判讀限制**　隱藏量刷新時此簡化範圍未必有效。

延伸查閱　[CME 逐筆委託與冰山單](https://www.cmegroup.com/articles/faqs/market-by-order-mbo.html) · [成交模擬的兩種假設](https://note.com/btcml/n/n9f730e59848c)

<a id="note-time_in_force"></a>

## IOC 與 FOK 的剩餘量處理

**定義與計算** · [回導讀](paths.md#path-microstructure)

固定同一委託簿，IOC 立即成交可得部分後撤餘量，FOK 要一次滿足全量。

> 教學算例｜限價內有 7 枚，需求 10，簡化 IOC 成交 7，FOK 成交 0。

**核對方式**　查商品支援的有效條件。

**判讀限制**　抵達前流動性消失會令靜態估計偏高。

延伸查閱　[Coinbase 委託設定](https://docs.cdp.coinbase.com/coinbase-app/advanced-trade-apis/guides/orders) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-post_only"></a>

## 只掛單條件遇到可成交價

**定義與計算** · [回導讀](paths.md#path-microstructure)

在假設整單拒絕的場所，檢查抵達時限買是否碰到最佳賣價。

> 教學算例｜送出時賣一 101，限買 100，抵達時賣一 100，接受量 0。

**核對方式**　核對拒絕、取消或自動改價規定。

**判讀限制**　不能將整單拒絕套用到自動改價市場。

延伸查閱　[Coinbase 委託設定](https://docs.cdp.coinbase.com/coinbase-app/advanced-trade-apis/guides/orders) · [Coinbase 撮合規則](https://docs.cdp.coinbase.com/exchange/concepts/matching-engine)

<a id="note-self_match"></a>

## 自成交防護如何影響餘額

**定義與計算** · [回導讀](paths.md#path-microstructure)

先辨認同帳戶可互撞量，再依防護模式更新兩側。

> 教學算例｜原掛賣 8 枚，自己另買 3，假設雙邊抵減，剩賣 5，成交 0。

**核對方式**　比對防護代碼和撮合回報。

**判讀限制**　若規格撤銷舊單，抵減模型會虛留掛量。

延伸查閱　[Coinbase 撮合規則](https://docs.cdp.coinbase.com/exchange/concepts/matching-engine) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-route_cost"></a>

## 拆分路由後的淨輸出

**待驗證假說** · [回導讀](paths.md#path-microstructure)

同區塊同投入量比較路由，額外燃料換成輸出幣。

> 教學算例｜直換 990，拆路 997，額外燃料折 9，拆路淨少 2。

**核對方式**　查兩路是否共用同一池。

**判讀限制**　共用儲備且先後成交時不能把獨立報價相加。

延伸查閱　[Uniswap v2 交易池定價](https://docs.uniswap.org/contracts/v2/concepts/advanced-topics/pricing) · [以太坊燃料費](https://ethereum.org/developers/docs/gas/)

<a id="note-min_received"></a>

## 最低接收量與預期輸出

**定義與計算** · [回導讀](paths.md#path-microstructure)

報價輸出乘一減容許落差，再依代幣精度取整。

> 教學算例｜報價 2,000，容許 0.5%，最低接收 1,990，只能換 1,989 時不符。

**核對方式**　記錄失敗交易的燃料費。

**判讀限制**　最低接收條件不保證一定成交。

延伸查閱　[Uniswap v2 交易池定價](https://docs.uniswap.org/contracts/v2/concepts/advanced-topics/pricing) · [以太坊燃料費](https://ethereum.org/developers/docs/gas/)

<a id="note-ordering_loss"></a>

## 交易排序的輸出差額

**待驗證假說** · [回導讀](paths.md#path-microstructure)

固定初始池及受測交易，比較實際排序與移除疑似前置交易後的輸出。

> 教學算例｜原本得到 970，移除前置後估 990，差 20 枚。

**核對方式**　對照資產路徑及交易費。

**判讀限制**　排序也會改變其他交易成敗，不能僅憑相鄰判定責任。

延伸查閱　[以太坊交易排序與 MEV](https://ethereum.org/developers/docs/mev/) · [Uniswap v2 交易池定價](https://docs.uniswap.org/contracts/v2/concepts/advanced-topics/pricing)

<a id="note-arrival_vwap"></a>

## 跑贏全天均價卻輸給到達價，兩者衝突嗎？

**定義與計算** · [回導讀](paths.md#path-account_audit)

分別以到達中價和指定時間窗的成交量加權均價衡量買入成本。

> 教學算例｜買在 102，到達中價 100，窗口均價 103，較前者貴 2、較後者便宜 1。

**核對方式**　均價只採同商品列入窗口的成交。

**判讀限制**　事後改選最有利的均價時間窗。

延伸查閱　[成交後價格變化的衡量](https://www.acadian-asset.com/investment-insights/equities/conflicts-of-interest-in-us-equity-order-routing) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)

<a id="note-netting_cross"></a>

## 兩個策略反向調整同一標的，成本如何歸屬？

**定義與計算** · [回導讀](paths.md#path-account_audit)

保留各策略目標量和合併後淨量，分列內部抵銷與外部成交。

> 教學算例｜甲增 8、乙減 5，原始總調整量 13，合併只增 3，節省 10 單位外部周轉。

**核對方式**　核對各策略分配後數量加總為 3。

**判讀限制**　不同市場、時間或交割條件不可直接抵銷。

延伸查閱　[成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md) · [CFA Institute 績效歸因](https://www.cfainstitute.org/sites/default/files/-/media/documents/book/rf-lit-review/2019/rflr-performance-attribution.pdf#page=17)

<a id="note-inverse_funding"></a>

## 反向合約支付的幣數為何會隨幣價變動？

**定義與計算** · [回導讀](paths.md#path-settlement_audit)

將美元面額除以結算標記價得到幣本位價值，再乘該期費率。

> 教學算例｜面額 2,000 美元，標記 20,000，費率 0.01%，付款量為 0.00001 BTC。

**核對方式**　按同一時點匯率折回 0.2 美元。

**判讀限制**　用開倉均價替代結算價會錯估幣量。

延伸查閱　[Bybit｜資金費用結算](https://www.bybit.com/en/help-center/article/Funding-fee-calculation) · [Bybit 反向合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-Inverse-Contracts)

<a id="note-settlement_index"></a>

## 交割時點的最後一筆成交一定等於交割價嗎？

**定義與計算** · [回導讀](paths.md#path-settlement_audit)

先查指定參考指數與取樣窗。以下用虛構合約的等權平均示範，實際產品應使用其公布的結算方法。

> 教學算例｜三個樣本為 99、101、100，均價 100，最後成交若為 103，兩者相差 3。

**核對方式**　查指數缺值處理與最終結算公告。

**判讀限制**　示範平均方式不可視為所有合約的交割規格。

延伸查閱　[Bybit 線性合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-USDT-Contract) · [Bybit｜清算流程與保證金模式](https://www.bybit.com/en/help-center/article/UTA-Trading-Rules-Liquidation-Process) · [CME｜比特幣期貨結算基準](https://www.cmegroup.com/education/courses/event-contracts-underlying-markets/what-are-bitcoin-futures)

<a id="note-wash_owner"></a>

## 同控制人撮合占比（Wash trading）

**定義與計算** · [回導讀](paths.md#path-integrity)

美國 CFTC 於 2021 年公布 Coinbase 處分，區分交易回報問題與前員工的洗量行為。只在有可核實控制關係時，將雙方受同一控制的成交量除以可辨識成交量。

> 計算示例｜總量1000，可辨識600，同控制量30，已辨識部分占5%，其餘400未知。

**核對方式**　逐筆按成交編號去重，另報身分覆蓋率。

**判讀限制**　帳戶同屬託管平台不代表同一受益人。

延伸查閱　[CFTC｜2021 年 Coinbase 交易回報與洗量處分](https://www.cftc.gov/PressRoom/PressReleases/8369-21) · [Cong 等｜加密市場洗量研究](https://www.nber.org/papers/w30783) · [Coinbase 撮合規則](https://docs.cdp.coinbase.com/exchange/concepts/matching-engine)

<a id="note-wash_cycle"></a>

## 往返成交與淨庫存（Round trip）

**待驗證假說** · [回導讀](paths.md#path-integrity)

在同一受益帳戶群比較買賣總量和淨部位變動，排除轉帳。

> 計算示例｜買入510、賣出490，總量1000、淨增20，淨變動僅占2%。

**核對方式**　與相同流動性條件下的造市帳戶比較。

**判讀限制**　低淨變動也可能來自正常雙邊造市。

延伸查閱　[Cong 等｜加密市場洗量研究](https://www.nber.org/papers/w30783) · [CME 逐筆委託與冰山單](https://www.cmegroup.com/articles/faqs/market-by-order-mbo.html)

<a id="note-wash_digit"></a>

## 首位數偏離（First significant digit）

**定義與計算** · [回導讀](paths.md#path-integrity)

比較正成交額首個非零數字的頻率與適用的參考分布。

> 計算示例｜若跨多個量級且適用Benford分布，首位為1的比例約30.1%，千筆約301筆。

**核對方式**　按最小金額和幣對切分後重算。

**判讀限制**　價格或數量集中在窄幅時，首位數基準不適用。

延伸查閱　[Cong 等｜加密市場洗量研究](https://www.nber.org/papers/w30783) · [Coinbase 商品交易單位](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-single-product)

<a id="note-wash_round"></a>

## 整數成交聚集（Trade size rounding）

**待驗證假說** · [回導讀](paths.md#path-integrity)

以相同下單單位定義整數格點，對照格點與相鄰數量的成交筆數。

> 計算示例｜整數格120筆，兩側各40與60筆，相對鄰格均值為2.4倍。

**核對方式**　比對交易介面預設量和數量步長。

**判讀限制**　分拆成交可能掩蓋原始委託的整數偏好。

延伸查閱　[Cong 等｜加密市場洗量研究](https://www.nber.org/papers/w30783) · [Binance Spot｜商品篩選條件](https://github.com/binance/binance-spot-api-docs/blob/master/filters.md)

<a id="note-wash_echo"></a>

## 重複成交回報（Trade deduplication）

**定義與計算** · [回導讀](paths.md#path-integrity)

以場所、商品、成交識別碼和資料版本比對兩條行情通道的交集。

> 計算示例｜通道各有80與70筆，共用60筆，聯集為90筆。

**核對方式**　檢查是否混用聚合成交與逐筆成交。

**判讀限制**　只比時間與數量可能把兩筆真實成交合併。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [Coinbase 成交方向欄位](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproducttrades)

<a id="note-wash_turn"></a>

## 異常換手與衝擊分離（Volume impact）

**待驗證假說** · [回導讀](paths.md#path-integrity)

在等長時窗以絕對報酬除以成交額，對照相近深度時段。

> 計算示例｜同為10基點變動，成交額從2百萬增至8百萬，每百萬衝擊由5降為1.25基點。

**核對方式**　分別核對深度改善與雙邊交易活動。

**判讀限制**　低衝擊可能來自流動性充足，無法單獨認定洗量。

延伸查閱　[Cong 等｜加密市場洗量研究](https://www.nber.org/papers/w30783) · [委託流與價格衝擊研究](https://arxiv.org/abs/1011.6402)

<a id="note-spoof_life"></a>

## 短壽命掛單與誘導嫌疑（Spoofing）

**待驗證假說** · [回導讀](paths.md#path-integrity)

用逐筆委託事件計算新增至撤銷的存續時間，按離最佳價距離分組。

> 計算示例｜同距離組200筆掛單中50筆在100毫秒內撤回，短撤率25%。

**核對方式**　將改價、部分成交及行情斷線另列。

**判讀限制**　短壽命不等於下單時已有撤銷意圖。

延伸查閱　[美國商品交易法第4c條｜擾亂市場行為](https://www.law.cornell.edu/uscode/text/7/6c) · [CME 逐筆委託與冰山單](https://www.cmegroup.com/articles/faqs/market-by-order-mbo.html)

<a id="note-layer_exit"></a>

## 多檔撤量同步性（Layering）

**待驗證假說** · [回導讀](paths.md#path-integrity)

追蹤同側多檔掛量消失的時間差，分解撤銷與實際成交。

> 計算示例｜三檔各減40，成交合計30，若無新增與改價，撤量為90。

**核對方式**　用事件序號核對每檔消失原因。

**判讀限制**　快照批次更新會讓分散撤單看似同步。

延伸查閱　[美國商品交易法第4c條｜擾亂市場行為](https://www.law.cornell.edu/uscode/text/7/6c) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)

<a id="note-opposite_fill"></a>

## 反側成交事件窗（Opposite-side fills）

**待驗證假說** · [回導讀](paths.md#path-integrity)

比較異常撤單前後反側成交頻率與同時段、同波動的對照窗。

> 計算示例｜事件窗40個有12個出現反側成交，對照40個有8個，相差10個百分點。

**核對方式**　確認事件窗不重疊並查有無共同控制證據。

**判讀限制**　匿名資料的時間接近無法連結兩側帳戶。

延伸查閱　[美國商品交易法第4c條｜擾亂市場行為](https://www.law.cornell.edu/uscode/text/7/6c) · [委託流與價格衝擊研究](https://arxiv.org/abs/1011.6402)

<a id="note-cancel_risk"></a>

## 觸價前撤單率（Cancellation hazard）

**定義與計算** · [回導讀](paths.md#path-integrity)

以仍在簿中且首次接近觸價的委託為母體，區分撤回與成交兩種結局。

> 計算示例｜80筆進入觀察區，16筆先撤、40筆先成交、24筆仍在簿，觀察期先撤占20%。

**核對方式**　各組使用相同的截止時間和距離。

**判讀限制**　把仍在掛單者視為永不撤單會扭曲長期估計。

延伸查閱　[CME 逐筆委託與冰山單](https://www.cmegroup.com/articles/faqs/market-by-order-mbo.html) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)

<a id="note-iceberg_link"></a>

## 原生冰山單與補量（Iceberg order）

**定義與計算** · [回導讀](paths.md#path-integrity)

依撮合場的識別碼保留規則，將同一母單可確認的多次成交加總。

> 計算示例｜最初顯示5，已連結成交5、5、3，確認成交13，超過首次顯示8。

**核對方式**　查該市場補量後是否沿用識別碼。

**判讀限制**　不同參與者在同價補單也會反覆出現深度。

延伸查閱　[CME 逐筆委託與冰山單](https://www.cmegroup.com/articles/faqs/market-by-order-mbo.html) · [Coinbase 撮合規則](https://docs.cdp.coinbase.com/exchange/concepts/matching-engine)

<a id="note-pump_clock"></a>

## 拉抬事件的公告前異動（Pump timing）

**定義與計算** · [回導讀](paths.md#path-integrity)

以可驗證的首次公開訊息為零點，分開公告前及公告後的相對漲幅。

> 計算示例｜公告前由100到120，公告後到126，兩段分別為20%與5%。

**核對方式**　核對轉發時間、原始訊息與行情時鐘。

**判讀限制**　看不到私下傳播時間，不能將公告前買方認定為知情者。

延伸查閱　[Xu 與 Livshits｜加密資產拉抬出貨研究](https://www.usenix.org/conference/usenixsecurity19/presentation/xu-jiahua) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-dump_retrace"></a>

## 拉抬後回吐比例（Pump and dump）

**定義與計算** · [回導讀](paths.md#path-integrity)

以事件前價格為基準，計算峰值至固定截止價的跌幅占先前漲幅的比例。

> 計算示例｜起點20、峰值35、截止23，回吐12÷15＝80%。

**核對方式**　峰值搜尋窗與截止時點事前固定。

**判讀限制**　沒有正向漲幅時，回吐比例缺乏可解釋的分母。

延伸查閱　[Xu 與 Livshits｜加密資產拉抬出貨研究](https://www.usenix.org/conference/usenixsecurity19/presentation/xu-jiahua) · [BIS 加密市場衝擊與散戶](https://www.bis.org/publications/bulletin-69-crypto-shocks-and-retail-losses)

<a id="note-stop_cluster"></a>

## 停損密集區的穿價事件（Stop cascade）

**待驗證假說** · [回導讀](paths.md#path-integrity)

用事前局部極值作代理，記錄穿越後主動成交與回補，對照普通價位。

> 計算示例｜前低100，最低98.5，隨後收100.2，最大穿越幅度1.5%。

**核對方式**　另查清算回報、新聞和同時段深度。

**判讀限制**　圖表不揭示未觸發的停損量，也不能證明獵殺意圖。

延伸查閱　[Coinbase 委託設定](https://docs.cdp.coinbase.com/coinbase-app/advanced-trade-apis/guides/orders) · [清算方向與資料覆蓋](../../docs/LIQUIDATION_QUALITY_CONTEXT_V0_1.md)

<a id="note-wash_incentive"></a>

## 成交獎勵與量能斷點（Volume incentives）

**待驗證假說** · [回導讀](paths.md#path-integrity)

以活動起訖為事件，對比參與商品與未參與商品的成交量變化率。

> 計算示例｜活動組增70%，對照組增25%，變化差45個百分點。

**核對方式**　檢視活動前走勢與同期費率修訂。

**判讀限制**　兩組原先趨勢不平行，無法把差額歸於激勵。

延伸查閱　[Cong 等｜加密市場洗量研究](https://www.nber.org/papers/w30783) · [Arnott 等｜回測研究流程](https://people.duke.edu/~charvey/Research/Published_Papers/G138_A_backtesting_protocol.pdf#page=2)

<a id="note-venue_timeline"></a>

## 公告至生效的資訊窗（Notice period）

**定義與計算** · [回導讀](paths.md#path-venue_change)

記錄首次可查公告、生效時間及版本修訂，分離公告前和過渡期資料。

> 計算示例｜台北週一18時公告、週三12時生效，可見過渡窗42小時。

**核對方式**　保留首次公告版本與各次展延時間。

**判讀限制**　只保存最終修訂日期會消去早期可得資訊。

延伸查閱　[Binance USDⓈ-M｜下架時間表](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Delist-Schedule) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-venue_mode"></a>

## 商品狀態與可執行性（Trading status）

**定義與計算** · [回導讀](paths.md#path-venue_change)

分開行情可讀、可新增、可撤銷及可成交四種權限，按當期規則對應狀態碼。

> 計算示例｜假設12個商品仍有報價，其中3個已暫停撮合，可撮合僅9個。

**核對方式**　比對狀態端點與有效時間內的撮合紀錄。

**判讀限制**　存在最後價格不代表當時能成交。

延伸查閱　[Binance Spot｜交易所資訊與狀態](https://github.com/binance/binance-spot-api-docs/blob/master/rest-api.md) · [Binance USDⓈ-M｜合約資訊](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Exchange-Information)

<a id="note-venue_tick"></a>

## 價格格點改版（Tick migration）

**定義與計算** · [回導讀](paths.md#path-venue_change)

以新舊最小跳動逐一檢查價格是否落在有效格點，使用十進位整數換算。

> 計算示例｜價格10.03符合0.01格點，改為0.05後距下方格點0.03。

**核對方式**　另查舊掛單會保留、調整或撤銷的公告。

**判讀限制**　不能由新單限制推論存量委託的處理方式。

延伸查閱　[Binance Spot｜商品篩選條件](https://github.com/binance/binance-spot-api-docs/blob/master/filters.md) · [Coinbase 商品交易單位](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-single-product)

<a id="note-venue_notional"></a>

## 最低名義額的參考價（Notional filter）

**定義與計算** · [回導讀](paths.md#path-venue_change)

按規格指定的平均價或參考價核對金額門檻，另記適用委託類型。

> 計算示例｜數量2，最近價5.1、參考價4.9，兩種估值10.2及9.8，分居門檻10兩側。

**核對方式**　查平均時窗及市價單適用旗標。

**判讀限制**　只用最後成交價可能錯判拒單原因。

延伸查閱　[Binance Spot｜商品篩選條件](https://github.com/binance/binance-spot-api-docs/blob/master/filters.md) · [Binance Spot｜交易所資訊與狀態](https://github.com/binance/binance-spot-api-docs/blob/master/rest-api.md)

<a id="note-venue_mult"></a>

## 合約乘數遷移（Contract multiplier）

**定義與計算** · [回導讀](paths.md#path-venue_change)

以舊張數乘舊乘數求標的數量，除以新乘數換算等量張數。

> 計算示例｜舊有30張每張0.1幣，改為每張0.25幣，等量為12張。

**核對方式**　查剩餘不足一張的現金處理方式。

**判讀限制**　反向合約若以固定美元面額表示，不能直接套幣量公式。

延伸查閱　[Binance USDⓈ-M｜合約資訊](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Exchange-Information) · [Bybit 反向合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-Inverse-Contracts)

<a id="note-venue_token"></a>

## 代幣遷移的成本基礎（Token migration）

**定義與計算** · [回導讀](paths.md#path-venue_change)

依實際兌換比例及可兌換數量重算單位成本，保留未兌換餘額。

> 計算示例｜1000舊幣總成本300，若每10舊換1新且全額兌換，新幣單位成本3。

**核對方式**　核查新舊合約地址與資格快照。

**判讀限制**　有部分失去兌換資格時，總成本不能無條件全移轉。

延伸查閱　[ERC-20 代幣標準](https://eips.ethereum.org/EIPS/eip-20) · [CoinGecko 類別與幣種識別欄位](https://docs.coingecko.com/demo/reference/coins-markets)

<a id="note-venue_cut"></a>

## 最後成交與強制交割（Forced settlement）

**定義與計算** · [回導讀](paths.md#path-venue_change)

將最後可撮合時點至指定結算時點的價格差乘線性持倉量，單列終止價差。

> 計算示例｜多方5單位，末成交102、結算98，結算相對末價影響−20。

**核對方式**　核對結算基準、費用及交易停止時間。

**判讀限制**　最後顯示的成交價不保證是交割價。

延伸查閱　[Binance USDⓈ-M｜下架時間表](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Delist-Schedule) · [CME｜比特幣期貨結算基準](https://www.cmegroup.com/education/courses/event-contracts-underlying-markets/what-are-bitcoin-futures)

<a id="note-venue_twap"></a>

## 終止計價區間（Settlement TWAP）

**定義與計算** · [回導讀](paths.md#path-venue_change)

若規則採時間加權均價，以每個有效價乘持續時間再除以總時長。

> 計算示例｜價格90維持2分鐘、105維持8分鐘，時間加權均價102。

**核對方式**　重建取樣邊界與停更期間的補值規定。

**判讀限制**　中位數分段或成交量加權制度不能沿用此算式。

延伸查閱　[CME｜比特幣期貨結算基準](https://www.cmegroup.com/education/courses/event-contracts-underlying-markets/what-are-bitcoin-futures) · [Binance USDⓈ-M｜合約資訊](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Exchange-Information)

<a id="note-venue_overlap"></a>

## 新舊商品重疊期間（Parallel listing）

**定義與計算** · [回導讀](paths.md#path-venue_change)

同一標的在遷移前後並行時，分開交易商品數與去重後的經濟標的數。

> 計算示例｜名單共51項，若有3對互不重疊的新舊映射，標的數為48。

**核對方式**　確認兩者兌換權及生效時段完全對應。

**判讀限制**　同名異幣或無兌換關係的商品不能合併。

延伸查閱　[CoinGecko 類別與幣種識別欄位](https://docs.coingecko.com/demo/reference/coins-markets) · [Binance Spot｜交易所資訊與狀態](https://github.com/binance/binance-spot-api-docs/blob/master/rest-api.md)

<a id="note-venue_credit"></a>

## 終止後待入帳款（Settlement receivable）

**定義與計算** · [回導讀](paths.md#path-venue_change)

將最終結算應收與已入帳現金拆開，按實際入帳時間更新可用資產。

> 計算示例｜結算應收180，已入帳120，尚待核對60，不重複列入可用現金。

**核對方式**　以結算識別碼配對多筆分次入帳。

**判讀限制**　若費用直接扣抵，未入帳差額不全是延遲款。

延伸查閱　[成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md) · [GIPS 績效衡量手冊](https://www.gipsstandards.org/wp-content/uploads/2021/04/gips-standards-handbook-firms.pdf)

<a id="note-etf_stale"></a>

## 幣價隔夜變動會讓 ETF 看似溢價多少？

**定義與計算** · [回導讀](paths.md#path-fund_flows)

分別以公布淨值與同時點基礎資產估值計算市價除以基準再減一，保留兩種讀數。

> 計算示例｜市價 51、昨淨值 50，表面溢價 2%。若同步估值 51.5，則約折價 0.97%。

**核對方式**　記錄基準定價時刻、基金持幣、現金與應計費用。

**判讀限制**　同步估值是估計，休市期間沒有可成交的基金即時市價。

延伸查閱　[iShares｜基金市價、淨值與折溢價](https://www.ishares.com/us/investor-education/etf-education/etf-premiums-and-discounts) · [iShares｜IBIT 股份與籃子資料](https://www.ishares.com/us/products/333011/ishares-bitcoin-trust-etf)

<a id="note-dealer_center"></a>

## 模型如何把過多庫存換成報價中心偏移？

**定義與計算** · [回導讀](paths.md#path-dealer_quotes)

在簡化庫存模型中，以中價減去庫存乘風險厭惡係數、價格變異率及剩餘時間的乘積。

> 計算示例｜中價 100、淨多 4 單位、係數 0.1、每小時變異率 2、剩半小時，中心為 99.6。

**核對方式**　確認使用價格變異率及同一時間單位，再以負庫存測試偏移方向。

**判讀限制**　波動與到單強度若隨時段改變，固定係數模型會失準。

延伸查閱　[Avellaneda 與 Stoikov｜庫存風險與報價](https://math.nyu.edu/~avellane/HighFrequencyTrading.pdf) · [Hummingbot｜庫存偏離與雙邊數量](https://hummingbot.org/strategies/v1-strategies/strategy-configs/inventory-skew/)

<a id="note-dealer_size"></a>

## 雙邊價格沒變，為何賣方掛量變多？

**待驗證假說** · [回導讀](paths.md#path-dealer_quotes)

比較庫存偏離目標前後的委託數量不平衡，買量減賣量再除以兩側合計。

> 計算示例｜買賣各 5 單位時為零，改成買 3 賣 7 後為 −40%，即使價差不變。

**核對方式**　先控制最小委託量、可用資金與價格層級，再比較成交後的調整。

**判讀限制**　不同參與人同時撤單也會產生相同的彙總形狀。

延伸查閱　[Hummingbot｜庫存偏離與雙邊數量](https://hummingbot.org/strategies/v1-strategies/strategy-configs/inventory-skew/) · [Avellaneda 與 Stoikov｜庫存風險與報價](https://math.nyu.edu/~avellane/HighFrequencyTrading.pdf)

相關紀錄　[做市庫存與深度撤離](relations.md#relations-mm_inventory)

<a id="note-dealer_hedge"></a>

## 看到的跨平台價差能留下多少避險收益？

**定義與計算** · [回導讀](paths.md#path-dealer_quotes)

以已配對數量乘當時報價差，再扣兩邊費用、匯兌與實際滑價，未配對庫存單列。

> 計算示例｜同時報價每枚差 0.80 美元，5 枚理論毛差 4 美元，費用 1.6、成交滑價 1.9，只剩 0.5 美元。

**核對方式**　以實際配對的逐筆價格核算，若已用成交價就別重扣同一筆滑價。

**判讀限制**　避險端停擺時，剩餘庫存的損失可能超過毛差。

延伸查閱　[Hummingbot｜雙市場避險](https://hummingbot.org/strategies/v1-strategies/cross-exchange-market-making/) · [Bybit｜資金費用結算](https://www.bybit.com/en/help-center/article/Funding-fee-calculation)

相關紀錄　[跨平台費率差與交易成本](reviews.md#reviews-cost_reversal)

<a id="note-auction_cross"></a>

## 試撮時哪個價位能配對最多數量？

**定義與計算** · [回導讀](paths.md#path-listing)

對每個候選價統計願付不低於該價的買量、願收不高於該價的賣量，兩者取小。

> 計算示例｜價格 9、10、11 對應累積買量 90、70、30 和賣量 20、65、100，可撮合 20、65、30，最大在 10。

**核對方式**　先驗證買量遞減、賣量遞增，再查平台對平手及價格限制的處理。

**判讀限制**　以最大量為目標的簡化試算無法取代交易所最終撮合。

延伸查閱　[Coinbase｜開盤集合競價](https://help.coinbase.com/en/exchange/trading-and-funding/what-is-auction-mode-) · [Coinbase｜交易與競價規則](https://www.coinbase.com/legal/trading_rules)

<a id="note-launch_gap"></a>

## 兩家平台上市價差從哪一刻才可比較？

**定義與計算** · [回導讀](paths.md#path-listing)

取兩家連續撮合與可入金的共同區間，轉換相同報價幣和鏈別，另列較早的單邊行情。

> 計算示例｜甲 10:00、乙 10:25 可撮合，乙 10:40 才可入金，若甲已開放轉出，共同比較最早在 10:40。

**核對方式**　檢核轉出、存款確認數及跨鏈版本是否相容。

**判讀限制**　共同開放仍有時間成本，價差不保證能成交或轉移。

延伸查閱　[Coinbase｜新資產開放交易階段](https://help.coinbase.com/en-au/coinbase/trading-and-funding/advanced-trade/new-asset-listings) · [跨鏈鎖定與釋放](https://notes.ethereum.org/%40MarioHavel/bridges)

<a id="note-wallet_delay"></a>

## 觀察到聰明錢後，還剩多少原本的漲幅？

**待驗證假說** · [回導讀](paths.md#path-wallet_follow)

從交易確認及資料服務第一次可見時刻起，按同額深度取延後可成交價，出口保持一致。

> 計算示例｜原買 10、公開後能買 12、同樣出在 13，原毛報酬 30%，延後只剩 8.33%。

**核對方式**　分解區塊等待、索引更新及報價延遲，計入兩邊費用。

**判讀限制**　回填的區塊時間早於實際收到通知的時間。

延伸查閱　[Nansen｜錢包標籤與篩選](https://docs.nansen.ai/api/smart-money) · [Nansen｜錢包損益資料定義](https://docs.nansen.ai/api/profiler/address-pnl-and-trade-performance) · [以太坊交易排序與 MEV](https://ethereum.org/developers/docs/mev/)

相關紀錄　[聰明錢名單與跟隨延遲](relations.md#relations-follow)

<a id="note-trend_trail"></a>

## 移動停損放在通道中間是什麼意思？

**定義與計算** · [回導讀](paths.md#path-uptrend)

取最近一段期間收盤的最高與最低，停損放在中間。停損只能往上移，不能往下移。

> 計算示例｜最高 120、最低 100，停損是 110。之後最高 126、最低 104，停損升到 115。再下一天算出 113，停損仍留在 115。

**核對方式**　停損用前一天收盤算好，隔天才生效。用當天收盤算當天的停損，就是偷看未來。

**判讀限制**　停損跟著通道往下調，或在同一根 K 線先算停損再假設已經出場。

延伸查閱　[九種長度趨勢做法的規則摘要](https://www.cxoadvisory.com/technical-trading/crypto-asset-trend-following-strategies/) · [唐奇安通道](../entries/indicator/donchian_channels.md)

相關紀錄　[買突破只在大漲時有效](reviews.md#reviews-rej_breakout)

<a id="note-grid_step_cost"></a>

## 每格要多寬，才不會被手續費吃掉？

**定義與計算** · [回導讀](paths.md#path-grid_rules)

用買進和賣出兩次手續費去扣每格價差。格子越密，成交越多，手續費占的比例也越高。

> 計算示例｜100 買、101 賣，單邊手續費 0.05%，淨賺約 0.90。若 100 買、100.2 賣，手續費約 0.10，吃掉一半獲利。

**核對方式**　用自己帳戶的實際費率，再加上滑價與資金費率。平台顯示的每格獲利要確認是否已扣手續費。

**判讀限制**　用掛單費率估算，實際卻常常吃單成交。

延伸查閱　[OKX｜合約網格常見問題](https://www.okx.com/en-au/help/futures-grid-bot-faq) · [派網｜全倉合約網格說明](https://intercom.help/pionex/en/articles/14616323-cross-margin-futures-grids-bot)

<a id="note-cal_expiry"></a>

## 選擇權到期價是最後一筆成交嗎？

**定義與計算** · [回導讀](paths.md#path-event_calendar)

Deribit 的到期時間是世界協調時間早上八點，到期價取前 30 分鐘的平均。台北時間是下午三點半到四點。

> 計算示例｜前 15 分鐘都在 100，後 15 分鐘都在 104，到期價是 102，不是最後的 104。

**核對方式**　對照平台公布的到期價，不用自己看到的最後價格。

**判讀限制**　把到期前的最後價格當成結算價。

延伸查閱　[Deribit｜交割指數及時間窗](https://support.deribit.com/hc/en-us/articles/29734325712413-Settlement) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-habit_no_retest"></a>

## 強勢突破不回測，等回測會錯過多少？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

CryptoCred 說大盤整後的第一段常常不給回測，強趨勢時他把橫盤當成回檔，並優先挑比比特幣強的幣。要把直接進場和等回測分開統計。

> 計算示例｜10 次真突破有 4 次回測、各賺 0.5 倍風險，6 次沒回測、各賺 2 倍。等回測共賺 2 倍，直接進場共賺 14 倍，但多吃 8 次假突破各虧 1 倍，剩 6 倍。

**核對方式**　假突破也要算進直接進場的成本。強勢的定義只用當時已知的漲幅。

**判讀限制**　只拿後來大漲的突破當例子，沒有列出同時期失敗的突破。

延伸查閱　[CryptoCred｜突破與回測 2021](https://www.youtube.com/watch?v=inqHN8q57X4) · [CryptoCred｜強趨勢文章 2023](https://en.rattibha.com/thread/1724064553015603545)

<a id="note-habit_one_side"></a>

## 單邊行情時，兩邊掛單為什麼只成交一邊？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

一篇批評指出，下跌時買單一直成交、賣單碰不到，部位就越積越多。那只是推論，沒有附測試，所以先當待驗證的風險。

> 計算示例｜下跌途中在 100、99、98、97、96 各買 1 個，平均 98。跌到 94 時共虧 20，賣單一張都沒成交。

**核對方式**　記錄每段行情買賣成交的比例，並設部位上限。用更細的 K 線確認誰先成交。

**判讀限制**　回測假設兩邊都會成交，讓部位看起來一直是零。

延伸查閱　[對 richmanbtc 教材的批評](https://web-lukes.info/articles/richmanbtc-mlbot-nanpin-problem) · [richmanbtc｜公開教學](https://qiita.com/richmanbtc/items/05916384bf9d2b1e2f35)

<a id="note-habit_late_retest"></a>

## 突破後多久才回測，會影響勝率嗎？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

CryptoCred 說好的突破會很快離開，隔很久才第一次回測的價位，比一到三小時內就回測可靠。時間和離開的距離都要先換成數字。

> 計算示例｜3 小時內就回測的 40 次中 16 次成功，是 40%。隔 24 小時以上的 25 次中 14 次成功，是 56%。

**核對方式**　沒有回來的突破也要記下來，不然會高估等回測的做法。時間分界在看資料前就固定。

**判讀限制**　只比較有回測的突破，或看完結果才選分界時間。

延伸查閱　[CryptoCred｜進場方式，影片摘要](https://www.youtube.com/watch?v=7mnz-JxhHnk) · [CryptoCred｜支撐壓力早期課程，影片摘要](https://www.youtube.com/watch?v=azB9Q_9MYsI)

<a id="note-ratio_second_break"></a>

## 第一次突破不買，等第二次突破才買，會比較好嗎？

**待驗證假說** · [回導讀](paths.md#path-ratio_plays)

Sam 對大幣的做法是從最後一段急跌的高點畫到低點。第一次站上 0.382 不買，回踩後再突破才買一半，停損在 0.236。0.786 也用同樣的方式買第二筆。

> 計算示例｜從 100 跌到 60，0.382 在 75.28，0.236 在 69.44。第二次突破 75.28 時買進，停損約虧 7.76%。

**核對方式**　他自己說以太幣只有兩次樣本，比特幣很亂，所以只能當判讀參考。沒有出現第二次突破的情況也要記下來。

**判讀限制**　只用兩次成功的例子就說有效，或沒有二次突破時改用別的買點。

延伸查閱　[2140 Sam｜2026-12-05 直播，逐字稿整理](https://youtu.be/szovDslbTLA) · [費波納契回撤](../entries/indicator/fibonacci_retracement.md)

<a id="note-shape_half_retest"></a>

## 突破先買一半，回踩守住再買另一半，划算嗎？

**待驗證假說** · [回導讀](paths.md#path-ratio_plays)

Sam 認為突破後多半會回踩，所以先買一半，守住再加。如果沒有回踩，就只有一半的部位。

> 計算示例｜100 突破買 500 元，回踩 96 再買 500 元，平均約 97.96。沒有回踩直接漲到 120，只賺 100 元，一次買滿會賺 200 元。

**核對方式**　分開統計有回踩和沒有回踩的突破，以及回踩後直接失敗的次數，再和一次買滿比較。

**判讀限制**　只算有回踩又漲上去的例子，忽略最會漲的那些通常沒有回踩。

延伸查閱　[2140 Sam｜2026-08-01 直播，逐字稿整理](https://youtu.be/Kis7TBvWkac) · [CryptoCred｜進場方式，影片摘要](https://www.youtube.com/watch?v=7mnz-JxhHnk)
