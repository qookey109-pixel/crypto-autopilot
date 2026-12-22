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

## Delivery evidence 2026-12-14

The 2026-12-13 12:30 Taipei review found no runs at that time. Both original
scheduled attempts appeared later on [main 4cb022b](https://github.com/qookey109-pixel/crypto-autopilot/commit/4cb022be59869653a2f4593b52d8fb496cc28826).
Workflow 451308819 missed both 30-minute windows. Times below are in Taipei.

| Scheduled Dec 13 | Created and run started Dec 14 | Delay to creation | Creation to observe job | Results |
| --- | --- | --- | --- | --- |
| 10:32 | [00:34:33](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49134911366) | 14h 02m 33s | 2s | [observe failed](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49134911366/job/151146323190), [verify skipped](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49134911366/job/151146425643) |
| 11:32 | [02:16:58](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49145795349) | 14h 44m 58s | 3s | [observe failed](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49145795349/job/151181029435), [verify skipped](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49145795349/job/151181139053) |

Both logs show `MISSED_SLOT_NO_ACCESS` at the [pre-access guard](https://github.com/qookey109-pixel/crypto-autopilot/blob/4cb022be59869653a2f4593b52d8fb496cc28826/scripts/run_github_paper_market_pilot_v0_1.py#L317-L320).
The pilot never reached its provider or ledger operations. There is no
independent account proof, balance, trade count or market sample to report.
The delay was already present at run creation. Its cause remains unknown.
This record grants no retry or new window.

Compare each scheduled UTC instant with its run's `created_at`, then compare
that field with the observe job's `started_at`. Separately require an explicit
`run_started_at` for a completed run. Creation alone cannot establish a start.
A queued run with no start waits until the deadline and then becomes overdue.
A completed record with missing or contradictory times remains unverified.

## Offline deadline checks

Run `python -m pytest tests/test_paper_market_deadlines_v0_1.py -q -s` in
hosted CI. Use only the disposable file transport and synthetic HTTP replies
provided by the test. The normal entry points reopen separate checkouts.
The `PAPER_MARKET_SYNTHETIC` marker describes fixture evidence only.

- A delay in the last remote ownership lookup must prevent initiating a
  reservation push at or after the exclusive deadline. A push already in
  flight can still finish later. Check ownership and time again before access.
- Reject missing, crossed, future or stale depth before requesting trades.
  Check the book again after pacing and remote verification. At 60,000 ms
  the book is within the limit. At 60,001 ms it is stale. If the book ages
  out in flight, reject the pair and leave the reservation pending.
- Only a pair captured within the window can advance the account. Preserve
  the evidence for such a pair if persistence finishes later. A fresh
  readback must confirm the same account, sequence and unchanged first slot.

These checks cannot fix late GitHub event creation. Both December slots
remain expired. A future public integration test would require separate
review and a new bounded authorization. It must isolate the account, bind
the exact revision and absolute expiry, preserve the four-request ceiling
and verify the first observation before any second one. No such test is
enabled here. The empty registry still requires zero positions.

## Health status after review

Health V0.2 lists both slots as `MISSED` and the pilot as `REVIEWED_MISS`. The
windows cannot be rerun, so an alert for them could never clear and hid new
failures behind a permanent one. The exemption names the two run IDs above. A
missing, additional, failed or different run still alerts.
