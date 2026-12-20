# Live Paper Run Recovery / Reconciliation V0.1

Status date: 2026-09-19

Status: **PREPARED AUDIT + RESULT-SEAL REPAIR ONLY / NO PROVIDER REPLAY**

## Purpose

Live Paper Run Coordinator V0.1 uses an append-only ledger instead of a mutable
latest pointer. That keeps normal continuation deterministic, but a process can
still crash between immutable writes.

Recovery / Reconciliation V0.1 inspects those stored objects and answers:

- is this run internally consistent and safe to continue?
- did the process stop before any committed step existed?
- is a complete step present but its final request-result seal missing?
- is evidence incomplete, forked or ambiguous and therefore unsafe to repair?

The recovery layer does not call Pionex or any other market provider.

## Read-only discovery

Paper Run Store V0.1 now exposes read-only object-id listing by kind.

Local JSON lists only `<root>/<kind>/*.json`.

R2 lists only the exact
`paper-run-store/v0.1/<kind>/` prefix through the existing R2 adapter.

This is evidence discovery only. Listing grants no execution authority.

## Objects inspected

For one explicit `run_id`, Recovery checks:

- `live-run/<run_id>`
- all matching `live-run-step/*`
- every referenced `live-state/*`
- every referenced `live-tick/*`
- matching `live-run-result/*`

Every object is reverified with the same deterministic validators used by the
Coordinator / Live Paper runtime.

## Run-chain rules

The step chain must be contiguous:

```text
sequence 1
  previous_step_id = null
  previous_state_id = run.initial_state_id

sequence N
  previous_step_id = exact step N-1 id
  previous_state_id = exact step N-1 next_state_id
```

Duplicate sequence numbers, broken previous-step lineage or broken state
lineage produce `REVIEW_REQUIRED`.

Recovery never chooses one side of a fork automatically.

## Safe repair boundary

V0.1 authorizes exactly one repair:

> create a missing immutable `live-run-result/<request_id>` seal when the
> complete run step, previous state, next state and persisted tick all exist and
> fully verify.

The repair performs:

- zero provider requests;
- zero live market-data requests;
- zero account-state mutations;
- zero state rewrites;
- zero tick rewrites;
- zero step rewrites.

It writes only the canonical request-result seal already implied by the fully
verified step.

## What is not repairable automatically

The following are review-only:

- missing referenced state;
- missing persisted tick;
- invalid/tampered step;
- duplicate/forked sequence;
- result pointing at the wrong step;
- result without a matching step;
- ambiguous valid orphan tick after the run's terminal state.

These cases may indicate a crash after provider evidence was materialized but
before the append-only commit completed.

V0.1 does not refetch current market data to guess what the interrupted result
"should have been".

## States

Possible report states:

- `RUN_CONSISTENT`
- `RUN_EMPTY_RETRY_FROM_INITIAL_STATE_SAFE`
- `MISSING_RESULT_SEALS_REPAIRABLE`
- `MISSING_RESULT_SEALS_REPAIRED`
- `REVIEW_REQUIRED`
- CLI-level `REJECT`

## CLI

Audit only:

```bash
PYTHONPATH=src python scripts/reconcile_live_paper_run_v0_1.py \
  --run-id live-paper-run-v0-1-... \
  --store-backend local \
  --local-root /absolute/path/to/paper-run-store
```

Repair only missing result seals:

```bash
PYTHONPATH=src python scripts/reconcile_live_paper_run_v0_1.py \
  --run-id live-paper-run-v0-1-... \
  --store-backend r2 \
  --repair-missing-result-seals
```

R2 credentials remain environment / secret-manager inputs.

## Manual GitHub workflow

`.github/workflows/live-paper-run-recovery-v0-1.yml` is manual-only.

It accepts:

- exact run id;
- audit-only vs missing-result-seal repair mode.

The workflow uploads the recovery report as secondary Artifact evidence even
when the report requires review.

It has no schedule trigger and performs no provider call.

## Run Slot Claim awareness

When Run Slot Claim V0.1 evidence is present, Recovery also scans
`live-run-claim/<slot_id>` objects.

- a claim with no complete verified matching step is `REVIEW_REQUIRED`;
- a claim cannot expire or be taken over;
- Recovery never retries the provider because of a claim;
- a claim that matches a complete verified step does not block the existing
  missing-result-seal repair;
- the repair still writes only `live-run-result/<request_id>`.

### CLI claim checks

The recovery CLI compares each target step with its stored claim using the
existing inventory reads. The slot identifies the prior state. Its ID alone
cannot confirm the requested tick time or candidate digest.

Before returning a clean audit or writing the first result seal, the CLI
checks the entire target run. A missing required claim, a non-boolean claim
flag or a mismatch in `tick_time_ms` or `candidate_specs_sha256` stops the
run with exit 3 and `REVIEW_REQUIRED`. Inspect `reason` and
`blocked_request_id`. No seal is written, even for an earlier complete step.
Preserve the evidence for review. Do not recreate claims or replay a provider.

