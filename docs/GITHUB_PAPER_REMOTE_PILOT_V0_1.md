# GitHub remote Paper persistence pilot V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / 0 USD / PAPER ONLY. Implements #973's **synthetic** remote gate, not a production account or market-data cycle. GitHub public repository, standard ubuntu-latest runners, at most 15 configured runner minutes, two normal pushes to one dedicated orphan fixture branch and 1 MiB tracked payload; no paid runner, artifact, Cloudflare, exchange or repository secret. The first two jobs use GitHub's ephemeral repository token for only the fixed branch in the script; the last job is read-only. Public data contain virtual fixture records, not account credentials or personal data.

The [one-shot run](../research/receipts/2026-12-12-github-paper-remote-pilot-v0-1-completion.json) has completed. Its permission is consumed. Do not dispatch it again.

The hosted regression tests use disposable Git repositories. A matching SHA alone cannot prove a valid handoff. Continue requires the audited first step at 900,000 ms. Readback requires the second step at 1,800,000 ms and cannot call the writer. A missing ledger or wrong slot must leave the checkout and remote tip unchanged.

The seed job rejects an existing branch. Each later job clones the exact commit from the preceding job. If a push has an unknown outcome, stop and inspect branch history. Retain the commit IDs. Never retry the push, reset the branch or rerun the workflow. #972 covers stale slots, corrupt heads and non-fast-forward rejection in isolation.

Keep the production strategy registry empty. Formal market-based Paper and scheduling require separate approval. D1 remains an optional backup with no automatic fallback. The governed R2 history path is unchanged.
