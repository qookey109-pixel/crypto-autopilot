# 資金與風險管理

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [研究索引](index.json)

區分看錯一次、幾筆同向持倉及整段資產曲線的損失。數字只供驗算，不設定風險參數。

<a id="note-loss_budget"></a>

## 如何把停損距離換成可承受的部位？

[回基本條目](paths.md#basics)

先標示交易假設失效的位置。線性商品每單位預估損失為進場與停損價差的絕對值乘合約乘數，再加費用與滑價準備。將損失預算除以每單位損失，依數量步長向下取整。

> 假設損失預算 100，每單位價差損失 4、成本 0.2，步長 1。上限是 23 單位，預估風險 96.6。24 單位會變成 100.8。

**核對方式**　再受可用資金、槓桿上限、最小交易額與流動性限制。跳空可使損失超過預算，低於最小量時不可向上湊單。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [平均真實波幅](../entries/indicator/atr.md)

<a id="note-split_exit"></a>

## 分兩批退出，整筆如何計算報酬風險比？

[回基本條目](paths.md#basics)

以最初整筆預估損失作為 1R。按各批實際數量加權，同時計入尚未退出的風險。近端目標與跟隨趨勢的移動保護可分開比較。

> 相同入場與初始停損下，40% 的數量在 +1.5R 退出，另外 60% 在 −0.5R 退出。未扣成本的整筆結果為 0.4 × 1.5 − 0.6 × 0.5 ＝ +0.3R。

**核對方式**　第一批成交後要下修剩餘保護量。未了結的第二批不能以尚未到達的目標價入帳。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [吊燈停損](../entries/indicator/chandelier_exit.md) · [矩形（箱型）](../entries/chart_pattern/rectangle.md)

<a id="note-shared_exposure"></a>

## 不同幣種是否其實承擔同一項風險？

[回基本條目](paths.md#basics)

按計價資產、主要市場因子、交易場所和擔保品分組。比較單筆風險合計、同向急跌和共同流動性枯竭時的資金需求。

> 三筆各預估虧 40，若同時失效，合計為 120。若三筆都額外滑價 10，壓力情境為 150，不能只保留最大一筆的 40。

**核對方式**　尚在等待的委託也可能同時成交。對沖若只能完成單邊，另外列出未抵銷的淨曝險。

延伸查閱　[投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

<a id="note-equity_drawdown"></a>

## 資產跌了兩成，回本需要漲多少？

[回基本條目](paths.md#basics)

先扣除外部存提款的影響，並讓權益反映未平倉損益及成本。每期回撤幅度為 1 減去當期權益除以截至當時的正峰值，最大回撤取全期最大值。

> 權益從 100 升至 125，再回到 100，最大回撤為 20%。若從 100 回到 125，需要上漲 25%。

**核對方式**　同時記錄高點、低點、回到原峰值的日期。期末尚未回復就保留未回復狀態。權益降至零時不能計算有限的回本漲幅。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [策略研究索引](../../docs/STRATEGY_INDEX_V0_1.md)

<a id="note-excursion_window"></a>

## 曾經有多少浮盈或浮虧？多空的 MFE 和 MAE 怎麼算？

[回基本條目](paths.md#basics)

先固定實際持倉窗口。令 E 為成交價、H 和 L 為持倉中最高和最低。多方的最大有利變動 MFE 為 max(0,H−E)，最大不利變動 MAE 為 max(0,E−L)。空方兩式互換，皆以正數記幅度。

> 成交 100，持有期間高 107、低 96，初始風險距離 2。多方 MFE 為 3.5R、MAE 為 2R。若同窗口改看空方，依序為 2R、3.5R。這裡的 R 是量尺，未假設碰到 1R 就出場。

**核對方式**　先排除進場前與出場後的極值。只有整棒高低、無法確定先後時報上下界。分批及反向成交要切段，價格變動與帳戶費後損益分列。

延伸查閱　[持倉期間的有利與不利變動](https://il.tradingview.com/support/solutions/43000681735/) · [既有回放規則](../../src/crypto_autopilot/knowledge/rules.py) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-giveback"></a>

## 浮盈很大卻小賺出場，問題在停利嗎？

[回基本條目](paths.md#basics)

固定部位且 MFE 大於零時，用已實現的方向價差除以 MFE 表示捕捉比例。另記第一次到達指定幅度所花時間，以及高點到出場的回吐。不能把事後最大浮盈當成可成交目標。

> 一筆多方成交 100，先見 110，再以 103 離場。毛價差捕捉 30%，回吐 7。另一筆最高只有 103 也在 103 出場，捕捉 100%，兩筆毛利相同。

**核對方式**　比較原出場、固定時間出場與預先鎖定的移動停損。沿每一條路徑重播，不能只改贏家。若從未浮盈，捕捉比例留空並保留虧損。

延伸查閱　[持倉期間的有利與不利變動](https://il.tradingview.com/support/solutions/43000681735/) · [吊燈停損](../entries/indicator/chandelier_exit.md) · [既有回放規則](../../src/crypto_autopilot/knowledge/rules.py)

<a id="note-gap_stress"></a>

## 黑天鵝時跳過停損，帳面風險會差多少？

[回基本條目](paths.md#basics)

分開觸發價、首個可成交報價與實際成交均價。假設連續報價中斷、深度蒸發及相關部位同時承壓，逐項改變一個條件，再做聯合壓力測試。情境幅度不代表發生機率。

> 模擬持有 10 枚，成本 100，停損 97。若跌穿後第一個足量買價只有 89，原預想損失 30，改為 110，尚未扣費。若該檔只有 3 枚，餘量的結果仍未知。

**核對方式**　輸出原風險、已知成交損失、未成交量和最差可觀測價格。限價未成交與市價滑價分開，沒有報價時不假造平倉。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-quote_depeg"></a>

## 報價穩定幣脫鉤，幣價上漲等於美元獲利嗎？

[回基本條目](paths.md#basics)

令資產兌穩定幣的價格乘以該穩定幣兌美元的同期價格，將持倉與閒置現金一起重估。另列可兌換深度、平台提領限制和來源延遲。

> 某幣由 100 漲到 105 單位穩定幣，穩定幣從 1 美元跌到 0.90。換算後由 100 變成 94.50 美元，報價漲 5%，美元估值反而跌 5.5%。

**核對方式**　用另一個可觀察報價交叉核對時間和價差。若換匯市場停擺，只報情境區間並標明估值缺口，不能假定隨時能按面額兌換。

延伸查閱　[穩定幣與擠兌風險](https://www.bis.org/publications/working-paper-1164-public-information-and-stablecoin-runs) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md) · [投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md)

<a id="note-volatility_move"></a>

## 年化 IV 60%，換算一天的波動尺度是多少？

**定義與計算** · [回導讀](paths.md#path-options)

在波動率近似固定且報酬變異隨時間線性增加的示意假設下，期間波動尺度約為年化 IV 乘以期間年數的平方根。乘上現價可得一階的價格變動尺度。

> 以 365 天制、現價 100 計算，60% ÷ √365 約 3.14%，對應 3.14 單位。七天約為 60% × √(7 ÷ 365)＝8.31%。

**核對方式**　檢查實際剩餘小時數和報價的年化慣例。用相同時長樣本量測超越此尺度的頻率。

**判讀限制**　把一個標準差當保證區間、方向目標或停損上限。重大跳空時平方根縮放可能不適用。

延伸查閱　[CME 波動率的時間尺度](https://www.cmegroup.com/education/courses/introduction-to-options/discover-options-volatility) · [OIC 波動率與選擇權價格](https://www.optionseducation.org/advancedconcepts/volatility-the-greeks)

<a id="note-option_gamma_local"></a>

## Delta 與 Gamma 如何解釋同一口選擇權曝險改變？

**定義與計算** · [回導讀](paths.md#path-options)

Delta 描述標的微小變動時權利金的一階敏感度，Gamma 描述 Delta 隨標的價格的變動率。在其他因素固定、價格小幅移動下，更新後 Delta 約為原 Delta＋Gamma×標的變動。

> 假設每單位 Delta 0.40、Gamma 0.03，標的上升 2，估計 Delta 變 0.46。權利金二階變化約 0.40×2＋0.5×0.03×2²＝0.86 單位，尚未乘合約乘數。

**核對方式**　先核對 Gamma 是每一元或每百分比變動，以及部位正負。接近到期、變動大或 IV 改變時要重新估值。

**判讀限制**　把全市場未平倉量全部指定為同方向持倉，據此宣稱已知造市商淨 Gamma。

延伸查閱　[OIC Gamma 定義](https://www.optionseducation.org/advancedconcepts/gamma) · [OIC 選擇權敏感度](https://www.optionseducation.org/advancedconcepts/understanding-options-greeks) · [未平倉量的計算](https://www.cmegroup.com/education/courses/introduction-to-futures/open-interest.html)

<a id="note-anchor_cost"></a>

## 成本價是否成為心理錨點

**待驗證假說** · [回導讀](paths.md#path-behavior)

固定行情與風險規則，只改畫面顯示的假想成本做盲測。

> 教學算例｜同為 ETH 2,000，成本 1,800 時想賣，2,200 時想等回本。

**核對方式**　交換展示順序再測。

**判讀限制**　實際成本若影響保證金，兩者風險不同。

延伸查閱　[CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

<a id="note-revenge_size"></a>

## 虧損後是否放大風險

**待驗證假說** · [回導讀](paths.md#path-behavior)

比較前筆虧損與獲利後，下一筆預估損失占當時權益的比例。

> 教學算例｜萬元帳戶風險額從 40 升到 90，占比從 0.4% 到 0.9%。

**核對方式**　控制波動率與事前部位規則。

**判讀限制**　事件風險不同會混入正常調倉效果。

延伸查閱　[CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

<a id="note-house_money"></a>

## 把已賺獲利視為額外籌碼

**待驗證假說** · [回導讀](paths.md#path-behavior)

相同權益下比較是否標記近期獲利來源時可接受的損失。

> 教學算例｜權益同為 1,100，顯示含 100 獲利後可受損額由 11 升至 55。

**核對方式**　保持總本金與風險期限相同。

**判讀限制**　若提款需求也改變，容許虧損會隨之改變。

延伸查閱　[CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

<a id="note-wallet_buckets"></a>

## 把不同錢包當成互不相關的資金

**定義與計算** · [回導讀](paths.md#path-behavior)

依實際受益者加總同幣淨數量，再乘相同價格變化。

> 教學算例｜兩戶各有 0.3 和 0.2 BTC，每枚變動 100 美元，合計變動 50 美元。

**核對方式**　沖銷同人轉帳，再核對衍生品避險量。

**判讀限制**　不同清算池即使合併估值也不能互相補保證金。

延伸查閱　[投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md) · [CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals)

<a id="note-framing_loss"></a>

## 相同損失換種說法是否改變選擇

**待驗證假說** · [回導讀](paths.md#path-behavior)

把同組結果分別呈現為保留率與損失率，隨機交換版本。

> 教學算例｜從 1,000 到 920，可寫保留 92% 或損失 8%。

**核對方式**　在風險與期限相同時比較選擇。

**判讀限制**　圖表比例也改動時無法單獨辨認文字效果。

延伸查閱　[CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

<a id="note-default_hold"></a>

## 續抱是否只是沿用預設選項

**待驗證假說** · [回導讀](paths.md#path-behavior)

比較保留舊組合與從空倉盲選時兩份名單的重合度。

> 教學算例｜原持 5 幣，盲選只重選 2 幣，另 3 幣需補續抱理由。

**核對方式**　分別估算換手費用和停牌限制。

**判讀限制**　未計切換成本時不能推斷保留舊倉不合理。

延伸查閱　[CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals) · [MSCI 單邊與雙邊換手率](https://www.msci.com/documents/1296102/1336482/Introducing_MSCI_IndexMetrics.pdf/23cbc36f-cf2c-4bf0-96c3-206eecdfdf6d#page=27)

<a id="note-fatigue_clock"></a>

## 深夜決策偏離的頻率

**待驗證假說** · [回導讀](paths.md#path-behavior)

依決策者時區以偏離次數除以各時段完整決策次數。

> 教學算例｜深夜 20 次偏離 4，白天 50 次偏離 5，分別為 20% 與 10%。

**核對方式**　控制交易時段和消息密度。

**判讀限制**　缺乏作息紀錄不能將時段差直接解釋為疲勞。

延伸查閱　[CFA 個人行為偏誤](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/the-behavioral-biases-of-individuals) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-mark_last"></a>

## 標記價與最後成交價

**定義與計算** · [回導讀](paths.md#path-derivatives)

線性多倉的估值落差為幣數 ×（標記價 − 最後成交價）。

> 教學算例｜2 ETH，標記 2,980、成交 3,000，標記估值低 40 USDT。

**核對方式**　查風控價欄位和更新頻率。

**判讀限制**　拿最後成交直接判斷強平會誤判觸發時間。

延伸查閱　[派網強制平倉機制](https://www.pionex.com/blog/zh/%E5%BC%B7%E5%88%B6%E5%B9%B3%E5%80%89/) · [Bybit 線性合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-USDT-Contract)

<a id="note-funding_payer"></a>

## 資金費由哪一方負擔

**定義與計算** · [回導讀](paths.md#path-derivatives)

正費率由多付空的約定下，多方現金流為負名目金額乘費率。

> 教學算例｜名目 20,000 USDT，費率 +0.01%，多方付 2，空方收 2。

**核對方式**　核對結算明細方向。

**判讀限制**　帳戶收支已有正負號時不能再次反轉。

延伸查閱　[派網資金費率與結算](https://www.pionex.com/blog/zh/funding-rate/) · [資金費率資料規格](../../docs/SIMULATION_FUNDING_ADMISSION_V0_1.md)

<a id="note-linear_pnl"></a>

## 線性合約損益

**定義與計算** · [回導讀](paths.md#path-derivatives)

標的幣數乘價格差，多方出減入，空方入減出。

> 教學算例｜空 0.2 BTC，從 60,000 到 59,500，未扣費賺 100 USDT。

**核對方式**　先將張數乘每張對應幣數。

**判讀限制**　美元面額不能當標的幣數代入。

延伸查閱　[Bybit 線性合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-USDT-Contract) · [派網初始保證金](https://www.pionex.com/blog/zh/%E5%88%9D%E5%A7%8B%E4%BF%9D%E8%AD%89%E9%87%91/)

<a id="note-inverse_pnl"></a>

## 反向合約倒數損益

**定義與計算** · [回導讀](paths.md#path-derivatives)

反向多倉幣本位損益為美元面額 ×（1 ÷ 入場價 − 1 ÷ 出場價）。

> 教學算例｜面額 10,000 美元，從 50,000 漲至 62,500，未扣費賺 0.04 BTC。

**核對方式**　以出場價換算為 2,500 美元。

**判讀限制**　幣本位損益不可直接和 USDT 金額加總。

延伸查閱　[Bybit 反向合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-Inverse-Contracts) · [Bybit 線性合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-USDT-Contract)

<a id="note-coin_collateral"></a>

## 抵押幣本身的匯率風險

**定義與計算** · [回導讀](paths.md#path-derivatives)

拆開原抵押幣重估和新增合約損益的期末法幣價值。

> 教學算例｜抵押 1 BTC 從 50,000 跌到 40,000，合約賺 0.1 BTC，總權益仍少 6,000 美元。

**核對方式**　以 1.1 BTC 乘期末價對帳。

**判讀限制**　已按美元總權益計算時再加抵押變動會重算。

延伸查閱　[Bybit 反向合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-Inverse-Contracts) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

<a id="note-margin_return"></a>

## 保證金報酬和帳戶報酬

**定義與計算** · [回導讀](paths.md#path-derivatives)

把同一損益分別除以指定保證金和帳戶期初權益。

> 教學算例｜賺 40，保證金 400 時 10%，權益 2,000 時 2%。

**核對方式**　查報酬率分母有無預留費用。

**判讀限制**　保證金分配不同不能直接比較顯示比率。

延伸查閱　[Bybit 線性合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-USDT-Contract) · [派網初始保證金](https://www.pionex.com/blog/zh/%E5%88%9D%E5%A7%8B%E4%BF%9D%E8%AD%89%E9%87%91/)

<a id="note-initial_req"></a>

## 初始保證金和開倉成本

**定義與計算** · [回導讀](paths.md#path-derivatives)

簡化初始要求為名目金額除以假設倍數，預留款另列。

> 教學算例｜名目 1,000，以 2 倍示例，基本要求 500，預留 3，合計 503。

**核對方式**　查契約最低要求與當時費率。

**判讀限制**　成本欄若已含預留款不可外加。

延伸查閱　[派網初始保證金](https://www.pionex.com/blog/zh/%E5%88%9D%E5%A7%8B%E4%BF%9D%E8%AD%89%E9%87%91/) · [派網成交費用](https://www.pionex.com/blog/zh/%E6%B4%BE%E7%B6%B2%E5%90%88%E7%B4%84%E6%89%8B%E7%BA%8C%E8%B2%BB%E7%8E%87/)

<a id="note-effective_lev"></a>

## 虧損後的實際槓桿

**定義與計算** · [回導讀](paths.md#path-derivatives)

同時點絕對名目部位合計除以權益，追蹤分子及分母。

> 教學算例｜名目維持 1,200，權益由 1,000 到 800，倍數由 1.2 升到 1.5。

**核對方式**　區分總額和方向淨額。

**判讀限制**　權益非正值時倍數失去一般意義。

延伸查閱　[派網初始保證金](https://www.pionex.com/blog/zh/%E5%88%9D%E5%A7%8B%E4%BF%9D%E8%AD%89%E9%87%91/) · [投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md)

<a id="note-cross_pool"></a>

## 全倉共用的緩衝

**定義與計算** · [回導讀](paths.md#path-derivatives)

共同保證金池的權益扣除所有倉位維持要求。

> 教學算例｜權益 900，兩倉要求 100、150，另一倉虧 200，緩衝由 650 降到 450。

**核對方式**　重估衝擊後各倉的維持要求。

**判讀限制**　分幣種資金池或組合抵銷須另建模型。

延伸查閱　[派網強制平倉機制](https://www.pionex.com/blog/zh/%E5%BC%B7%E5%88%B6%E5%B9%B3%E5%80%89/) · [派網初始保證金](https://www.pionex.com/blog/zh/%E5%88%9D%E5%A7%8B%E4%BF%9D%E8%AD%89%E9%87%91/)

<a id="note-isolated_balance"></a>

## 逐倉與未分配餘額

**定義與計算** · [回導讀](paths.md#path-derivatives)

只計該倉分配額、浮動損益及已發生收支。

> 教學算例｜逐倉分配 120，浮虧 70，其他餘額 500，該倉權益 50。

**核對方式**　核對實際自動追加時間。

**判讀限制**　自動轉入後只看初始分配會低估投入。

延伸查閱　[派網強制平倉機制](https://www.pionex.com/blog/zh/%E5%BC%B7%E5%88%B6%E5%B9%B3%E5%80%89/) · [派網初始保證金](https://www.pionex.com/blog/zh/%E5%88%9D%E5%A7%8B%E4%BF%9D%E8%AD%89%E9%87%91/)

<a id="note-tiered_margin"></a>

## 階梯式維持要求

**定義與計算** · [回導讀](paths.md#path-derivatives)

假設分段累進，各層部位乘該層比率再加總。

> 教學算例｜前 1,000 按 1%，後 500 按 2%，合計 20，整筆套 2% 會得 30。

**核對方式**　查場所用累進、整段或扣減額表。

**判讀限制**　假設階梯不可推算真實強平價。

延伸查閱　[派網強制平倉機制](https://www.pionex.com/blog/zh/%E5%BC%B7%E5%88%B6%E5%B9%B3%E5%80%89/) · [派網初始保證金](https://www.pionex.com/blog/zh/%E5%88%9D%E5%A7%8B%E4%BF%9D%E8%AD%89%E9%87%91/)

<a id="note-fee_buffer"></a>

## 扣費與維持緩衝

**定義與計算** · [回導讀](paths.md#path-derivatives)

固定維持額下，扣費前權益減維持要求再減新增費用。

> 教學算例｜權益 108、維持要求 100，付資金費 6 和費用 3，差額變 −1。

**核對方式**　按扣款先後重建帳戶狀態。

**判讀限制**　預扣或其他帳戶支付時不能照此扣款。

延伸查閱　[派網強制平倉機制](https://www.pionex.com/blog/zh/%E5%BC%B7%E5%88%B6%E5%B9%B3%E5%80%89/) · [派網資金費率與結算](https://www.pionex.com/blog/zh/funding-rate/) · [派網成交費用](https://www.pionex.com/blog/zh/%E6%B4%BE%E7%B6%B2%E5%90%88%E7%B4%84%E6%89%8B%E7%BA%8C%E8%B2%BB%E7%8E%87/)

<a id="note-adl_residual"></a>

## 自動減倉留下的方向風險

**待驗證假說** · [回導讀](paths.md#path-derivatives)

依有自動減倉制度市場的通知，重算兩腿淨量。

> 教學算例｜現貨 2 BTC，空約由 2 減到 1.4，留下淨多 0.6 BTC。

**核對方式**　區別平台通知及自主平倉。

**判讀限制**　不同場所的減倉順位不能互相套用。

延伸查閱　[Bybit 自動減倉](https://www.bybit.com/zh-TW/help-center/article/Auto-Deleveraging-ADL) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

<a id="note-treasury_months"></a>

## 金庫資產能支應多久

**定義與計算** · [回導讀](paths.md#path-fundamentals)

可動用流動資產折價後除以每月淨現金支出。

> 教學算例｜資產 150 萬，每月支出 20 萬、收入 5 萬，可支應 10 個月。

**核對方式**　把自家代幣和限制款分列。

**判讀限制**　淨支出非正值時沒有有限耗盡月數。

延伸查閱　[DefiLlama 資料定義](https://docs.llama.fi/analysts/data-definitions) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

<a id="note-stable_coverage"></a>

## 穩定幣名目儲備覆蓋率

**定義與計算** · [回導讀](paths.md#path-fundamentals)

可辨識儲備估值除同日待兌付負債，另列變現時程。

> 教學算例｜儲備 102 億，負債 100 億，覆蓋率 102%。

**核對方式**　查揭露日、負債範圍與查核方式。

**判讀限制**　月末快照不能證明盤中隨時可兌付。

延伸查閱　[Circle 儲備揭露](https://www.circle.com/transparency) · [穩定幣與擠兌風險](https://www.bis.org/publications/working-paper-1164-public-information-and-stablecoin-runs)

<a id="note-validator_net"></a>

## 驗證者離線與罰沒

**定義與計算** · [回導讀](paths.md#path-fundamentals)

總獎勵減普通離線懲罰、罰沒及服務費。

> 教學算例｜獎勵 0.12 ETH，離線扣 0.02，服務費 0.01，未罰沒，淨得 0.09 ETH。

**核對方式**　分別核實漏簽和違規事件。

**判讀限制**　直接用餘額差會混入提款及新存入。

延伸查閱　[以太坊驗證獎懲](https://ethereum.org/developers/docs/consensus-mechanisms/pos/rewards-and-penalties/) · [以太坊交易欄位](https://ethereum.org/developers/docs/transactions/)

<a id="note-loan_health"></a>

## 多種抵押品的健康因子

**定義與計算** · [回導讀](paths.md#path-fundamentals)

以每種抵押市值乘適用清算門檻，加總除以債務。

> 教學算例｜100 按 80%、50 按 60%，債務 100，健康因子 1.1。

**核對方式**　核對預言機價格和風險模式。

**判讀限制**　最大借款成數不一定等於清算門檻。

延伸查閱　[Aave 健康因子與清算](https://aave.com/help/borrowing/liquidations) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

<a id="note-lp_divergence"></a>

## 常數乘積池相對持幣的價值差

**定義與計算** · [回導讀](paths.md#path-fundamentals)

等值兩資產全區間無費用時，相對價格倍數為 r，價值差比例為 2 × √r ÷（1 ＋ r）− 1。

> 教學算例｜相對價格變為 4 倍，差額比例 4 ÷ 5 − 1＝−20%。

**核對方式**　用期末池內數量和價格驗算。

**判讀限制**　集中區間、收費或主動調倉需另算。

延伸查閱　[Uniswap v2 交易池定價](https://docs.uniswap.org/contracts/v2/concepts/advanced-topics/pricing) · [Uniswap v3 流動性區間](https://blog.uniswap.org/uniswap-v3)

<a id="note-ltcm_exit"></a>

## 1998 年 LTCM 與擁擠部位的退出時間

**公開案例** · [回導讀](paths.md#path-events)

LTCM 瀕臨倒閉並獲民間注資。幣圈可用部位除以每日可承接量模擬集體平倉。

> 教學算例｜持有 900 枚，每日承接量由 300 降至 75，退出由 3 天延長到 12 天。

**核對方式**　核對多帳戶共用的市場深度。

**判讀限制**　出售會使承接量繼續下降，固定日數僅為靜態估算。

延伸查閱　[聯準會歷史資料與 LTCM 危機](https://www.federalreservehistory.org/essays/ltcm-near-failure) · [CFA 交易執行與成本分解](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/trade-strategy-execution)

<a id="note-reserve_run"></a>

## 2008 年貨幣市場基金擠兌

**公開案例** · [回導讀](paths.md#path-events)

Reserve Primary Fund 因雷曼商業票據受損後遭遇贖回。可比較穩定幣單日贖回及當日能變現的儲備。

> 教學算例｜當日贖回 35 億，即時可得 28 億，缺 7 億。

**核對方式**　分列現金、次日到期與長天期資產。

**判讀限制**　最終可回收也不能排除今日流動性缺口。

延伸查閱　[聯準會歷史資料與貨幣市場基金](https://www.federalreservehistory.org/essays/money-market-mutual-funds) · [穩定幣與擠兌風險](https://www.bis.org/publications/working-paper-1164-public-information-and-stablecoin-runs)

<a id="note-maker_auction"></a>

## 2020 年 Maker 黑色星期四的拍賣缺口

**公開案例** · [回導讀](paths.md#path-events)

Maker 治理紀錄指出網路擁塞及 DAI 流動性不足影響競標。按債務減實際回收算缺口。

> 教學算例｜應回收 100,000 DAI，收到 62,000，缺口 38,000。

**核對方式**　核對預言機更新、燃料費及有效出價。

**判讀限制**　補償提案未必撥款，不能先沖銷損失。

延伸查閱　[Maker 黑色星期四補償提案](https://vote.makerdao.com/polling/QmWC4qey) · [以太坊燃料費](https://ethereum.org/developers/docs/gas/)

<a id="note-ronin_backing"></a>

## 2022 年 Ronin 事件與跨鏈資產支持

**公開案例** · [回導讀](paths.md#path-events)

Ronin 公告記錄橋內資產流失及補足。按幣種比較儲備和外部流通憑證。

> 教學算例｜未償 1,000 枚，儲備 700 枚，補足前覆蓋 70%。

**核對方式**　分開補足公告、資產到帳及恢復提領。

**判讀限制**　重啟後餘額回填會抹去事故期間缺口。

延伸查閱　[Ronin 跨鏈橋恢復公告](https://blog.roninchain.com/p/the-ronin-bridge-is-open-) · [跨鏈鎖定與釋放](https://notes.ethereum.org/%40MarioHavel/bridges)

<a id="note-terra_loop"></a>

## 2022 年 UST 脫鉤與相關資產共跌

**公開案例** · [回導讀](paths.md#path-events)

SEC 記錄 2022 年 5 月 UST 脫鉤後相關代幣也急跌。以同一生態部位做聯合壓力計算。

> 教學算例｜穩定幣占 60% 跌 40%，相關幣占 40% 跌 80%，合計損失 56%。

**核對方式**　和僅穩定幣受衝擊的情境對照。

**判讀限制**　假設跌幅不能當成當時歷史回測。

延伸查閱　[美國 SEC 對 Terraform 案的說明](https://www.sec.gov/newsroom/press-releases/2024-73) · [BIS 加密市場衝擊與散戶](https://www.bis.org/publications/bulletin-69-crypto-shocks-and-retail-losses) · [穩定幣與擠兌風險](https://www.bis.org/publications/working-paper-1164-public-information-and-stablecoin-runs)

<a id="note-celsius_freeze"></a>

## 2022 年 Celsius 暫停提款

**公開案例** · [回導讀](paths.md#path-events)

美國司法部記載 Celsius 在 6 月宣布暫停客戶提款。區分帳面總額和立即可轉出金額。

> 教學算例｜總資產 80 萬，32 萬凍結，即時可用 60%。

**核對方式**　查替代通道有無依賴相同保管方。

**判讀限制**　暫時凍結無法直接等同永久損失。

延伸查閱　[美國司法部 Celsius 案資料](https://www.justice.gov/usao-sdny/pr/celsius-founder-and-former-chief-revenue-officer-charged-connection-multibillion) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

<a id="note-ftx_custody"></a>

## FTX 案與資產回收

**公開案例** · [回導讀](paths.md#path-events)

美國司法部對 FTX 案的紀錄涉及客戶資產挪用。分列平台餘額、債權估值與實收。

> 教學算例｜帳面 10 萬，情境回收率 40%，估減損 6 萬，未分配前實收 0。

**核對方式**　核對計價日、償付幣別及入帳。

**判讀限制**　假設回收率不能代表法院裁定或實際分配。

延伸查閱　[美國司法部 FTX 案紀錄](https://www.justice.gov/usao-sdny/pr/samuel-bankman-fried-sentenced-25-years-prison) · [BIS 加密市場衝擊與散戶](https://www.bis.org/publications/bulletin-69-crypto-shocks-and-retail-losses)

<a id="note-svb_window"></a>

## 2023 年 SVB 與 USDC 的儲備時點

**公開案例** · [回導讀](paths.md#path-events)

Circle 在 3 月公告有 33 億美元儲備存於 SVB。分開曝險、公告與銀行資金可用時刻。

> 教學算例｜二級市場 0.96 美元，兌付基準 1 美元，1 萬枚價差 400 美元。

**核對方式**　比對公告前後價差及銀行營業時段。

**判讀限制**　發行方聲明不能證明每位用戶當時已完成贖回。

延伸查閱　[Circle 對 SVB 事件的公告](https://www.circle.com/pressroom/3-3-billion-of-usdc-reserve-risk-removed-dollar-de-peg-closes) · [Circle 儲備揭露](https://www.circle.com/transparency)

<a id="note-bank_rail"></a>

## 2023 年 Signature Bank 關閉與通道依賴

**公開案例** · [回導讀](paths.md#path-events)

FDIC 記錄該行於 3 月關閉。依底層銀行合併出入金服務估計共同曝險。

> 教學算例｜三家占 40%、35%、25%，前兩家共用銀行，相關通道曝險 75%。

**核對方式**　核對代收行與備援路由切換時間。

**判讀限制**　共同依賴本身無法證明服務已中斷。

延伸查閱　[FDIC 接管 Signature Bank 的說明](https://www.fdic.gov/bank-failures/frequently-asked-questions-signature-bank-new-york-ny-0#page=1) · [Circle 對 SVB 事件的公告](https://www.circle.com/pressroom/3-3-billion-of-usdc-reserve-risk-removed-dollar-de-peg-closes)

<a id="note-redemption_gate"></a>

## 贖回限制和排隊金額

**定義與計算** · [回導讀](paths.md#path-professionals)

用每期可處理上限對照申請總量，分列受理和遞延部分。

> 教學算例｜每期最多贖回 200 萬，申請 500 萬，最多處理 40%。

**核對方式**　分列通知日、結算及實際到帳。

**判讀限制**　基金層級限額未必能由一戶獨占。

延伸查閱　[Investor.gov 避險基金費用與贖回條款](https://www.investor.gov/introduction-investing/investing-basics/investment-products/private-investment-funds/hedge-funds) · [CFA 經理人選擇](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/investment-manager-selection)

<a id="note-gross_net"></a>

## 方向中性時仍有多少總曝險

**定義與計算** · [回導讀](paths.md#path-professionals)

多空絕對金額相加算總額，相減算方向淨額，再除權益。

> 教學算例｜權益 100，多 70、空 65，總曝險 135%，淨多 5%。

**核對方式**　按幣種、乘數及共同因子重算。

**判讀限制**　不同標的相抵後金額很小也可能有市場風險。

延伸查閱　[投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md) · [耶魯大學收錄的加密資產共同因子研究](https://economics.yale.edu/research/common-risk-factors-cryptocurrency)
