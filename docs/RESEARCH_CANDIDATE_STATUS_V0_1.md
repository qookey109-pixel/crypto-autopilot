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

## Supplemental research reference — TradingAgents (2026-12-20)

- **Existing scope: Integrated / prepared research-only adapter** for upstream
  v0.4.0, merged in [#304](https://github.com/qookey109-pixel/crypto-autopilot/pull/304).
  See [the exact existing contract](TRADINGAGENTS_RESEARCH_CHALLENGER_V0_1.md).
- **Newer upstream compatibility and seven-role orchestration: Pending** under
  [#1024](https://github.com/qookey109-pixel/crypto-autopilot/issues/1024).
  The existing adapter and Research Context are the intended extension points.
  No upstream install, LLM/provider calls, sync, automatic research decisions,
  external-data execution, or trading authorization is implied.
- This is supplemental to the 29-candidate table, not a status upgrade for
  any other candidate. Compare future changes against the existing AI Lab
  only on separately authorized inputs and maintain the existing free-only gates.

## One-step CPU comparison preflight (2026-12-17)

The [synthetic interface](../src/crypto_autopilot/research/ai_lab_v0_1.py) accepts a single past close window through `prepare_request`. Pass only that request to a forecaster. Keep future labels, the full input digest and the [scoring step](../tests/test_ai_lab_v0_1.py) separate. Use an experiment fingerprint independent of target data. `compare_submissions` checks the complete ordered sequence before scoring. Matching a fingerprint cannot prove which code ran. The following are source inspections only. All three candidates remain pending.

- **StatsForecast v2.1.1** — Compare [Naive.forecast](https://github.com/Nixtla/statsforecast/blob/264166ec0ddbfd481ee8e0b71e5ca42d2c0676fc/python/statsforecast/models.py#L3600-L3628) at one step against the last close on every origin. A missing or different point needs investigation even if average scores agree. The synthetic last-close fixture does not run StatsForecast.
- **Granite TSFM v0.3.12** — The [512-96-r2 entry](https://github.com/ibm-granite/granite-tsfm/blob/5991892635904a1ef01d19dd63375fa577524c05/tsfm_public/resources/model_paths_config/ttm.yaml#L15-L20) uses a moving model revision. Pin the weights separately. A 512-close history fits the interface. Score only the first future step against the same target and report the cost of all computed steps.
- **Kronos Mini** — The [model table](https://github.com/shiyu-coder/Kronos/blob/67b630e67f6a18c9e9be918d9b4337c960db1e9a/README.md#L79) pairs Mini with Tokenizer-2k. Both [single](https://github.com/shiyu-coder/Kronos/blob/67b630e67f6a18c9e9be918d9b4337c960db1e9a/model/kronos.py#L524-L535) and [batch](https://github.com/shiyu-coder/Kronos/blob/67b630e67f6a18c9e9be918d9b4337c960db1e9a/model/kronos.py#L601-L612) paths can insert zero volume or estimate missing amount. Reject missing fields before invocation. Require independent, unit-checked open, high, low, close, volume and amount evidence. Keep this richer input separate from close-only comparisons.

The reviewed [Kronos requirements](https://github.com/shiyu-coder/Kronos/blob/67b630e67f6a18c9e9be918d9b4337c960db1e9a/requirements.txt#L8) pin pandas 2.2.2. [Granite](https://github.com/ibm-granite/granite-tsfm/blob/5991892635904a1ef01d19dd63375fa577524c05/pyproject.toml#L18-L28) requires pandas at least 2.3.3 and below 4. Plan isolated, pinned environments. Do not relax dependency constraints or change the shared CI environment.

## Before any CPU experiment

Bind the input digest, ordered publication cutoffs, interval, warmup, horizon and scoring rows. Pin package, code, weights and tokenizer versions as applicable. Set bounds for CPU time, peak memory, storage, downloads and attempt count before execution. Halt if headroom is unknown. Never drop failed origins to improve scores. Keep forecast errors separate from portfolio outcomes.

### Synthetic close-only preflight

Use [SyntheticClosePlan](../src/crypto_autopilot/research/ai_lab_v0_1.py) on synthetic fixtures only. Pin the code commit, environment lock, model configuration, license record, seed and applicable weight and tokenizer digests. The configuration identifies the method and its parameters. Keep all settings independent of labels. Use the same interval, window and ordered samples for comparisons.

1. Save `plan.preflight(samples)` on the evaluator side before collecting replies. Its evaluation fingerprint binds the experiment and the complete baseline input, including publication times. Check the planned output count across every origin and all computed steps against the declared cap.
2. Send only `plan.request(history)` for each past window. Keep the evaluation fingerprint and future closes private to the evaluator.
3. Pass one first-step point per origin to `plan.compare` with the original `expected_evaluation_sha256`. Reject changed inputs, mixed replies or incomplete coverage. For multiple plans, use the batch check below.

The [hosted tests](../tests/test_ai_close_plan_v0_1.py) model two origins with 96 declared outputs each and two scored points. The experiment declares one offline attempt with zero downloads. No external predictions are computed. Digests cannot verify installed artifacts, license rights or actual resource use. Separate approval, runtime limits and verified free headroom are still required. All candidate statuses remain unchanged.

### Same-window synthetic comparison

Use `SyntheticCloseBatch` for two or three distinct plans on one synthetic series. Set
`max_cpu_ms`, `max_memory_bytes` and `max_temp_bytes` to cover the sum of the declared
allowances. Set `max_output_points` to cover all origins and all computed steps.
Keep the saved batch digest with the evaluator. Send only each plan's past-window
request to its synthetic fixture.

```python
saved = batch.preflight(samples)
# Collect one tuple of first-step replies per plan, in the declared order.
result = batch.compare(samples, submissions=replies, expected_batch_sha256=saved["batch_sha256"])
```

The evaluator validates every reply before scoring. Read `result["baseline"]` once
and look up each score in `result["submitted"]` by experiment digest. Changing a
plan, its order, the limits or any evaluation row invalidates the saved digest.
The [round-trip test](../tests/test_ai_close_plan_v0_1.py) declares 1 and 96 steps
at each of two origins. The batch accounts for 194 outputs and scores four first
steps. These are synthetic checks only. No candidate ran or earned a status change.
