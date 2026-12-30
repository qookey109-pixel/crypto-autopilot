# 市場結構與事件分析

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [研究索引](index.json)

同一段走勢可以有不同的解釋。把交易日界線、觀察時點、分母和資料來源寫清楚。

## 跌破昨低後收復，與掃過最近低點有何不同？

先固定交易日切點，再取前一個完整交易日的高低與當日開盤。分開記錄是否越過昨高或昨低、何時收回，以及何時越過日開價。現有流動性掃單條目用前 20 根，不一定是前一天。

> 若採 UTC 零時切日，台灣時間 08:00 換日。昨低 99、今日開盤 101。盤中到 98 後收 100，只收復昨低，還沒站回開盤。下一根收 102 才滿足第二個條件。

**核對方式**　前日不完整就標記資料不足。對稱檢查突破昨高後跌回的情形，保留後續再破極值的失效樣本。

延伸查閱　[流動性掃單](../entries/chart_pattern/liquidity_sweep.md) · [日樞軸點](../entries/indicator/daily_pivots.md) · [假突破反向](../entries/strategy/failed_breakout.md)

## 箱體邊緣放量後，價格留在哪一側？

先用事前已知的箱體上下界，計算收盤在箱體中的相對位置。量能只和先前已收盤的成交量比較，再追蹤下一段價格是否回到區間。

> 箱體 100 到 110，最高到 112。收 109 的相對位置為 0.9，收 111 則為 1.1。即使兩者的量都是參考量的兩倍，收盤位置也不同。

**核對方式**　上下界相同或參考量為零時不計比率。若需要下一根確認，須將判斷時間推遲，不能事後回填。

延伸查閱　[矩形（箱型）](../entries/chart_pattern/rectangle.md) · [相對成交量](../entries/indicator/relative_volume.md) · [區間邊緣反彈](../entries/strategy/range_bounce.md)

## 解鎖量會使可流通供給增加多少？

保留公告發布、資料收到、原定及實際解鎖時間。分開計算解鎖量占原流通量的比例與完全稀釋估值（FDV）。記錄採用的總供給或最大供給口徑，另查歸屬限制與接收方。

> 以最大供給 1 億、流通 2,000 萬、幣價 2 計，FDV 為 2 億，流通市值為 4,000 萬。若解鎖 100 萬，相當於原流通量 5%，這批代幣未必都會出售。

**核對方式**　區分解鎖、轉入交易所與實際成交。公告延期保留兩個版本。缺少當時的流通資料，不能用今日數量回推。

