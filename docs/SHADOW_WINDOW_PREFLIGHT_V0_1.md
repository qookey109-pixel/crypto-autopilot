# Shadow window and candidate preflight V0.1

CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER. Research diagnostic, USD 0.
No network access in the preflight. No schedule change, trade plan, holdout,
historical universe, return matrix, execution, or admission authority.

## Reproduction

In the installed GitHub-hosted CI environment run
`python scripts/shadow_window_preflight.py --summary`. Omit `--summary`
for the per-market breakdown, missing-hour intervals and all registry rows.
Run `python -m pytest tests/test_shadow_window_preflight.py -q` for the
cohort, publication, overlap, coverage and policy tests.

The frozen input is a timing and availability projection of the
[PR 969 history receipt](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/48935669185/artifacts/16599634854).
The [one-time projection](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49002660214/job/150722810009)
verified the exact ZIP size and digest before reading the two JSON members.
The job was removed. Coverage can be recomputed from the stored projection without the original
provider archives. For a separate extraction check while this summary archive
is available, run `python scripts/project_shadow_coverage.py PATH_TO_PINNED_ZIP`
in an authorized hosted job. The canonical SHA-256 must match the preflight.
No price changes or raw bars are included in this projection.

Rows contain the run number, run ID, capture time and publication time in UTC
milliseconds, then the symbol map. The low four bits flag observed 1, 4, 12
and 24 hour outcomes respectively. Each verified prefix covers 240 consecutive
closed hourly bars ending at the UTC hour boundary before or at capture.
The preflight rebuilds a union per symbol and checks each scheduled flag.
Run 133 failed. Run 190 only extends outcome availability. Neither contributes
to the 350 scheduled observations from 70 runs.

## Interpretation

The outcome starts at the first UTC hour strictly after publication.
One missing hour excludes the entire target period. For each symbol and
horizon the clock selects non-overlapping targets before looking at missing
data. Counts are coverage diagnostics, not independent trades. The full
report merges the missing hours by symbol into half-open intervals
[start_ms, end_ms). Overlapping windows never double-count a missing hour
within the same horizon and symbol. A target extending past the last known
symbol hour is counted under past_symbol_end even if it also has a hole.
Missing ranges are an audit inventory only. Do not backfill or rerun.

The declared lookback comparison tests only the size of one window.
The 120 configurations still lack executable market inputs in this projection.
Close-based families need close prices, breakout also needs OHLC and volume,
and volume flow needs signed flow and taker shares. The separate intraday
strategy's 15-minute entry timing cannot be inferred from hourly bars.
No horizon is mapped to an investment holding period. No thresholds change.
A separately reviewed data and execution scope, independently verified
chronology and complete strategy evidence are prerequisites for evaluation.

## Publication cutoff audit V0.1

Use `python scripts/shadow_window_preflight.py --before-ms 1797052711001 --summary`
to reconcile scheduled evidence just after the manual publication. Run 190
is always excluded in this mode. Omit `--summary` for selected targets,
their originating run IDs and the first published sources covering each
complete target. The default report remains unchanged.

The positive UTC millisecond cutoff is exclusive for publications. Only the
pinned availability projection is used. Final outcome masks are ignored.
Selection is per symbol and horizon, before checking missing hours. A target
ending after the split is counted separately from a closed period lacking
published evidence. For complete targets, known_ms is the latest of the
first publication times of all required hours. No earlier split may use
that target until after known_ms. Counts describe recorded availability
only. This does not choose a training split, read a holdout or compute returns.

For closed targets, `source_spans` maps each covered half-open UTC range to
the first scheduled publication and run ID, including partial targets.
Adjacent hours from one source share a span. Each missing hour is classified
relative to the last visible hour of its own symbol. An internal gap has a
later observed hour. A trailing gap extends beyond available history.
Neither classification establishes why an hour is absent.

Within each horizon the witnessed, internal gap and trailing hour counts
sum to the horizon times the number of selected closed targets. Crossing
targets contribute no hours. Do not pool counts across horizons. The hosted
CLI regression checks every span against the pinned capture intervals and
prints the compact report under `SHADOW_CUTOFF_HOURS`.

## Missing input inventory V0.1

