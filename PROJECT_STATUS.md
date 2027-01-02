For the December 10 Cloudflare billing, R2 and D1 observations and the remaining Paper activation gates, see the [current delivery checkpoint](CURRENT_STATUS.md). Earlier dated checkpoints retain their observation scope.

# Project Status

## Current authority semantics

- Repository: `qookey109-pixel/crypto-autopilot`.
- Current Operations companion: `research/status/current-operations-v0-3.json`.
- Current Operations V0.3 stores an **evidence-basis parent SHA**, not a self-referential latest-main claim.
- Evidence-basis parent for this status version: `09dfb0d79b88dc56f3cb582c91d8091617437ce2`, the reviewed main commit after PR #426 merged and passed post-merge CI / Freeze Guard / CodeQL / Pages.
- Current mode: **PAPER / LIVE-PAPER ONLY**. Public live market data and simulated live-paper execution/persistence are separate from real trading authority.
- FREE-ONLY cloud/runtime budget: **0 USD/month**.

For present-tense operations read `CURRENT_STATUS.md` first, then resolve the Repository's live `main`. Dated prose and dashboard fixtures are evidence/projections, not substitutes for live Repository authority.

## Current lifecycle

`History COMPLETE -> Training COMPLETED -> Model Quality REJECT -> Threshold Replay COMPLETED / NO SUPPORTED THRESHOLD CHANGE -> Strategy Validation CLOSED -> Holdout CLOSED -> Promotion CLOSED -> REAL TRADING CLOSED / LIVE-PAPER SEPARATELY AUTHORIZED`

### Core100 History and training

- Detailed Core100 History acquisition is complete: `10/10` governed shards.
- Historical reacquisition is not required solely because the trained model was rejected by quality gates.
- Training run `34918219864`: workflow `success`, report `PASS` (legacy V0.1 baseline).
- The separately authorized Core100 fingerprint V0.2 bootstrap [run `36110721415`](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/36110721415) completed on main `41c79994a82a30d938774ff540c97767c0ad01d6`; report status `PASS`, stage `CORE100_FINGERPRINT_V0_2_BASELINE_PUBLISHED`, model-quality gate `REJECT`. It used dataset fingerprint `91d5ac26e94fe86d175f2ec6972b648d63851c8727849f92d57f94073e377876`, experiment fingerprint `12ff384302785645144832115114a88f726bcc4ce51caa56497bec1209c76ed7`, and runtime guard fingerprint `c6733aab1c4f598ce3f4be36fa1b9058757459d1de4ef7394a4d0568c3d41d79`. The secret-free report artifact is [10860768638](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/36110721415/artifacts/10860768638). Three immutable outputs and the latest pointer passed SHA-256 readback; provider requests were zero and holdout was not accessed. The one-time authority is consumed. No promotion, source switch, threshold change, trade plan, order or live trading is authorized.
- 100 symbols; 14,274 dataset partition objects; 18,235,427 rows; 249,228 examples.
- Dataset fingerprint: `91d5ac26e94fe86d175f2ec6972b648d63851c8727849f92d57f94073e377876`.
- All folds ready: `true`.

Training/pipeline completion is separate from model-quality acceptance.

### Model quality and threshold replay

Current model-quality result: **REJECT**.

Exact read-only replay run `34936331199` completed successfully on the same dataset fingerprint:

- thresholds evaluated: `0.50, 0.51, 0.52, 0.53, 0.54, 0.55`;
- `supported_thresholds=[]`;
- `threshold_change_supported=false`;
- configured threshold remains unchanged;
- automatic model promotion remains disabled.

The replay is diagnostic-only and grants no provider request, R2 write, holdout, promotion, trade-plan, order, or live-trading authority.

## Pionex validation state

Pionex is the final calibration / execution-environment provenance target; Binance USD-M remains the large-scale learning database. The providers remain provenance-separated.

Current workflow: `.github/workflows/pionex-validation-materialization-v0-2.yml`

Repository materialization state: **COMPLETE / PASS**.

- final successful run: `35054729471`;
- run head SHA: `5eaf57133d013fad030681182b379a02d915766e`;
- report stage: `PIONEX_VALIDATION_DATASET_MATERIALIZED_V0_2`;
- selected markets: `197`;
- partitions: `682`;
- provider requests: `1,534`;
- artifact: `10430054351`;
- artifact digest: `sha256:5f8c3406ee5dc9a491cd800241c1cc7e2dd66bc98fa292da1c8bb05535dede55`;
- manifest key: `market-data/pionex/validation-dataset-v0.2/runs/run=github-35054729471-1/manifest.json`;
- manifest SHA-256: `192eddd1c69dd435d2ea12a0bf68e05e1cbc1a0fd512f4321f631755c61ca225`;
- R2 latest pointer written last: `true`;
- completion evidence: `research/receipts/2026-09-16-pionex-validation-materialization-v0-2-completion.json`.

The completed dataset preserves explicit provider-coverage states. It does **not** claim complete 197-market multiyear history, and it did not perform Core100 Pionex training.

