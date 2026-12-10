# GitHub-only Pionex PAPER pilot — review draft

**DESIGN_ONLY / DISABLED / NO EXECUTION AUTHORITY.** CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER. Target 0 USD, public Pionex only, PAPER only. No production change, new key, scheduled run, live order, alternate market source, promotion, or holdout.

## What is verified
- Cloudflare D1 staging passed its separate one-time test ([48513714620](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/48513714620)). A displayed zero for R2 or D1 is not live account-wide budget evidence; this design does not modify or reuse their configuration.
- With synthetic inputs only, three independent standard GitHub runners proved recovery of one 10,000 USD paper account, one settlement, no duplicate, and rejection of missing or modified checkpoint data ([48542886990](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/48542886990)). The public synthetic branch is not an approved location for usable account state.
- Existing Pionex Paper training converts order books and recent trades to features; the `paper-training.json` artifact is a report. That path is not evidence of a complete, raw, authorized tape for this pilot. Klines, old aggregates and search snippets cannot stand in for an order book plus trades. Do not access frozen datasets or ask a legacy runner to fetch again.

## Gate A: one designated no-state source preflight
This scope is proposed, not approved. Require versioned review against current exact main plus confirmed free runner and an independently verified job/clock. A distinct owner review must name the exact workflow/ref, invocation deadline and attempt 1. No reusable authority from earlier canaries. The job must fail before constructing any market client if account/cost policy, approval, exact run binding, or clock evidence is missing.

- Allow at most one request each to Pionex's documented public [depth](https://pionex-doc.gitbook.io/apidocs/restful/markets/get-depth) and [recent trades](https://pionex-doc.gitbook.io/apidocs/restful/markets/get-trades), for one repository-governed symbol. No provider key, order endpoint, authentication, redirects, retry, or fallback. Any network/response ambiguity stops the run. No Cloudflare credential, hostname, D1/R2 operation, cache upload, artifact upload or state write.
- Validate symbol, provider time, nonempty two-sided book with finite values, bounded recent trades, time ordering and duplicate-ID consistency. Report only pass/deny, request counts and test identity; no raw payload, strategy position, user identifier or private account information.
- PASS means two public reads were reachable and schema was usable at one observation. It does not prove a continuous trade tape across two cycles, strategy eligibility, durable PAPER or funds.

## Gate B: controlled PAPER slot and restart (separate review)
Before reserving a slot, confirm zero incremental cost, reviewed nonpublic state custody or other explicitly approved publication scope, exact commit, unique authenticated writer, monotonic UTC, and immutable predecessor. Only after those pass can a reviewed pilot reach market data. Before any new position, verify approved PAPER strategy and requisite context. Missing market data, stale snapshots or incomplete trade continuity halt; only a real admitted cycle that checks the registry may report NO_TRADE. A valid NO_TRADE result is acceptance evidence, not an instruction to fill a trade anyway.

Require first-run/next-run predecessor proof, unique initialization, loss-of-ack recovery, account state verification, and denied-path zero-send checks. Reporting must distinguish NO_DATA, BUDGET_BLOCKED, NO_TRADE, simulated execution, and NOT_ENABLED. No real order. Schedule activation is a separate decision after controlled end-to-end acceptance.
