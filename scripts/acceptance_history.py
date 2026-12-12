"""Read-only, bounded replay of existing scheduled main archives, no signal or P&L."""
from __future__ import annotations

import hashlib
import json
import os
import statistics
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from crypto_autopilot.models import Candle
from crypto_autopilot.paper.cloud_candidate_adapter_v0_1 import (
    MARKET_SCHEMA,
    select_qualified_candidates,
    validate_strategy_registry,
)
from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state
from crypto_autopilot.paper.live_v0_1 import run_live_paper_tick, verify_live_paper_state
from crypto_autopilot.research.causal_prefix_replay_v0_1 import HOUR_MS, replay_60m_at_cutoff
from crypto_autopilot.research.prospective_shadow_continuity_v0_1 import (
    ContinuityReviewRequired,
    inspect_shadow_batch_continuity,
)
from crypto_autopilot.research.shadow_original_zip_audit_v0_1 import (
    MAX_ARCHIVE_BYTES,
    OriginalZipReviewRequired,
    verify_existing_original_zip,
)

REPO = "qookey109-pixel/crypto-autopilot"
# Scheduled runs 119..189 inclusive. Preserve the failed observation 133.
RUN_IDS = (
    42817748641, 42908634897, 42972228778, 43055880426, 43113991095, 43173597568,
    43262800727, 43342209420, 43423472051, 43495592322, 43537135515, 43590216528,
    43624476540, 43655615303, 43686123060, 43731164992, 43761467392, 43817376261,
    43930271414, 44006561324, 44093047134, 44200071703, 44259508803, 44356768032,
    44440143304, 44530870446, 44634286435, 44693934289, 44778674099, 44850697959,
    44905097916, 44952686305, 44995575272, 45042940655, 45074656653, 45132880215,
    45257475322, 45329072304, 45470931524, 45540765709, 45633670374, 45728245492,
    45833831995, 45917670478, 46010924649, 46085838492, 46123071292, 46167596897,
    46210497279, 46267357643, 46319124398, 46381702778, 46558657850, 46762128969,
    46976050560, 47240564372, 47348177254, 47445301702, 47495930154, 47546644003,
    47594375223, 47655484300, 47712233582, 47778762577, 47928737865, 48044807448,
    48188003892, 48291289676, 48461452872, 48631440931, 48762005713,
)
HORIZONS = (1, 4, 12, 24)


def github(path):
    result = subprocess.run(
        ["gh", "api", f"repos/{REPO}/actions/{path}"], check=True,
        capture_output=True, timeout=40,
    )
    return result.stdout if path.endswith("/zip") else json.loads(result.stdout)


def read_archive(pair):
    number, rid = pair
    path = f"runs/{rid}"
    run = github(path)
    if run["id"] != rid or run["workflow_id"] != 376238582 or run["run_number"] != number:
        raise ValueError("Run identity mismatch")
    if number == 133:
        if run["conclusion"] != "failure" or run["run_attempt"] != 1:
            raise ValueError("Review failed run separately")
        return {"run_number": number, "run_id": rid, "excluded": "FAILED_RUN"}, None
    listing = github(path + "/artifacts")
    jobs = github(path + "/jobs?per_page=32")
    if listing["total_count"] != 1 or jobs["total_count"] != len(jobs["jobs"]):
        raise ValueError(f"Review source inventory for {number}")
    artifact, = listing["artifacts"]
    if not 0 < artifact["size_in_bytes"] <= MAX_ARCHIVE_BYTES or artifact["expired"]:
        raise ValueError(f"Unavailable archive {number}")
    aid = artifact["id"]
    if type(aid) is not int or aid < 1:
        raise ValueError("Artifact ID")
    receipt = {"run_id": rid, "run_number": number, "head_sha": run["head_sha"],
               "created_at_utc": run["created_at"], "artifact_id": aid,
               "zip_sha256": artifact["digest"].removeprefix("sha256:")}
    raw = github(f"artifacts/{aid}/zip")
    try:
        report = verify_existing_original_zip(raw, receipt, run, artifact, jobs["jobs"])
    except OriginalZipReviewRequired as error:
        return {**receipt, "excluded": str(error)}, None
    capture = report["collection"]["capture_timestamp_ms"]
    published = int(datetime.fromisoformat(run["updated_at"]).timestamp() * 1000)
    receipt["available_ms"] = max(published, capture)
    return receipt, report