The repair lineage remains narrow and provider-native:

- PR #321 preserved bounds-only invalid-candle historical boundaries without repair/fabrication;
- PR #332 introduced V0.2 native `1D -> logical 1W` construction;
- PR #334 preserved explicit `NO_PROVIDER_HISTORY_BEFORE_CUTOFF` zero-history coverage;
- PR #335 preserved explicit provider-latest-before-cutoff trailing coverage without interpolation or splicing;
- PR #337 recorded the successful V0.2 materialization completion evidence.

Authority after PASS remains unchanged:

- public Pionex futures K-lines: authorized only for the governed validation scope;
- R2 validation-dataset writes: authorized only for the governed validation scope;
- private API/account data: unauthorized;
- replacement holdout access: unauthorized;
- training: unauthorized;
- source switch: unauthorized;
- promotion: unauthorized;
- formal real-money trade plan / real-money orders / real live trading: unauthorized.
- public-market-data live-paper simulation is governed separately by `config/live_paper_simulation_v0_1.json` and does not change the validation-dataset authority above.

**Materialization PASS is not Model Quality PASS.** Strategy Validation, Holdout, Promotion, and Trading remain closed because the Core100 model-quality result remains **REJECT** and threshold replay supports no threshold change.

## Technical-debt cleanup

PR #322 merged the first control-plane convergence batch:

- current-operations entrypoint plus machine-readable companion;
- README / PROJECT_STATUS / SECURITY / AGENTS convergence;
- current-main PR triage;
- Research Automation Health count derived from exact Repository schedule inventory rather than a magic `7`;
- first fail-closed Dashboard current-operations overlay implementation.

The control plane must keep present-tense Current Operations later than historical authority/readiness projections, so dated September 13 `8/10 / Training skipped / PR #292` text and older V0.1 Pionex pending-dispatch text cannot return during deployment.

P2 quality/dependency/security visibility is now established through non-blocking Quality Visibility V0.2, non-blocking mypy semantic type visibility, review-only Dependabot proposals, and non-blocking CodeQL SARIF artifacts. The first mypy baseline reported 261 type errors and remains informational only; no type/security threshold is a required gate. Large-module refactoring remains deferred under TD-009.

Tracking: `docs/TECH_DEBT_REGISTER_2026_09_17.md`. Current PR navigation: `docs/OPEN_PR_TRIAGE_2026_09_22.md` / `research/status/open-pr-triage-v0-7.json`.

## Open work that matters now

- Pionex Validation Materialization V0.2 is **COMPLETE / PASS** on run `35054729471`; this closes the materialization task only, not downstream research gates.
- Core100 remains **Model Quality REJECT** and threshold replay still supports **no threshold change**; Strategy Validation, replacement holdout, Promotion and real trading remain closed.
- ZEC MACD V0.2 historical evidence is preserved on current main as **execution PASS / strategy evidence REJECT**. No V0.1/V0.2 reexecution authority was revived.
- ZEC Strategy V0.3 completed its governed one-shot historical development execution: 64 candidates × 4 folds = 256/256 cells. Selection result is **NO_ELIGIBLE_DEVELOPMENT_CANDIDATE**; no champion was frozen. Fresh confirmation, holdout, promotion and trading remain unopened.
- ZEC V0.4 is also complete: 24/24 development cells, **NO_ELIGIBLE_DEVELOPMENT_CANDIDATE**, no champion and no fresh confirmation. See `research/receipts/2026-09-21-zec-v0-4-development-completion-v0-1.json`.
- External Capability Registry candidates have downstream evaluation receipts and a convergence index. Candidate inventory status does not imply runtime approval.
- Operator messaging now has a provider-neutral offline path: parser -> status resolver -> local CLI for `help`, `status` and `paper_status`; no Telegram/network/secret/trading authority is implied.
- The 2026-09-22 triage snapshot recorded a reviewed open pull-request backlog of zero; it is historical. PR #478 merged the Pages queue guard, PR #477 merged the typing cleanup, and PR #479 merged the project checkpoint/runbook as `8ca0962933b18d4607b2f4ad9a3b7588a4f4db25`. The live open-PR query immediately after #479 returned zero; always resolve live GitHub PRs before acting. The #326–#331 dependency batch has been reviewed: #447/#448 merged the compatible current-main action updates, while incompatible/freeze-crossing proposals were closed without merge. Older architecture-generation and draft-salvage PRs remain historical references.

Historical CI success on an old branch is not sufficient merge evidence after main advances. Any newly opened PR must be evaluated against live `main`.

## Binding safety and governance

