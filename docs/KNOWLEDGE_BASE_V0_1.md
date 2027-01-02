# 交易知識庫

[總目錄](../knowledge/README.md) · 2027-01-02 台北時間 · 僅供研究 · 不增加付費服務

四類可計算的規則與六類研究筆記分開維護。原有規則尚無通過專案歷史驗證的紀錄，筆記也不會觸發策略、模型訓練或模擬交易。

## 知識目錄

[知識目錄](../knowledge/catalog.md) 把規則和筆記放在同一張表，可以依用途、可信度、主題或分析師查。它只指向原條目，不複製內容。

- 手寫的只有 `knowledge/tags.json`。`subjects` 是每個主題的預設用途，`tools` 是指標類型的預設用途，和預設不同的才寫進 `exceptions`。新主題要先加預設用途，否則重建會失敗。
- `knowledge/catalog.json` 由程式產生，給網站和分析師讀。測試狀態直接取自原條目，不在標籤裡手填。
- `analysts` 列出每位分析師用到的 ID。不合格的規則不能列為可用，只能放在 `counterexamples` 當反例，專案測試紀錄也可以放在這裡。兩位以上用到的放 `SHARED`。
- `variants` 是寫在原條目說明裡的變化版，有自己的 ID 和狀態。`same_as` 把重複的內容指到主要那一筆，原文不刪。
- `data` 記錄查證過的免費資料，分成查得到當時的數字、要從現在開始自己存、只當背景三種。只當背景的內容不能列為分析師的進場或出場理由，否則重建會失敗。沒有列出的主題表示還沒查證。
- `linked` 是連到這筆筆記的案例、失敗紀錄和知識關聯。

### 在分析師 PK 頁面顯示

重建時會一併產生 `web/data/analyst-knowledge.json`，網站的「知識庫裡的相關知識」只讀這個檔。每位分析師依用途列出自己的知識、共用知識和反例，先顯示三筆，其中一筆留給反例。挑選只用固定規則，同一份目錄一定得到同樣的清單。每筆都附上可信度、什麼時候不能用、免費資料的狀況和原文連結。

這一塊只供參考。檔案裡的 `affectsDecision` 固定是 `false`，讀不到檔案時只有這一塊不顯示，交易、淨值和名次不變。每筆交易下面的「進場前的行情」用進場前已收盤的 20 根 K 線算方向效率，缺資料就寫算不出來。它是事後說明，不是當時的進場理由。讓知識影響模擬交易，以及比較有沒有幫助，都要另外問 Q。

目錄只供查閱，不會啟動策略，也不改模擬帳戶和排名。

## 研究筆記

[研究索引](../knowledge/research/index.json) 是六類研究條目的唯一來源。每筆包含方法、可核算的案例、核對方式及引用。從總目錄進入各主題，或直接查 [失敗案例與既有未通過紀錄](../knowledge/research/failures.md)。

- 先在 [規則索引](../knowledge/index.json) 及 [策略研究索引](STRATEGY_INDEX_V0_1.md) 查找同義項。既有方法只引用條目 ID 或研究紀錄。不同參數、方向、交易所與測試期間要明確標示。
- 將研究內容寫入 `knowledge/research/index.json`，並在 `knowledge/research/paths.json` 指定唯一的主題、證據類型與判讀限制。`refs` 連到原始規則 ID 或 `sources` 中的來源。不得放入交易規則或變更原始證據。案例中的教學數字與既有歷史紀錄分開標示。
- [模型欄位設定](../knowledge/research/features.json) 逐函式記錄輸入順序、參數、啟用的輸出和縮放方式。參見 [完整對照](../knowledge/research/features.md)。同一函式可有多個輸出，不能把 43 欄當成 43 個新增指標。
- `load_research(root, entries)` 驗證兩份 JSON。`feature_columns(bars, features)` 用已收盤、同一市場的資料計算排序後的欄位，暖機缺值保留為 `None`。只有計算欄位需要 TA-Lib，不抓行情、不建立模型。成交與風險算例不覆寫現有參數。

