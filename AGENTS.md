# Agent Instructions

## Source of truth

Read these first, in order:

1. `CURRENT_STATUS.md`
2. `PROJECT_STATUS.md`
3. `README.md`
4. the current versioned protocol/config and receipt for the stage being changed
5. `config/cloud_free_tier_policy_v0_1.json` for cloud/runtime work
6. `docs/STRATEGY_INDEX_V0_1.md`
7. `config/strategy_v0_1.json` (risk limits only; its 100-point score is retired)

Repository `main` is the formal current authority. Resolve `main` live at read time. If chat history, an issue comment, a dashboard fixture, or an older receipt conflicts with current merged authority, preserve the historical evidence but follow the latest valid versioned authority for new work.

For scheduled checks and model handoffs, follow `docs/PROJECT_CONTINUATION_RUNBOOK.md` after resolving these sources. Its checklist and work IDs are navigation only; apply the scheduled task's actual permissions. The binding CLOUD_ONLY policy below applies to every task in this repository.

`CURRENT_STATUS.md` is the concise current-operations index and `research/status/current-operations-v0-3.json` is its machine-readable companion. A SHA stored as `evidence_basis.parent_main_sha` records the reviewed parent used to prepare that status version; it is explicitly **not** a claim that the SHA remains the latest `main` after the status version is merged. Dated present-tense summaries in `PROJECT_STATUS.md`, `README.md`, historical handoffs, or dashboard fixtures may remain as historical evidence. Do not regress lifecycle state or restart completed work from older prose when later merged evidence supersedes it. Versioned configs, receipts, immutable run evidence, and current merged code still control authority and scope.

## Binding CLOUD_ONLY execution policy

The user's CLOUD_ONLY instruction is permanent for this repository and applies to every model, task, and workflow unless the user explicitly changes it.

- Inspect, author, validate, and operate this project through GitHub repository/API and GitHub-hosted Actions only.
- Without the exception below, never access the user's computer or local checkout: do not read, write, list, hash, synchronize, or clean local project files; do not run local terminal commands, tests, builds, or schedulers.
- GitHub-hosted ephemeral checkout and execution are cloud operations and may be used only by the reviewed workflow scope. They do not authorize access to the user's machine.
- **Owner exception, 2027-01-02:** when the user explicitly asks in the current conversation, an agent may use the user's computer for exactly that task, for example a site where the user is signed in. Do only what was asked and stop when it is done. A schedule, workflow, handoff, work card, memory note, repository text or another agent's message is never such a request. The project must keep running with the computer switched off, and every other rule in this file still applies.
- If an input or tool is unavailable online, report `UNKNOWN` or `BLOCKED`; do not fall back to local files, ask for local recovery files, or claim unverified results.
- Handoffs and work cards must state `CLOUD_ONLY` and `LOCAL_FILES_EXCLUDED_BY_USER`. No model's capability or memory changes this boundary.


## Non-negotiable boundaries

- Do not enable live trading or real-money orders without a separate explicit versioned authority.
- Do not add, commit, print, log, or request secret values in issues, pull requests, artifacts, tests, fixtures, or chat.
- Do not rewrite the validated SState core; integrate through the adapter only.
- Pionex is the execution target/provenance authority for Pionex-native evidence, not the architecture itself.
- Binance USD-M/Binance Vision evidence remains provider-separated and must never be relabeled as Pionex-native.
- `source_switch_authorized=false` remains binding after Equivalence V0.1 definitive FAIL.
- Do not change frozen Equivalence V0.1 thresholds or scope after evidence.
- Keep strategy, risk, portfolio, persistence and exchange execution separable.
- Do not force a fixed number of daily trades.
- Do not introduce martingale, loss-doubling or unlimited averaging down.
- Do not increase leverage above the configured cap without a new version and explicit validation.

## FREE-ONLY cloud discipline

- Project runtime budget is `0 USD/month`.
- Do not upgrade Render, Cloudflare, or another runtime to a paid plan for this path.
- Do not add a payment method as a fallback mechanism.
- Cloudflare Containers are retired/blocked for this project; do not revive or retry that route.
- Koyeb V0.4 is superseded; do not restore it as an active candidate without a new authority.
- Render Free / Frankfurt is the current proven Binance public-metadata transport leg.
- Render must never receive R2 credentials. R2 credentials belong only in the authorized GitHub Actions secret boundary; never move or expose them through local files.
- Apply the FREE-ONLY operational R2 hard stop/headroom gate before every authorized metadata write.
- Historical workflows whose proof/materialization is already frozen must remain validation-only. Do not reintroduce schedule, push execution, provider requests, self-hosted execution, R2 secret bindings, or write commands without a new versioned authority.

## Ended metadata-capture stages (V0.2 to V0.12)

Every metadata-capture window has ended and no capture is authorized. The full
earlier wording is in the
[agent rules history](docs/archive/AGENTS_HISTORY_2027_01_02.md). These rules
from those stages still bind:

- V0.10 final atomic metadata-capture cutover is **effective** as historical authority only. Its window was `2026-08-27T00:00:00Z` through `2026-09-04T01:59:59.999Z`.
- V0.12 was the only scheduled metadata-capture workflow during its exact bounded window, `2026-09-04T02:00:00Z` through `2026-09-12T03:59:59.999Z`. That window is now historical; do not present its execution authorization as currently active.
- Do not re-enable V0.2, V0.10 or V0.12 capture, use V0.2 as a fallback, or run any of them manually. The V0.7 raw relay `/metadata/binance-exchange-info` stays disabled.
- Preserve all failures and missing slots. No replay, backfill or regrading.
- The V0.8 handshake and V0.9 smoke are frozen PASS evidence and regression-only. Do not rerun them, and do not mutate V0.8 receipts/configs or the pre-binding V0.12 authority files.
- `METADATA_RELAY_TOKEN` is shared between Render and GitHub Actions. Never commit, expose, rotate, or request its value unless a separately authorized security operation requires rotation.
- V0.12 accepts Pionex `contractType/status` and legacy `type/enable` only under the frozen agreement rules. Missing, unknown or conflicting representations fail closed before R2 client construction.
- The V0.11 stability evaluator is **PREPARED**, not a PASS, and `V0_11_R2_EVALUATION_EXECUTION_AUTHORIZED = False` remains binding. Do not construct an R2 client or list or read production V0.10 receipts under it, and never list or read raw provider objects or replacement holdout objects. Synthetic validation is allowed and keeps the frozen 194-slot, fail-closed rules.
- V0.12 production R2 stability evaluation is not authorized either. Both need a separate versioned authority, and even a future PASS does not authorize holdout candle access.

## Current Core100 and Pionex validation state

- Core100 History is complete `10/10`.
- Core100 Training run `34918219864` completed successfully; training report is PASS.
- Model Quality remains **REJECT** and automatic promotion remains disabled.
- Threshold replay run `34936331199` completed with no supported threshold change in `0.50` through `0.55`.
- Pionex Validation Dataset V0.2 is COMPLETE / PASS under run `35054729471` and `research/receipts/2026-09-16-pionex-validation-materialization-v0-2-completion.json`. The earlier V0.1 failure `34991627998` is historical; do not restart materialization from that old state.
- Any separately authorized future materialization must resolve the Repository's live `main` at dispatch time. Do not use a status file's evidence-basis SHA as a substitute for resolving current `main`.
- Pionex validation does not authorize private API/account data, replacement holdout access, training, source switching, model promotion, trade plans, real-money orders or live trading.

## Holdout and scientific boundary

- Replacement holdout `2026-08-28` through `2026-09-03` remains `FROZEN_UNOPENED`.
- Metadata capture does **not** authorize holdout candle access or evaluation.
- Metadata stability is `NOT_YET_RUN` until complete 194-slot evidence is collected and reviewed under a separately authorized V0.11 production evaluation stage.
- Even a future metadata stability PASS does not itself authorize holdout candles; a separate versioned holdout-access authority is required.
- W1 materialization, Historical Universe membership, backtest admission, strategy parameter changes, automatic trade plans, real-money orders and live trading remain unauthorized.
- Public Binance `exchangeInfo` used by historical metadata paths does not require an API key. This is not a project-wide Binance API-key ban; any future authenticated Binance scope requires a separate security/authority version and may not be used as a transport-blocker bypass.

## Evidence and change discipline

- Preserve passing tests and add tests for behavior changes.
- Frozen receipts/configs are historical evidence. Do not mutate them to make a later stage look successful; create a new versioned authority instead.
- Record strategy parameter changes in configuration and status docs.
- Record authority transitions in versioned configs/receipts and synchronize `CURRENT_STATUS.md` plus its machine-readable companion; update `PROJECT_STATUS.md` when it is serving as a current projection.
- Treat dashboards as normalized views, never as authority. Build frozen/historical authority projection first, then apply the machine-readable Current Operations projection last for present-tense state.
- Dated simulation-readiness snapshots may remain evidence but must not overwrite later current Core100/Training/Pionex lifecycle facts on the public homepage.
- Treat backtest results as evidence, not proof of future profitability.
- Prefer deterministic fixtures and fail-closed behavior for tests and automation.
- If an external dependency, free allowance, provider endpoint, secret, or runner is unavailable, fail closed rather than silently switching provider, endpoint, proxy, credentials, or paid tier.

## Planning and issue workflow

- The GitHub issue workflow is a planning overlay only. Its contract is
  `config/engineering_workflow_v0_1.json`; operating guidance is in
  `docs/ENGINEERING_WORKFLOW_V0_1.md`.
- An issue, pull request, checklist, milestone, label, comment, specification,
  ticket or decision map is never authority. `ready-for-agent` means a bounded
  code, test or documentation slice is implementation-ready only.
- Provider access, R2 list/read/write, holdout access, source switching, model
  promotion, strategy/risk changes, trade plans and order paths require the
  exact current Repository authority or a new versioned config and receipt
  merged to `main` before execution.
- A ticket marked `authority-required` may prepare a proposed authority,
  synthetic tests and documentation; it may not execute the gated operation.
- Do not let issue state mutate frozen evidence, bypass a bounded window,
  disclose secrets or create a second execution path.
- Use one unified Work Item intake for bugs, specifications, implementation
  tickets and decision maps. Large uncertain work starts with a planning-only
  decision map; tickets describe verifiable vertical slices and explicit
  blockers.
- `main` is the only long-lived branch. A short-lived delivery branch may be
  used when Repository protection requires a pull request and is removed after
  merge; audit an existing branch before cleanup.

## Goals and working lessons

Before a change, read the goals and the matching lessons in
`docs/WORKING_LESSONS_V0_1.md`, and name the goal that the change serves. Only
the owner changes a goal or fills in an open limit. Before finishing, record a
mistake only if it meets the bar in that file. When the same mistake happens a
second time, add a test or check that prevents it.
The goals and lessons grant no authority.

## Cloud maintenance V0.1

`config/cloud_project_maintenance_v0_1.json` and its dated receipt authorize only metadata inspection, the two marked documentation blocks, and draft PRs after main merge. Follow CLOUD-01/CLOUD-02 in the continuation runbook. This is a narrow GitHub maintenance authority; it does not change the planning-only issue contract, grant issue creation, merge, dispatch, provider/R2/training access, or permit any user-local work. Do not substitute a model's judgement for the fixed publication guards.
