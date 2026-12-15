"""Measure availability only. This command cannot compute returns or admit strategies."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from crypto_autopilot.research.frozen_trials_v0_1 import (
    RESEARCH_CONFIG_SHA256,
    build_frozen_registry,
    read_frozen_policy,
)
from crypto_autopilot.strategy_edge_validation import policy_from_dict

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "research/diagnostics/shadow-119-190-coverage-v0-1.json"
POLICY = ROOT / "config/strategy_research_loop_v0_1.json"
SHA = "b6241d09e9beee90111768fe5264f47549a0a73f9b116f4e5eef1d65b0af4c37"
FUNDING_POLICY = ROOT / "config/simulation_funding_admission_v0_1.json"
FUNDING_SHA = "b9871ca38bcb69d0850effc4ea56c9e43ff710e798a73966425b000f83521f6c"
EDGE_POLICY = ROOT / "config/strategy_edge_validation_v0_1.json"
EDGE_SHA = "9055265303a55111566c5d3be2cb3c7e80e0d460e51c647cec0e0c93e02a7497"
HOUR = 3_600_000
HORIZONS = (1, 4, 12, 24)


def load_rows(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if hashlib.sha256(canonical.encode()).hexdigest() != SHA:
        raise ValueError("Coverage snapshot digest mismatch")
    rows = data["rows"]
    if [r[0] for r in rows] != [i for i in range(119, 191) if i != 133]:
        raise ValueError("Wrong archive cohort")
    return rows


def _hours(rows):
    index = defaultdict(set)
    for _, _, capture, _, markets in rows:
        # Every source was checked for 240 contiguous closed bars before projection.
        end = capture // HOUR
        for symbol in markets:
            index[symbol].update(range(end - 240, end))
    return index


def _ranges(hours):
    """Union of symbol-hours as half-open UTC millisecond intervals."""
    ranges = []
    for hour in sorted(hours):
        if ranges and ranges[-1][1] == hour * HOUR:
            ranges[-1][1] += HOUR
        else:
            ranges.append([hour * HOUR, (hour + 1) * HOUR])
    return ranges


def _summarize(events, index, horizon, *, check_mask):
    # Select non-overlapping target periods by clock alone *before* checking
    # coverage. Missing labels must not trigger a replacement selection.
    counts = Counter(complete=0, internal_gap=0, past_symbol_end=0)
    missing = defaultdict(set)
    by_market = defaultdict(Counter)
    next_hour = {}
    for available, symbol, run, mask in sorted(events):
        start = available // HOUR + 1
        end = start + horizon
        selected = start >= next_hour.get(symbol, 0)
        if selected:
            next_hour[symbol] = end
        hours = index[symbol]
        absent = set(range(start, end)).difference(hours)
        if absent:
            missing[symbol].update(absent)
        complete = not absent
        if check_mask and complete != bool(mask & (1 << HORIZONS.index(horizon))):
            raise ValueError(f"Outcome mask mismatch for run {run} {symbol} {horizon}h")
        reason = "complete" if complete else ("past_symbol_end" if end - 1 > max(hours) else "internal_gap")
        for counter in (counts, by_market[symbol]):
            counter[reason] += 1
            counter["observations"] += 1
            counter["nonoverlap_selected"] += int(selected)
            counter["nonoverlap_complete"] += int(selected and complete)
    return {**dict(counts), "markets": dict(by_market),
            "missing_symbol_hours": sum(map(len, missing.values())),
            "missing_ranges_ms": {k: _ranges(v) for k, v in sorted(missing.items())}}


def audit_coverage(rows):
    if not rows or rows[-1][0] != 190 or any(r[0] >= 190 or r[0] == 133 for r in rows[:-1]):
        raise ValueError("Manual source must appear only once at the end")
    scheduled = rows[:-1]
    if not scheduled or len({r[1] for r in rows}) != len(rows):
        raise ValueError("Missing or duplicate source")
    if any(r[3] < r[2] for r in rows) or rows[-1][2] <= max(r[3] for r in scheduled):
        raise ValueError("Unsafe publication time")
    captures = sorted(r[2] for r in scheduled)
    gaps = [b - a for a, b in zip(captures, captures[1:]) if b - a > 6 * HOUR]
    events = [(available, symbol, n, mask) for n, _, _, available, markets in scheduled
              for symbol, mask in markets.items()]
    result = {"scheduled_runs": len(scheduled), "observations": len(events),
              "gaps_over_6h": len(gaps), "max_interval_minutes": max(gaps, default=0) // 60_000,
              "manual_input_observations": 0}
    for name, sources in (("scheduled", scheduled), ("with_supplement", rows)):
        index = _hours(sources)
        result[name] = {
            "distinct_symbol_hours": sum(map(len, index.values())),
            "symbols": len(index),
            "horizons": {str(h): _summarize(events, index, h, check_mask=name == "scheduled")
                         for h in HORIZONS},
        }
    return result


def _source_spans(hours, sources):
    """Group adjacent witnessed hours without bridging holes or source changes."""
    spans = []
    for hour in hours:
        if hour not in sources:
            continue
        published, run_id = sources[hour]
        start = hour * HOUR
        if spans and spans[-1]["end_ms"] == start and spans[-1]["run_id"] == run_id:
            spans[-1]["end_ms"] += HOUR
        else:
            spans.append({"start_ms": start, "end_ms": start + HOUR,
                          "run_id": run_id, "published_ms": published})
    return spans


def _publication_index(rows, cutoff_ms):
    """Scheduled-only evidence known strictly before a proposed split."""
    if type(cutoff_ms) is not int or cutoff_ms <= 0:
        raise ValueError("Expected a positive UTC millisecond cutoff")
    visible = [r for r in rows if r[0] != 190 and r[3] < cutoff_ms]
    if any(r[3] < r[2] or not 119 <= r[0] < 190 or r[0] == 133 for r in visible):
        raise ValueError("Unsafe source or publication")
    if any(len({r[key] for r in visible}) != len(visible) for key in (0, 1)):
        raise ValueError("Duplicate scheduled source")

    # Keep the first published witness for each symbol-hour. A later archive
    # may contain the same hour but cannot make it available any earlier.
    witnesses = defaultdict(dict)
    events = []
    for number, run_id, capture, published, markets in sorted(visible, key=lambda r: (r[3], r[0])):
        boundary = capture // HOUR
        for symbol in sorted(markets):
            events.append((published, number, run_id, symbol))
            for hour in range(boundary - 240, boundary):
                witnesses[symbol].setdefault(hour, (published, run_id))

    return len(visible), witnesses, events


def coverage_before(rows, cutoff_ms):
    count, witnesses, events = _publication_index(rows, cutoff_ms)
    last_hour = {symbol: max(index) for symbol, index in witnesses.items()}
    horizons = {}
    for horizon in HORIZONS:
        next_start = {}
        counts = Counter(selected=0, crosses_cutoff=0, missing_evidence=0, complete=0,
                         witnessed_hours=0, internal_gap_hours=0, past_symbol_end_hours=0)
        targets = []
        for published, number, run_id, symbol in events:
            start = published // HOUR + 1
            end = start + horizon
            if start < next_start.get(symbol, 0):
                continue
            next_start[symbol] = end
            counts["selected"] += 1
            target = {"number": number, "run_id": run_id, "symbol": symbol,
                      "start_ms": start * HOUR, "end_ms": end * HOUR}
            if end * HOUR > cutoff_ms:
                status = "crosses_cutoff"
            else:
                sources = witnesses[symbol]
                hours = range(start, end)
                absent = [hour for hour in hours if hour not in sources]
                target["source_spans"] = _source_spans(hours, sources)
                counts["witnessed_hours"] += horizon - len(absent)
                if absent:
                    past = sum(hour > last_hour[symbol] for hour in absent)
                    counts["past_symbol_end_hours"] += past
                    counts["internal_gap_hours"] += len(absent) - past
                    status = "missing_evidence"
                    target["missing_ranges_ms"] = _ranges(absent)
                else:
                    status = "complete"
                    target["known_ms"] = max(sources[h][0] for h in hours)
                    target["source_run_ids"] = sorted({sources[h][1] for h in hours})
            counts[status] += 1
            targets.append({**target, "status": status})
        horizons[str(horizon)] = {**counts, "targets": targets}
    return {"schema": "shadow-publication-cutoff-v0.1", "before_ms": cutoff_ms,
            "scheduled_runs": count, "observations": len(events), "horizons": horizons,
            "status": "REVIEW_REQUIRED", "backtest_executed": False, "automatic_promotion": False}


def gap_inventory(rows, cutoff_ms):
    """Union missing input hours without combining horizon outcomes."""
    audit = coverage_before(rows, cutoff_ms)
    last_end = {}
    for number, _, capture, published, markets in rows:
        if number != 190 and published < cutoff_ms:
            for symbol in markets:
                last_end[symbol] = max(last_end.get(symbol, 0), capture // HOUR * HOUR)

    missing = defaultdict(dict)
    for horizon, report in audit["horizons"].items():
        for target in report["targets"]:
            symbol = target["symbol"]
            for start, end in target.get("missing_ranges_ms", []):
                for stamp in range(start, end, HOUR):
                    missing[symbol, stamp][horizon] = target["run_id"]

    spans = []
    internal = 0
    for (symbol, stamp), origins in sorted(missing.items()):
        kind = "internal" if stamp < last_end[symbol] else "trailing"
        internal += int(kind == "internal")
        if (spans and spans[-1]["symbol"] == symbol and spans[-1]["end_ms"] == stamp
                and spans[-1]["kind"] == kind and spans[-1]["target_run_ids"] == origins):
            spans[-1]["end_ms"] += HOUR
        else:
            spans.append({"symbol": symbol, "start_ms": stamp, "end_ms": stamp + HOUR,
                          "kind": kind, "target_run_ids": origins})

    return {"schema": "shadow-gap-inventory-v0.1", "before_ms": cutoff_ms,
            "scheduled_runs": audit["scheduled_runs"], "observations": audit["observations"],
            "missing_symbol_hours": len(missing), "internal_hours": internal,
            "trailing_hours": len(missing) - internal, "affected_symbols": len({s for s, _ in missing}),
            "range_count": len(spans), "ranges": spans, "status": "REVIEW_REQUIRED",
            "backtest_executed": False, "automatic_promotion": False}


def _visible_windows(rows, cutoff_ms):
    return sorted((capture // HOUR, published, number, rid, markets)
                  for number, rid, capture, published, markets in rows
                  if number != 190 and published < cutoff_ms)


def internal_context(rows, cutoff_ms):
    """Bound missing hours by the closest visible same-market capture windows."""
    inventory = gap_inventory(rows, cutoff_ms)
    windows = _visible_windows(rows, cutoff_ms)
    groups = {}
    for span in inventory["ranges"]:
        if span["kind"] != "internal":
            continue
        symbol = span["symbol"]
        same = [w for w in windows if symbol in w[4]]
        for hour in range(span["start_ms"] // HOUR, span["end_ms"] // HOUR):
            # A capture ending at E covers [E-240, E). Sort ties by publication.
            left = max(w[0] for w in same if w[0] <= hour)
            previous = next(w for w in same if w[0] == left)
            following = next(w for w in same if w[0] - 240 > hour)
            covering = [w for w in windows if hour < w[0] <= hour + 240]
            if any(symbol in w[4] for w in covering):
                raise ValueError("Internal gap conflicts with scheduled evidence")
            key = symbol, previous[3], following[3]
            group = groups.setdefault(key, {
                "symbol": symbol, "previous_run_id": previous[3], "next_run_id": following[3],
                "previous_end_ms": left * HOUR, "next_start_ms": (following[0] - 240) * HOUR,
                "other_market_only_hours": 0, "no_window_hours": 0, "hours": [],
            })
            group["other_market_only_hours" if covering else "no_window_hours"] += 1
            group["hours"].append({"start_ms": hour * HOUR, "target_run_ids": span["target_run_ids"],
                                   "other_market_run_ids": [w[3] for w in covering]})
    return {"schema": "shadow-internal-context-v0.1", "before_ms": cutoff_ms,
            "internal_hours": inventory["internal_hours"], "groups": list(groups.values()),
            "status": "REVIEW_REQUIRED", "backtest_executed": False, "automatic_promotion": False}


def trailing_context(rows, cutoff_ms):
    """Trace closed, missing hours beyond a market's last visible prefix."""
    inventory = gap_inventory(rows, cutoff_ms)
    windows = _visible_windows(rows, cutoff_ms)
    latest = {}
    for window in windows:
        for symbol in window[4]:
            if symbol not in latest or window[0] > latest[symbol][0]:
                latest[symbol] = window

    hours = []
    for span in inventory["ranges"]:
        if span["kind"] != "trailing":
            continue
        symbol = span["symbol"]
        previous = latest[symbol]
        for stamp in range(span["start_ms"], span["end_ms"], HOUR):
            hour = stamp // HOUR
            covering = [w[3] for w in windows if hour < w[0] <= hour + 240]
            # A capture at the cutoff has a closed prefix ending at floor(cutoff/H).
            # Hour t is still included at E=t+240 and drops out at E=t+241.
            hours.append({"symbol": symbol, "start_ms": stamp,
                          "target_run_ids": span["target_run_ids"],
                          "previous_run_id": previous[3], "previous_end_ms": previous[0] * HOUR,
                          "other_market_run_ids": covering,
                          "outside_prefix_at_cutoff": cutoff_ms // HOUR > hour + 240})

    other = sum(bool(row["other_market_run_ids"]) for row in hours)
    outside = sum(row["outside_prefix_at_cutoff"] for row in hours)
    return {"schema": "shadow-trailing-context-v0.1", "before_ms": cutoff_ms,
            "trailing_hours": len(hours), "affected_symbols": len({r["symbol"] for r in hours}),
            "other_market_only_hours": other, "no_window_hours": len(hours) - other,
            "outside_prefix_hours": outside, "within_prefix_hours": len(hours) - outside,
            "hours": hours, "status": "REVIEW_REQUIRED",
            "backtest_executed": False, "automatic_promotion": False}


def screen(config):
    # V0.1 metadata checks only. A later authority needs its own admission path.
    if (config["candidate_search"]["execution_authorized"] is not False
            or config["execution"]["production_dataset_execution_authorized"] is not False
            or config["execution"]["candidate_return_materialization_authorized"] is not False
            or config["authority"]["backtest_admission_authorized"] is not False
            or config["composition"]["automatic_promotion"] is not False):
        raise ValueError("Research-only policy changed")
    registry = build_frozen_registry(config)
    families = {
        "trend_following": ("slow_window", "CLOSE"),
        "mean_reversion": ("lookback", "CLOSE"),
        "breakout": ("donchian_window", "OHLC_VOLUME"),
        "volume_flow": ("cvd_window", "SIGNED_FLOW_AND_TAKER_RATIO"),
    }
    candidates = []
    for item in registry.candidates:
        window, missing = families[item.family]
        length = dict(item.parameters)[window]
        candidates.append({"id": item.candidate_id, "family": item.family, "horizon": item.horizon,
                           "declared_window": length, "fits_prefix_length_only": length <= 240,
                           "missing_from_projection": missing, "execution_authorized": False})
    return {"registry_sha256": registry.registry_sha256, "reviewed": len(candidates),
            "by_missing_input": dict(Counter(c["missing_from_projection"] for c in candidates)),
            "by_family": dict(Counter(c["family"] for c in candidates)), "candidates": candidates}


def funding_context(rows, cutoff_ms):
    """Compare symbol-hour coverage with the frozen funding scope, without reading rates."""
    count, witnesses, events = _publication_index(rows, cutoff_ms)
    raw = FUNDING_POLICY.read_bytes()
    if hashlib.sha256(raw).hexdigest() != FUNDING_SHA:
        raise ValueError("Funding scope digest mismatch")
    contract = json.loads(raw)["input_contract"]
    symbol = contract["symbol"]
    start = int(datetime.fromisoformat(contract["window_start_utc"]).timestamp()) * 1000
    end = int(datetime.fromisoformat(contract["window_end_exclusive_utc"]).timestamp()) * 1000

    sources = witnesses.get(symbol, {})
    hours = set(sources)
    common = {hour for hour in hours if start <= hour * HOUR and (hour + 1) * HOUR <= end}
    research = screen(read_frozen_policy(POLICY))
    return {
        "schema": "shadow-funding-context-v0.1", "before_ms": cutoff_ms,
        "status": "REVIEW_REQUIRED", "symbol": symbol, "funding_config_sha256": FUNDING_SHA,
        "funding_window_ms": [start, end],
        "symbol_windows": sum(event[3] == symbol for event in events),
        "distinct_symbol_hours": len(hours), "hours_inside_funding_window": len(common),
        "hours_outside_funding_window": len(hours - common),
        "outside_ranges_ms": _ranges(hours - common), "inside_ranges_ms": _ranges(common),
        "source_spans": _source_spans(sorted(hours), sources),
        "scheduled_runs": count, "observations": len(events),
        "screened_parameters": research["reviewed"], "by_family": research["by_family"],
        "research_config_sha256": RESEARCH_CONFIG_SHA256,
        "research_registry_sha256": research["registry_sha256"],
        "missing_inputs": research["by_missing_input"],
        "price_inputs_present": False, "funding_observations_read": False,
        "backtest_executed": False, "automatic_promotion": False,
    }


def _cscv_layout(update, origins, partitions):
    """Inspect contiguous UPDATE blocks without creating returns or changing row counts."""
    width, remainder = divmod(len(update), partitions)
    if remainder or not width:
        return {"remainder_rows": remainder, "rows_per_partition": None, "overlapping_cuts": None}

    # One horizon, ordered by publication, so both start and end are monotone.
    # The two adjacent targets bound the intersection at each cut.
    overlaps = []
    for offset in range(width, len(update), width):
        left, right = update[offset - 1], update[offset]
        if left["end_ms"] > right["start_ms"]:
            overlaps.append({
                "after_partition": offset // width,
                "shared_range_ms": [right["start_ms"], left["end_ms"]],
                "same_publication": origins[left["run_id"]] == origins[right["run_id"]],
                "left": [left["run_id"], left["symbol"]],
                "right": [right["run_id"], right["symbol"]],
            })
    return {"remainder_rows": 0, "rows_per_partition": width, "overlapping_cuts": overlaps}


def _disjoint_clock_bound(targets, cutoff_ms, minimum):
    """Count time capacity only. Never return a replacement sample or split."""
    # A shared interval counts at most once, even when many symbols have labels.
    closed = set()
    complete = set()
    for target in targets:
        interval = target["start_ms"], target["end_ms"]
        if interval[1] <= cutoff_ms:
            closed.add(interval)
            if target["status"] == "complete":
                complete.add(interval)

    def capacity(intervals):
        # Earliest finish leaves the most room for later half-open intervals.
        count = 0
        end = None
        for start, stop in sorted(intervals, key=lambda pair: pair[1]):
            if end is None or start >= end:
                count += 1
                end = stop
        return count

    ceiling = capacity(closed)
    return {"closed_upper_bound": ceiling, "complete_upper_bound": capacity(complete),
            "shortfall_even_ignoring_gaps": max(0, minimum - ceiling)}


def _publication_delay(splits, update_min, validation_min):
    """Count misleading row minima without changing either side of a split."""
    shortfalls = [
        (update_min - s["update_rows"], s) for s in splits
        if s["update_rows"] < update_min and s["validation_rows"] >= validation_min
    ]
    late = [s["closed_unavailable_rows"] for s in splits]
    return {
        "boundaries_with_unavailable_rows": sum(n > 0 for n in late),
        "max_closed_unavailable_rows": max(late, default=0),
        "false_passes_by_close": sum(
            s["closed_unavailable_rows"] >= gap for gap, s in shortfalls),
        "false_passes_by_inclusive_cutoff": sum(
            s["witness_at_split_rows"] >= gap for gap, s in shortfalls),
    }


def split_capacity(rows, cutoff_ms):
    """Bound counts at each publication without selecting a split or scoring any trial."""
    raw = EDGE_POLICY.read_bytes()
    if hashlib.sha256(raw).hexdigest() != EDGE_SHA:
        raise ValueError("Edge policy digest mismatch")
    policy = policy_from_dict(json.loads(raw))
    research = screen(read_frozen_policy(POLICY))
    update_min = policy.minimum_update_observations
    validation_min = policy.minimum_validation_observations
    # Coverage and origin clocks must see the same publications, even for an iterator.
    rows = tuple(rows)
    coverage = coverage_before(rows, cutoff_ms)
    origins = {rid: published for _, published, _, rid, _ in _visible_windows(rows, cutoff_ms)}
    boundaries = sorted(set(origins.values()))
    horizons = {}
    for horizon, report in coverage["horizons"].items():
        # Keep the original clock-selected targets. Completeness may remove a
        # target from the count but must never release its slot for reuse.
        complete = [t for t in report["targets"] if t["status"] == "complete"]
        by_symbol = Counter(t["symbol"] for t in complete)
        splits = []
        for split in boundaries:
            # known_ms is the last first-witness publication. An outcome
            # published exactly at the boundary is already too late for UPDATE.
            update = [t for t in complete if t["known_ms"] < split]
            validation = sum(origins[t["run_id"]] >= split for t in complete)
            # These counts explain exclusions retrospectively. They cannot enter UPDATE.
            late = [t for t in complete if t["end_ms"] <= split <= t["known_ms"]]
            layout = None
            if len(update) >= update_min and validation >= validation_min:
                layout = _cscv_layout(update, origins, policy.cscv_partitions)
            splits.append({"split_ms": split, "update_rows": len(update), "validation_rows": validation,
                           "excluded_complete_rows": len(complete) - len(update) - validation,
                           "closed_unavailable_rows": len(late),
                           "witness_at_split_rows": sum(t["known_ms"] == split for t in late),
                           "cscv": layout})
        layouts = [s["cscv"] for s in splits if s["cscv"] is not None]
        horizons[horizon] = {
            "selected": report["selected"], "complete": len(complete),
            "complete_by_symbol": dict(sorted(by_symbol.items())),
            "disjoint_clock": _disjoint_clock_bound(
                report["targets"], cutoff_ms, update_min + validation_min),
            "distinct_complete_origins": len({origins[t["run_id"]] for t in complete}),
            "max_validation_rows_after_min_update": max(
                (s["validation_rows"] for s in splits if s["update_rows"] >= update_min),
                default=None),
            "publication_delay": _publication_delay(splits, update_min, validation_min),
            "pooled_boundaries_meeting_counts": len(layouts),
            "pooled_equal_blocks": sum(x["rows_per_partition"] is not None for x in layouts),
            "pooled_equal_blocks_without_shared_hours": sum(
                x["overlapping_cuts"] == [] for x in layouts),
            "boundaries": splits,
        }
    return {"schema": "shadow-split-capacity-v0.1", "before_ms": cutoff_ms,
            "research_config_sha256": RESEARCH_CONFIG_SHA256,
            "research_registry_sha256": research["registry_sha256"],
            "edge_config_sha256": EDGE_SHA, "minimum_update_rows": update_min,
            "minimum_validation_rows": validation_min, "publication_boundaries": len(boundaries),
            "cscv_partitions": policy.cscv_partitions,
            "horizons": horizons, "status": "REVIEW_REQUIRED", "counts_only": True,
            "split_selected": False, "backtest_executed": False, "automatic_promotion": False}


def report():
    research = screen(read_frozen_policy(POLICY))
    coverage = audit_coverage(load_rows(SNAPSHOT))
    return {"schema": "shadow-window-preflight-v0.1", "snapshot_sha256": SHA,
            "research_config_sha256": RESEARCH_CONFIG_SHA256,
            "status": "REVIEW_REQUIRED", "backtest_executed": False, "automatic_promotion": False,
            "blockers": ["HISTORICAL_CAPTURE_GAPS", "COVERAGE_ONLY_NO_PRICES",
                         "NO_BACKTEST_ADMISSION", "NO_PROVEN_STRATEGY_EDGE"],
            "coverage": coverage, "screen": research}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", action="store_true")
    parser.add_argument("--before-ms", type=int, help="Scheduled coverage published before UTC ms")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--gap-inventory", action="store_true",
                      help="Deduplicate missing symbol-hours across closed targets")
    mode.add_argument("--internal-context", action="store_true",
                      help="Trace internal gaps to adjacent same-symbol capture windows")
    mode.add_argument("--trailing-context", action="store_true",
                      help="Trace trailing gaps and check 240-hour prefix boundaries at cutoff")
    mode.add_argument("--funding-context", action="store_true",
                      help="Compare scheduled BTC coverage with the frozen funding window")
    mode.add_argument("--split-capacity", action="store_true",
                      help="Bound time-separated row counts at every scheduled publication")
    options = parser.parse_args()
    if (options.gap_inventory or options.internal_context
            or options.trailing_context or options.funding_context or options.split_capacity):
        if options.before_ms is None:
            parser.error("This diagnostic requires --before-ms")
        diagnostic = gap_inventory
        if options.internal_context:
            diagnostic = internal_context
        elif options.trailing_context:
            diagnostic = trailing_context
        elif options.funding_context:
            diagnostic = funding_context
        elif options.split_capacity:
            diagnostic = split_capacity
        audit = diagnostic(load_rows(SNAPSHOT), options.before_ms)
        audit["snapshot_sha256"] = SHA
        if options.summary and options.split_capacity:
            for item in audit["horizons"].values():
                item.pop("boundaries")
                item.pop("complete_by_symbol")
        elif options.summary and options.funding_context:
            audit.pop("source_spans")
        elif options.summary and options.internal_context:
            for group in audit["groups"]:
                group.pop("hours")
        elif options.summary:
            audit.pop("hours" if options.trailing_context else "ranges")
        print(json.dumps(audit, sort_keys=True, allow_nan=False))
        raise SystemExit(0)
    if options.before_ms is not None:
        audit = coverage_before(load_rows(SNAPSHOT), options.before_ms)
        audit["snapshot_sha256"] = SHA
        if options.summary:
            for summary in audit["horizons"].values():
                summary.pop("targets")
        print(json.dumps(audit, sort_keys=True, allow_nan=False))
        raise SystemExit(0)
    result = report()
    if options.summary:
        result["screen"].pop("candidates")
        for key in ("scheduled", "with_supplement"):
            for summary in result["coverage"][key]["horizons"].values():
                summary.pop("markets")
                summary.pop("missing_ranges_ms")
    print(json.dumps(result, sort_keys=True, allow_nan=False))
