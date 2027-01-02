# 交易知識庫

<!-- 由 scripts/build_knowledge_base.py 產生，不要直接修改。 -->

想照用途、可信度或分析師找，請看[知識目錄](catalog.md)。查型態和指標的計算方式，請看四類規則。查幣圈案例、計算方法和研究限制，請從研究導讀開始。

## 按主題查

[研究導讀（676 筆條目）](research/paths.md) · [主題索引](research/paths.json)

[真實市場案例庫](research/cases.md) · [策略失敗資料庫](research/reviews.md) · [知識關聯資料庫](research/relations.md)

可從[基本條目](research/paths.md#basics)、[回測反例](research/paths.md#path-sample_audit)、[清算差額](research/paths.md#path-settlement_audit)或[模型投票](research/paths.md#path-ensemble_audit)開始。每筆列出核對方式與判讀限制。

## 從實例查

[102 種型態圖解與反例](atlas/README.md) · [47 套策略的適用行情與誤判](atlas/strategies.md) · [適用結果卡](cards/README.md) · [歷史驗證與可比條件](atlas/evidence.md)

圖解用合成行情檢查規則，歷史結果另列來源。要查週期衝突和訊號重複，先看[預測方法](research/prediction.md)。要查未平倉量、清算和跨市場關係，先看[市場結構](research/market.md)。

## 規則目錄

[K 線型態（66）](#candlestick) · [圖表型態（36）](#chart_pattern) · [基底策略（47）](#strategy) · [指標（127）](#indicator)

每條有說明、JSON 規則與測試。收錄不表示獲利，尚無條目通過專案的歷史驗證。「不合格」指原規則或近似做法未通過，方向與測試範圍以各條證據為準。

## 研究筆記

| 主題 | 條目數 | 從這裡開始 |
| --- | ---: | --- |
| [機器學習與量化預測](research/prediction.md) | 77 | 從一根已收盤的 K 線到一筆可驗證的預測，先分清輸入、答案和真正可得的收益。 |
| [交易執行與成交模擬](research/execution.md) | 77 | 逐步重建委託、成交、撤單與費用。以下為比較用假設，不會變更專案的模擬成交設定。 |
| [資金與風險管理](research/risk.md) | 138 | 區分看錯一次、幾筆同向持倉及整段資產曲線的損失。數字只供驗算，不設定風險參數。 |
| [市場結構與事件分析](research/market.md) | 190 | 同一段走勢可以有不同的解釋。把交易日界線、觀察時點、分母和資料來源寫清楚。 |
| [回測與統計驗證](research/validation.md) | 149 | 保留當時可取得的資訊，事先定義比較基準和試驗次數，讓結果能重算。 |
| [失敗案例與失效條件](research/failures.md) | 45 | 從症狀找到應查的資料。標明「專案紀錄」的數字來自既有研究，其餘為教學算例。未通過的結果維持原判。 |

[43 欄模型輸入對照](research/features.md) · [規則索引](index.json) · [研究索引](research/index.json) · [格式與使用說明](../docs/KNOWLEDGE_BASE_V0_1.md)

研究筆記只提供方法、算例與來源。既有條目以連結引用，筆記和模型欄位不計入可執行規則，也不連動模擬交易。

<a id="candlestick"></a>

## K 線型態（66）

| 名稱 | 類型 | 方向 | 指標 | TA-Lib | 教科書說的行情 | 歷史測試 | 備註 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [棄嬰](entries/candlestick/abandoned_baby.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLABANDONEDBABY` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [大敵當前（前進受阻）](entries/candlestick/advance_block.md) | 反轉 | 放空 | EMA、ATR | `CDLADVANCEBLOCK` | 上漲 | 未測 | 股票統計和教科書方向相反 |
| [捉腰帶線](entries/candlestick/belt_hold.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLBELTHOLD` | 上漲、下跌 | 未測 | 無 |
| [脫離型態](entries/candlestick/breakaway.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLBREAKAWAY` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [收盤光頭（收盤缺影線）](entries/candlestick/closing_marubozu.md) | 動能 | 做多、放空 | EMA、ATR | `CDLCLOSINGMARUBOZU` | 不限 | 未測 | 無 |
| [藏嬰吞沒](entries/candlestick/concealing_baby_swallow.md) | 反轉 | 做多 | EMA、ATR | `CDLCONCEALBABYSWALL` | 下跌 | 未測 | 要跳空，加密貨幣很少出現；股票統計和教科書方向相反 |
| [反擊線（遭遇線）](entries/candlestick/counterattack.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLCOUNTERATTACK` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [烏雲罩頂](entries/candlestick/dark_cloud_cover.md) | 反轉 | 放空 | EMA、ATR | `CDLDARKCLOUDCOVER` | 上漲 | 未測 | 要跳空，加密貨幣很少出現 |
| [十字線](entries/candlestick/doji.md) | 觀望 | 不分方向 | 無 | `CDLDOJI` | 不限 | 未測 | 無 |
| [十字星](entries/candlestick/doji_star.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLDOJISTAR` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現；股票統計和教科書方向相反 |
| [蜻蜓十字](entries/candlestick/dragonfly_doji.md) | 反轉 | 做多、不分方向 | EMA、ATR | `CDLDRAGONFLYDOJI` | 下跌 | 未測 | 無 |
| [吞噬](entries/candlestick/engulfing.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLENGULFING` | 上漲、下跌 | 未測 | 無 |
| [夜星十字](entries/candlestick/evening_doji_star.md) | 反轉 | 放空 | EMA、ATR | `CDLEVENINGDOJISTAR` | 上漲 | 未測 | 要跳空，加密貨幣很少出現 |
| [夜星（黃昏之星）](entries/candlestick/evening_star.md) | 反轉 | 放空 | EMA、ATR | `CDLEVENINGSTAR` | 上漲 | 未測 | 要跳空，加密貨幣很少出現 |
| [跳空三法](entries/candlestick/gap_three_methods.md) | 續勢 | 做多、放空 | EMA、ATR | `CDLXSIDEGAP3METHODS` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現；股票統計和教科書方向相反 |
| [墓碑十字](entries/candlestick/gravestone_doji.md) | 反轉 | 不分方向、放空 | EMA、ATR | `CDLGRAVESTONEDOJI` | 上漲 | 未測 | 無 |
| [刺透／烏雲（無跳空版）](entries/candlestick/half_recovery_no_gap.md) | 反轉 | 做多、放空 | ATR、EMA | 無 | 上漲、下跌 | 未測 | 無 |
| [錘子線](entries/candlestick/hammer.md) | 反轉 | 做多 | EMA、ATR | `CDLHAMMER` | 下跌 | 未測 | 無 |
| [吊人線](entries/candlestick/hanging_man.md) | 反轉 | 放空 | EMA、ATR | `CDLHANGINGMAN` | 上漲 | 未測 | 股票統計和教科書方向相反 |
| [孕線](entries/candlestick/harami.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLHARAMI` | 上漲、下跌 | 未測 | 無 |
| [十字孕線](entries/candlestick/harami_cross.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLHARAMICROSS` | 上漲、下跌 | 未測 | 股票統計和教科書方向相反 |
| [高浪線](entries/candlestick/high_wave.md) | 觀望 | 不分方向 | 無 | `CDLHIGHWAVE` | 不限 | 未測 | 無 |
| [陷阱線（Hikkake）](entries/candlestick/hikkake.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLHIKKAKE` | 上漲、下跌 | 未測 | 無 |
| [修正陷阱線](entries/candlestick/hikkake_modified.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLHIKKAKEMOD` | 上漲、下跌 | 未測 | 無 |
| [家鴿](entries/candlestick/homing_pigeon.md) | 反轉 | 做多 | EMA、ATR | `CDLHOMINGPIGEON` | 下跌 | 未測 | 要跳空，加密貨幣很少出現；股票統計和教科書方向相反 |
| [三胞胎烏鴉](entries/candlestick/identical_three_crows.md) | 反轉 | 放空 | EMA、ATR | `CDLIDENTICAL3CROWS` | 上漲 | 未測 | 無 |
| [頸內線](entries/candlestick/in_neck.md) | 續勢 | 放空 | EMA、ATR | `CDLINNECK` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [倒錘線](entries/candlestick/inverted_hammer.md) | 反轉 | 做多 | EMA、ATR | `CDLINVERTEDHAMMER` | 下跌 | 未測 | 要跳空，加密貨幣很少出現；股票統計和教科書方向相反 |
| [反衝](entries/candlestick/kicking.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLKICKING` | 不限 | 未測 | 要跳空，加密貨幣很少出現 |
| [反衝（以長者為準）](entries/candlestick/kicking_by_length.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLKICKINGBYLENGTH` | 不限 | 未測 | 要跳空，加密貨幣很少出現 |
| [梯底](entries/candlestick/ladder_bottom.md) | 反轉 | 做多 | EMA、ATR | `CDLLADDERBOTTOM` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [長腳十字](entries/candlestick/long_legged_doji.md) | 觀望 | 不分方向 | 無 | `CDLLONGLEGGEDDOJI` | 不限 | 未測 | 無 |
| [長 K 線](entries/candlestick/long_line.md) | 動能 | 做多、放空 | EMA、ATR | `CDLLONGLINE` | 不限 | 未測 | 無 |
| [光頭光腳](entries/candlestick/marubozu.md) | 動能 | 做多、放空 | EMA、ATR | `CDLMARUBOZU` | 不限 | 未測 | 無 |
| [鋪墊](entries/candlestick/mat_hold.md) | 續勢 | 做多 | EMA、ATR | `CDLMATHOLD` | 上漲 | 未測 | 要跳空，加密貨幣很少出現 |
| [相同低價](entries/candlestick/matching_low.md) | 反轉 | 做多 | EMA、ATR | `CDLMATCHINGLOW` | 下跌 | 未測 | 股票統計和教科書方向相反 |
| [晨星十字](entries/candlestick/morning_doji_star.md) | 反轉 | 做多 | EMA、ATR | `CDLMORNINGDOJISTAR` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [晨星（早晨之星）](entries/candlestick/morning_star.md) | 反轉 | 做多 | EMA、ATR | `CDLMORNINGSTAR` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [頸上線](entries/candlestick/on_neck.md) | 續勢 | 放空 | EMA、ATR | `CDLONNECK` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [刺透線](entries/candlestick/piercing.md) | 反轉 | 做多 | EMA、ATR | `CDLPIERCING` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [人力車夫](entries/candlestick/rickshaw_man.md) | 觀望 | 不分方向 | 無 | `CDLRICKSHAWMAN` | 不限 | 未測 | 無 |
| [上升／下降三法](entries/candlestick/rising_falling_three_methods.md) | 續勢 | 做多、放空 | EMA、ATR | `CDLRISEFALL3METHODS` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [分離線](entries/candlestick/separating_lines.md) | 續勢 | 做多、放空 | EMA、ATR | `CDLSEPARATINGLINES` | 上漲、下跌 | 未測 | 無 |
| [流星線](entries/candlestick/shooting_star.md) | 反轉 | 放空 | EMA、ATR | `CDLSHOOTINGSTAR` | 上漲 | 未測 | 要跳空，加密貨幣很少出現 |
| [短 K 線](entries/candlestick/short_line.md) | 觀望 | 不分方向 | 無 | `CDLSHORTLINE` | 不限 | 未測 | 無 |
| [並列白線](entries/candlestick/side_by_side_white_lines.md) | 續勢 | 做多、放空 | EMA、ATR | `CDLGAPSIDESIDEWHITE` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [紡錘線](entries/candlestick/spinning_top.md) | 觀望 | 不分方向 | 無 | `CDLSPINNINGTOP` | 不限 | 未測 | 無 |
| [停頓（深思）](entries/candlestick/stalled_pattern.md) | 反轉 | 放空 | EMA、ATR | `CDLSTALLEDPATTERN` | 上漲 | 未測 | 股票統計和教科書方向相反 |
| [晨星／夜星（無跳空版）](entries/candlestick/star_no_gap.md) | 反轉 | 做多、放空 | ATR、EMA | 無 | 上漲、下跌 | 未測 | 無 |
| [三明治](entries/candlestick/stick_sandwich.md) | 反轉 | 做多 | EMA、ATR | `CDLSTICKSANDWICH` | 下跌 | 未測 | 要跳空，加密貨幣很少出現；股票統計和教科書方向相反 |
| [探底線（Takuri）](entries/candlestick/takuri.md) | 反轉 | 做多、不分方向 | EMA、ATR | `CDLTAKURI` | 下跌 | 未測 | 無 |
| [跳空並列陰陽線](entries/candlestick/tasuki_gap.md) | 續勢 | 做多、放空 | EMA、ATR | `CDLTASUKIGAP` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [三隻烏鴉](entries/candlestick/three_black_crows.md) | 反轉 | 放空 | EMA、ATR | `CDL3BLACKCROWS` | 上漲 | 未測 | 要跳空，加密貨幣很少出現 |
| [三內部（內困三日）](entries/candlestick/three_inside.md) | 反轉 | 做多、放空 | EMA、ATR | `CDL3INSIDE` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [三內部（無跳空版）](entries/candlestick/three_inside_no_gap.md) | 反轉 | 做多、放空 | ATR、EMA | 無 | 上漲、下跌 | 未測 | 無 |
| [三線打擊](entries/candlestick/three_line_strike.md) | 續勢 | 做多、放空 | EMA、ATR | `CDL3LINESTRIKE` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現；股票統計和教科書方向相反 |
| [三法（無跳空版）](entries/candlestick/three_methods_no_gap.md) | 續勢 | 做多、放空 | ATR、EMA | 無 | 上漲、下跌 | 未測 | 無 |
| [三外部（外困三日）](entries/candlestick/three_outside.md) | 反轉 | 做多、放空 | EMA、ATR | `CDL3OUTSIDE` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [三外部（無跳空版）](entries/candlestick/three_outside_no_gap.md) | 反轉 | 做多、放空 | ATR、EMA | 無 | 上漲、下跌 | 未測 | 無 |
| [南方三星](entries/candlestick/three_stars_in_the_south.md) | 反轉 | 做多 | EMA、ATR | `CDL3STARSINSOUTH` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [紅三兵（白三兵）](entries/candlestick/three_white_soldiers.md) | 反轉 | 做多 | EMA、ATR | `CDL3WHITESOLDIERS` | 下跌 | 未測 | 無 |
| [插入線](entries/candlestick/thrusting.md) | 續勢 | 放空 | EMA、ATR | `CDLTHRUSTING` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [三星](entries/candlestick/tristar.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLTRISTAR` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [雙鴉](entries/candlestick/two_crows.md) | 反轉 | 放空 | EMA、ATR | `CDL2CROWS` | 上漲 | 未測 | 要跳空，加密貨幣很少出現 |
| [獨特三河床](entries/candlestick/unique_three_river.md) | 反轉 | 做多 | EMA、ATR | `CDLUNIQUE3RIVER` | 下跌 | 未測 | 要跳空，加密貨幣很少出現；股票統計和教科書方向相反 |
| [向上跳空雙鴉](entries/candlestick/upside_gap_two_crows.md) | 反轉 | 放空 | EMA、ATR | `CDLUPSIDEGAP2CROWS` | 上漲 | 未測 | 要跳空，加密貨幣很少出現；股票統計和教科書方向相反 |

<a id="chart_pattern"></a>

## 圖表型態（36）

| 名稱 | 類型 | 方向 | 指標 | TA-Lib | 教科書說的行情 | 歷史測試 | 備註 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [上升三角](entries/chart_pattern/ascending_triangle.md) | 續勢、突破 | 做多 | ATR | 無 | 上漲 | 未測 | 無 |
| [突破缺口](entries/chart_pattern/breakaway_gap.md) | 突破 | 做多、放空 | ATR、成交量 | 無 | 盤整 | 未測 | 要跳空，加密貨幣很少出現 |
| [擴散（喇叭口）](entries/chart_pattern/broadening.md) | 反轉、突破 | 做多、放空 | ATR | 無 | 波動大 | 未測 | 無 |
| [碰撞反轉底](entries/chart_pattern/bump_and_run_bottom.md) | 反轉 | 做多 | ATR | 無 | 下跌、波動大 | 未測 | 無 |
| [碰撞反轉頂](entries/chart_pattern/bump_and_run_top.md) | 反轉 | 放空 | ATR | 無 | 上漲、波動大 | 未測 | 無 |
| [下降通道突破](entries/chart_pattern/channel_down.md) | 反轉 | 做多 | ATR | 無 | 下跌 | 未測 | 無 |
| [上升通道跌破](entries/chart_pattern/channel_up.md) | 反轉 | 放空 | ATR | 無 | 上漲 | 未測 | 無 |
| [杯柄](entries/chart_pattern/cup_with_handle.md) | 續勢 | 做多 | ATR | 無 | 上漲 | 未測 | 無 |
| [下降三角](entries/chart_pattern/descending_triangle.md) | 續勢、突破 | 放空 | ATR | 無 | 下跌 | 未測 | 無 |
| [鑽石](entries/chart_pattern/diamond.md) | 反轉、突破 | 做多、放空 | ATR | 無 | 波動大 | 未測 | 無 |
| [雙底（W 底）](entries/chart_pattern/double_bottom.md) | 反轉 | 做多 | ATR | 無 | 下跌 | 未測 | 無 |
| [雙頂（M 頭）](entries/chart_pattern/double_top.md) | 反轉 | 放空 | ATR | 無 | 上漲 | 未測 | 無 |
| [公允價值缺口（FVG）](entries/chart_pattern/fair_value_gap.md) | 續勢、動能 | 做多、放空 | ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [下降楔形](entries/chart_pattern/falling_wedge.md) | 反轉 | 做多 | ATR | 無 | 下跌 | 未測 | 無 |
| [旗形](entries/chart_pattern/flag.md) | 續勢 | 做多、放空 | ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [諧波型態](entries/chart_pattern/harmonic.md) | 反轉 | 做多、放空 | ATR | 無 | 盤整、上漲、下跌 | 未測 | 無 |
| [頭肩底](entries/chart_pattern/head_shoulders_bottom.md) | 反轉 | 做多 | ATR | 無 | 下跌 | 未測 | 無 |
| [頭肩頂](entries/chart_pattern/head_shoulders_top.md) | 反轉 | 放空 | ATR | 無 | 上漲 | 未測 | 無 |
| [高而緊的旗形](entries/chart_pattern/high_tight_flag.md) | 續勢 | 做多 | ATR | 無 | 上漲、波動大 | 未測 | 無 |
| [倒杯柄](entries/chart_pattern/inverted_cup_with_handle.md) | 續勢 | 放空 | ATR | 無 | 下跌 | 未測 | 無 |
| [島狀反轉](entries/chart_pattern/island_reversal.md) | 反轉 | 做多、放空 | ATR | 無 | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [流動性掃單](entries/chart_pattern/liquidity_sweep.md) | 反轉 | 做多、放空 | ATR | 無 | 盤整 | 未測 | 無 |
| [等距下跌](entries/chart_pattern/measured_move_down.md) | 續勢 | 放空 | ATR | 無 | 下跌 | 未測 | 無 |
| [等距上漲](entries/chart_pattern/measured_move_up.md) | 續勢 | 做多 | ATR | 無 | 上漲 | 未測 | 無 |
| [訂單塊](entries/chart_pattern/order_block.md) | 續勢、動能 | 做多、放空 | ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [三角旗](entries/chart_pattern/pennant.md) | 續勢 | 做多、放空 | ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [矩形（箱型）](entries/chart_pattern/rectangle.md) | 續勢、突破 | 做多、放空 | ATR | 無 | 盤整 | 未測 | 無 |
| [上升楔形](entries/chart_pattern/rising_wedge.md) | 反轉 | 放空 | ATR | 無 | 上漲 | 未測 | 無 |
| [圓弧底](entries/chart_pattern/rounding_bottom.md) | 反轉 | 做多 | ATR | 無 | 下跌 | 未測 | 無 |
| [圓弧頂](entries/chart_pattern/rounding_top.md) | 反轉 | 放空 | ATR | 無 | 上漲 | 未測 | 無 |
| [對稱三角](entries/chart_pattern/symmetrical_triangle.md) | 續勢、突破 | 做多、放空 | ATR | 無 | 上漲、下跌、波動小 | 未測 | 無 |
| [三個降低的山頂](entries/chart_pattern/three_falling_peaks.md) | 反轉 | 放空 | ATR | 無 | 上漲 | 未測 | 無 |
| [三個墊高的谷底](entries/chart_pattern/three_rising_valleys.md) | 反轉、續勢 | 做多 | ATR | 無 | 下跌、上漲 | 未測 | 無 |
| [趨勢線突破](entries/chart_pattern/trendline_break.md) | 反轉 | 做多、放空 | ATR | 無 | 下跌、上漲 | 不合格 | 無 |
| [三重底](entries/chart_pattern/triple_bottom.md) | 反轉 | 做多 | ATR | 無 | 下跌 | 未測 | 無 |
| [三重頂](entries/chart_pattern/triple_top.md) | 反轉 | 放空 | ATR | 無 | 上漲 | 未測 | 無 |

<a id="strategy"></a>

## 基底策略（47）

| 名稱 | 類型 | 方向 | 指標 | TA-Lib | 教科書說的行情 | 歷史測試 | 備註 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [跳高收紅／跳低收黑](entries/strategy/bar_up_down.md) | 動能 | 做多、放空 | ATR | 無 | 不限 | 未測 | 要跳空，加密貨幣很少出現 |
| [布林帶回歸](entries/strategy/bollinger_reversion.md) | 回歸 | 做多、放空 | 布林帶、ATR | 無 | 盤整、波動小 | 未測 | 無 |
| [布林帶收縮突破](entries/strategy/bollinger_squeeze.md) | 突破、波動 | 做多、放空 | 布林帶、帶寬、ATR | 無 | 波動小、盤整 | 不合格 | 無 |
| [CCI 回檔](entries/strategy/cci_correction.md) | 趨勢、回歸 | 做多、放空 | CCI、ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [通道突破（唐奇安）](entries/strategy/channel_breakout.md) | 突破、趨勢 | 做多、放空 | 唐奇安通道、ATR | 無 | 上漲、下跌、波動大 | 不合格 | 無 |
| [連續收漲／收跌](entries/strategy/consecutive_closes.md) | 動能 | 做多、放空 | ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [日樞軸反彈](entries/strategy/daily_pivot_bounce.md) | 回歸 | 做多、放空 | 日樞軸點、ATR | 無 | 盤整 | 未測 | 無 |
| [5-8-13 均線短線](entries/strategy/ema_5_8_13.md) | 趨勢、動能 | 做多、放空 | EMA | 無 | 上漲、下跌 | 未測 | 無 |
| [均線趨勢跟隨](entries/strategy/ema_trend_cross.md) | 趨勢 | 做多、放空 | EMA、ATR | 無 | 上漲、下跌 | 不合格 | 無 |
| [假突破反向](entries/strategy/failed_breakout.md) | 回歸 | 做多、放空 | 波段高低點、ATR | 無 | 盤整 | 不合格 | 無 |
| [資金費率過熱反轉](entries/strategy/funding_overheat.md) | 回歸 | 做多、放空 | 資金費率、EMA、ATR | 無 | 上漲、下跌、波動大 | 未測 | 另需資金費率 |
| [跳空順勢](entries/strategy/gap_and_go.md) | 突破 | 做多、放空 | ATR、成交量 | 無 | 波動大 | 未測 | 要跳空，加密貨幣很少出現 |
| [黃金交叉／死亡交叉](entries/strategy/golden_cross.md) | 趨勢 | 做多、放空 | SMA、ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [貪婪策略](entries/strategy/greedy_gap.md) | 動能 | 做多、放空 | ATR | 無 | 波動大 | 未測 | 要跳空，加密貨幣很少出現 |
| [顧比均線](entries/strategy/guppy_ribbon.md) | 趨勢 | 做多、放空 | EMA、ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [一目均衡表回檔](entries/strategy/ichimoku_pullback.md) | 趨勢 | 做多、放空 | 一目均衡表、ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [內包 K 突破](entries/strategy/inside_bar.md) | 突破 | 做多、放空 | ATR | 無 | 波動小、上漲、下跌 | 未測 | 無 |
| [肯特納通道突破](entries/strategy/keltner_breakout.md) | 突破、趨勢 | 做多、放空 | EMA、ATR | 無 | 上漲、下跌、波動大 | 未測 | 無 |
| [最後隨機法](entries/strategy/last_stochastic.md) | 趨勢、突破 | 做多、放空 | 隨機指標、ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [大量平倉後反彈](entries/strategy/leverage_flush_rebound.md) | 反轉、回歸 | 做多、放空 | 未平倉量、資金費率、ATR | 無 | 下跌、波動大 | 未測 | 另需資金費率、未平倉量 |
| [MACD 穿越訊號線](entries/strategy/macd_signal_cross.md) | 動能、趨勢 | 做多、放空 | MACD、ATR | 無 | 上漲、下跌 | 不合格 | 無 |
| [MACD 零線加波段突破](entries/strategy/macd_zero_swing.md) | 動能、突破 | 做多、放空 | MACD、波段高低點 | 無 | 上漲、下跌、盤整 | 未測 | 無 |
| [動量](entries/strategy/momentum.md) | 動能 | 做多、放空 | 動量、EMA、ATR | 無 | 上漲、下跌 | 不合格 | 無 |
| [移動動能](entries/strategy/moving_momentum.md) | 趨勢、回歸 | 做多、放空 | SMA、隨機指標、MACD、ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [NR7 窄幅突破](entries/strategy/nr7_breakout.md) | 突破、波動 | 做多、放空 | ATR | 無 | 波動小 | 未測 | 無 |
| [未平倉量暴增順勢](entries/strategy/open_interest_surge.md) | 趨勢、動能 | 做多、放空 | 未平倉量、EMA、ATR | 無 | 上漲、下跌 | 未測 | 另需未平倉量 |
| [外包 K](entries/strategy/outside_bar.md) | 動能 | 做多、放空 | ATR | 無 | 波動大 | 未測 | 無 |
| [暴漲後等跌破才做空](entries/strategy/overheat_breakdown.md) | 反轉 | 做多、放空 | SMA、乖離率、ATR | 無 | 波動大 | 未測 | 無 |
| [拋物線 SAR 翻轉](entries/strategy/parabolic_sar.md) | 趨勢 | 做多、放空 | 拋物線 SAR | 無 | 上漲、下跌 | 未測 | 無 |
| [%B 加資金流](entries/strategy/percent_b_money_flow.md) | 趨勢、動能 | 做多、放空 | 布林帶 %B、MFI、拋物線 SAR | 無 | 波動小、上漲、下跌 | 未測 | 無 |
| [波段轉折延伸](entries/strategy/pivot_extension.md) | 回歸 | 做多、放空 | 波段高低點、ATR | 無 | 盤整 | 未測 | 無 |
| [價格穿越均線](entries/strategy/price_ma_cross.md) | 趨勢 | 做多、放空 | SMA | 無 | 上漲、下跌 | 未測 | 無 |
| [區間邊緣反彈](entries/strategy/range_bounce.md) | 回歸 | 做多、放空 | 區間高低點、ATR | 無 | 盤整 | 不合格 | 無 |
| [RSI(2) 回檔](entries/strategy/rsi2_pullback.md) | 回歸 | 做多、放空 | RSI、SMA、ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [RSI 超賣回升](entries/strategy/rsi_reversal.md) | 回歸 | 做多、放空 | RSI、ATR | 無 | 盤整 | 不合格 | 無 |
| [斜率趨勢](entries/strategy/slope_trend.md) | 趨勢 | 做多、放空 | 線性迴歸斜率、ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [慢速隨機交叉](entries/strategy/stochastic_cross.md) | 回歸 | 做多、放空 | 隨機指標、ATR | 無 | 盤整 | 未測 | 無 |
| [隨機爆發](entries/strategy/stochastic_pop.md) | 突破、動能 | 做多、放空 | 隨機指標、ADX、成交量 | 無 | 波動小、上漲、下跌 | 未測 | 無 |
| [超級趨勢](entries/strategy/supertrend.md) | 趨勢 | 做多、放空 | 超級趨勢、ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [爆量主動買盤，信號停了就倒數出場](entries/strategy/taker_volume_burst.md) | 動能、成交量 | 做多、放空 | 成交量、主動買賣量差、ATR | 無 | 上漲、下跌、波動大 | 未測 | 另需主動買賣量差 |
| [技術評級（精簡版）](entries/strategy/technical_rating.md) | 趨勢 | 做多、放空 | SMA、EMA、RSI、隨機指標、CCI、威廉指標、動量、MACD、ATR | 無 | 上漲、下跌 | 未測 | 無 |
| [趨勢回檔](entries/strategy/trend_pullback.md) | 趨勢 | 做多、放空 | EMA、ATR | 無 | 上漲、下跌 | 不合格 | 無 |
| [趨勢線反轉加 RSI](entries/strategy/trendline_reversal.md) | 趨勢、回歸 | 做多、放空 | 趨勢線、RSI | 無 | 下跌、上漲 | 不合格 | 無 |
| [波動擴張收盤](entries/strategy/volatility_breakout.md) | 突破、波動 | 做多、放空 | ATR | 無 | 波動大 | 未測 | 無 |
| [波動擴大](entries/strategy/volatility_expansion.md) | 波動、趨勢 | 做多、放空 | ATR、EMA | 無 | 波動大 | 未測 | 無 |
| [放量上漲](entries/strategy/volume_thrust.md) | 動能、成交量 | 做多、放空 | 成交量、ATR、EMA | 無 | 上漲、下跌、波動大 | 不合格 | 無 |
| [急跌回歸（Z 分數）](entries/strategy/zscore_reversion.md) | 回歸 | 做多、放空 | SMA、標準差、ATR | 無 | 盤整 | 不合格 | 無 |

<a id="indicator"></a>

## 指標（127）

| 名稱 | 類型 | 方向 | 指標 | TA-Lib | 教科書說的行情 | 歷史測試 | 備註 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [加速帶](entries/indicator/acceleration_bands.md) | 波動 | 做多、放空 | 加速帶 | `ACCBANDS` | 上漲、下跌 | 未測 | 無 |
| [加速震盪](entries/indicator/accelerator_oscillator.md) | 動能 | 做多、放空 | 加速震盪 | `AC` | 上漲、下跌 | 未測 | 無 |
| [累積派發線](entries/indicator/accumulation_distribution.md) | 成交量 | 做多、放空 | 累積派發線 | `AD` | 不限 | 未測 | 無 |
| [平均趨向指標](entries/indicator/adx.md) | 趨勢 | 不分方向 | 平均趨向指標 | `ADX` | 不限 | 未測 | 無 |
| [平均趨向評級](entries/indicator/adxr.md) | 趨勢 | 不分方向 | 平均趨向評級 | `ADXR` | 不限 | 未測 | 無 |
| [威廉鱷魚](entries/indicator/alligator.md) | 趨勢 | 做多、放空 | 威廉鱷魚 | `ALLIGATOR` | 上漲、下跌 | 未測 | 無 |
| [阿諾勒古平均](entries/indicator/alma.md) | 趨勢 | 做多、放空 | 阿諾勒古平均 | `ALMA` | 上漲、下跌 | 未測 | 無 |
| [絕對價格震盪](entries/indicator/apo.md) | 動能 | 做多、放空 | 絕對價格震盪 | `APO` | 上漲、下跌 | 未測 | 無 |
| [阿隆指標](entries/indicator/aroon.md) | 趨勢 | 做多、放空 | 阿隆指標 | `AROON` | 上漲、下跌 | 未測 | 無 |
| [阿隆震盪](entries/indicator/aroon_oscillator.md) | 趨勢 | 做多、放空 | 阿隆震盪 | `AROONOSC` | 上漲、下跌 | 未測 | 無 |
| [平均真實波幅](entries/indicator/atr.md) | 波動 | 不分方向 | 平均真實波幅 | `ATR` | 不限 | 未測 | 無 |
| [平均高低範圍](entries/indicator/average_daily_range.md) | 波動 | 不分方向 | 平均高低範圍 | `ADR` | 不限 | 未測 | 無 |
| [動量震盪指標（AO）](entries/indicator/awesome_oscillator.md) | 動能 | 做多、放空 | 動量震盪指標（AO） | `AO` | 上漲、下跌 | 未測 | 無 |
| [均勢指標](entries/indicator/balance_of_power.md) | 動能 | 做多、放空 | 均勢指標 | `BOP` | 不限 | 未測 | 無 |
| [布林帶寬](entries/indicator/bandwidth.md) | 波動 | 不分方向 | 布林帶寬 | `BBW` | 波動小 | 未測 | 無 |
| [布林帶](entries/indicator/bollinger_bands.md) | 波動 | 做多、放空 | 布林帶 | `BBANDS` | 不限 | 未測 | 無 |
| [順勢指標](entries/indicator/cci.md) | 動能 | 做多、放空 | 順勢指標 | `CCI` | 上漲、下跌 | 未測 | 無 |
| [重心震盪](entries/indicator/center_of_gravity.md) | 週期 | 做多、放空 | 重心震盪 | `CG` | 盤整 | 未測 | 無 |
| [中央樞軸區](entries/indicator/central_pivot_range.md) | 價格 | 做多、放空 | 中央樞軸區 | `CPR` | 不限 | 未測 | 無 |
| [蔡金資金流](entries/indicator/chaikin_money_flow.md) | 成交量 | 做多、放空 | 蔡金資金流 | `CMF` | 不限 | 未測 | 無 |
| [蔡金擺動](entries/indicator/chaikin_oscillator.md) | 成交量 | 做多、放空 | 蔡金擺動 | `ADOSC` | 不限 | 未測 | 無 |
| [蔡金波動率](entries/indicator/chaikin_volatility.md) | 波動 | 不分方向 | 蔡金波動率 | `CVI` | 不限 | 未測 | 無 |
| [錢德克羅停損](entries/indicator/chande_kroll_stop.md) | 趨勢、波動 | 做多、放空 | 錢德克羅停損 | `CKSP` | 上漲、下跌 | 未測 | 無 |
| [吊燈停損](entries/indicator/chandelier_exit.md) | 趨勢、波動 | 做多、放空 | 吊燈停損 | `CE` | 上漲、下跌 | 未測 | 無 |
| [波動指數（CHOP）](entries/indicator/choppiness.md) | 波動 | 不分方向 | 波動指數（CHOP） | `CHOP` | 不限 | 未測 | 無 |
| [錢德動量](entries/indicator/cmo.md) | 動能 | 做多、放空 | 錢德動量 | `CMO` | 盤整 | 未測 | 無 |
| [康納 RSI](entries/indicator/connors_rsi.md) | 動能 | 做多、放空 | 康納 RSI | `CRSI` | 盤整 | 未測 | 無 |
| [估波曲線](entries/indicator/coppock.md) | 動能 | 做多、放空 | 估波曲線 | `COPPOCK` | 上漲、下跌 | 未測 | 無 |
| [相關趨勢指標](entries/indicator/correlation_trend.md) | 趨勢、統計 | 做多、放空 | 相關趨勢指標 | `CTI` | 上漲、下跌 | 未測 | 無 |
| [週期正弦波](entries/indicator/cycle_sine.md) | 週期 | 做多、放空 | 週期正弦波 | `HT_SINE` | 盤整 | 未測 | 無 |
| [日樞軸點](entries/indicator/daily_pivots.md) | 價格 | 做多、放空 | 日樞軸點 | 無 | 不限 | 未測 | 無 |
| [雙指數移動平均](entries/indicator/dema.md) | 趨勢 | 做多、放空 | 雙指數移動平均 | `DEMA` | 上漲、下跌 | 未測 | 無 |
| [動向指標（+DI／−DI）](entries/indicator/directional_movement.md) | 趨勢 | 做多、放空 | 動向指標（+DI／−DI） | `PLUS_DI` | 上漲、下跌 | 未測 | 無 |
| [主導週期長度](entries/indicator/dominant_cycle.md) | 週期 | 不分方向 | 主導週期長度 | `HT_DCPERIOD` | 不限 | 未測 | 無 |
| [唐奇安通道](entries/indicator/donchian_channels.md) | 趨勢、突破 | 做多、放空 | 唐奇安通道 | `DONCHIAN` | 上漲、下跌 | 未測 | 無 |
| [去趨勢震盪](entries/indicator/dpo.md) | 週期 | 做多、放空 | 去趨勢震盪 | `DPO` | 盤整 | 未測 | 無 |
| [簡易波動](entries/indicator/ease_of_movement.md) | 成交量 | 做多、放空 | 簡易波動 | `EMV` | 不限 | 未測 | 無 |
| [效率比](entries/indicator/efficiency_ratio.md) | 統計 | 不分方向 | 效率比 | `ER` | 不限 | 未測 | 無 |
| [牛熊力量](entries/indicator/elder_ray.md) | 動能 | 做多、放空 | 牛熊力量 | `ERI` | 上漲、下跌 | 未測 | 無 |
| [指數移動平均](entries/indicator/ema.md) | 趨勢 | 做多、放空 | 指數移動平均 | `EMA` | 上漲、下跌 | 未測 | 無 |
| [費波納契回撤](entries/indicator/fibonacci_retracement.md) | 價格 | 做多、放空 | 費波納契回撤 | 無 | 上漲、下跌 | 未測 | 無 |
| [費雪變換](entries/indicator/fisher_transform.md) | 動能 | 做多、放空 | 費雪變換 | `FISHER` | 盤整 | 未測 | 無 |
| [強力指標](entries/indicator/force_index.md) | 成交量 | 做多、放空 | 強力指標 | `EFI` | 不限 | 未測 | 無 |
| [預測震盪](entries/indicator/forecast_oscillator.md) | 統計 | 做多、放空 | 預測震盪 | `FOSC` | 不限 | 未測 | 無 |
| [威廉分形](entries/indicator/fractals.md) | 價格 | 做多、放空 | 威廉分形 | `FRACTAL` | 不限 | 未測 | 無 |
| [分形自適應平均](entries/indicator/frama.md) | 趨勢 | 做多、放空 | 分形自適應平均 | `FRAMA` | 上漲、下跌 | 未測 | 無 |
| [鱷魚震盪](entries/indicator/gator.md) | 趨勢 | 不分方向 | 鱷魚震盪 | `GATOR` | 上漲、下跌 | 未測 | 無 |
| [平均 K 線](entries/indicator/heikin_ashi.md) | 價格、趨勢 | 做多、放空 | 平均 K 線 | `HA` | 上漲、下跌 | 未測 | 無 |
| [船體移動平均](entries/indicator/hma.md) | 趨勢 | 做多、放空 | 船體移動平均 | `HMA` | 上漲、下跌 | 未測 | 無 |
| [希爾伯特趨勢線](entries/indicator/ht_trendline.md) | 趨勢、週期 | 做多、放空 | 希爾伯特趨勢線 | `HT_TRENDLINE` | 上漲、下跌 | 未測 | 無 |
| [一目均衡表](entries/indicator/ichimoku.md) | 趨勢 | 做多、放空 | 一目均衡表 | `ICHIMOKU` | 上漲、下跌 | 未測 | 無 |
| [K 內位置（IBS）](entries/indicator/internal_bar_strength.md) | 動能 | 做多、放空 | K 內位置（IBS） | `IBS` | 盤整 | 未測 | 無 |
| [日內動量指數](entries/indicator/intraday_momentum.md) | 動能 | 做多、放空 | 日內動量指數 | `IMI` | 盤整 | 未測 | 無 |
| [考夫曼自適應平均](entries/indicator/kama.md) | 趨勢 | 做多、放空 | 考夫曼自適應平均 | `KAMA` | 上漲、下跌 | 未測 | 無 |
| [KDJ](entries/indicator/kdj.md) | 動能 | 做多、放空 | KDJ | `KDJ` | 盤整 | 未測 | 無 |
| [肯特納通道](entries/indicator/keltner_channels.md) | 波動、趨勢 | 做多、放空 | 肯特納通道 | `KC` | 上漲、下跌 | 未測 | 無 |
| [克林格震盪](entries/indicator/klinger.md) | 成交量 | 做多、放空 | 克林格震盪 | `KVO` | 不限 | 未測 | 無 |
| [確知指標（KST）](entries/indicator/kst.md) | 動能 | 做多、放空 | 確知指標（KST） | `KST` | 上漲、下跌 | 未測 | 無 |
| [峰態](entries/indicator/kurtosis.md) | 統計 | 不分方向 | 峰態 | `KURTOSIS` | 不限 | 未測 | 無 |
| [線性迴歸線](entries/indicator/linear_regression.md) | 趨勢、統計 | 做多、放空 | 線性迴歸線 | `LINEARREG` | 上漲、下跌 | 未測 | 無 |
| [線性迴歸斜率](entries/indicator/linear_slope.md) | 趨勢、統計 | 做多、放空 | 線性迴歸斜率 | `LINEARREG_SLOPE` | 上漲、下跌 | 未測 | 無 |
| [均線包絡線](entries/indicator/ma_envelope.md) | 波動 | 做多、放空 | 均線包絡線 | `MAENV` | 盤整 | 未測 | 無 |
| [MACD](entries/indicator/macd.md) | 動能、趨勢 | 做多、放空 | MACD | `MACD` | 上漲、下跌 | 未測 | 無 |
| [波動標準化 MACD](entries/indicator/macd_v.md) | 動能、趨勢 | 做多、放空 | 波動標準化 MACD | `MACDV` | 上漲、下跌 | 未測 | 無 |
| [MESA 自適應平均](entries/indicator/mama.md) | 趨勢、週期 | 做多、放空 | MESA 自適應平均 | `MAMA` | 上漲、下跌 | 未測 | 無 |
| [市場促進指數](entries/indicator/market_facilitation.md) | 成交量 | 不分方向 | 市場促進指數 | `MARKETFI` | 不限 | 未測 | 無 |
| [梅斯線](entries/indicator/mass_index.md) | 波動 | 不分方向 | 梅斯線 | `MASSI` | 波動大 | 未測 | 無 |
| [麥金利動態線](entries/indicator/mcginley.md) | 趨勢 | 做多、放空 | 麥金利動態線 | `MCGD` | 上漲、下跌 | 未測 | 無 |
| [中位數線](entries/indicator/median.md) | 統計 | 做多、放空 | 中位數線 | `MEDIAN` | 上漲、下跌 | 未測 | 無 |
| [中間價](entries/indicator/median_price.md) | 價格 | 做多、放空 | 中間價 | `MEDPRICE` | 不限 | 未測 | 無 |
| [資金流量指標](entries/indicator/mfi.md) | 成交量、動能 | 做多、放空 | 資金流量指標 | `MFI` | 盤整 | 未測 | 無 |
| [區間中點](entries/indicator/midprice.md) | 趨勢 | 做多、放空 | 區間中點 | `MIDPRICE` | 不限 | 未測 | 無 |
| [動量](entries/indicator/momentum.md) | 動能 | 做多、放空 | 動量 | `MOM` | 上漲、下跌 | 未測 | 無 |
| [標準化波幅](entries/indicator/natr.md) | 波動 | 不分方向 | 標準化波幅 | `NATR` | 不限 | 未測 | 無 |
| [負成交量指數](entries/indicator/negative_volume_index.md) | 成交量 | 做多、放空 | 負成交量指數 | `NVI` | 不限 | 未測 | 無 |
| [能量潮](entries/indicator/obv.md) | 成交量 | 做多、放空 | 能量潮 | `OBV` | 不限 | 未測 | 無 |
| [拋物線 SAR](entries/indicator/parabolic_sar.md) | 趨勢 | 做多、放空 | 拋物線 SAR | `SAR` | 上漲、下跌 | 未測 | 無 |
| [布林帶 %B](entries/indicator/percent_b.md) | 波動 | 做多、放空 | 布林帶 %B | `PERCENTB` | 盤整 | 未測 | 無 |
| [百分位排名](entries/indicator/percent_rank.md) | 統計 | 做多、放空 | 百分位排名 | `PERCENTRANK` | 盤整 | 未測 | 無 |
| [正成交量指數](entries/indicator/positive_volume_index.md) | 成交量 | 做多、放空 | 正成交量指數 | `PVI` | 不限 | 未測 | 無 |
| [百分比價格震盪](entries/indicator/ppo.md) | 動能 | 做多、放空 | 百分比價格震盪 | `PPO` | 上漲、下跌 | 未測 | 無 |
| [價量趨勢](entries/indicator/price_volume_trend.md) | 成交量 | 做多、放空 | 價量趨勢 | `PVT` | 不限 | 未測 | 無 |
| [心理線](entries/indicator/psychological_line.md) | 動能 | 做多、放空 | 心理線 | `PSY` | 盤整 | 未測 | 無 |
| [百分比成交量震盪](entries/indicator/pvo.md) | 成交量 | 不分方向 | 百分比成交量震盪 | `PVO` | 不限 | 未測 | 無 |
| [Q 棒](entries/indicator/qstick.md) | 動能 | 做多、放空 | Q 棒 | `QSTICK` | 上漲、下跌 | 未測 | 無 |
| [相對波動率指數](entries/indicator/relative_volatility.md) | 波動、動能 | 做多、放空 | 相對波動率指數 | `RVI` | 不限 | 未測 | 無 |
| [相對成交量](entries/indicator/relative_volume.md) | 成交量 | 不分方向 | 相對成交量 | `RVOL` | 不限 | 未測 | 無 |
| [威爾德平均](entries/indicator/rma.md) | 趨勢 | 做多、放空 | 威爾德平均 | `RMA` | 上漲、下跌 | 未測 | 無 |
| [變動率](entries/indicator/roc.md) | 動能 | 做多、放空 | 變動率 | `ROC` | 上漲、下跌 | 未測 | 無 |
| [羅傑斯波動率](entries/indicator/rogers_satchell.md) | 波動、統計 | 不分方向 | 羅傑斯波動率 | `ROGERSSATCHELL` | 不限 | 未測 | 無 |
| [滾動夏普值](entries/indicator/rolling_sharpe.md) | 統計 | 做多、放空 | 滾動夏普值 | `SHARPE` | 不限 | 未測 | 無 |
| [滾動索提諾值](entries/indicator/rolling_sortino.md) | 統計 | 做多、放空 | 滾動索提諾值 | `SORTINO` | 不限 | 未測 | 無 |
| [相對強弱指標](entries/indicator/rsi.md) | 動能 | 做多、放空 | 相對強弱指標 | `RSI` | 盤整 | 未測 | 無 |
| [沙夫趨勢週期](entries/indicator/schaff_trend_cycle.md) | 動能、週期 | 做多、放空 | 沙夫趨勢週期 | `STC` | 上漲、下跌 | 未測 | 無 |
| [偏態](entries/indicator/skewness.md) | 統計 | 不分方向 | 偏態 | `SKEW` | 不限 | 未測 | 無 |
| [簡單移動平均](entries/indicator/sma.md) | 趨勢 | 做多、放空 | 簡單移動平均 | `SMA` | 上漲、下跌 | 未測 | 無 |
| [隨機動量指數](entries/indicator/smi.md) | 動能 | 做多、放空 | 隨機動量指數 | `SMI` | 盤整 | 未測 | 無 |
| [標準差](entries/indicator/standard_deviation.md) | 波動、統計 | 不分方向 | 標準差 | `STDDEV` | 不限 | 未測 | 無 |
| [隨機 RSI](entries/indicator/stoch_rsi.md) | 動能 | 做多、放空 | 隨機 RSI | `STOCHRSI` | 盤整 | 未測 | 無 |
| [慢速隨機指標](entries/indicator/stochastic.md) | 動能 | 做多、放空 | 慢速隨機指標 | `STOCH` | 盤整 | 未測 | 無 |
| [快速隨機指標](entries/indicator/stochastic_fast.md) | 動能 | 做多、放空 | 快速隨機指標 | `STOCHF` | 盤整 | 未測 | 無 |
| [超級平滑濾波](entries/indicator/super_smoother.md) | 趨勢 | 做多、放空 | 超級平滑濾波 | `SSF` | 上漲、下跌 | 未測 | 無 |
| [超級趨勢](entries/indicator/supertrend.md) | 趨勢、波動 | 做多、放空 | 超級趨勢 | `SUPERTREND` | 上漲、下跌 | 未測 | 無 |
| [T3 平均](entries/indicator/t3.md) | 趨勢 | 做多、放空 | T3 平均 | `T3` | 上漲、下跌 | 未測 | 無 |
| [三重指數移動平均](entries/indicator/tema.md) | 趨勢 | 做多、放空 | 三重指數移動平均 | `TEMA` | 上漲、下跌 | 未測 | 無 |
| [時間序列預測](entries/indicator/time_series_forecast.md) | 趨勢、統計 | 做多、放空 | 時間序列預測 | `TSF` | 上漲、下跌 | 未測 | 無 |
| [趨勢／週期模式](entries/indicator/trend_mode.md) | 週期、趨勢 | 不分方向 | 趨勢／週期模式 | `HT_TRENDMODE` | 不限 | 未測 | 無 |
| [三角移動平均](entries/indicator/trima.md) | 趨勢 | 做多、放空 | 三角移動平均 | `TRIMA` | 上漲、下跌 | 未測 | 無 |
| [三重平滑變動率](entries/indicator/trix.md) | 動能、趨勢 | 做多、放空 | 三重平滑變動率 | `TRIX` | 上漲、下跌 | 未測 | 無 |
| [真實強弱指數](entries/indicator/tsi.md) | 動能 | 做多、放空 | 真實強弱指數 | `TSI` | 上漲、下跌 | 未測 | 無 |
| [擠壓動能](entries/indicator/ttm_squeeze.md) | 波動、動能 | 做多、放空 | 擠壓動能 | `SQZMOM` | 波動小 | 未測 | 無 |
| [典型價](entries/indicator/typical_price.md) | 價格 | 做多、放空 | 典型價 | `TYPPRICE` | 不限 | 未測 | 無 |
| [潰瘍指數](entries/indicator/ulcer_index.md) | 波動 | 不分方向 | 潰瘍指數 | `ULCER` | 不限 | 未測 | 無 |
| [終極震盪](entries/indicator/ultimate_oscillator.md) | 動能 | 做多、放空 | 終極震盪 | `ULTOSC` | 盤整 | 未測 | 無 |
| [垂直水平過濾](entries/indicator/vertical_horizontal.md) | 統計 | 不分方向 | 垂直水平過濾 | `VHF` | 不限 | 未測 | 無 |
| [變動指數動態平均](entries/indicator/vidya.md) | 趨勢 | 做多、放空 | 變動指數動態平均 | `VIDYA` | 上漲、下跌 | 未測 | 無 |
| [成交量分佈](entries/indicator/volume_profile.md) | 成交量、價格 | 做多、放空 | 成交量分佈 | 無 | 不限 | 未測 | 無 |
| [渦流指標](entries/indicator/vortex.md) | 趨勢 | 做多、放空 | 渦流指標 | `VORTEX` | 上漲、下跌 | 未測 | 無 |
| [成交量加權平均價](entries/indicator/vwap.md) | 成交量、價格 | 做多、放空 | 成交量加權平均價 | `VWAP` | 不限 | 未測 | 無 |
| [成交量加權平均](entries/indicator/vwma.md) | 趨勢 | 做多、放空 | 成交量加權平均 | `VWMA` | 上漲、下跌 | 未測 | 無 |
| [波浪趨勢](entries/indicator/wavetrend.md) | 動能 | 做多、放空 | 波浪趨勢 | `WAVETREND` | 盤整 | 未測 | 無 |
| [加權收盤價](entries/indicator/weighted_close.md) | 價格 | 做多、放空 | 加權收盤價 | `WCLPRICE` | 不限 | 未測 | 無 |
| [威廉累積派發](entries/indicator/williams_ad.md) | 成交量 | 做多、放空 | 威廉累積派發 | `WAD` | 不限 | 未測 | 無 |
| [威廉指標](entries/indicator/williams_r.md) | 動能 | 做多、放空 | 威廉指標 | `WILLR` | 盤整 | 未測 | 無 |
| [加權移動平均](entries/indicator/wma.md) | 趨勢 | 做多、放空 | 加權移動平均 | `WMA` | 上漲、下跌 | 未測 | 無 |
| [之字線](entries/indicator/zigzag.md) | 價格 | 做多、放空 | 之字線 | `ZIGZAG` | 不限 | 未測 | 無 |
| [零落後 EMA](entries/indicator/zlema.md) | 趨勢 | 做多、放空 | 零落後 EMA | `ZLEMA` | 上漲、下跌 | 未測 | 無 |
