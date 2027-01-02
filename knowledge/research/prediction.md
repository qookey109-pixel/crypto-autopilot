# 機器學習與量化預測

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [研究索引](index.json)

從一根已收盤的 K 線到一筆可驗證的預測，先分清輸入、答案和真正可得的收益。

[查 43 欄的輸入、週期與縮放](features.md)

<a id="note-feature_recipe"></a>

## 同名指標能直接當成同一個模型輸入嗎？

**定義與計算** · [回導讀](paths.md#path-basics)

逐欄記錄原始價格、週期、輸出位置、縮放方式及資料可得時間。保留還沒累積足夠資料的空值。教材把多欄輸出分開，最後按欄名排序。

> 現有 EMA 條目看收盤與 20 期線的關係。教材先算 EMA30，再減去當根高低均價並除以收盤。若三者依序為 102、101、100，模型輸入為 0.01。

**核對方式**　用同一段資料比較首個有效位置與每欄數值。若把布林帶的 5 期換成 20 期，須另標版本，不能沿用原模型。另用長短兩段歷史重算同一時點，看差異會不會改變預測的正負、掛價或決定，因為均線類指標會受更早的資料影響。

**判讀限制**　同名函式若輸入價格、縮放基準或暖機期不同，模型看到的就不是同一欄。

延伸查閱　[指數移動平均](../entries/indicator/ema.md) · [布林帶](../entries/indicator/bollinger_bands.md) · [限價模型公開教材](https://github.com/richmanbtc/mlbot_tutorial/blob/227af4bb3b29e756752f83fa9184904224f7cd15/work/tutorial.ipynb) · [TA-Lib 函式表](https://ta-lib.org/functions/)

<a id="note-target_return"></a>

## 掛單沒成交，訓練資料要留嗎？

**定義與計算** · [回導讀](paths.md#path-basics)

以只等下一根的掛單為例，買向答案為退出價 ÷ 進場價 − 1 − 2f，賣向為 1 − 回補價 ÷ 進場價 − 2f。f 是每邊費率。確認未成交記 0，缺下一根資料或成交後仍未退出則保留未決。

> 10 次機會中 4 次成交，每次成交平均淨賺 12 個基點，另 6 次確定未成交。平均每次機會為 4.8 個基點。1 個基點等於 0.01%。

**核對方式**　同時報告每次掛單和每次成交的平均值、未決數及等待時間。已成交但尚未結束的部位仍有風險。標籤的掛單期限和退出規則要和執行時一致。用一根未成交就撤單的標籤訓練，就不能在執行時一直追價。加上停損或時間退出後，標籤也要重做。

**判讀限制**　必須先證實未成交，不能將結果未定的樣本當成零報酬。

延伸查閱　[成交模擬的兩種假設](https://note.com/btcml/n/n9f730e59848c) · [限價模型公開教材](https://github.com/richmanbtc/mlbot_tutorial/blob/227af4bb3b29e756752f83fa9184904224f7cd15/work/tutorial.ipynb)

<a id="note-side_regression"></a>

## LightGBM 的兩個分數要怎麼讀？

**定義與計算** · [回導讀](paths.md#path-basics)

公開範例把同一列特徵配上買、賣兩組淨報酬，各訓練一個迴歸器。用平方誤差說明時，後續的樹會根據先前預測的殘差修正估計。兩邊的數值單位都是報酬。

> 若買向為 +0.0006、賣向為 −0.0004，換算是 +6 與 −4 個基點。兩者都為正也可能發生，不能把它們加成 100%。

**核對方式**　每筆預測綁定模型、特徵順序、成本與掛單版本。分方向比較實際結果及從不篩選的對照組，避免把分數當成勝率。對照組使用相同行情、限價和資金上限，比較每次都掛與只在預測為正時掛，差距才是模型增加的價值。另一種標法是事先定好停利、停損和最長時間，看先碰到哪一個，再分成大漲、盤整、大跌三類。同一根 K 線兩邊都碰到時標為未定。標法換了就是另一個模型，要和原本的報酬標法在同一段時間比較，還沒在本專案驗證。

**判讀限制**　淨報酬的迴歸值沒有機率上下界，不能讀成方向命中率。

延伸查閱　[限價模型公開教材](https://github.com/richmanbtc/mlbot_tutorial/blob/227af4bb3b29e756752f83fa9184904224f7cd15/work/tutorial.ipynb) · [LightGBM 迴歸器](https://lightgbm.readthedocs.io/en/stable/pythonapi/lightgbm.LGBMRegressor.html)

<a id="note-drift"></a>

## 模型是否只學會辨認某段行情？

**待驗證假說** · [回導讀](paths.md#path-basics)

暫時拿掉報酬答案，改用特徵預測資料在時間軸上的序號。若序號容易被還原，逐段檢查價格水準、波動、費率及流動性。

> 同樣的絕對價差 10，在收盤 100 和 1,000 時分別占 10% 與 1%。比較縮放前後，哪些欄位仍容易透露所屬時期。

**核對方式**　這項檢查只能找出分布差異。是否降低未來預測誤差，需要在相同時間窗做前推比較，不能用日期辨識分數宣稱策略有效。

**判讀限制**　能區分新舊時段只代表資料可辨識，還不能斷定模型失效。

延伸查閱　[時間辨識實驗](https://github.com/richmanbtc/mlbot_tutorial/blob/227af4bb3b29e756752f83fa9184904224f7cd15/work/non_stationarity_score.ipynb) · [標準化波幅](../entries/indicator/natr.md)

<a id="note-closed_frames"></a>

## 15 分鐘、1 小時、4 小時和日線要在哪一刻對齊？

**定義與計算** · [回導讀](paths.md#path-basics)

先固定交易所的切日與分桶規則。用每根資料可被讀到的時間做向後配對。日線描述大方向，4 小時標區間，1 小時辨識結構，15 分鐘記錄觸發。四層角色是研究假設，要個別驗證。

> 假設整點對齊 UTC，台北 10:15 決策且資料無延遲。最後可用的 15 分鐘、1 小時、4 小時和日線分別結束於 10:15、10:00、08:00 和 08:00。12:00 才結束的 4 小時棒不能用。

**核對方式**　把決策延後或提前一秒，核對各層的結束與接收時間。重播只留當時資料，若較早訊號跟著未收盤的大週期變動，就有偷看未來的問題。

**判讀限制**　收盤時間已過但資料還沒到達，仍不屬於當時資訊。

延伸查閱　[跨週期資料的確認時點](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-calibration_bins"></a>

## 說有七成機率上漲，怎麼知道七成可信？

**定義與計算** · [回導讀](paths.md#path-basics)

先定義事件為接下來四根收盤報酬大於零。按預測機率固定分組，逐組列樣本數、平均機率及事件比例。校準用的區段要在最終評估期之前，兩者不能共用答案。

> 某組 100 次平均預報 70%，只有 54 次上漲。這組高估 16 個百分點。另一組只有 3 次時，即使全對，也不宜據此宣稱穩定。

**核對方式**　在不同月份重畫可靠度圖。另按趨勢與盤整分組，保留空組和每組分母。重疊標籤用時間區塊估計不確定性。要把機率換成預期報酬，用機率 × 平均獲利 −（1 − 機率）× 平均虧損 − 成本。平均獲利和虧損要從訓練段的實際出場算，不能隨手填。機率還沒校準、成本漏扣時，用它決定部位大小（例如凱利公式）會押太大。

**判讀限制**　分組內只有少數觀察或標籤大幅重疊時，頻率估計會很不穩定。

延伸查閱　[機率校準與可靠度圖](https://scikit-learn.org/stable/modules/calibration.html) · [時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)

<a id="note-probability_loss"></a>

## 兩個方向都猜對的模型，機率品質如何比較？

**定義與計算** · [回導讀](paths.md#path-basics)

二元 Brier 分數是每次預測機率與 0 或 1 結果之差的平方平均，越低越好。與只用較早訓練期上漲比例的固定預報比較。這個分數同時受辨識力與校準影響。

> 結果為 1、0。甲報 0.8、0.3，分數為 (0.04＋0.09) ÷ 2＝0.065。乙報 0.6、0.4，分數為 0.16。用 0.5 判方向兩者都答對。

**核對方式**　用同一批時點、同一事件和同一到期日計分。另查可靠度與扣成本的結果，不用機率分數代替損益。

**判讀限制**　預測的事件不同，即使分數名稱一樣也不能比較高低。

延伸查閱　[Brier 分數](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.brier_score_loss.html) · [機率校準與可靠度圖](https://scikit-learn.org/stable/modules/calibration.html)

<a id="note-same_input"></a>

## 四個指標同時轉強，應算幾份證據？

**定義與計算** · [回導讀](paths.md#path-basics)

畫出輸入、轉換與判定條件。先合併數學等價的訊號，再將共用價格來源的訊號分組。最後分別移除成交量、結構或趨勢條件，比較相同區間的新增資訊。

> 同參數的 MACD 上穿訊號線和柱狀圖由非正轉正是同一件事。相同視窗且最高大於最低時，未平滑的快 %K＝Williams %R＋100。快 %K 為 85 時，%R 就是 −15。

**核對方式**　檢查平滑、等號、時點及零分母。RSI 和 KD 可能相關，但沒有上述恆等式。多加一層若只減少出手次數，須和同樣稀疏的基準比較。

**判讀限制**　線性轉換後的同一組輸入不應重複算成獨立確認。

延伸查閱　[MACD](../entries/indicator/macd.md) · [快速隨機指標](../entries/indicator/stochastic_fast.md) · [威廉指標](../entries/indicator/williams_r.md) · [技術評級（精簡版）](../entries/strategy/technical_rating.md)

<a id="note-contrary_signals"></a>

## 大週期偏多、小週期轉弱，怎麼保留兩種解讀？

**待驗證假說** · [回導讀](paths.md#path-basics)

先區分背景、觸發與失效。大週期方向不會取消小週期跌破關鍵位的事實。事先寫好續勢、反轉與暫不分類的分界，衝突期間單列觀察。

> 4 小時仍在上升，1 小時支撐為 100。15 分鐘跌至 98 後收 101，屬跌破後收回的候選。若 1 小時已收 97，原先的守穩假設便失效。

**核對方式**　鎖定支撐位的形成時間。比較只看大週期、加觸發、再加失效條件三組，記錄被過濾的好壞案例，不能只挑最後保留的贏家。

**判讀限制**　不同持有期限的判讀可能同時成立，不能靠投票抹掉時間差。

延伸查閱　[跨週期資料的確認時點](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/) · [流動性掃單](../entries/chart_pattern/liquidity_sweep.md) · [趨勢回檔](../entries/strategy/trend_pullback.md) · [假突破反向](../entries/strategy/failed_breakout.md)

<a id="note-rank_ic"></a>

## 模型給出的選幣順位和後續表現有多一致？

**定義與計算** · [回導讀](paths.md#path-rotation)

同一時點把預測分數和未來同期間報酬各自排名，算兩列名次的 Spearman 相關。平手用平均名次。每期各算一次，再看跨期分布。

> 甲乙丙的預測名次為 1、2、3，實現名次為 1、3、2。名次差平方和為 2，無平手公式 1−6×2 ÷ (3×8)＝0.5。

**核對方式**　另報每期有效幣數、相關正值占比和最差區段。若所有預測都一樣，相關未定義，不能填零。

**判讀限制**　把數百個同日幣種當作數百個獨立交易日，或用同一幣跨時間的百分位代替橫截面名次。

延伸查閱　[Spearman 等級相關](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.spearmanr.html) · [選幣與隨機對照設計](../../config/coin_rotation_plan_v0_1.json) · [百分位排名](../entries/indicator/percent_rank.md)

相關紀錄　[熱門幣輪動與下市偏誤](reviews.md#reviews-rotation_control)

<a id="note-model_input_contract"></a>

## 同一根 K 線送給 Kronos 和 TimesFM，實際輸入有何不同？

**定義與計算** · [回導讀](paths.md#path-forecast)

在本專案固定的版本中，Kronos-mini 接收開高低收、成交量、成交額與時間戳，TimesFM 2.5 的這次試驗只接收收盤序列。先對齊同一小時的截止點、缺值及單位，再比較輸出。

> 同為收盤 100 的兩根棒，一根高低 110 和 95，另一根 101 和 99。只看收盤的輸入在這一點相同，多欄輸入仍不同。不能由此保證多欄預測較準。

**核對方式**　對照模型版本、時間切分和轉換前後的最後一列。成交額與成交量維度不同，不得將一欄直接複製給另一欄。

**判讀限制**　把專案這一次使用的欄位誤寫成模型永遠的能力限制，或讓其中一個模型多看到未來一根。

延伸查閱　[專案固定的模型輸入](../../config/forecast_model_trial_v0_1.json) · [Kronos 官方程式與輸入規格](https://github.com/shiyu-coder/Kronos) · [TimesFM 官方程式與分位數預測](https://github.com/google-research/timesfm)

<a id="note-naive_error_skill"></a>

## 價格預測的平均誤差很小，為何仍要比最後收盤？

**定義與計算** · [回導讀](paths.md#path-forecast)

以決策時最後收盤作各期限的樸素預報，逐一對齊預報起點和實現價。兩者都用平均絕對誤差 MAE。定義相對改善為 1−模型 MAE ÷ 基準 MAE。

> 兩次實際價格都是 100。模型預報 99、103，MAE＝2。當時最後收盤是 99、101，基準 MAE＝1。相對改善為 −100%，代表誤差加倍，不代表本金變動。

**核對方式**　分幣及期限計算。不同價格尺度先做同一幣內比較，再按預定權重彙總。另報因缺預報而未配對的起點。

**判讀限制**　基準誤差為零時仍做除法，或讓基準涵蓋所有時段而模型只評容易的時段。

延伸查閱　[樸素預測基準](https://otexts.com/fpp3/simple-methods.html) · [專案滾動預測比較設計](../../config/forecast_history_trial_v0_1.json)

<a id="note-quantile_coverage"></a>

## P10 到 P90 的價格區間，怎麼查它是否太寬或太窄？

**定義與計算** · [回導讀](paths.md#path-forecast)

P10、P90 是預測分布的第十和第九十分位數。兩者夾出的中央區間名目覆蓋為 80%。同時統計實際落入比例、平均寬度、上下兩側超界比例。

> 100 次預報有 81 次落在區間，18 次低於下界，1 次高於上界。整體看似接近 80%，但下方超界遠多於上方。

**核對方式**　按期限、幣種、波動狀態和資料缺漏分組。比較相同覆蓋下的寬度，並檢查 P10、P50、P90 的順序。

**判讀限制**　把每個時間點的中央區間當成整段價格路徑都有 80% 機會留在其中，或把上下界直接當停損停利。

延伸查閱　[TimesFM 官方程式與分位數預測](https://github.com/google-research/timesfm) · [預測區間與分布](https://otexts.com/fpp3/prediction-intervals.html) · [專案滾動預測比較設計](../../config/forecast_history_trial_v0_1.json)

<a id="note-path_first_touch"></a>

## 只預測到期價格，能否知道停利和停損哪個先到？

**定義與計算** · [回導讀](paths.md#path-forecast)

對每條有時間順序的預測路徑，從模擬成交之後尋找第一次碰上界、下界或到期。分別統計上界先到、下界先到、兩者皆未到與順序未知。只有終點分位數時不推斷先後。

> 從 100 開始，假設上界 104、下界 97。甲先到 105 後回 101，乙先到 96 再到 101，丙一路至 101。三者終點都是 101，分類各不相同。

**核對方式**　檢查路徑有無高低價、間隔和跳過價位的紀錄。模擬路徑占比要和後來實現的頻率比較，不能當作已校準機率。

**判讀限制**　只有平均路徑、只存終點，或同根雙觸卻沒有更細時間資料時，無法識別真實先後。

延伸查閱　[Kronos 官方程式與輸入規格](https://github.com/shiyu-coder/Kronos) · [預測區間與分布](https://otexts.com/fpp3/prediction-intervals.html) · [既有回放規則](../../src/crypto_autopilot/knowledge/rules.py)

<a id="note-ensemble_errors"></a>

## 兩個模型各自準確，平均後一定更好嗎？

**待驗證假說** · [回導讀](paths.md#path-forecast)

對同起點、同目標和同尺度的點預測計算誤差。平均後的誤差也等於兩個帶正負誤差的平均。檢查極端行情時是否同時偏向一側，先定組合資格再凍結權重。

> 實際為 100，甲報 98、乙報 102，等權得到 100。若甲報 98、乙報 96，等權得到 97，誤差 3 大於甲的 2。

**核對方式**　先用較早區段選可用成員，再在未用過的區段比較單一模型、固定平均及樸素基準。沒有合格成員就不形成組合。

**判讀限制**　用評估期挑權重，或將兩個模型的分位數簡單平均後直接宣稱得到等權混合分布的分位數。

延伸查閱　[多模型預測合併](https://otexts.com/fpp3/combinations.html) · [專案滾動預測比較設計](../../config/forecast_history_trial_v0_1.json) · [歷史預測試驗結論](https://github.com/qookey109-pixel/crypto-autopilot/blob/e0ebcdd809aa12500ef6e48db13dc812e25578cb/research/receipts/2026-12-22-forecast-history-trial-v0-1-completion.json)

<a id="note-winning_streak"></a>

## 連勝後的信心膨脹

**待驗證假說** · [回導讀](paths.md#path-behavior)

固定連勝長度，對照同品質訊號的主觀信心與實際達標率。

> 教學算例｜三連勝後信心從 60% 升到 80%，接著 20 次只中 11 次，實際 55%。

**核對方式**　和未連勝時的同類訊號比。

**判讀限制**　少量連續觀察不足以推斷長期偏誤。

延伸查閱　[CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals) · [機率校準與可靠度圖](https://scikit-learn.org/stable/modules/calibration.html)

<a id="note-recent_weight"></a>

## 近期暴跌如何影響主觀估計

**待驗證假說** · [回導讀](paths.md#path-behavior)

同一批資料分別先展示全期與最近一天行情，記下估計差。

> 教學算例｜先看月圖估跌 35%，先看最後一天暴跌估 55%，差 20 個百分點。

**核對方式**　隨機交換展示次序並固定預測期。

**判讀限制**　若兩次之間有新公告就多了新資訊。

延伸查閱　[CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals) · [機率校準與可靠度圖](https://scikit-learn.org/stable/modules/calibration.html)

<a id="note-scale_leak"></a>

## 標準化有沒有偷看未來

**定義與計算** · [回導讀](paths.md#path-model_bias)

只以訓練段估平均與標準差，封存後轉換後段。

> 教學算例｜訓練均值 100、標準差 10，值 120 標準分 2，誤用全期均值 110 且同尺度時只剩 1。

**核對方式**　修改未來資料，驗證舊輸入不變。

**判讀限制**　全期標準差仍會洩漏，即使已固定均值。

延伸查閱　[scikit-learn 資料洩漏與前處理](https://scikit-learn.org/stable/common_pitfalls.html) · [時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)

<a id="note-label_maturity"></a>

## 重訓時哪些標籤已成熟

**定義與計算** · [回導讀](paths.md#path-model_bias)

截點減預測跨度及標籤發布延遲，找最後可用決策時間。

> 教學算例｜台灣時間 18 時更新，預測 4 小時，發布延遲 15 分鐘，最後決策為 13 時 45 分。

**核對方式**　逐筆查標籤可讀時間。

**判讀限制**　停牌或延遲結算時固定時差不保證資料就緒。

延伸查閱　[時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-model_ready"></a>

## 資料截點與模型可用時間

**待驗證假說** · [回導讀](paths.md#path-model_bias)

保存訓練、驗證完成和發布時間，逐筆比對能用版本。

> 教學算例｜資料到 12 時，模型 12 時 40 分可用，12 時 15 分的預測早 25 分鐘。

**核對方式**　用前版模型還原等待期間輸出。

**判讀限制**　把最新權重回填到完成前會誇大更新速度。

延伸查閱　[專案滾動預測比較設計](../../config/forecast_history_trial_v0_1.json) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-news_revision"></a>

## 新聞摘要是否含有後續改寫

**待驗證假說** · [回導讀](paths.md#path-model_bias)

按文章識別碼保留首次文字與各次修改時間，依當時版本取特徵。

> 教學算例｜原文 9 時發布，10 時才補損失 500 萬，9 時 30 分預測不能引用該數字。

**核對方式**　核對標題和內文版本及取得時間。

**判讀限制**　只有最新全文和初刊日無法重建早期訊息。

延伸查閱　[ALFRED 歷次發布資料](https://fred.stlouisfed.org/docs/api/fred/alfred.html) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-feature_permute"></a>

## 同名欄位順序顛倒

**定義與計算** · [回導讀](paths.md#path-model_bias)

依封存順序排列，以各欄不同值的測試列查位置。

> 教學算例｜權重 2 和 1，輸入 3 和 8 得 14，顛倒後 19，相差 5。

**核對方式**　先查缺欄、重名及單位。

**判讀限制**　只核對欄數辨認不出交換。

延伸查閱　[專案固定的模型輸入](../../config/forecast_model_trial_v0_1.json) · [scikit-learn 資料洩漏與前處理](https://scikit-learn.org/stable/common_pitfalls.html)

<a id="note-warmup_mask"></a>

## 暖機不足與補零偏誤

**待驗證假說** · [回導讀](paths.md#path-model_bias)

計算有效回看長度，把尚未成熟與真實零分別標示。

> 教學算例｜要求 30 根只有 22 根，缺 8 根，占視窗 26.67%。

**核對方式**　比較成熟和新上市幣種分數分布。

**判讀限制**　未保留遮罩時無法分辨未知與真實靜止。

延伸查閱　[專案固定的模型輸入](../../config/forecast_model_trial_v0_1.json) · [TA-Lib 函式表](https://ta-lib.org/functions/)

<a id="note-class_blind"></a>

## 高正確率會漏掉所有急跌嗎

**定義與計算** · [回導讀](paths.md#path-model_bias)

把急跌當正類，並列整體正確率和被抓到的急跌占比。

> 教學算例｜100 段有 4 段急跌，全猜不跌正確率 96%，急跌召回率 0%。

**核對方式**　和全猜常見類別的基準比較。

**判讀限制**　完全沒有急跌的期間召回率無定義。

延伸查閱　[scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html) · [樸素預測基準](https://otexts.com/fpp3/simple-methods.html)

<a id="note-precision_shift"></a>

## 急跌變少時警報可信度

**定義與計算** · [回導讀](paths.md#path-model_bias)

固定召回率及誤報率，用實際正負樣本數還原真警報和假警報。

> 教學算例｜1,000 段有 20 次急跌，抓到 15 次，另誤報 49 次，精確率 23.44%。

**核對方式**　跨急跌占比不同的月份比較。

**判讀限制**　誤報率也變動時不能全歸因於急跌頻率。

延伸查閱　[scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html) · [機率校準與可靠度圖](https://scikit-learn.org/stable/modules/calibration.html)

<a id="note-log_surprise"></a>

## 過度自信猜錯的對數損失

**定義與計算** · [回導讀](paths.md#path-model_bias)

對實際發生類別的預測機率取負自然對數，再按相同事件平均。

> 教學算例｜實際為跌，給跌 0.01 和 0.2，損失各約 4.605 和 1.609。

**核對方式**　固定零機率的裁切精度並報極端次數。

**判讀限制**　拿上漲機率直接評跌的樣本會顛倒結論。

延伸查閱　[scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html) · [機率校準與可靠度圖](https://scikit-learn.org/stable/modules/calibration.html)

<a id="note-confidence_gap"></a>

## 整體校準掩蓋兩端失準

**待驗證假說** · [回導讀](paths.md#path-model_bias)

按樣本數加權各組預測機率與實際發生率的絕對差。

> 教學算例｜兩組等大，預測 20%、80%，實際 10%、90%，整體皆 50%，分組絕對差平均 10 個百分點。

**核對方式**　換等筆數與固定區間分組核對。

**判讀限制**　分箱過細且樣本少會放大抽樣波動。

延伸查閱　[機率校準與可靠度圖](https://scikit-learn.org/stable/modules/calibration.html) · [scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html)

<a id="note-abstention_curve"></a>

## 放棄預測犧牲多少覆蓋率

**待驗證假說** · [回導讀](paths.md#path-model_bias)

同批事件按事前信心門檻統計保留率與保留組錯誤率。

> 教學算例｜100 筆只回答 40 筆，錯 4 筆，覆蓋率 40%，有答錯誤率 10%。

**核對方式**　將刻意棄答、推論失敗及缺值分開。

**判讀限制**　只報有回答時的準確率會隱藏難例。

延伸查閱　[專案滾動預測比較設計](../../config/forecast_history_trial_v0_1.json) · [scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html)

<a id="note-direction_payoff"></a>

## 方向和幅度的預測落差

**定義與計算** · [回導讀](paths.md#path-model_bias)

同批報酬計正負號正確率和平均絕對誤差。

> 教學算例｜預測 +1%、−1%，實際 +8%、−6%，方向全對，平均仍差 6 個百分點。

**核對方式**　另報大波動期間的幅度偏差。

**判讀限制**　接近零的方向分類可能只反映最小跳動。

延伸查閱　[預測誤差與尺度](https://otexts.com/fpp3/accuracy.html) · [scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html)

<a id="note-scaled_error"></a>

## 不同幣價如何用 MASE 比較

**定義與計算** · [回導讀](paths.md#path-model_bias)

測試平均絕對誤差除訓練期一步樸素預測的平均絕對誤差。

> 教學算例｜測試誤差平均 3，訓練相鄰變動絕對值平均 4，MASE 0.75。

**核對方式**　檢查基準取訓練段並核對季節落後期。

**判讀限制**　訓練期完全不動時分母為零。

延伸查閱　[預測誤差與尺度](https://otexts.com/fpp3/accuracy.html) · [樸素預測基準](https://otexts.com/fpp3/simple-methods.html)

<a id="note-zero_target"></a>

## 微小報酬與百分比誤差

**定義與計算** · [回導讀](paths.md#path-model_bias)

相同絕對誤差分別用真值比例與基點表示。

> 教學算例｜實際 0.01%，預測 0.03%，差 2 基點，相對誤差 200%。

**核對方式**　列出零報酬及微小變動占比。

**判讀限制**　真值零時百分比誤差無定義，刪除會改變母體。

延伸查閱　[預測誤差與尺度](https://otexts.com/fpp3/accuracy.html) · [scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html)

<a id="note-quantile_order"></a>

## 分位數預測的順序

**定義與計算** · [回導讀](paths.md#path-model_bias)

逐筆檢查低分位、中位和高分位是否遞增或相等。

> 教學算例｜P10 為 102、P50 為 100、P90 為 108，低分位超過中位 2。

**核對方式**　留下原始輸出，另計校正後評分。

**判讀限制**　只留排序後輸出會看不出交叉頻率。

延伸查閱　[機率預測與區間評分](https://otexts.com/fpptr/distaccuracy.html) · [TimesFM 官方程式與分位數預測](https://github.com/google-research/timesfm)

<a id="note-pinball_loss"></a>

## 分位數損失如何懲罰低估

**定義與計算** · [回導讀](paths.md#path-model_bias)

實際減預測，非負乘分位機率，負值取絕對值乘一減分位機率。

> 教學算例｜P90 預測 100，實際 110 時損失 9，實際 90 時損失 1。

**核對方式**　核對套件是否把損失乘二。

**判讀限制**　用平均值的評分方式會忽略非對稱懲罰。

延伸查閱　[機率預測與區間評分](https://otexts.com/fpptr/distaccuracy.html) · [scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html)

<a id="note-interval_score"></a>

## 區間寬度和漏接尾端的共同評分

**定義與計算** · [回導讀](paths.md#path-model_bias)

中央區間寬度加超界距離乘二除以兩尾總機率，未超界則僅計寬度。

> 教學算例｜80% 區間 90 至 110，實際 115，分數 20＋50＝70，越低越好。

**核對方式**　同一覆蓋目標下比較平均分。

**判讀限制**　名目覆蓋不同時超界權重不同，不能直接混排。

延伸查閱　[機率預測與區間評分](https://otexts.com/fpptr/distaccuracy.html) · [預測區間與分布](https://otexts.com/fpp3/prediction-intervals.html)

<a id="note-residual_run"></a>

## 預測殘差是否連續同向

**待驗證假說** · [回導讀](paths.md#path-model_bias)

實際減預測，檢查平均偏差和預定落後期的自相關。

> 教學算例｜四期誤差 +2、+3、+1、+2，平均 +2，四期都低估。

**核對方式**　用長樣本檢驗相同週期是否延續。

**判讀限制**　重疊視窗本身會產生相關，短串同號也可能偶然。

延伸查閱　[預測殘差診斷](https://otexts.com/fpp3/diagnostics.html) · [時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)

<a id="note-tail_share"></a>

## 極端行情占掉多少平方誤差

**待驗證假說** · [回導讀](paths.md#path-model_bias)

按單筆平方誤差排序，計預定最差比例占總平方誤差的份額。

> 教學算例｜五筆誤差 1、1、1、1、6，最大一筆占 36 ÷ 40＝90%。

**核對方式**　依幣種與波動狀態拆分最差事件。

**判讀限制**　刪去極端點再報平均會掩蓋尾端風險。

延伸查閱　[scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html) · [預測誤差與尺度](https://otexts.com/fpp3/accuracy.html)

<a id="note-seed_dispersion"></a>

## 更換抽樣種子是否改變方向

**待驗證假說** · [回導讀](paths.md#path-model_bias)

固定權重、輸入和推論設定，僅變動預先指定的種子。

> 教學算例｜同一輸入重跑 20 次，13 次看漲、7 次看跌，看漲占 65%。

**核對方式**　先固定種子重跑，區隔環境和抽樣差異。

**判讀限制**　重跑比例只描述模型輸出，不能當市場上漲機率。

延伸查閱　[Kronos 官方程式與輸入規格](https://github.com/shiyu-coder/Kronos) · [機率校準與可靠度圖](https://scikit-learn.org/stable/modules/calibration.html)

<a id="note-class_macro"></a>

## 平均分數如何掩蓋模型不會辨認盤整？

**定義與計算** · [回導讀](paths.md#path-ensemble_audit)

分別算漲、跌、盤整的召回率，再比較等類權重與按樣本量加權。

> 教學算例｜漲、跌、盤整各有 45、45、10 筆，召回率 100%、100%、0%，整體準確率 90%，類別等權僅 66.67%。

**核對方式**　逐類列出樣本數與漏判方向。

**判讀限制**　類別不存在時要明示缺值處理。

延伸查閱　[scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-threshold_cost"></a>

## 錯過急跌與誤報一次的代價不同，怎麼選評估指標？

**定義與計算** · [回導讀](paths.md#path-ensemble_audit)

在開發前固定兩類失誤的示意成本，逐門檻計算成本總額。

> 教學算例｜漏報每次 8、誤報每次 1，甲漏 2 誤 3 成本 19，乙漏 1 誤 8 成本 16。

**核對方式**　在另一段時期固定成本和門檻再比。

**判讀限制**　不能事後改成本使偏好的模型勝出。

延伸查閱　[scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-feature_perm"></a>

## 打亂一個欄位沒有影響就代表它無用嗎？

**待驗證假說** · [回導讀](paths.md#path-ensemble_audit)

固定模型和評估集，分別打亂單一欄位和整組同源欄位，比較分數下降幅度。相關欄位可以互相替代，單欄結果可能低估整組資訊。

> 教學算例｜原分數 0.78，單欄置換 0.77，相關兩欄共同置換 0.61，下降 0.17。

**核對方式**　保留時間結構做區段置換，重複估計變動幅度。

**判讀限制**　置換結果不證明因果，任意洗牌還可能產生不合理組合。

延伸查閱　[scikit-learn｜置換重要性](https://scikit-learn.org/stable/modules/permutation_importance.html) · [驗證設計](../../docs/STRATEGY_EDGE_VALIDATION_V0_1.md)

<a id="note-vote_soft"></a>

## 多數決與平均機率為何給出相反方向？

**定義與計算** · [回導讀](paths.md#path-ensemble_audit)

硬投票比較各模型類別，軟投票在相同目標和權重下比較平均機率。

> 教學算例｜三個上漲機率 0.51、0.51、0.01，過半票看漲，均值 0.3433 卻低於 0.5。

**核對方式**　檢查各成員的校準與類別順序。

**判讀限制**　分數若不是同一事件的機率就不能當機率平均。

延伸查閱　[scikit-learn｜投票與堆疊](https://scikit-learn.org/stable/modules/ensemble.html) · [機率校準與可靠度圖](https://scikit-learn.org/stable/modules/calibration.html)

<a id="note-stack_out_of_fold"></a>

## 訓練第二層模型時，第一層輸出該取自哪裡？

**定義與計算** · [回導讀](paths.md#path-ensemble_audit)

先用更早時段擬合第一層，對下一段產生未參與擬合的預測，再交給第二層。

> 教學算例｜用第 1 到 3 月訓練後預測第 4 月，再用第 1 到 4 月訓練後預測第 5 月。第二層使用第 4、5 月的預測與已成熟標籤，第 6 月另留比較。

**核對方式**　每個輸出都要證明擬合時尚未看見其答案。

**判讀限制**　一般隨機交叉驗證不保證時間順序，標籤跨界仍須排除。

延伸查閱　[scikit-learn｜堆疊模型與樣本外預測](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.StackingClassifier.html) · [預測原理與實務｜時間序列交叉驗證](https://otexts.com/fpp3/tscv.html)

<a id="note-state_prior"></a>

## 隱馬可夫模型的預測機率（HMM）

**定義與計算** · [回導讀](paths.md#path-regime_filter)

將上期各狀態機率乘上轉入高波動的條件機率再加總。

> 計算示例｜低、高波動權重為0.8、0.2，轉高機率為0.1、0.7，下一期高波動先驗為0.22。

**核對方式**　逐列確認轉移矩陣合計為1。

**判讀限制**　矩陣若以未來資料擬合，先驗已受後見資訊影響。

延伸查閱　[Rabiner｜隱馬可夫模型](https://doi.org/10.1109/5.18626) · [Hamilton｜經濟時間序列的狀態轉換](https://doi.org/10.2307/1912559)

<a id="note-state_filter"></a>

## 濾波機率（Filtered probability）

**定義與計算** · [回導讀](paths.md#path-regime_filter)

將各狀態先驗乘當期觀測似然，再除以全部加權似然之和。

> 計算示例｜兩狀態先驗相同，高波動下觀測似然為低波動的3倍，高波動後驗為75%。

**核對方式**　只用該期收盤前已收到的輸入重算。

**判讀限制**　兩側似然均為零時須檢查分布或數值下溢。

延伸查閱　[Rabiner｜隱馬可夫模型](https://doi.org/10.1109/5.18626) · [市場狀態與對照設計](../../config/market_state_strategy_selection_plan_v0_1.json)

<a id="note-state_smooth"></a>

## 平滑修訂幅度（Smoothing revision）

**定義與計算** · [回導讀](paths.md#path-regime_filter)

同一時點以全段平滑機率減去即時濾波機率，量化未來觀測帶來的修訂。

> 計算示例｜原判斷0.35，事後升為0.82，修訂47個百分點。

**核對方式**　固定參數再逐步延長可見樣本。

**判讀限制**　若同時重新估參，差值還包含模型改版效果。

延伸查閱　[Rabiner｜隱馬可夫模型](https://doi.org/10.1109/5.18626) · [跨週期資料的確認時點](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/)

<a id="note-state_spell"></a>

## 狀態平均停留期（Expected duration）

**定義與計算** · [回導讀](paths.md#path-regime_filter)

齊次一階鏈中，自留機率為p，含起始期的平均長度為1÷(1−p)。

> 計算示例｜每小時自留率0.875，平均停留8小時。

**核對方式**　分開完整區段與尚未結束的區段。

**判讀限制**　自留率隨停留時間改變時，幾何分布假設失效。

延伸查閱　[Hamilton｜經濟時間序列的狀態轉換](https://doi.org/10.2307/1912559) · [Rabiner｜隱馬可夫模型](https://doi.org/10.1109/5.18626)

<a id="note-state_horizon"></a>

## 多期狀態轉移（Transition power）

**定義與計算** · [回導讀](paths.md#path-regime_filter)

以矩陣連乘計算跨期終點機率，保留離開又返回的路徑。

> 計算示例｜高轉高0.8，低轉高0.3，從高開始兩期後仍高的機率為0.64＋0.06＝0.70。

**核對方式**　與連續兩期都高的0.64分列。

**判讀限制**　期間若有制度切換，不能重用單一矩陣。

延伸查閱　[Rabiner｜隱馬可夫模型](https://doi.org/10.1109/5.18626) · [Hamilton｜經濟時間序列的狀態轉換](https://doi.org/10.2307/1912559)

<a id="note-state_mix"></a>

## 狀態切換迴歸（Markov switching regression）

**定義與計算** · [回導讀](paths.md#path-regime_filter)

各狀態條件均值按預測權重加總，保留各自截距與斜率。

> 計算示例｜兩狀態預測為−2%及1%，權重各三成與七成，合成期望為0.1%。

**核對方式**　將加權值與只選最大權重的結果並列。

**判讀限制**　不同預測期限的均值不可直接混合。

延伸查閱　[Hamilton｜經濟時間序列的狀態轉換](https://doi.org/10.2307/1912559) · [多模型預測合併](https://otexts.com/fpp3/combinations.html)

<a id="note-state_align"></a>

## 隱狀態標籤對齊（Label switching）

**定義與計算** · [回導讀](paths.md#path-regime_filter)

按訓練窗內的條件波動排序，為每次重估建立狀態代號對照。

> 計算示例｜舊模型狀態1波動4%，新版狀態1為1%、狀態2為4%，高波動代號轉成2。

**核對方式**　保存排序前後代號及估計誤差。

**判讀限制**　兩狀態波動重疊時，強行排序可能製造假切換。

延伸查閱　[Rabiner｜隱馬可夫模型](https://doi.org/10.1109/5.18626) · [Hamilton｜經濟時間序列的狀態轉換](https://doi.org/10.2307/1912559)

<a id="note-state_entropy"></a>

## 狀態熵（State entropy）

**定義與計算** · [回導讀](paths.md#path-regime_filter)

對各正機率計算負的機率乘以二底對數再加總，描述分類分散程度。

> 計算示例｜兩類各半為1 bit，完全確定一類為0 bit。

**核對方式**　狀態數不同時除以最大熵再比較。

**判讀限制**　低熵只能表示模型集中，無法證明分類正確。

延伸查閱　[Rabiner｜隱馬可夫模型](https://doi.org/10.1109/5.18626) · [機率校準與可靠度圖](https://scikit-learn.org/stable/modules/calibration.html)

<a id="note-state_cusum"></a>

## 單側累積和（CUSUM）

**定義與計算** · [回導讀](paths.md#path-regime_filter)

將前值加標準化殘差再減參考漂移量，負值歸零，追蹤持續上移。

> 計算示例｜起值0，殘差1、−1、2，每步扣0.5，路徑為0.5、0、1.5。

**核對方式**　下移另用反號序列，記錄首次越界時刻。

**判讀限制**　基準波動被異常段污染會縮小標準化偏差。

延伸查閱　[NIST｜累積和管制圖](https://www.itl.nist.gov/div898/handbook/pmc/section3/pmc323.htm) · [預測殘差診斷](https://otexts.com/fpp3/diagnostics.html)

<a id="note-state_arl"></a>

## 平均警報間隔（Average run length）

**定義與計算** · [回導讀](paths.md#path-regime_filter)

在無轉換的對照序列上計算每次重置至誤報的長度，再取平均。

> 計算示例｜三次完整等待期40、70、100根，平均70根。

**核對方式**　另列觀察結束仍無警報的截尾段。

**判讀限制**　忽略長期未觸發的樣本會低估等待時間。

延伸查閱　[NIST｜累積和管制圖](https://www.itl.nist.gov/div898/handbook/pmc/section3/pmc323.htm) · [區塊重抽樣](https://otexts.com/fpp3/bootstrap.html)

<a id="note-state_hazard"></a>

## 線上變點危險率（BOCPD hazard）

**定義與計算** · [回導讀](paths.md#path-regime_filter)

危險率指區段已存續到當下時，下一步重置的先驗機率。固定危險率對應幾何段長。

> 計算示例｜平均段長50根時，每步重置先驗為2%，連續兩步都不重置為96.04%。

**核對方式**　與觀測更新後的短段機率分開保存。

**判讀限制**　把先驗危險率當作已發生變點的證據會誤報。

延伸查閱　[Adams 與 MacKay｜線上變點偵測](https://arxiv.org/abs/0710.3742) · [市場狀態與對照設計](../../config/market_state_strategy_selection_plan_v0_1.json)

<a id="note-state_run"></a>

## 變點後段長分布（Run length posterior）

**定義與計算** · [回導讀](paths.md#path-regime_filter)

保留不同起點的後驗權重，將近期段長的機率相加衡量短段支持度。

> 計算示例｜段長0、1、2各占0.05、0.15、0.18，未滿3期合計38%。

**核對方式**　檢查截斷長尾時丟失的機率質量。

**判讀限制**　短段權重沒有提供新狀態的漲跌方向。

延伸查閱　[Adams 與 MacKay｜線上變點偵測](https://arxiv.org/abs/0710.3742) · [Rabiner｜隱馬可夫模型](https://doi.org/10.1109/5.18626)

<a id="note-cp_rank"></a>

## 分割共形預測（Split conformal）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

模型凍結後，以獨立校準集絕對殘差由小至大排序，取向上取整的(n＋1)(1−α)順位。

> 計算示例｜19筆校準值、目標90%，取第18小值，半徑若為4，中心100的區間為96至104。

**核對方式**　核對校準標籤均已到期且未用於調參。

**判讀限制**　樣本不具交換性時，標準有限樣本保證不可直接沿用。

延伸查閱　[Angelopoulos 與 Bates｜共形預測](https://arxiv.org/abs/2107.07511) · [預測原理與實務｜時間序列交叉驗證](https://otexts.com/fpp3/tscv.html)

<a id="note-cp_small"></a>

## 有限樣本覆蓋極限（Finite sample resolution）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

若所需順位超出校準筆數，標準加無窮大分數的做法會給出無界區間。

> 計算示例｜9筆資料要求95%，向上取整後為第10位，沒有第10個有限殘差。

**核對方式**　區分無界結果與程式遺漏值。

**判讀限制**　硬取最大殘差會改變宣稱的覆蓋保證。

延伸查閱　[Angelopoulos 與 Bates｜共形預測](https://arxiv.org/abs/2107.07511) · [預測區間與分布](https://otexts.com/fpp3/prediction-intervals.html)

<a id="note-cp_cqr"></a>

## 共形分位數迴歸（CQR）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

校準分數取下界減實值與實值減上界的較大者，再用其校準分位數調整兩端。

> 計算示例｜原區間90至110，實值113的分數為3，整批修正值若為2，新區間為88至112。

**核對方式**　分開單筆分數與全體校準順位。

**判讀限制**　分位數上下界交叉時先檢查模型輸出。

延伸查閱　[Romano 等｜共形分位數迴歸](https://arxiv.org/abs/1905.03222) · [機率預測與區間評分](https://otexts.com/fpptr/distaccuracy.html)

<a id="note-cp_scale"></a>

## 尺度化不符合度（Scaled nonconformity）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

以絕對誤差除以事前可見的正尺度，在新樣本用當期尺度還原區間。

> 計算示例｜校準分位數1.5，兩筆尺度為2與6，半寬各3與9。

**核對方式**　尺度下限只由訓練資料決定。

**判讀限制**　若尺度使用預測後的實現波動，會低估困難樣本。

延伸查閱　[Angelopoulos 與 Bates｜共形預測](https://arxiv.org/abs/2107.07511) · [scikit-learn 資料洩漏與前處理](https://scikit-learn.org/stable/common_pitfalls.html)

<a id="note-cp_group"></a>

## 分組共形覆蓋（Mondrian conformal）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

先固定可觀測的市場分組，校準時只用同組分數估計各自順位。

> 計算示例｜同為九成目標，平靜組99筆取第90位，急變組19筆取第18位。

**核對方式**　公布每組筆數及無法校準的組別。

**判讀限制**　按事後最大跌幅分組無法在預測時選擇區間。

延伸查閱　[Angelopoulos 與 Bates｜共形預測](https://arxiv.org/abs/2107.07511) · [市場狀態與對照設計](../../config/market_state_strategy_selection_plan_v0_1.json)

<a id="note-cp_aci"></a>

## 調適共形更新（ACI）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

用目前錯失率參數加上步長乘以目標錯失率與超界指標之差，逐期調整。

> 計算示例｜當前0.10，步長0.02，目標0.10，超界一次後變為0.082。

**核對方式**　保留邊界處理與標籤實際到達順序。

**判讀限制**　長期平均錯失控制不保證每個時點都達標。

延伸查閱　[Gibbs 與 Candès｜分布轉換下的調適共形推論](https://arxiv.org/abs/2106.00170) · [Google｜資料與預測監測](https://developers.google.com/machine-learning/crash-course/production-ml-systems/monitoring)

<a id="note-cp_set"></a>

## 分類預測集合（Prediction set）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

以1減各類機率作候選分數，保留不超過校準門檻的類別。

> 計算示例｜漲、平、跌機率0.55、0.35、0.10，門檻0.7時保留漲與平兩類。

**核對方式**　同時追蹤空集合比例和平均集合大小。

**判讀限制**　集合含兩類不表示兩類等機率。

延伸查閱　[Angelopoulos 與 Bates｜共形預測](https://arxiv.org/abs/2107.07511) · [scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html)

<a id="note-ood_max"></a>

## 最大類別機率的分布外偵測（MSP）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

以1減最大類別機率作異常分數，比較已知環境和未見環境的分數分布。

> 計算示例｜最大機率0.96時異常分數0.04，遇新商品仍可能過度自信。

**核對方式**　用未參與門檻選擇的商品測量漏報。

**判讀限制**　低異常分數不能證明輸入來自訓練分布。

延伸查閱　[Hendrycks 與 Gimpel｜分布外資料基準](https://arxiv.org/abs/1610.02136) · [機率校準與可靠度圖](https://scikit-learn.org/stable/modules/calibration.html)

<a id="note-ood_dist"></a>

## 特徵距離（Mahalanobis distance）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

用訓練均值中心化向量，以訓練共變異矩陣的逆計算平方距離。

> 計算示例｜兩個不相關標準化偏差為3和4，平方距離25，距離5。

**核對方式**　檢查矩陣條件數和正則化強度。

**判讀限制**　多峰分布的低密度中心也可能距離很小。

延伸查閱　[SciPy｜馬氏距離](https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.distance.mahalanobis.html) · [Hendrycks 與 Gimpel｜分布外資料基準](https://arxiv.org/abs/1610.02136) · [scikit-learn 資料洩漏與前處理](https://scikit-learn.org/stable/common_pitfalls.html)

<a id="note-ood_prior"></a>

## 分布外警報的基率（OOD prevalence）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

固定偵測率與誤報率，用部署環境的異常比例換算警報精確率。

> 計算示例｜1000筆中異常10筆，抓到8筆且正常誤報99筆，警報精確率約7.48%。

**核對方式**　按新幣與既有幣分列警報來源。

**判讀限制**　平衡測試集的精確率不能直接搬到罕見事件。

延伸查閱　[Hendrycks 與 Gimpel｜分布外資料基準](https://arxiv.org/abs/1610.02136) · [scikit-learn 分類與迴歸評估](https://scikit-learn.org/stable/modules/model_evaluation.html)

<a id="note-unc_noise"></a>

## 資料不確定性（Aleatoric uncertainty）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

對相同輸入下各模型預測的條件變異數取加權平均，估計模型內噪音。

> 計算示例｜兩個等權模型標準差分別2與4，平均條件變異數為10。

**核對方式**　先平方再平均，保留原單位的平方。

**判讀限制**　模型誤設也可能把系統偏差吸收到噪音項。

延伸查閱　[Kendall 與 Gal｜資料與模型不確定性](https://arxiv.org/abs/1703.04977) · [Lakshminarayanan 等｜深度集成預測不確定性](https://arxiv.org/abs/1612.01474)

<a id="note-unc_model"></a>

## 模型不確定性（Epistemic uncertainty）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

以各成員條件均值相對集成均值的加權平方差量化模型間分歧。

> 計算示例｜兩模型等權預測98和102，集成均值100，模型間變異數4。

**核對方式**　檢查訓練資料、架構與初始值的多樣性。

**判讀限制**　同一模型的副本無法涵蓋結構性錯誤。

延伸查閱　[Lakshminarayanan 等｜深度集成預測不確定性](https://arxiv.org/abs/1612.01474) · [Kendall 與 Gal｜資料與模型不確定性](https://arxiv.org/abs/1703.04977)

<a id="note-unc_total"></a>

## 混合預測總變異（Total variance）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

將平均條件變異數與條件均值的變異數相加，得到混合分布的總變異數。

> 計算示例｜模型內變異9，模型間變異7，合計16，總標準差4。

**核對方式**　以二階動差減均值平方獨立核算。

**判讀限制**　混合分布可能有多峰，單一標準差無法還原尾部。

延伸查閱　[Lakshminarayanan 等｜深度集成預測不確定性](https://arxiv.org/abs/1612.01474) · [多模型預測合併](https://otexts.com/fpp3/combinations.html)

<a id="note-unc_weight"></a>

## 重要性加權有效樣本（Weight ESS）

**定義與計算** · [回導讀](paths.md#path-uncertainty)

以權重總和平方除以平方權重總和，衡量重加權後的集中程度。

> 計算示例｜四個權重1、1、1、7，有效樣本約1.92筆。

**核對方式**　與最大權重占比及截尾版本比較。

**判讀限制**　新環境完全落在舊資料支撐範圍外時，加權不能補出樣本。

延伸查閱　[Kong 等｜重要性加權與有效樣本量](https://doi.org/10.1080/01621459.1994.10476469) · [Google｜資料與預測監測](https://developers.google.com/machine-learning/crash-course/production-ml-systems/monitoring)

<a id="note-unc_reentry"></a>

## 模型失效後的獨立複驗（Revalidation）

**待驗證假說** · [回導讀](paths.md#path-uncertainty)

分離發現失效、修訂校準和鎖定後複驗三段，按標籤可見日計數。

> 計算示例｜30筆複驗預測有6筆未到期，已到期24筆中21筆落入區間，暫時覆蓋87.5%。

**核對方式**　連同未到期清單及原基準的同窗結果保存。

**判讀限制**　用複驗段反覆選門檻會使該段失去獨立性。

延伸查閱　[預測原理與實務｜時間序列交叉驗證](https://otexts.com/fpp3/tscv.html) · [Arnott 等｜回測研究流程](https://people.duke.edu/~charvey/Research/Published_Papers/G138_A_backtesting_protocol.pdf#page=2)

<a id="note-lead_portability"></a>

## 美股對幣價的領先關係能跨時段延續嗎？

**待驗證假說** · [回導讀](paths.md#path-cross_asset)

只在前段挑選領先時差，凍結方向及長度後，分美股開盤、盤中與盤後檢查後段誤差。

> 計算示例｜前段最好的 30 分鐘差，在後段使平均絕對誤差從 20 升到 22 基點，較基準惡化 10%。

**核對方式**　比較零時差和時間打亂的對照，按交易日整組留出。

**判讀限制**　若後段又重選最好的市場或時差，就失去外推證據。

延伸查閱　[IMF｜加密資產與股票市場的相互影響](https://www.imf.org/en/publications/global-financial-stability-notes/issues/2022/01/10/cryptic-connections-511776) · [statsmodels｜Granger 預測檢定](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.grangercausalitytests.html) · [時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)

相關紀錄　[跨市場時差與可預測性](relations.md#relations-cross_lead)

<a id="note-wallet_rank"></a>

## 今天上榜的錢包以前就有預測價值嗎？

**待驗證假說** · [回導讀](paths.md#path-wallet_follow)

按每個歷史時點可見的損益和入榜規則重建名單，從下一段才開始評估，保留退榜者。

> 計算示例｜現有 20 個標籤中只有 7 個在當時符合條件，回填名單會多出 13 個事後贏家候選。

**核對方式**　封存名單公布時間，和同年齡同規模的未入榜地址配對。

**判讀限制**　缺乏舊榜單或當時成本資料時，無法驗證當年能否跟隨。

延伸查閱　[Nansen｜錢包標籤與篩選](https://docs.nansen.ai/api/smart-money) · [Nansen｜錢包損益資料定義](https://docs.nansen.ai/api/profiler/address-pnl-and-trade-performance) · [時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)

相關紀錄　[聰明錢名單與跟隨延遲](relations.md#relations-follow)

<a id="note-news_diffusion"></a>

## 半數媒體跟進時，價格已經反映多少？

**待驗證假說** · [回導讀](paths.md#path-news_timeline)

以獨立媒體首次提及的中位時間切分固定事件窗，分別報告前段與全窗的同向淨變化。

> 計算示例｜首發價 50，半數媒體跟進時 54，觀察結束 55，前段占全窗同向移動 80%。

**核對方式**　媒體名單事先固定，未提及者保留，報告截止時是否過半。

**判讀限制**　折返使全窗淨變化接近零時，改報分段價差，避免不穩定比值。

延伸查閱　[GDELT｜事件提及與記錄時間](https://data.gdeltproject.org/documentation/GDELT-Event_Codebook-V2.0.pdf) · [MacKinlay｜事件研究法](https://www.bu.edu/econ/files/2011/01/MacKinlay-1996-Event-Studies-in-Economics-and-Finance.pdf)

<a id="note-ai_mask"></a>

## 模型靠文字判讀，還是記住幣名和後來的行情？

**待驗證假說** · [回導讀](paths.md#path-ai_reliability)

建立成對提示，保留當時可見事實，僅遮蔽資產名稱及可識別日期，固定模型版本比較答對情況。

> 計算示例｜80 對中原文獨對 18、遮蔽獨對 10，正確率差 8÷80 即 10 個百分點。

**核對方式**　補測替代名稱及訓練截止後的新事件，檢查模板是否洩漏身分。

**判讀限制**　遮蔽也會拿掉合理的產業或季節資訊，分數下降不能單獨證明記憶。

延伸查閱　[語言模型與金融文本前視偏誤研究](https://arxiv.org/abs/2309.17322) · [金融語言模型評估與偏誤控制](https://arxiv.org/abs/2602.14233)

<a id="note-ai_correlated"></a>

## 模型全票同意時，共同犯錯的比率有多高？

**待驗證假說** · [回導讀](paths.md#path-ai_reliability)

把全部同意、部分同意和分歧分開，在相同事後標籤下統計各組錯誤率與覆蓋率，再依共用資料來源分層。

> 計算示例｜100 次中 40 次全票一致，仍錯 8 次。全票組錯誤率 20%，只覆蓋全部的 40%。

**核對方式**　移除共享摘要，改用獨立原件重試，對照單一模型及同樣覆蓋率的基準。

**判讀限制**　全票樣本若只集中在單一行情，條件錯誤率不能外推到其他行情。

延伸查閱　[語言模型共識與錯誤研究](https://arxiv.org/abs/2607.08065) · [Lakshminarayanan 等｜深度集成預測不確定性](https://arxiv.org/abs/1612.01474) · [scikit-learn｜投票與堆疊](https://scikit-learn.org/stable/modules/ensemble.html)

相關紀錄　[多模型挑選與隨機贏家](reviews.md#reviews-model_paired_controls) · [模型引用與共同錯誤](relations.md#relations-consensus)

<a id="note-ai_recal"></a>

## 如何比較校準前後在下一段的機率誤差？

**定義與計算** · [回導讀](paths.md#path-ai_reliability)

用已到期標籤擬合校準映射，鎖定後只比較下一段相同樣本的機率平方誤差，保留原始機率。

> 計算示例｜兩次結果為 1 和 0，原預測都為 0.8，平均平方誤差 0.34。若事前都校至 0.6，誤差變 0.26。

**核對方式**　依時間向前滾動，隔開標籤尚未成熟的區段並報各期樣本數。

**判讀限制**　重新用評估段挑選校準方法會高估改善，較低誤差也未計入交易成本。

延伸查閱　[scikit-learn｜機率校準與交叉驗證](https://scikit-learn.org/stable/modules/generated/sklearn.calibration.CalibratedClassifierCV.html) · [Brier 分數](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.brier_score_loss.html) · [時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)

相關紀錄　[時間序列模型未超過基準](reviews.md#reviews-historical_forecast_gate)

<a id="note-trend_vote"></a>

## 同時看九種長度，會比挑一種好嗎？

**待驗證假說** · [回導讀](paths.md#path-uptrend)

每種長度各自判斷有沒有創新高，再把結果平均成部位大小。這樣不用挑一個最好看的長度。論文作者報告結果不錯，但專案用同樣的想法測 2020 年 8 月至 2023 年 7 月，只有第一年獲利，所以不合格。

> 計算示例｜九種長度有六種在持有，部位是 66.67%。之後三種出場，部位降到 33.33%。

**核對方式**　論文作者的成績和專案的成績要分開寫。這個做法在這些資料上已經結束，不再換長度重測。

**判讀限制**　只引用論文的成績，沒有一起寫出專案測過不合格。

延伸查閱　[Catching Crypto Trends 論文](https://abarbon.com/papers/catching-crypto-trends) · [合併九種長度趨勢的專案檢查](../../docs/STRATEGY_FEEDBACK_V0_1.md#合併九種長度的趨勢)

相關紀錄　[九種長度合併後仍只在大漲時賺](reviews.md#reviews-rej_trend_nine) · [趨勢合併與專案結果](relations.md#relations-trend_tested)

<a id="note-shape_repeat_divergence"></a>

## 底背離連續出現好幾次，會比第一次可靠嗎？

**待驗證假說** · [回導讀](paths.md#path-ratio_plays)

Sam 會看價格創新低而 RSI 墊高，常搭配 MACD 翻多。他也承認不知道第幾次才有效，RSI 跌破前低就算失效。

> 計算示例｜第一次背離 30 次中 12 次上漲，是 40%。連續三次的只有 10 次，6 次上漲是 60%，但 95% 區間約 31% 到 83%，還不能說比較好。

**核對方式**　每次背離要等低點確認後才算。一段下跌裡的多次背離是同一件事，統計時不能當成獨立樣本。

**判讀限制**　只記最後成功的那一次，把前面失敗的背離改稱為還沒完成。

延伸查閱　[2140 Sam｜2026-12-12 直播，逐字稿整理](https://youtu.be/ZtRNczJrVxw) · [相對強弱指標](../entries/indicator/rsi.md) · [MACD](../entries/indicator/macd.md)
