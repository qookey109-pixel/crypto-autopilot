# Full 4H breadth warmup — prepare-only successor

V0.1 accepted 21 closed 4H bars per breadth market and exposed only two
breadth points with EMA20 ready. The existing regime calculator requires
21 complete observations for its 20-bar lookback. A self-contained window
therefore needs **40** contiguous bars for each of the 23 breadth markets:
the first ready EMA20 is bar 20, leaving 21 ready points through bar 40.

The offline V0.2 validator checks the full 40-bar window and returns the
last 21 ready breadth points aligned with 21 validated BTC and ETH 4H bars.
It reuses V0.1's 15M candidate and reference checks. TOTAL3 and BTC-dominance
observations in the integration test are synthetic; the validator neither
produces nor authenticates those external fields.

The prepared [V0.4 budget](../config/cloud_paper_market_request_budget_v0_4.json)
corrects the per-slot bar count from 2,525 to **2,962** under the same
direct-fetch assumptions: 23×40 + 2×21 + 5×200 + 5×200. The number of
requests remains 48 only if every per-symbol window fits one response; that
is a design assumption, not proof of a production quota or source coverage.
Macro calls, retries, other writers and all actual account costs remain
outside that number. The prior V0.3 file remains unchanged as historical
evidence. Strategy-specific warmup may still exceed these minima.

These components run entirely on supplied in-memory fixtures. They do not
fetch or authenticate market data, alter strategy eligibility, call R2 or D1,
open holdout, change source, promote a model, or authorize runtime or a
schedule. Current provider and shared-budget gates remain closed.

## Pionex documented request constraints — 2026-11-11

The official [Klines documentation](https://pionex-doc.gitbook.io/apidocs/restful/markets/get-klines) specifies one mandatory symbol and interval per request, includes 15M, 60M and 4H intervals, and documents a maximum limit of 500 bars (default 100). Thus the 40- and 200-bar windows fit the documented per-response limit when explicitly requested, but the documented endpoint does not establish multi-symbol batching. This does not verify availability of any perpetual symbol, response freshness, gaps, current inclusion, live behavior or exact semantics; actual responses remain untested. The 48-call estimate remains conditional and above the existing 18-call per-run limit.

The provider [rate-limit documentation](https://pionex-doc.gitbook.io/apidocs/restful/general/rate-limit) states a shared IP limit of 10 weighted requests per second and that exceeding limits can result in a 429 and temporary ban. The Klines endpoint is documented with weight 1, while other endpoints may have different weights. The IP limit is not a daily allocation, a guarantee for a shared GitHub runner IP, or evidence that the project's own 18-call limit may be exceeded. Any future execution must account for concurrent workloads and fail closed on limits and incomplete data.

Possible request reduction by reusing previously validated closed 4H windows is a design candidate only: it requires separately verified freshness, integrity, restart behavior, missed-slot handling, budgets and authorization. No cache, provider request, new schedule, additional budget, or source switch is authorized by this note.


## Offline allocation at a 4H close — 2026-12-07

The [slot planner](../src/crypto_autopilot/paper/cloud_four_hour_slot_v0_1.py) reserves the full supplied position workload first.
Unknown position cost or an unaffordable basket stops the plan. The remaining
allowance is capped at 18, after other costs. A cold slot can collect a partial
set of the 25 fixed windows. Every new 4H close invalidates the previous set.
The three shared requests and four calls per new candidate are allocated only
when all missing windows fit and at least one complete candidate fits.
With no holdings and all 25 windows current, three complete candidates fit
in 15 calls. Five would require 23. A positive capacity is conditional on
validating every actual response, qualification and complete basket admission.

The prepare-only entry consumes supplied snapshots. Each reused symbol must
have the expected provider, interval, observation time and complete closed
bar grid. The evaluator revalidates the full set and enforces the supplied plan’s decision time and candidate limit before use. CI uses synthetic
inputs. Durable authenticated cache storage, its read/write budget, the real
position continuity cost and the runtime binding still require evidence.

### Refresh consistency in the offline candidate scan

Before [candidate preparation](../src/crypto_autopilot/paper/cloud_candidate_windows_v0_1.py)
replaces a supplied 4H window, it validates the old grid at its original
observation time and the new grid at the decision time. Both require explicit
units and immutable bars. For each shared opening timestamp, all five OHLCV
values must agree, including on breadth and reference markets outside the
candidate selection. A revision stops the entire scan with
`FOUR_HOUR_HISTORY_REVISED`, the market and the first conflicting timestamp
in milliseconds. Preserve both inputs for review.

A stale bar cannot supply a missing current bar. A first window or a fully
disjoint refresh must stand on its own and proves no continuity across the
gap. These [synthetic checks](../tests/test_cloud_candidate_windows_v0_1.py)
do not fetch history, authenticate a cache or change the position reserve.
