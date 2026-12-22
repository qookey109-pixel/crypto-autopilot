# 策略研究與資格審查 S0 盤點 V0.1

2026-12-22 台北時間 · CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER · 每月額外費用 USD 0

依據 main `83d7b5ab62d4e6a5a4e7c9006334c45e3ccd4bab`。本文件只記錄現況與缺口，不授予任何執行、准入、排程或發布權限。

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
| Shadow | [前瞻收集](PROSPECTIVE_SHADOW_ANALYSIS_V0_1.md) | 尚未對應到個別策略版本 |
| 網站 | 既有「策略」頁與 `web/data/strategy.json` | 本次加入唯讀的資格投影，不新增網站或 workflow |

## 正式持續 Paper 的缺口

| 條件 | 現況 |
| --- | --- |
| 帳本寫入與獨立回讀 | [2026-12-15 收據](../research/receipts/2026-12-15-github-paper-once-v0-2-completion.json) 通過兩輪，皆為 `NO_TRADE`。一次性權限已消耗 |
| 遠端同請求重播 | 收據標示 `NOT_PERFORMED_BY_THIS_WORKFLOW` |
| 合格策略 | 0 個。在此之前，正常結果只會是 `NO_TRADE` |
| 排程 | 2026-12-13 兩次排程分別延遲約 14 小時 2 分與 14 小時 45 分，[均錯過 30 分鐘窗口](GITHUB_PAPER_MARKET_PILOT_V0_1.md)。這項證據不支持每 15 分鐘一輪的設計 |
| 執行授權 | [帳本草案](../config/github_paper_ledger_v0_1_draft.json) 的正式寫入與排程皆為 `false`，需要新的版本化授權 |

## 模型優先級差異

規格將 Kronos mini 與 TimesFM 2.5 都列為 P1。[候選狀態表](RESEARCH_CANDIDATE_STATUS_V0_1.md) 目前將 Kronos Mini 列為 P0、TimesFM 列為 P2。本次沿用候選狀態表，不變更排序。

## 下一步順序

1. 定義「研究合格」的核定紀錄格式，並對齊研究循環與策略庫的策略族。
2. 為一個策略族提出版本化的歷史評估授權，事前固定資料、成本、試驗上限與停止條件。
3. 依實測的排程延遲重新設計 Paper 執行時段，再提出版本化授權。