Run `python scripts/shadow_window_preflight.py --before-ms 1797052711001 --gap-inventory --summary`
for the number of unique missing symbol-hours among selected closed targets.
Omit `--summary` for half-open UTC millisecond ranges. The cutoff is mandatory.
This mode uses the same pinned projection, excludes run 190 and never requests
or fills missing values. The other report modes are unchanged.

The Python functions `gap_inventory`, `internal_context` and `trailing_context`
each accept a single-pass iterable. Each call reads the input once and uses
the same visible scheduled rows for target selection, gap classification
and source IDs. Pass a fresh iterator to each call. The hosted tests compare
all three reports from reverse-order iterators with the full CLI output
and check a delayed publication at its timestamp and one millisecond later.

Each symbol-hour appears once even if multiple horizons need it. Ranges split
at a change in symbol, gap type or target ownership. The keys of
`target_run_ids` are horizons in hours and the values identify the original
scheduled observations that need that input. They do not identify sources
for the absent bars. Internal gaps precede later visible bars for that symbol.
Trailing gaps extend beyond its last visible hour. This inventory cannot
establish a missing bar's cause, the number of trades or an entry price.

Run `python -m pytest tests/test_shadow_window_preflight.py -q` in hosted CI
to check CLI errors, overlapping horizons, delayed publication, manual exclusion
and an independent expansion of the frozen capture intervals.

## Internal gap context V0.1

Run `python scripts/shadow_window_preflight.py --before-ms 1797052711001 --internal-context --summary`
in hosted CI. Omit `--summary` for the missing hours, originating target runs
and overlapping captures of other markets. This mode excludes trailing gaps
and the manual supplement. Each group identifies the nearest earlier and later
240-hour windows for the same symbol published before the exclusive cutoff.
When boundaries tie, the first publication wins, then the lower run number.

Only missing hours needed by selected closed targets count. The entire interval
between the two windows may be longer. A covered hour for another symbol cannot
supply a missing price. An hour without a window means none in this projection,
not that a particular collection job failed. Neither category establishes why
a market was absent or grants permission to fetch it. Reconcile both modes via
`python -m pytest tests/test_shadow_window_preflight.py -q`.

## Trailing gap context V0.1

Run `python scripts/shadow_window_preflight.py --before-ms 1797052711001 --trailing-context --summary`
in hosted CI. Omit `--summary` to trace each missing symbol-hour after the
last visible same-market prefix to its target runs, that prefix and any
overlapping scheduled runs for other markets. Ties use the same publication
and run-number order as internal gaps. Run 190 and publications at or after
the cutoff are excluded.

The two pairs of counts describe the same hours. Do not add the pairs together.

- Other-market-only and no-window counts describe actual published coverage
  in the projection. Neither explains a missing market.
- Within-prefix and outside-prefix counts describe the time interval alone.
  A 240-hour prefix ending at the cutoff rounded down to UTC hour E covers
  [E−240h, E). An older hour cannot appear in a new 240-hour capture at or
  after that cutoff. An earlier capture could still be published later.

This calculation creates no capture or price and grants no permission to
collect, fill or admit data. Run `python -m pytest tests/test_shadow_window_preflight.py -q`
to verify publication boundaries, manual exclusion and the inventory match.

## Publication clock regression V0.1

Run `python -m pytest tests/test_shadow_publication_clock_v0_1.py -q -s` in
hosted CI. The test compares the normal cutoff diagnostic against a stream
that receives one scheduled publication at a time. It checks all 70 distinct
publication times P at two exclusive cutoffs, P and P + 1 millisecond.
Only the second may use the new publication. The CLI also runs at the exact
last scheduled publication, where only 69 runs should be visible.

For each 1, 4, 12 and 24 hour horizon, select non-overlapping target windows
by publication time before looking at availability. Require the same target
IDs and intervals in both computations. A crossing target has no label
evidence. A closed target with missing hours keeps its place. Complete
coverage requires a first published witness for every hour, with the last
such publication strictly before the cutoff. Neither final masks nor the
manual supplement contribute to the reference stream.

The `SHADOW_PUBLICATION_CLOCK` log records the number of cutoffs and the
number of previously incomplete closed targets first covered at publication,
separately by horizon. These counts illustrate when a retrospective join
could introduce look-ahead. They do not select a training split or measure
strategy performance. The test uses only the pinned availability projection.

