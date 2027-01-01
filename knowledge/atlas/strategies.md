# 47 套策略的適用行情與誤判

[回知識庫](../README.md) · [查歷史樣本和失敗原因](evidence.md) · [比較索引](strategies.json)

先辨認大方向，再比較波動高低。緩漲可以同時是上漲和低波動，波動很大也可能只在區間內來回。下方行情來自各條的教材標籤，未經績效認證。點選策略名稱查看公式、進出場和證據範圍。

- **有方向的回檔**　查長線排列還在不在，將順勢拉回和跌破趨勢分開。參考 [EMA 回檔](../entries/strategy/trend_pullback.md)。
- **區間邊界**　先看收盤留在外面還是回到裡面。參考 [區間回歸](../entries/strategy/range_bounce.md) 和 [假突破](../entries/strategy/failed_breakout.md)。
- **收斂後擴張**　把先前的安靜和後來的方向分開計時。參考 [帶寬壓縮](../entries/strategy/bollinger_squeeze.md)。
- **跳空或極端波動**　先查[深度與缺報](../research/execution.md)及[風險情境](../research/risk.md)。資料不足時保留未知。

| 原規則 | 教材行情 | 最易誤判的地方 | 對照規則 | 原證據 |
| --- | --- | --- | --- | --- |
| [跳高收紅／跳低收黑](../entries/strategy/bar_up_down.md) | 不限 | 開在前收之上卻仍在前一根高低範圍內，也能觸發。若開盤等於前收，這個差異便消失。 | [貪婪策略](../entries/strategy/greedy_gap.md) | 未測 |
| [布林帶回歸](../entries/strategy/bollinger_reversion.md) | 盤整、波動小 | 先在帶外收盤再回到帶內才是回歸。沿外軌連走時，不要把每次碰軌算成反轉。 | [布林帶收縮突破](../entries/strategy/bollinger_squeeze.md) | 未測 |
| [布林帶收縮突破](../entries/strategy/bollinger_squeeze.md) | 波動小、盤整 | 查帶寬在自身歷史的位置，再查五根內是否突破。窄幅本身沒有方向，收回帶內要另看。 | [布林帶回歸](../entries/strategy/bollinger_reversion.md) | 未通過 |
| [CCI 回檔](../entries/strategy/cci_correction.md) | 上漲、下跌 | 分開長 CCI 定向與短 CCI 回零。只看短週期低檔會把長期轉弱誤讀成回檔。 | [RSI(2) 回檔](../entries/strategy/rsi2_pullback.md) | 未測 |
| [通道突破（唐奇安）](../entries/strategy/channel_breakout.md) | 上漲、下跌、波動大 | 比較本根收盤和先前通道邊界。若把當根最高也放進上界，收盤永遠無法高過它。 | [假突破反向](../entries/strategy/failed_breakout.md) | 未通過 |
| [連續收漲／收跌](../entries/strategy/consecutive_closes.md) | 上漲、下跌 | 連續三次收盤上移可以每次只漲一檔。檢查累計幅度能否覆蓋成本，也別把三根紅 K 當成三次上移。 | [動量](../entries/strategy/momentum.md) | 未測 |
| [日樞軸反彈](../entries/strategy/daily_pivot_bounce.md) | 盤整 | 用前一個完整 UTC 日算固定樞軸。台北午夜重切會改變關鍵價，日內高低仍會變動。 | [波段轉折延伸](../entries/strategy/pivot_extension.md) | 未測 |
| [5-8-13 均線短線](../entries/strategy/ema_5_8_13.md) | 上漲、下跌 | 快線交叉時還要檢查兩線相對 EMA13 的位置。三條相互纏繞時統計來回翻向次數。 | [均線趨勢跟隨](../entries/strategy/ema_trend_cross.md) | 未測 |
| [均線趨勢跟隨](../entries/strategy/ema_trend_cross.md) | 上漲、下跌 | 快慢均線相交有別於價格先穿線。短暫急漲可能先推高快線，交叉完成時價格已經回頭。 | [價格穿越均線](../entries/strategy/price_ma_cross.md) | 未通過 |
| [假突破反向](../entries/strategy/failed_breakout.md) | 盤整 | 先確認有效波段和一次收盤突破，再等五根內收回。只有影線刺過的案例要另分組。 | [通道突破（唐奇安）](../entries/strategy/channel_breakout.md) | 未通過 |
| [資金費率過熱反轉](../entries/strategy/funding_overheat.md) | 上漲、下跌、波動大 | 費率偏高只說明多方付錢，不是賣出訊號。先看是否落在自身 90 天的極端，再等收盤跌破均線。 | [趨勢回檔](../entries/strategy/trend_pullback.md) | 未測 |
| [跳空順勢](../entries/strategy/gap_and_go.md) | 波動大 | 跳空當根之外還要下一根收過極值。先查是否缺棒，漏報一根也能製造假缺口。 | [貪婪策略](../entries/strategy/greedy_gap.md) | 未測 |
| [黃金交叉／死亡交叉](../entries/strategy/golden_cross.md) | 上漲、下跌 | 先取得完整 200 根暖機，並寫明每根長度。200 小時與 200 日看的是不同持有週期。 | [均線趨勢跟隨](../entries/strategy/ema_trend_cross.md) | 未測 |
| [貪婪策略](../entries/strategy/greedy_gap.md) | 波動大 | 當根開過前高並收漲即可出現，不必等下一根。下一根回補缺口是檢驗延續性的反例。 | [跳空順勢](../entries/strategy/gap_and_go.md) | 未測 |
| [顧比均線](../entries/strategy/guppy_ribbon.md) | 上漲、下跌 | 短均線群與長均線群要整組分離。群內只靠最短一條先行時，其餘均線仍可能重疊。 | [5-8-13 均線短線](../entries/strategy/ema_5_8_13.md) | 未測 |
| [一目均衡表回檔](../entries/strategy/ichimoku_pullback.md) | 上漲、下跌 | 依當時可見的雲層，再檢查跌破基準線及收回轉換線的次序。畫圖位移不能移入未來值。 | [趨勢回檔](../entries/strategy/trend_pullback.md) | 未測 |
| [內包 K 突破](../entries/strategy/inside_bar.md) | 波動小、上漲、下跌 | 子棒須在母棒內，但未必是七根最窄。分開記錄突破子棒後仍卡在母棒內的案例。 | [NR7 窄幅突破](../entries/strategy/nr7_breakout.md) | 未測 |
| [肯特納通道突破](../entries/strategy/keltner_breakout.md) | 上漲、下跌、波動大 | 邊界隨均線和 ATR 移動。前高不變時，波動放大也可能推遠通道，讓兩者判讀相反。 | [通道突破（唐奇安）](../entries/strategy/channel_breakout.md) | 未測 |
| [最後隨機法](../entries/strategy/last_stochastic.md) | 上漲、下跌 | 先檢查長週期位置，再比前五根最高收盤。盤中創高卻未創收盤高不算同一條件。 | [慢速隨機交叉](../entries/strategy/stochastic_cross.md) | 未測 |
| [大量平倉後反彈](../entries/strategy/leverage_flush_rebound.md) | 下跌、波動大 | 急跌時未平倉量也要驟減才算清槓桿。跌很多但未平倉量反而增加，是新空單進場。 | [急跌回歸（Z 分數）](../entries/strategy/zscore_reversion.md) | 未測 |
| [MACD 穿越訊號線](../entries/strategy/macd_signal_cross.md) | 上漲、下跌 | 訊號線交叉與柱體換號共用一次資訊。在零軸下的反彈也會交叉，不能據此認定已轉成長多。 | [MACD 零線加波段突破](../entries/strategy/macd_zero_swing.md) | 未通過 |
| [MACD 零線加波段突破](../entries/strategy/macd_zero_swing.md) | 上漲、下跌、盤整 | 先過零軸，再找同向波段突破。若波段必須靠右側資料確認，就從知道該波段時才開始比較。 | [MACD 穿越訊號線](../entries/strategy/macd_signal_cross.md) | 未測 |
| [動量](../entries/strategy/momentum.md) | 上漲、下跌 | 查十二根前的比較基準是否剛好換掉一根異常值。動量回正可能來自舊高移出，當下未必加速。 | [連續收漲／收跌](../entries/strategy/consecutive_closes.md) | 未通過 |
| [移動動能](../entries/strategy/moving_momentum.md) | 上漲、下跌 | 依序檢查均線背景、隨機指標退潮和 MACD 柱轉向。把不同時段的條件任意拼接會混入過期回檔。 | [隨機爆發](../entries/strategy/stochastic_pop.md) | 未測 |
| [NR7 窄幅突破](../entries/strategy/nr7_breakout.md) | 波動小 | 振幅在七根中最小不保證落在前一根範圍內。先查低流動性、零成交及最小跳動造成的假壓縮。 | [內包 K 突破](../entries/strategy/inside_bar.md) | 未測 |
| [未平倉量暴增順勢](../entries/strategy/open_interest_surge.md) | 上漲、下跌 | 成交量大可能只是換手，未平倉量增加才代表新部位。幣價上漲會推高美元計價的未平倉值，要用幣的數量。 | [放量上漲](../entries/strategy/volume_thrust.md) | 未測 |
| [外包 K](../entries/strategy/outside_bar.md) | 波動大 | 同根同時超過前高與前低，收盤顏色無法還原先後。兩側都碰到的回放要保留路徑不明。 | [內包 K 突破](../entries/strategy/inside_bar.md) | 未測 |
| [暴漲後等跌破才做空](../entries/strategy/overheat_breakdown.md) | 波動大 | 過熱只是提醒。收盤跌破前一根低點才算候選，盤中跌破又收回的要另外分組。 | [急跌回歸（Z 分數）](../entries/strategy/zscore_reversion.md) | 未測 |
| [拋物線 SAR 翻轉](../entries/strategy/parabolic_sar.md) | 上漲、下跌 | 追蹤點會隨趨勢延伸而加速。把同一區間內多次反轉視作一段來回損耗，再對照趨勢段。 | [超級趨勢](../entries/strategy/supertrend.md) | 未測 |
| [%B 加資金流](../entries/strategy/percent_b_money_flow.md) | 波動小、上漲、下跌 | 價格在帶內偏高且 MFI 強是動能條件。遇單筆巨量時檢查移除該筆後資金流判讀是否翻轉。 | [布林帶回歸](../entries/strategy/bollinger_reversion.md) | 未測 |
| [波段轉折延伸](../entries/strategy/pivot_extension.md) | 盤整 | 波段點右邊還需兩根才能確認。最低點在第十根，最早要到第十二根收完才知道。 | [日樞軸反彈](../entries/strategy/daily_pivot_bounce.md) | 未測 |
| [價格穿越均線](../entries/strategy/price_ma_cross.md) | 上漲、下跌 | 價格先越過 SMA20 不代表長均線也轉向。橫盤時分開統計相鄰幾根反覆穿線的成本。 | [均線趨勢跟隨](../entries/strategy/ema_trend_cross.md) | 未測 |
| [區間邊緣反彈](../entries/strategy/range_bounce.md) | 盤整 | 用先前高低區間定位邊緣。舊極值移出會改變邊界，先分辨是價格回升還是窗口滑動。 | [急跌回歸（Z 分數）](../entries/strategy/zscore_reversion.md) | 未通過 |
| [RSI(2) 回檔](../entries/strategy/rsi2_pullback.md) | 上漲、下跌 | 長均線定背景，極短 RSI 描述急跌。跌入極端和等待脫離極端是兩個不同時點。 | [RSI 超賣回升](../entries/strategy/rsi_reversal.md) | 未測 |
| [RSI 超賣回升](../entries/strategy/rsi_reversal.md) | 盤整 | 先進入超賣再回到門檻上方。單邊下跌中的小反彈也會回穿，另看價格有沒有收回區間。 | [RSI(2) 回檔](../entries/strategy/rsi2_pullback.md) | 未通過 |
| [斜率趨勢](../entries/strategy/slope_trend.md) | 上漲、下跌 | 迴歸斜率轉正時檢查前段離群點移出造成的影響。斜率接近零而頻繁換號，方向解釋較弱。 | [黃金交叉／死亡交叉](../entries/strategy/golden_cross.md) | 未測 |
| [慢速隨機交叉](../entries/strategy/stochastic_cross.md) | 盤整 | 低檔快慢線交叉與強勢穿越高檔用途相反。盤整邊界被有效跌破後，原本的回歸前提要重查。 | [隨機爆發](../entries/strategy/stochastic_pop.md) | 未測 |
| [隨機爆發](../entries/strategy/stochastic_pop.md) | 波動小、上漲、下跌 | 核對長短週期、ADX 和相對量。只有短線越過 80，無法證明前面曾盤整或這次有量。 | [慢速隨機交叉](../entries/strategy/stochastic_cross.md) | 未測 |
| [超級趨勢](../entries/strategy/supertrend.md) | 上漲、下跌 | 翻線受 ATR 帶寬與前一狀態影響。超級趨勢指標和同設定策略的翻向，只能計一次。 | [拋物線 SAR 翻轉](../entries/strategy/parabolic_sar.md) | 未測 |
| [爆量主動買盤，信號停了就倒數出場](../entries/strategy/taker_volume_burst.md) | 上漲、下跌、波動大 | 成交量大不代表買方主動。先看主動買賣量差的方向，再記下信號停止的時間，同向信號再現才重新計時。 | [放量上漲](../entries/strategy/volume_thrust.md) | 未測 |
| [技術評級（精簡版）](../entries/strategy/technical_rating.md) | 上漲、下跌 | 分別拿掉均線群與震盪群再看結論。十二條均線都靠價格，票數多不等於獨立樣本多。 | [顧比均線](../entries/strategy/guppy_ribbon.md) | 未測 |
| [趨勢回檔](../entries/strategy/trend_pullback.md) | 上漲、下跌 | 檢查快線仍在慢線上方，再看價格回到快線之上。若排列已反轉，原續勢解釋便失去背景。 | [5-8-13 均線短線](../entries/strategy/ema_5_8_13.md) | 未通過 |
| [趨勢線反轉加 RSI](../entries/strategy/trendline_reversal.md) | 下跌、上漲 | 突破事前畫好的下降線還要比較十根前 RSI。事後移動第二個高點，可能把失敗例重新畫成成功。 | [假突破反向](../entries/strategy/failed_breakout.md) | 未通過 |
| [波動擴張收盤](../entries/strategy/volatility_breakout.md) | 波動大 | 比的是單次收盤差和短期 ATR。上下影很長但收盤回原點，並不代表有方向的推進。 | [波動擴大](../entries/strategy/volatility_expansion.md) | 未測 |
| [波動擴大](../entries/strategy/volatility_expansion.md) | 波動大 | 短長 ATR 比值描述擴張，方向另由價格與均線決定。寬幅來回可能擴張卻沒有延續。 | [波動擴張收盤](../entries/strategy/volatility_breakout.md) | 未測 |
| [放量上漲](../entries/strategy/volume_thrust.md) | 上漲、下跌、波動大 | 同時看實體、相對量與長線位置。高量長影但實體很短，不能當成同樣的推進。 | [通道突破（唐奇安）](../entries/strategy/channel_breakout.md) | 未通過 |
| [急跌回歸（Z 分數）](../entries/strategy/zscore_reversion.md) | 盤整 | 跌到均值下兩個標準差先看分布是否已換檔。趨勢持續下移時，舊均值未必仍是合理參照。 | [區間邊緣反彈](../entries/strategy/range_bounce.md) | 未通過 |

「未通過」可能只適用於某個方向或相近做法。例如假突破原紀錄只測過放空。完整結果和限制見[失敗案例](../research/failures.md)。多項條件同時成立時，先做[訊號去重和衝突檢查](../research/prediction.md)，再比[增量效果](../research/validation.md)。
