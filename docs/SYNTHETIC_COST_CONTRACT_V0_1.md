# Synthetic backtest accounting contract V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0. Repository validation
under [the research policy](../config/strategy_research_loop_v0_1.json).
This is a regression specification for the existing LONG engine. It grants
no historical execution, holdout access, strategy registration or promotion.

## Clock and input boundary

The six constructed 15-minute candles and two explicit control signals live
in [the test](../tests/test_synthetic_cost_contract_v0_1.py). Signals at bars
0 and 3 enter at opens 1 and 4. Exits occur at bars 2 and 5. The first hits
the target, the second hits the stop. No market, archive or account input
is accepted. The test file digest identifies the fixture revision.

A future historical evaluation would need a separately frozen split, source
IDs, publication timestamps strictly before the cutoff, complete closed
targets, and a verified funding calendar per market. Select non-overlapping
periods before checking outcomes. Exclude missing and crossing periods
without replacements. [Shadow availability](SHADOW_WINDOW_PREFLIGHT_V0_1.md)
does not provide prices, funding or intraday entry bars. Its masks cannot
be substituted into this test.

## Independent reconciliation

- Start at USD 10,000. Risk 1% of prior realized equity with a raw stop of
  95. Entry at 100 incurs 2 bp adverse slippage. Quantity equals risk divided
  by the difference between 100.02 and 95.
- Raw exits 110 and 95 incur 2 bp adverse slippage. Apply 5 bp fees to
  each filled notional. Deduct slippage once through fills. The test
  independently starts with raw price movement and deducts the explicit
  slippage cost to reconcile gross P&L.
- Only matching funding events in (entry, exit] apply, using entry notional.
  The two net rates are +4 bp charged and −2 bp credited. Out-of-order input
  must reconcile. The fixture rejects missing, repeated or changed events
  before invoking the engine. This guard covers only this fixed inventory.
- Measure peak-to-trough drawdown after settlement. The engine reports
  percentage points and the ledger audit reports a fraction. Neither
  measures intrabar drawdown. Compare monetary values within USD 0.0000001
  to allow for eight-decimal engine rounding.
- JSON round-trip must preserve the ledger digest and totals. Double-counted
  slippage must fail reconciliation. Both trades together must remain
  INSUFFICIENT_SAMPLE. No ranking or historical performance follows.

## Hosted verification

Run `python -m pytest tests/test_synthetic_cost_contract_v0_1.py -q` in
the installed GitHub Actions environment. Normal CI also discovers both
tests via `python -m pytest tests -q`. They exercise the public
`run_long_backtest` and ledger audit interfaces without any workflow change.

## Signal clock regression

Run `python -m pytest tests/test_synthetic_trend_clock_v0_1.py -q` in the
same environment. The clock test uses all eight frozen intraday parameter
combinations on the three existing synthetic tapes. It checks every signal
against direct moving average slices and observes the last bar consumed at
each yield. A flat series must produce no plans.

For each non-flat combination, stop immediately before the first signal,
at that signal and one candle later. At the signal the engine must reject
the plan with `no_future_entry_bar` and preserve cash. With one additional
candle the entry must use its open. The collision fixture must take the
stop first. These checks cover constructed bars only. They establish no
historical timing, provider coverage or strategy eligibility.

## Cross-process ledger replay

Run `python -m pytest tests/test_synthetic_ledger_replay_v0_1.py -q -s` in
installed hosted CI. The test invokes the fixed batch CLI, reconstructs each
ledger with the existing engine and checks it against the batch digest.
A fresh process runs the research audit CLI on each temporary JSON ledger.
The tests compare trade counts, costs, realized drawdown, final equity and
the audit decision. A modified copy with different initial cash must fail
digest validation. Temporary fixture files are discarded at test exit.
No remote account, collector, scheduled execution or strategy admission is
involved. The log marker is `SYNTHETIC_LEDGER_REPLAY`.

## Fixed batch input integrity V0.1

