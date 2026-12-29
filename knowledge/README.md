# 型態與策略知識庫 V0.1

<!-- 由 scripts/build_knowledge_base.py 產生，不要直接修改。 -->

給 crypto 的分析師查用的型態、基底策略和指標。每條有三份：

1. **說明**（`.md`）：怎麼認、什麼時候失效，策略另外寫進場、出場、停損和適合的行情。
2. **規則檔**（同名的 `.json`）：固定格式，程式可以直接讀。
3. **程式碼**（`src/crypto_autopilot/knowledge/`）：算出訊號、停損和停利，附測試。

**收錄不代表會賺錢。** 沒有任何一條通過這個專案的歷史驗證。「測過，不合格」是本專案測過同一規則或很接近的規則；其餘都還沒測。
現有的分析師和模擬交易都沒有用到這裡的內容。

怎麼使用、格式和限制見 [docs/KNOWLEDGE_BASE_V0_1.md](../docs/KNOWLEDGE_BASE_V0_1.md)。
給程式讀的總目錄是 [index.json](index.json)。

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
| [十字線](entries/candlestick/doji.md) | 猶豫 | 不分方向 | 無 | `CDLDOJI` | 不限 | 未測 | 無 |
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
| [高浪線](entries/candlestick/high_wave.md) | 猶豫 | 不分方向 | 無 | `CDLHIGHWAVE` | 不限 | 未測 | 無 |
| [陷阱線（Hikkake）](entries/candlestick/hikkake.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLHIKKAKE` | 上漲、下跌 | 未測 | 無 |
| [修正陷阱線](entries/candlestick/hikkake_modified.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLHIKKAKEMOD` | 上漲、下跌 | 未測 | 無 |
| [家鴿](entries/candlestick/homing_pigeon.md) | 反轉 | 做多 | EMA、ATR | `CDLHOMINGPIGEON` | 下跌 | 未測 | 要跳空，加密貨幣很少出現；股票統計和教科書方向相反 |
| [三胞胎烏鴉](entries/candlestick/identical_three_crows.md) | 反轉 | 放空 | EMA、ATR | `CDLIDENTICAL3CROWS` | 上漲 | 未測 | 無 |
| [頸內線](entries/candlestick/in_neck.md) | 續勢 | 放空 | EMA、ATR | `CDLINNECK` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [倒錘線](entries/candlestick/inverted_hammer.md) | 反轉 | 做多 | EMA、ATR | `CDLINVERTEDHAMMER` | 下跌 | 未測 | 要跳空，加密貨幣很少出現；股票統計和教科書方向相反 |
| [反衝](entries/candlestick/kicking.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLKICKING` | 不限 | 未測 | 要跳空，加密貨幣很少出現 |
| [反衝（以長者為準）](entries/candlestick/kicking_by_length.md) | 反轉 | 做多、放空 | EMA、ATR | `CDLKICKINGBYLENGTH` | 不限 | 未測 | 要跳空，加密貨幣很少出現 |
| [梯底](entries/candlestick/ladder_bottom.md) | 反轉 | 做多 | EMA、ATR | `CDLLADDERBOTTOM` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [長腳十字](entries/candlestick/long_legged_doji.md) | 猶豫 | 不分方向 | 無 | `CDLLONGLEGGEDDOJI` | 不限 | 未測 | 無 |
| [長 K 線](entries/candlestick/long_line.md) | 動能 | 做多、放空 | EMA、ATR | `CDLLONGLINE` | 不限 | 未測 | 無 |
| [光頭光腳](entries/candlestick/marubozu.md) | 動能 | 做多、放空 | EMA、ATR | `CDLMARUBOZU` | 不限 | 未測 | 無 |
| [鋪墊](entries/candlestick/mat_hold.md) | 續勢 | 做多 | EMA、ATR | `CDLMATHOLD` | 上漲 | 未測 | 要跳空，加密貨幣很少出現 |
| [相同低價](entries/candlestick/matching_low.md) | 反轉 | 做多 | EMA、ATR | `CDLMATCHINGLOW` | 下跌 | 未測 | 股票統計和教科書方向相反 |
| [晨星十字](entries/candlestick/morning_doji_star.md) | 反轉 | 做多 | EMA、ATR | `CDLMORNINGDOJISTAR` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [晨星（早晨之星）](entries/candlestick/morning_star.md) | 反轉 | 做多 | EMA、ATR | `CDLMORNINGSTAR` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [頸上線](entries/candlestick/on_neck.md) | 續勢 | 放空 | EMA、ATR | `CDLONNECK` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [刺透線](entries/candlestick/piercing.md) | 反轉 | 做多 | EMA、ATR | `CDLPIERCING` | 下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [人力車夫](entries/candlestick/rickshaw_man.md) | 猶豫 | 不分方向 | 無 | `CDLRICKSHAWMAN` | 不限 | 未測 | 無 |
| [上升／下降三法](entries/candlestick/rising_falling_three_methods.md) | 續勢 | 做多、放空 | EMA、ATR | `CDLRISEFALL3METHODS` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [分離線](entries/candlestick/separating_lines.md) | 續勢 | 做多、放空 | EMA、ATR | `CDLSEPARATINGLINES` | 上漲、下跌 | 未測 | 無 |
| [流星線](entries/candlestick/shooting_star.md) | 反轉 | 放空 | EMA、ATR | `CDLSHOOTINGSTAR` | 上漲 | 未測 | 要跳空，加密貨幣很少出現 |
| [短 K 線](entries/candlestick/short_line.md) | 猶豫 | 不分方向 | 無 | `CDLSHORTLINE` | 不限 | 未測 | 無 |
| [並列白線](entries/candlestick/side_by_side_white_lines.md) | 續勢 | 做多、放空 | EMA、ATR | `CDLGAPSIDESIDEWHITE` | 上漲、下跌 | 未測 | 要跳空，加密貨幣很少出現 |
| [紡錘線](entries/candlestick/spinning_top.md) | 猶豫 | 不分方向 | 無 | `CDLSPINNINGTOP` | 不限 | 未測 | 無 |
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
