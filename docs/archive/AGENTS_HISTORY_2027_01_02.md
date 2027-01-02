# Agent rules history through 2027-01-02

Sections of [AGENTS.md](../../AGENTS.md) about stages that have ended, moved here unchanged on 2027-01-02. They show what the rules said at the time and grant no authority. The rules from them that still bind are in `AGENTS.md` under "Ended metadata-capture stages".

## V0.10 historical metadata-capture authority

- PR #127 is merged on `main`; V0.10 final atomic metadata-capture cutover is **effective**.
- Historical cutover authority: `config/provider_equivalence_v0_10_final_atomic_cutover_v0_1.json` and `research/receipts/2026-08-20-provider-equivalence-v0-10-final-atomic-cutover-authority.json`.
- V0.10 is historical effective authority whose remaining schedule is retired by the reviewed V0.12 successor transition. Its workflow has no schedule and cannot be used for manual capture, replay or backfill.
- Historical V0.2 `[self-hosted, macOS, ARM64]` scheduled metadata execution is retired. Preserve its receipts and transport PASS as immutable historical authority; do not silently reactivate it or use it as automatic fallback.
- Historical V0.7 raw relay `/metadata/binance-exchange-info` remains disabled. V0.10 versioned relay path is `/metadata/v0-10/binance-exchange-info`.
- V0.8 prepared cutover/scaffold remains frozen historical evidence. Do not mutate V0.8 receipts/configs to describe the V0.10 effective state.
- V0.8 shared-secret handshake and V0.9 relay smoke are frozen PASS evidence and their workflows are regression-only; do not rerun external handshake/smoke routinely.
- `METADATA_RELAY_TOKEN` is an out-of-band shared secret between Render and GitHub Actions. Never commit, expose, rotate, or request its value unless a separately authorized security operation requires rotation.
- Exact V0.10 metadata capture window was `2026-08-27T00:00:00Z` through `2026-09-04T01:59:59.999Z`, 194 UTC hourly slots with `:17/:47` attempts.
- Preserve all V0.10 failures and missing slots without replay, backfill or regrading. Do not re-enable V0.10 or V0.2 scheduling.

## V0.12 successor metadata-capture authority

- The successor lineage is `config/provider_equivalence_v0_12_successor_metadata_window_v0_1.json` with receipt `research/receipts/2026-08-31-provider-equivalence-v0-12-successor-metadata-window-authority.json`.
- Exact protected-main lineage is append-only in `config/provider_equivalence_v0_12_successor_metadata_window_binding_v0_1.json` and its matching binding receipt; do not rewrite the pre-binding authority files after PR creation.
- V0.12 was the only scheduled metadata-capture workflow during its exact bounded window: `.github/workflows/provider-equivalence-v0-12-successor-metadata-capture.yml`.
- Its exact window was `2026-09-04T02:00:00Z` through `2026-09-12T03:59:59.999Z`, 194 UTC hourly slots with `:17/:47` attempts. That window is now historical; do not describe V0.12 as the current active scheduled path after the window.
- It reused the existing authenticated V0.10 Render raw relay without changing Render code, deployment or secrets. Render still must never receive R2 credentials.
- Frozen V0.12 authority may be retained for historical lineage, but present-tense dashboard/runtime projections must mark the bounded window as ended and must not present its execution authorization as currently active.
- Pionex `contractType/status` and legacy `type/enable` representations are accepted only under the frozen agreement rules. Missing, unknown or conflicting representations fail closed before R2 client construction.
- V0.12 production R2 stability evaluation is not authorized. It requires a separate post-window versioned authority, and even a future PASS does not authorize holdout candle access.

## V0.11 metadata-stability evaluator preparation

- PR #131 froze the deterministic V0.11 evaluator before production stability evidence is read.
- Current files: `config/provider_equivalence_v0_11_metadata_stability_evaluation_v0_1.json`, `research/receipts/2026-08-20-provider-equivalence-v0-11-metadata-stability-evaluator-prepared.json`, and `src/crypto_autopilot/provider_metadata_stability_v0_11.py`.
- V0.11 is **PREPARED**, not a metadata-stability PASS.
- `V0_11_R2_EVALUATION_EXECUTION_AUTHORIZED = False` remains binding until a separate post-window execution authority exists.
- Do not construct an R2 client, list or read production V0.10 receipts, or automatically evaluate the production window under the prepared authority.
- Synthetic validation is allowed and must preserve the frozen 194-slot rules: complete hourly coverage, exact within-slot duplicate agreement, and exact cross-window provider-vector stability.
- Missing slots, invalid receipts, normalized-vector SHA mismatch, same-slot disagreement, or cross-window vector drift must fail closed.
- V0.11 may never list/read raw provider objects or replacement holdout objects under its prepared authority.
- A future metadata-stability PASS still does not authorize holdout candle access; that requires a separate versioned authority.