## Funding window comparison

In the installed GitHub CI environment run
`python scripts/shadow_window_preflight.py --funding-context --before-ms 1797052711001 --summary`.
Omit `--summary` to trace each continuous span to its first published run.
Run `python -m pytest tests/test_shadow_funding_context_v0_1.py -q -s` for
a separate reconstruction and the `SHADOW_FUNDING_CONTEXT` log.

The input is the pinned availability projection. The comparison uses the
[prepared funding contract](../config/simulation_funding_admission_v0_1.json)
with the digest from its [receipt](../research/receipts/2026-09-11-simulation-funding-admission-v0-1-prepared.json).
Count a closed hour once for the exact contract symbol. Its full interval
must fit inside the funding window. Exclude manual runs and publications at
or after the cutoff. A match establishes only time overlap. Never infer a
rate, fill a gap with zero, or substitute the rate from a different hour.

At the cutoff above, 70 published BTC prefixes give 982 distinct hours
from 2026-10-31 12:00 through 2026-12-11 10:00 UTC, end exclusive. None
overlap the August 1 to August 28 UTC funding scope. The 316 missing
symbol-hours across all markets refer to target coverage in the gap
inventory and are counted separately.

The 120 research parameter sets include 24 trend configurations. The
projection lacks prices. Evaluating any of them would first require approved
price and funding evidence for the same symbol and period, a reviewed
chronological split and separate admission. No return calculation, strategy
registration, provider read or backfill occurs here.

## Chronological split capacity V0.1

In installed GitHub-hosted CI run
`python scripts/shadow_window_preflight.py --split-capacity --before-ms 1797052711001 --summary`.
Omit `--summary` for every boundary and the complete target counts by symbol.
Use `python -m pytest tests/test_shadow_split_capacity_v0_1.py -q -s` to
compare UPDATE against prefixes with later publications removed.

This diagnostic asks how many already selected, non-overlapping targets could
appear on each side of a time split. It uses the minimum row counts from the
[frozen edge policy](../config/strategy_edge_validation_v0_1.json) pinned by
its [receipt](../research/receipts/2026-08-28-strategy-edge-validation-v0-1-prepared.json).
For each horizon, keep the selection clock running across the boundary.
Consider every distinct scheduled publication S before the outer cutoff.
Publications tied at S stay together.

- UPDATE requires every target hour to have a published witness strictly before S.
- VALIDATION requires an origin published at or after S and complete coverage
  published strictly before the outer cutoff.
- Exclude earlier origins whose outcomes only become known at S or later.
  Do not replace them, restart selection or count missing labels as zero.

For a nonempty validation side, moving an intermediate boundary forward to
the next publication keeps its validation origins and can only increase the
UPDATE count. The sweep therefore covers the most generous counts for every
such grouping. A null validation maximum means no tested publication had
enough UPDATE rows. Zero means the UPDATE minimum was possible but no
complete validation row remained.

The pooled count is an optimistic upper bound of one row per complete
symbol target. Markets can share a publication and common risk. Neither
independence nor a return matrix follows from that count. Inspect distinct
origin times and single-symbol totals separately. Never pool horizons.
No split is chosen, no price or funding input is read, and all existing
gates including disjointness and costs still apply.

### How many closed targets were still unavailable?

A closed candle can appear in an archive published later. For each split S,
`closed_unavailable_rows` counts only targets complete by the outer cutoff
with `end_ms <= S <= known_ms`. The subset `witness_at_split_rows` first
became complete exactly at S. Both counts are retrospective. Neither enters
UPDATE. Targets still incomplete at the outer cutoff contribute to neither.

For provenance, run the same `--before-ms` command without `--split-capacity`
or `--summary`. Filter the complete targets for the horizon by that inequality.
Their `run_id` and `symbol` identify the origin. The last publication time
among the first witnesses in `source_spans` determines `known_ms`.

The `publication_delay` summary counts affected boundaries and the largest
overstatement at any one boundary. Two comparisons keep VALIDATION fixed
and require both row minima. `false_passes_by_close` counts extra boundaries
that would appear to qualify if closing by S sufficed for UPDATE.
`false_passes_by_inclusive_cutoff` counts the subset caused by allowing
publication exactly at S. Do not add these numbers or treat qualifying
row counts as a statistical pass. A target can recur across boundaries.

