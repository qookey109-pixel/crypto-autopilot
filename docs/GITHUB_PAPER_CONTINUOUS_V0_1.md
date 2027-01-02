# GitHub Paper continuous account V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0. The owner approved the start on
2026-12-22. The [workflow](../.github/workflows/github-paper-continuous-v0-1.yml)
wakes at minute 37 of every second UTC hour. The owner can start it by hand, and
another workflow of this repository can start it with its own token.
The [scope](../config/github_paper_continuous_v0_1.json) holds the switch.

This is the recurring successor to the
[one-time acceptance](GITHUB_PAPER_MARKET_ONCE_V0_2.md). It reuses the existing
Cloud Paper loop V0.3, coordinator, slot claim, cash genesis and JSON store.
The account is virtual and starts at USD 10,000. Earlier branches, permits and
receipts stay unchanged.

## What one wake-up does

1. Checks protected `main`, the first run attempt, the switch and the strategy
   registry.
2. Reads the account from the `paper-continuous-v0-1` branch and verifies it.
3. Makes at most 23 Pionex public requests: three market-wide snapshots and up to
   twenty 60M candle windows. [Market coverage](#market-coverage) says for which coins.
4. Records one decision and adds one commit. A second job with read-only
   permission verifies that commit from a fresh clone.

GitHub delivered both December 13 events more than 14 hours late. A cron event
therefore only wakes the runner and never names the slot. A late event records
the slot that is current when it runs. Slots without a run stay missing. Their
number is stored with the next decision. Nothing is backfilled.

The UTC day has twelve windows of two hours, and each window records at most one
cycle. A second wake-up in a window ends with `WINDOW_ALREADY_RECORDED` before any
market request. A workflow that starts the account can therefore do so every hour
and does not need to know when the last cycle ran.

## Market coverage

Every coin that Pionex lists as a USDT perpetual is eligible. The snapshots cover
all of them in each cycle. The [pair list](../config/pionex_usdt_pairs_v0_1.json)
takes out stocks, funds, commodities and the coins that the owner excluded. A new
name that looks like a stock token stays out until it is listed there as a coin.

Candles are read for twenty of them: first the coins that a registered strategy
names, then the most traded ones with a spread of at most 30 basis points. All
coins would take several hundred requests per cycle, and no result would change,
because only a coin that a registered strategy names can be traded. A coin with
fewer than 200 hourly bars is reported as `LISTED_RECENTLY` and skipped. Any other
fault in one coin sets the cycle to `REVIEW_REQUIRED`, and nothing is opened.

The 23 markets behind the daily market regime stay fixed.

## Evidence for each decision

`ledger/cloud-result/<slot>.json` points to one content-addressed report. That
report holds:

- the decision and its reason codes, including `NO_ELIGIBLE_STRATEGY`;
- the per-market trace, candle hash and technical values;
- the commit of `main`, the GitHub run and the hashes of the scope, strategy
  registry and coin list;
- the account snapshot and the verified link to the previous step.

`ledger/account-record/<sha256>.json` holds one simulated trade. Account states name
a trade by that hash and do not repeat it, and a tick names its state. Read them
through `SharedRecordStore`, which returns the full objects and rejects a changed
one. The first slots were written in full and stay readable.

A commit may only add the objects of its own slot. An edit, a deletion, a
competing writer or an unexpected file stops the run. A market outage is
recorded as `REVIEW_REQUIRED` with a fixed reason code and the next wake-up
continues the same account. A crash before the push leaves no trace in the
account, only a failed GitHub run.

The [dashboard](../web/README.md#simulated-account) rebuilds its read-only account
view after each run.

## Limits

- Twelve cycles per UTC day, so at most 276 regular public requests per day. The
  daily market context below adds its own. Positions add at most six per cycle.
- 200 MiB of tracked evidence. The runner stops at the cap. It never deletes. A
  cycle adds about 80 to 90 KB, so the cap is about six to seven months away.
  The run shows a warning from 80%. GitHub advises to keep a repository below 1 GB.
- No secrets, Cloudflare, private API, orders, holdout, training or retries.

## Daily market context

`daily_market_context_v0_1.py` reads the state of the whole market once a day.
The owner approved it on December 22, and approved its use for up to 24 hours on
[December 27](../research/receipts/2026-12-27-paper-regime-validity-v0-1-authority.json).
A report without a valid state says `REGIME_UNAVAILABLE`. To stop it, set
`market_context_enabled` to `false` in one reviewed pull request. The account then continues without these requests.

**Source.** [Coin Metrics Community data](https://kb.talostrading.com/coinmetrics/packages/coin-metrics-community-data)
needs no key or account. Its license, CC BY-NC 4.0, allows public storage with
attribution for non-commercial use, so the values can stay in this public ledger.
Any commercial use needs a new source decision. The documentation names
`api.coinmetrics.io` as the root, but that host asked for a key on December 22.
The runner uses `community-api.coinmetrics.io`, which answered without one.

**What it reads.** One request returns the last 21 closed days of 42 coins. TOTAL3
is the sum of the 40 largest coins after BTC and ETH on December 21, without
wrapped or staked versions of another coin. The list is fixed in the code. It is
an approximation of the whole market, and the regime rules only use its change
over 20 days. Breadth uses 40 closed Pionex 1D bars of each of the 23 fixed markets.

**When it counts.** The first cycle in the first 12 hours of a UTC day reads the
day that just closed. The regime counts as known from that read. The later cycles
repeat it from the previous report, with the time of that read, until a newer one
replaces it. One older than 24 hours is rejected. An entry late in the day therefore
rests on a market state that is up to 24 hours old, while its prices and signal are
current. Until December 27 the limit was one hour, so 52 of the first 57 decisions
had no regime.

**If something is missing.** One missing coin, day or bar means no new regime. The report
stores a fixed reason code, the cycle still records its decision, and the next
wake-up may try again until noon UTC. The last regime stays in use until it is 24
hours old, and then there is none. Nothing is filled in.

The 21-day window is an indicator lookback, like the candles the runner already
reads. It is not a backfill: no past slot or decision is added or changed. The
report that reads a regime stores the 21 days, the response hash and the result.
The later ones store the result.

This adds at most 23 Pionex requests and 1 Coin Metrics request to a cycle. They
are not part of `provider_requests`, which counts the eight regular ones.

## From a qualified strategy to a simulated position

The strategy registry is empty, so every decision is still `NO_TRADE` or
`REVIEW_REQUIRED`. The path behind it is connected and tested with a made-up
strategy that exists only in the test file. Once a strategy is registered:

1. `load_qualified_strategies` binds the registry entry to its reviewed code, its
   qualification receipt and its passed [Shadow report](STRATEGY_SHADOW_VALIDATION_V0_1.md).
   A changed file or a missing receipt stops the run.
2. The existing router must match the strategy's family, market and regime. The
   strategy then names a stop, a target and the maximum holding time it was tested
   with, or gives no signal.
3. `plan_position_size` sizes the position from the current ask, the stop and the
   account equity. Several signals share the portfolio limits equally.
4. The existing candidate adapter, portfolio admission and Paper lifecycle decide
   on the entry. The next cycles manage the exit.

A strategy that passes every gate is registered without a further approval, as the
[owner decided on 2026-12-23](../research/receipts/2026-12-23-automatic-paper-promotion-v0-1-authority.json).
The weekly Shadow check opens the pull request with the registry entry and the receipt,
and it merges after all tests pass. This account itself never promotes a strategy.

New entries need a market regime of the last 24 hours, so every cycle can open one
after a successful daily read. Open positions are managed in every cycle, also
without market data for new entries, or after the strategy has left the registry. While
one position is open, no new one is added.

## A ledger for each strategy

The account holds one basket at a time, so it cannot show how each strategy would
have done. Each registered strategy therefore also trades alone, in
`books/<strategy_id>-<code hash>/` on the same branch, with its own virtual
USD 10,000. [strategy_ledgers_v0_1.py](../src/crypto_autopilot/paper/strategy_ledgers_v0_1.py)
uses the same engine, prices, sizing and limits.

- **Overall risk.** The account is the only place where strategies are combined.
  Its total, group and coin limits, daily limits apply to all of
  them together. The ledgers are a comparison and never change the account. Each
  ledger has the same limits for itself.
- **Horizon.** The registry entry needs `maximum_holding_ms`, the limit the strategy
  was tested with, or `null` without one. Up to 24 hours is `SHORT`, up to 7 days
  `SWING`, longer or `null` `LONG`. A signal with another limit is not taken.
- **When.** A ledger with an open position is stepped in every cycle, also after its
  strategy left the registry. The others only when the daily market context allows
  an entry. At most ten ledgers are stepped in a cycle.
- **Requests.** Two for each open position, at most 60 in a cycle. The market
  evidence is not repeated. `account_report_id` names the account report that holds it.
- **Faults.** A ledger that fails keeps its last complete slot, and the run shows a
  warning. The account and the other ledgers continue.
- **Size.** All ledgers together have their own cap of 300 MiB, and at the cap only
  the ledgers stop. A step with an open position adds about 36 KB, so three ledgers
  that always hold one reach the cap after about eight months.
- **Changed code** starts a new ledger, so two versions are never mixed.

The account checks its positions about every two hours. A strategy that has to act
within minutes cannot be judged fairly here.

## Account limits

Each report stores the measured values under `account_risk`.

| Limit | Value | Source |
| --- | --- | --- |
| Risk per trade | 1% of equity | [sizing](../config/risk_position_sizing_v0_1.json) |
| Loss per UTC day | 3 R, about 3% | sizing |
| New positions per UTC day | 3 | sizing |
| Risk in similar strategies | 2% of equity | [portfolio](../config/portfolio_admission_v0_1.json) |
| Notional per market | 1.5 times equity | portfolio |
| Total notional | 3 times equity | portfolio |
| Account drawdown | no limit; 10% below the peak is a line that is only recorded | [account](../config/paper_account_risk_v0_1.json) |

On 2027-01-02 the owner decided that simulated accounts have no limit for the
cumulative drawdown ([receipt](../research/receipts/2027-01-02-paper-account-drawdown-record-only-v0-1-authority.json)).
Every report still holds the current and the deepest drawdown, and
`drawdown_limit_passed` says when the 10% line was passed. Nothing stops there. The
stop of every trade, the daily limits and the validation standards are unchanged.

With `at_drawdown_limit` set to `STOP_NEW_ENTRIES_KEEP_EXITS_UNTIL_REVIEWED_RESET` the
account opens nothing new beyond the line and reports `REVIEW_REQUIRED` with
`ACCOUNT_DRAWDOWN_LIMIT`, until one reviewed pull request moves
`drawdown_counted_from_slot` to a later slot.

## Exit prices

The existing feed needs an unbroken tape of at most 500 recent trades. Hours
between runs cannot provide that. `candle_gap_feed_v0_1.py` replays the closed
candles between two wake-ups in time order and gives the existing lifecycle the
first bar that reaches the stop or the target. It uses the finest candle size that
covers the gap with 500 candles, from one minute (8 hours) to 60 minutes (20
days).

- A new position enters at the ask read after the decision.
- One candle that reaches both levels counts as a stop.
- The candle that spans the previous wake-up can trigger the stop only.
- An unfilled entry remainder is not filled at past prices.
- A position past its maximum holding time leaves at the bid of the first wake-up
  after the limit, if no stop or target was reached before that. The backtest
  leaves at the limit itself, so a late wake-up holds the position longer.
- A missing candle or stale order book stops the run without a result.

The recorded exit time is the wake-up that found it. The report keeps the time
of the triggering candle, the candle hash and both levels. Funding and
liquidation stay unmodeled, as in the existing lifecycle.

## Stop

Set `execution_enabled` to `false` and `status` to
`PREPARED_OWNER_APPROVAL_REQUIRED` in one reviewed pull request. Later cycles then
stop before any market or ledger access. Disabling the workflow in GitHub Actions
stops them at once. Recorded evidence stays unchanged.
