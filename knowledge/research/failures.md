# 失敗案例與失效條件

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [研究索引](index.json)

從症狀找到應查的資料。標明「專案紀錄」的數字來自既有研究，其餘為教學算例。未通過的結果維持原判。

<a id="note-hit_rate_loss"></a>

## 常常猜對，為什麼仍然虧錢？

**定義與計算** · [回導讀](paths.md#path-basics)

把方向命中、成交比例和每筆淨損益分開。依實際交易次數算平均獲利與平均損失，並核對費用是否已扣。

> 10 筆都成交，8 筆各賺 1、2 筆各虧 5，總計為 −2，尚未扣費。再加上交易成本，損益會更低。

**核對方式**　優先查看損失尾端、跳空與連續虧損。方向命中率不能代替資金曲線。

**判讀限制**　沒有損失幅度和費用資料時，僅靠命中筆數算不出期望淨利。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-cluster_loss"></a>

## 平均每筆賺錢，為什麼帳戶大幅虧損？

**既有研究結果** · [回導讀](paths.md#path-basics)

檢查訊號是否同時出現。按實際投入金額加權，依同期可用部位重建每日淨值，分開檢視沒拿到資金的機會。

> 專案紀錄｜急跌反彈的 16,914 筆交易平均約 +0.79%，按資金加權約 +0.07%，五年帳戶卻為 −65.0%。

**核對方式**　先檢查同時急跌時的資金分配與複利，再比較訊號與隨機時點。這些數字只適用於該次歷史試驗。

**判讀限制**　不能把逐筆平均當成同時投入有限本金後的五年成長率。

延伸查閱　[急跌反彈原紀錄](../../docs/STRATEGY_FEEDBACK_V0_1.md#急跌後買反彈) · [投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md)

相關紀錄　[急跌反彈與資金擁擠](reviews.md#reviews-cluster_loss) · [跌深買進在扣成本前就虧](reviews.md#reviews-rej_meanrev)

<a id="note-grid_lock"></a>

## 網格獲利，為什麼沒有通過比較？

**既有研究結果** · [回導讀](paths.md#path-basics)

將網格與同期間持有相同資產並列。查看跌出下界後，有多少資金被舊庫存占用，以及資產重新回到交易區間要多久。

> 專案紀錄｜BTC、ETH 的動態網格五年報酬 +362.0%，持有對照為 +494.2%。網格最大回撤為 74.5%。

**核對方式**　分辨已實現配對收益、庫存市值變動和基準差異。不能把同一批持倉算成多次可用本金。

**判讀限制**　不能省略持有對照與實際回撤，只引用網格正報酬。

延伸查閱　[重啟網格原紀錄](../../docs/STRATEGY_FEEDBACK_V0_1.md#會重新開始的網格) · [策略研究索引](../../docs/STRATEGY_INDEX_V0_1.md)

相關紀錄　[趨勢盤的動態網格](reviews.md#reviews-grid_lock)

<a id="note-cost_reversal"></a>

## 一般費用下獲利，成本加壓後還成立嗎？

**既有研究結果** · [回導讀](paths.md#path-basics)

固定成交時序，只改預先規定的成本情境，檢查是否由正轉負。保留交易所、結算幣別和兩腿的成交資料。

> 專案紀錄｜2023 年 8 月至 2025 年 7 月的 Binance 與 Hyperliquid 費率差研究，兩年度分別為 +10.7% 和 +1.7%，加壓後兩年合計 −0.9%。

**核對方式**　年度報酬與全期加壓結果要分開列。這筆紀錄不能當成其他交易所的證據，也不能事後降低成本門檻。

**判讀限制**　該成本結果限定原兩個場所與研究期間，不適用於其他組合。

延伸查閱　[跨市場費差檢驗設計](../../config/venue_funding_gap_plan_v0_1.json) · [策略研究索引](../../docs/STRATEGY_INDEX_V0_1.md)

相關紀錄　[跨平台費率差與交易成本](reviews.md#reviews-cost_reversal)

<a id="note-regime_decay"></a>

## 早期有效，換一段時間為什麼失效？

**既有研究結果** · [回導讀](paths.md#path-basics)

拆成每期排名能力、成交覆蓋、成本、市場方向與波動。先確認特徵分布和交易條件的變動，再決定能否解釋落差。

> 專案紀錄｜原有選幣排名模型在前 3 年都有獲利，未改版本的後 2 年卻分別為 −17.6% 及 −24.4%。這是另一套選幣研究，與限價教材分開。

**核對方式**　分年和分行情報告結果，記錄無法判明的原因。已用過的年份不能因更名而恢復為未見資料。

**判讀限制**　年份間表現改變不代表已辨識單一失效原因。

延伸查閱　[排名模型後續紀錄](../../docs/STRATEGY_FEEDBACK_V0_1.md#學習排名的第二次測試) · [策略研究索引](../../docs/STRATEGY_INDEX_V0_1.md)

相關紀錄　[選幣排名跨年度失效](reviews.md#reviews-regime_decay)

<a id="note-replay_divergence"></a>

## 同一條規則回測有利，模擬卻沒賺到，先查哪裡？

**待驗證假說** · [回導讀](paths.md#path-basics)

以決策時間和商品逐筆配對，從第一筆分歧往後查。依序比對資料可得時間、訊號、委託有效期、實際成交量與成本，避免只拿期末報酬互相比。

> 回測把 10:00 的收盤訊號當成立即成交，模擬資料在 10:02 才到。若最低點發生在 10:01，模擬單無法取得該價格。只有整根 K 線時，保留時序未知。

**核對方式**　另外統計盤整與趨勢行情的未成交比例，行情分類限用當時資訊。若資料、資金與成本無法對齊，先標示不可比較。

**判讀限制**　若兩邊原始輸入已有差異，不能先歸咎於成交模型。

延伸查閱　[成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-frozen_feed"></a>

## 價格一直沒變，是極度安靜還是行情斷線？

**待驗證假說** · [回導讀](paths.md#path-basics)

對照最後事件時間、最後接收時間、序號連續性、成交及心跳。連線仍在不保證訂閱市場有更新。資料停滯與有完整報價而無成交須分開。

> 12:00 後一直顯示 100，12:06 才收到一批舊報價。若把這六分鐘填成平盤，短期波動會被壓低，恢復時又像突然突破。

**核對方式**　保留原時點與到達時點，重播斷線、亂序及重送。缺段維持未知，重取快照後重建所需窗口，不得倒填成當時可見訊號。

**判讀限制**　停止更新與市場沒有成交需由序號或其他可用性證據分辨。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-survivor_universe"></a>

## 只拿今天還在交易的幣回測，會漏掉哪一類失敗？

**定義與計算** · [回導讀](paths.md#path-basics)

逐日重建當時已上市、可交易且符合事前流動性規則的集合。停牌、改名、換幣、下架與資料源消失分別記錄。事後才知道的存活資訊不能決定當時名單。

> 假設起初等權十幣，九枚各漲 5%，另一枚在事先定義的退出情境損失 80%。整組是 −3.5%。刪掉退出者後會變成 ＋5%。

**核對方式**　對比當時名單與現存名單，標出差異來自哪天哪一幣。下架卻沒有可靠成交價時做敏感度區間，不能一律當成零損失或完全歸零。

**判讀限制**　缺少當時可交易名單時，只能報告受限樣本。

延伸查閱　[策略研究索引](../../docs/STRATEGY_INDEX_V0_1.md) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-threshold_churn"></a>

## 策略在趨勢和盤整之間一直切換，怎麼找出代價？

**待驗證假說** · [回導讀](paths.md#path-basics)

記下每次跨過門檻的時間，另計切換後第一段、穩定段和立刻切回的結果。測試不同進出門檻或連續確認時，必須同時計入多等幾根才辨識的代價。

> 假設趨勢門檻為 25，觀測值依序 24、26、24、26、24，單一門檻產生四次切換。假設原為盤整，進入用 27、退出用 23，這段完全不切換，也可能錯過真突破。

**核對方式**　把兩組門檻都列入試驗次數。逐段比較交易成本、反應延遲與漏掉的趨勢，門檻只作示範，不能用同段資料挑完再報喜。

**判讀限制**　降低切換次數可能增加轉向延遲，不能只看少付的費用。

延伸查閱　[平均趨向指標](../entries/indicator/adx.md) · [策略生成與篩選](../../docs/STRATEGY_GENERATION_V0_1.md) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

相關紀錄　[選幣排名跨年度失效](reviews.md#reviews-regime_decay)

<a id="note-historical_forecast_gate"></a>

## Kronos 和 TimesFM 的九項歷史比較為何沒有進入組合？

**既有研究結果** · [回導讀](paths.md#path-casebook)

原計畫用 Binance USD-M 的 BTC、ETH、SOL 小時資料和最後收盤比較。兩模型各測 1、6、24 小時點預測，TimesFM 另測三個期限的區間，共九項。先看模型完整性和各幣誤差，再看組合資格。

> 專案紀錄｜九項有 0 項通過。Kronos-mini 在三個期限的失敗占比各約 13.61%，超過原上限 5%。TimesFM 點預測沒有缺報，但三個期限的整體誤差改善均為負。

**核對方式**　查原表的 POINT、RANGE、failed_share 及 ensemble。三個期限都未湊出兩個完整且能在前段勝過最後收盤的模型，未形成組合。

**判讀限制**　把 0/9 誤讀成九次價格全猜錯，或宣稱另一個輸入版本、不同時段也必定失敗。

延伸查閱　[歷史預測試驗結論](https://github.com/qookey109-pixel/crypto-autopilot/blob/e0ebcdd809aa12500ef6e48db13dc812e25578cb/research/receipts/2026-12-22-forecast-history-trial-v0-1-completion.json) · [九項預測比較原表](https://github.com/qookey109-pixel/crypto-autopilot/blob/e0ebcdd809aa12500ef6e48db13dc812e25578cb/research/receipts/2026-12-22-forecast-history-trial-v0-1-report.json) · [專案滾動預測比較設計](../../config/forecast_history_trial_v0_1.json)

相關紀錄　[時間序列模型未超過基準](reviews.md#reviews-historical_forecast_gate)

<a id="note-state_placebo"></a>

## 兩年都有正報酬，怎麼測行情標籤是否真的有用？

**既有研究結果** · [回導讀](paths.md#path-casebook)

保留相同選法，另把行情標籤錯開，檢查原本的時間對準是否提供額外資訊。同時比較持現金和單一最佳候選。這三關在原計畫分開判定。

> 專案紀錄｜依行情挑策略的兩段報酬約 ＋9.99% 和 ＋2.13%。原時間標籤只排在錯開對照的第 23.4 百分位，原門檻為第 95 百分位。

**核對方式**　核對原回執。勝過現金為真，勝過單一最佳候選和時間錯開對照皆為假。後續驗證年度未開啟。

**判讀限制**　只和現金比就宣稱辨識行情有效，或把百分位 23.4 誤填為年報酬或交易勝率。

延伸查閱　[行情標籤錯開對照回執](https://github.com/qookey109-pixel/crypto-autopilot/blob/e0ebcdd809aa12500ef6e48db13dc812e25578cb/research/receipts/2026-12-22-market-state-selection-v0-1-completion.json) · [市場狀態與對照設計](../../config/market_state_strategy_selection_plan_v0_1.json)

相關紀錄　[市場狀態切換與錯時對照](reviews.md#reviews-state_placebo)

<a id="note-rotation_control"></a>

## 強勢幣輪動兩年賺 87.2%，為何仍然不合格？

**既有研究結果** · [回導讀](paths.md#path-casebook)

這次派網研究按事前規則合併八組參數。排序比隨機選幣好，和整體帳戶的獲利是否穩定，是兩個不同假設。還要把已下架的幣納回當時的可選集合。

> 專案紀錄｜兩年合計 ＋87.2%，分年度是 ＋94.2% 與 −3.6%。加回已下市幣後，兩年各為 ＋37.1%、−31.9%。排名對照 p＝0.001，整體獲利 p＝0.154，後者門檻 0.025。

**核對方式**　核對九項檢查中沒過的三項。使用當時的名單、原權重與同一對照，保留驗證區間未開啟的狀態。延伸查閱的主動買賣量排名採另一種選幣法，兩份檢定結果應分開。

**判讀限制**　事後只留下兩年都賺的四組，或將排名檢定的 p 值移給帳戶獲利檢定。

延伸查閱　[最強幣輪動原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第十五筆真實輸入) · [選幣與隨機對照設計](../../config/coin_rotation_plan_v0_1.json) · [主動成交量排名的五年檢查](../../docs/STRATEGY_FEEDBACK_V0_1.md#第二十三筆真實輸入)

相關紀錄　[熱門幣輪動與下市偏誤](reviews.md#reviews-rotation_control) · [多空排名的獲利只來自一邊](reviews.md#reviews-rej_rank_sides)

<a id="note-model_paired_controls"></a>

## 48 個選幣評分模型，如何避免只拿冠軍說故事？

**既有研究結果** · [回導讀](paths.md#path-casebook)

第一步把每個模型與自己的對照配對，第二步看整體分布、交易次數及每年表現。原對照晚三天改選其他幣，仍沿用同一交易規則。

> 專案紀錄｜2020 年 8 月至 2023 年 7 月，48 個模型中只有 19 個勝過自己的對照。最佳模型三年 ＋23.2%，其中一年 −4.4%。最佳隨機對照卻有 ＋353.0%。

**核對方式**　分開看 24 個小時線和 24 個四小時線版本。費前獲利分別有 4 個和 19 個，費後各只剩 1 個。後續兩年未開啟。

**判讀限制**　用最好的隨機對照估計一般隨機選幣的預期收益，或把模型數當作獨立市場數。

延伸查閱　[48 個選幣模型的對照結果](../../docs/STRATEGY_FEEDBACK_V0_1.md#第二十七筆真實輸入) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

相關紀錄　[多模型挑選與隨機贏家](reviews.md#reviews-model_paired_controls)

<a id="note-retracement_placebo"></a>

## 特殊回撤比例真的優於一般比例嗎？

**既有研究結果** · [回導讀](paths.md#path-casebook)

先固定趨勢起訖、進出場時點、持有期限與成本，再用普通回撤比例當對照。這樣才能分辨效果來自等回檔，還是特定數字本身。

> 專案紀錄｜18 個斐波那契回撤候選中，沒有一個每年都獲利。三年裡有兩年平均報酬低於普通回撤比例。短線候選三年都虧損。

**核對方式**　把各年度對照差和不同持有期分開看。中線的成本高於原有獲利，不能概括成所有期間都是同一原因。

**判讀限制**　只展示一次碰到 61.8% 就反彈的圖，卻沒有同樣波段上的其他比例和失敗樣本。

延伸查閱　[一般回撤與斐波那契對照](../../docs/STRATEGY_FEEDBACK_V0_1.md#第四筆真實輸入) · [費波納契回撤](../entries/indicator/fibonacci_retracement.md)

相關紀錄　[回撤比例的特殊性](reviews.md#reviews-retracement_placebo)

<a id="note-carry_hard_gate"></a>

## 資金費率對沖十項過九項，為何不能換算成九十分？

**既有研究結果** · [回導讀](paths.md#path-casebook)

預先規定每年都要獲利時，這一條是必要條件。相對其他方法虧得少和絕對獲利是兩種標準，不能彼此替代。

> 專案紀錄｜集中在資金費率最高的幣，三年合計 ＋28.4%，最大回落 2.0%。三個年度各為 ＋25.0%、＋3.0%、−0.2%，最後一年仍比全幣對沖的 −1.8% 好。

**核對方式**　查原來十項檢查及年度表。缺少第三年單獨的費率、成本和兩腿價差分解，損失原因只能標為未確定。

**判讀限制**　事後把每年獲利改成總計獲利就算通過，或在沒有年度拆解時指定單一虧損來源。

延伸查閱　[集中收取資金費的檢查](../../docs/STRATEGY_FEEDBACK_V0_1.md#第十七筆真實輸入) · [資金費率資料規格](../../docs/SIMULATION_FUNDING_ADMISSION_V0_1.md)

相關紀錄　[高費率集中與年度虧損](reviews.md#reviews-carry_hard_gate) · [對沖挑時機輸給一直對沖](reviews.md#reviews-rej_hedge_timing)

<a id="note-time_reverse"></a>

## 提前放入未來資訊的偵錯對照

**待驗證假說** · [回導讀](paths.md#path-falsification)

隔離測試放入決策後才公開的欄位，檢查是否遭時間驗證拒絕。

> 教學算例｜10 時決策，誤用 11 時公告，提前 1 小時應被攔下。

**核對方式**　用 9 時已知欄位確認正常資料能通過。整批計算時把訊號往後移一格，仍不代表成交時點正確。用收盤算出訊號，再乘上收盤到下一個收盤的漲跌，等於假設能成交在產生訊號的那個收盤價。改用下一根開盤成交，再和逐筆回測對同一批交易，進出場時間與損益都要一致。只有目前值的欄位也不能填滿整段歷史，例如拿現在的資金費率當過去每一根的特徵。多個幣要按時間對齊，不能只取最後相同的筆數，否則缺一根就會整段錯位。

**判讀限制**　只看事件時間會漏掉晚發布資料。

延伸查閱　[外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md) · [scikit-learn 資料洩漏與前處理](https://scikit-learn.org/stable/common_pitfalls.html)

<a id="note-fork_revision"></a>

## 區塊重組後如何修正流量

**待驗證假說** · [回導讀](paths.md#path-onchain)

按區塊雜湊撤銷舊貢獻，再加新主鏈數量。

> 教學算例｜原流入 20 的區塊被流入 7 的區塊取代，修正 −13。

**核對方式**　從共同祖先重新加總比較。

**判讀限制**　只按高度去重可能保留失效交易。

延伸查閱　[以太坊交易欄位](https://ethereum.org/developers/docs/transactions/) · [Glassnode 歷史時點版本](https://docs.glassnode.com/data/point-in-time-metrics)

<a id="note-funding_estimate"></a>

## 預估費率與實際帳單

**待驗證假說** · [回導讀](paths.md#path-derivatives)

封存決策當時預估，逐期核對結算結果。

> 教學算例｜名目 30,000，多方估付 0.01%，實付 0.03%，多付 6。

**核對方式**　依離結算時間分組比較。

**判讀限制**　只存最終費率無法驗證早期預估。

延伸查閱　[派網資金費率與結算](https://www.pionex.com/blog/zh/funding-rate/) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

相關紀錄　[高費率集中與年度虧損](reviews.md#reviews-carry_hard_gate) · [對沖挑時機輸給一直對沖](reviews.md#reviews-rej_hedge_timing) · [持倉擴張與資金費率](relations.md#relations-btc_rates) · [費率升高與估計清算集中](relations.md#relations-btc_map)

<a id="note-stop_race"></a>

## 停損觸發和強平的先後

**待驗證假說** · [回導讀](paths.md#path-derivatives)

分別依觸發價、偵測時間與成交回報排序。

> 教學算例｜停損第 100 毫秒觸發，強平條件 120 毫秒成立，停損到 160 毫秒才可能成交，晚 40 毫秒。

**核對方式**　查委託是否遭拒或取消。也可以放兩層停損：離進場近的看收盤確認，較遠的固定掛在交易所，防止斷線。換掛遠的那張時，先確認新單成立再撤舊單，中間不能沒有保護。風控暫停新單時，已有部位的停損仍要照常檢查。兩層的距離還沒驗證，只等收盤確認也可能虧得比預期多。加減倉後重算停損時，多單的停損不可往下移。

**判讀限制**　分鐘高低價無法確認兩個事件的順序。

延伸查閱　[派網強制平倉機制](https://www.pionex.com/blog/zh/%E5%BC%B7%E5%88%B6%E5%B9%B3%E5%80%89/) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-book_sequence"></a>

## 增量深度的缺號檢查

**定義與計算** · [回導讀](paths.md#path-microstructure)

逐號遞增的通道發現斷號時隔離該段，以有效快照重建。

> 教學算例｜501 後跳至 504，缺 502、503 共 2 則。

**核對方式**　重建後驗證首筆變更銜接。

**判讀限制**　多商品共用序號時單一商品跳號未必漏訊。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [既有回放規則](../../src/crypto_autopilot/knowledge/rules.py)

<a id="note-depth_patch"></a>

## 深度更新是總量或差量

**定義與計算** · [回導讀](paths.md#path-microstructure)

按通道定義選擇覆寫或增減，另查零量刪檔方式。

> 教學算例｜原 7 枚，更新值 2 若代表總量，應存 2，錯加會變 9。

**核對方式**　用完整快照逐檔對照。

**判讀限制**　混用不同通道語義會累積虛假深度。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [Coinbase 撮合規則](https://docs.cdp.coinbase.com/exchange/concepts/matching-engine)

<a id="note-bar_origin"></a>

## K 線起算分鐘平移後形態還在嗎？

**待驗證假說** · [回導讀](paths.md#path-sample_audit)

從同一批細粒度資料重組不同起點的等長棒，對齊可決策時刻。

> 教學算例｜每 15 分鐘分棒，起點平移 5 分鐘，原 12 次訊號只剩 3 次在容許窗內重合，重合率 25%。

**核對方式**　列出兩組各自新增和消失的事件。

**判讀限制**　沒有完整底層資料就不能用插值重造高低價。

延伸查閱　[跨週期資料的確認時點](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/) · [Arnott 等｜回測研究流程](https://people.duke.edu/~charvey/Research/Published_Papers/G138_A_backtesting_protocol.pdf#page=2)

<a id="note-simpson_regime"></a>

## 每種行情都輸，合在一起卻贏，怎麼回事？

**待驗證假說** · [回導讀](paths.md#path-sample_audit)

分市場狀態重算條件勝率，再將兩策略標準化到同一組狀態權重。

> 教學算例｜甲在好壞行情各中 8/10、0/1，乙為 1/1、2/10，甲各組都輸，合計卻是 8/11 對 3/11。若好壞各半，重算為 40% 對 60%。

**核對方式**　先在各組內算條件勝率，再用兩組共同權重重新加總。

**判讀限制**　極小分組只能展示構成效應，無法證明真實差異。

延伸查閱　[市場狀態與對照設計](../../config/market_state_strategy_selection_plan_v0_1.json) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-bidask_bounce"></a>

## 短線反轉是否只因成交在買賣檔之間切換？

**待驗證假說** · [回導讀](paths.md#path-sample_audit)

同時計算逐筆成交報酬與同期中價報酬，分離報價不動的區間。

> 教學算例｜買賣報價固定 99 和 101，成交 99、101、99，中價始終 100。

**核對方式**　用可成交兩側重算一趟。

**判讀限制**　用成交價的往返波動當成可實現價差。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [SEC｜成交品質的比較基準](https://www.sec.gov/rules-regulations/staff-guidance/trading-markets-frequently-asked-questions/frequently-asked-questions-rule-605-regulation-nms)

<a id="note-fill_selection"></a>

## 只在不利行情成交會留下什麼特徵？

**待驗證假說** · [回導讀](paths.md#path-sample_audit)

保留所有同價委託的後續中價，按成交與否比較有向變動。

> 教學算例｜買單成交 4 次平均後跌 2，沒成交 6 次平均後漲 1，合併平均 −0.2。

**核對方式**　配對相同排隊時間和價位。

**判讀限制**　未成交組的後續走勢不是可入帳獲利。

延伸查閱　[成交模擬的兩種假設](https://note.com/btcml/n/n9f730e59848c) · [成交後價格變化的衡量](https://www.acadian-asset.com/investment-insights/equities/conflicts-of-interest-in-us-equity-order-routing)

<a id="note-stopping_bias"></a>

## 看到顯著就停，檢定會被扭曲多少？

**待驗證假說** · [回導讀](paths.md#path-sample_audit)

固定停止規則，比較只在終點看一次、獨立重試與相依的累積檢視。獨立重試時可用一減去所有試驗都沒有誤報的機率。

> 教學算例｜假設 5 次獨立零效果檢定各誤報 5%，至少一次誤報約 22.62%。

**核對方式**　重看事前停止條件與每次觀察範圍。

**判讀限制**　同一序列累積看五次不能直接套獨立公式。

延伸查閱　[Arnott 等｜回測研究流程](https://people.duke.edu/~charvey/Research/Published_Papers/G138_A_backtesting_protocol.pdf#page=2) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-regime_known"></a>

## 牛熊分段的結束日何時才知道？

**待驗證假說** · [回導讀](paths.md#path-sample_audit)

區分事後分段日和線上可辨識日，移除兩者之間無法即時知道的標籤。

> 教學算例｜低點在第 8 日，第 13 日才滿足確認條件，前推等於偷用 5 天資訊。

**核對方式**　逐日截斷資料重算當時狀態。

**判讀限制**　用整輪最高最低點替過去時刻決定狀態。

延伸查閱　[市場狀態與對照設計](../../config/market_state_strategy_selection_plan_v0_1.json) · [跨週期資料的確認時點](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/)

相關紀錄　[市場狀態切換與錯時對照](reviews.md#reviews-state_placebo)

<a id="note-data_outlier"></a>

## 唯一賺錢的一根尖刺能否真的成交？

**待驗證假說** · [回導讀](paths.md#path-sample_audit)

追查同一場所的成交、深度與最小數量，並列保留與不採用該筆的結果。

> 教學算例｜尖刺成交 0.01 枚，假設整筆 5 枚都能賣在高點，要求數量為該成交的 500 倍。

**核對方式**　確認報價來源與當時有效委託。

**判讀限制**　另一家交易所出現同價不代表原場所可成交。

延伸查閱　[外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)

<a id="note-crash_feedback"></a>

## 1987 年股災提醒我們，按跌幅調整避險會帶來什麼回饋風險？

**待驗證假說** · [回導讀](paths.md#path-stress_audit)

將每一輪價格下跌後新增的機械賣量，對照該輪仍可承接的買量。

> 教學算例｜首輪需賣 80、可承接 100，次輪需賣 90、只剩 60，次輪缺口 30。

**核對方式**　區分首次衝擊與後續被迫調整。

**判讀限制**　示例無法證明單一策略造成整場股災。

延伸查閱　[聯準會歷史資料｜1987 股災](https://www.federalreservehistory.org/essays/stock-market-crash-of-1987) · [委託流與價格衝擊研究](https://arxiv.org/abs/1011.6402)

<a id="note-cross_pair_leak"></a>

## 同一時刻不同幣種可以隨機分到訓練與測試嗎？

**定義與計算** · [回導讀](paths.md#path-ensemble_audit)

對未來市場預測按整個決策時刻切分，同時檢查共享市場特徵與標籤期間。

> 教學算例｜同分鐘 50 種幣，若 40 種未來報酬已拿去訓練，另 10 種就不再模擬當刻未知的市場。

**核對方式**　檢查跨幣特徵時間戳與各折標籤末端。

**判讀限制**　若問題是同時點缺值插補，應另定任務與可見資料。

延伸查閱　[scikit-learn 資料洩漏與前處理](https://scikit-learn.org/stable/common_pitfalls.html) · [時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)

<a id="note-train_serve_skew"></a>

## 離線回放正常，線上模型異常，如何查兩端輸入尺度？

**定義與計算** · [回導讀](paths.md#path-ensemble_audit)

用同一時刻的原始輸入逐欄對照訓練和服務端計算值，先查單位與缺值。

> 教學算例｜漲幅 2% 在訓練端存 0.02、服務端存 2，尺度差 100 倍。

**核對方式**　以同一資料快照核對欄位順序、單位、缺值和轉換前後值。

**判讀限制**　不同市場或不同時間的樣本不能直接逐欄相減。

延伸查閱　[Google｜模型上線前後的資料差異](https://developers.google.com/machine-learning/guides/rules-of-ml/) · [Google｜資料與預測監測](https://developers.google.com/machine-learning/crash-course/production-ml-systems/monitoring)

<a id="note-prediction_collapse"></a>

## 模型每次都回應，怎麼發現預測已退化成常數？

**待驗證假說** · [回導讀](paths.md#path-ensemble_audit)

按版本記錄預測值的分散程度、獨特值數與輸入變化，另列預設回傳。

> 教學算例｜500 次都回傳 0.5，輸出變異數為 0，但原始特徵有 320 組不同組合。

**核對方式**　查快取鍵、缺值分支與顯示精度。

**判讀限制**　四捨五入後相同不能證明原始分數沒有變化。

延伸查閱　[Google｜資料與預測監測](https://developers.google.com/machine-learning/crash-course/production-ml-systems/monitoring) · [Google｜模型上線前後的資料差異](https://developers.google.com/machine-learning/guides/rules-of-ml/)

<a id="note-selective_labels"></a>

## 只在採納模型建議後才有標籤會產生什麼偏誤？

**待驗證假說** · [回導讀](paths.md#path-ensemble_audit)

區分所有時點可觀察的方向標籤與僅成交後才知道的實際交易結果。

> 教學算例｜100 次預測有 15 次採納，15 筆有紀錄的成交成本無法代表其他 85 筆。

**核對方式**　比較全樣本方向表現與採納樣本成交表現。

**判讀限制**　未採納部位的真實滑價無法從行情直接還原。

延伸查閱　[Google｜模型上線前後的資料差異](https://developers.google.com/machine-learning/guides/rules-of-ml/) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-grid_reset_cost"></a>

## 突破後重新開網格，風險會歸零嗎？

**待驗證假說** · [回導讀](paths.md#path-grid_rules)

論文的做法是漲破上緣就收回本金重開，跌破下緣就留著幣，用賺到的錢再開一個。這樣會一直累積跌下來的庫存。

> 計算示例｜連續三次跌破，每次整體少 6%，剩下 0.94 的三次方，總共虧 16.94%。

**核對方式**　把每次重開前留下的庫存和虧損都算進同一個帳戶。專案的動態網格五年輸給一直持有，不再換格距重測。

**判讀限制**　每次重開都當成新的帳戶，前一次的虧損不見了。

延伸查閱　[動態網格論文｜arXiv](https://arxiv.org/html/2506.11921v1) · [重啟網格原紀錄](../../docs/STRATEGY_FEEDBACK_V0_1.md#會重新開始的網格)

<a id="note-list_short_tail"></a>

## 多數新幣會跌，為什麼放空還是會虧？

**待驗證假說** · [回導讀](paths.md#path-launch_unlock)

跌幅最多是一倍，漲幅沒有上限。所以多數幣下跌時，少數暴漲的幣仍可能吃掉全部獲利。專案測過這個做法，有一年就是這樣虧損，結果不合格。

> 計算示例｜放空十個幣，每個金額相同。九個跌 40%，一個漲 400%，總共是 3.6 減 4，平均每個虧 4%。

**核對方式**　同時看平均、中位數和最大單筆虧損。這個做法在已測的年份不再換持有天數重測。

**判讀限制**　只報下跌比例，沒有列出漲最多的幾個幣。

延伸查閱　[放空剛上市新幣的專案檢查](../../docs/STRATEGY_FEEDBACK_V0_1.md#放空剛上市的新幣) · [RockawayX｜2024 年上市後價格](https://rockawayx.com/insights/bullish-or-bearish-what-really-happens-when-tokens-list-on-a-cex)

相關紀錄　[放空新幣敗給少數暴漲](reviews.md#reviews-rej_new_short) · [上市前漲幅與放空風險](relations.md#relations-listing_tail)

<a id="note-rej_breakout"></a>

## 買突破的做法，為什麼只有大漲那年賺錢？

**既有研究結果** · [回導讀](paths.md#path-rejected_ideas)

把日線突破、趨勢線突破和放量突破放在一起看。三種都只做多，成績要和同期一直持有比較。

> 專案紀錄｜日線突破三年是 +0.97%、−0.13%、−0.43%。放量突破是 +5.54%、−0.53%、−0.18%。趨勢線突破三年都賺，但合計只有 1.21%。

**核對方式**　第一年全部幣種平均買進持有賺 557%。查原報告的兩項運氣檢定，三種都沒過。

**判讀限制**　把趨勢線突破的三年獲利當成有效，忽略隨機進場約有一半至少一樣好。

延伸查閱　[較早年度日線突破原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第八筆真實輸入) · [日線趨勢線突破原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第九筆真實輸入) · [較早年度放量突破原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第十二筆真實輸入)

相關紀錄　[買突破只在大漲時有效](reviews.md#reviews-rej_breakout)

<a id="note-rej_meanrev"></a>

## 跌深就買，為什麼多數在付手續費前就虧了？

**既有研究結果** · [回導讀](paths.md#path-rejected_ideas)

比較扣成本前後的結果。如果扣成本前就虧，降低手續費也救不回來。

> 專案紀錄｜派網 320 個幣種的均值回歸，4 小時線 12 個候選兩年都虧損，4 小時與日線所有候選在扣成本前就虧損。RSI 回升的 4 小時版本也是兩年都虧。

**核對方式**　三個大幣的早期測試同樣三年都虧。每個版本的適用幣種和週期要分開寫。

**判讀限制**　把跌深反彈的漂亮圖例當成反證，沒有算同條件失敗的次數。

延伸查閱　[派網 320 個幣種原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第六筆真實輸入) · [突破與均值回歸原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第二筆真實輸入) · [第一批自動策略原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第十一筆真實輸入)

相關紀錄　[跌深買進在扣成本前就虧](reviews.md#reviews-rej_meanrev)

<a id="note-rej_rank_sides"></a>

## 買強幣、空弱幣，賺的到底是哪一邊？

**既有研究結果** · [回導讀](paths.md#path-rejected_ideas)

把做多和放空的成績拆開看。避險有效只表示大盤影響小，不表示選幣有用。

> 專案紀錄｜依漲幅排名三年是 +39.8%、−9.3%、−18.2%，放空那邊三年都虧。依資金費率排名是 +87.4%、+1.6%、−2.7%，放空那邊也是三年都虧。

**核對方式**　依漲幅排名沒有明顯贏過隨機選幣，依資金費率排名有贏，但整體獲利還不能排除運氣。

**判讀限制**　只看合計獲利，沒發現幾乎都來自 2020 年 8 月到 2021 年 7 月。

延伸查閱　[多強空弱原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第十六筆真實輸入) · [資金費率排名原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第十九筆真實輸入)

相關紀錄　[多空排名的獲利只來自一邊](reviews.md#reviews-rej_rank_sides)

<a id="note-rej_trend_nine"></a>

## 合併九種長度的趨勢，為什麼還是不合格？

**既有研究結果** · [回導讀](paths.md#path-rejected_ideas)

同時看每年獲利、進出場時機和最大回落。少虧和賺錢是兩件事。

> 專案紀錄｜三年是 +15.4%、−2.5%、−4.3%，合計 +7.8%，最大回落 11.0%。同樣部位一直持有的最大回落是 32.3%。

**核對方式**　九種長度單獨看也都只有第一年獲利，所以問題不在挑哪一種長度。

**判讀限制**　引用論文的好成績時，沒有放上這份結果。

延伸查閱　[九種長度趨勢原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第十八筆真實輸入) · [合併九種長度趨勢的專案檢查](../../docs/STRATEGY_FEEDBACK_V0_1.md#合併九種長度的趨勢)

相關紀錄　[九種長度合併後仍只在大漲時賺](reviews.md#reviews-rej_trend_nine) · [趨勢合併與專案結果](relations.md#relations-trend_tested)

<a id="note-rej_new_short"></a>

## 放空新幣五年賺 187.7%，為什麼不合格？

**既有研究結果** · [回導讀](paths.md#path-rejected_ideas)

看中位數、平均數和單日最大虧損。多數新幣下跌時，少數暴漲的幣仍會造成大虧。

> 專案紀錄｜五年有四年獲利，第四年虧 7.3%。那一年新幣 14 天漲跌的中位數是 −10.5%，平均卻是 +6.0%。最差一天虧 16.8%。

**核對方式**　兩項運氣檢定是 0.013 和 0.025，門檻是 0.0045。來源研究也看過其中四年半的資料。

**判讀限制**　只用合計獲利說它有效，沒有提到門檻和單日虧損。

延伸查閱　[放空新幣原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第二十二筆真實輸入) · [放空剛上市新幣的專案檢查](../../docs/STRATEGY_FEEDBACK_V0_1.md#放空剛上市的新幣)

相關紀錄　[放空新幣敗給少數暴漲](reviews.md#reviews-rej_new_short)

<a id="note-rej_quiet"></a>

## 冷清時的漲跌隔天會反轉嗎？

**既有研究結果** · [回導讀](paths.md#path-rejected_ideas)

先看扣成本前有沒有獲利，再看每天換新部位要付多少成本。

> 專案紀錄｜五年每年都虧 57% 到 68%，合計 −99.2%。一年換手約 602 倍，扣成本前也虧 25.2 個百分點。

**核對方式**　999 次隨機選幣約有 70% 至少一樣好，代表排名沒有用。

**判讀限制**　把虧損全部怪給手續費。

延伸查閱　[冷清漲跌反轉原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第二十六筆真實輸入) · [策略研究索引](../../docs/STRATEGY_INDEX_V0_1.md)

相關紀錄　[冷清漲跌反轉每年都虧](reviews.md#reviews-rej_quiet)

<a id="note-rej_false_break"></a>

## 假突破後放空，比一般放空好，為什麼仍然不合格？

**既有研究結果** · [回導讀](paths.md#path-rejected_ideas)

贏過對照組只表示少虧。還要看自己是不是每年都賺錢。

> 專案紀錄｜4 小時線兩年報酬的中位數是 −1.07% 和 −1.33%，扣成本前就沒有獲利。日線是 +0.03% 和 −0.21%。

**核對方式**　同一次測試的區間網格也沒有贏過只買一次的對照組。

**判讀限制**　把少虧寫成有效，或把做空的問題全部歸給成本。

延伸查閱　[假突破放空與網格原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第十三筆真實輸入) · [區間網格原研究](../../docs/CHANNEL_2140_METHODS_RESEARCH_V0_1.md)

相關紀錄　[假突破放空只是少虧](reviews.md#reviews-rej_false_break) · [乾淨假突破與舊測試](relations.md#relations-false_break_tested)

<a id="note-rej_hedge_timing"></a>

## 挑時機做資金費率對沖，為什麼輸給一直對沖？

**既有研究結果** · [回導讀](paths.md#path-rejected_ideas)

有獲利還不夠，要看挑時機有沒有比最簡單的做法多賺。

> 專案紀錄｜兩年合計 +5.13%，一直對沖的對照是 +6.31%。第一年 +4.23%，第二年只剩 +0.87%。

**核對方式**　九項檢查過了八項。對照組事先只用來比較，不能看到結果後改成候選。

**判讀限制**　只說過了八項，沒有說沒過的是最重要的比較。

延伸查閱　[資金費率對沖原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第十筆真實輸入) · [資金費率資料規格](../../docs/SIMULATION_FUNDING_ADMISSION_V0_1.md)

相關紀錄　[對沖挑時機輸給一直對沖](reviews.md#reviews-rej_hedge_timing)

<a id="note-rej_peak"></a>

## 最佳參數很賺，旁邊的參數卻守不住，代表什麼？

**既有研究結果** · [回導讀](paths.md#path-rejected_ideas)

把最佳參數往旁邊移一格，成績就掉很多，多半是剛好碰到，不是穩定的做法。

> 專案紀錄｜長線趨勢的最佳候選三年賺 4.0%、3.3%、3.7%，3 個相鄰參數都沒撐住。派網日線突破 12 個候選有 11 個兩年都賺，最佳那個同樣沒守住。

**核對方式**　MACD 轉折和動能的版本也卡在同一關。看整片參數，不只看第一名。

**判讀限制**　把最佳參數單獨拿出來當推薦設定。

延伸查閱　[趨勢追蹤原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第一筆真實輸入) · [派網 320 個幣種原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第六筆真實輸入) · [第二批自動策略原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第十四筆真實輸入)

相關紀錄　[單一最佳參數守不住](reviews.md#reviews-rej_peak)

<a id="note-rej_one_coin"></a>

## 只用一個幣反覆調參數，問題出在哪裡？

**既有研究結果** · [回導讀](paths.md#path-rejected_ideas)

固定分段檢查，每一段都要成立。單一幣種的樣本少，試得越多越容易碰巧。

> 專案紀錄｜ZEC 第三版 64 組參數在最差的一段沒有一組獲利。ZEC 的 MACD 測試選出 24 組，確認時也沒有一組獲利。一百個幣的方向模型換了門檻，仍沒有一個在四段都有效。

**核對方式**　查原回執。這些結果只限當時的幣種、週期和成本。

**判讀限制**　挑出最好的一段來說明策略有效。

延伸查閱　[ZEC 第三版開發結果](https://github.com/qookey109-pixel/crypto-autopilot/blob/6321a096/research/receipts/2026-09-21-zec-v0-3-development-completion-v0-1.json) · [ZEC 的 MACD 測試結果](https://github.com/qookey109-pixel/crypto-autopilot/blob/6321a096/research/receipts/2026-09-18-bitget-macd-zec-binance-vision-read-only-completion-v0-2.json) · [一百個幣方向模型的門檻測試](https://github.com/qookey109-pixel/crypto-autopilot/blob/6321a096/research/receipts/2026-09-15-core100-threshold-sweep-replay-run-34936331199.json)

相關紀錄　[單一幣種反覆調整](reviews.md#reviews-rej_one_coin)

<a id="rejected"></a>

## 查回既有未通過紀錄

以下由原規則的證據欄位產生。部分只測過其中一個方向或近似規則，請點開查看測試範圍。這些連結不增加條目數。

- [趨勢線突破](../entries/chart_pattern/trendline_break.md)
- [布林帶收縮突破](../entries/strategy/bollinger_squeeze.md)
- [通道突破（唐奇安）](../entries/strategy/channel_breakout.md)
- [均線趨勢跟隨](../entries/strategy/ema_trend_cross.md)
- [假突破反向](../entries/strategy/failed_breakout.md)
- [MACD 穿越訊號線](../entries/strategy/macd_signal_cross.md)
- [動量](../entries/strategy/momentum.md)
- [區間邊緣反彈](../entries/strategy/range_bounce.md)
- [RSI 超賣回升](../entries/strategy/rsi_reversal.md)
- [趨勢回檔](../entries/strategy/trend_pullback.md)
- [趨勢線反轉加 RSI](../entries/strategy/trendline_reversal.md)
- [放量上漲](../entries/strategy/volume_thrust.md)
- [急跌回歸（Z 分數）](../entries/strategy/zscore_reversion.md)
