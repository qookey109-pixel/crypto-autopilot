# Crypto Autopilot 雙主線交付目標 V0.1

2026-12-15 台北時間 · CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER · 每月額外費用 USD 0

目標是讓雲端模擬帳戶能持續運作、恢復並解釋每次決策。同時建立可公平比較預測方法的研究環境。兩條線分開驗收。沿用既有工作清單、GitHub Actions、研究流程與網站。這份文件只排優先順序，不授予執行權。每次工作先解析 main 並核對 [現況](../CURRENT_STATUS.md) 與對應版本的契約、收據及執行紀錄。

## A · PAPER 優先

| 順序 | 交付與驗收方式 |
| --- | --- |
| A0 P0 營運 | 追查 [Health 49315353796](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49315353796) 的 Core100、Pages 及 Shadow 新鮮度。分開記錄排程送達、排隊、執行與資料時間。[後續 Pages](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49397914545) 三個 job 成功，保留前次失敗。先比對 #997–999、#981 和 #969 的範圍再整合。 |
| A1 P0 帳本 | [V0.2 收據](../research/receipts/2026-12-15-github-paper-once-v0-2-completion.json) 記錄兩輪 BTC_USDT_PERP 公開觀察與獨立回讀。一次性權限已消耗。以兩個 step ID 重建離線帳本，重開 store 並重播相同請求，要求零寫入、零行情請求。另驗證遠端原帳本在新 runner 的同請求重播、遺失確認、競爭與部分寫入。未知結果停止，不自動修補。 |
| A2 P0 決策及資料 | 只用已治理的 Pionex 加密永續市場。逐項檢查 4H、60M、15M 已收盤連續資料、來源、可用時間、單位、TOTAL3、BTC dominance、breadth 及持倉期間覆蓋。每項標示可用、不可用或待確認。既有持倉優先，最多五個候選。不推測成交或補值。沿用 decision_trace，保存決策版本、必要輸入、資格與拒絕理由。重播須還原同一候選與理由。 |
| A3 P0 正式受控驗收 | GitHub 是帳本候選，D1 備援尚未核准。驗證帳本隱私、可信執行身分、時間、容量、保留期與共享預算。使用 Cloudflare 前，Signal、Quality 和其他用戶端都須先預留最壞成本，包含重試、計量與索引。跨 runner 拒絕後零下游請求。未知或過期即停。每條路徑先合併獨立版本授權，再執行。 |
| A4 P0 正式循環 | 公開行情 → 機會 → 合格策略 → LONG-only 風控及組合准入 → 模擬成交或 NO_TRADE → 保存與恢復。10,000 USD 虛擬資金只初始化一次。正式環境不得使用測試策略。驗證新 runner 續跑、同 slot 零重複成交與零新增寫入。保存 SHA、run、attempt、slot、state、讀寫量與回讀證據。正向成交及停損以隔離 CI 驗證。 |
| A5 P0 排程 | A3、A4 通過後才評估既定每小時 07、22、37、52 分、單輪 10 分鐘上限。共用持久化並行鎖，不補歷史、過期即停。觀察首次自然執行與後續續跑，手動成功單列。同步 Health、Operations 與 Pages。 |

即時報價與暖機資料按需取得，在記憶體使用。只保存帳戶、成交、費用、決策所需切片、版本、防重、預算及恢復證據。研究資料獨立管理。先量測每輪、每日、每月 bytes、物件數及讀寫增長，不刪 frozen 或失敗證據。

## B · AI 研究獨立並行