The hosted regression compares each split with a physically truncated
publication history. The next strict prefix reveals exactly how many rows
the tied publications supplied. See `SHADOW_PUBLICATION_DELAY` in CI.

### Equal UPDATE partitions

The [edge validator](../src/crypto_autopilot/strategy_edge_validation.py)
requires the UPDATE matrix to divide evenly into eight contiguous blocks for
combinatorially symmetric cross-validation (CSCV). Inspect this shape only
when both row minima are met. Leave VALIDATION untouched. Keep every complete
UPDATE row in publication order, including its original run and symbol.
Do not drop rows, pad blocks or move a cut to resolve a remainder.

In the full report, a null `cscv` means a row minimum was missed. For an
uneven UPDATE count, `remainder_rows` reports the excess and the block size
and overlap list are null. For equal blocks, each overlapping cut identifies
the adjacent run IDs and symbols, the shared half-open UTC interval and
whether both origins were published together. Equal-length targets are
ordered by start time, so the last target on the left and the first on the
right bound all shared hours. An end exactly at the next start is safe
for this interval check. The CLI regression independently intersects the
complete sets of hours on either side of every cut.

`pooled_equal_blocks` counts boundaries meeting both minima and exact
divisibility. `pooled_equal_blocks_without_shared_hours` further excludes
cuts sharing target hours across markets. This last count is a timing
diagnostic only. Independence, feature lookback, publication delays within
blocks, strategy evidence and formal partition integrity remain separate.
No overfitting probability is calculated from the projection.

### How much time coverage is available across markets?

The same `--split-capacity` report includes a separate `disjoint_clock`
diagnostic. It assumes at most one observation for a given target interval
across markets and no shared target hours anywhere. This is a sensitivity
check, not an additional policy gate. The pooled results stay unchanged.

For each horizon, start from the original per-market selection. Count the
maximum number of mutually disjoint, closed intervals. Taking the earliest
end leaves at least as much room for later intervals as any other first
choice. Intervals that just touch may both count. CI checks the result with
a separate dynamic program that keeps simultaneous markets in its input.

- `closed_upper_bound` ignores gaps for an optimistic ceiling. It never
  credits an unfinished window or creates evidence.
- `complete_upper_bound` additionally requires at least one market with all
  hours witnessed before the cutoff. It does not require all markets to be
  complete. Neither number is a usable sample or an independence claim.
- `shortfall_even_ignoring_gaps` compares the closed ceiling with the sum
  of the frozen UPDATE and VALIDATION minima. It shows how far timing alone
  falls short under this assumption. It is not a count of required runs.

The calculation returns counts only. No rows are replaced, no split is
selected, and no coverage, schedule or execution authority changes.

## Frozen research inputs

The default report, `--funding-context`, `--split-capacity` and both
[synthetic batch modes](SYNTHETIC_COST_CONTRACT_V0_1.md) check the same
[research configuration](../config/strategy_research_loop_v0_1.json).
Verify its exact bytes against the [preparation receipt](../research/receipts/2026-08-28-strategy-research-loop-v0-1-prepared.json).
This also covers the paper audit seed, which does not affect candidate IDs.

Before selecting the eight intraday trend cases, recompute the digest of
all 120 ordered candidate payloads. Use compact JSON with sorted object keys
and preserve list order. Require agreement with the registry's own digest
and the original [SHADOW_PREFLIGHT output](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/49256132761/job/151538146551).
IDs contain an ordinal, so counting distinct IDs alone misses duplicate
hypotheses. Never refresh the reference from the input under review.

Reports include `research_config_sha256`. Compare `screen.registry_sha256`
in the default report, `research_registry_sha256` in funding and split reports,
and `registry_sha256` in the synthetic batch. The shared identifiers cover
the trial definitions only. They do not map the Shadow time horizons to
holding periods, supply prices or make synthetic results historical.

In hosted CI run `python -m pytest tests/test_frozen_trials_v0_1.py -q -s`.
A one-byte change in a temporary copy, a reordered candidate list or an
incorrect claimed digest must stop the affected reports before signal
generation. The timing-only gap inventory does not require a trial grid.
