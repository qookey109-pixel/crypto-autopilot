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
