# GitHub Paper continuous account V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0. Prepared, not active. The
[scope](../config/github_paper_continuous_v0_1.json) ships with
`execution_enabled: false`. No workflow runs this code, so merging it starts
nothing.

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

## Activation

Activation needs the owner's approval and one reviewed pull request that:

1. adds the workflow below as `.github/workflows/github-paper-continuous-v0-1.yml`;
2. sets `execution_enabled` to `true` and `status` to `OWNER_APPROVED`;
3. updates the schedule inventories, health monitoring and their tests.

Setting `execution_enabled` back to `false` stops all later cycles before any
market or ledger access.

```yaml
name: GitHub Paper continuous account V0.1
on:
  schedule:
    - cron: "37 */2 * * *"
  workflow_dispatch:
permissions: {}
concurrency:
  group: github-paper-continuous-v0-1
  cancel-in-progress: false
jobs:
  observe:
    if: github.repository == 'qookey109-pixel/crypto-autopilot' && github.ref == 'refs/heads/main' && github.run_attempt == 1
    runs-on: ubuntu-latest
    timeout-minutes: 15
    permissions:
      contents: write
    outputs:
      commit: ${{ steps.paper.outputs.commit }}
    steps:
      - uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803 # v6
        with:
          persist-credentials: false
      - uses: actions/setup-python@ece7cb06caefa5fff74198d8649806c4678c61a1 # v6
        with:
          python-version: '3.13'
      - run: python -m pip install -c requirements/ci-constraints.txt -e .
      - name: Record one Paper slot
        id: paper
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          gh auth setup-git
          python scripts/run_github_paper_continuous_v0_1.py observe
  verify:
    needs: observe
    if: needs.observe.outputs.commit != ''
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803 # v6
        with:
          persist-credentials: false
      - uses: actions/setup-python@ece7cb06caefa5fff74198d8649806c4678c61a1 # v6
        with:
          python-version: '3.13'
      - run: python -m pip install -c requirements/ci-constraints.txt -e .
      - name: Verify the pushed account from a fresh clone
        env:
          EXPECTED: ${{ needs.observe.outputs.commit }}
        run: python scripts/run_github_paper_continuous_v0_1.py verify
```
