# GitHub Paper continuous account V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0. The owner approved the start on
2026-12-22. The [workflow](../.github/workflows/github-paper-continuous-v0-1.yml)
wakes at minute 37 of every second UTC hour, and the owner can start it by hand.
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
3. Reads at most eight Pionex public endpoints: three market-wide snapshots and
   up to five 60M candle windows.
4. Records one decision and adds one commit. A second job with read-only
   permission verifies that commit from a fresh clone.

GitHub delivered both December 13 events more than 14 hours late. A cron event
therefore only wakes the runner and never names the slot. A late event records
the slot that is current when it runs. Slots without a run stay missing. Their
number is stored with the next decision. Nothing is backfilled.

## Evidence for each decision

`ledger/cloud-result/<slot>.json` points to one content-addressed report. That
report holds:

- the decision and its reason codes, including `NO_ELIGIBLE_STRATEGY`;
- the per-market trace, candle hash and technical values;
- the commit of `main`, the GitHub run and the hashes of the scope, strategy
  registry and coin list;
- the account snapshot and the verified link to the previous step.

A commit may only add the objects of its own slot. An edit, a deletion, a
competing writer or an unexpected file stops the run. A market outage is
recorded as `REVIEW_REQUIRED` with a fixed reason code and the next wake-up
continues the same account. A crash before the push leaves no trace in the
account, only a failed GitHub run.

## Limits

- Twelve cycles per UTC day, so at most 96 public requests per day.
- 50 MiB of tracked evidence. The runner stops at the cap. It never deletes.
- No secrets, Cloudflare, private API, orders, holdout, training or retries.

## What it does not do

The strategy registry is empty, so every decision is `NO_TRADE` or
`REVIEW_REQUIRED`. The runner stops for review as soon as a strategy is
registered. Simulated positions still need a reviewed builder that turns a
qualified strategy into entry, stop and target values, and a reviewed change
that connects it to this runner.

## Prepared exit prices

The existing feed needs an unbroken tape of at most 500 recent trades. Hours
between runs cannot provide that. `candle_gap_feed_v0_1.py` is prepared for this
case and is not connected yet. It replays closed candles between two wake-ups in
time order and gives the existing lifecycle the first bar that reaches the stop
or the target. It uses the finest candle size that covers the gap with 500
candles, from one minute (8 hours) to 60 minutes (20 days).

- A new position enters at the ask read after the decision.
- One candle that reaches both levels counts as a stop.
- The candle that spans the previous wake-up can trigger the stop only.
- An unfilled entry remainder is not filled at past prices.
- A missing candle or stale order book stops the run without a result.

The recorded exit time is the wake-up that found it. The report keeps the time
of the triggering candle, the candle hash and both levels. Funding and
liquidation stay unmodeled, as in the existing lifecycle.

## Stop

Set `execution_enabled` to `false` and `status` to
`PREPARED_OWNER_APPROVAL_REQUIRED` in one reviewed pull request. Later cycles then
stop before any market or ledger access. Disabling the workflow in GitHub Actions
stops them at once. Recorded evidence stays unchanged.