- Live Paper Simulation V0.1 permits current public Pionex market data, simulated paper fills/lifecycle/account updates, and explicit paper-state persistence only; it has no private exchange-order path.
- Replacement holdout `2026-08-28` through `2026-09-03` remains `FROZEN_UNOPENED`.
- `source_switch_authorized=false`.
- Pionex-native and Binance USD-M evidence remain provider-separated and must never be relabeled.
- **Equivalence V0.1** remains a definitive FAIL; thresholds and scope are frozen and must not be regraded.
- No martingale, loss-doubling, or unlimited averaging down.
- Render Free / Frankfurt remains the proven public-metadata transport leg where applicable.
- Render must never receive R2 credentials.
- R2 credentials stay inside the authorized GitHub Actions secret boundary only. CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER applies to all project work; never access local files or use a local runtime, except under the owner exception of 2027-01-02 in `AGENTS.md`.
- Frozen receipts/configs/evidence must not be rewritten to make later stages appear successful.
- Dashboards are derived evidence projections, not authority.
- Backtests and research metrics are evidence, not proof of future profitability.

## Reproducibility and CI hardening lineage

These markers preserve the reviewed engineering-hardening lineage required by repository authority tests; they do not add runtime authority.

- Dependency reproducibility uses `requirements/ci-constraints.txt` and validates the supported **Python 3.12 and Python 3.13** matrix, including jobs `test (3.12)` and `test (3.13)`.
- Production-critical GitHub Actions are pinned to **immutable 40-character commit SHAs**; the Python 3.13 runtime path remains explicitly validated.
- PR #136 and PR #137 established the constrained dependency/reproducibility hardening baseline; PR #140 continued the reviewed workflow hardening lineage.
- `D1_DATABASE_ID` is intentionally not a secret placeholder in `.env.example`; PR #141 records the related environment/authority cleanup lineage.
- Ruff is constrained as `ruff==0.16.0` and CI enforces core correctness classes `E4`, `E7`, and `E9`.
- PR #142 and PR #143 preserve the reviewed CI `pull_request` validation and supported Python matrix lineage.
- Issue #139 remains historical engineering context for this reproducibility-hardening sequence.

## Retired historical workflow inventory

Exactly **17 historical workflows** were retired evidence/validation paths. Their files were removed on 2026-12-25 with 49 other unused workflows, listed in `config/project_convergence_v0_1.json` under `removed_workflows`. They must not be silently reactivated:

- `historical-backfill-pilot.yml`
- `diagnose-v0-2-self-hosted-mac-binance-transport.yml`
- `binance-2025-r2-pilot.yml`
- `binance-vision-live-proof.yml`
- `binance-vision-r2-proof.yml`
- `binance-funding-r2-v0-2-preflight.yml`
- `binance-funding-r2-v0-2-materialize.yml`
- `m1b-m1a-dataset-upload.yml`
- `m1b-r2-roundtrip.yml`
- `binance-2025-coverage-scan.yml`
- `binance-funding-source-proof.yml`
- `binance-funding-coverage.yml`
- `binance-max-coverage-discovery.yml`
- `m1a-acquisition.yml`
- `pionex-binance-equivalence-proof.yml`
- `pionex-binance-equivalence-v0-1-forensics.yml`
- `historical-universe-long-horizon-review.yml`

## Frozen historical lineage and dashboard compatibility markers

The dashboard and retired-workflow validators intentionally preserve these historical stage names. They do not override current operations or grant new authority.

- **V0.8 HISTORICAL** — frozen prepared cutover evidence only.
- **V0.10 FINAL ATOMIC METADATA CAPTURE CUTOVER EFFECTIVE** — historical effective authority.
- **V0.2 SELF-HOSTED SCHEDULE RETIRED** — self-hosted metadata scheduling remains retired.
- **V0.10 GITHUB-HOSTED SCHEDULE RETIRED** — V0.10 GitHub-hosted schedule remains retired.
- **V0.12 SUCCESSOR METADATA WINDOW** — frozen successor metadata-only lineage. Its bounded window is historical; current projections must not call it an active execution path.
- **REPLACEMENT HOLDOUT FROZEN_UNOPENED** — replacement holdout remains unopened.
- **HISTORICAL UNIVERSE MEMBERSHIP NOT_READY** — full-universe historical membership remains not ready.
- **TRADE-KLINE W1 MATERIALIZATION NOT_AUTHORIZED** — retired long-horizon pilot remains unable to materialize W1 trade-kline data.

## Current navigation

Older dated checkpoints live unchanged in the [project status history](docs/archive/PROJECT_STATUS_HISTORY_2026_12_25.md).

1. `CURRENT_STATUS.md`
2. `research/status/current-operations-v0-3.json`
3. `PROJECT_STATUS.md`
4. `README.md`
5. `AGENTS.md`
6. current versioned config/receipt/run evidence
7. `docs/TECH_DEBT_REGISTER_2026_09_17.md`
8. `docs/OPEN_PR_TRIAGE_2026_09_22.md`

## Preserved pre-convergence snapshot

The pre-PR-#322 long-form root documents remain exactly recoverable from historical parent main `f5cf74292fca262ba72c4e0b36f8d757dfb82531`:

- README blob: `0ce5c87ec4da228a6eb3d9a66ef2e8364661df58`
- PROJECT_STATUS blob: `0815abd975c5c708fbb9578dff400733e1ff6275`

Their old present-tense `8/10 / Training SKIPPED` statements are historical evidence and must not be treated as current operations.

