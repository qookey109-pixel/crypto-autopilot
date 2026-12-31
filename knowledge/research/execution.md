# 交易執行與成交模擬

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [研究索引](index.json)

逐步重建委託、成交、撤單與費用。以下為比較用假設，不會變更專案的模擬成交設定。

<a id="note-limit_life"></a>

## 價格碰到限價就算成交嗎？

**定義與計算** · [回導讀](paths.md#path-basics)

把限價和高低價換成整數跳動單位。教材用收盤價上下各半個 ATR、至少一跳作為距離。買單看下一根低點是否嚴格低於掛價，賣單看高點是否嚴格高於掛價。

> 收盤 10,100、ATR 為 200、一跳為 1。買單 10,000，低點 10,000 只算碰價，9,999 才符合這個簡化條件。未穿價時，可到期撤單，也可在下一次收盤重新報價。

**核對方式**　兩種期限要分開記錄。反覆改價時，每次只拿先前已知的報價比較下一根，留下第一筆符合條件的價格與等待時間。沒有排隊資料時仍無法確認真實成交。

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

> 買一單位 10,000、賣 10,030，兩邊各收 0.05%。費用為 5 加 5.015，淨賺 19.985。若額外持有成本為 22，最終淨損 2.015。

**核對方式**　區分模型的雙邊費率近似與逐筆帳務。用當時有效的費率檢驗成本上升後，原先的正值能否保留。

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
