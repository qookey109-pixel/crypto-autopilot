# Qookey Crypto Autopilot

全雲端的加密貨幣 AI 研究與模擬交易系統。它自己收集行情、研究策略、回測、模擬交易並記錄失敗原因。**只用虛擬資金，不下真單，每月額外費用 US$0。**

> **Current mode: PAPER / LIVE-PAPER ONLY.** Public market data and simulated accounts may be used under their versioned contracts. Private exchange APIs, real-money orders and real live trading remain closed.

網站：https://qookey109-pixel.github.io/crypto-autopilot/

## 目前的架構

2027-01-02 的狀態。之後的變動看[現況頁](CURRENT_STATUS.md)。

| 部分 | 做什麼 | 狀態 |
| --- | --- | --- |
| [共用知識庫](knowledge/README.md) | 放規則、型態、研究筆記和淘汰原因，所有分析師共用。[分類目錄](knowledge/catalog.md)可依用途、可信度或分析師查 | 使用中 |
| [七位分析師](docs/RESEARCH_SEVEN_V0_1.md) | 各自有帳戶和交易規則，互不干擾，從知識庫取用需要的知識 | 第一批三位從台灣時間 2027-01-03 08:00 開始，其餘規劃中 |
| top | 第八位。參考七位的知識與成績，依目前盤勢選擇做法，有自己的帳戶 | 規劃中 |
| [先前的分析師與研究交易員](docs/RESEARCH_TRADERS_V0_1.md) | 用虛擬資金比較還沒通過驗證的策略 | 執行中 |
| [正式模擬帳戶](docs/GITHUB_PAPER_CONTINUOUS_V0_1.md) | 每兩小時決策一次，只收通過全部驗證的策略 | 執行中，還沒有合格策略，所以保持現金 |
| [策略驗證](docs/STRATEGY_INDEX_V0_1.md) | 歷史測試、60 天觀察、正式模擬，依序通過才晉升 | 使用中 |
| [策略回饋](docs/STRATEGY_FEEDBACK_V0_1.md) | 記錄每次淘汰的原因，交給下一輪研究 | 使用中 |

研究區的成績不會直接影響正式模擬帳戶。

### 七位分析師

| 分析師 | 狀態 |
| --- | --- |
| CryptoCred、AOA、Peter Brandt | 第一批，台灣時間 2027-01-03 08:00 開始模擬交易 |
| Sam、GCR、richmanbtc、Arthur Hayes | 規劃中 |

這些是參考其公開做法建立的模擬策略，**不是本人操作，也沒有本人背書**。規則裡的數字不是本人公開的參數。

## 從哪裡開始看

1. [`CURRENT_STATUS.md`](CURRENT_STATUS.md)：現在跑著什麼、接下來的重要日期。
2. [`docs/README.md`](docs/README.md)：文件總目錄，每份標出使用中、已結束或舊方案。
3. [`docs/WORKING_LESSONS_V0_1.md`](docs/WORKING_LESSONS_V0_1.md)：目標和踩過的坑。
4. [`docs/UNWIRED_CODE_V0_1.md`](docs/UNWIRED_CODE_V0_1.md)：沒接到自動工作的舊程式。

### For coding agents

Read [`AGENTS.md`](AGENTS.md) first and follow its reading order. [`PROJECT_STATUS.md`](PROJECT_STATUS.md) holds stage governance and retired-workflow lineage. [`current-operations-v0-3.json`](research/status/current-operations-v0-3.json) is the machine-readable companion, and its stored SHA is not a latest-main claim. Resolve `main` live at read time. The exact versioned config, receipt and run evidence of a stage control its authority; this page grants none.

For work intake, use the single [Work Item form](.github/ISSUE_TEMPLATE/work-item.yml). The [engineering workflow](docs/ENGINEERING_WORKFLOW_V0_1.md) is planning-only and does not grant execution authority or create a second task queue.

## 資料夾

| 位置 | 內容 |
| --- | --- |
| `knowledge/` | 知識庫 |
| `src/crypto_autopilot/` | 主要程式 |
| `scripts/`、`.github/workflows/` | 執行入口和自動工作 |
| `config/`、`research/receipts/` | 固定的設定，以及批准和結果的收據 |
| `web/` | 網站 |
| `docs/` | 說明文件 |
| `tests/` | 自動測試 |

## Safety boundaries

- Replacement holdout `2026-08-28` through `2026-09-03` remains `FROZEN_UNOPENED`.
- `source_switch_authorized=false` remains binding.
- Pionex-native and Binance USD-M evidence must remain provenance-separated.
- Project cloud/runtime budget remains **0 USD/month** for the FREE-ONLY path.
- Render must never receive R2 credentials.
- Secrets must never be committed, logged, artifacted, or pasted into chat.
- Frozen configs/receipts/evidence are immutable; create a new version instead of rewriting history.

## Historical authority lineage compatibility

The project preserves these frozen lineage names because fail-closed authority tests and historical evidence depend on them:

- **V0.8** remains HISTORICAL prepared/cutover evidence only.
- **V0.10 FINAL ATOMIC METADATA CAPTURE CUTOVER EFFECTIVE** remains historical effective authority; its GitHub-hosted schedule is retired.
- **V0.12 SUCCESSOR METADATA WINDOW** remains the successor metadata-only window lineage. Its bounded window is historical; the label does not mean it is the current active schedule today.
- **Equivalence V0.1** remains a definitive FAIL and must not be regraded by changing scope or thresholds.
- Replacement holdout remains **FROZEN_UNOPENED**.

These labels preserve governance lineage; they do not reopen provider access, holdout access, model promotion, source switching, or trading authority.

## Agent change walkthrough

The repository keeps one read-only change-inspection skill at `.agents/skills/change-walkthrough/SKILL.md`. It traces repository authority, base/head SHAs, local diff and test evidence around one canonical Python domain action. A walkthrough is evidence/navigation only and does not justify a second runtime, new execution path, merge approval, or execution authority.

## Earlier sections

Model training is complete and its quality is still `REJECT`. The earlier long README, with the Core100, Pionex and technical-debt sections, is in the [README history](docs/archive/README_HISTORY_2027_01_02.md).