維護時使用原本的 `python scripts/build_knowledge_base.py` 重建頁面，再以 `python scripts/build_knowledge_base.py --check` 和 `python -m pytest tests -q -k knowledge` 驗證。檢查涵蓋重複識別碼、正規化後的標題與方法、失效的內部引用、重複欄位和過期頁面。語意相近但措辭不同的提案仍需逐項比對。

## 按主題查研究條目

[研究實例導讀](../knowledge/research/paths.md) 可直接查 676 筆研究條目。66 個主題有 623 筆，另有 53 筆[基本條目](../knowledge/research/paths.md#basics)。這些內容來自同一份研究索引，不重複計數，也不增加交易規則。

原有主題包含主力行為、SMC、訂單流、選幣、預測、既有研究案例、威科夫、市場廣度、選擇權與總體事件。下表列出其餘五十六個主題。

| 主題 | 筆數 | 適合查什麼 |
| --- | ---: | --- |
| [交易心理學與行為金融學](../knowledge/research/paths.md#path-behavior) | 20 | 把當時能看到的資訊與決策分開保存，找出可觀察的行為偏差。 |
| [交易決策與績效歸因](../knowledge/research/paths.md#path-attribution) | 20 | 拆開市場方向、執行價格、投入本金和交易成本。 |
| [策略失效與反方分析](../knowledge/research/paths.md#path-falsification) | 20 | 把反對理由轉成能在下一段資料驗證的條件。 |
| [鏈上數據與巨鯨行為](../knowledge/research/paths.md#path-onchain) | 25 | 從交易輸出、地址、實體和歷史標籤還原資金流。 |
| [衍生品、槓桿與清算機制](../knowledge/research/paths.md#path-derivatives) | 25 | 分開計算損益、逐次結算、保證金和強制減倉。 |
| [市場微結構與流動性](../knowledge/research/paths.md#path-microstructure) | 20 | 檢查交易規格、排隊、報價品質與鏈上池的價格影響。 |
| [加密貨幣基本面與代幣經濟學](../knowledge/research/paths.md#path-fundamentals) | 25 | 拆開供給、使用量、協議收入和持幣權利。 |
| [歷史危機、黑天鵝與制度變更](../knowledge/research/paths.md#path-events) | 20 | 從公開紀錄定位事件，再轉成幣圈可以核對的欄位。 |
| [專業交易員與量化基金研究](../knowledge/research/paths.md#path-professionals) | 20 | 核對帳戶、成本與投資範圍，比較獨立個人和投票團隊。 |
| [AI 預測偏誤與模型失效](../knowledge/research/paths.md#path-model_bias) | 20 | 從輸入時間、樣本分布、預測品質與重現性辨認失效原因。 |
| [多帳戶與資金績效核對](../knowledge/research/paths.md#path-account_audit) | 10 | 拆開資金進出、波動、成交基準與費用，對照每項決策如何影響整體績效。 |
| [回測樣本與反例檢查](../knowledge/research/paths.md#path-sample_audit) | 10 | 逐一改變分組、觀察窗與執行條件，檢查結論究竟依賴哪個假設。 |
| [從鏈上事件到持有權](../knowledge/research/paths.md#path-ownership_audit) | 10 | 從代幣事件、錢包和持有人群組研究誰能支配資產，並區分供給與收益。 |
| [合約單位、擔保與清算差額](../knowledge/research/paths.md#path-settlement_audit) | 10 | 先把張數、幣量與抵押價值換算清楚，再追蹤接管、平倉和差額分擔。 |
| [危機下的現金缺口與連鎖風險](../knowledge/research/paths.md#path-stress_audit) | 10 | 沿著支付時限、擔保要求與可變現資產追查缺口，用反向壓力測試檢查臨界條件。 |
| [模型監測與投票比較](../knowledge/research/paths.md#path-ensemble_audit) | 10 | 先檢查資料切分與上線輸入，再比較單一模型、票數多數決及平均機率。 |
| [市場狀態轉換與即時辨識](../knowledge/research/paths.md#path-regime_filter) | 12 | 用當下資訊估計隱藏狀態，分開記錄轉換、觀測更新和警報。 |
| [洗量與委託異常的證據界線](../knowledge/research/paths.md#path-integrity) | 15 | 用成交、委託、時間戳和對照市場區分異常現象與可能原因。 |
| [跨市場價格發現](../knowledge/research/paths.md#path-price_lead) | 12 | 以同步規格、共同價格與衝擊傳遞研究誰先反映資訊。 |
| [AI 預測可信度與未知情境](../knowledge/research/paths.md#path-uncertainty) | 15 | 區分資料噪音、模型分歧、分布外輸入與區間覆蓋。 |
| [極端行情與流動性中斷](../knowledge/research/paths.md#path-jump_tail) | 12 | 區分跳躍、持續高波動、尾部共振及訂單簿缺口。 |
| [統計套利與共整合條件](../knowledge/research/paths.md#path-pair_stats) | 12 | 以序列的整合階數、長期殘差及修正速度評估配對假說。 |
| [永續合約費率與指數異動](../knowledge/research/paths.md#path-perp_rules) | 10 | 將估計費率、適用上下限、結算排程與價格指數分層核對。 |
| [DeFi 報價、排序器與提款風險](../knowledge/research/paths.md#path-defi_data) | 12 | 沿報價時間、鏈上狀態、憑證換算及贖回流程核對資產可用性。 |
| [交易規則、遷移與終止交易](../knowledge/research/paths.md#path-venue_change) | 10 | 以公告、實際生效時間、持倉終止和入帳時點還原商品規則。 |
| [量化研究可信度與樣本需求](../knowledge/research/paths.md#path-stat_power) | 10 | 區分效果大小、估計不確定性、搜尋代價與檢定力。 |
| [比特幣礦工經濟學](../knowledge/research/paths.md#path-mining) | 5 | 把算力、補貼、手續費及電費放在同一天比較。 |
| [ETF 與機構資金流](../knowledge/research/paths.md#path-fund_flows) | 5 | 拆開一級申贖、次級成交、淨值重估與基金間換手。 |
| [清算熱力圖與估算誤差](../knowledge/research/paths.md#path-heatmap) | 5 | 把推算中的部位和平台回報的清算分開驗證。 |
| [做市商庫存與報價行為](../knowledge/research/paths.md#path-dealer_quotes) | 5 | 同時看報價中心、雙邊數量及實際避險成本。 |
| [迷因幣籌碼與退出流動性](../knowledge/research/paths.md#path-meme_launch) | 5 | 從首批持有者、合約權限、社群注意力追到實際可退出金額。 |
| [全球美元流動性](../knowledge/research/paths.md#path-world_liquidity) | 5 | 分辨準備金存量、美元匯率、融資價格和跨境信用。 |
| [交易所儲備、提款與信用風險](../knowledge/research/paths.md#path-venue_solvency) | 5 | 把資產可用性、負債範圍與提款實況逐項查核。 |
| [新幣上市與價格發現](../knowledge/research/paths.md#path-listing) | 5 | 以可成交時間為基準，串起初始流通、試撮、首筆成交與後續價差。 |
| [市場操縱警訊與誤判](../knowledge/research/paths.md#path-abuse_review) | 5 | 從可疑現象追到對照樣本、資料品質與仍然缺少的證據。 |
| [選擇權曝險、曲面與到期](../knowledge/research/paths.md#path-options_surface) | 5 | 從單口敏感度換算部位曝險，再看不同履約價與交割時段。 |
| [跨市場資金輪動](../knowledge/research/paths.md#path-cross_asset) | 5 | 把 BTC、ETH、美股、黃金與美元放到相同的可觀測時間上比較。 |
| [牛熊週期與階段辨識](../knowledge/research/paths.md#path-cycle_history) | 5 | 用事先明訂的高點、回復、減半及市場廣度定義階段。 |
| [鏈上地址與聰明錢追蹤](../knowledge/research/paths.md#path-wallet_follow) | 5 | 把持倉成本、剩餘庫存、標籤有效期和跟隨延遲一起看。 |
| [新聞可信度與價格反應](../knowledge/research/paths.md#path-news_timeline) | 5 | 從消息首次可見、獨立確認、更正到市場消化，分段觀察。 |
| [DeFi 系統性風險](../knowledge/research/paths.md#path-defi_network) | 5 | 把協議上限、清算誘因、共同抵押品及價格衝擊放進同一壓力情境。 |
| [AI 模型的引用、污染與校準](../knowledge/research/paths.md#path-ai_reliability) | 5 | 檢驗文字主張、訓練資料重疊、模型共同犯錯及信心漂移。 |
| [監管與法規](../knowledge/research/paths.md#path-regulation) | 6 | 先分清提案、通過、公布與生效，再看哪些平台和商品受影響。 |
| [大漲時的順勢做法](../knowledge/research/paths.md#path-uptrend) | 7 | 大漲時最難的是抱得住、加得對、走得掉，這裡把三件事分開算。 |
| [網格什麼時候開、什麼時候停](../knowledge/research/paths.md#path-grid_rules) | 6 | 先看價格走出區間會發生什麼事，再談每格賺多少。 |
| [新幣上市前後與代幣解鎖](../knowledge/research/paths.md#path-launch_unlock) | 6 | 把公告、開盤、解鎖前後三段時間分開看，再扣掉大盤漲跌。 |
| [全球流動性寬鬆或收緊的判斷](../knowledge/research/paths.md#path-liquidity_call) | 4 | 把聯準會資產、財政部帳戶與逆回購換成同一個單位，再看方向是否一致。 |
| [穩定幣的增減與脫鉤](../knowledge/research/paths.md#path-stablecoin_use) | 4 | 分開看總量、跨鏈重複、單一平台脫鉤和對幣價的影響。 |
| [重要事件的時間與交易安排](../knowledge/research/paths.md#path-event_calendar) | 3 | 先確認最新日期和台北時間，再決定事件前後要不要開新倉。 |
| [礦工總成本與賣壓](../knowledge/research/paths.md#path-miner_cost) | 4 | 把電費、其他現金支出和折舊分開，再看哪一層低於幣價。 |
| [幣種分類與連動](../knowledge/research/paths.md#path-coin_classes) | 3 | 先確認分類是哪個版本，再算手上的幣是不是其實在押同一件事。 |
| [詐騙與授權風險](../knowledge/research/paths.md#path-scam_check) | 3 | 先認出常見手法，再用小額和官方資料確認。 |
| [免費資料從哪裡來](../knowledge/research/paths.md#path-free_data) | 4 | 每一項都先問三件事：免費嗎、會更新嗎、能不能知道當時的數字。 |
| [交易者常用的進出場習慣](../knowledge/research/paths.md#path-trade_habits) | 18 | 把公開說過的習慣寫成可以檢查的條件，再和不這樣做的結果比較。 |
| [用比例線和型態分批進出](../knowledge/research/paths.md#path-ratio_plays) | 10 | 先寫下畫線的起點，再看哪裡買、哪裡停損、哪裡賣一部分。 |
| [其他淘汰的做法](../knowledge/research/paths.md#path-rejected_ideas) | 10 | 把測過不合格的想法依原因合併，查它在哪種行情失效，再看值不值得重測。 |

從市場狀態轉換到量化研究可信度的十個主題共 120 筆。其後十六個主題共 80 筆，分成 50 筆定義與計算、30 筆待驗證假說。接著十一個主題共 50 筆，資料取自官方公告、論文與交易所說明，其中 19 筆是待驗證假說，法規與統計只到 2027 年 1 月 1 日為止。最後三個主題是交易者公開說過的 17 個習慣（全部待驗證）和 1 筆核對公開預測的方法、直播整理出的 10 個比例線和型態做法（全部待驗證），以及 10 筆專案測過不合格的做法。「計算示例」採假設數值，文獻與交易場所文件用來說明方法或制度。實際費率、合約限制與資料更新條件應查當時有效的版本。個別處分與市場事件只供背景查閱，不新增專案驗證結果。

[主題索引](../knowledge/research/paths.json) 保存範圍、情境與判讀限制。每筆的 `sections[].items[].topic` 對應研究索引的 `groups[].topics[].id`。標題、方法、算例、核對方式及來源只保存在研究索引。`refs` 指向來源或既有規則。`basics` 沿用六類原始順序和既有的 `#basics` 連結。舊版索引缺少這個分組時仍可讀取。

| 證據代碼 | 讀法 | 限制 |
| --- | --- | --- |
| `definition` | 欄位定義、公式或研究慣例 | 數字可重算，預測能力仍待驗證 |
| `hypothesis` | 可用反例檢驗的解釋 | 同時考慮其他機制 |
| `public_case` | 主管機關、協議或機構公開的事件 | 來源支持事件敘述，另設的教學算例不代表當年行情或實測 |
| `record` | 專案既有紀錄 | 僅適用於原資料、版本與判定範圍 |

每筆的 `invalid_if` 說明何時不能採用該解釋。二十筆專案紀錄包含六筆專題案例、四筆基本案例與十筆合併後的淘汰做法，均保留「專案紀錄｜」和原結論。二十筆公開事件另標「公開案例」。其餘以定義或假說呈現，危機壓力與模型投票的算例使用假設數字。讀到跨市場自述時，先核對原始日誌和當時有效的規則。社群自述不作幣圈績效證明。派網的資金費率、強制平倉、初始保證金及手續費說明本次僅核對官方搜尋摘錄，數字不代表現行參數。其他交易場所提供的計算慣例不可替代派網規格。

只變更主題歸屬時編輯主題索引。建置會核對重複標籤、證據代碼及不存在的條目。含 `basics` 的索引還會檢查是否漏列任何研究條目。測試會比對往返連結、算術範例和歷史回執。既有未通過的研究維持原結論，未開啟的保留樣本不會因更新導讀而開啟。

## 從事件追到研究證據

| 入口 | 可查內容 | 如何回查 |
| --- | --- | --- |
| [真實市場案例庫](../knowledge/research/cases.md) | 10 件公開市場事件的前收、日線、量比、次收、鏈上與衍生品資料，並分開當時能知道和事後才知道的事 | 第一個來源是日線，取自 StatMuse 或幣安現貨，其他來源列出背景與事件統計。日期按原表，報告期間另列。 |
| [策略失敗資料庫](../knowledge/research/reviews.md) | 20 份既有研究的失效環境、誤判、偏誤、複查方法，以及什麼新證據才值得重測 | 點「原紀錄」查報告和原限制。保留虧損、未勝過對照與未達門檻之間的差別。 |
| [知識關聯資料庫](../knowledge/research/relations.md) | 30 條有方向的查核關係，含支持條件、替代解釋與失效條件 | 點箭頭兩端查方法與來源，從筆記的「相關紀錄」回查。 |

例如從 [BTC 上漲與合約擴張](../knowledge/research/relations.md#relations-btc_price) 開始，先釐清張數和名目額，再查費率是否已結算。即使熱區集中，也需要權益和倉位資料才能估計帳戶槓桿。可對照 [2024 年 8 月急跌](../knowledge/research/cases.md#cases-yen_unwind) 的事後統計。

三份索引的原檔是 [cases.json](../knowledge/research/cases.json)、[reviews.json](../knowledge/research/reviews.json) 及 [relations.json](../knowledge/research/relations.json)。`related`、`from`、`to` 使用研究條目 ID，複查紀錄的 ID 直接沿用專案原紀錄。案例的 `refs` 使用同一份研究來源目錄。三份資料庫都只供查閱，不重複計入研究條目，也沒有建立新交易規則。

## 圖解、對照與證據

從 [102 種圖解](../knowledge/atlas/README.md) 和 [47 套策略對照](../knowledge/atlas/strategies.md) 查易混淆條件。沿用完整的規則 ID。原規則、教材行情、合成路徑與歷史結果四者分開，圖中確認收盤不當作成交價。由先前趨勢補方向的十字類保留原始中性訊號。

- [圖例資料](../knowledge/atlas/index.json) 的 `bar` 從 1 起算，`signal` 是單純辨識，`side` 是包含背景條件的計畫方向。無方向時保留空值。`plot` 為截至確認時的最後十根 OHLC 或整段收盤序列。顯示資料四捨五入到小數六位，計算用原始合成資料。
- [策略比較](../knowledge/atlas/strategies.json) 只補關聯、辨別條件、比較欄位和來源指標。行情與判定取自原條目。[歷史摘要](../knowledge/atlas/study_results.json) 由兩份歷史回執的三個相關家族重建。報酬與回撤以百分點表示到小數四位，期間右端不含。驗證未開啟時為空，未報告的統計不推算。閱讀[證據頁](../knowledge/atlas/evidence.md)時請按原版、近似版及方向分開。
- 由既有建置指令重建圖表、頁面和歷史摘要。人工撰寫的證據頁另有數值與來源核對。測試用 `tests/knowledge_atlas_examples.py` 重新產生合成資料，在確認時截斷並驗算。完整 61 個 TA-Lib 形態在專屬測試工作中核對，其餘檢查沿用一般 CI。過程不連交易所，不跑新歷史試驗。

## 規則條目

| 類別 | 數量 | 說明 |
| --- | --- | --- |
| K 線型態 | 66 | TA-Lib 的 61 種，加上 5 種本專案替沒有跳空的市場放寬的版本 |
| 圖表型態 | 36 | 自己寫的判斷程式。諧波、流動性掃單、FVG 和訂單塊沿用[既有定義](DETERMINISTIC_TECHNICAL_DETECTORS_V0_1.md) |
| 基底策略 | 47 | 每套都有進場、出場、停損和適合的行情，做多和放空都有 |
| 指標 | 127 | 只有讀數條件，沒有進場和停損 |

## 三個會影響分類的發現

1. **61 種 K 線裡有 35 種要靠跳空。** 加密貨幣全天交易，開盤通常等於前一根收盤。在 30 萬根這樣的合成 K 線裡，這 35 種各出現不到 4 次，晨星、夜星、刺透和烏雲都在內。這就是另外寫 5 種無跳空版的原因。重算：`python scripts/count_knowledge_candlesticks.py`。真實行情的次數還沒有算過。
2. **有些型態的股票統計和教科書相反。** 例如三線打擊，教科書說續勢，Bulkowski 的統計有 65% 到 84% 反轉。目錄的備註欄有標。
3. **12 套策略和 1 種圖表型態是 crypto 測過、不合格的想法，或它們的近親。** 每條都寫了測過什麼、哪裡不同，並連到紀錄。

## 加密貨幣專用的規則

多數策略只看 K 線。下面四套還要資金費率、未平倉量或主動買賣量，缺資料時程式會報錯，不會當成沒有訊號。

| 規則 | 免費歷史資料 | 和已淘汰做法的差別 |
| --- | --- | --- |
| [資金費率過熱反轉](../knowledge/entries/strategy/funding_overheat.md) | Binance 公開檔案，2020 年起 | 看單一幣種的時機。已淘汰的是多幣排名和賺費率的對沖 |
| [未平倉量暴增順勢](../knowledge/entries/strategy/open_interest_surge.md) | Binance 公開檔案，BTC 從 2020-09、多數幣從 2021-12 | 看新部位。已淘汰的「放量上漲」看成交量 |
| [大量平倉後反彈](../knowledge/entries/strategy/leverage_flush_rebound.md) | 同上，用未平倉量驟減代替清算 | 已淘汰的「急跌反彈」只看價格 |
| [爆量主動買盤，信號停了就倒數出場](../knowledge/entries/strategy/taker_volume_burst.md) | Binance K 線檔的主動買進量，BTC 合約從 2020-01。Pionex 沒有歷史 | 看買賣方向，出場看信號停了多久。待驗證 |

**缺資料，先不寫成規則**

- **代幣解鎖前後：** DefiLlama 和 Tokenomist 的歷史解鎖資料都要付費，沒有找到可以重算「當時公布的時間表」的免費歷史。解鎖日期會改，用今天的時間表回測會偷看未來。待驗證的想法：解鎖量占流通量 3% 以上，而且日線收盤跌破 20 日低點才放空，公告延期就回補。靈感來自 GCR 的受訪內容，門檻是研究報告作者自訂。缺上述資料，目前無法執行。
- **實際清算金額：** Binance 公開檔案已經沒有 USDT 合約的清算紀錄，所以上面用未平倉量代替。

未平倉量以幣的數量計算，不用美元價值，否則幣價上漲會被誤認成新部位。

## 適用結果卡

[適用結果卡](../knowledge/cards/README.md)說明每套策略在哪個週期、哪種行情有沒有用。它是[對照表](STRATEGY_FIT_V0_1.md)的另一種讀法，沒有自己的數字，所以沒測過的策略就沒有卡。

| 欄位 | 內容 |
| --- | --- |
| 策略、週期、幣種 | 幣種可以不填，代表全部幣種合在一起 |
| 行情 | 上漲、下跌、盤整或方向不明，各分波動大或小，共 6 種，沿用[既有定義](STRATEGY_FIT_V0_1.md#目前狀況) |
| 結論 | 適合、不適合、還不能確定、資料太少。只有「適合」可以在研究區試，其他都先不要交易 |
| 測試成績 | 交易次數、每年成績、平均每筆、扣掉運氣後的下限、沒過的項目 |
| 失效 | 行情變成另一種狀況就換看另一張卡。計算日起滿 90 天過期，過期等於先不要交易 |

- **單一幣種只能降級。** 每個幣的交易很少，所以結論看全部幣種。某個幣自己有 30 筆以上而且虧錢，那個幣就改成「不適合」。某個幣特別賺，也不會升成「適合」。
- **「適合」不是合格。** 進入正式模擬帳戶仍要走既有的驗證流程。
- 程式是 `crypto_autopilot.knowledge.cards`。用 `card(table, strategy, period, situation, symbol)` 查一張卡。

## 怎麼填沒測過的卡

[測試計畫](../config/knowledge_strategy_test_plan_v0_1.json)在看到任何成績之前寫下，只執行一次。

- **範圍**：30 套沒有成績的策略，用條目寫好的參數，做多和做空分開，4 小時線和日線，6 種行情，共 708 格。需要跳空的 3 套不測，因為加密貨幣整天交易。已淘汰的 12 套不重測。
- **第一關**：Binance 192 個幣，2020-08 到 2023-07，包含後來下市的幣。每年至少 30 筆而且每年賺錢，成本加倍以上仍賺錢，拿掉最賺的 5 個幣仍賺錢。
- **扣掉運氣**：708 格一起算。問的是「全部都沒用的話，最好的一格有多常也這麼好」，要低於 5%。
- **第二關**：只有通過第一關的才用 Pionex 2023-08 到 2025-07 再考一次，標準一樣，加上下市的幣也要賺錢。最多 24 組。沒有通過就不讀 Pionex。
- **成本**：沿用 Pionex 手續費和滑價設定，資金費率照實算。停損太近、成本超過風險 12% 的交易不做。
- **週末和時段**只列出平均，不影響結論。

## 一條長什麼樣子

`knowledge/entries/<類別>/<名稱>.json` 是唯一的來源，同名的 `.md` 和總目錄由程式產生。

| 欄位 | 用途 |
| --- | --- |
| `tags` | 類型、方向、用到的指標、幾根 K、要不要跳空 |
| `talib` | 對應的 TA-Lib 函式，沒有就是 `null` |
| `text` | 給人看的說明 |
| `suited_market` | `textbook` 是教科書說的行情，`tested` 是實測。沒測過就是 `null`，檢查程式不允許亂填 |
| `evidence` | 有沒有用加密貨幣歷史測過、紀錄在哪裡，以及來源的統計 |
| `sources` | 網址。`read` 是寫這條時有沒有真的讀過那一頁 |
| `rule.detect` | 什麼時候算出現 |
| `rule.setups` | 進場條件、停損、停利、出場條件、最長持有。`added_by_us` 列出來源沒寫、由本專案補上的部分 |

條件是資料，不是程式碼，可以自由組合：

```json
{"all": [
  {"candle": {"function": "CDLENGULFING", "sign": 1}},
  {">": ["close", {"series": "sma", "params": {"period": 200}}]}
]}
```

- 比較：`>`、`>=`、`<`、`<=`、`crosses_above`、`crosses_below`
- 組合：`all`、`any`、`first`（剛成立的那一根）、`within`（最近 N 根內）、`before`（N 根前）、`absent`（最近 N 根都沒有，用來做信號停止後的倒數）
- 型態：`candle`（TA-Lib）、`chart`（圖表型態）
- 數值：價格、`series`（本專案算的）、`talib`（TA-Lib 算的），可以加 `shift`、`multiply`、`plus`

名稱打錯、參數不對或 `shift` 是負數（會偷看未來）都會直接報錯。

## 怎麼用

```python
from pathlib import Path
from crypto_autopilot.knowledge.entries import load_entries
from crypto_autopilot.knowledge.rules import plans, replay, signals

entry = load_entries(Path("."))["chart_pattern.double_bottom"]
signals(entry, candles)  # 哪幾根出現了
plans(entry, candles)    # 每次的方向、停損、停利；進場是下一根開盤
replay(entry, candles)   # 照規則走一遍，結果用 R 表示，已扣手續費和滑價
```

- 只用已收盤的 K 線。測試會在四個位置把資料截斷，確認每一條的訊號都不會因為後面的 K 線而改變。
- `Plan.long_trade_plan()` 可以轉成既有回測引擎的格式，只限做多而且有停利價的。
- `replay()` 沒有算資金費率，也只看單一幣種、一次一個部位。它是研究用的快速檢查，不能取代既有的驗證流程。

改了某條之後執行 `python scripts/build_knowledge_base.py`，網頁和目錄才會更新。CI 會檢查有沒有忘記。

## TA-Lib

- 版本固定在 [requirements/knowledge-base.txt](../requirements/knowledge-base.txt)，只有[知識庫自己的 workflow](../.github/workflows/knowledge-base-v0-1.yml) 會安裝。
- 沒有放進 `pyproject.toml` 和 `ci-constraints.txt`，因為那兩個檔受凍結保護，而且模擬交易的工作都靠它們安裝。
- 目錄的 `needs_talib` 標出哪些規則要 TA-Lib。47 套策略、36 種圖表型態和 5 種無跳空版都不需要。
- 沒裝 TA-Lib 時，要用到它的規則會報錯，不會默默給出空的結果。
- 本專案自己算的 31 項數值（RSI、MACD、ADX、超級趨勢等）都和 TA-Lib 比對過，結果相同。

## 來源

全部用自己的話寫，沒有複製文章或圖片。

| 網站 | 怎麼用 |
| --- | --- |
| ThePatternSite | K 線和圖表型態的認法與統計，幾乎每種都讀了 |
| StockCharts ChartSchool | 圖表型態、策略和指標的主要來源 |
| TradingView 說明中心 | 20 個內建策略全部讀過。圖表型態和指標只讀了少數幾頁，其餘標成延伸閱讀 |
| TA-Lib | 函式清單和 25 頁函式說明 |
| CME Group | 續勢型態、反轉型態、震盪指標三課 |
| Fidelity | 指標說明的 PDF。原本給的指標總覽頁打開是空的 |
| CMT Association | 讀了，但只有考試範圍，沒有可以寫成規則的內容 |
| 永豐金豐雲學堂 | 兩篇只有標題打得開，一篇沒有數字，所以沒有採用。吞噬型態的量化文章沒讀到內文 |

ThePatternSite 的插入線（Thrusting）和鑽石底交易頁打不開，前者改用 TA-Lib 的說明，後者只有達標率。

## 未列入可執行規則的內容

研究筆記可以引用下列方法，這些方法不因此成為可交易的規則。

- **需要很多幣一起比的 crypto 策略：** 強弱輪動、多空、資金費率、對沖、新幣放空、網格。規則檔只看單一幣種，它們的結果在[策略索引](STRATEGY_INDEX_V0_1.md)。
- **只適用美股的策略：** VIX 擇時、類股輪動、興登堡凶兆、節日效應、六個月週期。
- **沒有客觀畫法的型態：** 艾略特波浪、沃爾夫波浪、扇貝。
- **鏈上和 ETF 數據：** TradingView 另外有一批這類說明，但它們不是從 K 線算得出來的。未平倉量、資金費率和主動買賣量已有四套規則，見上方。
- **TA-Lib 的數學運算和重複變形：** 例如 `ROCP`、`MACDEXT`、`MA`，以及需要兩條輸入序列的 `BETA`、`CORREL`。教材的 `BETA` 用同一商品的高低價，詳見模型欄位對照。

## 還沒做的事

- **用真實歷史測試。** 歷史 K 線在 Cloudflare R2，讀取需要新的授權，不在這次範圍。多套策略一起測，可能有些結果只是運氣好，所以要先定好總次數和門檻，和[策略生成](STRATEGY_GENERATION_V0_1.md)的做法一樣。

## 權限

不讀 R2、不連交易所、不下單、不改任何策略參數、不推進任何模型。
