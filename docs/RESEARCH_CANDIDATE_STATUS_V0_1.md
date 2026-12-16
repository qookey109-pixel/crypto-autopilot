# Research candidate status V0.1

2026-12-17 Asia/Taipei · CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER · USD 0 additional cost

This inventory follows the [delivery priorities](PAPER_AI_DELIVERY_GOALS_V0_1.md). It grants no access, installation, execution, training, data admission, promotion or spending authority. Neither the Resource Hub watch nor the [Paper registry](../config/cloud_paper_strategy_registry_v0_1.json) consumes this table.

## Evidence rules

- Pending means the proposed use still needs verification. Reference means a design comparison only. Integrated requires a merged implementation for the stated scope. Verified requires reproducible acceptance for a pinned version and environment. Retired requires a recorded reason.
- Unless a row cites narrower historical evidence, the upstream revision, license, data rights, total cost, execution environment and measured results are unverified. Record them with a GitHub run and immutable inputs before changing the status. Preserve failed checks. The USD 0 limit is a ceiling. A search result alone cannot prove installation or use.
- The [internal comparison](../src/crypto_autopilot/research/ai_lab_v0_1.py) and [its tests](../tests/test_ai_lab_v0_1.py) cover three built-in methods on synthetic data in [hosted CI 49876486929](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49876486929). No external forecaster receives credit for those results. The [cash-only replay](../tests/test_paper_once_receipt_replay_v0_2.py) passed in [hosted CI 49875027739](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49875027739) using a reconstructed store.

## Candidate review

| Priority | Candidate | Status | Evidence or next check |
| --- | --- | --- | --- |
| P0 | Hypothesis | Pending | Generate restart and duplicate-claim sequences against a disposable store. Check the ledger after each event. |
| P0 | Freqtrade | Reference | Compare prior predictions after a future-price mutation. Vary warmup length separately. The internal prefix test does not run Freqtrade. |
| P0 | StatsForecast | Pending | Compare a pinned statistical baseline with last close on identical origins. Report any missing forecast. |
| P0 | IBM Granite TinyTimeMixer | Pending | Pin the checkpoint, context length and forecast horizon. Measure peak RAM and CPU time on the same origin set. |
| P0 | Kronos Mini | Pending | Pin tokenizer and checkpoint together. Report OHLCV input advantages separately from close-only baselines. |
| P0 | DuckDB | Pending | Query a synthetic partition with missing and duplicate hours. Require identical source IDs and gap counts before any historical use. |
| P1 | Chronos | Pending | Score quantiles and interval coverage at the same target timestamps. |
| P1 | Optuna | Pending | Cap trials and total time before search. Retain rejected and aborted trials. |
| P1 | Qlib | Reference | Map factor lineage and publication times to the existing research pipeline. |
| P1 | LightGBM | Pending | Check as-of joins and fixed data splits before fitting is considered. |
| P1 | MAPIE | Pending | Separate calibration from scoring chronologically and verify coverage by horizon. |
| P1 | QuantStats | Pending | Reconcile synthetic drawdown and cost signs with the existing engine before comparing reports. |
| P1 | Ruptures | Pending | Reject a regime label that depends on bars beyond the decision cutoff. |
| P1 | skforecast | Pending | Check that rolling origins match the internal evaluation clock and window. |
| P1 | CCXT | Pending | The [prior MCP evaluation](CRYPTO_MARKET_DATA_MCP_EVALUATION_V0_1.md) covered design only. Check public-only requests, timestamps, units and provenance with fixtures. |
| P1 | AxisFlow | Reference | Review cache expiry and batch limits only. Site behavior and reuse rights remain unverified. |
| P2 | TimesFM | Pending | Assess the context requirement and CPU memory ceiling before any weights are loaded. |
| P2 | Kronos Small | Pending | Require a measured Mini baseline and a separate resource envelope. |
| P2 | Kronos Base | Pending | Require a measured Small comparison and a separate resource envelope. |
| P2 | RD-Agent | Reference | Keep hypothesis generation isolated from execution, registry changes and automatic promotion. |
| P2 | VectorBT | Pending | A [third-party dependency listing](../research/receipts/2026-09-15-resource-hub-anti-gambling-trader-evaluation-v0-1.json) grants no rights here. Review the exact release and Commons Clause restrictions. |
| P2 | HFTBacktest | Reference | Compare latency and queue assumptions on synthetic depth. Do not infer fills from candles alone. |
| P2 | Vibe-Trading | Reference | The [VNext checkpoint](VNEXT_V3_DELIVERY_CHECKPOINT_2026_10_25.md) deferred this design review. Separate research responsibilities without enabling external agents. |
| P2 | FinBERT | Pending | Check news rights, original publication times and revisions before scoring sentiment. |
| P2 | Coin Metrics | Pending | Check dataset terms, asset mapping, revision history and lag before any join. |
| P2 | DefiLlama | Pending | Check aggregation units, historical revisions and publication times before any join. |
| P2 | Binance Public Data | Integrated | [Binance Vision V0.1](../config/binance_vision_v0_1.json) has a [bounded archive proof](../research/receipts/2026-08-18-binance-vision-live-proof.json). Keep this historical source isolated from Pionex. |
| P2 | ConformalForecast | Pending | Check rolling calibration coverage without looking beyond the forecast origin. |
| P2 | Dune | Pending | Review query costs, terms, provenance and data latency before considering access. |

## Before any CPU experiment

Bind the input digest, ordered publication cutoffs, interval, warmup, horizon and scoring rows. Pin package, code, weights and tokenizer versions as applicable. Set bounds for CPU time, peak memory, storage, downloads and attempt count before execution. Halt if headroom is unknown. Never drop failed origins to improve scores. Keep forecast errors separate from portfolio outcomes.