def add_bar(index, symbol, bar):
    key = (symbol, bar.time_ms)
    if key not in index:
        index[key] = bar
    elif index[key] != bar:
        index[key] = None  # Conflicting observations stay quarantined.


def forward_change(index, symbol, available, hours):
    start = (available // HOUR_MS + 1) * HOUR_MS
    bars = [index.get((symbol, start + n * HOUR_MS)) for n in range(hours)]
    if None in bars or bars[0].open <= 0:
        return None
    return 100 * (bars[-1].close / bars[0].open - 1)


def replay(sources, *, outcome_only=()):
    # Freeze the observed cohort and features before joining any later bars.
    prefixes, index, skipped = [], {}, []
    for receipt, report in sources:
        if report is None:
            continue
        record = report["collection"]
        capture = record["capture_timestamp_ms"]
        for market in record["market_evidence"]:
            symbol = market["symbol"]
            bars = [Candle(**c) for c in market["candles_60m"]]
            if bars[-1].time_ms + HOUR_MS != capture // HOUR_MS * HOUR_MS:
                skipped.append([receipt["run_id"], symbol, "STALE_PREFIX"])
                continue
            source = replay_60m_at_cutoff(bars, capture)["source"]
            if source["candle_count"] != len(bars):
                raise ValueError("Prefix count mismatch")
            prefixes.append({"run_id": receipt["run_id"], "symbol": symbol, "capture_ms": capture,
                             "available_ms": receipt["available_ms"], "sha256": source["prefix_sha256"],
                             "first_ms": bars[0].time_ms, "bars": len(bars)})
            for bar in bars:
                add_bar(index, symbol, bar)

    for market in outcome_only:
        for raw in market["candles_60m"]:
            add_bar(index, market["symbol"], Candle(**raw))

    conflicts = sum(bar is None for bar in index.values())
    accepted = []
    for item in prefixes:
        symbol = item["symbol"]
        if any(index.get((symbol, item["first_ms"] + n * HOUR_MS)) is None
               for n in range(item["bars"])):
            skipped.append([item["run_id"], symbol, "REVISED_PREFIX"])
            continue
        item["price_change_pct"] = {
            h: forward_change(index, symbol, item["available_ms"], h) for h in HORIZONS
        }
        accepted.append(item)
    metrics = {}
    for hours in HORIZONS:
        values = [p["price_change_pct"][hours] for p in accepted]
        complete = [v for v in values if v is not None]
        metrics[hours] = {"complete": len(complete), "missing": len(values) - len(complete),
                          "positive": sum(v > 0 for v in complete),
                          "median_pct": round(statistics.median(complete), 6) if complete else None}
    return {"observations": accepted, "excluded_prefixes": skipped, "horizons": metrics,
            "distinct_bars": len(index) - conflicts, "conflicts": conflicts}


def cash_control(sources):
    """Current empty-registry control on archive timestamps, never replay historical signals."""
    registry = json.loads(Path("config/cloud_paper_strategy_registry_v0_1.json").read_text())
    if validate_strategy_registry(registry):
        raise ValueError("Control only valid with empty registry")
    state = initialize_cloud_paper_state()
    count = 0
    for receipt, report in sources:
        if report is None:
            continue
        stamp = receipt["available_ms"]
        control = {"schema": MARKET_SCHEMA, "candidate_specs": [], "as_of_ms": stamp}
        selected = select_qualified_candidates(control, state, registry, allowed_base_assets=frozenset())
        if selected.status != "NO_CANDIDATES" or selected.reasons != ("NO_ELIGIBLE_STRATEGY",):
            raise ValueError("Expected explicit rejection of trading")
        tick = run_live_paper_tick(state=state, tick_time_ms=stamp,
                                   candidate_specs=selected.candidates, feed=object())
        state = tick["next_state"]
        snapshot = state["checkpoint_report"]["account_snapshot"]
        if (verify_live_paper_state(state) != tick["next_state_id"]
                or tick["state"] != "LIVE_PAPER_HEARTBEAT" or tick["provider_requests_performed"]
                or snapshot["open_position_count"] or snapshot["closed_position_count"]
                or snapshot["equity_usd"] != 10000 or state["active_session"] is not None):
            raise ValueError("Cash-only control failed")
        count += 1
    return {"mode": "TIMESTAMPS_ONLY_CURRENT_EMPTY_REGISTRY", "ticks": count,
            "trades": 0, "equity_usd": state["checkpoint_report"]["account_snapshot"]["equity_usd"]}


# The supplemental source is a single manual run. It is never passed to the
# natural-schedule continuity check or used to select the earlier cohort.
MANUAL_RUN = 48935461798
MANUAL_ARTIFACT = 16599977117
MANUAL_SHA = "436b2b8392a1d3665d21be15f131b26910a7ec38"
MANUAL_DIGEST = "9e25a47189e207bc369251aec026cf2475fce5c05ba1d06409832f7095f4e849"


def unpack_manual(raw):
    if not 0 < len(raw) <= MAX_ARCHIVE_BYTES or hashlib.sha256(raw).hexdigest() != MANUAL_DIGEST:
        raise ValueError("Manual ZIP digest mismatch")
    with ZipFile(BytesIO(raw)) as archive:
        if archive.namelist() != ["report.json"] or archive.getinfo("report.json").file_size > 2097152:
            raise ValueError("Manual ZIP layout")
        return json.loads(archive.read("report.json"))


def verify_manual(report):
    if (report["schema"] != "qookey-prospective-shadow-collection-execution-report-v0.1"
            or report["status"] != "PASS" or report["github"] != {
                "event_name": "workflow_dispatch", "ref": "refs/heads/main", "sha": MANUAL_SHA,
                "run_id": str(MANUAL_RUN), "run_attempt": "1",
            } or report["provider_requests"] != {"pionex": 8, "coinpaprika": 2, "total": 10}):
        raise ValueError("Unexpected manual report")
    record = report["collection"]
    if (report["authority"]["artifact_only_persistence"] is not True
            or record["authority"]["research_collection_only"] is not True
            or record["replay_state"]["signal_selection_performed_in_collector"] is not False
            or record["replay_state"]["outcome_evaluation_performed_in_collector"] is not False):
        raise ValueError("Not an isolated observation")
    for field in ("r2_accessed", "d1_accessed", "holdout_accessed", "training_performed",
                  "model_promotion_performed", "paper_submission_performed",
                  "real_money_order_performed", "live_trading_performed"):
        if report["authority"].get(field) is not False or record["authority"].get(field) is not False:
            raise ValueError("Unexpected authority")

    def digest(value):
        encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(encoded.encode()).hexdigest()

    if digest({k: v for k, v in record.items() if k != "record_id"}) != record["record_id"]:
        raise ValueError("Manual record hash")
    capture = record["capture_timestamp_ms"]
    symbols = record["universe_summary"]["top5_symbols"]
    if (type(capture) is not int or len(symbols) != 5 or len(set(symbols)) != 5
            or [x["symbol"] for x in record["market_evidence"]] != symbols):
        raise ValueError("Manual universe mismatch")
    for market in record["market_evidence"]:
        bars = market["candles_60m"]
        expected = [(capture // HOUR_MS - n) * HOUR_MS for n in range(240, 0, -1)]
        if (digest(bars) != market["candles_sha256"]
                or [b["time_ms"] for b in bars] != expected):
            raise ValueError("Manual candle integrity")
    return capture


def manual_source():
    run = github(f"runs/{MANUAL_RUN}")
    artifact = github(f"artifacts/{MANUAL_ARTIFACT}")
    if (run["id"] != MANUAL_RUN or run["workflow_id"] != 376238582 or run["run_number"] != 190
            or run["head_sha"] != MANUAL_SHA or run["event"] != "workflow_dispatch"
            or run["run_attempt"] != 1 or run["head_branch"] != "main"
            or run["status"] != "completed" or run["conclusion"] != "success"
            or artifact["id"] != MANUAL_ARTIFACT or artifact["workflow_run"]["id"] != MANUAL_RUN
            or artifact["name"] != f"prospective-shadow-v0-1-{MANUAL_RUN}-1"
            or artifact["expired"] is not False or artifact["digest"] != "sha256:" + MANUAL_DIGEST
            or not 0 < artifact["size_in_bytes"] <= MAX_ARCHIVE_BYTES):
        raise ValueError("Unverified manual archive")
    report = unpack_manual(github(f"artifacts/{MANUAL_ARTIFACT}/zip"))
    capture = verify_manual(report)
    created = int(datetime.fromisoformat(run["created_at"]).timestamp() * 1000)
    published = int(datetime.fromisoformat(run["updated_at"]).timestamp() * 1000)
    if not created <= capture < published + 1000 or capture - created > 180000:
        raise ValueError("Manual capture clock")
    return {"run_id": MANUAL_RUN, "event": "workflow_dispatch", "sha": MANUAL_SHA,
            "zip_sha256": MANUAL_DIGEST, "artifact_id": MANUAL_ARTIFACT,
            "available_ms": max(capture, published), "capture_ms": capture}, report


def supplement(sources, baseline, extra):
    receipt, latest = extra
    if receipt["capture_ms"] <= max(r["available_ms"] for r, report in sources if report):
        raise ValueError("Supplement must follow the frozen cohort")
    standalone = replay([extra])
    if len(standalone["observations"]) != 5 or standalone["distinct_bars"] != 1200:
        raise ValueError("Manual prefix replay incomplete")
    extended = replay(sources, outcome_only=latest["collection"]["market_evidence"])
    if extended["conflicts"] or extended["excluded_prefixes"]:
        raise ValueError("Supplement conflicts with earlier archives")
    counts = Counter()
    for before, after in zip(baseline["observations"], extended["observations"], strict=True):
        if any(before[k] != after[k] for k in before if k != "price_change_pct"):
            raise ValueError("Frozen observation changed")
        for h in HORIZONS:
            old, new = before["price_change_pct"][h], after["price_change_pct"][h]
            if old is not None and new != old:
                raise ValueError("Previously observed outcome changed")
            counts[h] += int(old is None and new is not None)
    return {"mode": "MANUAL_SUPPLEMENT_ONLY", "counts_as_scheduled": False,
            "strategy_backtest": False, "trade_authority": False,
            "source": receipt, "requests": latest["provider_requests"],
            "prefixes": standalone["observations"], "added_complete": dict(counts),
            "updated_horizons": extended["horizons"], "distinct_bars": extended["distinct_bars"],
            "new_bars": extended["distinct_bars"] - baseline["distinct_bars"],
            "cash_control": cash_control([*sources, extra])}


def main():
    if (os.environ.get("GITHUB_REPOSITORY") != REPO or os.environ.get("GITHUB_ACTIONS") != "true"
            or len(set(RUN_IDS)) != len(RUN_IDS) or len(RUN_IDS) != 71):
        raise ValueError("Expected fixed hosted replay")
    with ThreadPoolExecutor(max_workers=3) as pool:
        sources = list(pool.map(read_archive, enumerate(RUN_IDS, start=119)))
    reports = [report for _, report in sources if report is not None]
    exclusions = Counter(r["excluded"] for r, report in sources if report is None)
    print("ARCHIVES", len(reports), dict(exclusions), flush=True)
    if not reports:
        raise ValueError("No verified archives")
    try:
        continuity = inspect_shadow_batch_continuity(reports)
    except ContinuityReviewRequired as error:
        if str(error) != "REVISED_OVERLAPPING_CANDLE":
            raise
        continuity = {"status": "REVIEW_REQUIRED", "reason": str(error)}
    print("CONTINUITY", continuity["status"], continuity.get("observed_gap_count"),
          continuity.get("maximum_source_lag_minutes"), flush=True)
    result = replay(sources)
    result["control"] = cash_control(sources)
    print("CASH_CONTROL", result["control"])
    print("REPLAY", len(result["observations"]), "distinct bars", result["distinct_bars"],
          "excluded", len(result["excluded_prefixes"]), "conflicts", result["conflicts"])
    print("MARKET_CHANGE_ONLY", result["horizons"])
    output = Path("acceptance-history")
    output.mkdir()
    report = {"scope": "PARTIAL_RESEARCH_ONLY", "strategy_backtest": False,
              "execution_authority": False, "strategy_qualification": False,
              "method": "Overlapping raw open-to-close price changes from next full UTC hour "
                        "after run update. Missing or conflicting windows excluded. No signals or P&L.",
              "archives": [r for r, _ in sources], "continuity": continuity, **result}
    (output / "history.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    if not all(m["complete"] for m in result["horizons"].values()):
        raise ValueError("No complete windows for at least one horizon")
    if len(reports) != 70 or result["conflicts"] or result["excluded_prefixes"]:
        raise ValueError("Additional source exclusions require review")

    manual = supplement(sources, result, manual_source())
    print("MANUAL_VERIFIED", manual["source"], manual["requests"])
    print("MANUAL_BARS", manual["new_bars"], manual["distinct_bars"],
          [p["symbol"] for p in manual["prefixes"]])
    print("ADDED_COMPLETE", manual["added_complete"], manual["updated_horizons"])
    print("MANUAL_CASH_CONTROL", manual["cash_control"])
    (output / "manual-190.json").write_text(json.dumps(manual, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
