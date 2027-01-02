# Cloud Paper V0.6 draft: shared-account cutover acceptance

Status: PREPARED / NO EXECUTION AUTHORITY. Source-reviewed main: `607561e23d08e273375c42dd2cb960858d793d0d`, 2026-12-08 Asia/Taipei. CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER. Pionex public market data only for Paper; PAPER only; 0 USD. This checklist supplements the disabled V0.6 evidence-intake draft and #856; it is not an inventory of the Cloudflare account, a billing finding, or permission to use credentials or run anything.

## Route-by-route verification

| Route | Reviewed source | Required cutover evidence |
|---|---|---|
| Research Signal | `.github/workflows/research-signal-layer-v0-2.yml` runs its own R2 publisher | Reserve against the shared account before any cloud access. The same reservation must cover immutable objects, conditional pointer operations, reads and retries. Denial or expiry must leave the transport untouched. |
| Core100 weekly | `.github/workflows/binance-usdm-detailed-training-v0-1.yml` retains its separate authority | Cover the permissioned metadata reads even when there is no publication; guard any authorized result writes separately. No bootstrap rerun, holdout, or promotion. A REJECT or RUNTIME_CHANGED result is not evidence of admission. |
| Paper coordinator | `.github/workflows/live-paper-run-coordinator-v0-1.yml` | Account/route/slot-bound reservation before lookup or writes. Duplicate intent and ambiguous delivery do not open a second reservation. No simulation run as part of this draft. |
| Paper recovery | `.github/workflows/live-paper-run-recovery-v0-1.yml` | Distinguish read-only audit from existing result-seal repair; reserve lists, reads, retries and any conditional seal separately. No new account, tick, or position write in repair. |
| Research Quality | `.github/workflows/research-signal-quality-v0-1.yml`, `config/research_signal_quality_v0_1.json` | Scheduled and source-run entry routes read exact R2 keys. It is not in the writer registry and cannot be left out of the shared **Class B** budget. Cover pointer plus exact-object reads up to the existing limits, including retry/no-change cases, or independently prove that route is closed before cloud access. Do not count GitHub artifacts as R2 reads. |
| Core100 legacy manual history repair | `.github/workflows/binance-usdm-detailed-history-v0-1.yml` modes `repair-bnx-1h` and `repair-bnx-bundle` | The cron was removed, but both credential-bearing workflow paths remain declared. Resolve each original receipt and its preflight at exact main; prove closure before any client or obtain separately reviewed shared admission. At this exact main, both jobs run the retirement preflight before the credential-backed step. The original window ended 2026-10-01 00:00 UTC; the preflight rejects with `CORE100_HISTORY_ORIGINAL_WINDOW_CLOSED`. This is source evidence, not a new dispatch; recheck if the bound source or ref changes. A retired cron alone is not proof. `diagnose-bnx` is not either repair mode and is not an R2 writer. |

Entries above are not exhaustive. Enumerate all active account consumers (including external and read-only routes), verify every current authority at cutover, and capture the disposition and evidence separately per route. Never invoke a consumed or expired authority to test whether it is closed.

## Live reader gap: Research Signal Quality V0.1

At the reviewed main, the quality workflow has three independent triggers: scheduled, successful source workflow, and manual. `scripts/check_research_signal_quality.py` constructs the credential-backed R2 client without a shared reservation and installs `QualityReadAttempts` on `before-send.s3`. The meter allows at most three physical sends in one process, in order: latest pointer, exact linked manifest, exact linked payload. Repeating a request out of order is rejected. Verified no-change uses one physical GET. Neither the per-process cap nor a successful read-only run accounts for overlap across jobs.

Cutover profile: reserve **three R2 Class B physical sends per attempt**, before client construction, for all three trigger modes. Route, account, job and attempt must come from verified identity, not user input. No reads outside the existing exact-key scope, and no R2 Class A, write or Pionex authority. The shared ledger must charge a durable upper bound across concurrent attempts, including the gate's own D1 cost; do not refund after a failed or ambiguous send. Do not hard-code a daily upper bound based on cron: upstream and manual attempts can add to it. Before accepting any ramp, test missing, expired, wrong-account, replayed and concurrent reservations; test no-change and transport failures without external calls.

Status: source reviewed, **shared admission not wired**. GitHub artifact reads are a separate service. No workflow, credentials or access changed.

## Stop conditions and release evidence

1. **Closed routes:** prove denial for each route and exact checkout before a provider/R2/D1 client is constructed; assert zero external calls in an isolated test. **Retained routes:** verify same-account, same-job admission and a protected policy/clock before credentials can be used. Exercise unlisted route, altered workload, wrong account, expiry, overlap, duplicate attempt and lost response. No duplicate admission or refunded unknown usage.
2. The owner-side account check and reviewed read-only receipt must cover fixed and metered fees separately, each counter's scope and measured-through time, and every remaining reader/writer. Include Class A/B, storage, D1 query/row/index and admission's own work; retain safety margin for pending usage and response loss. Missing or stale evidence blocks all new external operations. Preserve consumed V0.5 unchanged.
3. Only after protected-main approved authority and separately bounded hosted calibration can the first Paper slot run. Verify run/attempt/slot/exact SHA; initialize one 10,000 USD virtual account; verify durable readback, then next-slot continuity and same-slot replay without a duplicate settlement. An actual Pionex-only cycle with no qualified strategy may report NO_TRADE. Do not infer success from green CI, a synthetic ledger, or a webpage deployment.
4. Schedule and Dashboard come after that evidence. Show the last actual cycle, quote time and decision, and distinguish budget blocked, missing data, NO_TRADE and not enabled.

The draft changes no workflows, secrets, schedules, live calls, formal state, or billing evidence.
