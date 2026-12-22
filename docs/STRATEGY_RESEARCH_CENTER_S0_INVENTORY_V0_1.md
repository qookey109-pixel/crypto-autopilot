# 策略研究與資格審查 S0 盤點 V0.1

2026-12-22 台北時間 · CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER · 每月額外費用 USD 0

依據 main `47820d932422ae0ce52fa1d0c9f4676593cf7795`。本文件只記錄現況與缺口，不授予任何執行、准入、排程或發布權限。

## 結論

- 目前沒有策略取得 Paper 准入。[登錄表](../config/cloud_paper_strategy_registry_v0_1.json) 狀態為 `EMPTY_NO_ELIGIBLE_STRATEGIES`。
- 用真實歷史資料評估過的只有 ZEC 相關的三個版本，全部不合格。
- 策略庫的六個策略族都沒有驗證報告，因此是「待驗證」，不是「不合格」。
- 資格判定所需的程式與門檻大多已存在。缺的是可用的評估證據與把結果放在同一處的呈現。

## 八大方向與現有策略庫

| 規格方向 | 策略庫登記 | 狀態 |
| --- | --- | --- |
| 趨勢追蹤 | `TREND_FOLLOWING` | 待驗證 |
| 均值回歸 | `MEAN_REVERSION` | 待驗證 |
| 突破交易 | `BREAKOUT` | 待驗證 |
| 動能交易 | `MOMENTUM` | 待驗證 |
| 波動率策略 | `HIGH_VOLATILITY_TREND`、`LOW_VOLATILITY_RANGE` | 待驗證 |
| AI 混合預測 | 無 | 缺口。Core100 模型品質為 `REJECT` |
| 市場環境自適應 | 無 | 缺口。現有路由依市場狀態比對策略族，但沒有登記為獨立策略族 |
| 多模型集成 | 無 | 缺口。P2，需先有合格的單一模型 |

[研究循環](../config/strategy_research_loop_v0_1.json) 另有 `volume_flow` 候選族，不在八大方向或策略庫內。它沒有列入 `MOMENTUM` 與兩個波動率策略族。兩份清單在執行評估前需要對齊。

## 規格欄位與現有來源

| 規格需求 | 直接沿用 | 缺口 |
| --- | --- | --- |
| 資格門檻 | [Edge 驗證](../config/strategy_edge_validation_v0_1.json)、[策略族驗證](../config/strategy_family_validation_v0_1.json) | 沒有定義「研究合格」由誰、以何種紀錄核定。`FAMILY_EVIDENCE_READY_FOR_HUMAN_REVIEW` 不等於合格 |
| 評估結果 | [ZEC V0.3](../research/receipts/2026-09-21-zec-v0-3-development-completion-v0-1.json)、[ZEC V0.4](../research/receipts/2026-09-21-zec-v0-4-development-completion-v0-1.json)、[ZEC MACD V0.2](../research/receipts/2026-09-18-bitget-macd-zec-binance-vision-read-only-completion-v0-2.json) | 勝率與 Sharpe 未記錄於上述收據的候選摘要，標示為未取得 |
| 研究排序 | [Scorecard](STRATEGY_RESEARCH_SCORECARD_V0_1.md) | 只用於研究優先順序，不作為合格依據 |
| 日內基線 | [重播準備度](STRATEGY_REPLAY_READINESS_V0_1.md) | 六項進場與停損規則未定義，無法完整回測 |
| Shadow | [前瞻收集](PROSPECTIVE_SHADOW_ANALYSIS_V0_1.md)、[策略 Shadow 驗證](STRATEGY_SHADOW_VALIDATION_V0_1.md) | 登錄表為空，尚無策略進入 |
| 網站 | 既有「策略」頁與 `web/data/strategy.json` | 本次加入唯讀的資格投影，不新增網站或 workflow |

## 持續 Paper 的現況

[GitHub 模擬帳戶](GITHUB_PAPER_CONTINUOUS_V0_1.md) 已由擁有者批准並啟用。排程每 2 小時喚醒一次，實際時間可能延遲，錯過的時段不補跑。

| 條件 | 現況 |
| --- | --- |
| 帳本寫入與獨立回讀 | [執行 51005006220](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/51005006220) 寫入第 2 筆決策，由另一個 job 從全新下載讀回 |
| 決策依據 | 每筆決策保存行情、判斷過程、程式版本與設定雜湊。每天一筆另含[大盤狀態](GITHUB_PAPER_CONTINUOUS_V0_1.md#daily-market-context) |
| 自然排程 | 本文件更新時尚未觀察到自然喚醒。上述執行為手動觸發 |
| 合格策略 | 0 個。在此之前，正常結果只會是 `NO_TRADE` 或 `REVIEW_REQUIRED` |
| 模擬成交 | 未接線。需要合格策略，以及將策略轉成進場、停損與目標價的審查版本 |

Cloudflare 路線仍未啟用。

## 驗收案例對照

| 規格第 11 節情境 | 對應測試 |
| --- | --- |
| 有效行情且決策為 `NO_TRADE` | [持續帳戶](../tests/test_github_paper_continuous_v0_1.py) `test_every_decision_keeps_its_evidence` |
| 行情過期或讀取失敗 | 同上 `test_market_failure_is_recorded_and_the_account_recovers`；[行情擷取](../tests/test_cloud_paper_market_v0_1.py) `test_missing_duplicate_unclosed_and_stale_bars_rejected` |
| 舊版已准入，新版僅研究合格 | [資格投影](../tests/test_strategy_qualification_projection.py) `test_versions_share_one_strategy_and_stages_stay_separate` |
| 資料於決策後才公布 | [外部行情](../tests/test_external_market_context_v0_1.py) `test_future_evidence_fails_closed` |
| 資源權限擴大或費用未知 | 資格投影 `test_candidate_resource_is_held_until_every_check_is_settled` |
| 模型宣稱通過但沒有證據 | 資格投影 `test_claimed_confirmation_pass_never_becomes_qualified` |

## 研究資源

[資源清單](../config/strategy_research_resources_v0_1.json) 收錄規格第 10 節的八項資源。TradingAgents、Kronos mini 與 TimesFM 2.5 標為「暫停接入」。TradingAgents 的模型服務費用未知，並需要金鑰。兩個預測模型可用[公開專案免費的標準執行機器](https://docs.github.com/en/billing/concepts/product-billing/github-actions)，但下載權重與安裝套件尚未批准。其餘五項僅供參考。授權與版本於 2026-12-22 由 GitHub 儲存庫資訊取得，不代表已審查程式內容、權重或資料條款。

## 模型優先級差異

規格將 Kronos mini 與 TimesFM 2.5 都列為 P1。[候選狀態表](RESEARCH_CANDIDATE_STATUS_V0_1.md) 目前將 Kronos Mini 列為 P0、TimesFM 列為 P2。本次沿用候選狀態表，不變更排序。

## 下一步順序

1. 定義「研究合格」的核定紀錄格式，並對齊研究循環與策略庫的策略族。
2. 為一個策略族提出版本化的歷史評估授權，事前固定資料、成本、試驗上限與停止條件。
3. 觀察自然排程的實際間隔，再評估是否需要更準時的觸發方式。