Historical steps with the claim flag absent or false do not require a claim.
Any present claim still has to match. An ambiguous tick following the terminal
state still requires review, even when runs share a state. Direct callers of
the frozen recovery functions do not inherit these extra checks.

### GitHub Paper checkout verification

The GitHub ledger fixture and the V0.2 market runner share the recovery
inventory checks during checkout verification. Both writers require one
slot claim per step. A saved step cannot opt out by clearing its claim flag.
Even with a matching Git commit, inconsistent evidence must stop readback
and continuation before any new reservation, market request or push.
The checkout verifier never repairs seals or replays a provider.

Exercise the entry points with disposable Git repositories and a mocked feed
using `python -m pytest -q -s tests/test_github_paper_remote_pilot_v0_1.py tests/test_paper_market_once_v0_2.py`.
This test grants no execution authority.

### CLI agreement between committed and stored states

The CLI checks the full `tick_report.next_state` of each committed step
against both its `live-state` object and the next state inside its saved
`live-tick`. Matching state IDs alone can miss changes to genesis metadata.
JSON key order and whitespace do not matter. A boolean cannot stand in for
a position count.

A mismatch that would otherwise pass reconciliation returns exit 3,
`REVIEW_REQUIRED`, `persisted_step_state_mismatch` and `blocked_state_id`.
No result seal is written, even for an earlier step. Preserve all three
objects for inspection. This check reuses existing reads and cannot detect
a change after the last read. The frozen library remains unchanged.

### CLI pending claims

A worker can stop after reserving a slot and before saving the step. The CLI
derives the first slot key from the run header and each successor key from
the preceding step. It checks those keys during the existing claim scan.

If a listed key for this run disappears on read (`listed_claim_unavailable`)
or the payload has a missing or different run ID (`claim_run_mismatch`),
audit and repair both return exit 3 and `REVIEW_REQUIRED` before any seal
write. Inspect `blocked_slot_id`. The CLI cannot trust a request ID from
that payload. Preserve the evidence and stop without retrying.

An unlisted slot alone does not indicate an interruption. Completed steps
still require their configured claims. Unrelated runs keep their own keys.
The check adds no storage reads and cannot detect changes after the scan.

### CLI checks for interrupted tick writes

A worker can persist a tick and stop before committing the corresponding
step. Older runs may have no slot claim. During the existing scan, the CLI
compares each tick's `previous_state_id` with the last committed state, or
the header's initial state if there are no steps. Different runs can share
a state. A matching parent alone cannot prove which run wrote the tick.

Valid orphan ticks retain their existing review issues. A matching successor
with a damaged payload, mismatched embedded ID or wrong storage key also
blocks an otherwise clean audit or repair. The CLI returns exit 3 and
`REVIEW_REQUIRED` with `unverified_tick_after_terminal_state` and the verified
`blocked_state_id`. It writes no seals, including for earlier steps. Preserve
the evidence for review. Do not adopt, rename, delete or replay the tick.

This check adds no storage calls. It covers visible parent links only.
An absent object, unreadable parent link or a concurrent write after the scan
cannot be attributed by this check. The frozen reconciliation library is
unchanged.

### CLI result inventory checks

For each verified step, its request ID also identifies the result object.
When the inventory lists that key, the CLI requires a readable result for
the same run. A missing read (`listed_result_unavailable`) or a missing or
different run ID (`result_run_mismatch`) blocks the entire batch before the
first seal write. Both audit and repair return exit 3 and `REVIEW_REQUIRED`.
Preserve the objects and inspect `blocked_request_id`. Never remove a
conflicting result to make it appear missing.

A result key absent from the listing remains subject to the existing
missing-seal rules. Other runs' unrelated keys stay out of scope. This
CLI check reuses the scan and provides no snapshot isolation against a
subsequent concurrent change. Post-write readback failures still follow
the interrupted repair rules below.

## Authority

Authorized:

- read-only Run Store evidence discovery;
- deterministic run reconciliation;
- repair of missing immutable request-result seals only.

Not authorized:

- market-provider access;
- live market-data refetch;
- account mutation;
- state/tick/step rewrite;
- fork auto-resolution;
- automatic schedule;
- private exchange APIs;
- replacement holdout;
- real-money orders;
- real live trading.

### Interrupted CLI repairs

The manual workflow emits `REVIEW_REQUIRED` and exits with code 3 when a seal repair is interrupted after a write attempt. Inspect `storage_receipts` for acknowledged creates and replays. A failed readback after an acknowledged create preserves its receipt and count. If a write returned no valid receipt, `unconfirmed_result_seal_request_id` identifies it, `known_result_seal_writes` gives the acknowledged create count, and `result_seal_writes_performed` is null. Use the existing read-only audit on the exact run to resolve its state before considering any repair.
