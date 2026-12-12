"""Reduce the pinned #969 report to coverage metadata, without price or signal data."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
from pathlib import Path
from zipfile import ZipFile

DIGEST = "df37a06e1ff87dfaff6acfbcd0022948a91aa0fbf7a7c7ad422ea0665c2c345a"
HOUR = 3_600_000
HORIZONS = (1, 4, 12, 24)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def extract(raw):
    require(len(raw) == 42485 and hashlib.sha256(raw).hexdigest() == DIGEST, "Wrong #969 ZIP")
    with ZipFile(io.BytesIO(raw)) as archive:
        require(sorted(archive.namelist()) == ["history.json", "manual-190.json"], "Wrong members")
        require(all(f.file_size <= 1_048_576 for f in archive.infolist()), "Oversized member")
        history = json.loads(archive.read("history.json"))
        extra = json.loads(archive.read("manual-190.json"))
    require(history["scope"] == "PARTIAL_RESEARCH_ONLY" and history["strategy_backtest"] is False
            and history["execution_authority"] is False and history["strategy_qualification"] is False
            and history["conflicts"] == 0 and history["excluded_prefixes"] == [], "Unsafe baseline")
    require(extra["counts_as_scheduled"] is False and extra["trade_authority"] is False
            and extra["strategy_backtest"] is False and extra["source"]["event"] == "workflow_dispatch",
            "Wrong supplement")
    archives = history["archives"]
    require([r["run_number"] for r in archives] == list(range(119, 190)), "Wrong archive cohort")
    require(archives[14].get("excluded") == "FAILED_RUN", "Failed run missing")
    require(len(history["observations"]) == 350 and len(extra["prefixes"]) == 5, "Wrong cohort size")
    rows = []
    for source in [*archives, dict(extra["source"], run_number=190)]:
        n, rid = source["run_number"], source["run_id"]
        if n == 133:
            continue
        group = [p for p in (history["observations"] if n < 190 else extra["prefixes"])
                 if p["run_id"] == rid]
        require(len(group) == 5 and len({p["symbol"] for p in group}) == 5, "Market inventory")
        capture = group[0]["capture_ms"]
        cover = {}
        for p in group:
            require(re.fullmatch(r"[A-Z0-9_]{1,64}", p["symbol"]), "Unexpected symbol")
            require(p["capture_ms"] == capture and p["available_ms"] == source["available_ms"]
                    and p["bars"] == 240 and p["first_ms"] == (capture // HOUR - 240) * HOUR,
                    "Unexpected prefix")
            cover[p["symbol"]] = sum(1 << i for i, h in enumerate(HORIZONS)
                                      if p["price_change_pct"][str(h)] is not None)
        rows.append([n, rid, capture, source["available_ms"], cover])
    return {"source_zip_sha256": DIGEST, "rows": rows}


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    if args.archive.stat().st_size != 42485:
        parser.error("Wrong #969 ZIP length")
    snapshot = extract(args.archive.read_bytes())
    print(canonical(snapshot))
    print("projection_sha256", hashlib.sha256(canonical(snapshot).encode()).hexdigest())
