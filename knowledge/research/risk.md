# 資金與風險管理

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [研究索引](index.json)

區分看錯一次、幾筆同向持倉及整段資產曲線的損失。數字只供驗算，不設定風險參數。

## 如何把停損距離換成可承受的部位？

先標示交易假設失效的位置。線性商品每單位預估損失為進場與停損價差的絕對值乘合約乘數，再加費用與滑價準備。將損失預算除以每單位損失，依數量步長向下取整。

> 假設損失預算 100，每單位價差損失 4、成本 0.2，步長 1。上限是 23 單位，預估風險 96.6。24 單位會變成 100.8。

**核對方式**　再受可用資金、槓桿上限、最小交易額與流動性限制。跳空可使損失超過預算，低於最小量時不可向上湊單。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [平均真實波幅](../entries/indicator/atr.md)

## 分兩批退出，整筆如何計算報酬風險比？

以最初整筆預估損失作為 1R。按各批實際數量加權，同時計入尚未退出的風險。近端目標與跟隨趨勢的移動保護可分開比較。

> 相同入場與初始停損下，40% 的數量在 +1.5R 退出，另外 60% 在 −0.5R 退出。未扣成本的整筆結果為 0.4 × 1.5 − 0.6 × 0.5 ＝ +0.3R。

**核對方式**　第一批成交後要下修剩餘保護量。未了結的第二批不能以尚未到達的目標價入帳。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [吊燈停損](../entries/indicator/chandelier_exit.md) · [矩形（箱型）](../entries/chart_pattern/rectangle.md)

## 不同幣種是否其實承擔同一項風險？

按計價資產、主要市場因子、交易場所和擔保品分組。比較單筆風險合計、同向急跌和共同流動性枯竭時的資金需求。

> 三筆各預估虧 40，若同時失效，合計為 120。若三筆都額外滑價 10，壓力情境為 150，不能只保留最大一筆的 40。

**核對方式**　尚在等待的委託也可能同時成交。對沖若只能完成單邊，另外列出未抵銷的淨曝險。

延伸查閱　[投資組合限制](../../docs/PORTFOLIO_ADMISSION_V0_1.md) · [風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md)

## 資產跌了兩成，回本需要漲多少？

先扣除外部存提款的影響，並讓權益反映未平倉損益及成本。每期回撤幅度為 1 減去當期權益除以截至當時的正峰值，最大回撤取全期最大值。

> 權益從 100 升至 125，再回到 100，最大回撤為 20%。若從 100 回到 125，需要上漲 25%。

**核對方式**　同時記錄高點、低點、回到原峰值的日期。期末尚未回復就保留未回復狀態。權益降至零時不能計算有限的回本漲幅。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [策略研究索引](../../docs/STRATEGY_INDEX_V0_1.md)

## 曾經有多少浮盈或浮虧？多空的 MFE 和 MAE 怎麼算？

先固定實際持倉窗口。令 E 為成交價、H 和 L 為持倉中最高和最低。多方的最大有利變動 MFE 為 max(0,H−E)，最大不利變動 MAE 為 max(0,E−L)。空方兩式互換，皆以正數記幅度。

> 成交 100，持有期間高 107、低 96，初始風險距離 2。多方 MFE 為 3.5R、MAE 為 2R。若同窗口改看空方，依序為 2R、3.5R。這裡的 R 是量尺，未假設碰到 1R 就出場。

**核對方式**　先排除進場前與出場後的極值。只有整棒高低、無法確定先後時報上下界。分批及反向成交要切段，價格變動與帳戶費後損益分列。

延伸查閱　[持倉期間的有利與不利變動](https://il.tradingview.com/support/solutions/43000681735/) · [既有回放規則](../../src/crypto_autopilot/knowledge/rules.py) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

## 浮盈很大卻小賺出場，問題在停利嗎？

固定部位且 MFE 大於零時，用已實現的方向價差除以 MFE 表示捕捉比例。另記第一次到達指定幅度所花時間，以及高點到出場的回吐。不能把事後最大浮盈當成可成交目標。

> 一筆多方成交 100，先見 110，再以 103 離場。毛價差捕捉 30%，回吐 7。另一筆最高只有 103 也在 103 出場，捕捉 100%，兩筆毛利相同。

**核對方式**　比較原出場、固定時間出場與預先鎖定的移動停損。沿每一條路徑重播，不能只改贏家。若從未浮盈，捕捉比例留空並保留虧損。

延伸查閱　[持倉期間的有利與不利變動](https://il.tradingview.com/support/solutions/43000681735/) · [吊燈停損](../entries/indicator/chandelier_exit.md) · [既有回放規則](../../src/crypto_autopilot/knowledge/rules.py)

## 黑天鵝時跳過停損，帳面風險會差多少？

分開觸發價、首個可成交報價與實際成交均價。假設連續報價中斷、深度蒸發及相關部位同時承壓，逐項改變一個條件，再做聯合壓力測試。情境幅度不代表發生機率。

> 模擬持有 10 枚，成本 100，停損 97。若跌穿後第一個足量買價只有 89，原預想損失 30，改為 110，尚未扣費。若該檔只有 3 枚，餘量的結果仍未知。

**核對方式**　輸出原風險、已知成交損失、未成交量和最差可觀測價格。限價未成交與市價滑價分開，沒有報價時不假造平倉。

延伸查閱　[風險與部位](../../docs/RISK_POSITION_SIZING_V0_1.md) · [訂單簿與成交訊息](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [成交與委託狀態](../../docs/PAPER_FILL_ORDER_LIFECYCLE_V0_1.md)

## 報價穩定幣脫鉤，幣價上漲等於美元獲利嗎？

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
