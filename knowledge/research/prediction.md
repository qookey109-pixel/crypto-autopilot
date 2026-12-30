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
