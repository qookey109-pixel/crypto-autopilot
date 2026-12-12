"""Read-only, bounded replay of existing scheduled main archives, no signal or P&L."""
from __future__ import annotations

import json
import os
import statistics
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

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


def replay(sources):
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


if __name__ == "__main__":
    main()
