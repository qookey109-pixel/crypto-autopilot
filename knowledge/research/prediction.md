# 機器學習與量化預測

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [研究索引](index.json)

從一根已收盤的 K 線到一筆可驗證的預測，先分清輸入、答案和真正可得的收益。

[查 43 欄的輸入、週期與縮放](features.md)

## 同名指標能直接當成同一個模型輸入嗎？

逐欄記錄原始價格、週期、輸出位置、縮放方式及資料可得時間。保留還沒累積足夠資料的空值。教材把多欄輸出分開，最後按欄名排序。

> 現有 EMA 條目看收盤與 20 期線的關係。教材先算 EMA30，再減去當根高低均價並除以收盤。若三者依序為 102、101、100，模型輸入為 0.01。

**核對方式**　用同一段資料比較首個有效位置與每欄數值。若把布林帶的 5 期換成 20 期，須另標版本，不能沿用原模型。

延伸查閱　[指數移動平均](../entries/indicator/ema.md) · [布林帶](../entries/indicator/bollinger_bands.md) · [限價模型公開教材](https://github.com/richmanbtc/mlbot_tutorial/blob/227af4bb3b29e756752f83fa9184904224f7cd15/work/tutorial.ipynb) · [TA-Lib 函式表](https://ta-lib.org/functions/)

## 掛單沒成交，訓練資料要留嗎？

以只等下一根的掛單為例，買向答案為退出價 ÷ 進場價 − 1 − 2f，賣向為 1 − 回補價 ÷ 進場價 − 2f。f 是每邊費率。確認未成交記 0，缺下一根資料或成交後仍未退出則保留未決。

> 10 次機會中 4 次成交，每次成交平均淨賺 12 個基點，另 6 次確定未成交。平均每次機會為 4.8 個基點。1 個基點等於 0.01%。

**核對方式**　同時報告每次掛單和每次成交的平均值、未決數及等待時間。已成交但尚未結束的部位仍有風險。

延伸查閱　[成交模擬的兩種假設](https://note.com/btcml/n/n9f730e59848c) · [限價模型公開教材](https://github.com/richmanbtc/mlbot_tutorial/blob/227af4bb3b29e756752f83fa9184904224f7cd15/work/tutorial.ipynb)

## LightGBM 的兩個分數要怎麼讀？

公開範例把同一列特徵配上買、賣兩組淨報酬，各訓練一個迴歸器。用平方誤差說明時，後續的樹會根據先前預測的殘差修正估計。兩邊的數值單位都是報酬。

> 若買向為 +0.0006、賣向為 −0.0004，換算是 +6 與 −4 個基點。兩者都為正也可能發生，不能把它們加成 100%。

**核對方式**　每筆預測綁定模型、特徵順序、成本與掛單版本。分方向比較實際結果及從不篩選的對照組，避免把分數當成勝率。

延伸查閱　[限價模型公開教材](https://github.com/richmanbtc/mlbot_tutorial/blob/227af4bb3b29e756752f83fa9184904224f7cd15/work/tutorial.ipynb) · [LightGBM 迴歸器](https://lightgbm.readthedocs.io/en/stable/pythonapi/lightgbm.LGBMRegressor.html)

## 模型是否只學會辨認某段行情？

暫時拿掉報酬答案，改用特徵預測資料在時間軸上的序號。若序號容易被還原，逐段檢查價格水準、波動、費率及流動性。

> 同樣的絕對價差 10，在收盤 100 和 1,000 時分別占 10% 與 1%。比較縮放前後，哪些欄位仍容易透露所屬時期。

**核對方式**　這項檢查只能找出分布差異。是否降低未來預測誤差，需要在相同時間窗做前推比較，不能用日期辨識分數宣稱策略有效。

延伸查閱　[時間辨識實驗](https://github.com/richmanbtc/mlbot_tutorial/blob/227af4bb3b29e756752f83fa9184904224f7cd15/work/non_stationarity_score.ipynb) · [標準化波幅](../entries/indicator/natr.md)

## 15 分鐘、1 小時、4 小時和日線要在哪一刻對齊？

先固定交易所的切日與分桶規則。用每根資料可被讀到的時間做向後配對。日線描述大方向，4 小時標區間，1 小時辨識結構，15 分鐘記錄觸發。四層角色是研究假設，要個別驗證。

> 假設整點對齊 UTC，台北 10:15 決策且資料無延遲。最後可用的 15 分鐘、1 小時、4 小時和日線分別結束於 10:15、10:00、08:00 和 08:00。12:00 才結束的 4 小時棒不能用。

**核對方式**　把決策延後或提前一秒，核對各層的結束與接收時間。重播只留當時資料，若較早訊號跟著未收盤的大週期變動，就有偷看未來的問題。

延伸查閱　[跨週期資料的確認時點](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

## 說有七成機率上漲，怎麼知道七成可信？

先定義事件為接下來四根收盤報酬大於零。按預測機率固定分組，逐組列樣本數、平均機率及事件比例。校準用的區段要在最終評估期之前，兩者不能共用答案。

> 某組 100 次平均預報 70%，只有 54 次上漲。這組高估 16 個百分點。另一組只有 3 次時，即使全對，也不宜據此宣稱穩定。

**核對方式**　在不同月份重畫可靠度圖。另按趨勢與盤整分組，保留空組和每組分母。重疊標籤用時間區塊估計不確定性。

延伸查閱　[機率校準與可靠度圖](https://scikit-learn.org/stable/modules/calibration.html) · [時間序列切分](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)

## 兩個方向都猜對的模型，機率品質如何比較？

二元 Brier 分數是每次預測機率與 0 或 1 結果之差的平方平均，越低越好。與只用較早訓練期上漲比例的固定預報比較。這個分數同時受辨識力與校準影響。

> 結果為 1、0。甲報 0.8、0.3，分數為 (0.04＋0.09) ÷ 2＝0.065。乙報 0.6、0.4，分數為 0.16。用 0.5 判方向兩者都答對。

**核對方式**　用同一批時點、同一事件和同一到期日計分。另查可靠度與扣成本的結果，不用機率分數代替損益。

延伸查閱　[Brier 分數](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.brier_score_loss.html) · [機率校準與可靠度圖](https://scikit-learn.org/stable/modules/calibration.html)

## 四個指標同時轉強，應算幾份證據？

畫出輸入、轉換與判定條件。先合併數學等價的訊號，再將共用價格來源的訊號分組。最後分別移除成交量、結構或趨勢條件，比較相同區間的新增資訊。

> 同參數的 MACD 上穿訊號線和柱狀圖由非正轉正是同一件事。相同視窗且最高大於最低時，未平滑的快 %K＝Williams %R＋100。快 %K 為 85 時，%R 就是 −15。

**核對方式**　檢查平滑、等號、時點及零分母。RSI 和 KD 可能相關，但沒有上述恆等式。多加一層若只減少出手次數，須和同樣稀疏的基準比較。

延伸查閱　[MACD](../entries/indicator/macd.md) · [快速隨機指標](../entries/indicator/stochastic_fast.md) · [威廉指標](../entries/indicator/williams_r.md) · [技術評級（精簡版）](../entries/strategy/technical_rating.md)

## 大週期偏多、小週期轉弱，怎麼保留兩種解讀？

先區分背景、觸發與失效。大週期方向不會取消小週期跌破關鍵位的事實。事先寫好續勢、反轉與暫不分類的分界，衝突期間單列觀察。

> 4 小時仍在上升，1 小時支撐為 100。15 分鐘跌至 98 後收 101，屬跌破後收回的候選。若 1 小時已收 97，原先的守穩假設便失效。

**核對方式**　鎖定支撐位的形成時間。比較只看大週期、加觸發、再加失效條件三組，記錄被過濾的好壞案例，不能只挑最後保留的贏家。

延伸查閱　[跨週期資料的確認時點](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/) · [流動性掃單](../entries/chart_pattern/liquidity_sweep.md) · [趨勢回檔](../entries/strategy/trend_pullback.md) · [假突破反向](../entries/strategy/failed_breakout.md)

<a id="note-rank_ic"></a>

## 模型給出的選幣順位和後續表現有多一致？

**定義與計算** · [回導讀](paths.md#path-rotation)

同一時點把預測分數和未來同期間報酬各自排名，算兩列名次的 Spearman 相關。平手用平均名次。每期各算一次，再看跨期分布。

> 甲乙丙的預測名次為 1、2、3，實現名次為 1、3、2。名次差平方和為 2，無平手公式 1−6×2 ÷ (3×8)＝0.5。

**核對方式**　另報每期有效幣數、相關正值占比和最差區段。若所有預測都一樣，相關未定義，不能填零。

**判讀限制**　把數百個同日幣種當作數百個獨立交易日，或用同一幣跨時間的百分位代替橫截面名次。

延伸查閱　[Spearman 等級相關](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.spearmanr.html) · [選幣與隨機對照設計](../../config/coin_rotation_plan_v0_1.json) · [百分位排名](../entries/indicator/percent_rank.md)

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
