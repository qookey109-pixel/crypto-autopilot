# 資金與風險管理

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [研究索引](index.json)

區分看錯一次、幾筆同向持倉及整段資產曲線的損失。數字只供驗算，不設定風險參數。

<a id="note-loss_budget"></a>

## 如何把停損距離換成可承受的部位？

**定義與計算** · [回導讀](paths.md#path-basics)

先標示交易假設失效的位置。線性商品每單位預估損失為進場與停損價差的絕對值乘合約乘數，再加費用與滑價準備。將損失預算除以每單位損失，依數量步長向下取整。

> 假設損失預算 100，每單位價差損失 4、成本 0.2，步長 1。上限是 23 單位，預估風險 96.6。24 單位會變成 100.8。

**核對方式**　再受可用資金、槓桿上限、最小交易額與流動性限制。跳空可使損失超過預算，低於最小量時不可向上湊單。

**判讀限制**　停損距離為零或數量低於可成交下限時，不能把公式結果直接取整放大。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [平均真實波幅](../entries/indicator/atr.md)

<a id="note-split_exit"></a>

## 分兩批退出，整筆如何計算報酬風險比？

**定義與計算** · [回導讀](paths.md#path-basics)

以最初整筆預估損失作為 1R。按各批實際數量加權，同時計入尚未退出的風險。近端目標與跟隨趨勢的移動保護可分開比較。

> 相同入場與初始停損下，40% 的數量在 +1.5R 退出，另外 60% 在 −0.5R 退出。未扣成本的整筆結果為 0.4 × 1.5 − 0.6 × 0.5 ＝ +0.3R。

**核對方式**　第一批成交後要下修剩餘保護量。未了結的第二批不能以尚未到達的目標價入帳。

**判讀限制**　不同批次若改用各自退出時的剩餘風險當分母，就無法相加回原始風險。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [吊燈停損](../entries/indicator/chandelier_exit.md) · [矩形（箱型）](../entries/chart_pattern/rectangle.md)

<a id="note-shared_exposure"></a>

## 不同幣種是否其實承擔同一項風險？

**待驗證假說** · [回導讀](paths.md#path-basics)

按計價資產、主要市場因子、交易場所和擔保品分組。比較單筆風險合計、同向急跌和共同流動性枯竭時的資金需求。

> 三筆各預估虧 40，若同時失效，合計為 120。若三筆都額外滑價 10，壓力情境為 150，不能只保留最大一筆的 40。

**核對方式**　尚在等待的委託也可能同時成交。對沖若只能完成單邊，另外列出未抵銷的淨曝險。待驗證的過濾條件：BTC 剛收盤的 1 小時跌 3% 以上，就暫停其他幣的新多單。門檻是文件自訂，要和不過濾的同一批訊號比較，並列出被擋掉的交易。

**判讀限制**　同方向持倉背後的共同因子可能在壓力期間突然升高。

延伸查閱　[投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

<a id="note-equity_drawdown"></a>

## 資產跌了兩成，回本需要漲多少？

**定義與計算** · [回導讀](paths.md#path-basics)

先扣除外部存提款的影響，並讓權益反映未平倉損益及成本。每期回撤幅度為 1 減去當期權益除以截至當時的正峰值，最大回撤取全期最大值。

> 權益從 100 升至 125，再回到 100，最大回撤為 20%。若從 100 回到 125，需要上漲 25%。

**核對方式**　同時記錄高點、低點、回到原峰值的日期。期末尚未回復就保留未回復狀態。權益降至零時不能計算有限的回本漲幅。

**判讀限制**　新入金使帳面回到高點，不表示原有資產已收復跌幅。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [策略研究索引](../../docs/STRATEGY_INDEX_V0_1.md)

<a id="note-excursion_window"></a>

## 曾經有多少浮盈或浮虧？多空的 MFE 和 MAE 怎麼算？

**定義與計算** · [回導讀](paths.md#path-basics)

先固定實際持倉窗口。令 E 為成交價、H 和 L 為持倉中最高和最低。多方的最大有利變動 MFE 為 max(0,H−E)，最大不利變動 MAE 為 max(0,E−L)。空方兩式互換，皆以正數記幅度。

> 成交 100，持有期間高 107、低 96，初始風險距離 2。多方 MFE 為 3.5R、MAE 為 2R。若同窗口改看空方，依序為 2R、3.5R。這裡的 R 是量尺，未假設碰到 1R 就出場。

**核對方式**　先排除進場前與出場後的極值。只有整棒高低、無法確定先後時報上下界。分批及反向成交要切段，價格變動與帳戶費後損益分列。

**判讀限制**　不知道成交落在棒內哪一刻時，不能把整根振幅都算入持倉經歷。

延伸查閱　[持倉期間的有利與不利變動](https://il.tradingview.com/support/solutions/43000681735/) · [既有回放規則](../../src/crypto_autopilot/knowledge/rules.py) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-giveback"></a>

## 浮盈很大卻小賺出場，問題在停利嗎？

**待驗證假說** · [回導讀](paths.md#path-basics)

固定部位且 MFE 大於零時，用已實現的方向價差除以 MFE 表示捕捉比例。另記第一次到達指定幅度所花時間，以及高點到出場的回吐。不能把事後最大浮盈當成可成交目標。

> 一筆多方成交 100，先見 110，再以 103 離場。毛價差捕捉 30%，回吐 7。另一筆最高只有 103 也在 103 出場，捕捉 100%，兩筆毛利相同。

**核對方式**　比較原出場、固定時間出場與預先鎖定的移動停損。沿每一條路徑重播，不能只改贏家。若從未浮盈，捕捉比例留空並保留虧損。

**判讀限制**　歷史最高浮盈只能回顧，未必有足夠深度讓整筆退出。

延伸查閱　[持倉期間的有利與不利變動](https://il.tradingview.com/support/solutions/43000681735/) · [吊燈停損](../entries/indicator/chandelier_exit.md) · [既有回放規則](../../src/crypto_autopilot/knowledge/rules.py)

<a id="note-gap_stress"></a>

## 黑天鵝時跳過停損，帳面風險會差多少？

**定義與計算** · [回導讀](paths.md#path-basics)

分開觸發價、首個可成交報價與實際成交均價。假設連續報價中斷、深度蒸發及相關部位同時承壓，逐項改變一個條件，再做聯合壓力測試。情境幅度不代表發生機率。

> 模擬持有 10 枚，成本 100，停損 97。若跌穿後第一個足量買價只有 89，原預想損失 30，改為 110，尚未扣費。若該檔只有 3 枚，餘量的結果仍未知。

**核對方式**　輸出原風險、已知成交損失、未成交量和最差可觀測價格。限價未成交與市價滑價分開，沒有報價時不假造平倉。

**判讀限制**　設定保護價不等於該價位有足量對手單。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

<a id="note-quote_depeg"></a>

## 報價穩定幣脫鉤，幣價上漲等於美元獲利嗎？

**定義與計算** · [回導讀](paths.md#path-basics)

令資產兌穩定幣的價格乘以該穩定幣兌美元的同期價格，將持倉與閒置現金一起重估。另列可兌換深度、平台提領限制和來源延遲。

> 某幣由 100 漲到 105 單位穩定幣，穩定幣從 1 美元跌到 0.90。換算後由 100 變成 94.50 美元，報價漲 5%，美元估值反而跌 5.5%。

**核對方式**　用另一個可觀察報價交叉核對時間和價差。若換匯市場停擺，只報情境區間並標明估值缺口，不能假定隨時能按面額兌換。

**判讀限制**　換匯時間錯開或兌換暫停時，帳面美元等值未必能變現。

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

相關紀錄　[清算集中與槓桿風險](relations.md#relations-btc_exposure)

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

相關紀錄　[2025-10-10　史上最大清算與平台內脫鉤](cases.md#cases-october_cascade)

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

<a id="note-risk_contribution"></a>

## 各投一半的資產，風險也各占一半嗎？

**定義與計算** · [回導讀](paths.md#path-account_audit)

以兩資產零相關為例，分別計算權重平方乘變異數，再除以兩項合計，得到各自對總變異數的貢獻比例。

> 教學算例｜等權兩資產波動 10% 和 30%，變異數貢獻為 0.0025 與 0.0225，後者占 90%。

**核對方式**　加入相關性時要還原協方差項。若再加入預期報酬和交易成本，一次算出每個幣的比例，就是均值變異數配重，還沒在本專案驗證。預期報酬的小誤差可能讓權重大幅改變，所以要設單一幣上限，並和等權、固定風險兩種簡單做法比較扣費後的結果。報酬和風險要用同樣長的時間，拿 4 小時報酬配 1 小時波動會低估風險，權重容易一律碰到上限。

**判讀限制**　此例的獨立貢獻比例不能直接套用高度相關幣種。

延伸查閱　[AQR｜風險平價](https://www.aqr.com/-/media/AQR/Documents/Insights/White-Papers/Understanding-Risk-Parity.pdf#page=5) · [投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md)

<a id="note-peak_window"></a>

## 最大回撤期間，哪個部位拖累最多？

**定義與計算** · [回導讀](paths.md#path-account_audit)

先找組合高峰與後續谷底，再按相同兩個時點分解各部位損益。

> 教學算例｜組合 200 降到 170，甲虧 40、乙賺 10，回撤 15%，甲拖累 20 個百分點。

**核對方式**　對齊所有資產快照與入出金。

**判讀限制**　把各幣不同時點的最大跌幅相加。

延伸查閱　[CFA 績效評估](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation) · [投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md)

<a id="note-factor_neutral"></a>

## 美元中性的多空組合為何仍受大盤影響？

**定義與計算** · [回導讀](paths.md#path-account_audit)

分別以帶方向的名目乘事前市場敏感度，合計市場等效名目。

> 教學算例｜多 100 的敏感度 1.5，空 100 的敏感度 0.6，淨美元零但市場等效多 90。

**核對方式**　分別報告美元中性與因子中性。

**判讀限制**　估計窗口改變時敏感度可能不穩。

延伸查閱　[AQR｜市場曝險與主動報酬](https://www.aqr.com/Insights/Research/Trade-Publication/Alpha-Transfer-in-a-Hedge-Fund-World) · [CFA Institute｜避險基金的策略分類](https://www.cfainstitute.org/sites/default/files/-/media/documents/book/rf-publication/2018/rf-v2018-n1-1.pdf#page=36)

<a id="note-vol_scaling"></a>

## 波動率目標如何改變兩個月的曝險？

**定義與計算** · [回導讀](paths.md#path-account_audit)

以相同年化尺度的目標波動除以事前預估波動，只作理論比例比較。

> 教學算例｜目標波動假設為 10%，預估波動從 20% 增至 40%，比例從 0.5 降為 0.25。

**核對方式**　用決策前可得的估計值重算。

**判讀限制**　突發跳空可使實際風險遠高於目標。

延伸查閱　[AQR｜跨市場趨勢研究](https://www.aqr.com/insights/research/journal-article/a-century-of-evidence-on-trend-following-investing) · [AQR｜風險平價](https://www.aqr.com/-/media/AQR/Documents/Insights/White-Papers/Understanding-Risk-Parity.pdf#page=5)

<a id="note-linear_exposure"></a>

## 線性合約的張數怎麼換成報價幣曝險？

**定義與計算** · [回導讀](paths.md#path-settlement_audit)

以張數乘每張代表幣量得到標的數量，再乘指定估值價。

> 教學算例｜40 張每張 0.01 BTC，估價 25,000 USDT，名目 10,000 USDT。

**核對方式**　對照規格的數量欄究竟是張還是幣。

**判讀限制**　固定美元面額合約不能沿用固定幣量。

延伸查閱　[Bybit 線性合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-USDT-Contract) · [Bybit｜初始保證金](https://www.bybit.com/en/help-center/article/Initial-Margin-USDT-Contract)

<a id="note-inverse_basis"></a>

## 反向合約分兩次成交，持倉均價怎麼算？

**定義與計算** · [回導讀](paths.md#path-settlement_audit)

將合計美元面額除以各筆面額換得的幣量總和。

> 教學算例｜等面額各 100，在 100 與 200 成交，均價 200÷1.5 約 133.33。

**核對方式**　核對按各筆分開算的退出損益。

**判讀限制**　用算術平均 150 會高估此例成本。

延伸查閱　[Bybit 反向合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-Inverse-Contracts) · [Bybit 線性合約損益](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-USDT-Contract)

<a id="note-reserve_orders"></a>

## 沒有新成交，可用保證金為什麼變少？

**定義與計算** · [回導讀](paths.md#path-settlement_audit)

從符合資格的權益扣除持倉需求、有效委託預留與其他凍結項目。

> 教學算例｜權益 900，持倉占 300，掛單預留 120，其他凍結 20，剩 460。

**核對方式**　撤單確認後再看預留是否釋放。

**判讀限制**　互斥委託可能淨額計提，不能盲加每張單。

延伸查閱　[Bybit｜初始保證金](https://www.bybit.com/en/help-center/article/Initial-Margin-USDT-Contract) · [Bybit｜分級維持保證金](https://www.bybit.com/en/help-center/article/Maintenance-Margin-USDT-Contract)

<a id="note-haircut_shock"></a>

## 抵押品市價沒跌，折算價值為何縮水？

**定義與計算** · [回導讀](paths.md#path-settlement_audit)

將合格數量乘估值價與認列比例，單列折扣變動的影響。

> 教學算例｜抵押品市值 800，認列比例從 90% 降到 75%，可認列價值減少 120。

**核對方式**　鎖定相同市價重算兩套折扣。

**判讀限制**　抵押認列率與借貸清算門檻是不同參數。

延伸查閱　[FSB｜去中心化金融的風險](https://www.fsb.org/2023/02/the-financial-stability-risks-of-decentralised-finance/) · [Aave 健康因子與清算](https://aave.com/help/borrowing/liquidations)

<a id="note-partial_liq"></a>

## 只平掉一部分就能解除追繳嗎？

**定義與計算** · [回導讀](paths.md#path-settlement_audit)

假設允許部分減倉。將已平部分的損益由浮動改為已實現，同價時總權益只因費用改變，再重算維持需求。

> 教學算例｜權益 95，原需求 100，減倉後需求 70、另付 4，剩餘緩衝為 21。

**核對方式**　查減倉數量、級距與實際扣款。

**判讀限制**　市場繼續移動時不能保證一次就恢復。

延伸查閱　[Bybit｜清算流程與保證金模式](https://www.bybit.com/en/help-center/article/UTA-Trading-Rules-Liquidation-Process) · [Bybit｜分級維持保證金](https://www.bybit.com/en/help-center/article/Maintenance-Margin-USDT-Contract)

<a id="note-bankruptcy_gap"></a>

## 觸發清算與保證金耗盡之間差了什麼？

**定義與計算** · [回導讀](paths.md#path-settlement_audit)

以同一逐倉線性多單分列維持門檻與簡化權益歸零點。

> 教學算例｜1 枚入場 100，保證金 40，假設維持額固定 5，權益剩 5 時價格 65，歸零時 60。

**核對方式**　將兩價分別代回權益式。

**判讀限制**　實際維持額若隨價格變動就需重算，兩者皆非保證成交價。

延伸查閱　[Bybit｜破產價格](https://www.bybit.com/en/help-center/article/Bankruptcy-Price-Perpetual-and-Expiry-Contracts) · [Bybit｜清算流程與保證金模式](https://www.bybit.com/en/help-center/article/UTA-Trading-Rules-Liquidation-Process)

<a id="note-insurance_gap"></a>

## 保險基金在清算差額中承擔哪一段？

**定義與計算** · [回導讀](paths.md#path-settlement_audit)

對線性多方比較接管後平倉價和破產價，只估低於破產價的缺口。

> 教學算例｜破產參考 80，實際處理 3 枚於 78，未計費缺口 6。

**核對方式**　核對處理方向、合約乘數及平台結算規則。

**判讀限制**　不能把觸發價到成交價的全部差額都算成基金支出。

延伸查閱　[Bybit｜保險基金](https://www.bybit.com/en/help-center/article/Insurance-Fund) · [Bybit｜破產價格](https://www.bybit.com/en/help-center/article/Bankruptcy-Price-Perpetual-and-Expiry-Contracts)

<a id="note-counterparty_chain"></a>

## 2008 年機構困境如何透過交易對手傳遞？

**待驗證假說** · [回導讀](paths.md#path-stress_audit)

按可執行的抵銷集合，從正向重置成本扣掉可取得的合格抵押品。

> 教學算例｜應收 70、同一可抵銷集合應付 25、有效抵押 30，剩餘曝險 15。

**核對方式**　另算完全不能抵銷時的結果 40。

**判讀限制**　不同法律主體的債權不能任意互抵。

延伸查閱　[聯準會歷史資料｜金融危機中的機構風險](https://www.federalreservehistory.org/essays/support-for-specific-institutions) · [聯準會｜LTCM 與交易對手](https://www.federalreserve.gov/boarddocs/testimony/1998/19981001.htm)

<a id="note-margin_spiral"></a>

## 提高保證金如何放大去槓桿壓力？

**待驗證假說** · [回導讀](paths.md#path-stress_audit)

固定可支用擔保額，以兩套假設保證金率反推可支撐名目上限。

> 教學算例｜擔保額 100，要求由 10% 變 20%，簡化上限由 1,000 降到 500。

**核對方式**　另計減倉帶來的價格衝擊與額外虧損。

**判讀限制**　不能用簡化比例替代實際分級計算。

延伸查閱　[BIS｜2020 年 3 月槓桿與追繳](https://www.bis.org/publications/bulletin-2-leverage-and-margin-spirals-fixed-income-markets-during-covid-19-crisis) · [Bybit｜分級維持保證金](https://www.bybit.com/en/help-center/article/Maintenance-Margin-USDT-Contract)

<a id="note-ldi_duration"></a>

## 2022 年英國 LDI 事件中，負債改善為何仍可能缺現金？

**待驗證假說** · [回導讀](paths.md#path-stress_audit)

把長期負債現值變動和當日衍生品追繳分到兩張表，逐一核對支付時點。

> 教學算例｜負債現值少 120，當日需補 35，手上可用 20，現金仍差 15。

**核對方式**　查是否能在到期前調入其他資產。

**判讀限制**　現值下降不會自動變成當日入帳現金。

延伸查閱　[英格蘭銀行｜2022 年金融穩定報告](https://www.bankofengland.co.uk/financial-stability-report/2022/december-2022) · [BIS｜2020 年 3 月槓桿與追繳](https://www.bis.org/publications/bulletin-2-leverage-and-margin-spirals-fixed-income-markets-during-covid-19-crisis)

<a id="note-collateral_lag"></a>

## 擔保品已在路上，為何仍可能來不及？

**待驗證假說** · [回導讀](paths.md#path-stress_audit)

以最後交付時間為界，只計已到帳且被接收的資產，另報在途額。

> 教學算例｜14 時須補 60，13 時已到帳 25，另 50 要到 15 時才到，截止仍缺 35。

**核對方式**　核對結算日曆、轉帳確認與接收時間。

**判讀限制**　提交轉帳申請不等於對方已認列。

延伸查閱　[英格蘭銀行｜2022 年金融穩定報告](https://www.bankofengland.co.uk/financial-stability-report/2022/december-2022) · [Bybit｜清算流程與保證金模式](https://www.bybit.com/en/help-center/article/UTA-Trading-Rules-Liquidation-Process)

<a id="note-deposit_duration"></a>

## 長期資產對上隨時可提負債，壓力從哪裡來？

**待驗證假說** · [回導讀](paths.md#path-stress_audit)

把到期可收回金額與今天可賣價格分列，按短期付款額換算需處分的面額。

> 教學算例｜每 100 面額今天只能賣 90，為支付 45 需處分面額 50，差 5。

**核對方式**　核對已實現處分與剩餘未實現變化。

**判讀限制**　單憑帳面折價無法確定實際被迫出售規模。

延伸查閱　[聯準會｜矽谷銀行檢討](https://www.federalreserve.gov/publications/2023-April-SVB-Executive-Summary.htm) · [英格蘭銀行｜2022 年金融穩定報告](https://www.bankofengland.co.uk/financial-stability-report/2022/december-2022)

<a id="note-collateral_chain"></a>

## 多個借貸池共用抵押品時，清算怎麼連鎖？

**待驗證假說** · [回導讀](paths.md#path-stress_audit)

對同一跌幅同步重估各池健康係數，將新進入清算區間的數量分批統計。

> 教學算例｜兩池初始係數 1.1 與 1.3，若抵押品跌 15% 且債務不變，變為 0.935 與 1.105。

**核對方式**　再分開檢查實際可清算比例與可承接量。

**判讀限制**　跌破門檻不表示全部抵押品已被賣出。

延伸查閱　[FSB｜去中心化金融的風險](https://www.fsb.org/2023/02/the-financial-stability-risks-of-decentralised-finance/) · [Aave 健康因子與清算](https://aave.com/help/borrowing/liquidations)

<a id="note-tail_mean"></a>

## 最差一成損失的平均有何用處？

**定義與計算** · [回導讀](paths.md#path-stress_audit)

排序同期間損失，依事前約定取最差一成平均，和分位門檻分開報告。

> 教學算例｜20 個等權情境最差兩筆損失 12 與 30，這兩筆的平均損失為 21。

**核對方式**　樣本數不能整除時先指定邊界權重。

**判讀限制**　少量情境的樣本均值不是尾端損失上限。

延伸查閱　[巴塞爾委員會｜尾端風險諮詢文件](https://www.bis.org/publications/201412-consultation-fundamental-review-trading-book-outstanding-issues.pdf#page=23) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

<a id="note-reverse_stress"></a>

## 反向壓力測試怎麼找出失去支付能力的條件？

**待驗證假說** · [回導讀](paths.md#path-stress_audit)

先固定不可低於的現金需求，反求單一資產跌到何處將耗盡緩衝。

> 教學算例｜可用現金 20、可賣資產 100，需付 95，忽略摩擦時資產跌 25% 剛好打平。

**核對方式**　再加入折價與到帳延遲重算。

**判讀限制**　找到臨界跌幅不能推算發生機率。

延伸查閱　[巴塞爾委員會｜尾端風險諮詢文件](https://www.bis.org/publications/201412-consultation-fundamental-review-trading-book-outstanding-issues.pdf#page=23) · [穩定幣與擠兌風險](https://www.bis.org/publications/working-paper-1164-public-information-and-stablecoin-runs)

<a id="note-compound_shock"></a>

## 價格下跌與流動性折價一起來，損失能直接相加嗎？

**待驗證假說** · [回導讀](paths.md#path-stress_audit)

先重估剩餘資產，再對可賣部分施加變現折價，按現金需求評估缺口。

> 教學算例｜原值 100，跌 20% 後再折價 15%，只得 68，合計損失 32%。

**核對方式**　檢查市價是否已反映同一流動性折價。

**判讀限制**　重複計入同一衝擊會誇大情境損失。

延伸查閱　[BIS｜2020 年 3 月槓桿與追繳](https://www.bis.org/publications/bulletin-2-leverage-and-margin-spirals-fixed-income-markets-during-covid-19-crisis) · [穩定幣與擠兌風險](https://www.bis.org/publications/working-paper-1164-public-information-and-stablecoin-runs)

<a id="note-jump_rv"></a>

## 實現變異（Realized variance）

**定義與計算** · [回導讀](paths.md#path-jump_tail)

將連續等距的對數報酬平方相加，保留取樣頻率和報酬單位。

> 計算示例｜三段報酬為1、−2、3基點，實現變異14平方基點。

**核對方式**　比較逐筆、秒級與分鐘級的估值。

**判讀限制**　買賣價彈跳可使高頻估值偏大。

延伸查閱　[Barndorff-Nielsen 與 Shephard｜雙冪變異與跳躍](https://doi.org/10.1093/jjfinec/nbh001) · [SEC｜成交品質的比較基準](https://www.sec.gov/rules-regulations/staff-guidance/trading-markets-frequently-asked-questions/frequently-asked-questions-rule-605-regulation-nms)

<a id="note-jump_bv"></a>

## 雙冪變異（Bipower variation）

**定義與計算** · [回導讀](paths.md#path-jump_tail)

採未做小樣本修正的定義，將相鄰絕對報酬乘積加總再乘π÷2。

> 計算示例｜報酬為1、−2、3基點，相鄰乘積和8，雙冪變異約12.57平方基點。

**核對方式**　記錄有無乘以樣本數與相鄰對數之比。

**判讀限制**　相鄰兩段同時跳價會污染連續變異估計。

延伸查閱　[Barndorff-Nielsen 與 Shephard｜雙冪變異與跳躍](https://doi.org/10.1093/jjfinec/nbh001) · [OIC 波動率與選擇權價格](https://www.optionseducation.org/advancedconcepts/volatility-the-greeks)

<a id="note-jump_share"></a>

## 跳躍變異占比（Jump share）

**定義與計算** · [回導讀](paths.md#path-jump_tail)

以實現變異減雙冪變異，負值截為零，再除以正的實現變異。

> 計算示例｜實現變異80、雙冪變異50，估計跳躍占37.5%。

**核對方式**　同列未截斷差值及取樣密度。

**判讀限制**　正差值本身沒有顯著性保證，零變異時比例未定義。

延伸查閱　[Barndorff-Nielsen 與 Shephard｜雙冪變異與跳躍](https://doi.org/10.1093/jjfinec/nbh001) · [Arnott 等｜回測研究流程](https://people.duke.edu/~charvey/Research/Published_Papers/G138_A_backtesting_protocol.pdf#page=2)

<a id="note-jump_gap"></a>

## 中價跳躍與成交跳躍（Midquote check）

**定義與計算** · [回導讀](paths.md#path-jump_tail)

以同時間的買賣中價變化對照最後成交價差異。

> 計算示例｜買99賣101維持不變，成交從99跳至101，中價變化0，成交變化2。

**核對方式**　確認兩次成交均有當時有效的雙邊報價。

**判讀限制**　單側報價失效時中價不能作可靠基準。

延伸查閱　[SEC｜成交品質的比較基準](https://www.sec.gov/rules-regulations/staff-guidance/trading-markets-frequently-asked-questions/frequently-asked-questions-rule-605-regulation-nms) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)

<a id="note-jump_garch"></a>

## 波動持續性（GARCH persistence）

**定義與計算** · [回導讀](paths.md#path-jump_tail)

標準GARCH一階模型用常數、前期殘差平方及前期變異加權預測下一期變異。

> 計算示例｜常數0.1，衝擊係數0.15，持續係數0.8，殘差平方9、前期變異4，預測4.65。

**核對方式**　核對兩係數和0.95與有限長期變異條件。

**判讀限制**　兩係數和達1時不能使用一般有限無條件變異公式。

延伸查閱　[Bollerslev｜廣義自迴歸條件異質變異](https://doi.org/10.1016/0304-4076%2886%2990063-1) · [預測殘差診斷](https://otexts.com/fpp3/diagnostics.html)

<a id="note-jump_cluster"></a>

## 超限事件去叢集（Runs declustering）

**定義與計算** · [回導讀](paths.md#path-jump_tail)

事先規定至少連續幾期未超限才分成兩次事件，每群保留峰值。

> 計算示例｜要求連續兩期未超限，超限出現在第1、3、7期，合併後共2群。

**核對方式**　改變間隔後比較群數及峰值分布。

**判讀限制**　去叢集不能保證留下的峰值彼此獨立。

延伸查閱　[SciPy｜廣義帕累托分布](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.genpareto.html) · [區塊重抽樣](https://otexts.com/fpp3/bootstrap.html)

<a id="note-jump_gpd"></a>

## 門檻超額分布（Peaks over threshold）

**定義與計算** · [回導讀](paths.md#path-jump_tail)

將損失超過門檻的部分建模。廣義帕累托形狀為零時，條件尾機率為指數衰減。

> 計算示例｜門檻5%，尺度2個百分點，已超限後再多損失2個百分點的機率約36.79%。

**核對方式**　以原始超限比例乘條件機率才得全樣本尾率。

**判讀限制**　極高門檻可能只剩少量尾端資料可估。

延伸查閱　[SciPy｜廣義帕累托分布](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.genpareto.html) · [巴塞爾委員會｜尾端風險諮詢文件](https://www.bis.org/publications/201412-consultation-fundamental-review-trading-book-outstanding-issues.pdf#page=23)

<a id="note-jump_es"></a>

## 尾端平均的存在條件（GPD mean excess）

**定義與計算** · [回導讀](paths.md#path-jump_tail)

廣義帕累托形狀ξ小於1時，平均超額為尺度除以1−ξ。

> 計算示例｜尺度3、形狀0.25，平均超額4，門檻10時條件平均損失14。

**核對方式**　同時報告形狀估計的不確定區間。

**判讀限制**　形狀達1時，該模型沒有有限平均超額。

延伸查閱　[SciPy｜廣義帕累托分布](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.genpareto.html) · [巴塞爾委員會｜尾端風險諮詢文件](https://www.bis.org/publications/201412-consultation-fundamental-review-trading-book-outstanding-issues.pdf#page=23)

<a id="note-jump_joint"></a>

## 下尾相依（Lower tail dependence）

**定義與計算** · [回導讀](paths.md#path-jump_tail)

以各資產自己的低分位數界定尾端，計算甲落尾時乙同時落尾的比例。

> 計算示例｜甲有40次低尾觀察，乙同步落尾14次，有限門檻條件比例35%。

**核對方式**　逐步降低分位數並列有效事件數。

**判讀限制**　單一門檻的比例不能當作極限尾相依係數。

延伸查閱　[statsmodels｜t Copula 尾部相依](https://www.statsmodels.org/stable/generated/statsmodels.distributions.copula.api.StudentTCopula.dependence_tail.html) · [區塊重抽樣](https://otexts.com/fpp3/bootstrap.html)

<a id="note-jump_void"></a>

## 流動性真空（Liquidity vacuum）

**定義與計算** · [回導讀](paths.md#path-jump_tail)

在同側有效報價中找相鄰非空檔的最大價格間距，除以最小跳動。

> 計算示例｜買價100、99.9、99.3，跳動0.1，最大間距6格，中間空5格。

**核對方式**　核對訂單簿是否逐檔或經過價格聚合。

**判讀限制**　訂閱檔數受限時，最深可見檔外的空間未知。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [Coinbase 商品交易單位](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-single-product)

<a id="note-jump_flash"></a>

## 閃崩修復時間（Flash recovery）

**定義與計算** · [回導讀](paths.md#path-jump_tail)

美國 SEC 與 CFTC 對 2010 年 5 月 6 日閃崩的報告可供比對市場與個別商品的復原差異。從低點起算至首次回補指定跌幅比例的時間，未達標保留截尾狀態。

> 計算示例｜由100跌到80，回補九成的價位為98，低點後第45秒首次達到就記45秒。

**核對方式**　將首次觸及與連續維持分開記錄。

**判讀限制**　單一錯價回報足以製造虛假的快速修復。

延伸查閱　[美國 SEC 與 CFTC 的 2010 年閃崩調查](https://www.sec.gov/files/marketevents-report.pdf) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)

<a id="note-jump_chain"></a>

## 連鎖清算與跨場時間窗（Cascade timing）

**待驗證假說** · [回導讀](paths.md#path-jump_tail)

按來源時間排列急跌、強制成交及深度抽離，記錄事件的時間精度。

> 計算示例｜清算回報精度1秒，兩場顯示相差300毫秒，無法可靠判定先後。

**核對方式**　對齊不同市場的回報節流和聚合規則。

**判讀限制**　觀測到同步清算不足以識別最早觸發原因。

延伸查閱　[清算方向與資料覆蓋](../../docs/LIQUIDATION_QUALITY_CONTEXT_V0_1.md) · [派網強制平倉機制](https://www.pionex.com/blog/zh/%E5%BC%B7%E5%88%B6%E5%B9%B3%E5%80%89/)

<a id="note-oracle_age"></a>

## 預言機報價年齡（Oracle age）

**定義與計算** · [回導讀](paths.md#path-defi_data)

以評估區塊的時間戳減報價更新時間，對照該饋送的更新政策。

> 計算示例｜區塊時間10000秒，更新時間9700秒，報價年齡300秒。

**核對方式**　檢查更新時間非零且未晚於觀察區塊。

**判讀限制**　剛讀到合約不代表底層價格剛更新。

延伸查閱　[Chainlink｜資料饋送 API](https://docs.chain.link/data-feeds/api-reference) · [Chainlink｜資料使用責任](https://docs.chain.link/data-feeds/developer-responsibilities)

<a id="note-oracle_trigger"></a>

## 心跳與偏離觸發（Heartbeat and deviation）

**定義與計算** · [回導讀](paths.md#path-defi_data)

分開最大例行更新間隔與價格相對上次發布值的偏離條件。

> 計算示例｜上次100，參考價100.8，偏離0.8%，假設門檻1%，尚未跨越。

**核對方式**　查饋送文件及鏈上最新一輪更新。

**判讀限制**　尚未達到偏離門檻不保證傳輸服務正常。

延伸查閱　[Chainlink｜資料使用責任](https://docs.chain.link/data-feeds/developer-responsibilities) · [Chainlink｜資料饋送 API](https://docs.chain.link/data-feeds/api-reference)

<a id="note-oracle_scale"></a>

## 報價精度與倒數（Feed decimals）

**定義與計算** · [回導讀](paths.md#path-defi_data)

以回傳整數除以10的精度次方，依基礎幣及計價幣方向決定是否取倒數。

> 計算示例｜原值250000000，精度8，價格2.5，反向匯率0.4。

**核對方式**　對照饋送描述與報價資產的代幣精度。

**判讀限制**　零或負報價不適合正價格資產的倒數換算。

延伸查閱　[Chainlink｜資料饋送 API](https://docs.chain.link/data-feeds/api-reference) · [ERC-20 代幣標準](https://eips.ethereum.org/EIPS/eip-20)

<a id="note-oracle_cross"></a>

## 合成匯率的時差（Cross rate skew）

**定義與計算** · [回導讀](paths.md#path-defi_data)

兩資產各自對美元報價相除得到交叉價，同時列出兩次更新的時間差。

> 計算示例｜甲2000美元、乙100美元，換算20乙，更新相隔90秒。

**核對方式**　比較直接交叉市場在共同時點的價格。

**判讀限制**　急變時異步組合可能從未在市場同時成立。

延伸查閱　[Chainlink｜資料饋送 API](https://docs.chain.link/data-feeds/api-reference) · [外部資料可用時間](../../docs/EXTERNAL_MARKET_CONTEXT_V0_1.md)

<a id="note-seq_down"></a>

## L2 排序器中斷（Sequencer downtime）

**定義與計算** · [回導讀](paths.md#path-defi_data)

依可用性饋送的狀態碼辨識中斷，以起始時間和恢復時間計量停機長度。

> 計算示例｜狀態1自第500秒持續至第860秒，該次中斷360秒。

**核對方式**　確認目標鏈、饋送地址及初始化狀態。

**判讀限制**　排序器停止不代表鏈外參考市場也停止變化。

延伸查閱　[Chainlink｜L2 排序器可用性](https://docs.chain.link/data-feeds/l2-sequencer-feeds) · [Chainlink｜資料使用責任](https://docs.chain.link/data-feeds/developer-responsibilities)

<a id="note-seq_grace"></a>

## 恢復寬限期（Grace period）

**定義與計算** · [回導讀](paths.md#path-defi_data)

狀態恢復後，以區塊時間扣除本輪狀態開始時間，另查價格資料是否追上。

> 計算示例｜恢復後已過240秒，假設寬限600秒，尚餘360秒。

**核對方式**　剔除尚未初始化的起始時間。

**判讀限制**　寬限結束仍需獨立確認價格有效性。

延伸查閱　[Chainlink｜L2 排序器可用性](https://docs.chain.link/data-feeds/l2-sequencer-feeds) · [Chainlink｜資料饋送 API](https://docs.chain.link/data-feeds/api-reference)

<a id="note-seq_backlog"></a>

## 恢復積壓與清算估值（Backlog risk）

**定義與計算** · [回導讀](paths.md#path-defi_data)

以停機前後同一債務量和清算折算率重估抵押覆蓋，隔離報價跳變。

> 計算示例｜抵押價值150跌到110，折算率80%，債務100，健康因子由1.20降到0.88。

**核對方式**　核對恢復期利息和額外擔保品變化。

**判讀限制**　健康因子跨界不等於鏈上已完成清算。

延伸查閱　[Chainlink｜L2 排序器可用性](https://docs.chain.link/data-feeds/l2-sequencer-feeds) · [Aave 健康因子與清算](https://aave.com/help/borrowing/liquidations)

<a id="note-lst_parity"></a>

## 流動質押憑證的雙層折價（LST discount）

**定義與計算** · [回導讀](paths.md#path-defi_data)

把封裝層相對質押代幣的折價和質押代幣相對原生幣的折價分開，將兩層剩餘價值比例連乘。

> 計算示例｜按封裝換算率還原後，封裝層折價2%，質押層折價3%，合計折價為1−0.98×0.97＝4.94%。

**核對方式**　同時記錄每份憑證可換的質押單位數，防止重複計入累積獎勵。

**判讀限制**　帳面換算率沒有承諾立即按該價格贖回。

延伸查閱　[Lido｜封裝質押憑證換算](https://docs.lido.fi/contracts/wsteth/) · [Lido｜提款佇列與請領](https://docs.lido.fi/contracts/withdrawal-queue-erc721/)

<a id="note-lst_queue"></a>

## 提款佇列吞吐（Withdrawal throughput）

**定義與計算** · [回導讀](paths.md#path-defi_data)

以排在前方的待處理數量除以假設每日可完成量，估計固定速度下的排隊時間。

> 計算示例｜前方24000單位，每日完成3000，估計等待8日。

**核對方式**　用近期不同處理速度給出等待範圍。

**判讀限制**　協議暫停或分批結算會使固定速度估計失效。

延伸查閱　[Lido｜提款佇列與請領](https://docs.lido.fi/contracts/withdrawal-queue-erc721/) · [Ethereum｜質押與報酬](https://ethereum.org/staking/)

<a id="note-lst_final"></a>

## 提款完成與可支配餘額（Finalization）

**定義與計算** · [回導讀](paths.md#path-defi_data)

按請求量分為等待、已確定未領取及已領取，另列確認後可領的實際金額。

> 計算示例｜申請100，60已確定，其中25已領，原請求口徑下仍待領35、待確定40。

**核對方式**　用請求識別碼核對確定及請領事件。

**判讀限制**　確定後可領金額可能與原請求面額不同。

延伸查閱　[Lido｜提款佇列與請領](https://docs.lido.fi/contracts/withdrawal-queue-erc721/) · [以太坊交易欄位](https://ethereum.org/developers/docs/transactions/)

<a id="note-vault_preview"></a>

## 金庫預覽與換算差（ERC-4626）

**定義與計算** · [回導讀](paths.md#path-defi_data)

同區塊比較理論份額換算與贖回預覽，辨識費用及捨入影響。

> 計算示例｜100份換算105資產，贖回預覽103，兩者差2資產。

**核對方式**　另查最大可贖回份額及實際可用流動性。

**判讀限制**　預覽本身不保證帳戶能贖回指定數量。

延伸查閱　[ERC-4626｜代幣化金庫](https://eips.ethereum.org/EIPS/eip-4626) · [FSB｜去中心化金融的風險](https://www.fsb.org/2023/02/the-financial-stability-risks-of-decentralised-finance/)

<a id="note-vault_cap"></a>

## 金庫退出上限（Maximum redeem）

**定義與計算** · [回導讀](paths.md#path-defi_data)

以持有份額與當下可贖回上限的較小者計算可退出比例。

> 計算示例｜持有500份，上限125份，即時可退出比例25%。

**核對方式**　區分資產單位的提款上限與份額單位的贖回上限。

**判讀限制**　同一區塊不同帳戶可能適用不同限制。

延伸查閱　[ERC-4626｜代幣化金庫](https://eips.ethereum.org/EIPS/eip-4626) · [FSB｜去中心化金融的風險](https://www.fsb.org/2023/02/the-financial-stability-risks-of-decentralised-finance/)

<a id="note-mine_energy"></a>

## 礦機的純電費損益兩平點在哪裡？

**定義與計算** · [回導讀](paths.md#path-mining)

每 TH 的焦耳數乘每秒 TH 數得到瓦數。用扣除非電力變動成本後的日收入除以每日用電。

> 計算示例｜20 J/TH 乘 100 TH/s 為 2 kW，全天 48 度。可付電費 3.84 美元，臨界每度 0.08 美元。

**核對方式**　另外試算冷卻耗能、停機率與尖峰電價。

**判讀限制**　只涵蓋變動電費，無法判斷整座礦場能否回收設備投資。

延伸查閱　[劍橋大學｜比特幣用電估計方法](https://ccaf.io/cbnsi/cbeci/methodology) · [Hashrate Index｜單位算力收入](https://data.hashrateindex.com/bitcoin-compute-data/bitcoin-hashprice-index)

相關紀錄　[礦工收入與供給壓力](relations.md#relations-miner_supply)

<a id="note-heat_shift"></a>

## 換一組槓桿假設，熱區位置還穩定嗎？

**待驗證假說** · [回導讀](paths.md#path-heatmap)

固定同一批入場估值與價格格距，改變槓桿分布後比較兩組最亮區格的交集與聯集。

> 計算示例｜甲為 3、4、5 格，乙為 4、5、6 格，交集 2 格、聯集 4 格，重合度 50%。

**核對方式**　分別擾動入場時間及維持保證金，再檢查區域排序。

**判讀限制**　若兩張圖的網格邊界不同，先重分箱才可比較。

延伸查閱　[CoinGlass｜清算熱力圖的估計方式](https://www.coinglass.com/legend/indicators/liquidation-heatmap) · [Hyblock｜清算熱力圖方法](https://academy.hyblockcapital.com/tools/liquidation-levels-1) · [Bybit｜分級維持保證金](https://www.bybit.com/en/help-center/article/Maintenance-Margin-USDT-Contract)

<a id="note-heat_scale"></a>

## 清算熱度集中在單一價帶嗎？

**定義與計算** · [回導讀](paths.md#path-heatmap)

同一快照內使用可相加的原始強度計算最大價帶占比，另外報相鄰區合併後占比。

> 計算示例｜三帶強度為 20、30、50，最亮帶占 50%，與第二帶合併後為 80%。

**核對方式**　固定帶寬並核對有無跨平台重複計入同一資料流。

**判讀限制**　只有經過非線性著色的圖片時，無法由亮度加總反推金額。

延伸查閱　[Hyblock｜清算熱力圖方法](https://academy.hyblockcapital.com/tools/liquidation-levels-1) · [CoinGlass｜清算熱力圖的估計方式](https://www.coinglass.com/legend/indicators/liquidation-heatmap)

相關紀錄　[費率升高與估計清算集中](relations.md#relations-btc_map) · [清算集中與槓桿風險](relations.md#relations-btc_exposure)

<a id="note-dealer_retreat"></a>

## 怎樣區分做市報價外移和整體撤離？

**待驗證假說** · [回導讀](paths.md#path-dealer_quotes)

將固定窄帶與寬帶內的累積深度並列，觀察內側消失的數量是否移到更外層。

> 計算示例｜內側 10 基點深度由 80 降至 20，外圍含內側 50 基點總量仍為 120，外層增加 60。

**核對方式**　以相同中價基準重建兩個快照，檢查中間的成交與撤單。

**判讀限制**　只抓前五檔時，無法判斷較深價位有無新增掛量。

延伸查閱　[訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [Hummingbot｜報價刷新容許差](https://hummingbot.org/strategies/v1-strategies/strategy-configs/order-refresh-tolerance/) · [Avellaneda 與 Stoikov｜庫存風險與報價](https://math.nyu.edu/~avellane/HighFrequencyTrading.pdf)

相關紀錄　[做市庫存與深度撤離](relations.md#relations-mm_inventory)

<a id="note-meme_lock"></a>

## 流動性永久鎖定，發行人還保有哪些權限？

**定義與計算** · [回導讀](paths.md#path-meme_launch)

分開核對池子份額能否取回、費用歸誰、代幣能否增發或凍結，逐項記錄權限持有人。

> 計算示例｜池子共 100 份，鎖住 95 份，另 5 份可提取。若凍結權保留，鎖定比例仍只說明池子份額。

**核對方式**　在同一區塊查池子合約及代幣鑄造帳戶，分辨費用憑證和本金。

**判讀限制**　鎖池無法限制其他地址賣出既有代幣或更改受控權限。

延伸查閱　[Solana｜發行與凍結權限](https://solana.com/developers/docs/tokens) · [Raydium｜流動性鎖定及費用權利](https://docs.raydium.io/user-flows/burn-and-earn)

<a id="note-meme_exit"></a>

## 轉帳費和池子深度會吃掉多少退出價值？

**定義與計算** · [回導讀](paths.md#path-meme_launch)

先扣代幣轉移費，再將池子收到的淨量代入恆定乘積，與賣出前中間價估額比較。

> 計算示例｜賣 100 枚扣 2 枚，池內原有 1,000 枚與 10,000 美元，忽略池費，得 10,000×98÷1,098 約 892.53 美元。

**核對方式**　核對轉帳費上限、路由每一跳與實收餘額，另計網路費。

**判讀限制**　集中流動性越過價格區間或代幣禁止轉出時，單池公式不適用。

延伸查閱　[Solana｜轉帳費用與上限](https://solana.com/developers/docs/tokens/extensions/transfer-fees) · [Uniswap v2 交易池定價](https://docs.uniswap.org/contracts/v2/concepts/advanced-topics/pricing) · [Solana｜代幣轉移擴充](https://solana.com/developers/docs/tokens/extensions)

相關紀錄　[早期集中與退出壓力](relations.md#relations-meme_sale)

<a id="note-por_hidden"></a>

## 儲備覆蓋率能承受多少漏列負債？

**定義與計算** · [回導讀](paths.md#path-venue_solvency)

以可核實資產減已列負債作為緩衝，逐步加入尚未核定的負債並列出覆蓋區間。

> 計算示例｜資產 110、已列債務 100，若另有 15 債務，覆蓋率從 110% 降至 95.65%。

**核對方式**　確認納入法人、產品、負餘額抵銷方法和審查範圍。

**判讀限制**　假設漏列額只供壓力測試，不能當成交易所實際負債。

延伸查閱　[PCAOB｜儲備證明的限制](https://pcaobus.org/resources/information-for-investors/investor-advisories/investor-advisory-exercise-caution-with-third-party-verification-proof-of-reserve-reports) · [Glassnode｜交易所公開儲備範圍](https://research.glassnode.com/proof-of-reserves/)

相關紀錄　[2022-11-09　FTX 信用危機與資產轉出](cases.md#cases-ftx_run) · [交易所負債與提款壓力](relations.md#relations-venue_run)

<a id="note-por_pledge"></a>

## 已質押和借入的資產能全額支應提領嗎？

**定義與計算** · [回導讀](paths.md#path-venue_solvency)

從同幣種可見資產扣除不可動用的質押及到期須返還的臨時借入，先剔除兩者重疊額。

> 計算示例｜可見 120 枚，受限 30、須返還 20、重疊 5，短期可支用上限為 75 枚。

**核對方式**　核對權利順位、解押日期及借款是否已算入同一筆應付。

**判讀限制**　若無借款合約，只能報不同假設下的可用額。

延伸查閱　[PCAOB｜儲備證明的限制](https://pcaobus.org/resources/information-for-investors/investor-advisories/investor-advisory-exercise-caution-with-third-party-verification-proof-of-reserve-reports) · [ESMA｜加密資產保管及客戶紀錄](https://www.esma.europa.eu/publications-and-data/interactive-single-rulebook/mica/article-75-providing-custody-and)

<a id="note-queue_censor"></a>

## 只看完成的提款，會低估多少延遲？

**待驗證假說** · [回導讀](paths.md#path-venue_solvency)

用相同申請時間群組，將截止時仍等待者列為右設限，分開平台審核、廣播與鏈上確認。

> 計算示例｜10 筆均已觀察滿 1 小時，6 筆在 10 分內完成，4 筆仍未廣播，至少 40% 等滿 1 小時。

**核對方式**　對照同鏈其他平台確認時間，區分維護公告與未說明停滯。

**判讀限制**　只有自願回報的個案時，無法估計全站延遲比例。

延伸查閱　[Kraken｜提領狀態定義](https://support.kraken.com/articles/360000382543-what-does-the-status-of-my-deposit-or-withdrawal-mean-) · [PCAOB｜儲備證明的限制](https://pcaobus.org/resources/information-for-investors/investor-advisories/investor-advisory-exercise-caution-with-third-party-verification-proof-of-reserve-reports)

相關紀錄　[2022-11-09　FTX 信用危機與資產轉出](cases.md#cases-ftx_run) · [2025-02-21　Bybit 冷錢包遭竊約 15 億美元](cases.md#cases-bybit_theft) · [交易所負債與提款壓力](relations.md#relations-venue_run)

<a id="note-abuse_cash"></a>

## 疑似拉高出貨後，發起者真的獲利了嗎？

**待驗證假說** · [回導讀](paths.md#path-abuse_review)

按可識別群組合併兌現收入、外部投入、推廣與鏈上成本，另列未售持幣及未識別地址。

> 計算示例｜流回 100 單位，外部投入 85、費用 9、已查明推廣費 8，淨現金為負 2。

**核對方式**　排除內部轉帳並以同一計價資產重估，分列未知成本。

**判讀限制**　缺少場外交易與地址控制證據時，觀測淨額無法代表完整利得。

延伸查閱　[Chainalysis｜可疑代幣的篩選限制](https://www.chainalysis.com/blog/crypto-crime-2024-pump-and-dump/) · [Chainalysis｜新代幣流動性及可疑交易研究](https://www.chainalysis.com/blog/crypto-market-manipulation-wash-trading-pump-and-dump-2025/) · [Xu 與 Livshits｜加密資產拉抬出貨研究](https://www.usenix.org/conference/usenixsecurity19/presentation/xu-jiahua)

<a id="note-dealer_gamma"></a>

## 標的上漲 1% 時，整批 Gamma 曝險怎麼估？

**定義與計算** · [回導讀](paths.md#path-options_surface)

在線性單位下，把有號口數乘合約乘數、每元 Gamma 與價格變動，得到 Delta 單位變化，再乘現價。

> 計算示例｜現價 200、乘數 1、100 口同向、Gamma 0.02，漲 2 元使 Delta 約變 4 單位，按原價折算 800 元。

**核對方式**　分別假設淨多與淨空列出正負結果，確認 Gamma 的價格單位。

**判讀限制**　大幅跳動或接近到期會改變 Gamma，公開口數也未提供淨方向。

延伸查閱　[OIC Gamma 定義](https://www.optionseducation.org/advancedconcepts/gamma) · [CME｜履約價別波動率與敏感度](https://www.cmegroup.com/articles/2025/unlocking-volatility-trading-with-strike-level-greeks.html)

相關紀錄　[到期曝險與交割](relations.md#relations-expiry)

<a id="note-surface_vega"></a>

## 相同口數的跨期部位能抵銷波動風險嗎？

**定義與計算** · [回導讀](paths.md#path-options_surface)

先把 Vega 統一為隱含波動率變動一個百分點的金額，再分到期日加總帶符號的變化。

> 計算示例｜近月每點正 30、遠月每點負 50，近月升 2 點、遠月升 1 點，合計約增 10 元。

**核對方式**　分開平行移動與曲線扭轉情境，用重新估值核對一階近似。

**判讀限制**　若資料以波動率變動 1.0 報價，須先換算，否則會差百倍。

延伸查閱　[OIC 選擇權敏感度](https://www.optionseducation.org/advancedconcepts/understanding-options-greeks) · [CME｜履約價別波動率與敏感度](https://www.cmegroup.com/articles/2025/unlocking-volatility-trading-with-strike-level-greeks.html)

<a id="note-wallet_bags"></a>

## 已實現高勝率會不會掩蓋未售庫存？

**定義與計算** · [回導讀](paths.md#path-wallet_follow)

在同一觀測日把已實現損益加上剩餘庫存按可成交深度重估的損益，再減尚未計入的退出費。

> 計算示例｜已實現賺 40、剩餘成本 100、整批可賣 55、另付 3，合計虧 8。

**核對方式**　未售與無報價部位各列一欄，與只看已售交易的排名並排。

**判讀限制**　可成交深度若來自不同時點，加總可能高估實收。

延伸查閱　[Nansen｜錢包損益資料定義](https://docs.nansen.ai/api/profiler/address-pnl-and-trade-performance) · [Nansen｜錢包標籤與篩選](https://docs.nansen.ai/api/smart-money) · [委託流與價格衝擊研究](https://arxiv.org/abs/1011.6402)

<a id="note-isolation_cap"></a>

## 隔離資產尚有多少借款空間？

**定義與計算** · [回導讀](paths.md#path-defi_network)

將隔離模式剩餘債務額度、帳戶抵押能力與可借資產的剩餘上限換成同幣值後取小。

> 計算示例｜隔離額度剩 12 萬、借款上限餘 9 萬、帳戶可借 15 萬，三者共同上限 9 萬。

**核對方式**　再查允許借入的幣種、池內可用流動性與價格精度。

**判讀限制**　池子凍結、幣種不符合條件或現金不足時，理論額度不可用。

延伸查閱　[Aave｜隔離模式及債務上限](https://aave.com/help/supplying/isolation-mode) · [Aave｜V3 借款及供給限制](https://aave.com/docs/aave-v3/overview)

<a id="note-oracle_common"></a>

## 兩個協議共用報價來源時，風險有多集中？

**定義與計算** · [回導讀](paths.md#path-defi_network)

把底層價格來源、備援條件和使用協議逐層對照，以唯一經濟部位估算同時受錯價影響的名目額。

> 計算示例｜甲曝險 60、乙 50，乙含甲憑證 20，兩者依賴同一價格，去重後合計 90。

**核對方式**　核對抵押憑證兌換率、價格更新時間及備援是否真獨立。

**判讀限制**　共同依賴金額只是情境曝險，未必全部產生清算損失。

延伸查閱　[Chainlink｜資料饋送 API](https://docs.chain.link/data-feeds/api-reference) · [FSB｜去中心化金融的風險](https://www.fsb.org/2023/02/the-financial-stability-risks-of-decentralised-finance/) · [BIS｜去中心化市場的系統性風險](https://www.bis.org/publications/working-paper-1062-systemic-fragility-decentralised-markets)

相關紀錄　[共用報價與連鎖清算](relations.md#relations-cascade)

<a id="note-liquidator_net"></a>

## 有清算獎勵為何仍可能出現壞帳？

**待驗證假說** · [回導讀](paths.md#path-defi_network)

估計可取得的抵押品變現值，扣償債額、滑價與網路成本，再看延遲期間的抵押缺口。

> 計算示例｜代償 100 可得帳面 105，變現折損 4、網路費 2，淨額 −1。若無人清算且抵押跌至 95，毛缺口 5。

**核對方式**　重算協議分成、單次可清算比例和其他可用深度。

**判讀限制**　帳面負誘因不表示沒有人能以更低成本完成清算。

延伸查閱　[Aave 健康因子與清算](https://aave.com/help/borrowing/liquidations) · [BIS｜去中心化市場的系統性風險](https://www.bis.org/publications/working-paper-1062-systemic-fragility-decentralised-markets)

<a id="note-defi_fire"></a>

## 一個池子的拋售如何讓另一池跨過清算線？

**待驗證假說** · [回導讀](paths.md#path-defi_network)

先估甲池抵押品出售後的價格，僅在乙池預言機實際採用該價格後才重算其健康因子。

> 計算示例｜乙加權抵押價值 104、債務 100，若共用資產占加權價值一半且跌 10%，新健康因子為 0.988。

**核對方式**　按區塊重建出售、報價更新與清算先後，再試用其他深度情境。

**判讀限制**　若預言機取多市場中位數，單池瞬時滑價可能未傳到乙池。

延伸查閱　[BIS｜去中心化市場的系統性風險](https://www.bis.org/publications/working-paper-1062-systemic-fragility-decentralised-markets) · [Aave 健康因子與清算](https://aave.com/help/borrowing/liquidations) · [Chainlink｜資料饋送 API](https://docs.chain.link/data-feeds/api-reference)

相關紀錄　[共用報價與連鎖清算](relations.md#relations-cascade)

<a id="note-reg_tw"></a>

## 台灣的新法會改變哪些平台和穩定幣？

**定義與計算** · [回導讀](paths.md#path-regulation)

業者要取得許可才能營業，既有業者有 12 個月可以申請。穩定幣發行人要有足額準備並經會計師查核。草案把業務分成三種風險，最低資本額從新台幣 5 千萬到 2 億元，全部都做要 5 億元。

> 計算示例｜只做買賣平台要 1 億元資本和 3 千萬元保證金，合計 1.3 億元，比全業務的 6.3 億元少 5 億元。

**核對方式**　子法還是草案，施行前要重查定稿。查到的來源沒有說明海外平台能否繼續服務台灣用戶，這點要留白。

**判讀限制**　把草案數字當成定案，或自行推論某個海外平台合法或違法。

延伸查閱　[台灣九項子法草案重點｜鉅亨網](https://news.cnyes.com/news/id/6645579) · [台灣虛擬資產服務法三讀｜中央社、華視](https://news.cts.com.tw/cna/money/202606/202606303049992.html)

<a id="note-reg_us"></a>

## 美國的穩定幣規則和市場結構法案走到哪裡？

**定義與計算** · [回導讀](paths.md#path-regulation)

兩件事要分開看。穩定幣的 GENIUS 法已經立法，OCC 的最終規則在 2027 年 1 月 18 日生效。劃分主管機關的 CLARITY 法案在 2026 年 9 月 15 日的參議院程序表決以 49 比 50 沒過。

> 計算示例｜程序表決需要 60 票，只拿到 49 票，還差 11 票。

**核對方式**　查國會紀錄和主管機關公告。新一屆國會在 2027 年 1 月 3 日開始，之後的提案要用新編號追蹤。

**判讀限制**　把眾議院通過說成已經立法，或把兩部法案混成一件事。

延伸查閱　[OCC｜穩定幣發行人最終規則](https://occ.gov/news-issuances/bulletins/2026/bulletin-2026-50.html) · [CLARITY 法案進度與表決](https://defirate.com/odds/clarity-act/)

<a id="note-reg_eu"></a>

## 歐盟過渡期結束後，沒有執照的平台會怎樣？

**定義與計算** · [回導讀](paths.md#path-regulation)

歐盟的過渡期在 2026 年 7 月 1 日結束。沒有取得許可的業者要停止招收歐盟客戶，並有秩序地結束服務。持倉在這類平台時，要先查轉出期限。

> 計算示例｜平台給 30 天提領，提款審核要 5 天，鏈上確認算 1 天，最晚要在第 24 天送出申請。

**核對方式**　向主管機關的名冊查許可，不只看平台自己的說法。

**判讀限制**　把某一國的許可當成全球都適用。

延伸查閱　[ESMA｜MiCA 過渡期結束聲明](https://www.esma.europa.eu/sites/default/files/2026-06/ESMA75-113276571-1710_Public_Statement_MiCA_transitional_period_ends.pdf) · [台灣虛擬資產服務法三讀｜中央社、華視](https://news.cts.com.tw/cna/money/202606/202606303049992.html)

<a id="note-reg_perp"></a>

## 永續合約在不同地區的槓桿差多少？

**定義與計算** · [回導讀](paths.md#path-regulation)

歐盟主管機關在 2026 年 2 月 24 日提醒，永續合約多半適用差價合約的規定，包含槓桿上限與強制平倉保護。美國在 2026 年 5 月 29 日核准一檔比特幣永續合約上市。零售槓桿上限依地區而不同，媒體整理歐盟是 2 倍，美國一家平台是 10 倍。

> 計算示例｜保證金 1,000 美元，2 倍槓桿的部位是 2,000 美元，10 倍是 10,000 美元。不計維持保證金時，反向走 50% 和 10% 就會虧完。

**核對方式**　用平台現行規格表核對。法規上限和平台實際上限可能不同。

**判讀限制**　拿其他地區的槓桿上限推算派網的規則。

延伸查閱　[ESMA 永續合約聲明摘要](https://www.regulationtomorrow.com/2026/02/esma-reminds-firms-of-their-obligations-under-cfd-product-intervention-measures-amid-rising-offerings-of-perpetual-futures/) · [CFTC｜核准比特幣永續合約](https://www.cftc.gov/PressRoom/PressReleases/9240-26) · [各地永續合約規定比較](https://theindustryspread.com/us-crypto-perpetual-futures-split-uk-eu-rules-2026/)

<a id="note-trend_ladder"></a>

## 獲利後加碼，怎麼讓總風險不變大？

**定義與計算** · [回導讀](paths.md#path-uptrend)

每次加碼前，先把全部部位的停損往上移，再用新的停損重算總虧損。加碼量要小於原來的部位。

> 計算示例｜100 買 10 單位、停損 95，風險 50。漲到 110 再買 5 單位，全部停損移到 103，同時出場是賺 30 減 35，只虧 5。

**核對方式**　把跳空和滑價加進停損價再算一次。加碼後的最大虧損不可以超過第一筆原本的風險。

**判讀限制**　停損沒有先移動，或把還沒實現的獲利當成新的本金。

延伸查閱　[Catching Crypto Trends 論文](https://abarbon.com/papers/catching-crypto-trends) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

相關紀錄　[大跌時的連動與加碼](relations.md#relations-crash_bets)

<a id="note-trend_giveback"></a>

## 等量加碼會不會把獲利吐光？

**定義與計算** · [回導讀](paths.md#path-uptrend)

比較只買一次和每漲一段就買同樣數量。加碼會把平均成本拉高，所以小小的回跌就可能吃掉全部獲利。

> 計算示例｜在 100、110、120 各買 1 單位，平均成本 110。到 120 時共賺 30，跌回 110 就變成 0，只買第一筆的人還賺 10。

**核對方式**　同時畫出平均成本、停損和帳戶淨值，再決定加碼的間距。

**判讀限制**　只展示一路上漲的例子，沒有列出加碼後馬上回跌的情況。

延伸查閱　[Catching Crypto Trends 論文](https://abarbon.com/papers/catching-crypto-trends) · [九種長度趨勢做法的規則摘要](https://www.cxoadvisory.com/technical-trading/crypto-asset-trend-following-strategies/)

<a id="note-trend_vol_size"></a>

## 波動變大時，部位要縮到多少？

**定義與計算** · [回導讀](paths.md#path-uptrend)

先定好希望承受的年化波動，再除以這個幣近期的年化波動，就是部位比例。論文用 25% 當目標，並把上限設在 200%。

> 計算示例｜目標 25%，幣的年化波動 80%，部位是 31.25%。若波動只有 10%，算出來是 250%，要改用事先定好的上限。

**核對方式**　波動只用下單前的資料算。上限要自己先定，不要跟著論文用兩倍槓桿。

**判讀限制**　大跌後才重算波動，卻說當時已經降低部位。

延伸查閱　[九種長度趨勢做法的規則摘要](https://www.cxoadvisory.com/technical-trading/crypto-asset-trend-following-strategies/) · [平均真實波幅](../entries/indicator/atr.md)

相關紀錄　[九種長度合併後仍只在大漲時賺](reviews.md#reviews-rej_trend_nine)

<a id="note-grid_outside"></a>

## 合約網格跌出下緣後會發生什麼？

**定義與計算** · [回導讀](paths.md#path-grid_rules)

派網的說明寫明，價格走出區間時網格會停止掛單，但不會自動平倉。做多網格跌破下緣後，手上是全部的多單。價格回到區間內才會繼續。

> 計算示例｜做多網格買滿 1 個比特幣，平均成本 95,000，跌到 88,000 時還沒平倉就已虧 7,000 美元。

**核對方式**　開網格前先算出買滿時的平均成本、停損虧損和強制平倉價。全倉模式還會和其他部位共用保證金。

**判讀限制**　只看已配對的格子獲利，把買滿的庫存虧損放到一邊。

延伸查閱　[派網｜全倉合約網格說明](https://intercom.help/pionex/en/articles/14616323-cross-margin-futures-grids-bot) · [OKX｜合約網格常見問題](https://www.okx.com/en-au/help/futures-grid-bot-faq)

相關紀錄　[開網格條件與跌破下緣](relations.md#relations-grid_exit)

<a id="note-grid_stop"></a>

## 網格什麼時候該停？

**待驗證假說** · [回導讀](paths.md#path-grid_rules)

開之前先寫好三個停止條件：跌破下緣一格、區間時間到期、波動突然放大。停止時要一起賣掉庫存，不能只停掉掛單。

> 計算示例｜10 單位平均成本 95，在 88.2 停損虧 68。之前每格累積賺 40，整體仍虧 28。

**核對方式**　停損要用買滿的庫存算，不是用第一格算。已賺的格子獲利只能抵掉一部分。

**判讀限制**　跌破後把下緣往下移，讓網格看起來從來沒有失敗。

延伸查閱　[區間網格原研究](../../docs/CHANNEL_2140_METHODS_RESEARCH_V0_1.md) · [派網｜全倉合約網格說明](https://intercom.help/pionex/en/articles/14616323-cross-margin-futures-grids-bot)

<a id="note-unlock_receiver"></a>

## 解鎖給誰，會改變賣壓的估計嗎？

**待驗證假說** · [回導讀](paths.md#path-launch_unlock)

先分清團隊、投資人和生態基金各拿多少，再各自假設可能賣出的比例。Keyrock 的報告裡，團隊解鎖後表現最差，生態用途的平均略漲。

> 計算示例｜團隊 600 萬枚估賣 50%，投資人 300 萬枚估賣 40%，生態 100 萬枚估賣 10%，共 430 萬枚。日成交 215 萬枚時約 2 天消化。

**核對方式**　賣出比例是假設，要列出低、中、高三種情況。之後用鏈上轉入交易所的量核對。

**判讀限制**　把解鎖量全部當成賣單，或看不到接收方卻仍分類。

延伸查閱　[Keyrock｜一萬六千次代幣解鎖](https://keyrock.com/from-locked-to-liquidity-what-16000-token-unlocks-teach-us/) · [解鎖量與流通量](https://coinmarketcap.com/academy/article/coinmarketcap-adds-new-metrics-to-empower-user-decisions)

相關紀錄　[解鎖對象與消化天數](relations.md#relations-unlock_absorb)

<a id="note-stable_venue"></a>

## 只有一個平台脫鉤時，抵押品該用哪個價格？

**定義與計算** · [回導讀](paths.md#path-stablecoin_use)

2025 年 10 月 10 日，USDe 在幣安一度遠低於 1 美元，其他地方沒有同樣的跌幅。抵押品若只用單一平台的價格，會讓好的部位被清算。

> 計算示例｜抵押 1,000 枚，單一平台價 0.65，只值 650 美元，低於 700 美元債務。多個平台的中位價 0.998，值 998 美元。

**核對方式**　開倉前查平台怎麼算抵押品價格。避免把同一種幣同時當抵押品和停利工具。

**判讀限制**　把平台內的短暫價格說成穩定幣本身倒了，或反過來忽略自己就在那個平台。

延伸查閱　[CoinGecko｜2025 年 10 月 10 日急跌](https://www.coingecko.com/learn/october-10-crypto-crash-explained) · [幣安對 10 月 10 日脫鉤的說明](https://fxnewsgroup.com/forex-news/cryptocurrency/binance-issues-statement-on-recent-market-volatility/)

相關紀錄　[2025-10-10　史上最大清算與平台內脫鉤](cases.md#cases-october_cascade)

<a id="note-cal_quiet"></a>

## 大消息前後先不開新倉，划算嗎？

**待驗證假說** · [回導讀](paths.md#path-event_calendar)

消息前後買賣價差通常會變大，停損也更容易滑價。先估多付的成本，再和避開後少賺的部分比較。

> 計算示例｜部位 10,000 美元，單邊價差成本從 0.02% 變 0.10%，進場一次多付 8 美元。

**核對方式**　同樣比較沒有消息的同一時段。避開時間要先固定，不能看結果再加長。

**判讀限制**　只挑大虧的消息日來說明，沒有算避開後錯過的獲利。

延伸查閱　[聯準會決策與會議紀錄](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) · [美國 CPI 官方發布日曆](https://www.bls.gov/schedule/news_release/cpi.htm)

<a id="note-class_bets"></a>

## 十個高度連動的幣，其實等於幾個獨立部位？

**定義與計算** · [回導讀](paths.md#path-coin_classes)

用平均相關係數估算有效部位數。公式是數量除以「1 加上數量減一再乘相關係數」。

> 計算示例｜10 個同額同波動的幣，平均相關 0.8，10 除以 8.2，約等於 1.22 個獨立部位。

**核對方式**　相關係數用日報酬算，不用價格算。這個公式假設每個幣的波動和金額相同。

**判讀限制**　幣的大小和波動差很多，仍直接套用同一個平均數。

延伸查閱　[CoinDesk｜數位資產分類方法](https://downloads.coindesk.com/cd3/CDI/Digital-Asset-Classification-Standard-Methodology.pdf) · [投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md)

<a id="note-class_crash"></a>

## 平常分散得不錯，大跌時還有用嗎？

**待驗證假說** · [回導讀](paths.md#path-coin_classes)

把平常和大跌日分開算相關。若大跌時相關升高，部位上限要用大跌時的數字。

> 計算示例｜10 個幣的相關從 0.5 升到 0.9，有效部位數從 1.82 降到 1.10。

**核對方式**　大跌日的定義先固定，例如比特幣單日跌 5% 以上，並列出有幾天。

**判讀限制**　只有兩三天大跌的樣本，就下結論說相關一定會升高。

延伸查閱　[CoinGecko｜2025 年 10 月 10 日急跌](https://www.coingecko.com/learn/october-10-crypto-crash-explained) · [投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md)

相關紀錄　[2026-02-05　跌到 6 萬美元附近，原因沒有定論](cases.md#cases-february_flush) · [多空排名的獲利只來自一邊](reviews.md#reviews-rej_rank_sides) · [大跌時的連動與加碼](relations.md#relations-crash_bets)

<a id="note-scam_address"></a>

## 從轉帳紀錄複製地址，為什麼會出事？

**定義與計算** · [回導讀](paths.md#path-scam_check)

騙子會做出頭尾相同的地址，再轉一筆極小額給你，讓它出現在紀錄裡。研究在兩條鏈上兩年內找到約 2.7 億次嘗試，6,633 次得手，至少損失 8,380 萬美元。

> 計算示例｜8,380 萬美元除以 6,633 次，平均每次約損失 12,634 美元。

**核對方式**　用通訊錄或白名單，並核對完整地址。第一次先轉小額。

**判讀限制**　只核對前四碼和後四碼就當作正確。

延伸查閱　[地址投毒研究｜USENIX Security 2025](https://www.usenix.org/conference/usenixsecurity25/presentation/tsuchiya) · [Ethereum｜區塊瀏覽器欄位](https://ethereum.org/developers/docs/data-and-analytics/block-explorers/)

<a id="note-scam_daily"></a>

## 保證每天賺 1%，換成一年是多少？

**定義與計算** · [回導讀](paths.md#path-scam_check)

把宣傳的報酬換成年報酬，就能看出是否合理。保證獲利、只能找客服出金、要先付稅才能提款，都是常見警訊。

> 計算示例｜每天 1% 複利一年是 1.01 的 365 次方，約 37.78 倍，也就是賺 3,678%。

**核對方式**　查公司登記與主管機關名冊，再試一次小額提款。能提小額也不代表安全。

**判讀限制**　看到別人成功出金的截圖，就當成平台可靠的證據。

延伸查閱　[FBI 2025 年網路犯罪報告摘要](https://www.theblock.co/news/ecosystems/2026-04-12-fbi-says-crypto-related-fraud-losses-hit-record-11-4-billion-in-2025-with-seniors-bearing-the-brunt-397134) · [Chainalysis｜可疑代幣的篩選限制](https://www.chainalysis.com/blog/crypto-crime-2024-pump-and-dump/)

<a id="note-scam_recover"></a>

## 被騙後說能追回款項的人可信嗎？

**定義與計算** · [回導讀](paths.md#path-scam_check)

聲稱是律師、官員或追款公司的人可能是第二次詐騙。FBI 2025 年收到 10,516 件這類報案，損失約 14 億美元。

> 計算示例｜14 億美元除以 10,516 件，平均每件約 133,130 美元。

**核對方式**　不先付費、不給錢包的助記詞。直接向警方和平台官方管道報案。

**判讀限制**　對方知道你被騙的細節，就以為他是官方人員。

延伸查閱　[FBI 2025 年網路犯罪報告摘要](https://www.theblock.co/news/ecosystems/2026-04-12-fbi-says-crypto-related-fraud-losses-hit-record-11-4-billion-in-2025-with-seniors-bearing-the-brunt-397134) · [Chainalysis｜可疑代幣的篩選限制](https://www.chainalysis.com/blog/crypto-crime-2024-pump-and-dump/)

<a id="note-habit_time_stop"></a>

## 假突破的單子拖太久，要不要先出場？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

CryptoCred 認為這類單子應該很快反轉，拖太久就表示看法可能錯了。先固定幾根 K 線內要有反應，到時間沒有就出場。

> 計算示例｜10 筆中 6 筆在 5 根內賺 1.2 倍風險，其他 4 筆抱到最後各虧 0.6 倍，共賺 4.8 倍。4 筆改在第 5 根各虧 0.2 倍出場，共賺 6.4 倍。

**核對方式**　同時比較不設時間停損、換成 3 根和 8 根的結果。根數在看資料前就固定。

**判讀限制**　看完結果才挑剛好最好的根數，或把後來會賺的單子也算成應該提早走。

延伸查閱　[CryptoCred｜交易管理影片 2020](https://www.youtube.com/watch?v=_ndAoizXy64) · [CryptoCred｜乾淨的兩次穿越 2019](https://www.youtube.com/watch?v=owF4u48hUKI)

<a id="note-habit_exit_regime"></a>

## 趨勢盤和盤整盤該用同一種出場嗎？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

CryptoCred 在趨勢用移動停損，在盤整用固定目標。他也不會自動把停損移到成本價，因為價格常回頭碰重要價位。

> 計算示例｜100 進場、95 停損。趨勢漲到 130，移動停損 122 出場賺 4.4 倍風險，固定目標 110 只賺 2 倍。盤整漲到 110 又回到 100，固定目標賺 2 倍，移動停損可能是 0。

**核對方式**　行情要在進場前就分好。另外比較移到成本價和不移的差別。

**判讀限制**　出場後才決定這次是趨勢還是盤整。

延伸查閱　[CryptoCred｜交易管理影片 2020](https://www.youtube.com/watch?v=_ndAoizXy64) · [平均趨向指標](../entries/indicator/adx.md)

<a id="note-habit_weekend"></a>

## 虧損的部位不過週末，在全年無休的幣圈怎麼用？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

Peter Brandt 星期五收盤還在虧就出場，2025 年又補充連續兩天虧損也先砍，而且獲利後不加碼。幣圈沒有休市，只能改成固定時間檢查。

> 計算示例｜20 筆在檢查時各虧 0.4 倍風險，全部出場共虧 8 倍。若續抱，12 筆各虧 1 倍、8 筆各賺 0.5 倍，同樣共虧 8 倍。

**核對方式**　先確認檢查時間是不是剛好碰到交易清淡。和停損價不變的版本比較。

**判讀限制**　把期貨市場的週末跳空直接套到沒有休市的幣圈。

延伸查閱　[Peter Brandt｜短句整理 2021](https://www.peterlbrandt.com/evergreen-280-characters-less/) · [Peter Brandt｜三日移動停損問答](https://peterlbrandt.com/wp-content/uploads/2016/03/3-Day-Trailing-Stop-Rule-3DTSR.pdf)

<a id="note-habit_two_hands"></a>

## 八成做長線、兩成做短線，有什麼代價？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

2140 的 Sam 說他把大部分資產放在大行情，小部分做震盪，再用短線淨利回補長線。上漲時會少賺，下跌時短線也補不了長線的虧損。

> 計算示例｜10,000 元中 8,000 做長線、2,000 做短線。大漲 30% 且短線賺 10%，共賺 26%。大跌 30% 且短線同樣賺 10%，仍虧 22%。

**核對方式**　和全部長抱、全部放現金比較，風險用整個帳戶算。

**判讀限制**　只報短線勝率，沒有把長線的虧損算進來。

延伸查閱　[2140 Sam｜網格教學 2021](https://www.youtube.com/watch?v=Cn3M7wfXa6s) · [派網｜全倉合約網格說明](https://intercom.help/pionex/en/articles/14616323-cross-margin-futures-grids-bot)

<a id="note-habit_scale_against"></a>

## 逆勢小量加碼，勝率高就安全嗎？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

第三方統計 AOA 的公開紀錄，說他多半在價格不利時小量加碼，勝率高，但平均虧損比平均獲利大，獲利也集中在少數日子。

> 計算示例｜100 筆有 77 筆各賺 1，23 筆各虧 3，總共賺 8。若其中 10 來自最好的兩天，拿掉後變成虧 2。

**核對方式**　看最大單日虧損和拿掉最好的幾天後的結果。加碼次數和總風險要事先封頂。

**判讀限制**　沒有下載原始紀錄重算，就把第三方統計當成已經核對的事實。

延伸查閱　[AOA 公開紀錄統計，第三方](https://economybloc.com/article/130051/) · [AOA 公開紀錄另一份統計，第三方](https://sigbtc.pro/ko/community/analysis-board/post/15375)

<a id="note-habit_net_coins"></a>

## 翻倍後賣一半，留下的「淨利幣」真的沒有風險嗎？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

2140 的 Sam 在 2024 年 3 月說，先用移動停損整筆出場，獲利達兩倍才把錢分成買回舊幣、買新幣和收回本金。2026 年 12 月改說漲兩倍以上先拿回一半，剩下的續抱。另一位受訪者的版本是虧 10% 停損、漲 75% 保本、漲 100% 賣一半。三種要分開測。

> 計算示例｜花 1,000 元買 100 枚，漲到每枚 20 元，賣 50 枚扣 0.1% 手續費收回 999 元，還差 1 元才回本。同時另有 6 個幣沒翻倍，各虧 10%，共虧 600 元，剩下的 50 枚要再賣到 601 元以上，全部加起來才賺錢。

**核對方式**　用同一批進場比較翻倍全賣、賣一半續抱、全程移動停損，沒翻倍和下架的幣都要算。一份澳洲股票測試中，漲到目標就賣掉一部分會讓回落變小，但報酬也都變低。

**判讀限制**　只看翻倍的幣，或把剩下的部位當成零成本，忽略它回跌也是虧損。

延伸查閱　[2140 Sam｜2024-03-23 直播，淨利幣段落](https://www.youtube.com/watch?v=sbkL-wHR4YU) · [2140 Sam｜2026-12-26 直播，逐字稿整理](https://youtu.be/kB3sGC6ePqI) · [分批停利測試，澳洲股票](https://enlightenedstocktrading.com/trend-following-profit-targets-do-they-work) · [Odean 處分效果研究](https://faculty.haas.berkeley.edu/odean/papers%20current%20versions/areinvestorsreluctant.pdf)

<a id="note-habit_cover_most"></a>

## 空單已經賺到大部分跌幅，還要抱最後一段嗎？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

GCR 的貼文整理提到，已經拿到預期跌幅的 70% 到 90%，就該重新考慮要不要為了剩下的一點繼續抱。內容是別人轉述。

> 計算示例｜100 放空、目標 40。跌到 52 時賺 48，已經是預期的 80%。再抱下去最多多賺 12，反彈到 70 卻會少賺 18。

**核對方式**　目標價要在進場前寫好。和固定停利、移動停損用同一批空單比較，並計入資金費。

**判讀限制**　看到反彈後才把目標改近，讓每一筆都像是賺到八成。

延伸查閱　[GCR 貼文三十則整理，轉述](https://www.techflowpost.com/en-US/article/11871) · [GCR 貼文整理，轉述](https://cryptonarratives.substack.com/p/compilation-of-the-best-gcr-nuggets)

<a id="note-habit_divergence_trim"></a>

## 指標和持倉方向相反時，先收一部分有用嗎？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

CryptoCred 在問答中說，1 小時、4 小時或日線出現和持倉相反的背離，他會先收一部分。他沒有說收多少，所以比例要自己先訂。

> 計算示例｜背離時賺 2 倍風險，先收三分之一。之後回到 1 倍出場，平均 1.33 倍，比不收的 1 倍好。若漲到 5 倍才出場，平均只有 4 倍。

**核對方式**　背離要等轉折確認後才算，確認晚了幾根就用那時的價格。大漲行情要分開統計。

**判讀限制**　用事後才看得出來的高點標記背離，再用高點的價格當成出場價。

延伸查閱　[CryptoCred｜問答 2018](https://xamanap.medium.com/q-a-with-cryptocred-bbcc680ba713) · [相對強弱指標](../entries/indicator/rsi.md)

<a id="note-habit_losing_shrink"></a>

## 連續虧損時把單筆風險調小，會改善結果嗎？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

Peter Brandt 在 2011 年說，平常一筆約冒 1% 的風險，開始虧損後會降到 0.75%、0.5%，最低到 0.25%，開始賺錢後再放大。

> 計算示例｜連虧 4 筆，固定 1% 約虧 3.94%。改成 1%、0.75%、0.5%、0.25%，約虧 2.48%。之後第一筆賺 3 倍風險，固定的賺回 3%，縮小的只賺回 0.75%。

**核對方式**　虧損會縮小，但賺回來也變慢。用整個帳戶的淨值和最大回落比較，不看勝率。什麼時候放大也要先寫好。

**判讀限制**　只看連虧那一段，沒有算之後少賺的部分。

延伸查閱　[Peter Brandt｜訪談 2011](https://www.peterlbrandt.com/wp-content/uploads/2017/05/03.16.2011-Mercenary-Traders-Interview-With-a-Trading-Legend-Pts-1-8.pdf) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

<a id="note-habit_extreme_basis"></a>

## 只在溢價極端時才收租，會比一直做好嗎？

**待驗證假說** · [回導讀](paths.md#path-trade_habits)

BitMEX 約 2017 年的文章提到，可以在市場極度緊張時建立收租部位，等溢價恢復正常就平倉，不必抱到到期。文章沒有標作者，也不是明確的門檻規則。

> 計算示例｜剩 30 天的期貨年化溢價 100%，價差約 8.22%。10 天後溢價降到 20%，剩 20 天的價差約 1.10%，扣成本前約賺 7.12%。

**核對方式**　專案測過挑時機做資金費率對沖，輸給一直對沖。新差別只有極端才做，要先固定門檻並算進沒有機會的日子。

**判讀限制**　用最大溢價那一天當進場點，或忽略溢價擴大時合約那邊要補的保證金。

延伸查閱　[BitMEX｜期貨溢價的波動，約 2017 年](https://www.bitmex.com/blog/bitcoin-basis-volatility) · [資金費率資料規格](../../docs/SIMULATION_FUNDING_ADMISSION_V0_1.md)

<a id="note-ratio_ladder"></a>

## 小幣從最低點漲上來，怎麼分兩次買、分三次賣？

**待驗證假說** · [回導讀](paths.md#path-ratio_plays)

Sam 的做法是從歷史高點畫到歷史低點。0.236 以下先買一半，碰到 0.382 後回到 0.236 再買另一半。0.618、0.786、1 各賣一次，收盤連續跌破兩條線就全部賣出。

> 計算示例｜高點 1 元、低點 0.2 元，0.236 在 0.3888 元。第二筆買在這裡，停損放在低點到這條線的 0.618，也就是 0.3167 元，約虧 18.55%。

**核對方式**　他說牛市很少連續跌破兩條線，但沒有給統計，要自己數。破新低就要重畫，已經下架的幣也要算。

**判讀限制**　只挑後來漲上去的幣，或價格走完才選畫線的高低點。

延伸查閱　[2140 Sam｜2026-12-26 直播，逐字稿整理](https://youtu.be/kB3sGC6ePqI) · [費波納契回撤](../entries/indicator/fibonacci_retracement.md)

<a id="note-ratio_giveback"></a>

## 已經賺錢的部位，停損跟著 0.618 往上移好嗎？

**待驗證假說** · [回導讀](paths.md#path-ratio_plays)

Sam 從自己的成本價畫到目前最高點。原本那筆的停損放在 0.5，也就是獲利吐回一半就走。一直上漲時，停損跟著 0.618 往上移，整理後再創新高就改到 0.786。

> 計算示例｜成本 100、最高 200，0.618 在 161.8，0.5 在 150。最高到 300 時，0.618 上移到 223.6。

**核對方式**　和固定停利、ATR 移動停損用同一批進場比較。逐字稿分不出加碼和停損是不是同一次畫線，不能混用。

**判讀限制**　用最後的最高點回頭畫線，讓出場看起來剛好賣在高處。

延伸查閱　[2140 Sam｜2026-12-12 直播，逐字稿整理](https://youtu.be/ZtRNczJrVxw) · [費波納契回撤](../entries/indicator/fibonacci_retracement.md)

<a id="note-ratio_short_out"></a>

## 空單快到目標時，先出多少、留多少？

**待驗證假說** · [回導讀](paths.md#path-ratio_plays)

Sam 分兩次時，走到目標距離的 0.786 先出七到八成，到 1 全部出場。沒到 1 就反彈，再碰到 0.786 時全出。分三次時，最後兩成等價格拉回 1 才出。

> 計算示例｜100 放空、目標 80，0.786 在 84.28。先出 75%、到 80 出完，平均賺 16.79。沒到 80 就反彈而全在 84.28 出場，賺 15.72。

**核對方式**　和全部等到目標、全部在 0.786 出場用同一批空單比較。資金費和分批的手續費都要算。

**判讀限制**　看到反彈後才決定這次要分兩次還是三次。

延伸查閱　[2140 Sam｜2026-11-07 直播，逐字稿整理](https://youtu.be/wVW91TjYxr0) · [等距下跌](../entries/chart_pattern/measured_move_down.md)

<a id="note-shape_neck_stop"></a>

## 頭肩底的停損放在頸線，會不會太近？

**待驗證假說** · [回導讀](paths.md#path-ratio_plays)

Sam 多半守頸線或右肩低點。停損放在頸線，每筆虧得少，但價格常常回踩頸線，所以更容易先被掃出場。

> 計算示例｜101 買、目標 120。停損 99 時賺賠比 9.5，停損 89 時約 1.58。若勝率從 45% 掉到 10%，每筆期望值會從 0.16 倍風險降到 0.05 倍。

**核對方式**　同一批頭肩底分別用兩種停損，記錄回踩頸線後又漲上去的比例。

**判讀限制**　只比較賺賠比，沒有放進被掃出場的次數。

延伸查閱　[2140 Sam｜2026-07-04 直播，逐字稿整理](https://youtu.be/QSlATXSBsf8) · [頭肩底](../entries/chart_pattern/head_shoulders_bottom.md)
