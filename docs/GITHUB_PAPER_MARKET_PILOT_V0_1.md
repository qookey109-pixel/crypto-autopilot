# GitHub Paper public market pilot V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / FREE-ONLY. GitHub primary candidate, D1 independent backup, R2 existing governed data. This is a proposed bounded successor, not activation until reviewed main merge. Two nominal slots: 2026-12-13 10:32 and 11:32 Asia/Taipei, each 30 minute arrival window. Four total public requests maximum, two each (depth and trades), fixed BTC_USDT_PERP, no private API or strategy admission. The existing completed synthetic remote pilot must not be rerun or promoted into the new account. A dedicated new branch stores one cash-only virtual account plus public market evidence. Persist a unique remote claim before any provider attempt; failure leaves the claim pending and blocks all continuation. No force push, automatic retry, backfill, source switch, Cloudflare call, real order, or fallback. GitHub standard public runners, two five-minute jobs per slot, one MiB tracked data cap. A fresh read-only runner verifies the account and observations; no provider call on replay. The market observation is separate from the coordinator heartbeat; it is not a price-driven fill or qualified strategy. Missing first slot blocks second; stale data, missing evidence or nonempty registry stop. Time windows expire absolutely even though cron syntax is annual. Remove expired declaration in a follow-up; no replay. Candidate CI uses disposable Git and fake quotes; real market and natural schedule proof require the exact merged main. No long-running schedule or production account is granted. A subsequent separately reviewed authority is required for expansion or trading strategy qualification.

## Independent window checks

The two original triggers now have separate cron expressions. The scheduled
event selects its own slot, including when a runner starts late. Missing the
30-minute window fails before accessing the ledger or the provider. Replaying
an existing slot cannot satisfy a new run. Independent readback checks the
original claim owner and sequence before emitting the verified cash output.
An absent commit, missing output or failed verifier blocks the pass marker.

Health and Pages check both deadlines separately, including after expiry.
Only original scheduled main runs with matching job identities and the
successful cash confirmation step can display the readback amount. A missing
run after its deadline raises MISSED. A failure, duplicate, unverifiable job
or overdue verification also requires review. Health uses its existing cadence,
so notification may follow the deadline. No automatic retry or backfill.
Remove the expired workflow and its inventory entries after recording results.

## Isolated batch regression

Run `python scripts/run_synthetic_paper_batch.py` in the existing installed
GitHub CI environment. The CLI accepts no data or account inputs. A single
process checks the eight intraday trend parameter combinations on flat,
triangle and stop/target collision fixtures. Signals use closed bars only
and the existing engine applies next-bar fills, fees and slippage. The
original frozen audit screens each reconstructed fixture ledger. The 2%
stop and 4% target are regression inputs only. CI checks insufficient sample,
acceptable synthetic research and fragile outcomes. These deliberately
constructed paths cannot establish market performance or qualify a strategy.
No provider, promotion, additional schedule or production ledger writes.