| 順序 | 交付與驗收方式 |
| --- | --- |
| B0 P0 比較基準 | [#1000](https://github.com/qookey109-pixel/crypto-autopilot/pull/1000) 從合成序列、前值、移動平均與線性趨勢開始。以同一來源、時間切分、可用時間、窗口及預測距離比較。未來資料改變不得影響過去預測。另測暖機長度及指標遞迴差異。 |
| B1 P0 CPU 實驗 | 依序驗證 StatsForecast、IBM Granite TinyTimeMixer、Kronos Mini。先固定程式、權重、tokenizer、授權、來源摘要與隨機種子。限制 CPU 時間、記憶體、下載、暫存與總預算。無法證明零費用則保持未啟用。相同預測目標、樣本與截點，分開報告額外特徵優勢。 |
| B2 P1 回測 | 沿用原引擎。記錄資料涵蓋、缺失、樣本數、MAE、RMSE、方向含持平、區間覆蓋與運算成本。僅在另有回測授權時比較扣除手續費、滑價、延遲及流動性後的績效、最大回撤與風險調整報酬。限制搜尋次數，保留失敗試驗，使用按時間順序的樣本外比較。 |
| B3 P1–P2 研究循環 | 研究假設 → 版本化實驗 → 樣本外比較 → 人工資格審查 → 影子觀察及退化監控。研究記憶庫保存成功和失敗的來源、版本、原因與重現方式。研究輸出無權更改策略、風控、帳戶或交易資格。 |

## 29 個候選的採用順序

[逐項狀態與驗證條件](RESEARCH_CANDIDATE_STATUS_V0_1.md) 記錄各候選的證據與待辦事項。

所有名稱代表候選。逐項記錄用途、版本、授權、資料條款、費用、測試環境、結果及淘汰原因，通過才加入對應模組。

- **P0（6）** 帳本狀態測試 Hypothesis、防洩漏及暖機驗證 Freqtrade 方法、統計基準 StatsForecast、CPU 模型 IBM Granite TinyTimeMixer 和 Kronos Mini、歷史研究查詢 DuckDB。
- **P1（10）** 機率預測 Chronos、有限搜尋 Optuna、因子架構 Qlib、評分 LightGBM、區間校準 MAPIE、績效 QuantStats、轉折偵測 Ruptures、預測介面 skforecast、唯讀比對 CCXT、雲端快取設計 AxisFlow。
- **P2（13）** TimesFM、Kronos Small、Kronos Base、RD-Agent、VectorBT（先審 Commons Clause）、HFTBacktest、Vibe-Trading、FinBERT、Coin Metrics、DefiLlama、Binance Public Data、ConformalForecast、Dune。

補充參考包括 orderflow、MMT、Hindsight、TradingAgents、FinceptTerminal、Scrapling、Playwright、AI Resource Hub、EasyRead、Yaozi、Cloudflare Clef、Y.Algo Volume Pulse 與 VWAP Sigma Bands、韭王教材、MCP.so 及既有研究助理。只能依法取得公開資料，分開標記供應商。多 Agent 構想先拆成行情、技術、資金流、情緒、預測、資格風控、決策解釋七項職責。執行資格仍由既有規則決定。SHORT 只可作研究標籤。

## Architecture convergence (2026-12-20, planning only)

Reuse existing A/B paths rather than creating an additional service, schedule,
registry, broker or authority layer. [#1024](https://github.com/qookey109-pixel/crypto-autopilot/issues/1024)
extends B3. [#304](https://github.com/qookey109-pixel/crypto-autopilot/pull/304)
already merged the [TradingAgents Research Challenger V0.1](TRADINGAGENTS_RESEARCH_CHALLENGER_V0_1.md)
for the older upstream release 0.4.0. Reuse that adapter and Research Context;
do not infer compatibility with later upstream versions from the old schema.
Keep the supplied newer upstream source as a candidate until its exact revision,
schema, license, dependency lock, data rights and cost are independently verified.

| Priority / existing track | Convergence target | Observable acceptance |
| --- | --- | --- |
| P0 / A2 | Shared market data interface | Reuse governed snapshots with source, symbol, units, coverage and as-of timestamps. No implicit provider substitution or future data. |
| P0 / A1, A3, A4 | Account and recovery | Reuse the existing GitHub Paper candidate store; exact replay, lost acknowledgement, competition and damaged-state cases preserve committed evidence. D1/R2 is separately gated, not an automatic fallback. |
| P0 / A3, B1 | Shared cost admission | Reserve worst-case requests and compute, including retries, before an authorized operation; unknown headroom blocks execution. |
| P0 / A0, A5 | State convergence | Current Status and machine-readable Operations must distinguish dated evidence, live checks, and formally activated state. Dashboard is projection only. |
| P1 / B3 | Research orchestration | Reuse descriptive Research Context and the existing TradingAgents adapter. Seven responsibilities: market, technical, flows, sentiment, forecast, independent evidence/risk review, and explanation. Bull/bear disagreements remain research evidence, not a vote to trade. |
| P0 / B0, B1 | Model comparison interface | Reuse AI Lab and pinned CPU plans; compare identical origins and horizons, isolate richer OHLCV inputs, preserve every failed origin. |
| P1 / B3 | Research memory | Preserve experiment identity, provenance, failure records, reproducibility and review disposition; no automatic model or strategy promotion. |
| P1 / B3 | External resource inventory | Extend the existing candidate register with version, license, cost, terms, integration status and evidence; do not count references as implemented modules. |

The first bounded slice enforces the existing Challenger caller-side universe
and provider contract and strict integer timestamps; future/stale evidence,
independent publication verification and multi-role reporting are separate
review items. A payload's claim of point-in-time verification is not independent
proof. No AI result bypasses the Strategy Router, qualified strategy registry,
canonical risk engine, portfolio admission or Paper authorization. No access or
new activation authority is granted by this plan. PAPER / LIVE-PAPER only;
CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER; USD 0 additional cost.

## 網站與交付

擴充現有 Dashboard。先顯示最近一次正式循環、資料時間、下次名義排程、候選、拒絕原因、虛擬帳戶、持倉、已實現與未實現損益。未啟用、正常無交易、缺資料、超額、需檢視及故障分開呈現。未知值顯示 UNKNOWN，驗收與合成紀錄不可充當正式餘額。

依序整合首頁、模擬交易、決策中心、風控中心、系統健康、市場情報、AI Lab、策略研究室、回測中心、研究資料庫及版本設定檢視。逐批驗證 Pages build、deploy、正式桌面與手機瀏覽器。網站只投影證據。

維持 GitHub 雲端、PAPER / LIVE-PAPER ONLY。沿用既有開發節奏，不新增重複排程、獨立 MCP Server、第二套交易引擎、付費 API、GPU 或 Kronos Large。Core100 REJECT 不變。禁止實盤、holdout、source switch、自動晉升及重跑已消耗的一次性操作。
