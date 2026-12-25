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
| P0 | Kronos Mini | Pending | Ran in the [synthetic trial](#synthetic-model-trial-2026-12-22) and was worse than the last close. Real prices are untested. |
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
| P2 | TimesFM | Pending | TimesFM 2.5 found the built-in patterns in the [synthetic trial](#synthetic-model-trial-2026-12-22). Next, compare it on real prices under a separate approval. |
| P2 | Kronos Small | Pending | Require a measured Mini baseline and a separate resource envelope. |
| P2 | Kronos Base | Pending | Require a measured Small comparison and a separate resource envelope. |
| P2 | RD-Agent | Reference | Keep hypothesis generation isolated from execution, registry changes and automatic promotion. |
| P2 | VectorBT | Pending | A [third-party dependency listing](../research/receipts/2026-09-15-resource-hub-anti-gambling-trader-evaluation-v0-1.json) grants no rights here. Review the exact release and Commons Clause restrictions. |
| P2 | HFTBacktest | Reference | Compare latency and queue assumptions on synthetic depth. Do not infer fills from candles alone. |
| P2 | Vibe-Trading | Reference | The [VNext checkpoint](VNEXT_V3_DELIVERY_CHECKPOINT_2026_10_25.md) deferred this design review. Separate research responsibilities without enabling external agents. |
| P2 | FinBERT | Pending | Check news rights, original publication times and revisions before scoring sentiment. |
| P2 | Coin Metrics | Integrated | The [daily market context](GITHUB_PAPER_CONTINUOUS_V0_1.md#daily-market-context) reads community market caps for one Paper decision per day. [Run 51005006220](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/51005006220) recorded the first. Revision history and any other use remain unverified. |
| P2 | DefiLlama | Pending | Check aggregation units, historical revisions and publication times before any join. |
| P2 | Binance Public Data | Integrated | [Binance Vision V0.1](../config/binance_vision_v0_1.json) has a [bounded archive proof](../research/receipts/2026-08-18-binance-vision-live-proof.json). Keep this historical source isolated from Pionex. |
| P2 | ConformalForecast | Pending | Check rolling calibration coverage without looking beyond the forecast origin. |
| P2 | Dune | Pending | Review query costs, terms, provenance and data latency before considering access. |

## Strategy ideas dropped before a test (2026-12-26)

- **Active addresses over market cap** — Buy the fifth of the coins with the most active addresses for their size and short the opposite fifth. [An earlier draft of the source](https://acfr.aut.ac.nz/__data/assets/pdf_file/0008/690326/CKTZ_CryptoFactors_0907_RoF-format.pdf) reports 1.35 percent a week after 2018 (t 2.21), without costs. The public Coin Metrics files hold both columns for 54 of the 463 planned coins from 2020-08 to 2025-07, with 25 at the start. The idea was tried on made-up prices of those 54 coins with their real listing months, the existing account, costs and all eight checks, as the seventeenth version on these years. With the published strength 10 of 40 markets passed. With the 2.3 percent and wider swings of [a later study](https://arxiv.org/pdf/2510.14435) 1 of 24 passed, and without an effect none of 24. A test would most likely miss a real effect, so none is planned. No real price was compared with the addresses. When each daily value is published and whether it is revised later could not be confirmed. Reconsider only with many more coins.

- **Basis of dated futures** — Buy a coin and short its quarterly future, so that the price gap at the start is the profit at delivery. Binance publishes files of 222 coin-margined quarterly contracts since 2020, for at most ten coins at a time. [A public history](https://algosys.ai/academy/trading/bitcoin-futures-basis) puts the median yearly basis of Bitcoin at 12.9 percent in 2021, 1.7 in 2022, 5.3 in 2023, 10.4 in 2024, 6.2 in 2025 and 3.8 in 2026, before fees and margin. [A report of August 2026](https://www.fxstreet.com/cryptocurrencies/news/the-bitcoin-futures-yield-collapse-once-over-20-now-less-than-treasury-notes-202608031149) puts it below two-year Treasury notes for more than five months. After costs it earns less than idle dollars now, so a pass on old years could not be used. Pionex lists perpetuals but no dated futures were found there. Reconsider when the basis stays above 10 percent a year. No price file was read.
- **Hour of the day** — [Holding Bitcoin from 22:00 to 24:00 UTC](https://quantpedia.com/strategies/intraday-seasonality-in-bitcoin) is reported at 33 percent a year for 2015 to 2021, without a statement on costs. One trade a day at the 10 bps per side of this project costs 73 percent a year. No test is planned.
- **New listing short on new prices** — A second chance like the one of hedged funding was considered for the [rejected short sale of new coins](../research/receipts/2026-12-24-new-listing-short-v0-1-completion.json), over two years that have not begun. The finished run sold 408 coins in five years, 155 of them in the last one. The file names of Binance now show about two or three new crypto contracts a month, because most new contracts are shares, funds and commodities. Pionex has about [one usable listing a month](../config/research_new_listing_v0_1.json). At the strength of the finished run and that pace, the mean return alone would be significant with a chance of about 14 percent on Pionex and 23 percent on Binance. On Pionex the version would also hold too few coins for its gate of 30. A true effect would earn about 3 percent a year there, less than idle dollars at 4.34 percent. No plan was fixed. The research league already follows the same version on paper. Reconsider when Pionex lists at least four usable crypto contracts a month for half a year.

### What a new idea needs to pass (2026-12-26)

Significance alone sets a floor. For a normal return the yearly Sharpe ratio after costs that passes with a chance of one half, or of four fifths, is:

| Test | One half | Four fifths |
| --- | --- | --- |
| Binance 2020-08 to 2025-07 as the seventeenth version (0.05/17) | 1.2 | 1.6 |
| Six months of new prices, first version (0.05) | 2.3 | 3.5 |
| One year of new prices | 1.6 | 2.5 |
| Two years of new prices | 1.2 | 1.8 |

The other checks, such as a profit in every year, come on top. Compare a published figure with this table, after the costs of this project, before planning a run. Each further version on the same years raises the floor.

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

## Multi-step bands and candle paths (2026-12-22)

[forecast_bands_v0_1.py](../src/crypto_autopilot/research/forecast_bands_v0_1.py) scores
forecasts over several horizons on synthetic data. Its
[tests](../tests/test_forecast_bands_v0_1.py) use known answers. It downloads nothing,
calls no service and touches no account.

| Risk | Handling |
| --- | --- |
| Future data reaches a forecast | A forecaster receives past closes only. Changing later prices leaves earlier requests unchanged. |
| Wrong quantile columns | A row needs ten values with the mean first, then P10 to P90 in order. Nine columns or a shifted mean are rejected. |
| Wide bands hide errors | Coverage appears with the interval width, quantile loss and sample count, by horizon and by regime. P10 to P90 has a nominal coverage of 80%. |
| Failed forecasts disappear | Failures are counted with their reason. An incomplete reply stops the run. |
| Results scored too early | A target counts only after it is published. |
| Impossible candles | A path fails if its high is below the body or its low is above it. Failed paths are counted. |
| Missing volume read as zero | Missing volume stays missing and is listed. |

The baseline repeats the last close. Its band comes from past moves of the same length.
Generated paths are scenarios and are never reported as a probability interval.

### Stress comparison

[stress_comparison_v0_1.py](../src/crypto_autopilot/research/stress_comparison_v0_1.py)
runs one synthetic trade through the existing
[fill simulation](PAPER_FILL_ORDER_LIFECYCLE_V0_1.md) four times: baseline, higher
slippage, lower liquidity and a market data outage. Each row keeps the result after costs,
the largest drawdown, the filled share and the reason for any rejection or failure. Set
every stress value before the comparison.

- A trade is rejected if its first bar is missing.
- If the price crosses the stop during an outage and the next visible price is above it, the
  result is unknown. No profit, loss or drawdown is shown.
- The rows repeat one trade, so they count as one market sample.

The [tests](../tests/test_stress_comparison_v0_1.py) also check the existing sizing contract
inside, at and beyond its limits and with missing values. Nothing writes to the Paper ledger.

### What a model trial would need

These facts come from the public model pages and repositories on December 22, 2026. The
trial below downloaded both and confirmed the revisions, digests, licenses and sizes.

| | Kronos mini | TimesFM 2.5 |
| --- | --- | --- |
| Weights revision | `f4e68697d9d5aed55cef5c96aabc3376bcad9f81`, tokenizer 2k `26966d0035065a0cae0ebad7af8ece35bc1fb51c` | `1d952420fba87f3c6dee4f240de0f1a0fbc790e3` |
| Weights SHA-256 | `a7d5f37e2e9fbd9891f7d7d4f72574512dd1f704fee14223e0a8cd0fbf54197c`, tokenizer `b97ec46b3b72160509e289183eaf7bdf5f0dac5bb9b49522f6d46638a99a8717` | `2f776efe6245e42b24bc4153ffdf61810140210e4bd3b01fb21f7aa779ab6ce8` |
| Download | 32 MB including the tokenizer | 925 MB |
| License | MIT | Apache-2.0 |
| Packages | torch, pandas 2.2.2, einops, huggingface_hub, safetensors, matplotlib, tqdm | torch, numpy, huggingface_hub, safetensors |
| Account or key | None, not gated | None, not gated |

- [Standard GitHub-hosted runners are free for public repositories](https://docs.github.com/en/billing/concepts/product-billing/github-actions).
  Artifacts and caches have separate allowances, so a trial should store neither.
- The current TimesFM package is 3.0.2. Its 3.0 output has nine quantiles without the mean.
  The 2.5 output has ten columns with the mean first. Pin a package version that supports
  2.5 and check the column count on a synthetic series.
- The owner approved these two downloads and their packages on December 22, 2026. Any other
  model needs separate approval.

## Synthetic model trial (2026-12-22)

[Run 51016669077](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/51016669077)
compared both models with the last close on 48 synthetic hourly series: 16 for each of three
price processes. Each model made 1,584 forecasts from the same starting points. The
[receipt](../research/receipts/2026-12-22-forecast-model-trial-v0-1-completion.json) holds
every score. [The configuration](../config/forecast_model_trial_v0_1.json) fixes versions,
seeds and settings.

The table shows the forecast error compared with repeating the last close. Negative is better.
"Best possible" uses the known process, which no model is told.

| Synthetic prices | Hours ahead | TimesFM 2.5 | Kronos mini, all paths | Best possible |
| --- | --- | --- | --- | --- |
| Random, nothing to predict | 1 / 6 / 24 | +4% / +1% / +9% | +35% / +15% / +22% | 0% / 0% / 0% |
| Drifts back to an average | 1 / 6 / 24 | -1% / -13% / -23% | +8% / +3% / 0% | -2% / -12% / -28% |
| Daily cycle | 1 / 6 / 24 | -51% / -75% / +7% | +26% / +7% / +53% | -54% / -77% / 0% |

- **TimesFM 2.5** came close to the best possible error where a pattern existed. Its P10 to
  P90 range held 72% to 88% of the results against a nominal 80%.
- **Kronos mini** did not beat the last close reliably at any distance. Of its 2,160 paths
  that could be checked in full, 1,281 (59%) contained an impossible candle. Leaving those
  out, as the specification requires, leaves no valid forecast for most of the daily cycle.
  The table keeps all paths so that both models are compared on the same starting points.
- Its tokenizer alone changes a close by 25% to 45% of an average hourly move, measured in a
  separate check. That limits short forecasts before the model runs.
- **Ensemble:** not used. [The rule](../src/crypto_autopilot/research/forecast_ensemble_v0_1.py)
  needs two complete models that beat the last close on half of the series, then judges the
  average on the other half. Only TimesFM qualified.

| Free GitHub runner, 4 CPUs | TimesFM 2.5 | Kronos mini, 5 paths per forecast |
| --- | --- | --- |
| Time for 1,584 forecasts | 53 seconds | 65 minutes |
| Peak memory | 2.3 GB | 1.4 GB |

Synthetic prices lack the structure of real candles, which Kronos was trained on, so this
does not settle how either model does on real markets. Neighbouring forecasts overlap, so the
receipt also counts how many independent series each model improved. Both candidates stay
pending, and nothing here reaches the Paper account.

## Real-price trial (approved 2026-12-22)

[The plan](../config/forecast_history_trial_v0_1.json) was fixed before any result was seen.
It allows [one run](../.github/workflows/forecast-history-trial-v0-1.yml) from `main`.

- **Prices:** BTC, ETH and SOL hourly candles from Binance's public archive. The 588 starting
  points are one day apart, from January to July 2026. The run stops if either model's
  weights are newer than the first forecast.
- **Comparison:** both models and the last close forecast 1, 6 and 24 hours from the same 512
  past hours. Scores are listed by coin, distance and market state.
- **To pass:** a model must improve on the last close for every coin, fail at most 5% of its
  forecasts and reach t = 3.0 across 14 two-week blocks. TimesFM's range is tested the same
  way against the range of past moves.
- **After a pass:** review in Shadow on new data. A lower forecast error does not show that a
  strategy would profit, and nothing here changes the Paper account.

**Result: no model beat the last close.** [Run 51041316949](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/51041316949)
finished on 2026-12-22 and used the one allowed result. None of the nine tests passed. The
[receipt](../research/receipts/2026-12-22-forecast-history-trial-v0-1-completion.json) links
the full report.

The table shows the average forecast error across the three coins compared with repeating the
last close. Positive is worse.

| Model | 1 hour | 6 hours | 24 hours | Failed forecasts |
| --- | --- | --- | --- | --- |
| TimesFM 2.5 | +4% | +6% | +10% | 0% |
| Kronos mini, possible paths only | +48% | +24% | +16% | 14% |
| Kronos mini, all paths | +40% | +12% | +7% | 0% |

- Both models were worse than the last close for every coin at every distance.
- **TimesFM 2.5:** its P10 to P90 range held 91%, 83% and 75% of the results at 1, 6 and 24
  hours, against a nominal 80%. The range of past moves scored slightly better.
- **Kronos mini:** 1,406 of its 2,940 paths (48%) contained an impossible candle.
- **Ensemble:** not used, because no model qualified.
- **Next:** neither model goes to Shadow. This covers these versions and settings, three coins
  and seven months. It does not rule out other inputs or a trained model, which would need a
  new plan.
