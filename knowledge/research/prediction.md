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
