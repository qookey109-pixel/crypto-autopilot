# Hosted D1 staged acceptance (draft, disabled)

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / PAPER ONLY. No authenticators, account IDs, live data or production authority are included here. Do not merge this isolated draft tree into main. The empty staging database exists. This runbook does not deploy anything.

## Frozen run scope

- One isolated GitHub-hosted verification, repository `qookey109-pixel/crypto-autopilot` source reference `607561e23d08e273375c42dd2cb960858d793d0d`, standard public Ubuntu runner. No schedule, external provider, R2, live execution, or public Worker. Use synthetic fixtures only. Workers Free verified current and same account; recheck current UTC-day D1 capacity against conservative limits including DDL, response timeouts and outstanding work. Stale, unknown, disputed, or incomplete evidence: abort before initializing the D1 or provider client. No charge, retries, or other resources.
- Route calls only to the exact authorized staging D1 ID in a secret-backed deployment environment pinned to the reviewed ref. Prefer binding restricted to this one DB; if using REST because no Worker is deployed, D1 Write is account-scoped, not proved database-scoped. Use only a short-lived D1-only token limited to the identified account and protected environment, and revoke it once tested. Never place the token in file contents, logs, shell args, public variables, or chat. Do not grant Worker, R2, admin, or real order privileges.
- Keep the protected environment restricted to the exact reviewed branch and approval before access. Public repository, no PR execution. Budget and target confirmation must precede first Cloudflare request; do not use the ledger to obtain the evidence that permits connecting to it. No long-lived cloud secrets, checkout persistence or artifact uploads.

## First and second process

1. Independently confirm target is the approved empty staging database. Initialize a test-only namespace with deterministic identity and fixture equity ($10,000). Schema, sample rows and receipt are synthetic and staging-only, never production genesis.
2. Call pinned paper coordinator with scripted entry and exit over a durable adapter. Capture D1 statement metadata and hash, not raw responses or account identifiers. Inject lost acknowledgement after persistent settlement; never retry within the first client.
3. Open a fresh runner process to the same namespace and immutable request ID. Assert one genesis, exactly one closed synthetic position and one cash mutation, identical immutable result, zero new objects on replay, and zero Pionex calls. Reusing the same ID with conflicting bytes must reject, preserving the original.
4. Any ambiguity, missing hosted metadata or out-of-budget result blocks. Preserve only a sanitized receipt: return codes, counts, runtime revision and observation timestamps; revoke the time-limited authorization. Do not delete or migrate data as part of this plan.

## Out of scope

No production startup, no replacement of the formal virtual account, no provider call, no credential generation by opening an unreviewed external workflow, no schedule setup. The natural production first and second runs require a separate release version, identity/clock and quota guards, and explicit scoped permission. When no qualified strategy is registered, the correct production decision is NO_TRADE, not a synthetic or forced fill.

Source references: [Cloudflare D1 API](https://developers.cloudflare.com/api/d1/methods/query/), [D1 retry handling](https://developers.cloudflare.com/d1/best-practices/retry-queries/), [GitHub environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments), [isolated integration](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/48471332392), [isolated quota negatives](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/48471490440).