延伸查閱　[解鎖量與流通量](https://coinmarketcap.com/academy/article/coinmarketcap-adds-new-metrics-to-empower-user-decisions) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

## 如何驗證情緒變化是否早於價格？

先固定訊息來源、語言、觀察窗與去重方式，再依可取得時間分桶。區分原文、轉貼與更正，分別檢查事件後相對基準的表現。

> 同一則消息轉貼 30 次，按事件來源只算一次。公告在 08:58 發出，系統在 09:03 收到，09:00 的快照不能使用它。

**核對方式**　一併保存無消息和互相衝突的樣本。來源中斷應標示缺值，不能解讀成情緒中立。

延伸查閱　[外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

## 期現價差和永續資金費要怎麼分帳？

相同計價幣且等量的線性部位，買現貨、賣期貨的毛價差損益等於進場基差減退出基差，基差定義為期貨減現貨。永續合約再逐次記錄有正負號的實際資金費收付。

> 現貨 100、合約 103，退出時兩者為 104 和 105。現貨賺 4、合約虧 2，每單位合計賺 2。若是永續且期間淨付 0.6、其他成本 0.5，最後剩 0.9。

**核對方式**　對齊合約乘數、成交數量、結算時間和費率方向。單邊未成交、保證金不足、費率反轉或基差擴大都可能使假設失效。

延伸查閱　[資金費率資料規格](../../docs/SIMULATION_FUNDING_ADMISSION_V0_1.md) · [策略研究索引](../../docs/STRATEGY_INDEX_V0_1.md) · [跨市場費差檢驗設計](../../config/venue_funding_gap_plan_v0_1.json)

## 走勢有方向，波動就一定大嗎？

把方向和波動拆開。以過去 20 根淨變動除以每根絕對變動之和，得到帶正負號的方向效率。另把 ATR 除以收盤，與同幣同週期先前的分位數比較。路徑長度為零或暖機不足就留空。

> 同樣從 100 走到 104，逐根絕對變動合計 5 或 40，方向效率分別為 0.8 和 0.1。若前者的標準化 ATR 也低，便是低波動緩漲，不能直接歸為盤整。

**核對方式**　固定回看窗和分組門檻後再觀察未來。把趨勢、區間、轉換期各自拆成高低波動組，保留每組樣本量及跨組次數。

延伸查閱　[效率比](../entries/indicator/efficiency_ratio.md) · [標準化波幅](../entries/indicator/natr.md) · [平均趨向指標](../entries/indicator/adx.md)

## 價格和未平倉量一起上升，能判斷誰在加碼嗎？

未平倉量 OI 計未結清的合約，每一對多空只算一次。先分清張數、標的數量和名目金額，標明線性或反向合約及乘數。價格與張數上升只能描述擴倉背景，無法單獨辨認哪方主動。

> 線性合約每張代表 1 枚，未平倉 100 張。價格由 50 升到 60，名目金額從 5,000 變 6,000，張數完全沒變。換成 110 張才是張數增加一成。

**核對方式**　將價格漲跌與張數增減交叉分組，配對現貨成交、主動方向和資金費率。到期換月或更改乘數時先拆段。

延伸查閱　[未平倉量的計算](https://www.cmegroup.com/education/courses/introduction-to-futures/open-interest.html) · [資金費率資料規格](../../docs/SIMULATION_FUNDING_ADMISSION_V0_1.md)

## 多空帳戶比為 3，代表多方資金是三倍嗎？

先看統計母體和分母。帳戶比按淨多、淨空帳戶數計算，持倉比則按曝險量。大戶子集、全體帳戶、單一交易所的數字不能混用。

> 某子集中 75 個淨多帳戶各持 1 張，25 個淨空帳戶各持 4 張。帳戶比為 3，持倉量比只有 75 ÷ 100＝0.75。其他對手可在子集外。

**核對方式**　固定合約、群體、取樣間隔與統計時點，同列兩種比值。空方分母為零時標記缺值。不能用這兩個比值還原全市場資金流向。

延伸查閱　[帳戶數與持倉量的統計口徑](https://developers.binance.com/zh-CN/docs/catalog/core-trading-derivatives-trading-coin-m-futures/api/rest-api/market-data) · [未平倉量的計算](https://www.cmegroup.com/education/courses/introduction-to-futures/open-interest.html)

## 清算資料裡的 SELL 是誰被平倉？

先看欄位描述的是平倉委託或被清算的原持倉。若資料源明訂為平倉委託，賣出平多，買入平空。若已是持倉方向，不可再反轉一次。僅有 BUY 或 SELL 時保留未知。

> 某來源只保留時間窗內末筆。兩筆名目金額 10 萬與 30 萬的清算，快照只有 30 萬。它可作觀察下限，不能當成該段完整的 40 萬。

**核對方式**　核對交易所、合約、覆蓋方式、事件與可用時間。分開完整流、抽樣快照和斷線區間。未收到訊息的空窗不能直接填零。

延伸查閱　[清算方向與資料覆蓋](../../docs/LIQUIDATION_QUALITY_CONTEXT_V0_1.md) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

## 大筆轉入交易所，怎麼排除內部搬移？

按當時已知的地址標籤聚合實體，只計穿越實體邊界的轉帳。外部流入減外部流出是估計淨流入。流入後是否成交仍需另一份證據。

> 同一交易所冷錢包向熱錢包移動 900 枚，外部存入 120 枚、提走 80 枚。已識別內部轉帳時，淨流入為 40 枚。當時若冷錢包未知，估計可能高出 900 枚。

**核對方式**　保存鏈、交易識別碼、地址歸屬版本與首次發布時間。分別重算當時版與後來修訂版，避免用後來補齊的標籤美化舊訊號。

延伸查閱　[交易所錢包標籤與修訂](https://docs.glassnode.com/further-information/exchange-data-transparency-notice) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

## 跨鏈鎖倉和鑄造要算幾次資金流？

先識別跨鏈機制。對一比一鎖定與鑄造的橋，以來源鏈事件、訊息識別碼及目的鏈事件配對。分開報告鏈別流入和跨鏈合計，待確認、退款與手續費另列。

> A 鏈鎖住 100 枚，B 鏈發出對應的 100 枚。B 鏈可見 100 枚流入，不能宣稱跨鏈新增 200 枚財富。B 鏈尚未確認時，只能記待完成。

**核對方式**　檢查資產映射、精度、最終確認及重複訊息。流動性池轉移或銷毀再鑄造需另定口徑，不套用鎖倉模型。

延伸查閱　[跨鏈鎖定與釋放](https://notes.ethereum.org/%40MarioHavel/bridges) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

## BTC、美元和美股沒有同時交易，怎麼比較連動？

固定每條序列對應的商品、幣別與交易時段。用共同可得的相鄰截止點計算報酬，另存各來源的報價年齡。美元指數與穩定幣價格分欄，日曆含休市與夏令時間。

> 若美股週五收盤後休市，BTC 到週日已漲 4%，不能把週末拆成兩筆美股報酬為零的配對。可將兩者都對齊週五與下一個交易日收盤，週末 BTC 另列。

**核對方式**　分別比較同時、領先及落後一期的相關，事前固定窗口並列出配對數。用遇休市就排除的版本複查，相關不等於因果。

延伸查閱　[外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md) · [跨週期資料的確認時點](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/)

## ETH 漲了，怎麼知道是跟著 BTC 還是相對走強？

同交易所、同報價幣、同起訖時點下，以 (1＋ETH 報酬) ÷ (1＋BTC 報酬) − 1 算相對報酬。另用過去窗口估計 ETH 對 BTC 的敏感度，兩者回答不同問題。

> ETH 漲 8%，BTC 漲 10%，相對報酬為 1.08 ÷ 1.10 − 1，約 −1.82%。若預先估得敏感度 0.7 且截距設零，簡化殘差卻是正 1 個百分點。

**核對方式**　核對直接 ETH/BTC 與同時點換算價。拆分高波動和低波動期間，檢查敏感度穩定性。報價不同步或基準變動太小時先標記。

延伸查閱　[投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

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
