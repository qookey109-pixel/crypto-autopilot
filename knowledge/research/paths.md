# 研究實例導讀

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [主題索引](paths.json) · [研究索引](index.json)

這裡整理 10 個主題、60 題。每題可查方法、算例、核對方式、判讀限制與來源。教材中的數字只供驗算。既有研究維持原結論。

<a id="topics"></a>

## 主題

- [主力行為與量價證據](#path-participants)
- [SMC 市場結構](#path-structure)
- [訂單流與成交量足跡](#path-flow)
- [選幣、板塊輪動與排名](#path-rotation)
- [AI 預測模型與區間](#path-forecast)
- [六個未通過驗證的專案案例](#path-casebook)
- [威科夫理論與區間事件](#path-wyckoff)
- [市場廣度與參與程度](#path-breadth)
- [選擇權與波動率](#path-options)
- [總體經濟公告與事件研究](#path-macro)

<a id="path-participants"></a>

## 主力行為與量價證據

先找可以觀察的成交、換手和價位變化，再問吸籌、洗盤、拉抬或派發哪一種解釋較符合資料。

**判讀限制**　匿名成交無法直接辨認帳戶。每個標籤都要附上另一種合理解釋，證據不足時保留未定。

> 教學情境｜箱體 98 至 104，向下試探至 97 又收回。若後續回測守住 98，可比較收回後與未收回兩組的表現。若只有一根影線，先記觀察，沒有足夠資訊指定主力身分或交易方向。

- [低檔成交量暴增，足以稱為吸籌嗎？](market.md#note-inventory_proxy)　待驗證假說
- [洗盤假說需要哪一次回測才有辨別力？](market.md#note-shakeout_retest)　待驗證假說
- [急拉是多個市場共同上移，還是單一場所的短暫價差？](market.md#note-markup_participation)　待驗證假說
- [高位反覆放量卻漲不動，怎麼區分派發與再整理？](market.md#note-distribution_recovery)　待驗證假說
- [一檔只掛 20 枚，為什麼能在同一價成交 85 枚？](execution.md#note-reloaded_quote)　待驗證假說
- [大單門檻怎麼避免把幣價上漲誤認成大戶增加？](validation.md#note-large_trade_threshold)　定義與計算

[回主題目錄](#topics)

<a id="path-structure"></a>

## SMC 市場結構

聰明錢概念（SMC）在這裡只用來描述價格結構。BOS 用於順勢突破，CHoCH 用於首次反向破壞。先指定波段尺度、已確認的轉折與收盤條件。

**判讀限制**　術語採明示的教學慣例。不同軟體的極值寬度、影線判準和轉折確認時間並不相同，不能合併成同一個樣本。

> 模擬推導｜已確認前高 110，收盤突破後回測守住。假設次根可在 111 成交，以回測低點 108 下方 1 單位作失效價 107，風險距離 4。示範用 2R 得目標 119。若次根已跳到 120，原價位計畫失效。未扣費，這些數值不會寫入交易設定。

- [突破前高何時才標為順勢 BOS？](market.md#note-swing_bos)　定義與計算
- [CHoCH 跌破的低點為什麼不能事後任選？](market.md#note-choch_protected_low)　定義與計算
- [同一張圖為何同時出現內部轉弱和外部續強？](market.md#note-nested_pivots)　定義與計算
- [等高點附近一定藏有停損單嗎？](market.md#note-equal_extremes)　待驗證假說
- [FVG 回訪時，碰邊、中點和完全填補如何分開？](execution.md#note-gap_revisit)　定義與計算
- [訂單塊和 FVG 同時出現，重疊有額外資訊嗎？](validation.md#note-ob_gap_overlap)　待驗證假說

[回主題目錄](#topics)

<a id="path-flow"></a>

## 訂單流與成交量足跡

先辨認資料源對買賣方向的定義，分清實際成交、掛單更新與由較小週期估計的方向。

**判讀限制**　只有 OHLCV 時無法還原精確主動買賣量。不同交易所、線性與反向合約先統一單位，再評估是否能合併。

> 教學情境｜若某價的主動買量很大但報價未抬高，先查賣方是否持續補量。若下一段價位迅速上移，原本的承接可能已耗盡，不能把量差當成固定方向的進場訊號。

- [成交紀錄的買賣標籤怎麼換成 Delta？](execution.md#note-aggressor_delta)　定義與計算
- [CVD 跨日歸零，線突然下跌代表賣壓嗎？](execution.md#note-cvd_anchor)　定義與計算
- [足跡圖的對角失衡，分母應取哪一檔？](execution.md#note-footprint_diagonal)　定義與計算
- [主動買量明顯占優，價格為何仍停在原位？](market.md#note-absorption_location)　待驗證假說
- [怎麼區分追價力竭與被動吸收？](market.md#note-exhaustion_vs_absorption)　待驗證假說
- [成交後價格往哪邊走，怎麼衡量被動成交的逆向選擇？](validation.md#note-flow_markout)　定義與計算

[回主題目錄](#topics)

<a id="path-rotation"></a>

## 選幣、板塊輪動與排名

把相對強弱、選幣能力、換手成本和板塊配置拆開評估，保留每個時點當時可見的幣種池。

**判讀限制**　同一代幣可屬多個類別。類別名稱、合約映射與權重需保存當時版本。所有比較只用當時能交易的標的。

> 模擬推導｜兩種選法報酬一樣時，另比換手、集中度與可成交量。若原持有 A、B，新名單 A、C，等權換一個位置是一半資產換手，實際包含賣出 B 和買入 C 兩邊成本。

- [同一枚幣同時屬於 AI 和基礎建設，板塊報酬怎麼避免重算？](market.md#note-sector_overlap)　定義與計算
- [板塊漲幅第一，領漲的是整體還是單一權值幣？](market.md#note-leader_concentration)　定義與計算
- [模型給出的選幣順位和後續表現有多一致？](prediction.md#note-rank_ic)　定義與計算
- [選前三名中了兩枚，和隨機選幣差多少？](validation.md#note-topk_precision)　定義與計算
- [排名只差一名，換來換去會消耗多少成本？](execution.md#note-rank_turnover)　定義與計算
- [收益究竟來自選對板塊，還是在板塊裡選對幣？](validation.md#note-rotation_attribution)　定義與計算

[回主題目錄](#topics)

<a id="path-forecast"></a>

## AI 預測模型與區間

先定義要預測的是價格、方向、區間或價位先後順序，再比較 Kronos、TimesFM 與簡單基準。

**判讀限制**　模型版本、輸入欄位、允許看到的時間、預測期限和失敗比例必須一起保存。精度改善不等於扣除成本後獲利。

> 教學情境｜同樣預報一小時後為 102，若目前 100，期間可能先到 96 再回升，也可能直接漲到 102。兩條路徑的終點相同，對停損 98 的模擬結論卻不同。

- [同一根 K 線送給 Kronos 和 TimesFM，實際輸入有何不同？](prediction.md#note-model_input_contract)　定義與計算
- [價格預測的平均誤差很小，為何仍要比最後收盤？](prediction.md#note-naive_error_skill)　定義與計算
- [P10 到 P90 的價格區間，怎麼查它是否太寬或太窄？](prediction.md#note-quantile_coverage)　定義與計算
- [只預測到期價格，能否知道停利和停損哪個先到？](prediction.md#note-path_first_touch)　定義與計算
- [模型只在容易的行情回傳結果，如何公平比較？](validation.md#note-forecast_missingness)　定義與計算
- [兩個模型各自準確，平均後一定更好嗎？](prediction.md#note-ensemble_errors)　待驗證假說

[回主題目錄](#topics)

<a id="path-casebook"></a>

## 六個未通過驗證的專案案例

讀既有報告時，先問比較對象、樣本期間、預先規定的門檻和未通過的原因，再看最吸引人的單一數字。

**判讀限制**　只引用保存過的歷史結果。未開啟區間維持未開啟。研究結論限原版本、資料和成本假設，不能推廣成所有市場的通則。

> 閱讀示例｜把「勝過持有全部幣種」「勝過隨機選幣」「每年都獲利」分成三個問題。同一份研究可以在前兩個問題得到肯定，仍未通過第三個條件。

- [Kronos 和 TimesFM 的九項歷史比較為何沒有進入組合？](failures.md#note-historical_forecast_gate)　既有研究結果
- [兩年都有正報酬，怎麼測行情標籤是否真的有用？](failures.md#note-state_placebo)　既有研究結果
- [強勢幣輪動兩年賺 87.2%，為何仍然不合格？](failures.md#note-rotation_control)　既有研究結果
- [48 個選幣評分模型，如何避免只拿冠軍說故事？](failures.md#note-model_paired_controls)　既有研究結果
- [特殊回撤比例真的優於一般比例嗎？](failures.md#note-retracement_placebo)　既有研究結果
- [資金費率對沖十項過九項，為何不能換算成九十分？](failures.md#note-carry_hard_gate)　既有研究結果

[回主題目錄](#topics)

<a id="path-wyckoff"></a>

## 威科夫理論與區間事件

先畫出暫定區間，再依序記下賣壓、反彈、回測、突破與回踩。先前趨勢和後續確認會改變事件的解釋。

**判讀限制**　階段是用來整理觀察的假說。區間可能缺少某個典型事件，不能補畫。區間與門檻的數字是教學設定。

> 模擬推導｜區間 90 至 100，上破後縮量回踩，低點 99，收回 101。若下一根假設成交 101，以回踩低點下方一單位 98 作失效價，距離 3。先前阻力 107 只提供 2R 的毛空間。若成交跳到 104，原目標只剩 0.5R。未計手續費或滑價。

- [如何用賣出高潮與自動反彈建立第一個候選區間？](market.md#note-wy_range_seed)　待驗證假說
- [二次測試 ST 和單純再碰一次支撐差在哪？](market.md#note-wy_secondary_test)　待驗證假說
- [有掃過前低就能叫 Spring 嗎？](market.md#note-wy_spring_sequence)　待驗證假說
- [強勢訊號 SOS 出現後，如何找出最後支撐點 LPS 候選？](market.md#note-wy_sos_lps)　待驗證假說
- [高位假突破 UT 和派發末期的 UTAD 如何區分？](market.md#note-wy_distribution_upthrust)　待驗證假說
- [弱勢訊號 SOW 後的反彈，何時較像最後供給點 LPSY？](market.md#note-wy_sow_lpsy)　待驗證假說

[回主題目錄](#topics)

<a id="path-breadth"></a>

## 市場廣度與參與程度

廣度回答「有多少標的一起動」。先固定幣池、報價幣、日界線、歷史長度與缺價處理，才比較不同天的數字。

**判讀限制**　傳統股票的廣度方法可作為研究起點。這裡的幣種窗口是教學參數，沒有把股市門檻當成加密市場的歷史結論。

> 教學情境｜BTC 創高，幣池中僅三成站上中期均線。先查成分更換、穩定幣和包裝幣，再查看短中期廣度。少數幣領漲和即將全面下跌是兩個不同的假說。

- [同一批幣為什麼會算出兩個不同的上漲比例？](market.md#note-breadth_universe)　定義與計算
- [漲跌家數線會怎麼受到幣種數量成長影響？](market.md#note-advance_decline_path)　定義與計算
- [短期廣度回升，中期廣度仍弱代表什麼？](market.md#note-above_average_matrix)　定義與計算
- [創新高比率很高，為什麼仍可能只有少數幣在漲？](market.md#note-high_low_denominators)　定義與計算
- [多數幣上漲，但成交金額集中在下跌幣，怎麼解讀？](market.md#note-breadth_volume_split)　待驗證假說
- [指數創高但廣度沒有創高，怎麼驗證背離有沒有用？](validation.md#note-breadth_divergence)　待驗證假說

[回主題目錄](#topics)

<a id="path-options"></a>

## 選擇權與波動率

每筆資料要保存交易所、標的、到期時間、履約價、買賣權別、報價幣、乘數和估值時間。先對齊這些條件，再比較波動率和曝險。

**判讀限制**　下列數字是簡化的線性報價算例。加密選擇權的計價、結算與 Delta 定義依合約而異。無持有人方向資訊時不能還原造市商部位。

> 教學情境｜同到期的買權與賣權可以同時變貴。先拆標的價格移動、波動率變化和時間耗損，再問是否有方向資訊。若價差太寬，先報可觀察範圍，不給單點估值。

- [隱含波動率 IV 和已實現波動率如何對齊？](market.md#note-implied_realized_vol)　定義與計算
- [年化 IV 60%，換算一天的波動尺度是多少？](risk.md#note-volatility_move)　定義與計算
- [25 Delta 偏斜正負號相反，哪份報告有錯？](market.md#note-risk_reversal_sign)　定義與計算
- [近月 IV 比遠月高，能把兩個百分比直接相減當成遠期波動嗎？](market.md#note-option_curve)　定義與計算
- [賣買權比率 PCR 上升，新增的都是看空部位嗎？](market.md#note-pcr_denominators)　定義與計算
- [Delta 與 Gamma 如何解釋同一口選擇權曝險改變？](risk.md#note-option_gamma_local)　定義與計算

[回主題目錄](#topics)

<a id="path-macro"></a>

## 總體經濟公告與事件研究

將已知共識、初次公布值、後續修正值、消息到達時間和價格反應放在同一張時間表。所有算例都是假設數字。

**判讀限制**　用實際公告與資料送達時間，原始時區、UTC 和台北時間都要能查回。政策預期與行情反應要分開，避免事後歸因。

> 教學情境｜資料在台北 20:30:00 公布，研究端 20:30:04 才收到。前四秒可用來研究市場反應，但不能當成收到訊息後可成交的價格。若只有分鐘棒，標記秒級順序未知。

- [CPI 高於前月卻低於預期，意外值該怎麼算？](market.md#note-inflation_surprise)　定義與計算
- [非農新增就業超預期，為何還要看前兩個月修正？](market.md#note-payroll_revision)　定義與計算
- [同樣宣布降息一碼，怎麼衡量已被市場預期的部分？](market.md#note-rate_expectation)　定義與計算
- [FOMC 聲明、記者會和會議紀錄應該共用一個時間點嗎？](validation.md#note-fomc_windows)　定義與計算
- [美東早上 8:30 的公告，台北每次都是晚上 8:30 嗎？](execution.md#note-release_clock)　定義與計算
- [公告後漲了 2%，如何判斷是不是消息效果？](validation.md#note-vintage_event_control)　待驗證假說

[回主題目錄](#topics)