The [baseline CI run](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49172536651/job/151266445345)
recorded the intact CLI input digests under `SYNTHETIC_TAPE_DIGESTS`.
The test-only change also reproduced acceptance of a missing bar in a
separate in-memory collision fixture. An increasing timestamp sequence
alone can still skip an interval.

Before the first signal, verify all three tapes. Each starts at zero and
contains 5,120 bars spaced exactly 900,000 milliseconds apart. SHA-256
covers the existing JSON sequence of timestamp, open, high, low, close and
volume for every bar in order. Each case has its own expected digest.
Reject the whole batch on mismatch. Never interpolate, trim or silently
refresh the references. A planned fixture revision needs a reviewed new
baseline.

Hosted CI runs `python -m pytest tests/test_synthetic_paper_batch.py -q`
and exercises `python scripts/run_synthetic_paper_batch.py`. The regression
removes a bar in the last case and checks that the engine was never called.
Repeated or shifted timestamps and same-length price or volume changes must
also fail. The synthetic CLI takes no external inputs. These checks imply
nothing about actual historical candle or funding coverage.

## Synthetic batch funding stress V0.1

In hosted CI run `python scripts/run_synthetic_paper_batch.py --funding-stress`.
The default command keeps its original candle-only fingerprints and rows.
The optional scenario uses the same three fixed tapes and eight parameter
combinations. It accepts no external inputs and cannot promote a candidate.

For this synthetic control only, place one event every four elapsed hours
from hour 4 through hour 1,276 inclusive. Cycle through +3, −2 and 0 basis
points. All 319 events are required, even zero rates. Check their symbol,
timestamp, order and rate before the first backtest. This constructed
calendar makes no assumption about Pionex or any historical settlement.

Each event is a JSON array of symbol, UTC milliseconds and fractional rate.
Hash the ordered list with SHA-256 over compact, sorted-key UTF-8 JSON.
The report's `funding_stress` object contains this digest, event count,
scenario version, initial cash, fees and slippage. Add the individual
`tape_sha256` to that object and hash it the same way to reproduce each
`input_sha256`. This input fingerprint is bound to the audited ledger,
including cases with no positions open at any settlement.

Run `python -m pytest tests/test_synthetic_batch_funding_v0_1.py -q -s`
for the CLI, inventory failures and reconciliation. The test rebuilds
the calendar from elapsed hours, submits it in reverse order to the engine,
and checks each ledger digest. Independently sum funding on entry notional
over (entry, exit], fees on fills and slippage on raw prices. Recalculate
settled cash and peak drawdown from raw moves. Monetary tolerances allow
for per-trade rounding. The CI marker is `SYNTHETIC_FUNDING_RECONCILED`.
These checks cover synthetic accounting only.

## Fixed synthetic execution settings V0.1

Both batch modes check the effective engine configuration before the first
signal. The report's `execution` object contains `schema` set to
`synthetic-execution-v0.1`, the complete `backtest` settings and `sha256`.
Recompute the checksum from the first two fields with sorted keys, compact
separators and UTF-8 JSON. Preserve numeric types. An omitted field or
changed default requires review before producing another batch.

The fixed synthetic run uses USD 10,000, 5 bp taker fees, 2 bp slippage,
1% risk per trade, a 3x leverage cap, a 3R daily loss limit and at most
three entries per day. Stops take precedence on a same-bar collision.
The fixture sets neither a holding timeout nor a kill-switch timestamp.
These are the existing synthetic defaults only. The original tape, input
and ledger fingerprints retain their meanings.

Funding stress snapshots the calendar once. The typed JSON digest must
match the [319-event baseline](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49374655548/job/151956527288)
as well as the exact event list. Boolean false cannot replace a zero rate.
Use the same immutable events for all 24 engine calls.

Run `python -m pytest tests/test_frozen_trials_v0_1.py -q -s` in hosted CI.
Compare `SYNTHETIC_EXECUTION_REFERENCE` with the [settings baseline](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49421328393/job/152122221594).
The tests vary each setting in isolation, check both reports and pass a
single-use calendar through the funding path. They grant no market access
or strategy eligibility.
