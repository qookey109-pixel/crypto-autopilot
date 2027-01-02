# 市場結構與事件分析

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [研究索引](index.json)

同一段走勢可以有不同的解釋。把交易日界線、觀察時點、分母和資料來源寫清楚。

<a id="note-session_reclaim"></a>

## 跌破昨低後收復，與掃過最近低點有何不同？

**定義與計算** · [回導讀](paths.md#path-basics)

先固定交易日切點，再取前一個完整交易日的高低與當日開盤。分開記錄是否越過昨高或昨低、何時收回，以及何時越過日開價。現有流動性掃單條目用前 20 根，不一定是前一天。

> 若採 UTC 零時切日，台灣時間 08:00 換日。昨低 99、今日開盤 101。盤中到 98 後收 100，只收復昨低，還沒站回開盤。下一根收 102 才滿足第二個條件。

**核對方式**　前日不完整就標記資料不足。對稱檢查突破昨高後跌回的情形，保留後續再破極值的失效樣本。

**判讀限制**　交易日分界不同會改變昨高昨低，不能將兩種事件合在一起計數。

延伸查閱　[流動性掃單](../entries/chart_pattern/liquidity_sweep.md) · [日樞軸點](../entries/indicator/daily_pivots.md) · [假突破反向](../entries/strategy/failed_breakout.md)

<a id="note-volume_location"></a>

## 箱體邊緣放量後，價格留在哪一側？

**待驗證假說** · [回導讀](paths.md#path-basics)

先用事前已知的箱體上下界，計算收盤在箱體中的相對位置。量能只和先前已收盤的成交量比較，再追蹤下一段價格是否回到區間。

> 箱體 100 到 110，最高到 112。收 109 的相對位置為 0.9，收 111 則為 1.1。即使兩者的量都是參考量的兩倍，收盤位置也不同。

**核對方式**　上下界相同或參考量為零時不計比率。若需要下一根確認，須將判斷時間推遲，不能事後回填。

**判讀限制**　如果區間邊界在放量後重新畫過，就失去了事前可辨識的參考。

延伸查閱　[矩形（箱型）](../entries/chart_pattern/rectangle.md) · [相對成交量](../entries/indicator/relative_volume.md) · [區間邊緣反彈](../entries/strategy/range_bounce.md)

<a id="note-unlock_supply"></a>

## 解鎖量會使可流通供給增加多少？

**定義與計算** · [回導讀](paths.md#path-basics)

保留公告發布、資料收到、原定及實際解鎖時間。分開計算解鎖量占原流通量的比例與完全稀釋估值（FDV）。記錄採用的總供給或最大供給口徑，另查歸屬限制與接收方。

> 以最大供給 1 億、流通 2,000 萬、幣價 2 計，FDV 為 2 億，流通市值為 4,000 萬。若解鎖 100 萬，相當於原流通量 5%，這批代幣未必都會出售。

**核對方式**　區分解鎖、轉入交易所與實際成交。公告延期保留兩個版本。缺少當時的流通資料，不能用今日數量回推。

**判讀限制**　尚未流通的代幣解鎖後可能繼續留在原地址。

延伸查閱　[解鎖量與流通量](https://coinmarketcap.com/academy/article/coinmarketcap-adds-new-metrics-to-empower-user-decisions) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-sentiment_clock"></a>

## 如何驗證情緒變化是否早於價格？

**待驗證假說** · [回導讀](paths.md#path-basics)

先固定訊息來源、語言、觀察窗與去重方式，再依可取得時間分桶。區分原文、轉貼與更正，分別檢查事件後相對基準的表現。

> 同一則消息轉貼 30 次，按事件來源只算一次。公告在 08:58 發出，系統在 09:03 收到，09:00 的快照不能使用它。

**核對方式**　一併保存無消息和互相衝突的樣本。來源中斷應標示缺值，不能解讀成情緒中立。

**判讀限制**　若消息首發時間只能靠事後截圖推定，不能宣稱情緒領先。

延伸查閱　[外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-carry_legs"></a>

## 期現價差和永續資金費要怎麼分帳？

**定義與計算** · [回導讀](paths.md#path-basics)

相同計價幣且等量的線性部位，買現貨、賣期貨的毛價差損益等於進場基差減退出基差，基差定義為期貨減現貨。永續合約再逐次記錄有正負號的實際資金費收付。

> 現貨 100、合約 103，退出時兩者為 104 和 105。現貨賺 4、合約虧 2，每單位合計賺 2。若是永續且期間淨付 0.6、其他成本 0.5，最後剩 0.9。

**核對方式**　對齊合約乘數、成交數量、結算時間和費率方向。單邊未成交、保證金不足、費率反轉或基差擴大都可能使假設失效。

**判讀限制**　名目未對齊或一腿未成交時，價差以外還有方向損益。

延伸查閱　[資金費率資料規格](../../docs/SIMULATION_FUNDING_ADMISSION_V0_1.md) · [策略研究索引](../../docs/STRATEGY_INDEX_V0_1.md) · [跨市場費差檢驗設計](../../config/venue_funding_gap_plan_v0_1.json)

相關紀錄　[高費率集中與年度虧損](reviews.md#reviews-carry_hard_gate)

<a id="note-regime_axes"></a>

## 走勢有方向，波動就一定大嗎？

**定義與計算** · [回導讀](paths.md#path-basics)

把方向和波動拆開。以過去 20 根淨變動除以每根絕對變動之和，得到帶正負號的方向效率。另把 ATR 除以收盤，與同幣同週期先前的分位數比較。路徑長度為零或暖機不足就留空。

> 同樣從 100 走到 104，逐根絕對變動合計 5 或 40，方向效率分別為 0.8 和 0.1。若前者的標準化 ATR 也低，便是低波動緩漲，不能直接歸為盤整。

**核對方式**　固定回看窗和分組門檻後再觀察未來。把趨勢、區間、轉換期各自拆成高低波動組，保留每組樣本量及跨組次數。

**判讀限制**　低方向性仍可能伴隨大幅來回震盪，不能當成低風險。

延伸查閱　[效率比](../entries/indicator/efficiency_ratio.md) · [標準化波幅](../entries/indicator/natr.md) · [平均趨向指標](../entries/indicator/adx.md)

<a id="note-open_contracts"></a>

## 價格和未平倉量一起上升，能判斷誰在加碼嗎？

**定義與計算** · [回導讀](paths.md#path-basics)

未平倉量 OI 計未結清的合約，每一對多空只算一次。先分清張數、標的數量和名目金額，標明線性或反向合約及乘數。價格與張數上升只能描述擴倉背景，無法單獨辨認哪方主動。

> 線性合約每張代表 1 枚，未平倉 100 張。價格由 50 升到 60，名目金額從 5,000 變 6,000，張數完全沒變。換成 110 張才是張數增加一成。

**核對方式**　將價格漲跌與張數增減交叉分組，配對現貨成交、主動方向和資金費率。到期換月或更改乘數時先拆段。

**判讀限制**　合約乘數或到期月份變更時，張數跳動不一定來自新增曝險。

延伸查閱　[未平倉量的計算](https://www.cmegroup.com/education/courses/introduction-to-futures/open-interest.html) · [資金費率資料規格](../../docs/SIMULATION_FUNDING_ADMISSION_V0_1.md)

相關紀錄　[2021-05-19　交易所流入與槓桿回落](cases.md#cases-may_flush) · [BTC 上漲與合約擴張](relations.md#relations-btc_price) · [持倉擴張與資金費率](relations.md#relations-btc_rates)

<a id="note-account_ratio"></a>

## 多空帳戶比為 3，代表多方資金是三倍嗎？

**定義與計算** · [回導讀](paths.md#path-basics)

先看統計母體和分母。帳戶比按淨多、淨空帳戶數計算，持倉比則按曝險量。大戶子集、全體帳戶、單一交易所的數字不能混用。

> 某子集中 75 個淨多帳戶各持 1 張，25 個淨空帳戶各持 4 張。帳戶比為 3，持倉量比只有 75 ÷ 100＝0.75。其他對手可在子集外。

**核對方式**　固定合約、群體、取樣間隔與統計時點，同列兩種比值。空方分母為零時標記缺值。不能用這兩個比值還原全市場資金流向。

**判讀限制**　帳戶大小懸殊時，人數優勢無法推導名目優勢。

延伸查閱　[帳戶數與持倉量的統計口徑](https://developers.binance.com/zh-CN/docs/catalog/core-trading-derivatives-trading-coin-m-futures/api/rest-api/market-data) · [未平倉量的計算](https://www.cmegroup.com/education/courses/introduction-to-futures/open-interest.html)

<a id="note-forced_side"></a>

## 清算資料裡的 SELL 是誰被平倉？

**定義與計算** · [回導讀](paths.md#path-basics)

先看欄位描述的是平倉委託或被清算的原持倉。若資料源明訂為平倉委託，賣出平多，買入平空。若已是持倉方向，不可再反轉一次。僅有 BUY 或 SELL 時保留未知。

> 某來源只保留時間窗內末筆。兩筆名目金額 10 萬與 30 萬的清算，快照只有 30 萬。它可作觀察下限，不能當成該段完整的 40 萬。

**核對方式**　核對交易所、合約、覆蓋方式、事件與可用時間。分開完整流、抽樣快照和斷線區間。未收到訊息的空窗不能直接填零。

**判讀限制**　欄位若指強平委託方向，就不能直接當成被平倉者的原持倉方向。

延伸查閱　[清算方向與資料覆蓋](../../docs/LIQUIDATION_QUALITY_CONTEXT_V0_1.md) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-exchange_wallet"></a>

## 大筆轉入交易所，怎麼排除內部搬移？

**待驗證假說** · [回導讀](paths.md#path-basics)

按當時已知的地址標籤聚合實體，只計穿越實體邊界的轉帳。外部流入減外部流出是估計淨流入。流入後是否成交仍需另一份證據。

> 同一交易所冷錢包向熱錢包移動 900 枚，外部存入 120 枚、提走 80 枚。已識別內部轉帳時，淨流入為 40 枚。當時若冷錢包未知，估計可能高出 900 枚。

**核對方式**　保存鏈、交易識別碼、地址歸屬版本與首次發布時間。分別重算當時版與後來修訂版，避免用後來補齊的標籤美化舊訊號。

**判讀限制**　地址歸屬不明時，無從判定轉入者是否真的改變資產控制權。

延伸查閱　[交易所錢包標籤與修訂](https://docs.glassnode.com/further-information/exchange-data-transparency-notice) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-bridge_flow"></a>

## 跨鏈鎖倉和鑄造要算幾次資金流？

**定義與計算** · [回導讀](paths.md#path-basics)

先識別跨鏈機制。對一比一鎖定與鑄造的橋，以來源鏈事件、訊息識別碼及目的鏈事件配對。分開報告鏈別流入和跨鏈合計，待確認、退款與手續費另列。

> A 鏈鎖住 100 枚，B 鏈發出對應的 100 枚。B 鏈可見 100 枚流入，不能宣稱跨鏈新增 200 枚財富。B 鏈尚未確認時，只能記待完成。

**核對方式**　檢查資產映射、精度、最終確認及重複訊息。流動性池轉移或銷毀再鑄造需另定口徑，不套用鎖倉模型。

**判讀限制**　同步機制未確認時，不應直接把兩鏈供給差解讀成資產流失。

延伸查閱　[跨鏈鎖定與釋放](https://notes.ethereum.org/%40MarioHavel/bridges) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-cross_asset_clock"></a>

## BTC、美元和美股沒有同時交易，怎麼比較連動？

**定義與計算** · [回導讀](paths.md#path-basics)

固定每條序列對應的商品、幣別與交易時段。用共同可得的相鄰截止點計算報酬，另存各來源的報價年齡。美元指數與穩定幣價格分欄，日曆含休市與夏令時間。

> 若美股週五收盤後休市，BTC 到週日已漲 4%，不能把週末拆成兩筆美股報酬為零的配對。可將兩者都對齊週五與下一個交易日收盤，週末 BTC 另列。

**核對方式**　分別比較同時、領先及落後一期的相關，事前固定窗口並列出配對數。用遇休市就排除的版本複查，相關不等於因果。

**判讀限制**　休市沿用的舊報價會產生人為零報酬與錯誤領先關係。

延伸查閱　[外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md) · [跨週期資料的確認時點](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/)

<a id="note-relative_pair"></a>

## ETH 漲了，怎麼知道是跟著 BTC 還是相對走強？

**定義與計算** · [回導讀](paths.md#path-basics)

同交易所、同報價幣、同起訖時點下，以 (1＋ETH 報酬) ÷ (1＋BTC 報酬) − 1 算相對報酬。另用過去窗口估計 ETH 對 BTC 的敏感度，兩者回答不同問題。圖卡原本拿個股比大盤和產業，看 5、10、20、60 日。改成比 BTC 和同類幣是本專案的調整。

> ETH 漲 8%，BTC 漲 10%，相對報酬為 1.08 ÷ 1.10 − 1，約 −1.82%。若預先估得敏感度 0.7 且截距設零，簡化殘差卻是正 1 個百分點。

**核對方式**　核對直接 ETH/BTC 與同時點換算價。拆分高波動和低波動期間，檢查敏感度穩定性。報價不同步或基準變動太小時先標記。BTC 漲而某幣不漲，可列為弱勢候選，待驗證。只用來挑幣，不單獨當買賣訊號。專案測過的最強幣輪動和買強空弱都不合格。

**判讀限制**　基準幣同時大跌時，比值上升仍可能伴隨美元損失。

延伸查閱　[投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md) · [相對強度比值](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/price-relative-relative-strength) · [選幣與隨機對照設計](../../config/coin_rotation_plan_v0_1.json) · [最強幣輪動原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第十五筆真實輸入) · [相對強弱圖卡（社群整理，無回測）](https://www.threads.com/@ken680124/post/DhoO12LD9UD)

<a id="note-inventory_proxy"></a>

## 低檔成交量暴增，足以稱為吸籌嗎？

**待驗證假說** · [回導讀](paths.md#path-participants)

將低檔區間先固定。分別記在支撐附近成交的數量、收盤在全棒中的位置 (收盤−最低) ÷ (最高−最低)，以及後續回測的下行幅度。吸籌只是可供檢驗的解釋。

> 兩根量同為平常三倍，高低同為 104、96。收 103 的位置是 87.5%，收 97 只有 12.5%。前者收回的幅度較大，仍可能是回補空單。

**核對方式**　用相同波動、距前低相同的樣本，比較下一次到同區的成交量和跌幅。若高低相等，位置留空。

**判讀限制**　僅憑高成交量就推算某個帳戶的淨買入量，或把事件之後才知道的支撐畫回去。

延伸查閱　[威科夫的量價事件與階段](https://chartschool.stockcharts.com/table-of-contents/market-analysis/wyckoff-analysis-articles/the-wyckoff-method-a-tutorial) · [K 內位置（IBS）](../entries/indicator/internal_bar_strength.md) · [相對成交量](../entries/indicator/relative_volume.md)

<a id="note-shakeout_retest"></a>

## 洗盤假說需要哪一次回測才有辨別力？

**待驗證假說** · [回導讀](paths.md#path-participants)

把首次跌出區間、收復、下一次回測三件事分開計時。事前固定回測容許帶和期限，另組收錄跌破後直接續跌的案例。

> 支撐為 50，第一次低點 48、收 51，量 1,200。第二次最低 49.8、收 50.6，量 500。回測量為前次約 42%，兩次跌穿幅度也不同。

**核對方式**　比較同時段正常量及回測後的最低收盤。期限內沒有回測就記未觀察，不當成守穩。

**判讀限制**　第二次已連續收在支撐下方，卻仍以第一次反彈判斷洗盤完成。

延伸查閱　[威科夫的量價事件與階段](https://chartschool.stockcharts.com/table-of-contents/market-analysis/wyckoff-analysis-articles/the-wyckoff-method-a-tutorial) · [流動性掃單](../entries/chart_pattern/liquidity_sweep.md) · [假突破反向](../entries/strategy/failed_breakout.md)

<a id="note-markup_participation"></a>

## 急拉是多個市場共同上移，還是單一場所的短暫價差？

**待驗證假說** · [回導讀](paths.md#path-participants)

把同資產的現貨與永續換成相同報價單位，在同一可觀察時點比較中間價。記錄價差峰值、持續時間、哪個市場先動及價差縮小的方式。

> 最初兩地都是 100。甲漲到 106，乙只到 101，甲對乙溢價約 4.95%。若最後都到 101，收斂主要來自甲回落，和乙跟漲到 106 意義不同。

**核對方式**　取每個場所最新有效買賣價並核對深度。對齊匯率、合約乘數、延遲和資料到達順序，保留同步與不同步兩份結果。

**判讀限制**　乙的報價已停滯，或其中一側報的是指數價，不能據此認定有人拉抬。

延伸查閱　[外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [未平倉量的計算](https://www.cmegroup.com/education/courses/introduction-to-futures/open-interest.html)

<a id="note-distribution_recovery"></a>

## 高位反覆放量卻漲不動，怎麼區分派發與再整理？

**待驗證假說** · [回導讀](paths.md#path-participants)

比較每次碰到同一阻力後的收盤、回落深度和回到阻力所需根數。再整理也可能換手放量，需看價格能否重新被區間上方接受。

> 阻力 120。連續三次回落到 118、115、111，重返阻力花 2、5 根，第三次在預設 8 根內未返回。最後一次只能記超時。

**核對方式**　在等長窗口對照每次回落的振幅與量。把突破後持續留在 120 上方的反例也列入。

**判讀限制**　阻力隨事後高點移動，或只看賣壓而未記錄價格能否重新站回。

延伸查閱　[威科夫的量價事件與階段](https://chartschool.stockcharts.com/table-of-contents/market-analysis/wyckoff-analysis-articles/the-wyckoff-method-a-tutorial) · [矩形（箱型）](../entries/chart_pattern/rectangle.md) · [成交量分佈](../entries/indicator/volume_profile.md)

<a id="note-swing_bos"></a>

## 突破前高何時才標為順勢 BOS？

**定義與計算** · [回導讀](paths.md#path-structure)

BOS 是結構突破。先用已知的高低點確立上升結構，再要求收盤越過上一個已確認的波段高點。下跌結構鏡像處理。這裡採收盤版，盤中影線另記。

> 高點 105、110，低點 99、103。下一根最高 111、收 109 僅刺穿。後一根收 112 才在這個尺度確認向上 BOS。

**核對方式**　記錄波段所在的時間和實際確認時間。需右側兩根確認時，第 10 根高點最快第 12 根收完才可引用。

**判讀限制**　尚未確立原趨勢，或在確認前就將未來才知道的波段當突破線。

延伸查閱　[LuxAlgo 的結構突破慣例](https://www.luxalgo.com/library/concept/break-of-structure/) · [威廉分形](../entries/indicator/fractals.md) · [波段轉折延伸](../entries/strategy/pivot_extension.md)

<a id="note-choch_protected_low"></a>

## CHoCH 跌破的低點為什麼不能事後任選？

**定義與計算** · [回導讀](paths.md#path-structure)

CHoCH 是結構首次轉向的警訊。本例把突破前高之前最後一個已確認的回檔低點當作保護低點。首次反向收破該低點才記結構改變，後續是否建立下降結構另判。

> 回落到 103 後推過 110，升至 115。短線在 111 有小低點，收 109 只是內部走弱。若收 102，才破壞原先 103 的保護位。

**核對方式**　鎖定保護位更新的時機。另記第一次破壞後是盤整、重返上升還是形成更低的高低點。

**判讀限制**　把第一次反向破線直接當成下降趨勢完成，或用同一根還沒確認的低點重設門檻。

延伸查閱　[LuxAlgo 的結構轉向慣例](https://www.luxalgo.com/library/concept/change-of-character/) · [LuxAlgo 的結構突破慣例](https://www.luxalgo.com/library/concept/break-of-structure/) · [之字線](../entries/indicator/zigzag.md)

<a id="note-nested_pivots"></a>

## 同一張圖為何同時出現內部轉弱和外部續強？

**定義與計算** · [回導讀](paths.md#path-structure)

在同一批 K 線分別用短、長轉折窗口建立兩組序列。每個高低點保存尺度、價格、形成及確認時間。兩側各取 k 根時，判讀至少延後 k 根。

> 同一個第 20 根低點，短尺度 k＝2 到第 22 根可確認，長尺度 k＝5 最早到第 25 根。第 23 根下破可能使它永遠不成為長尺度低點。

**核對方式**　用只到第 23 根的資料重算，長尺度不應已出現該低點。另處理同價極值的歸屬。

**判讀限制**　短、長尺度共用同一串事後轉折，或將同一根突破算成兩次獨立證據。

延伸查閱　[LuxAlgo 的結構突破慣例](https://www.luxalgo.com/library/concept/break-of-structure/) · [LuxAlgo 的結構轉向慣例](https://www.luxalgo.com/library/concept/change-of-character/) · [威廉分形](../entries/indicator/fractals.md)

<a id="note-equal_extremes"></a>

## 等高點附近一定藏有停損單嗎？

**待驗證假說** · [回導讀](paths.md#path-structure)

以事前容差把多個已確認高點合併成價帶，只記錄可能引起關注的位置。再分別記錄刺穿後收回、越過後留在外側和完全沒有觸及。

> 最小跳動 0.1，容許兩檔。100.0 與 100.2 可歸同區。若以首點為準，100.4 不應靠第二點接力被併進去。

**核對方式**　比較等高點和相同波動、相同距離的一般高點。沒有委託明細時，不能從 K 線推算潛在停損總量。

**判讀限制**　逐點放寬容差直到涵蓋事後高點，或把流動性誘導當作已查證的行為。

延伸查閱　[雙頂（M 頭）](../entries/chart_pattern/double_top.md) · [流動性掃單](../entries/chart_pattern/liquidity_sweep.md) · [CME 逐筆委託與冰山單](https://www.cmegroup.com/articles/faqs/market-by-order-mbo.html)

<a id="note-absorption_location"></a>

## 主動買量明顯占優，價格為何仍停在原位？

**待驗證假說** · [回導讀](paths.md#path-flow)

把一段主動買賣淨額換成相同名目單位，再量中間價移動的跳數及上方可見深度。大量主動買進卻推不動價格，列為被動賣方吸收的候選。

> 兩個一分鐘窗口的 Delta 都是 ＋500 枚。甲的中間價只升 1 檔，乙升 8 檔。若甲起始深度也是乙的八倍，單靠價格不動難以區分深度與補量。

**核對方式**　選擇起始深度、價差和波動接近的對照，核對逐筆撮合後是否補量，並記下後續脫離價位的方向。

**判讀限制**　用成交量差代替包含新增、撤單的委託流失衡，或由一個窗口直接斷言反轉。

延伸查閱　[委託流與價格衝擊研究](https://arxiv.org/abs/1011.6402) · [CME 逐筆委託與冰山單](https://www.cmegroup.com/articles/faqs/market-by-order-mbo.html) · [成交量足跡圖的計算](https://www.tradingview.com/support/solutions/43000726164-volume-footprint-charts-a-complete-guide/)

<a id="note-exhaustion_vs_absorption"></a>

## 怎麼區分追價力竭與被動吸收？

**待驗證假說** · [回導讀](paths.md#path-flow)

比較相鄰兩段推進在相同時間內的主動成交量、創高幅度和回落。量減且推進縮短支持力竭解釋，量不減但推進受限才需追查供給。

> 兩次上攻分別多走 6 檔、1 檔。若主動買量從 600 降為 110，和從 600 升到 900，對第二次推進受限的解釋不同。

**核對方式**　使用相同長度的窗口和相同價格刻度，對照總成交量、買量占比、掛單變化與下一段回測。

**判讀限制**　交易暫停或場內深度突然改變，使前後窗口不可比。低成交量也可能來自資料缺口。

延伸查閱　[成交量足跡圖的計算](https://www.tradingview.com/support/solutions/43000726164-volume-footprint-charts-a-complete-guide/) · [CME 逐筆委託與冰山單](https://www.cmegroup.com/articles/faqs/market-by-order-mbo.html)

<a id="note-sector_overlap"></a>

## 同一枚幣同時屬於 AI 和基礎建設，板塊報酬怎麼避免重算？

**定義與計算** · [回導讀](paths.md#path-rotation)

用跨期一致的資產識別碼建成員表。獨立觀察板塊時可以重疊，彙總全市場貢獻時則採唯一主分類或按權重拆分。同一幣的歸屬權重加總須為一。

> 某幣占整體 12%，同時屬兩類。若各分一半，兩類各占 6%。該幣漲 10%，兩類各貢獻 0.6 個百分點，總貢獻為 1.2 個百分點。

**核對方式**　保存分類生效及取得時間，比較主分類和等分法。改名、換鏈或包裝資產需先確認經濟曝險是否重疊。

**判讀限制**　拿今天的熱門分類套回去年，或把重疊板塊市值加總當作全市場。

延伸查閱　[CoinGecko 類別與幣種識別欄位](https://docs.coingecko.com/demo/reference/coins-markets) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md) · [投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md)

<a id="note-leader_concentration"></a>

## 板塊漲幅第一，領漲的是整體還是單一權值幣？

**定義與計算** · [回導讀](paths.md#path-rotation)

用上期已知權重算板塊報酬，再算等權平均、中位數、上漲家數和剔除最大權重後的報酬。權值貢獻為期初權重乘個別報酬。

> 四幣權重 70%、10%、10%、10%，回報 ＋20%、−2%、−3%、−5%。加權漲 13%，等權漲 2.5%，但只有一枚上漲。剔除首幣後等權約 −3.33%。

**核對方式**　核對權重合計、是否有缺價及首幣排序是否用期初資料。相同規則套到每個板塊。

**判讀限制**　剔除最大幣後板塊轉負，卻仍把原報酬解釋成全面輪動。

延伸查閱　[CoinGecko 類別與幣種識別欄位](https://docs.coingecko.com/demo/reference/coins-markets) · [投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md) · [市場廣度指標](https://chartschool.stockcharts.com/table-of-contents/market-indicators/introduction-to-market-indicators)

<a id="note-wy_range_seed"></a>

## 如何用賣出高潮與自動反彈建立第一個候選區間？

**待驗證假說** · [回導讀](paths.md#path-wyckoff)

跌勢中先標記賣壓集中、振幅擴張後收回的賣出高潮候選 SC。其後自動反彈 AR 的已確認高點形成上界參考。只有 SC 時還不能知道區間高度。

> 低點 80 的放量棒收 86，之後反彈到 96。若高點再等兩根才確認，80 至 96 的候選區間只能從確認後開始用。

**核對方式**　保存每一次邊界調整的時間和依據。若反彈尚未確認就再破低，舊低點只保留為事件。

**判讀限制**　看到整段底部之後，回頭挑最低與最高價當成更早就知道的兩條線。

延伸查閱　[威科夫的量價事件與階段](https://chartschool.stockcharts.com/table-of-contents/market-analysis/wyckoff-analysis-articles/the-wyckoff-method-a-tutorial) · [平均真實波幅](../entries/indicator/atr.md)

<a id="note-wy_secondary_test"></a>

## 二次測試 ST 和單純再碰一次支撐差在哪？

**待驗證假說** · [回導讀](paths.md#path-wyckoff)

以賣出高潮為參考，比較回到相同區域時的成交量、整棒高低差、收盤位置和下破幅度。縮量縮幅、收盤離低點較遠，可作供給減弱的候選。

> SC 的量 2,000、振幅 12，再測時量 800、振幅 3。量為前次 40%，幅度為 25%。若再測收在低點，仍需另外記錄這個不利條件。

**核對方式**　以同一交易所、週期和時段的正常量校正，檢查支撐之後是否仍在。

**判讀限制**　回測恰逢資料缺段或交易暫停，將低量誤當賣壓消失。

延伸查閱　[威科夫的量價事件與階段](https://chartschool.stockcharts.com/table-of-contents/market-analysis/wyckoff-analysis-articles/the-wyckoff-method-a-tutorial) · [相對成交量](../entries/indicator/relative_volume.md)

<a id="note-wy_spring_sequence"></a>

## 有掃過前低就能叫 Spring 嗎？

**待驗證假說** · [回導讀](paths.md#path-wyckoff)

Spring 要放回先前已建立的區間和累積假說中。分別記錄探出下界、重返區間及後續測試。即使沒有 Spring，也可另外觀察區間向上離開的路徑。

> 同樣跌到 89 再收 92。若先有 90 至 105 區間和多次測試，可列 Spring 候選。持續下跌中只有上一根低點 90，缺少這段背景。

**核對方式**　在形成前凍結區間，將只有單棒掃低和有區間背景者分組，比較後續重新跌回下方的比例。

**判讀限制**　把所有跌破後收回都算成已確認的累積尾聲，或只保留後來上漲的例子。

延伸查閱　[威科夫的量價事件與階段](https://chartschool.stockcharts.com/table-of-contents/market-analysis/wyckoff-analysis-articles/the-wyckoff-method-a-tutorial) · [流動性掃單](../entries/chart_pattern/liquidity_sweep.md)

<a id="note-wy_sos_lps"></a>

## 強勢訊號 SOS 出現後，如何找出最後支撐點 LPS 候選？

**待驗證假說** · [回導讀](paths.md#path-wyckoff)

先記突破阻力時能否擴大振幅並收在高位，再看後續回踩是否縮量、幅度減小且能守住突破區。LPS 是對回踩的描述，不能在突破當下預先標好。

> 區間上緣 120，突破棒收 125、量 1,800、振幅 8。三根後回踩 120.5，收 122、量 600、振幅 3，量降為三分之一。

**核對方式**　分別統計沒有回踩、回踩守住及收回區間深處三種情況。未回踩者不能算入 LPS 成功率。

**判讀限制**　回踩放量跌回舊箱體，仍用第一次突破的強勢訊號解釋後續。

延伸查閱　[威科夫的量價事件與階段](https://chartschool.stockcharts.com/table-of-contents/market-analysis/wyckoff-analysis-articles/the-wyckoff-method-a-tutorial) · [通道突破（唐奇安）](../entries/strategy/channel_breakout.md)

<a id="note-wy_distribution_upthrust"></a>

## 高位假突破 UT 和派發末期的 UTAD 如何區分？

**待驗證假說** · [回導讀](paths.md#path-wyckoff)

先描述上破阻力又回來的 UT。只有在先前上漲、區間派發線索與後續轉弱事件都有紀錄時，才另外討論較晚期的 UTAD 解釋。不要把後續結果回寫成當根已知。

> 壓力 140，最高 144、收 138。此時只記上破失敗。往後若反彈無法重返 140，又跌破支撐，派發解釋才多一項支持。

**核對方式**　保留首次穿越時間和後續判讀時間。比較重新收在 140 上方並延續的反例。

**判讀限制**　沒有前段區間與後續證據，僅憑一根長上影宣稱派發結束。

延伸查閱　[威科夫的量價事件與階段](https://chartschool.stockcharts.com/table-of-contents/market-analysis/wyckoff-analysis-articles/the-wyckoff-method-a-tutorial) · [假突破反向](../entries/strategy/failed_breakout.md)

相關紀錄　[假突破放空只是少虧](reviews.md#reviews-rej_false_break)

<a id="note-wy_sow_lpsy"></a>

## 弱勢訊號 SOW 後的反彈，何時較像最後供給點 LPSY？

**待驗證假說** · [回導讀](paths.md#path-wyckoff)

先記接近或跌破區間下緣時的下行幅度與量能，再觀察反彈能否收回下緣。若反彈狹窄、進展有限且再度轉弱，可標為 LPSY 候選，與直接持續下跌分開。

> 支撐 75，放量跌至 69。回升到 74 又收 72，只收復原先 6 元落差中的 3 元。若下一段重返 78，需重查原解釋。

**核對方式**　固定回升觀察窗，分開比較最高價與實際收盤收回比例。另列沒有反彈的路徑。

**判讀限制**　只看盤中回升最高點而忽略收盤已重新站穩舊區間，或視每次小反彈為同一事件。

延伸查閱　[威科夫的量價事件與階段](https://chartschool.stockcharts.com/table-of-contents/market-analysis/wyckoff-analysis-articles/the-wyckoff-method-a-tutorial) · [矩形（箱型）](../entries/chart_pattern/rectangle.md)

<a id="note-breadth_universe"></a>

## 同一批幣為什麼會算出兩個不同的上漲比例？

**定義與計算** · [回導讀](paths.md#path-breadth)

先把可比較的幣分成上漲、下跌、平盤、缺報。上漲占有效樣本的比例包含平盤，只有上漲與下跌作分母則是有變動者中的上漲比例。缺報另外計算。

> 名單 100 枚，45 漲、35 跌、10 平、10 缺。含平盤是 45 ÷ 90＝50%，排除平盤為 45 ÷ 80＝56.25%。資料覆蓋率 90%。

**核對方式**　記錄本期及前期都可得的價格，說明是否排除穩定幣、重複映射和停牌。若完全沒有有效標的，比例留空。

**判讀限制**　把沒有報價當成平盤，或更換分母後繼續套同一條判讀門檻。

延伸查閱　[市場廣度指標](https://chartschool.stockcharts.com/table-of-contents/market-indicators/introduction-to-market-indicators) · [漲跌家數淨比例](https://chartschool.stockcharts.com/table-of-contents/index-and-market-indicator-catalog/stockcharts-ad-percent) · [CoinGecko 類別與幣種識別欄位](https://docs.coingecko.com/demo/reference/coins-markets)

<a id="note-advance_decline_path"></a>

## 漲跌家數線會怎麼受到幣種數量成長影響？

**定義與計算** · [回導讀](paths.md#path-breadth)

每期淨上漲家數等於上漲數減下跌數，累加得到騰落線。若幣池大幅改變，另計每期淨上漲家數除有效幣數的百分比，避免混淆規模和強度。

> 第一期 60 漲、40 跌，第二期 110 漲、90 跌。兩期淨上漲都是 20，從零起算騰落線到 40，標準化後卻從 20% 降為 10%。

**核對方式**　將原始和標準化版本並列，再用固定交集幣池檢查方向是否一致。

**判讀限制**　忽略大量新上市標的使母體翻倍，直接用絕對家數宣稱市場力道維持不變。

延伸查閱　[漲跌家數淨比例](https://chartschool.stockcharts.com/table-of-contents/index-and-market-indicator-catalog/stockcharts-ad-percent) · [市場廣度指標](https://chartschool.stockcharts.com/table-of-contents/market-indicators/introduction-to-market-indicators)

<a id="note-above_average_matrix"></a>

## 短期廣度回升，中期廣度仍弱代表什麼？

**定義與計算** · [回導讀](paths.md#path-breadth)

同一時間以能計算長短兩條均線的共同幣池為分母。分別計算收盤嚴格高於各均線的比例，再將標的分為同在上方、僅短期、僅長期與同在下方。

> 80 枚中有 56 枚高於 20 日線、24 枚高於 100 日線，其中 20 枚兩者都高於。只有短期的 36 枚，只有長期的 4 枚，兩者都低於或等於的 20 枚。

**核對方式**　四組必須加總為 80，日後重算各組轉移比例。短期有 70% 站上，中期只有 30%，仍要看中期是否跟進。

**判讀限制**　20 日分母納入大量新幣，100 日卻排除新幣，直接拿兩個比例相減解讀。

延伸查閱　[價格在均線之上的比例](https://chartschool.stockcharts.com/table-of-contents/market-indicators/percent-above-moving-average) · [簡單移動平均](../entries/indicator/sma.md)

<a id="note-high_low_denominators"></a>

## 創新高比率很高，為什麼仍可能只有少數幣在漲？

**定義與計算** · [回導讀](paths.md#path-breadth)

這裡用嚴格超過前 N 根最高收盤或低於最低收盤定義新高與新低。用新高數除新高加新低，看極值中的方向。另以新高減新低除全體有效幣數，看普及程度。

> 200 枚中有 9 枚創新高、1 枚創新低。新高占極值的 90%，淨新高占整體僅 4%。若兩邊都是零，前一比率無法定義。

**核對方式**　固定窗口、是否包含當根和同價處理。列出創高幣是否集中在同一板塊。

**判讀限制**　只報 90% 而不列 10 枚的極值分母，或把剛上市兩天的高價當成一年新高。

延伸查閱　[新高與新低的淨比例](https://chartschool.stockcharts.com/table-of-contents/index-and-market-indicator-catalog/stockcharts-high-low-percent) · [市場廣度指標](https://chartschool.stockcharts.com/table-of-contents/market-indicators/introduction-to-market-indicators)

<a id="note-breadth_volume_split"></a>

## 多數幣上漲，但成交金額集中在下跌幣，怎麼解讀？

**待驗證假說** · [回導讀](paths.md#path-breadth)

按各幣相對前收的漲跌方向，彙總本期共同報價單位的成交金額。用上漲幣金額減下跌幣金額，再除兩者合計，和等權漲跌家數並列。

> 60 枚漲、40 枚跌。上漲幣成交 2 億，下跌幣 8 億，金額差比例為 −60%，家數差比例卻為 ＋20%。

**核對方式**　排除最大成交幣再算一次。這是按幣的漲跌分組，不是把每筆成交分成主動買賣。

**判讀限制**　跨幣直接相加未換算的枚數，或把負值當成市場淨流出 6 億。

延伸查閱　[市場廣度指標](https://chartschool.stockcharts.com/table-of-contents/market-indicators/introduction-to-market-indicators) · [CoinGecko 類別與幣種識別欄位](https://docs.coingecko.com/demo/reference/coins-markets) · [Coinbase 成交方向欄位](https://docs.cdp.coinbase.com/exchange/reference/exchangerestapi_getproducttrades)

<a id="note-implied_realized_vol"></a>

## 隱含波動率 IV 和已實現波動率如何對齊？

**定義與計算** · [回導讀](paths.md#path-options)

IV 是用模型從選擇權價格反推的波動參數。實現波動率可用等距對數報酬的標準差乘年化因子估計。先固定日數慣例，再區分當下可見的歷史波動與日後才知道的實現波動。

> 採全年 365 天並以日資料計算。日標準差 3% 對應年化約 57.31%。若同時觀察到一個月 IV 為 65%，兩者相差約 7.69 個波動率百分點。

**核對方式**　事先鎖定到期日、年化和採樣方式。若要評估預報，事後再取未來相同期限的實現波動，不能把它當成當下輸入。

**判讀限制**　把過去一個月的實現值當成未來一個月已知答案，或把 IV 差額直接當收益。

延伸查閱　[OIC 波動率與選擇權價格](https://www.optionseducation.org/advancedconcepts/volatility-the-greeks) · [CME 波動率的時間尺度](https://www.cmegroup.com/education/courses/introduction-to-options/discover-options-volatility) · [標準差](../entries/indicator/standard_deviation.md)

<a id="note-risk_reversal_sign"></a>

## 25 Delta 偏斜正負號相反，哪份報告有錯？

**定義與計算** · [回導讀](paths.md#path-options)

先對齊標的、到期、報價時點與 Delta 定義。本例用Delta 絕對值約 0.25 的買權 IV 減賣權 IV 作風險逆轉 RR。若資料源採相反順序，先轉成同一符號。

> 買權 IV 58%，賣權 IV 66%。依本例 RR＝−8 個波動率百分點，反過來報就是 ＋8。兩者描述同一組價格。

**核對方式**　保存買權與賣權兩個原始讀數，另存所用插值方法。分辨偏斜變化來自哪一側。

**判讀限制**　混用不同月份或一側的過期報價，或把避險需求直接翻譯成幣價必跌。

延伸查閱　[CME 波動率偏斜口徑](https://www.cmegroup.com/education/courses/introduction-to-cvol/introduction-to-cvol-skew) · [BTC 選擇權偏斜案例](https://insights.deribit.com/market-research/explaining-skew-when-considering-btc-at-36000-usd/) · [OIC 選擇權敏感度](https://www.optionseducation.org/advancedconcepts/understanding-options-greeks)

<a id="note-option_curve"></a>

## 近月 IV 比遠月高，能把兩個百分比直接相減當成遠期波動嗎？

**定義與計算** · [回導讀](paths.md#path-options)

以同一時間、相同價內外程度（例如兩者都取價平 ATM）的年化 IV 建立簡化的總變異量 σ²T。兩到期總變異之差除以時間差再開根號，可作期間波動率近似，僅適用於可比較的報價。

> 7 天 IV 80%，28 天 IV 60%。第 7 至 28 天的近似值為 √[(0.60²×28−0.80²×7) ÷ 21]，約 51.64%。

**核對方式**　核對實際到期時間、遠期價格與履約價插值。若推得負變異，先查資料品質和假設，標記無法估計。

**判讀限制**　把兩個 ATM 單點當成整張波動率曲面，或在分子為負時取絕對值硬算。

延伸查閱　[CME 波動率的時間尺度](https://www.cmegroup.com/education/courses/introduction-to-options/discover-options-volatility) · [OIC 波動率與選擇權價格](https://www.optionseducation.org/advancedconcepts/volatility-the-greeks) · [BTC 選擇權偏斜案例](https://insights.deribit.com/market-research/explaining-skew-when-considering-btc-at-36000-usd/)

<a id="note-pcr_denominators"></a>

## 賣買權比率 PCR 上升，新增的都是看空部位嗎？

**定義與計算** · [回導讀](paths.md#path-options)

分開計算本期賣權成交口數除買權成交口數，以及同時點賣權未平倉量除買權未平倉量。前者記活動，後者記仍未結清的合約，兩者都要先對齊合約範圍。

> 成交賣權 900、買權 600，成交 PCR＝1.5。未平倉賣權 800、買權 1,000，未平倉 PCR＝0.8。可能包含平倉、避險或組合交易。

**核對方式**　按到期和履約價重列分子與分母。檢查買權量是否異常少，分母為零時不計比率。

**判讀限制**　看不到發起方與開平倉資訊卻把買賣雙方成交解釋為新增看空押注。

延伸查閱　[Cboe 賣買權比率與成交流](https://www.cboe.com/insights/posts/how-early-exercise-order-flow-impacts-equity-option-put-call-ratios) · [未平倉量的計算](https://www.cmegroup.com/education/courses/introduction-to-futures/open-interest.html)

<a id="note-inflation_surprise"></a>

## CPI 高於前月卻低於預期，意外值該怎麼算？

**定義與計算** · [回導讀](paths.md#path-macro)

同一指標、同一季調口徑、同一月增或年增基準下，意外值＝首次公布值−公布前鎖定的市場共識。另列和前期的變動。總體與核心 CPI 分開，來源未提供共識就留空。

> 假設上期月增 0.1%，市場預期 0.3%，實際 0.2%。相對上期增加 0.1 個百分點，相對預期卻低 0.1 個百分點。

**核對方式**　核對公告版本、季節調整、觀察月份及共識快照時間。跨指標比較可用先前意外值的標準差縮放，分母為零時停算。

**判讀限制**　用年增率去減月增預期，或拿公告後更新的數字當成事前共識。

延伸查閱　[美國勞工統計局 CPI 技術說明](https://www.bls.gov/cpi/technical-notes/) · [消費者物價季節調整](https://www.bls.gov/cpi/seasonal-adjustment/) · [消息的意外成分與反應](https://www.federalreserve.gov/econres/ifdp/the-reaction-of-exchange-rates-and-interest-rates-to-news-releases.htm)

<a id="note-payroll_revision"></a>

## 非農新增就業超預期，為何還要看前兩個月修正？

**定義與計算** · [回導讀](paths.md#path-macro)

將本月非農就業人數變化的初值和預期相比，前期修正另列。失業率來自家戶調查，和機構調查的工作數量採不同母體，不能直接互換。

> 假設本月新增 22 萬，預期 18 萬，意外為 ＋4 萬。前兩個月各下修 3 萬與 2 萬，修正合計 −5 萬。把兩者合計得 −1 萬只是自訂摘要。

**核對方式**　先重建前一期當時發布的數字，和此次連同修正一起發布的數列比較。保存初值、修正與家戶調查三列。

**判讀限制**　將自訂摘要冒充官方本月新增就業，或把失業率方向不同當成資料一定錯誤。

延伸查閱　[美國就業報告兩項調查](https://www.bls.gov/web/empsit/ces_cps_trends.htm) · [非農就業與資料修訂](https://www.bls.gov/bls/empsitquickguide.htm) · [ALFRED 歷次發布資料](https://fred.stlouisfed.org/docs/api/fred/alfred.html)

<a id="note-rate_expectation"></a>

## 同樣宣布降息一碼，怎麼衡量已被市場預期的部分？

**定義與計算** · [回導讀](paths.md#path-macro)

先固定會前的機率快照，將每種利率變動的基點數乘其機率後加總。實際決策減加權平均得到簡化的政策意外。利率目標區間要始終比較同一端或同一中點。

> 若市場隱含降 25 基點機率 80%、不變 20%，加權變動 −20 基點。實際降 25，簡化意外為 −5 基點。若維持不變，意外為 ＋20 基點。

**核對方式**　保存快照、會議日期和推算方式。期貨隱含機率受模型假設影響，聲明中的未來路徑也能改變市場價格。

**判讀限制**　取會後的即時機率計算會前意外，或將 −5 基點機械換算成 BTC 漲幅。

延伸查閱　[FedWatch 與期貨隱含機率](https://www.cmegroup.com/markets/interest-rates/cme-fedwatch-tool.html) · [聯準會決策與會議紀錄](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) · [聯準會的總體消息研究](https://www.federalreserve.gov/econres/feds/how-markets-process-macro-news-the-importance-of-investor-attention.htm)

<a id="note-change_output"></a>

## 比特幣找零與實際支付

**定義與計算** · [回導讀](paths.md#path-onchain)

單一付款的總輸入扣已辨識找零與礦工費。

> 教學算例｜輸入 100 BTC，找零 90，費用 0.001，支付 9.999 BTC。

**核對方式**　核對輸入等於輸出加費用。

**判讀限制**　多方交易無法只憑金額判定找零。

延伸查閱　[Bitcoin 交易輸入與輸出](https://developer.bitcoin.org/devguide/transactions.html) · [Glassnode 交易與實體統計](https://docs.glassnode.com/basic-api/endpoints/transactions)

<a id="note-utxo_split"></a>

## 拆分未花費輸出與持有人數

**定義與計算** · [回導讀](paths.md#path-onchain)

分開計算花掉的輸出、新建輸出與控制實體。

> 教學算例｜1 個輸出拆成同人控制的 8 個，淨增 7 個，控制人仍為 1 位。

**核對方式**　按交易識別碼與輸出序號對照。

**判讀限制**　沒有控制權證據不能直接合併不同地址。

延伸查閱　[Bitcoin 交易輸入與輸出](https://developer.bitcoin.org/devguide/transactions.html) · [Glassnode 供給統計](https://docs.glassnode.com/basic-api/endpoints/supply)

<a id="note-batch_payout"></a>

## 批次提款的收款筆數

**定義與計算** · [回導讀](paths.md#path-onchain)

排除已知找零後分列付款輸出、唯一地址和交易數。

> 教學算例｜1 筆交易含 12 個付款輸出，去重後僅 9 個地址。

**核對方式**　對照批次提款清單。

**判讀限制**　託管地址可由多人共用，地址數不能代替人數。

延伸查閱　[Bitcoin 交易輸入與輸出](https://developer.bitcoin.org/devguide/transactions.html) · [Glassnode 交易與實體統計](https://docs.glassnode.com/basic-api/endpoints/transactions)

<a id="note-label_vintage"></a>

## 事後修訂標籤改寫了多少流量

**定義與計算** · [回導讀](paths.md#path-onchain)

固定區塊範圍，比較當日已知標籤和日後修訂版。

> 教學算例｜當時辨認 40 BTC，事後多認出 15，修訂為 55，增加 37.5%。

**核對方式**　同存區塊高度、版本和首次取得時間。

**判讀限制**　未保留舊版就無法還原當時的觀測值。

延伸查閱　[交易所錢包標籤與修訂](https://docs.glassnode.com/further-information/exchange-data-transparency-notice) · [Glassnode 歷史時點版本](https://docs.glassnode.com/data/point-in-time-metrics)

<a id="note-entity_boundary"></a>

## 地址歸為實體後的跨戶流量

**定義與計算** · [回導讀](paths.md#path-onchain)

比對每筆兩側群集，只加總跨群集移動的價值。

> 教學算例｜甲到乙 80，乙到丙 30，甲乙同群，跨群僅 30。

**核對方式**　以保守和寬鬆兩版分群對照。

**判讀限制**　共用託管設施會誤合不同客戶。

延伸查閱　[Glassnode 交易與實體統計](https://docs.glassnode.com/basic-api/endpoints/transactions) · [交易所錢包標籤與修訂](https://docs.glassnode.com/further-information/exchange-data-transparency-notice)

<a id="note-whale_threshold"></a>

## 巨鯨增持或只是跨過門檻

**待驗證假說** · [回導讀](paths.md#path-onchain)

並列固定期初成員和每日重選成員的存量變動。

> 教學算例｜門檻 1,000 BTC，某戶由 999 到 1,001，群組增加 1,001，該戶實增 2。

**核對方式**　分列新進和退出群組的存量。

**判讀限制**　把分組遷移當作買盤會高估需求。

延伸查閱　[Glassnode 供給統計](https://docs.glassnode.com/basic-api/endpoints/supply) · [Glassnode 歷史時點版本](https://docs.glassnode.com/data/point-in-time-metrics)

<a id="note-round_trip_chain"></a>

## 淨流量接近零時的雙向移動

**定義與計算** · [回導讀](paths.md#path-onchain)

同一地址群分別計算流入加流出與流入減流出。

> 教學算例｜流入 900、流出 890，總移動 1,790，淨流入 10。

**核對方式**　標記短時間原路返回的資金。

**判讀限制**　兩邊的地址清單不同時淨額無法對帳。

延伸查閱　[Glassnode 交易與實體統計](https://docs.glassnode.com/basic-api/endpoints/transactions) · [交易所錢包標籤與修訂](https://docs.glassnode.com/further-information/exchange-data-transparency-notice)

<a id="note-turnover_stock"></a>

## 轉移量超過持有量

**定義與計算** · [回導讀](paths.md#path-onchain)

外部轉出量除以期間平均可用餘額。

> 教學算例｜平均餘額 200，當天轉出 600，周轉 3 次。

**核對方式**　查日內同一資金重複經過的路徑。

**判讀限制**　餘額劇烈變動時首尾平均會扭曲分母。

延伸查閱　[Glassnode 交易與實體統計](https://docs.glassnode.com/basic-api/endpoints/transactions) · [Glassnode 供給統計](https://docs.glassnode.com/basic-api/endpoints/supply)

<a id="note-large_share"></a>

## 巨額交易的筆數占比與金額占比

**定義與計算** · [回導讀](paths.md#path-onchain)

用事前門檻分組，同時計算筆數與價值比例。

> 教學算例｜100 筆僅 2 筆大額，卻占 1,000 BTC 中的 700，各為 2% 和 70%。

**核對方式**　按筆和按實體再算一次。

**判讀限制**　拆單會讓按筆門檻漏掉同一控制方。

延伸查閱　[Glassnode 交易與實體統計](https://docs.glassnode.com/basic-api/endpoints/transactions) · [Bitcoin 交易輸入與輸出](https://developer.bitcoin.org/devguide/transactions.html)

<a id="note-balance_reconcile"></a>

## 原生幣餘額與交易紀錄的差

**定義與計算** · [回導讀](paths.md#path-onchain)

期初加轉入、減轉出及付出費用後對照鏈上期末餘額。

> 教學算例｜期初 10 ETH，收 3、付 2、費用 0.02，應餘 10.98。

**核對方式**　對殘差另查內部呼叫與獎勵。

**判讀限制**　把 ETH 費用從代幣數量扣除會混用單位。

延伸查閱　[以太坊交易欄位](https://ethereum.org/developers/docs/transactions/) · [以太坊燃料費](https://ethereum.org/developers/docs/gas/)

<a id="note-gas_actual"></a>

## 燃料上限與實際支出

**定義與計算** · [回導讀](paths.md#path-onchain)

實耗 gas 乘有效單價，再把 gwei 換成 ETH。

> 教學算例｜上限 50,000，實耗 21,000，單價 30 gwei，實付 0.00063 ETH。

**核對方式**　核對交易收據的實耗和有效單價。

**判讀限制**　交易另有資料可用性費用時需分列。

延伸查閱　[以太坊燃料費](https://ethereum.org/developers/docs/gas/) · [以太坊交易欄位](https://ethereum.org/developers/docs/transactions/)

<a id="note-gas_tip"></a>

## 銷毀金額與驗證者小費

**定義與計算** · [回導讀](paths.md#path-onchain)

分拆以太坊執行費中的基礎費及實際優先費。

> 教學算例｜用 30,000 gas，基礎費 20、小費 2 gwei，分別為 0.0006 和 0.00006 ETH。

**核對方式**　檢查總價上限是否壓低小費。

**判讀限制**　小費上限不代表實際分配金額。

延伸查閱　[以太坊燃料費](https://ethereum.org/developers/docs/gas/) · [以太坊驗證獎懲](https://ethereum.org/developers/docs/consensus-mechanisms/pos/rewards-and-penalties/)

<a id="note-revert_transfer"></a>

## 回滾交易的燃料支出

**定義與計算** · [回導讀](paths.md#path-onchain)

依收據排除失敗的轉移，實際消耗的燃料照計。

> 教學算例｜嘗試轉 50 枚但回滾，付 0.003 ETH，成功轉量為 0。

**核對方式**　比對最終狀態與有效事件。

**判讀限制**　未上鏈即被丟棄的待處理交易不能照計。

延伸查閱　[以太坊交易欄位](https://ethereum.org/developers/docs/transactions/) · [以太坊燃料費](https://ethereum.org/developers/docs/gas/)

<a id="note-nonce_replacement"></a>

## 同一序號的替代交易

**定義與計算** · [回導讀](paths.md#path-onchain)

按網路、發送者及 nonce 分組，核對主鏈實際納入版本。

> 教學算例｜序號 42 先送 8 ETH 後改 3，僅後者成功，計 3 ETH。

**核對方式**　對照候選雜湊與最終收據。

**判讀限制**　不同網路相同序號不能互相覆蓋。

延伸查閱　[以太坊交易欄位](https://ethereum.org/developers/docs/transactions/) · [Glassnode 交易與實體統計](https://docs.glassnode.com/basic-api/endpoints/transactions)

<a id="note-confirmation_cut"></a>

## 區塊確認數和資料可用時間

**定義與計算** · [回導讀](paths.md#path-onchain)

以觀察高度減交易所在高度再加一，另記資料到達時點。

> 教學算例｜交易在高度 500，觀察到 505 時有 6 次確認。

**核對方式**　以主鏈區塊雜湊重驗收錄狀態。

**判讀限制**　不能把同一確認數等同所有鏈的最終性。

延伸查閱　[Bitcoin 交易輸入與輸出](https://developer.bitcoin.org/devguide/transactions.html) · [以太坊交易欄位](https://ethereum.org/developers/docs/transactions/)

<a id="note-token_scale"></a>

## 代幣整數數量和顯示精度

**定義與計算** · [回導讀](paths.md#path-onchain)

以原始整數除以十的 decimals 次方。

> 教學算例｜原始值 12,345,000，精度 6，顯示 12.345 枚。

**核對方式**　查同一網路的合約精度。

**判讀限制**　精度未知不能直接假設為 18。

延伸查閱　[ERC-20 代幣標準](https://eips.ethereum.org/EIPS/eip-20) · [以太坊交易欄位](https://ethereum.org/developers/docs/transactions/)

<a id="note-symbol_collision"></a>

## 同名代幣如何避免錯合

**定義與計算** · [回導讀](paths.md#path-onchain)

以網路識別碼加合約地址為主鍵，原生幣另標。

> 教學算例｜同名兩合約分別 80 與 20 枚，無轉換證據時保留 2 筆。

**核對方式**　核對發行方公告與遷移映射。

**判讀限制**　包裝代幣未核對兌付條件不能視為一比一。

延伸查閱　[ERC-20 代幣標準](https://eips.ethereum.org/EIPS/eip-20) · [CoinGecko 類別與幣種識別欄位](https://docs.coingecko.com/demo/reference/coins-markets) · [跨鏈鎖定與釋放](https://notes.ethereum.org/%40MarioHavel/bridges)

<a id="note-allowance_balance"></a>

## 代幣授權和資金流出

**定義與計算** · [回導讀](paths.md#path-onchain)

分開記錄 Approval 額度與成功的 Transfer 事件。

> 教學算例｜授權 1,000 枚，轉出 60 枚，實際流量只計 60。

**核對方式**　查同一持有者與支用者在目標區塊的剩餘額度。

**判讀限制**　重設授權會覆寫前值，歷次額度不可累加。

延伸查閱　[ERC-20 代幣標準](https://eips.ethereum.org/EIPS/eip-20) · [以太坊交易欄位](https://ethereum.org/developers/docs/transactions/)

<a id="note-coin_days"></a>

## 老幣移動的幣天銷毀量

**定義與計算** · [回導讀](paths.md#path-onchain)

已花費輸出各自乘存續天數後加總。

> 教學算例｜2 BTC 靜置 30 天，另 1 BTC 靜置 5 天，共銷毀 65 幣天。

**核對方式**　分列實體內搬移貢獻。

**判讀限制**　冷錢包搬遷也會重設幣齡，不能直接推論賣出。

延伸查閱　[Glassnode 鏈上指標定義](https://docs.glassnode.com/basic-api/endpoints/indicators) · [Bitcoin 交易輸入與輸出](https://developer.bitcoin.org/devguide/transactions.html)

<a id="note-dormancy_mean"></a>

## 平均休眠天數

**定義與計算** · [回導讀](paths.md#path-onchain)

同範圍幣天銷毀量除以花費幣量。

> 教學算例｜120 幣天，花費 8 BTC，平均休眠 15 天。

**核對方式**　另列最老一批的幣天占比。

**判讀限制**　零花費量的期間應留空，不能當成新幣活躍。

延伸查閱　[Glassnode 鏈上指標定義](https://docs.glassnode.com/basic-api/endpoints/indicators) · [Glassnode 交易與實體統計](https://docs.glassnode.com/basic-api/endpoints/transactions)

<a id="note-spent_ratio"></a>

## 花費輸出損益比 SOPR

**定義與計算** · [回導讀](paths.md#path-onchain)

已花費輸出的移動時美元價值總和除以其形成時價值總和。

> 教學算例｜形成值 100 和 300，移動值 120 和 300，SOPR 為 1.05。

**核對方式**　確認是否排除短齡及內部輸出。

**判讀限制**　形成時價格未必是持有者實際成本。

延伸查閱　[Glassnode 鏈上指標定義](https://docs.glassnode.com/basic-api/endpoints/indicators) · [Bitcoin 交易輸入與輸出](https://developer.bitcoin.org/devguide/transactions.html)

<a id="note-realized_cap"></a>

## 已實現市值的成本基礎

**定義與計算** · [回導讀](paths.md#path-onchain)

把尚未花費輸出按最後移動時的價格乘幣數加總。

> 教學算例｜1 BTC 最後移動價 30,000，2 BTC 為 45,000，總值 120,000 美元。

**核對方式**　按幣齡拆分後對回總值。

**判讀限制**　無法花費的資產可能仍被列入估計。

延伸查閱　[Glassnode 市場估值](https://docs.glassnode.com/basic-api/endpoints/market) · [Bitcoin 交易輸入與輸出](https://developer.bitcoin.org/devguide/transactions.html)

<a id="note-value_ratio"></a>

## 市值相對已實現市值 MVRV

**定義與計算** · [回導讀](paths.md#path-onchain)

相同供給口徑的市場總值除以已實現市值。

> 教學算例｜市值 180 億，已實現市值 120 億，MVRV 為 1.5。

**核對方式**　分辨現價變化與大量輸出移動。

**判讀限制**　自由流通市值除以全供給成本會錯配母體。

延伸查閱　[Glassnode 市場估值](https://docs.glassnode.com/basic-api/endpoints/market) · [Glassnode 供給統計](https://docs.glassnode.com/basic-api/endpoints/supply)

<a id="note-aging_cohort"></a>

## 幣齡分組自然遷移

**定義與計算** · [回導讀](paths.md#path-onchain)

記錄相鄰觀察日跨越自訂幣齡界線的輸出。

> 教學算例｜90 天以上原有 300 BTC，25 達齡、10 被花費，期末 315。

**核對方式**　分開新增達齡和老幣花費。

**判讀限制**　實體平均幣齡分組無法用單筆輸出硬切重現。

延伸查閱　[Glassnode 供給統計](https://docs.glassnode.com/basic-api/endpoints/supply) · [Glassnode 歷史時點版本](https://docs.glassnode.com/data/point-in-time-metrics)

<a id="note-perp_premium"></a>

## 永續相對指數的溢價

**定義與計算** · [回導讀](paths.md#path-derivatives)

同時點永續中價除以現貨指數減一。

> 教學算例｜永續 60,120，指數 60,000，溢價 0.2%。

**核對方式**　另存衝擊價格及平均期間。

**判讀限制**　單點中價不能還原平台資金費率公式。

延伸查閱　[派網資金費率與結算](https://www.pionex.com/blog/zh/funding-rate/) · [BIS 加密資產期現價差](https://www.bis.org/publications/working-paper-1087-crypto-carry)

<a id="note-funding_clock"></a>

## 不同結算間隔的比較

**定義與計算** · [回導讀](paths.md#path-derivatives)

按實際結算時刻放入相同半開區間，固定本金時加總費率。

> 教學算例｜一天 3 次 0.02% 或 6 次 0.012%，合計各 0.06% 和 0.072%。

**核對方式**　查樣本中途有無改間隔。

**判讀限制**　一律每天算三次會漏掉短間隔產品。

延伸查閱　[派網資金費率與結算](https://www.pionex.com/blog/zh/funding-rate/) · [資金費率資料規格](../../docs/SIMULATION_FUNDING_ADMISSION_V0_1.md)

<a id="note-annual_carry"></a>

## 資金費率的簡單年化尺度

**定義與計算** · [回導讀](paths.md#path-derivatives)

假設費率和間隔固定，以單期費率乘全年期數。

> 教學算例｜每 8 小時 0.01%，365 天換算為 10.95%。

**核對方式**　並列實際一週正負費率的累計結果。

**判讀限制**　費率會換向，換算值不能視為未來收入。

延伸查閱　[BIS 加密資產期現價差](https://www.bis.org/publications/working-paper-1087-crypto-carry) · [派網資金費率與結算](https://www.pionex.com/blog/zh/funding-rate/)

<a id="note-dated_basis"></a>

## 交割基差與剩餘天數

**定義與計算** · [回導讀](paths.md#path-derivatives)

（期貨價 ÷ 現貨價 − 1）× 365 ÷ 剩餘日數。

> 教學算例｜現貨 100、期貨 101、剩 30 日，基差 1%，年化約 12.17%。

**核對方式**　核實指數與確切到期時刻。

**判讀限制**　期限接近零會放大微小報價差。

延伸查閱　[BIS 加密資產期現價差](https://www.bis.org/publications/working-paper-1087-crypto-carry) · [CME 期貨曲線](https://www.cmegroup.com/education/courses/introduction-to-base-metals/what-is-contango-and-backwardation)

<a id="note-calendar_slope"></a>

## 近月與遠月的曲線斜率

**定義與計算** · [回導讀](paths.md#path-derivatives)

遠月減近月，再按兩個交割日的相距天數算每日價差。

> 教學算例｜近月 102、遠月 105，相距 60 天，相差 3，每天 0.05。

**核對方式**　核對乘數及結算幣。

**判讀限制**　追蹤指數不同會混入成分差。

延伸查閱　[CME 期貨曲線](https://www.cmegroup.com/education/courses/introduction-to-base-metals/what-is-contango-and-backwardation) · [BIS 加密資產期現價差](https://www.bis.org/publications/working-paper-1087-crypto-carry)

<a id="note-delivery_spread"></a>

## 交割時的追蹤落差

**定義與計算** · [回導讀](paths.md#path-derivatives)

最終結算指數減同時現貨可成交價後乘避險量。

> 教學算例｜指數 60,050，現貨可賣 60,000，0.5 BTC 對應差額 25。

**核對方式**　重建取樣窗和現貨深度。

**判讀限制**　結算依一段均價時單秒現價無法代表全窗。

延伸查閱　[BIS 加密資產期現價差](https://www.bis.org/publications/working-paper-1087-crypto-carry) · [CME 期貨曲線](https://www.cmegroup.com/education/courses/introduction-to-base-metals/what-is-contango-and-backwardation)

<a id="note-liquidation_sample"></a>

## 清算公開資料的可見比例

**待驗證假說** · [回導讀](paths.md#path-derivatives)

相同範圍內可配對的公開清算金額除以已知完整子樣本金額。

> 教學算例｜已知 50 萬，公開流能配對 35 萬，可見比例 70%。

**核對方式**　按事件去重並區分強平量與最終成交量。

**判讀限制**　沒有獨立完整樣本時不能反推全市場金額。

延伸查閱　[清算方向與資料覆蓋](../../docs/LIQUIDATION_QUALITY_CONTEXT_V0_1.md) · [派網強制平倉機制](https://www.pionex.com/blog/zh/%E5%BC%B7%E5%88%B6%E5%B9%B3%E5%80%89/)

<a id="note-quoted_spread"></a>

## 跨幣種的買賣價差

**定義與計算** · [回導讀](paths.md#path-microstructure)

最佳賣價減最佳買價，再除以中價乘一萬換為基點。

> 教學算例｜買一 99.9、賣一 100.1，中價 100，價差 20 基點。

**核對方式**　同時取兩側有效報價。

**判讀限制**　負價差先排除快照不同步。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [CFA 交易執行與成本分解](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/trade-strategy-execution)

<a id="note-microprice"></a>

## 一檔數量加權的微價格

**待驗證假說** · [回導讀](paths.md#path-microstructure)

（賣一價 × 買一量 ＋ 買一價 × 賣一量）除以兩側總量。

> 教學算例｜買價 99 有 3 枚，賣價 101 有 1 枚，微價格 100.5，中價 100。

**核對方式**　按價差對照下一次中價變動。

**判讀限制**　頻繁撤單時一檔數量難代表持續買壓。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [委託流與價格衝擊研究](https://arxiv.org/abs/1011.6402)

<a id="note-depth_duration"></a>

## 深度的時間加權平均

**定義與計算** · [回導讀](paths.md#path-microstructure)

每段深度乘維持秒數，加總除有效時間。

> 教學算例｜前 9 秒有 10 枚，最後 1 秒有 100，平均 19 枚。

**核對方式**　對照等次數快照平均。

**判讀限制**　斷線後沿用舊值會假造持續深度。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [委託流與價格衝擊研究](https://arxiv.org/abs/1011.6402)

<a id="note-depth_recovery"></a>

## 衝擊後恢復深度要多久

**待驗證假說** · [回導讀](paths.md#path-microstructure)

預設價格帶和復原比率，量到持續達標為止。

> 教學算例｜原深度 200，要求八成且維持 2 秒，第 6 秒起達 160，第 8 秒確認。

**核對方式**　觀察結束仍未達標者保留未恢復狀態。

**判讀限制**　中價遠移時固定舊價帶可能誤判枯竭。

延伸查閱　[委託流與價格衝擊研究](https://arxiv.org/abs/1011.6402) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)

<a id="note-top_flow"></a>

## 最佳價格不變時的委託流

**定義與計算** · [回導讀](paths.md#path-microstructure)

買側新增減移除，再扣除賣側新增減移除的淨值。

> 教學算例｜買增 8 減 3，賣增 4 減 6，合計 +7 枚。

**核對方式**　成交與撤銷分開統計。

**判讀限制**　最佳價跳檔後要改用含價格變化的定義。

延伸查閱　[委託流與價格衝擊研究](https://arxiv.org/abs/1011.6402) · [CME 逐筆委託與冰山單](https://www.cmegroup.com/articles/faqs/market-by-order-mbo.html)

<a id="note-pool_curve"></a>

## 常數乘積池的平均成交價

**定義與計算** · [回導讀](paths.md#path-microstructure)

假定無費用且 x 乘 y 不變，反推新儲備量與實際輸出。

> 教學算例｜100 A 與 10,000 B 的池投入 10 A，得到約 909.09 B，每 A 換 90.91 B。

**核對方式**　比對投入前每 A 換 100 B 的邊際價。

**判讀限制**　跨集中流動性區間時不能套全池儲備。

延伸查閱　[Uniswap v2 交易池定價](https://docs.uniswap.org/contracts/v2/concepts/advanced-topics/pricing) · [Uniswap v3 流動性區間](https://blog.uniswap.org/uniswap-v3)

<a id="note-diluted_cap"></a>

## 流通市值與完全稀釋估值

**定義與計算** · [回導讀](paths.md#path-fundamentals)

同一單價分別乘流通量和指定的完全稀釋供給。

> 教學算例｜單價 2，流通 3,000 萬枚，假定上限 1 億枚，兩者為 6,000 萬與 2 億。

**核對方式**　查資料商採總量或最大量。

**判讀限制**　無硬上限時當前總量不能稱為最終供給。

延伸查閱　[CoinGecko 市值與估值](https://www.coingecko.com/learn/what-is-market-cap-in-crypto) · [解鎖量與流通量](https://coinmarketcap.com/academy/article/coinmarketcap-adds-new-metrics-to-empower-user-decisions)

<a id="note-unit_split"></a>

## 代幣換面額的價格斷點

**定義與計算** · [回導讀](paths.md#path-fundamentals)

依遷移比例同步調整歷史單價與幣量。

> 教學算例｜1 舊換 100 新，單價由 50 變 0.5，10 舊枚換 1,000 新枚仍值 500。

**核對方式**　查官方比例和生效區塊。

**判讀限制**　顯示精度改動不必然是代幣拆分。

延伸查閱　[ERC-20 代幣標準](https://eips.ethereum.org/EIPS/eip-20) · [CoinGecko 市值與估值](https://www.coingecko.com/learn/what-is-market-cap-in-crypto)

<a id="note-mint_burn"></a>

## 淨發行量和總供給

**定義與計算** · [回導讀](paths.md#path-fundamentals)

上期存量加鑄造減真正銷毀，另列自動調整餘額。

> 教學算例｜原 1,000 萬，發 80 萬、燒 50 萬，期末 1,030 萬，增 3%。

**核對方式**　核對合約的總供給。

**判讀限制**　轉進無人使用地址未必降低合約總量。

延伸查閱　[ERC-20 代幣標準](https://eips.ethereum.org/EIPS/eip-20) · [以太坊燃料費](https://ethereum.org/developers/docs/gas/)

<a id="note-supply_headroom"></a>

## 距離鑄造上限還有多少

**定義與計算** · [回導讀](paths.md#path-fundamentals)

按存量封頂時用上限減已發行總量。

> 教學算例｜上限 5 億，總量 4.2 億，流通 3 億，可增發 0.8 億。

**核對方式**　查治理能否改上限或重鑄。

**判讀限制**　按歷史發行量封頂時存量算法會高估空間。

延伸查閱　[CoinGecko 市值與估值](https://www.coingecko.com/learn/what-is-market-cap-in-crypto) · [OpenZeppelin 治理投票](https://docs.openzeppelin.com/contracts/5.x/governance)

<a id="note-cliff_schedule"></a>

## 懸崖期結束是否補發

**定義與計算** · [回導讀](paths.md#path-fundamentals)

比較起始日即累積但延後領取和期滿才開始累積的合約。

> 教學算例｜月均 100，前 3 月鎖定，滿 3 月可領可能為 300 或 0。

**核對方式**　核對歸屬函式起算點。

**判讀限制**　只知解鎖日無法判定是否補發。

延伸查閱　[OpenZeppelin 代幣歸屬](https://docs.openzeppelin.com/contracts/5.x/api/finance) · [解鎖量與流通量](https://coinmarketcap.com/academy/article/coinmarketcap-adds-new-metrics-to-empower-user-decisions)

<a id="note-claimable_amount"></a>

## 已歸屬與可領取量

**定義與計算** · [回導讀](paths.md#path-fundamentals)

累積歸屬減歷史已釋放量。

> 教學算例｜12 個月線性分 1,200 枚，滿 5 月已歸屬 500，領過 320，尚可領 180。

**核對方式**　比對合約餘額及釋放事件。

**判讀限制**　追加撥款可能沿用原起算點。

延伸查閱　[OpenZeppelin 代幣歸屬](https://docs.openzeppelin.com/contracts/5.x/api/finance) · [ERC-20 代幣標準](https://eips.ethereum.org/EIPS/eip-20)

<a id="note-unlock_liquidity"></a>

## 解鎖相當於幾日成交量

**待驗證假說** · [回導讀](paths.md#path-fundamentals)

可轉讓新增量除以前段可信現貨日量中位數。

> 教學算例｜新增 200 萬枚，日量中位 50 萬，相當於 4 日。

**核對方式**　排除衍生品名目量和重複成交。

**判讀限制**　可解鎖不代表實際出售。

延伸查閱　[解鎖量與流通量](https://coinmarketcap.com/academy/article/coinmarketcap-adds-new-metrics-to-empower-user-decisions) · [CFA 交易執行與成本分解](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/trade-strategy-execution)

相關紀錄　[解鎖對象與消化天數](relations.md#relations-unlock_absorb)

<a id="note-fee_split"></a>

## 使用者付費有多少留在協議

**定義與計算** · [回導讀](paths.md#path-fundamentals)

總費用扣分給流動性供給方的支出後，再查其他轉付。

> 教學算例｜用戶付 100 萬，供給方拿 80 萬，簡化收入 20 萬，留存 20%。

**核對方式**　核對返還和轉付定義。

**判讀限制**　不同費用歸屬的協議倍數無法直接比較。

延伸查閱　[DefiLlama 資料定義](https://docs.llama.fi/analysts/data-definitions) · [Uniswap v2 交易池定價](https://docs.uniswap.org/contracts/v2/concepts/advanced-topics/pricing)

<a id="note-holder_capture"></a>

## 協議收入到持幣者分配

**定義與計算** · [回導讀](paths.md#path-fundamentals)

金庫留存、回購及直接分配各自除以同期協議收入。

> 教學算例｜收入 50 萬，留 30 萬、回購 15 萬、分配 5 萬，直接分配占 10%。

**核對方式**　查治理決議和鏈上收款。

**判讀限制**　只宣布未付款不能當持幣現金流。

延伸查閱　[DefiLlama 資料定義](https://docs.llama.fi/analysts/data-definitions) · [OpenZeppelin 治理投票](https://docs.openzeppelin.com/contracts/5.x/governance)

<a id="note-sales_multiple"></a>

## 短期收入年化後的估值倍數

**定義與計算** · [回導讀](paths.md#path-fundamentals)

收入乘 365 除期間天數，再用市值除年化收入。

> 教學算例｜30 日收入 30 萬，年化 365 萬，市值 3,650 萬，約 10 倍。

**核對方式**　另比完整年度與扣高峰週的結果。

**判讀限制**　一次性鑄造潮收入未必持續。

延伸查閱　[DefiLlama 資料定義](https://docs.llama.fi/analysts/data-definitions) · [CoinGecko 市值與估值](https://www.coingecko.com/learn/what-is-market-cap-in-crypto)

<a id="note-subsidy_margin"></a>

## 補貼與收入覆蓋

**待驗證假說** · [回導讀](paths.md#path-fundamentals)

用協議收入扣除按發放時估價的獎勵，另列其他成本。

> 教學算例｜收入 12 萬，獎勵 16 萬，差 −4 萬，覆蓋 75%。

**核對方式**　比對補貼變少後的使用者留存。

**判讀限制**　非現金獎勵使差額不能替代金庫現金流。

延伸查閱　[DefiLlama 資料定義](https://docs.llama.fi/analysts/data-definitions) · [CoinGecko 市值與估值](https://www.coingecko.com/learn/what-is-market-cap-in-crypto)

<a id="note-tvl_price"></a>

## 鎖倉價值的價格與數量分解

**定義與計算** · [回導讀](paths.md#path-fundamentals)

期初數量乘價格變動，另加期末價格乘數量變動。

> 教學算例｜100 枚單價 2 變成 90 枚單價 3，總值增 70，價格 +100、數量 −30。

**核對方式**　排查獎勵和餘額重設。

**判讀限制**　代幣數量增加若含利息不能全當淨存入。

延伸查閱　[DefiLlama 資料定義](https://docs.llama.fi/analysts/data-definitions) · [CoinGecko 市值與估值](https://www.coingecko.com/learn/what-is-market-cap-in-crypto)

<a id="note-tvl_nested"></a>

## 存款憑證造成的鎖倉重算

**定義與計算** · [回導讀](paths.md#path-fundamentals)

把憑證映回底層資產，合併範圍內沖銷重複請求權。

> 教學算例｜甲存入 100 萬，憑證中 60 萬再押乙，表面 160 萬，底層 100 萬。

**核對方式**　核對憑證比例及額外抵押。

**判讀限制**　底層不同時不可直接扣除較小項。

延伸查閱　[DefiLlama 資料定義](https://docs.llama.fi/analysts/data-definitions) · [Aave 健康因子與清算](https://aave.com/help/borrowing/liquidations)

<a id="note-stable_net"></a>

## 穩定幣外部流通增量

**定義與計算** · [回導讀](paths.md#path-fundamentals)

鑄造減銷毀後扣除發行方庫存淨增。

> 教學算例｜鑄造 900 萬，銷毀 300 萬，庫存多 200 萬，外部增 400 萬。

**核對方式**　對照跨鏈遷移及舊鏈註銷。

**判讀限制**　原來源若已排除庫存不可再扣。

延伸查閱　[Circle 儲備揭露](https://www.circle.com/transparency) · [跨鏈鎖定與釋放](https://notes.ethereum.org/%40MarioHavel/bridges)

相關紀錄　[穩定幣增發與外部流通](relations.md#relations-mint_cause)

<a id="note-quorum_vote"></a>

## 贊成過半仍未達法定票數

**定義與計算** · [回導讀](paths.md#path-fundamentals)

先按合約決定可計入門檻的票，再計通過比率。

> 教學算例｜門檻 100 萬票，假定正反票皆計，贊成 70 萬反對 20 萬，占 77.8% 仍差 10 萬。

**核對方式**　逐案查棄權票與反對票的規則。

**判讀限制**　只看贊成比例會漏掉法定人數。

延伸查閱　[OpenZeppelin 治理投票](https://docs.openzeppelin.com/contracts/5.x/governance) · [ERC-20 代幣標準](https://eips.ethereum.org/EIPS/eip-20)

<a id="note-vote_snapshot"></a>

## 投票快照與持幣量

**定義與計算** · [回導讀](paths.md#path-fundamentals)

按提案指定歷史時點計票，另記快照後移轉。

> 教學算例｜快照有效 600 票，後增持 400，沿用快照仍是 600 票。

**核對方式**　查以高度或時間戳為治理時鐘。

**判讀限制**　不固定快照的機制不能套用此例。

延伸查閱　[OpenZeppelin 治理投票](https://docs.openzeppelin.com/contracts/5.x/governance) · [Glassnode 歷史時點版本](https://docs.glassnode.com/data/point-in-time-metrics)

<a id="note-delegate_share"></a>

## 委託投票後的集中度

**待驗證假說** · [回導讀](paths.md#path-fundamentals)

按受託者聚合已啟用票權，算前幾名合計占比。

> 教學算例｜已委託 1,000 萬，前三位各 300、180、120 萬，占 60%。

**核對方式**　另用全體可投供給作分母。

**判讀限制**　多個受託地址同一控制人會低估集中度。

延伸查閱　[OpenZeppelin 治理投票](https://docs.openzeppelin.com/contracts/5.x/governance) · [Glassnode 供給統計](https://docs.glassnode.com/basic-api/endpoints/supply)

<a id="note-staking_dilution"></a>

## 質押後持分扣除供給稀釋

**定義與計算** · [回導讀](paths.md#path-fundamentals)

個人幣量成長因子除供給成長因子再減一。

> 教學算例｜幣量增 8%，供給增 5%，相對持分增 2.86%。

**核對方式**　先扣服務費及處罰算實收量。

**判讀限制**　持分增加不保證法幣績效也增加。

延伸查閱　[以太坊驗證獎懲](https://ethereum.org/developers/docs/consensus-mechanisms/pos/rewards-and-penalties/) · [Glassnode 供給統計](https://docs.glassnode.com/basic-api/endpoints/supply)

<a id="note-loan_util"></a>

## 借貸池的使用率

**定義與計算** · [回導讀](paths.md#path-fundamentals)

簡化為借款除以可用流動性和借款的總和。

> 教學算例｜可用 200 萬、借出 800 萬，使用率 80%。

**核對方式**　檢查準備金、壞帳及應計利息。

**判讀限制**　使用率不能直接當借款利率。

延伸查閱　[DefiLlama 資料定義](https://docs.llama.fi/analysts/data-definitions) · [Aave 健康因子與清算](https://aave.com/help/borrowing/liquidations)

<a id="note-range_liquidity"></a>

## 集中流動性在價內的時間

**定義與計算** · [回導讀](paths.md#path-fundamentals)

加總落在自訂價格上下界內的秒數，除有效時長。

> 教學算例｜24 小時有 6 小時低於下界、2 小時高於上界，價內 16 小時，占 66.7%。

**核對方式**　對照活躍流動性份額與成交。

**判讀限制**　價內時間長也可能沒成交，不能據此估算收入。

延伸查閱　[Uniswap v3 流動性區間](https://blog.uniswap.org/uniswap-v3) · [Uniswap v2 交易池定價](https://docs.uniswap.org/contracts/v2/concepts/advanced-topics/pricing)

<a id="note-flash_print"></a>

## 2010 年美股閃崩與異常成交

**公開案例** · [回導讀](paths.md#path-events)

美國監管調查記錄 5 月 6 日部分證券極端成交後迅速反彈。幣圈可比單筆成交與同步跨所中價。

> 教學算例｜某所成交 60，跨所中位 99，偏離 −39.39%。

**核對方式**　查成交有無更正及各市場交易狀態。

**判讀限制**　其他場所報價停更時中位數不能作有效基準。

延伸查閱　[美國 SEC 與 CFTC 的 2010 年閃崩調查](https://www.sec.gov/files/marketevents-report.pdf) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)

<a id="note-dao_fork"></a>

## 2016 年以太坊 DAO 分叉

**公開案例** · [回導讀](paths.md#path-events)

基金會紀錄區塊 1,920,000 發生特殊狀態轉移。核對餘額時另列協議調整。

> 教學算例｜餘額由 40 到 15，普通交易流出 5，另有 −20 待核對。

**核對方式**　固定分支、狀態快照及一般交易範圍。

**判讀限制**　把兩個分支當單一資產會虛增事件後餘額。

延伸查閱　[以太坊 2016 年分叉紀錄](https://blog.ethereum.org/en/2016/07/20/hard-fork-completed) · [以太坊交易欄位](https://ethereum.org/developers/docs/transactions/)

<a id="note-treasury_depth"></a>

## 2020 年 3 月美債流動性壓力

**公開案例** · [回導讀](paths.md#path-events)

聯準會研究記錄美債流動性惡化。幣圈可比較固定價差範圍內的可成交量。

> 教學算例｜平日深度 500 萬，壓力日 125 萬，縮水 75%。

**核對方式**　匹配相同時段和可用交易所。

**判讀限制**　事後擴大價格帶會掩蓋原範圍深度損失。

延伸查閱　[聯準會研究 2020 年美債流動性](https://www.federalreserve.gov/econres/notes/feds-notes/treasury-market-functioning-during-the-covid-19-outbreak-evidence-from-collateral-re-use-20201204.html) · [委託流與價格衝擊研究](https://arxiv.org/abs/1011.6402)

<a id="note-oil_delivery"></a>

## 2020 年 WTI 交割與儲存限制

**公開案例** · [回導讀](paths.md#path-events)

CME 記錄春季需求下滑與儲存壓力。幣圈可查到期前實際能轉出的標的量。

> 教學算例｜需交 100 枚，持有 120 枚但鎖定 50，可用 70，缺 30。

**核對方式**　核實交付標的或現金差額結算。

**判讀限制**　實物儲運限制不能套作永續合約價格下限。

延伸查閱　[CME 原油交割與儲存條件](https://www.cmegroup.com/education/articles-and-reports/why-cushing-matters-a-look-at-the-wti-benchmark) · [CME 期貨曲線](https://www.cmegroup.com/education/courses/introduction-to-base-metals/what-is-contango-and-backwardation)

<a id="note-blockfi_terms"></a>

## 2022 年 BlockFi 利息帳戶產品版本

**公開案例** · [回導讀](paths.md#path-events)

美國 SEC 公布 BlockFi 利息帳戶和解資訊。研究收益時依產品版本和可申購範圍切段。

> 教學算例｜舊條款 60 天，新條款 30 天，新版僅占 1/3。

**核對方式**　核對地區、資格及條款生效日。

**判讀限制**　單一地區公告不能當作全球同步停止。

延伸查閱　[美國 SEC 對 BlockFi 利息帳戶案的公告](https://www.sec.gov/newsroom/press-releases/2022-26) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-merge_series"></a>

## 2022 年以太坊合併與資料斷點

**公開案例** · [回導讀](paths.md#path-events)

以太坊在 9 月改採權益證明。把礦工收入和驗證者收入按制度分段。

> 教學算例｜30 日窗有 12 日屬舊制，新制 18 日占 60%。

**核對方式**　依正式切換區塊對照當日資料。

**判讀限制**　不再適用的挖礦欄位補零會製造假下滑。

延伸查閱　[以太坊合併紀錄](https://ethereum.org/roadmap/merge/) · [以太坊驗證獎懲](https://ethereum.org/developers/docs/consensus-mechanisms/pos/rewards-and-penalties/)

<a id="note-trust_discount"></a>

## 2022 年 GBTC 申報與信託折價

**公開案例** · [回導讀](paths.md#path-events)

GBTC 年報記錄股價偏離每股所持數位資產價值。以市價除每股資產值減一。

> 教學算例｜每股資產值 25 美元，市場價 18，折價 28%。

**核對方式**　確認同日估值時點及申贖制度。

**判讀限制**　用後來產品結構回套會錯估折價可實現性。

延伸查閱　[GBTC 2022 年度申報文件](https://www.sec.gov/Archives/edgar/data/1588489/000119312523054302/d453116d10k.htm) · [美國 SEC 現貨比特幣 ETP 聲明](https://www.sec.gov/newsroom/speeches-statements/gensler-statement-spot-bitcoin-011023)

<a id="note-shapella_flow"></a>

## 2023 年以太坊開放質押提款

**公開案例** · [回導讀](paths.md#path-events)

上海與 Capella 升級啟用質押提款。分開可提領、已轉到執行層及進交易所的量。

> 教學算例｜提領 800 ETH，240 到已標記交易所，占 30%。

**核對方式**　分辨獎勵部分提領和完全退出。

**判讀限制**　認定提款全數賣出會高估市場供應。

延伸查閱　[以太坊歷次升級時間表](https://ethereum.org/ethereum-forks/) · [交易所錢包標籤與修訂](https://docs.glassnode.com/further-information/exchange-data-transparency-notice)

<a id="note-etp_timing"></a>

## 2024 年美國現貨比特幣 ETP 的公告時鐘

**公開案例** · [回導讀](paths.md#path-events)

美國 SEC 在 1 月 10 日宣布核准部分現貨比特幣 ETP 股份上市交易。分開公告時刻與首個交易時段。

> 教學算例｜若公告至開市 12 小時，BTC 由 100 到 103，開市前漲 3%。

**核對方式**　換到同時區核對首筆成交和休市。

**判讀限制**　核准產品上市不代表背書標的或保證收益。

延伸查閱　[美國 SEC 現貨比特幣 ETP 聲明](https://www.sec.gov/newsroom/speeches-statements/gensler-statement-spot-bitcoin-011023) · [跨週期資料的確認時點](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/)

<a id="note-solana_halt"></a>

## 2024 年 Solana 停止區塊最終確認

**公開案例** · [回導讀](paths.md#path-events)

Solana 記錄 2 月 6 日台灣時間 17 時 53 分停止區塊最終確認。分列鏈狀態與中心化交易狀態。

> 教學算例｜60 分鐘中有 18 分鐘沒有可確認資料，覆蓋率 70%。

**核對方式**　分辨恢復出塊、確認及資料補齊時間。

**判讀限制**　交易所仍有成交不代表鏈上轉帳正常。

延伸查閱　[Solana 2024 年 2 月停機報告](https://solana.com/news/02-06-24-solana-mainnet-beta-outage-report) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-gox_repaid"></a>

## 2024 年 Mt. Gox 分批償付

**公開案例** · [回導讀](paths.md#path-events)

受託人 7 月公告經指定交易所償付 BTC 與 BCH。分列發送、入帳及可確認售出量。

> 教學算例｜發送 1,000 BTC，已知入帳 800，餘 200 待核，售出量未知。

**核對方式**　按批次比對幣別、交易雜湊及延遲。

**判讀限制**　轉到協助償付的交易所不能直接當市場賣單。

延伸查閱　[Mt. Gox 受託人 2024 年 7 月還款公告](https://www.mtgox.com/img/pdf/20240731_f6e19c0e-85b0-41f6-8102-2e8cafc9c498_announcement_en.pdf) · [交易所錢包標籤與修訂](https://docs.glassnode.com/further-information/exchange-data-transparency-notice)

<a id="note-event_identity"></a>

## 一個交易雜湊下有多次轉帳，怎麼避免漏算？

**定義與計算** · [回導讀](paths.md#path-ownership_audit)

同一條有效鏈內，用交易雜湊與日誌索引區別事件，保留區塊雜湊處理重組。

> 教學算例｜同一交易的索引 4、5、5，去重後是 2 個事件。

**核對方式**　核對合約地址和收據內的原始日誌。

**判讀限制**　僅按交易雜湊去重會遺失第二筆轉帳。

延伸查閱　[ERC-20 代幣標準](https://eips.ethereum.org/EIPS/eip-20) · [Ethereum｜區塊瀏覽器欄位](https://ethereum.org/developers/docs/data-and-analytics/block-explorers/)

<a id="note-zero_spam"></a>

## 零值轉帳會如何扭曲活躍數字？

**待驗證假說** · [回導讀](paths.md#path-ownership_audit)

把有事件地址與有正額轉移地址分列，對極小額另設敏感度比較。

> 教學算例｜100 個收款地址有 35 個只收零值，正額收款地址為 65。

**核對方式**　檢視金額分布和同一發送者覆蓋率。

**判讀限制**　零值事件不能單憑金額判為惡意。

延伸查閱　[ERC-20 代幣標準](https://eips.ethereum.org/EIPS/eip-20) · [Glassnode｜地址餘額分布](https://docs.glassnode.com/basic-api/endpoints/distribution)

<a id="note-consolidation"></a>

## 老幣大量移動可能只是整理零錢嗎？

**待驗證假說** · [回導讀](paths.md#path-ownership_audit)

比較輸入數量、輸出集中度及前後控制群，標記疑似自轉。

> 教學算例｜50 個各 0.1 BTC 的輸入合成同群 4.999 BTC，差 0.001 為費用。

**核對方式**　檢查接收端是否持續由原群控制。

**判讀限制**　共同輸入涉及多人合作時聚類可能錯誤。

延伸查閱　[Bitcoin 交易輸入與輸出](https://developer.bitcoin.org/devguide/transactions.html) · [Glassnode 鏈上指標定義](https://docs.glassnode.com/basic-api/endpoints/indicators)

<a id="note-nupl_base"></a>

## NUPL 與 MVRV 為何看似相近卻不能互換？

**定義與計算** · [回導讀](paths.md#path-ownership_audit)

NUPL 是未實現淨損益占市值的比率。以市場市值減去已實現市值，再除以市場市值。若口徑一致，也等於 1 減去 MVRV 的倒數。

> 教學算例｜市場市值 80，已實現市值 100，NUPL 為 −25%，也等於 1−1/0.8。

**核對方式**　用市場市值 80、已實現市值 100，分別以市值差和 MVRV 驗算。

**判讀限制**　市值為零時比率沒有定義。

延伸查閱　[Glassnode 鏈上指標定義](https://docs.glassnode.com/basic-api/endpoints/indicators) · [Glassnode 市場估值](https://docs.glassnode.com/basic-api/endpoints/market)

<a id="note-profit_supply"></a>

## 獲利供給比例與獲利地址比例有何差距？

**定義與計算** · [回導讀](paths.md#path-ownership_audit)

按輸出比較最後移動價與現價，以符合條件的幣量占全部可估幣量計算。

> 教學算例｜甲的 9 枚低於現價，乙的 1 枚高於現價，獲利幣量占 90%，地址僅 1/2。

**核對方式**　將等於現價和無成本資料分開。

**判讀限制**　單一地址若含多個成本批次，不能整包貼同一標籤。

延伸查閱　[Glassnode 市場估值](https://docs.glassnode.com/basic-api/endpoints/market) · [Glassnode 供給統計](https://docs.glassnode.com/basic-api/endpoints/supply)

<a id="note-cohort_return"></a>

## 新地址收幣後還有多少持續活躍？

**待驗證假說** · [回導讀](paths.md#path-ownership_audit)

固定首見週，計算在指定後續週再次有合格活動的地址占比。

> 教學算例｜首週 80 個新地址，第 4 週有 20 個再動，該週留存率 25%。

**核對方式**　排除觀察期不足四週的群組。

**判讀限制**　換地址與自動派發會改變地址留存。

延伸查閱　[Glassnode 供給統計](https://docs.glassnode.com/basic-api/endpoints/supply) · [Glassnode｜實體與地址](https://docs.glassnode.com/basic-api/endpoints/entities)

<a id="note-concentration_hhi"></a>

## 相同前兩大持有率會隱藏哪些集中風險？

**定義與計算** · [回導讀](paths.md#path-ownership_audit)

對完整持有份額取平方和，同時計算地址版與可辨識實體版。

> 教學算例｜50%、30%、20% 的平方和為 0.38，40%、40%、20% 為 0.36，前兩大同占 80%。

**核對方式**　核對分母及交易所、銷毀地址處理。

**判讀限制**　只知道前十大時不能把未知餘額當成同一持有人。

延伸查閱　[Glassnode｜地址餘額分布](https://docs.glassnode.com/basic-api/endpoints/distribution) · [Glassnode｜實體與地址](https://docs.glassnode.com/basic-api/endpoints/entities)

<a id="note-reward_source"></a>

## 質押獎勵來自真實使用費還是增發？

**定義與計算** · [回導讀](paths.md#path-ownership_audit)

分開追蹤新發行代幣、使用者付費分配及金庫補貼，統一估價。

> 教學算例｜總獎勵值 50，其中 30 來自增發、15 是使用費、5 是補貼，使用費占 30%。

**核對方式**　核對收費地址、分配合約與鑄造紀錄，確認獎勵來源沒有重算。

**判讀限制**　資金流無法追溯的部分應列未知。

延伸查閱　[Ethereum｜質押與報酬](https://ethereum.org/staking/) · [DefiLlama 資料定義](https://docs.llama.fi/analysts/data-definitions)

<a id="note-buyback_stock"></a>

## 回購數量能直接從總供給扣除嗎？

**定義與計算** · [回導讀](paths.md#path-ownership_audit)

追蹤回購後入庫、銷毀和重新發放三種狀態，核對供給變化。

> 教學算例｜回購 100，銷毀 40，入庫 60，若同期鑄造 70，總供給仍增 30。

**核對方式**　核對總供給與金庫餘額的不同變動。

**判讀限制**　把入庫和銷毀都扣一次會低估總量。

延伸查閱　[DefiLlama｜持有人權益](https://docs.llama.fi/list-your-project/token-rights) · [Ethereum｜供給、發行與銷毀](https://ethereum.org/what-is-ether/supply/)

<a id="note-wrapped_discount"></a>

## 包裝代幣低於原幣價格時，折價應怎麼量？

**待驗證假說** · [回導讀](paths.md#path-ownership_audit)

先按兌回比例將每枚包裝代幣折算為底層價值，再比較可成交價格。

> 教學算例｜每枚可兌 1.2 單位，底層價 100，包裝幣報 114，相對 120 折價 5%。

**核對方式**　查贖回延遲、手續費與底層擔保。

**判讀限制**　兌回比例浮動時不能按固定一比一比較。

延伸查閱　[跨鏈鎖定與釋放](https://notes.ethereum.org/%40MarioHavel/bridges) · [穩定幣與擠兌風險](https://www.bis.org/publications/working-paper-1164-public-information-and-stablecoin-runs)

<a id="note-locked_market"></a>

## 兩地報價顯示可低買高賣，實際有效時間重疊多久？

**待驗證假說** · [回導讀](paths.md#path-settlement_audit)

先把兩側報價換到同一時間軸，兩段有效時間的交集長度等於較早的失效時間減較晚的開始時間，負值記為零。

> 教學算例｜甲買 101 在第 3 秒失效，乙賣 100 第 4 秒才出現，實際重疊 0 秒。

**核對方式**　檢查時鐘誤差、幣別與兩端可用量。

**判讀限制**　各取一張最新截圖無法證明同步。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [跨週期資料的確認時點](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/)

<a id="note-lead_delay"></a>

## 領先時間的時鐘修正（Clock skew）

**定義與計算** · [回導讀](paths.md#path-price_lead)

在同一價格事件中，從接收時間扣除各自估計延遲，再比較來源時間。

> 計算示例｜甲、乙分別在第100、160毫秒收到，延遲20、90毫秒，修正後乙早10毫秒。

**核對方式**　以時鐘誤差上下界重算先後。

**判讀限制**　若誤差大於領先幅度，次序未定。

延伸查閱　[Hayashi 與 Yoshida｜非同步取樣共變異](https://doi.org/10.3150/bj/1116340299) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-lead_overlap"></a>

## 非同步共變異（Hayashi–Yoshida）

**定義與計算** · [回導讀](paths.md#path-price_lead)

對兩序列所有時間區間有正長度交集的增量乘積求和。

> 計算示例｜甲單段增2基點，覆蓋乙相鄰兩段增3和−1基點，貢獻4平方基點。

**核對方式**　用半開區間避免把只共享端點的兩段配對。

**判讀限制**　高頻報價噪音會污染原始估計量。

延伸查閱　[Hayashi 與 Yoshida｜非同步取樣共變異](https://doi.org/10.3150/bj/1116340299) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)

<a id="note-lead_refresh"></a>

## 共同刷新時點（Refresh time）

**定義與計算** · [回導讀](paths.md#path-price_lead)

每輪等待所有場所至少更新一次，以最後到達的首次更新時間為切點。

> 計算示例｜甲在1、4、8秒更新，乙在3、6秒更新，前兩個切點為3及6秒。

**核對方式**　比較同步前後保留的觀測數。

**判讀限制**　慢來源會降低共同樣本的時間解析度。

延伸查閱　[Hayashi 與 Yoshida｜非同步取樣共變異](https://doi.org/10.3150/bj/1116340299) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-lead_granger"></a>

## Granger 預測增益

**待驗證假說** · [回導讀](paths.md#path-price_lead)

比較僅用自身落後項和加入另一市場落後項的巢狀模型，聯合檢定新增係數。

> 計算示例｜相同樣本殘差平方和由120降至108，樣本內減少10%，仍需檢定與樣本外比較。

**核對方式**　反向重做並校正多個落後期的試驗。

**判讀限制**　共同新聞與不同接收延遲都能產生預測關係。

延伸查閱　[statsmodels｜Granger 預測檢定](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.grangercausalitytests.html) · [預測原理與實務｜時間序列交叉驗證](https://otexts.com/fpp3/tscv.html)

<a id="note-lead_lag"></a>

## 領先峰值的穩定性（Lag stability）

**待驗證假說** · [回導讀](paths.md#path-price_lead)

固定正落後期表示甲先動，分窗記錄交叉相關峰值的位置。

> 計算示例｜四窗峰值落在＋2、＋2、−1、0秒，甲先動占50%。

**核對方式**　保留所有候選落後期與搜尋範圍。

**判讀限制**　事後只報最大相關會誇大穩定性。

延伸查閱　[statsmodels｜Granger 預測檢定](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.grangercausalitytests.html) · [statsmodels｜多重檢定校正](https://www.statsmodels.org/stable/generated/statsmodels.stats.multitest.multipletests.html)

<a id="note-lead_is"></a>

## 資訊占比（Hasbrouck information share）

**定義與計算** · [回導讀](paths.md#path-price_lead)

在共整合市場中，將共同永久價格創新的變異按正交衝擊來源拆分。

> 計算示例｜正交後兩場對永久變動的負荷為3與4，單位變異下甲占9÷25＝36%。

**核對方式**　將各場貢獻相加核對共同趨勢變異。

**判讀限制**　不存在共同隨機趨勢時，此分解缺乏基礎。

延伸查閱　[Hasbrouck｜跨市場價格發現](https://doi.org/10.1111/j.1540-6261.1995.tb04054.x) · [statsmodels｜向量誤差修正模型](https://www.statsmodels.org/stable/generated/statsmodels.tsa.vector_ar.vecm.VECM.html)

<a id="note-lead_bounds"></a>

## 資訊占比的排序敏感度（IS bounds）

**定義與計算** · [回導讀](paths.md#path-price_lead)

兩市場殘差相關時交換Cholesky排序，報告同一場所占比區間。

> 計算示例｜甲先排為72%，甲後排為41%，排序跨度31個百分點。

**核對方式**　固定樣本與向量誤差修正模型，只改正交順序。

**判讀限制**　區間中點沒有抽樣信賴水準。

延伸查閱　[Hasbrouck｜跨市場價格發現](https://doi.org/10.1111/j.1540-6261.1995.tb04054.x) · [statsmodels｜向量誤差修正模型](https://www.statsmodels.org/stable/generated/statsmodels.tsa.vector_ar.vecm.VECM.html)

<a id="note-lead_adjust"></a>

## 價格偏離的修正分工（Adjustment loading）

**定義與計算** · [回導讀](paths.md#path-price_lead)

定義價差為現貨減永續，將前期偏離分別乘兩市場修正係數。

> 計算示例｜偏離10基點，係數−0.3及0.1，兩者貢獻−3與＋1基點，價差縮小4基點。

**核對方式**　核對共整合向量的符號及正規化。

**判讀限制**　還有短期衝擊時，實際價差未必同步收斂。

延伸查閱　[statsmodels｜向量誤差修正模型](https://www.statsmodels.org/stable/generated/statsmodels.tsa.vector_ar.vecm.VECM.html) · [Engle 與 Granger｜共整合與誤差修正](https://doi.org/10.2307/1913236)

<a id="note-lead_weak"></a>

## 長期參數的弱外生性（Weak exogeneity）

**定義與計算** · [回導讀](paths.md#path-price_lead)

對單一共整合關係，檢定某市場的誤差修正負荷是否為零。

> 計算示例｜估計0.02、標準誤0.04，統計量0.5，證據不足以拒絕零限制。

**核對方式**　另查短期落後項的聯合效果。

**判讀限制**　未拒絕零負荷不代表市場完全獨立。

延伸查閱　[statsmodels｜向量誤差修正模型](https://www.statsmodels.org/stable/generated/statsmodels.tsa.vector_ar.vecm.VECM.html) · [statsmodels｜Johansen 秩檢定](https://www.statsmodels.org/stable/generated/statsmodels.tsa.vector_ar.vecm.coint_johansen.html)

<a id="note-lead_response"></a>

## 累積衝擊反應（Impulse response）

**定義與計算** · [回導讀](paths.md#path-price_lead)

對價格差分模型施加已識別的單位衝擊，累加各期報酬反應求價格效果。

> 計算示例｜首三期反應5、−2、1基點，累積4基點。

**核對方式**　更換衝擊識別順序並檢查區間。

**判讀限制**　未識別的殘差相關不可當作結構因果。

延伸查閱　[statsmodels｜向量誤差修正模型](https://www.statsmodels.org/stable/generated/statsmodels.tsa.vector_ar.vecm.VECM.html) · [Hasbrouck｜跨市場價格發現](https://doi.org/10.1111/j.1540-6261.1995.tb04054.x)

<a id="note-lead_cross"></a>

## 跨報價幣的價格傳導（FX adjustment）

**定義與計算** · [回導讀](paths.md#path-price_lead)

同時點將穩定幣報價乘以其美元匯率，再與直接美元報價比較。

> 計算示例｜甲報50000 USDT，匯率0.998，折49900美元，較乙49950低50美元。

**核對方式**　對照兩邊可見買賣價及匯率時間。

**判讀限制**　匯率取自同一待測幣對會造成循環推算。

延伸查閱　[BIS 加密資產期現價差](https://www.bis.org/publications/working-paper-1087-crypto-carry) · [穩定幣與擠兌風險](https://www.bis.org/publications/working-paper-1164-public-information-and-stablecoin-runs)

<a id="note-lead_index"></a>

## 指數成分的機械連動（Leave one venue out）

**定義與計算** · [回導讀](paths.md#path-price_lead)

剔除待評估場所並重整剩餘權重，分離自我引用對同步性的影響。

> 計算示例｜甲占40%且漲1%，其他不動，固定權重下指數漲0.4%，去甲後為0%。

**核對方式**　重建當時的成分表與異常價規則。

**判讀限制**　指數內含甲的價格，整體相關會混入機械連動。

延伸查閱　[Binance USDⓈ-M｜指數成分與權重](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Query-Index-Price-Constituents) · [Hasbrouck｜跨市場價格發現](https://doi.org/10.1111/j.1540-6261.1995.tb04054.x)

<a id="note-fund_cap"></a>

## 費率截斷（Funding clamp）

**定義與計算** · [回導讀](paths.md#path-perp_rules)

若規格直接對原始費率設上下限，先取原值與下限的較大值，再取與上限的較小值。

> 計算示例｜原值0.18%，上限0.10%、下限−0.08%，適用值0.10%，截去8基點。

**核對方式**　分辨最終費率上限與內層利差限制。

**判讀限制**　不同市場套用限制的順序可能不同。

延伸查閱　[Binance USDⓈ-M｜費率上下限與間隔異動](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-Info) · [Bybit｜資金費用結算](https://www.bybit.com/en/help-center/article/Funding-fee-calculation)

<a id="note-fund_floor"></a>

## 非對稱下限（Asymmetric floor）

**定義與計算** · [回導讀](paths.md#path-perp_rules)

將負費率的絕對值與下限絕對值比較，保留原本收付方向。

> 計算示例｜原值−0.09%，下限−0.04%，名義額20000，按下限計的費用絕對額8。

**核對方式**　按平台多空正負慣例核對入帳方。

**判讀限制**　用正上限的相反數取代負下限會造成差額。

延伸查閱　[Binance USDⓈ-M｜費率上下限與間隔異動](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-Info) · [Binance USDⓈ-M｜歷史結算費率](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)

<a id="note-fund_plateau"></a>

## 觸限比例與截尾（Censoring）

**定義與計算** · [回導讀](paths.md#path-perp_rules)

用每次結算當時的有效限制，計算已知限制下費率等於邊界的次數。

> 計算示例｜12期中2期缺上限，餘下10期有4期等於上限，已知觸限率40%。

**核對方式**　核對小數精度和是否只是顯示四捨五入。

**判讀限制**　觸限值無法還原未受限費率的大小。

延伸查閱　[Binance USDⓈ-M｜費率上下限與間隔異動](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-Info) · [Binance USDⓈ-M｜歷史結算費率](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)

<a id="note-fund_switch"></a>

## 動態結算的頻率效果（Interval switch）

**定義與計算** · [回導讀](paths.md#path-perp_rules)

固定單次費率和本金，只替換結算間隔，估計頻率改變的貢獻。

> 計算示例｜每次2基點，完整24小時由8小時一次變4小時一次，累計由6升至12基點。

**核對方式**　以生效後首個結算時間確認過渡日次數。

**判讀限制**　費率同步改變時，頻率效果不等於總費用變動。

延伸查閱　[Binance USDⓈ-M｜費率上下限與間隔異動](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-Info) · [Binance USDⓈ-M｜歷史結算費率](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)

<a id="note-fund_sparse"></a>

## 異動清單的覆蓋範圍（Adjustment scope）

**定義與計算** · [回導讀](paths.md#path-perp_rules)

分開全合約名單與只列異動商品的回傳，依合約識別碼左連接。

> 計算示例｜100種合約，異動表有8種相符，其餘92種須回查基準規格。

**核對方式**　保存端點語義、擷取日期及原始回傳。

**判讀限制**　未列在異動表不表示該商品費率為零。

延伸查閱　[Binance USDⓈ-M｜費率上下限與間隔異動](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-Info) · [Binance USDⓈ-M｜合約資訊](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Exchange-Information)

<a id="note-fund_step"></a>

## 結算瞬間的曝險差（Position snapshot）

**定義與計算** · [回導讀](paths.md#path-perp_rules)

以規定快照時的名義額乘實際費率，與時間平均曝險估值比較。

> 計算示例｜平均曝險3000、結算快照5000，費率0.02%，兩估值相差0.4。

**核對方式**　依結算流水核對部位變動的入帳順序。

**判讀限制**　只有分鐘級持倉時無法確定秒級快照數量。

延伸查閱　[Bybit｜資金費用結算](https://www.bybit.com/en/help-center/article/Funding-fee-calculation) · [Binance USDⓈ-M｜歷史結算費率](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)

<a id="note-index_weight"></a>

## 指數單一來源敏感度（Constituent sensitivity）

**定義與計算** · [回導讀](paths.md#path-perp_rules)

固定權重的算術價格指數中，某成分價格變動乘其權重即點數貢獻。

> 計算示例｜權重0.15的來源報價多40，其餘不變，指數多6點。

**核對方式**　查看是否先進行匯率換算或離群價處理。

**判讀限制**　使用中位數或權重動態調整時，線性近似可能失效。

延伸查閱　[Binance USDⓈ-M｜指數成分與權重](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Query-Index-Price-Constituents) · [CME｜比特幣期貨結算基準](https://www.cmegroup.com/education/courses/event-contracts-underlying-markets/what-are-bitcoin-futures)

<a id="note-index_drop"></a>

## 成分停更與權重重分配（Renormalization）

**定義與計算** · [回導讀](paths.md#path-perp_rules)

在排除失效來源並按比例分攤的假設下，將有效權重除以剩餘權重和。

> 計算示例｜原權重50%、30%、20%，末項剔除後第一項變62.5%。

**核對方式**　比對實際規則採剔除、凍結或備援價。

**判讀限制**　若平台保留最後價格，不能直接套用重分配。

延伸查閱　[Binance USDⓈ-M｜指數成分與權重](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Query-Index-Price-Constituents) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-index_band"></a>

## 指數離群值裁切（Winsorization）

**定義與計算** · [回導讀](paths.md#path-perp_rules)

依假設規格將偏離參考價過大的成分限制於容許帶，保留裁切前後數值。

> 計算示例｜中位價100，容許偏離2%，成分報108，裁切為102，差6。

**核對方式**　確認偏離基準是否包含待檢成分。

**判讀限制**　多個來源同時偏移時，中位價也可能失真。

延伸查閱　[Binance USDⓈ-M｜指數成分與權重](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Query-Index-Price-Constituents) · [CME｜比特幣期貨結算基準](https://www.cmegroup.com/education/courses/event-contracts-underlying-markets/what-are-bitcoin-futures)

<a id="note-index_basis"></a>

## 換籃造成的基差變化（Reconstitution）

**定義與計算** · [回導讀](paths.md#path-perp_rules)

在同一行情上同時計算新舊指數，將永續價格與指數的點差變化拆開。

> 計算示例｜永續103，舊指數100、新指數101.5，點差由3縮至1.5。

**核對方式**　固定成分報價時間並保存兩版權重。

**判讀限制**　跨時比較會同時混入市場價格移動。

延伸查閱　[Binance USDⓈ-M｜指數成分與權重](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Query-Index-Price-Constituents) · [BIS 加密資產期現價差](https://www.bis.org/publications/working-paper-1087-crypto-carry)

<a id="note-mine_yield"></a>

## 每 PH/s 一天生產多少收入？

**定義與計算** · [回導讀](paths.md#path-mining)

估計全網當日補貼與費用總額，除以同期平均算力，統一換成每 PH/s 每日收入。

> 計算示例｜每日合計 500 BTC、全網 500 EH/s 即 500,000 PH/s，每 PH/s 每天約 0.001 BTC。

**核對方式**　分清算力單位及採樣天數，另外列出礦池費。

**判讀限制**　短期出塊有運氣成分，期望份額與礦池實收會有差距。

延伸查閱　[Hashrate Index｜單位算力收入](https://data.hashrateindex.com/bitcoin-compute-data/bitcoin-hashprice-index) · [Glassnode｜比特幣挖礦指標](https://docs.glassnode.com/basic-api/endpoints/mining)

<a id="note-mine_reward"></a>

## 補貼減半時，費用要增加多少才補得回？

**定義與計算** · [回導讀](paths.md#path-mining)

以每區塊為單位，固定出塊數和幣價，比較補貼加平均手續費的差額。

> 計算示例｜原為 6.25 加 0.5，減半後要讓 3.125 加上費用仍達 6.75，費用需達 3.625 BTC。

**核對方式**　並列每區塊費用中位數與均值，辨識少數異常大額區塊。

**判讀限制**　一次熱門鑄造活動的費用無法代表後續需求。

延伸查閱　[Bitcoin.org｜區塊補貼減半](https://bitcoin.org/en/halving) · [Coinbase 研究｜減半後交易費與市場](https://www.coinbase.com/en-au/institutional/research-insights/research/weekly-market-commentary/weekly-2024-04-26)

相關紀錄　[2024-04-20　第四次減半與手續費激增](cases.md#cases-fourth_halving)

<a id="note-mine_epoch"></a>

## 算力撤離後難度會立即跟著調降嗎？

**定義與計算** · [回導讀](paths.md#path-mining)

在難度固定的區段，平均出塊等待時間與算力成反比。另記距離下一次 2,016 區塊調整的剩餘高度。

> 計算示例｜原期望 10 分鐘，算力只剩八成，理論等待變為 12.5 分鐘。若還有 120 塊，約需 25 小時。

**核對方式**　比對區塊高度、過去難度與實際間隔分布。

**判讀限制**　算力會回流，下一次難度取決於調整區間的實際時間。

延伸查閱　[Bitcoin 開發指南｜難度調整](https://developer.bitcoin.org/devguide/block_chain.html) · [Glassnode｜比特幣挖礦指標](https://docs.glassnode.com/basic-api/endpoints/mining)

<a id="note-mine_sale"></a>

## 礦工地址餘額減少能推算賣壓嗎？

**待驗證假說** · [回導讀](paths.md#path-mining)

先拆開礦池分帳、內部調撥與轉入交易所，將無法分類的轉出單列，再找成交佐證。

> 計算示例｜轉出 90 BTC 中 60 是分帳、20 是內轉、10 到交易所，可追蹤的入所量占 11.11%。

**核對方式**　比較不同標籤版本，保留未辨識去向與是否借貸的註記。

**判讀限制**　入所後仍可當擔保品，無法直接確認已賣數量。

延伸查閱　[Glassnode｜比特幣挖礦指標](https://docs.glassnode.com/basic-api/endpoints/mining) · [Glassnode｜實體與地址](https://docs.glassnode.com/basic-api/endpoints/entities) · [Glassnode 交易與實體統計](https://docs.glassnode.com/basic-api/endpoints/transactions)

相關紀錄　[礦工收入與供給壓力](relations.md#relations-miner_supply)

<a id="note-etf_create"></a>

## 基金資產增加有多少來自新增股份？

**定義與計算** · [回導讀](paths.md#path-fund_flows)

把期末資產減期初資產，拆成期初股數乘淨值變動，加上股數變動乘期末淨值。後者近似淨申贖。

> 計算示例｜100 股每股 20 變為 110 股每股 22，資產增 420，其中重估 200、股數效果 220。

**核對方式**　校正分割與配息，另核對基金公布的每日股份及申贖價。

**判讀限制**　日內多筆申贖若價格不同，期末估值無法還原真實現金流。

延伸查閱　[iShares｜IBIT 股份與籃子資料](https://www.ishares.com/us/products/333011/ishares-bitcoin-trust-etf) · [ICI｜基金發行、贖回及次級交易](https://www.ici.org/faqs/faqs_etfs)

相關紀錄　[2024-01-09　SEC 帳號誤訊與隔日正式公告](cases.md#cases-sec_post) · [基金申贖與跨基金輪動](relations.md#relations-issuer_flow)

<a id="note-etf_secondary"></a>

## ETF 成交熱絡一定有新錢流入嗎？

**定義與計算** · [回導讀](paths.md#path-fund_flows)

將次級市場成交股數與一級市場淨發行股數分欄，同時保留申購與贖回的毛額。

> 計算示例｜成交 800 萬股，申購與贖回各 30 萬股，淨發行為 0 股，一級雙向合計 60 萬股。

**核對方式**　對齊基金代碼、結算日與交易日，分開列毛額和淨額。

**判讀限制**　只公布淨值與淨增股數時，無法重建雙向毛額。

延伸查閱　[ICI｜基金發行、贖回及次級交易](https://www.ici.org/faqs/faqs_etfs) · [iShares｜基金市價、淨值與折溢價](https://www.ishares.com/us/investor-education/etf-education/etf-premiums-and-discounts)

<a id="note-etf_rotation"></a>

## 兩檔基金一進一出能證明機構換倉嗎？

**待驗證假說** · [回導讀](paths.md#path-fund_flows)

同範圍加總有正負號的淨申贖，再用絕對值合計描述相互抵銷的程度。

> 計算示例｜甲流入 9 億、乙流出 8 億，合計淨流入 1 億，兩檔變動絕對值共 17 億。

**核對方式**　補齊其他同資產基金並比對結算時間，另查公開持倉的申報基準日。

**判讀限制**　即使金額相等也可能是不同客群，彙總流量不能指認同一機構。

延伸查閱　[ICI｜基金發行、贖回及次級交易](https://www.ici.org/faqs/faqs_etfs) · [iShares｜IBIT 股份與籃子資料](https://www.ishares.com/us/products/333011/ishares-bitcoin-trust-etf) · [美國 SEC｜13F 持倉申報資料](https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets)

相關紀錄　[基金申贖與跨基金輪動](relations.md#relations-issuer_flow)

<a id="note-heat_distance"></a>

## 標記價離下方清算帶還有多遠？

**定義與計算** · [回導讀](paths.md#path-heatmap)

用標記價到價帶最近邊界的距離除以標記價，已落在帶內時距離記零。

> 計算示例｜標記價 60,000，價帶 57,000 至 58,200，最近距離 1,800，相對距離 3%。

**核對方式**　並列最新成交價和標記價，依合約確認真正的清算觸發基準。

**判讀限制**　價帶來自估計，最短距離無法表示被清算機率。

延伸查閱　[CoinGlass｜清算熱力圖的估計方式](https://www.coinglass.com/legend/indicators/liquidation-heatmap) · [派網強制平倉機制](https://www.pionex.com/blog/zh/%E5%BC%B7%E5%88%B6%E5%B9%B3%E5%80%89/) · [Bybit｜分級維持保證金](https://www.bybit.com/en/help-center/article/Maintenance-Margin-USDT-Contract)

相關紀錄　[2021-05-19　交易所流入與槓桿回落](cases.md#cases-may_flush) · [估計熱區與實際事件](relations.md#relations-heat_test)

<a id="note-meme_float"></a>

## 第一批持幣者究竟控制多少可轉移籌碼？

**定義與計算** · [回導讀](paths.md#path-meme_launch)

在首個可交易區塊固定快照，排除已識別的池子、銷毀及鎖倉地址，分子分母一致處理。

> 計算示例｜總量 1,000 萬枚，池子 300 萬、鎖倉 200 萬且不重疊，前五個一般地址占 250 萬，調整後為 50%。

**核對方式**　另列未辨識合約的餘額，公布包含與排除兩種結果。

**判讀限制**　單一託管地址可代持多人資產，地址占比無法直接代表控制權。

延伸查閱　[Chainalysis｜新代幣流動性及可疑交易研究](https://www.chainalysis.com/blog/crypto-market-manipulation-wash-trading-pump-and-dump-2025/) · [Glassnode｜實體與地址](https://docs.glassnode.com/basic-api/endpoints/entities)

相關紀錄　[早期集中與退出壓力](relations.md#relations-meme_sale)

<a id="note-meme_fund"></a>

## 早期買家的資金來自同一處，證據有多強？

**待驗證假說** · [回導讀](paths.md#path-meme_launch)

取首買前最後一筆主要入金，先標註交易所與跨鏈橋，再比較共同來源的買家數及金額。

> 計算示例｜20 個首買地址有 12 個同源，其中 9 個經公共出金服務，剩 3 個占全部 15%。

**核對方式**　以同鏈同期其他新幣的公共出金比例作對照。

**判讀限制**　共同水龍頭、空投或代付手續費都可能連起無關地址。

延伸查閱　[Glassnode｜實體與地址](https://docs.glassnode.com/basic-api/endpoints/entities) · [Chainalysis｜新代幣流動性及可疑交易研究](https://www.chainalysis.com/blog/crypto-market-manipulation-wash-trading-pump-and-dump-2025/) · [Chainalysis｜可疑代幣的篩選限制](https://www.chainalysis.com/blog/crypto-crime-2024-pump-and-dump/)

<a id="note-cash_bridge"></a>

## 央行總資產增加時，銀行準備金為何可能減少？

**定義與計算** · [回導讀](paths.md#path-world_liquidity)

按資產負債表恆等式，由總資產變動扣掉政府存款、逆回購與其餘非準備金負債和資本變動。

> 計算示例｜同以十億美元計，資產增 30、政府存款增 50、逆回購減 8、其他不變，準備金減 12。

**核對方式**　對齊同一報表的週三時點或週平均，回算準備金欄。

**判讀限制**　漏列流通貨幣等項目時，簡式會留下殘差。

延伸查閱　[聯準會｜準備金變動的會計項目](https://www.federalreserve.gov/monetarypolicy/bst_table1popup.htm) · [聯準會研究 2020 年美債流動性](https://www.federalreserve.gov/econres/notes/feds-notes/treasury-market-functioning-during-the-covid-19-outbreak-evidence-from-collateral-re-use-20201204.html)

相關紀錄　[2020-03-12　全球流動性緊縮與 BTC 急跌](cases.md#cases-black_thursday) · [準備金與美元融資價格](relations.md#relations-usd_funding)

<a id="note-dollar_weight"></a>

## 兩種美元指數為何會給出相反方向？

**定義與計算** · [回導讀](paths.md#path-world_liquidity)

先統一為一美元能換取的外幣量，再用各貨幣對數變動乘權重，近似比較籃子差異。

> 計算示例｜兩種外幣的美元對數變動為正 2% 和負 1%，第一種權重從 60% 降至 20%，合成值由正 0.8% 變負 0.4%。

**核對方式**　保存基期、權重版本與涵蓋貨幣，區分 Fed 廣義指數和 DXY。

**判讀限制**　歷史修訂後的權重不代表交易當天已經公布。

延伸查閱　[聯準會｜美元指數權重與修訂](https://www.federalreserve.gov/econres/notes/ifdp-notes/Revisions_to_the_Federal_Reserve_Dollar_Indexes_Jan_2019.pdf) · [ALFRED 歷次發布資料](https://fred.stlouisfed.org/docs/api/fred/alfred.html)

<a id="note-real_yield"></a>

## 十年美債殖利率上升是實質利率還是通膨補償？

**定義與計算** · [回導讀](paths.md#path-world_liquidity)

同天期名目殖利率減抗通膨公債實質殖利率，先看差值的基點變動再解讀。

> 計算示例｜名目由 4.2% 升至 4.4%，實質由 1.9% 升至 2.2%，損益兩平通膨率由 2.3% 降至 2.2%。

**核對方式**　確定同一美國營業日，排除假期沿用舊報價。

**判讀限制**　通膨風險溢酬及流動性差異也會改變這個利差。

延伸查閱　[FRED｜十年損益兩平通膨率](https://fred.stlouisfed.org/series/T10YIE) · [美國勞工統計局 CPI 技術說明](https://www.bls.gov/cpi/technical-notes/)

<a id="note-sofr_pressure"></a>

## 隔夜融資尾端變貴，中位數看得出來嗎？

**待驗證假說** · [回導讀](paths.md#path-world_liquidity)

比較 SOFR 第 99 百分位與成交量加權中位數的差距，同時記錄總量及月底因素。

> 計算示例｜中位數始終 5.30%，第 99 百分位從 5.40% 到 5.65%，尾差由 10 擴大到 35 基點。

**核對方式**　按公布日對齊並和相同季底位置比較，檢查成交量是否同步下滑。

**判讀限制**　美債擔保市場的尾端壓力無法直接等同幣圈美元借款利率。

延伸查閱　[紐約聯準銀行｜擔保隔夜融資利率方法](https://www.newyorkfed.org/markets/reference-rates/sofr) · [紐約聯準銀行｜隔夜基準計算與分位數](https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates) · [聯準會｜準備金變動的會計項目](https://www.federalreserve.gov/monetarypolicy/bst_table1popup.htm)

相關紀錄　[準備金與美元融資價格](relations.md#relations-usd_funding)

<a id="note-launch_float"></a>

## 上市首日實際可出售量和公告流通量差多少？

**定義與計算** · [回導讀](paths.md#path-listing)

將已發行流通量按可領取、可轉移、可入所條件逐層核減，同一批代幣不可扣兩次。

> 計算示例｜流通 1,000 萬，已含待領 300 萬和不可轉移 200 萬，兩者重疊 50 萬，剩 550 萬。

**核對方式**　核對空投領取區塊、各鏈存款開放時點及做市借幣條款。

**判讀限制**　可移轉上限沒有反映持有人是否願意出售。

延伸查閱　[Binance Research｜低流通與完全稀釋估值](https://www.binance.com/es/research/analysis/low-float-and-high-fdv-how-did-we-get-here) · [Coinbase｜新資產開放交易階段](https://help.coinbase.com/en-au/coinbase/trading-and-funding/advanced-trade/new-asset-listings) · [OpenZeppelin 代幣歸屬](https://docs.openzeppelin.com/contracts/5.x/api/finance)

<a id="note-launch_range"></a>

## 上市首筆成交偏離後續價格多少？

**待驗證假說** · [回導讀](paths.md#path-listing)

事先固定開盤後的觀察分鐘，以後續成交量加權均價對首筆成交估計開盤偏離和方向。

> 計算示例｜首筆 15，後續 100 枚成交於 12、300 枚於 14，均價 13.5，首筆相對溢價 11.11%。

**核對方式**　同步報告首筆數量、時間窗內無成交秒數和價差。

**判讀限制**　用事後均價衡量偏離無法在首筆成交前知道合理價格。

延伸查閱　[Coinbase｜開盤集合競價](https://help.coinbase.com/en/exchange/trading-and-funding/what-is-auction-mode-) · [Hasbrouck｜跨市場價格發現](https://doi.org/10.1111/j.1540-6261.1995.tb04054.x)

相關紀錄　[試撮修訂與開盤偏離](relations.md#relations-opening)

<a id="note-surface_curve"></a>

## 相同到期日的兩翼波動率有多彎？

**定義與計算** · [回導讀](paths.md#path-options_surface)

以相同絕對 Delta 的買權與賣權隱含波動率平均減去平值波動率，作為簡化蝶式報價。

> 計算示例｜兩翼為 72% 和 64%，平值 61%，平均翼部高 7 個波動率百分點。

**核對方式**　統一遠期平值、Delta 約定、報價時刻與到期日。

**判讀限制**　曲面彎度未提供方向，兩翼流動性很差時中價也不可靠。

延伸查閱　[CME｜履約價別波動率與敏感度](https://www.cmegroup.com/articles/2025/unlocking-volatility-trading-with-strike-level-greeks.html) · [CME 波動率偏斜口徑](https://www.cmegroup.com/education/courses/introduction-to-cvol/introduction-to-cvol-skew)

<a id="note-expiry_theta"></a>

## 到期前的時間耗損能用固定日額外推嗎？

**定義與計算** · [回導讀](paths.md#path-options_surface)

固定標的與波動率，按每日更新的 Theta 分段估算多頭時間價值耗損，與固定起點估值比較。

> 計算示例｜最後三段每日估計減 2、3、5 元，合計 10 元。固定首日只估 6 元，少算 4 元。

**核對方式**　檢查日曆日或交易日基準、到期秒數與各段重新估值。

**判讀限制**　Theta 本身會變，若現貨和波動率同時變動，無法直接用價格差歸因。

延伸查閱　[OIC 選擇權敏感度](https://www.optionseducation.org/advancedconcepts/understanding-options-greeks) · [CME｜履約價別波動率與敏感度](https://www.cmegroup.com/articles/2025/unlocking-volatility-trading-with-strike-level-greeks.html)

<a id="note-expiry_inverse"></a>

## 反向 BTC 買權到期實收幾枚幣？

**定義與計算** · [回導讀](paths.md#path-options_surface)

以交割指數高於履約價的正差除以交割指數，再乘合約幣數，另列權利金與結算費。

> 計算示例｜履約 50,000、交割 62,500，每口 1 BTC，兩口到期毛額 0.4 BTC。

**核對方式**　重建平台公布的交割均價窗，別用最後一筆現貨代替。

**判讀限制**　線性穩定幣結算合約使用不同支付單位，不能照套。

延伸查閱　[Deribit｜反向選擇權規格](https://support.deribit.com/hc/en-us/articles/31424939096093-Inverse-Options) · [Deribit｜交割指數及時間窗](https://support.deribit.com/hc/en-us/articles/29734325712413-Settlement)

相關紀錄　[到期曝險與交割](relations.md#relations-expiry)

<a id="note-btc_relative"></a>

## BTC 上漲時，ETH 相對表現如何？

**定義與計算** · [回導讀](paths.md#path-cross_asset)

在相同報價幣與同步起訖下，用 ETH 的總報酬倍數除以 BTC 的總報酬倍數再減一。

> 計算示例｜BTC 漲 10%、ETH 漲 4%，ETH 相對 BTC 變動為 1.04÷1.10−1，約 −5.45%。

**核對方式**　核對直接 ETH/BTC 交易對與兩條美元報價的差異。

**判讀限制**　相對跌幅無法證明投資人實際把 ETH 換成 BTC。

延伸查閱　[相對強度比值](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/price-relative-relative-strength) · [耶魯大學收錄的加密資產共同因子研究](https://economics.yale.edu/research/common-risk-factors-cryptocurrency)

相關紀錄　[BTC 上漲與合約擴張](relations.md#relations-btc_price)

<a id="note-gold_control"></a>

## 黃金與 BTC 同漲有多少可由美元走弱解釋？

**待驗證假說** · [回導讀](paths.md#path-cross_asset)

用先前資料估各資產對美元指數的敏感度，從當期報酬扣掉共同美元因子，再比較殘差。

> 計算示例｜美元跌 1%，黃金與 BTC 的敏感度為 −0.6 和 −1.5，實漲 0.8% 及 2%，剩正 0.2% 和正 0.5%。

**核對方式**　用相同收盤時刻，另加入實質利率與美股因子做敏感度檢查。

**判讀限制**　因子係數會隨市場改變，殘差包含其他共同因素。

延伸查閱　[世界黃金協會｜黃金與比特幣的跨資產對照](https://www.gold.org/goldhub/gold-focus/2024/08/why-bitcoin-isnt-new-gold) · [聯準會｜美元指數權重與修訂](https://www.federalreserve.gov/econres/notes/ifdp-notes/Revisions_to_the_Federal_Reserve_Dollar_Indexes_Jan_2019.pdf) · [耶魯大學收錄的加密資產共同因子研究](https://economics.yale.edu/research/common-risk-factors-cryptocurrency)

<a id="note-cycle_underwater"></a>

## 從高點回本和從谷底反彈各花多久？

**定義與計算** · [回導讀](paths.md#path-cycle_history)

固定收盤價高點，記錄到谷底的天數與首次收復高點的日期，分開下跌期和修復期。

> 計算示例｜第 0 天為 100，第 20 天最低 60，第 75 天首度收回 100，修復 55 天，總水下期 75 天。

**核對方式**　查是否使用盤中價，明確處理同高與重複高點。

**判讀限制**　谷底需後續資料才能確認，當天只能知道距離舊高多久。

延伸查閱　[Glassnode｜歷次減半區間比較](https://research.glassnode.com/the-week-onchain-week-17-2024/) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

相關紀錄　[趨勢盤的動態網格](reviews.md#reviews-grid_lock)

<a id="note-cycle_dominance"></a>

## 穩定幣擴張會讓 BTC 市占率看似下降嗎？

**定義與計算** · [回導讀](paths.md#path-cycle_history)

在相同幣種集合中計算含、扣穩定幣兩種市占率，另標記重複的跨鏈映射資產。

> 計算示例｜BTC 市值 600、其他波動資產 300、穩定幣 100，含穩定幣為 60%，剔除後為 66.67%。

**核對方式**　留存當期資產分類表和缺失幣種，確認分母是否含包裝資產。

**判讀限制**　穩定幣分類改動時，前後市占差可能只來自口徑變更。

延伸查閱　[CoinGecko｜比特幣市占率及分母](https://www.coingecko.com/en/charts/bitcoin-dominance/) · [Circle 儲備揭露](https://www.circle.com/transparency)

相關紀錄　[市占與牛熊輪動階段](relations.md#relations-cycle_breadth)

<a id="note-cycle_stage"></a>

## 小幣輪動是全面擴散還是少數大幣拉動？

**待驗證假說** · [回導讀](paths.md#path-cycle_history)

事先固定階段判準，依流通市值分層觀察跑贏 BTC 的比例及其跨層變化。

> 計算示例｜大幣組 8/10、小幣組 18/90 勝過 BTC，整體 26%，兩組等權平均卻有 50%。

**核對方式**　比較不同分界、固定成分與逐期成分，保留下市樣本。

**判讀限制**　上市天數與流動性分布差異可能造成假輪動。

延伸查閱　[耶魯大學收錄的加密資產共同因子研究](https://economics.yale.edu/research/common-risk-factors-cryptocurrency) · [市場廣度指標](https://chartschool.stockcharts.com/table-of-contents/market-indicators/introduction-to-market-indicators) · [CoinGecko｜比特幣市占率及分母](https://www.coingecko.com/en/charts/bitcoin-dominance/)

相關紀錄　[選幣排名跨年度失效](reviews.md#reviews-regime_decay) · [熱門幣輪動與下市偏誤](reviews.md#reviews-rotation_control) · [市占與牛熊輪動階段](relations.md#relations-cycle_breadth)

<a id="note-news_latency"></a>

## 市場反應延遲和資料收錄延遲怎麼分？

**定義與計算** · [回導讀](paths.md#path-news_timeline)

同時記錄首發、首次抓到及首次達到預定異常門檻的交易時刻，分開計算兩種時差。

> 計算示例｜12:00:00 發文、12:00:18 入庫、12:00:12 價格異動。市場晚 12 秒，資料卻晚於異動 6 秒。

**核對方式**　對齊來源時間精度，保存平台與資料商的接收時鐘。

**判讀限制**　若來源僅精確到分鐘，無法聲稱秒級領先。

延伸查閱　[GDELT｜事件提及與記錄時間](https://data.gdeltproject.org/documentation/GDELT-Event_Codebook-V2.0.pdf) · [MacKinlay｜事件研究法](https://www.bu.edu/econ/files/2011/01/MacKinlay-1996-Event-Studies-in-Economics-and-Finance.pdf)

<a id="note-news_retract"></a>

## 澄清後回吐了原本多少漲幅？

**待驗證假說** · [回導讀](paths.md#path-news_timeline)

用消息前價格、澄清前最後可見價格及固定澄清後時點，計算反向變動占原先變動的比例。

> 計算示例｜由 100 漲至 108，澄清後回到 102，回吐 6÷8 即 75%。

**核對方式**　先確定更正的獨立時間戳，零初始變動時留空，超過全數回吐也保留原值。

**判讀限制**　更正附近若另有正式公告，回吐比例不能解釋為單一消息效果。

延伸查閱　[美國 SEC｜社群帳號未授權發文時間線](https://www.sec.gov/newsroom/speeches-statements/gensler-x-account) · [美國司法部｜SEC 帳號事件的時間資料](https://www.justice.gov/usao-dc/pr/fbi-arrests-alabama-man-january-2024-sec-x-hack-spiked-value-bitcoin) · [MacKinlay｜事件研究法](https://www.bu.edu/econ/files/2011/01/MacKinlay-1996-Event-Studies-in-Economics-and-Finance.pdf)

相關紀錄　[2024-01-09　SEC 帳號誤訊與隔日正式公告](cases.md#cases-sec_post) · [2025-04-07　關稅急跌與一小時後被否認的假消息](cases.md#cases-tariff_rumor) · [消息來源與澄清效果](relations.md#relations-correction)

<a id="note-pool_caps"></a>

## 供給上限和借款上限會同時卡住嗎？

**定義與計算** · [回導讀](paths.md#path-defi_network)

分別用供給上限減存款餘額、借款上限減借款餘額，再和可立即動用的池內資產比較。

> 計算示例｜供給 990 上限 1,000，借款 700 上限 800，新增存款空間 10，新增借款上限差額 100。

**核對方式**　確認是否停用上限、利息計入方式及代幣小數位。

**判讀限制**　達到存款上限不必然使既有存戶的提款停止。

延伸查閱　[Aave｜V3 借款及供給限制](https://aave.com/docs/aave-v3/overview) · [Aave 健康因子與清算](https://aave.com/help/borrowing/liquidations)

<a id="note-reg_clock"></a>

## 法案通過和真正生效差多久？

**定義與計算** · [回導讀](paths.md#path-regulation)

分開記錄三讀、公布、施行與申請期限四個日期。台灣的虛擬資產服務法在 2026 年 6 月 30 日三讀，7 月 22 日公布，主管機關預計 2027 年第一季施行。

> 計算示例｜6 月 30 日三讀到 7 月 22 日公布共 22 天。若 2027 年 3 月 31 日施行，離三讀已有 274 天。

**核對方式**　每個日期都留下公告網址。只有預計日期時標成預計，正式公告後另存一筆。

**判讀限制**　把預計施行日當成已經生效，或只用新聞標題的日期。

延伸查閱　[台灣虛擬資產服務法三讀｜中央社、華視](https://news.cts.com.tw/cna/money/202606/202606303049992.html) · [台灣九項子法草案重點｜鉅亨網](https://news.cnyes.com/news/id/6645579)

<a id="note-trend_state"></a>

## 怎麼判斷現在真的是大漲，不是只有比特幣在漲？

**待驗證假說** · [回導讀](paths.md#path-uptrend)

同時看三件事：比特幣在長期均線之上、多數幣也在自己的均線之上、成交金額沒有萎縮。三件都成立才標成大漲。

> 計算示例｜400 個幣有 320 個在 50 日均線之上，比例 80%。若只有 120 個，比例 30%，就算比特幣創新高也先不標成大漲。

**核對方式**　用當時可交易的幣算比例，已經下市的也要算。門檻先寫好，不看結果再改。

**判讀限制**　大漲結束後才回頭標出起點，當時根本看不出來。

延伸查閱　[Catching Crypto Trends 論文](https://abarbon.com/papers/catching-crypto-trends) · [合併九種長度趨勢的專案檢查](../../docs/STRATEGY_FEEDBACK_V0_1.md#合併九種長度的趨勢) · [簡單移動平均](../entries/indicator/sma.md)

相關紀錄　[買突破只在大漲時有效](reviews.md#reviews-rej_breakout)

<a id="note-grid_open"></a>

## 什麼行情才適合考慮開網格？

**待驗證假說** · [回導讀](paths.md#path-grid_rules)

先確認區間真的被來回碰過，再看區間寬度是不是平常波動的好幾倍，最後確認沒有明顯趨勢。三項都過才列入觀察。

> 計算示例｜最近 60 根高點 110、低點 100，平均波動 1.25，區間寬度是 8 倍。現價 105 位在正中間。

**核對方式**　用還沒開網格時的資料判斷。每次都同時記錄「同一時間只買一次」的結果當對照。

**判讀限制**　區間是看到後來的走勢才畫出來的，或只挑有成功來回的時段。

延伸查閱　[區間網格原研究](../../docs/CHANNEL_2140_METHODS_RESEARCH_V0_1.md) · [OKX｜合約網格常見問題](https://www.okx.com/en-au/help/futures-grid-bot-faq) · [波動指數（CHOP）](../entries/indicator/choppiness.md) · [平均趨向指標](../entries/indicator/adx.md)

相關紀錄　[跌深買進在扣成本前就虧](reviews.md#reviews-rej_meanrev) · [開網格條件與跌破下緣](relations.md#relations-grid_exit)

<a id="note-prelist_runup"></a>

## 上市公告前後的漲幅，一般人拿得到嗎？

**待驗證假說** · [回導讀](paths.md#path-launch_unlock)

把價格分成公告前、公告到開盤、開盤後三段。只有公告後看得到、買得到的那一段，才是一般人可能拿到的。2024 年的整理顯示，兩家大型平台的幣在上市前就先漲，之後的漲勢多半消退。

> 計算示例｜公告前 1.00、公告時 1.30、平台首筆 1.56、30 天後 1.01。從首筆買進虧 35.26%，從公告時買進虧 22.31%。

**核對方式**　確認公告前真的有可以交易的市場。沒有時不能假設可以先買。

**判讀限制**　用公告前的低價計算獲利，或把內線才知道的時間當成進場點。

延伸查閱　[RockawayX｜2024 年上市後價格](https://rockawayx.com/insights/bullish-or-bearish-what-really-happens-when-tokens-list-on-a-cex) · [交易所上市效果｜AFT 2025](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.AFT.2025.11)

相關紀錄　[放空新幣敗給少數暴漲](reviews.md#reviews-rej_new_short) · [上市前漲幅與放空風險](relations.md#relations-listing_tail)

<a id="note-unlock_window"></a>

## 解鎖前就開始跌，要怎麼和大盤分開？

**待驗證假說** · [回導讀](paths.md#path-launch_unlock)

Keyrock 看了一萬六千多次解鎖，認為壓力大約從前 30 天開始，解鎖後約 14 天趨穩。報告沒有做顯著性檢定，作者本身也是做市商，所以先當假說。

> 計算示例｜解鎖前 30 天幣跌 12%，同期 ETH 跌 5%，相對 ETH 是 0.88÷0.95−1，約跌 7.37%。

**核對方式**　同時比較沒有解鎖、市值和波動接近的幣。解鎖日期要用當時公告的版本。

**判讀限制**　同一個幣每個月都解鎖，前後期間重疊，卻當成獨立樣本。

延伸查閱　[Keyrock｜一萬六千次代幣解鎖](https://keyrock.com/from-locked-to-liquidity-what-16000-token-unlocks-teach-us/) · [交易所上市效果｜AFT 2025](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.AFT.2025.11)

<a id="note-liq_direction"></a>

## 怎麼把流動性說成寬鬆、收緊或看不出來？

**待驗證假說** · [回導讀](paths.md#path-liquidity_call)

先固定看 13 週的變化。淨流動性增加而且美元走弱，標成寬鬆。兩者都相反，標成收緊。其他情況一律標成看不出來。

> 計算示例｜13 週淨額增 1.2%、美元指數跌 0.8%，標成寬鬆。若淨額增 1.2%、美元漲 0.8%，標成看不出來。

**核對方式**　門檻和週數先寫好。每週保存當時的判斷，事後不改。

**判讀限制**　看到幣價漲了才選有利的週數，或把看不出來硬分成寬鬆。

延伸查閱　[聯準會｜H.4.1 每週資產負債表](https://www.federalreserve.gov/Releases/h41) · [聯準會｜美元指數權重與修訂](https://www.federalreserve.gov/econres/notes/ifdp-notes/Revisions_to_the_Federal_Reserve_Dollar_Indexes_Jan_2019.pdf) · [聯準會｜準備金變動的會計項目](https://www.federalreserve.gov/monetarypolicy/bst_table1popup.htm)

相關紀錄　[單位換算與流動性方向](relations.md#relations-liquidity_bridge)

<a id="note-stable_bills"></a>

## 穩定幣資金流入會影響美債利率嗎？

**待驗證假說** · [回導讀](paths.md#path-stablecoin_use)

BIS 的研究估計，35 億美元的流入會讓三個月國庫券利率當天低約 0.71 個基點，10 天內最多約 4 個基點。效果很小，也只集中在短天期。

> 計算示例｜若硬用直線放大，70 億美元當天約 1.42 個基點。離原本的樣本越遠，這種算法越不可靠。

**核對方式**　這是總體背景，不能拿來預測隔天幣價。

**判讀限制**　把利率小幅變化直接解釋成幣價會漲。

延伸查閱　[BIS｜穩定幣與安全資產價格](https://www.bis.org/publications/working-paper-1270-stablecoins-and-safe-asset-prices) · [聯準會｜準備金變動的會計項目](https://www.federalreserve.gov/monetarypolicy/bst_table1popup.htm)

<a id="note-cost_layers"></a>

## 礦工成本為什麼有好幾種數字？

**定義與計算** · [回導讀](paths.md#path-miner_cost)

先分三層：只算電費、加上其他現金支出、再加上折舊。CoinShares 估計 2025 年第四季上市礦工的現金成本約 79,995 美元，這個數字沒有包含折舊。

> 計算示例｜電費 50,000、其他現金 30,000、折舊 25,000 美元。幣價 90,000 時，現金多 10,000，全部成本卻虧 15,000。

**核對方式**　引用時寫明哪一季、哪些公司、有沒有折舊。

**判讀限制**　拿只算電費的數字和含折舊的數字直接比較。

延伸查閱　[CoinShares 礦工成本報導｜The Block](https://www.theblock.co/news/business/2026-03-26-bitcoin-miners-face-breakeven-pressure-as-ai-pivot-accelerates-coinshares-says-395259) · [Glassnode｜比特幣挖礦指標](https://docs.glassnode.com/basic-api/endpoints/mining)

相關紀錄　[成本分層與底部說法](relations.md#relations-miner_line)

<a id="note-cost_floor"></a>

## 幣價跌破礦工成本，就是底部嗎？

**待驗證假說** · [回導讀](paths.md#path-miner_cost)

成本會跟著變。礦工關機後難度下降，留下來的礦工每枚成本也會降低，所以成本線不是固定的地板。

> 計算示例｜難度降 10%，同一台機器每枚電費從 50,000 降到約 45,000 美元。

**核對方式**　列出每一次跌破的時間和之後的走勢，包含跌破後繼續跌的例子。

**判讀限制**　用事後的最低點挑一條剛好吻合的成本線。

延伸查閱　[CoinShares 礦工成本報導｜The Block](https://www.theblock.co/news/business/2026-03-26-bitcoin-miners-face-breakeven-pressure-as-ai-pivot-accelerates-coinshares-says-395259) · [Bitcoin 開發指南｜難度調整](https://developer.bitcoin.org/devguide/block_chain.html)

相關紀錄　[成本分層與底部說法](relations.md#relations-miner_line)

<a id="note-hash_slow"></a>

## 算力均線下彎，一定是礦工撐不下去嗎？

**待驗證假說** · [回導讀](paths.md#path-miner_cost)

常見做法是比較 30 天與 60 天算力均線。下彎也可能來自天候限電、機器更換，或轉做人工智慧機房。

> 計算示例｜30 天均線 950、60 天均線 1,000，短期低 5%。這只說明算力變少，沒有說明原因。

**核對方式**　查公司公告與難度調整，再和同期幣價分開看。

**判讀限制**　看到均線交叉就說礦工正在大量賣幣，沒有查轉入交易所的量。

延伸查閱　[2026 年 2 月急跌的三種說法](https://cointelegraph.com/features/what-crashed-bitcoin-three-theories-btc-trip-below-60k) · [Glassnode｜比特幣挖礦指標](https://docs.glassnode.com/basic-api/endpoints/mining)

相關紀錄　[2026-02-05　跌到 6 萬美元附近，原因沒有定論](cases.md#cases-february_flush)

<a id="note-data_etf"></a>

## ETF 每日流入的免費資料夠用嗎？

**定義與計算** · [回導讀](paths.md#path-free_data)

TFTC 提供 2024 年 1 月 11 日以來的每日資料檔，每天更新兩次。但數字修改後會蓋掉舊的，所以看不到第一天公布的值。

> 計算示例｜第一次公布流入 2.0 億，後來改成 1.6 億，差了 20%。用修改後的值測試，會以為當時就知道。

**核對方式**　從現在開始每天自己存一份。用過去的資料時，至少晚一天才使用，並寫明可能改過。

**判讀限制**　把修改後的歷史當成當時看到的數字。

延伸查閱　[TFTC｜ETF 資金流方法與資料檔](https://www.tftc.io/bitcoin-etf-flows/methodology) · [iShares｜IBIT 股份與籃子資料](https://www.ishares.com/us/products/333011/ishares-bitcoin-trust-etf)

<a id="note-data_forward"></a>

## 只有最近一個月的資料，該怎麼辦？

**定義與計算** · [回導讀](paths.md#path-free_data)

幣安官方的未平倉量歷史只提供最近一個月。想做長期測試，就要從今天開始自己存，不能用現在的值回填過去。

> 計算示例｜每 5 分鐘一筆，一天 288 筆。100 個幣一年約 1,051 萬筆。

**核對方式**　先算儲存量和請求次數是否在免費額度內。中斷的時段要標成缺少，不補零。

**判讀限制**　資料只存了三個月，就拿來說明整個牛熊循環。

延伸查閱　[帳戶數與持倉量的統計口徑](https://developers.binance.com/zh-CN/docs/catalog/core-trading-derivatives-trading-coin-m-futures/api/rest-api/market-data) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-habit_clean_cross"></a>

## 怎樣才算乾淨的假突破？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

CryptoCred 的定義是收盤穿過重要價位，很快又收回另一側，中間沒有回測或來回磨蹭。快和乾淨都要先換成數字。

> 計算示例｜價位 100，第一根收 101.5，兩根後收 99.2，中間最低 100.8。設定 3 根內、不碰 100.5 以下，這次符合。

**核對方式**　和專案測過的假突破放空比較，那一版沒有乾淨這個條件，結果不合格。新條件要用沒看過的資料。

**判讀限制**　先看到後來下跌，才說這次穿越很乾淨。

延伸查閱　[CryptoCred｜乾淨的兩次穿越 2019](https://www.youtube.com/watch?v=owF4u48hUKI) · [假突破放空與網格原始判讀](../../docs/STRATEGY_FEEDBACK_V0_1.md#第十三筆真實輸入)

相關紀錄　[假突破放空只是少虧](reviews.md#reviews-rej_false_break) · [乾淨假突破與舊測試](relations.md#relations-false_break_tested)

<a id="note-habit_news_reaction"></a>

## 利多出來卻不漲，代表什麼？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

GCR 的貼文整理提到，市場對消息的反應比消息本身重要。先找同類消息平常的漲跌，再看這次差多少。內容是別人轉述。

> 計算示例｜同類利多平常一小時漲 2%、標準差 0.5%，這次只漲 0.1%，低了約 3.8 個標準差。

**核對方式**　消息可能早就走漏。要先看公布前的漲幅，再和沒有消息的時段比較。

**判讀限制**　只找事後下跌的利多，沒有統計利多不漲後又上漲的次數。

延伸查閱　[GCR 貼文整理，轉述](https://cryptonarratives.substack.com/p/compilation-of-the-best-gcr-nuggets) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

相關紀錄　[法規預期與市場反應](relations.md#relations-news_expect)

<a id="note-habit_level_wear"></a>

## 同一個支撐被測試越多次，會越強還是越弱？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

CryptoCred 在教學影片裡認為第一次測試最好，次數越多越弱，因為想買的人已經買完。先固定價位的寬度和兩次測試至少隔幾根，再依次數分組。

> 計算示例｜第一次測試 50 次守住 30 次，守住率 60%。第三次以後 20 次守住 9 次，只有 45%。

**核對方式**　守住的定義要先寫好，例如 10 根內先漲 1 倍 ATR。和附近的普通價位比較，才知道支撐有沒有用。

**判讀限制**　等價格跌破後才回頭數測試次數，或把連續幾根碰到同一價位算成好幾次。

延伸查閱　[CryptoCred｜支撐壓力新版課程，影片摘要](https://www.youtube.com/watch?v=j5pBnAiQz-c) · [CryptoCred｜支撐壓力早期課程，影片摘要](https://www.youtube.com/watch?v=azB9Q_9MYsI)

<a id="note-habit_quiet_box"></a>

## Peter Brandt 的長方形突破，具體要多久、多窄、多安靜？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

他 2026 年說喜歡 8 到 12 週，最長約 14 週，高低差約 15% 以內，14 日 ADX 低於約 12，突破上緣再加 30 日 ATR 的 50% 才買。2024 年說 8 到 16 週，加的幅度依長短從約 20% 到接近 100%。

> 計算示例｜箱子 92 到 104，高低差約 13%，符合 15% 以內。30 日 ATR 是 3，買進停損單放在 104 加 1.5，也就是 105.5。

**核對方式**　和專案測過的日線突破比較，那些沒有箱子長度和安靜的條件，結果不合格。幣的歷史短，符合的次數可能很少。

**判讀限制**　把兩次訪談的數字混在一起，或挑事後最賺的緩衝幅度。

延伸查閱　[Peter Brandt｜訪談 2026](https://chatwithtraders.com/episode/329-peter-brandt) · [Peter Brandt｜訪談 2024](https://www.tradingwithrayner.com/how-to-trade-for-a-living-with-peter-brandt/) · [矩形（箱型）](../entries/chart_pattern/rectangle.md)

<a id="note-ratio_equal_legs"></a>

## 兩段跌幅差不多長時，哪裡可以買、哪裡算看錯？

**待驗證假說** · [回導讀](paths.md#path-ratio_plays)

Sam 把第二段走到第一段的 0.786 到 1 倍當成目標區，在裡面分批買，收盤跌出 1 倍就全部停損。超過 1 倍就不再預測。

> 計算示例｜第一段從 100 跌到 80，反彈到 92。0.786 在 76.28，1 倍在 72。各買一半平均 74.14，收在 71.5 停損約虧 3.56%。

**核對方式**　現有的等距漲跌要走滿 1 倍才算到目標，這裡提早到 0.786，兩種要分開統計。反彈點要確認後才能畫。

**判讀限制**　反彈高點還沒確認就先畫第二段，或跌破後換一組高低點重畫。

延伸查閱　[2140 Sam｜2026-07-19 直播，逐字稿整理](https://youtu.be/fWI5Iua1540) · [等距下跌](../entries/chart_pattern/measured_move_down.md) · [諧波型態](../entries/chart_pattern/harmonic.md)

<a id="note-shape_open_height"></a>

## 三角收斂的目標，要量最寬處還是開口處？

**待驗證假說** · [回導讀](paths.md#path-ratio_plays)

Sam 量收斂開始的開口高度，不量最極端的高低點，所以目標比較近。現有的規則是用型態的最大高度。

> 計算示例｜突破點 100，最極端高低差 20，開口高度 14。兩種目標分別是 120 和 114。

**核對方式**　比較兩種目標各有多少比例先到，也要比較平均獲利，因為目標近本來就比較容易到。

**判讀限制**　看完走勢才決定哪裡算開口。開口的畫法要看圖，逐字稿沒有寫清楚。

延伸查閱　[2140 Sam｜2026-06-06 直播，逐字稿整理](https://youtu.be/Gfc6LcR_xio) · [對稱三角](../entries/chart_pattern/symmetrical_triangle.md)

<a id="note-shape_broad_wait"></a>

## 喇叭形來回洗人，要等到什麼時候才做？

**待驗證假說** · [回導讀](paths.md#path-ratio_plays)

Sam 說喇叭形最難做。他會等它轉成收斂再做，或把買進價掛到整個範圍之外。

> 計算示例｜在 105 追突破 4 次都失敗，各虧 2%，共虧約 8%。改在整個範圍外的 110 才買，少了這些虧損，但進場價貴約 4.76%。

**核對方式**　比較兩種進場的次數、勝率和平均獲利。次數太少就不下結論。

**判讀限制**　範圍一直擴大時，事後才說哪一個高點是整個範圍的邊界。

延伸查閱　[2140 Sam｜2026-06-06 直播，逐字稿整理](https://youtu.be/Gfc6LcR_xio) · [擴散（喇叭口）](../entries/chart_pattern/broadening.md)
