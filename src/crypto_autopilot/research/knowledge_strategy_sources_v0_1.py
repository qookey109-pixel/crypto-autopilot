"""Read Binance's published open interest for the knowledge strategy test. Nothing is stored.

The provider writes one file per coin and day with a value every five minutes. Only the last
value before each 4-hour close is kept, because the rules read nothing else.
"""

from __future__ import annotations

import csv
import io
import math
import zipfile
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from typing import Any

from crypto_autopilot.binance.vision import (
    BINANCE_VISION_BASE_URL,
    BinanceVisionEvidenceError,
    parse_checksum,
    sha256_bytes,
)
from crypto_autopilot.lineage import sha256_json

STEP_MS = 4 * 60 * 60_000
MAXIMUM_UNPACKED_BYTES = 4_000_000


def metrics_url(symbol: str, day: str) -> str:
    name = f"{symbol}-metrics-{day}.zip"
    return f"{BINANCE_VISION_BASE_URL}data/futures/um/daily/metrics/{symbol}/{name}"


def last_values(symbol: str, day: str, archive: bytes, checksum: bytes) -> dict[int, tuple[int, float]]:
    """The last open interest in coins before each 4-hour close, by that close."""

    name = f"{symbol}-metrics-{day}"
    if parse_checksum(checksum) != (sha256_bytes(archive), f"{name}.zip"):
        raise BinanceVisionEvidenceError("the open interest file differs from its checksum")
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as file:
            if file.namelist() != [f"{name}.csv"]:
                raise BinanceVisionEvidenceError("unexpected files in the archive")
            if file.getinfo(f"{name}.csv").file_size > MAXIMUM_UNPACKED_BYTES:
                raise BinanceVisionEvidenceError("the open interest file is too large")
            text = file.read(f"{name}.csv").decode("utf-8")
        output: dict[int, tuple[int, float]] = {}
        for row in csv.DictReader(io.StringIO(text)):
            moment = datetime.strptime(row["create_time"], "%Y-%m-%d %H:%M:%S")
            time_ms = int(moment.replace(tzinfo=timezone.utc).timestamp() * 1000)
            if row["symbol"] != symbol:
                raise BinanceVisionEvidenceError("the open interest belongs to another coin")
            value = float(row["sum_open_interest"] or 0)
            if not math.isfinite(value) or value <= 0:
                continue
            close = (time_ms // STEP_MS + 1) * STEP_MS
            if close not in output or output[close][0] < time_ms:
                output[close] = time_ms, value
    except (zipfile.BadZipFile, KeyError, TypeError, UnicodeDecodeError, ValueError) as error:
        raise BinanceVisionEvidenceError("the open interest file can not be read") from error
    return output


def load_open_interest(
    read: Callable[[str], bytes | None],
    spans: Mapping[str, tuple[str, str]],
    *,
    maximum_requests: int,
    maximum_missing_day_share: float | None,
    workers: int = 32,
) -> tuple[dict[str, list[tuple[int, float]]], dict[str, Any]]:
    """Read each coin from its first to its last day. A missing or rejected day stays missing."""

    jobs = []
    for symbol, (first, last) in sorted(spans.items()):
        day, end = date.fromisoformat(first), date.fromisoformat(last)
        while day <= end:
            jobs.append((symbol, day.isoformat()))
            day += timedelta(days=1)
    if 2 * len(jobs) > maximum_requests:
        raise RuntimeError("the open interest needs more requests than the plan allows")

    def one(job: tuple[str, str]) -> tuple[dict[int, tuple[int, float]] | None, int]:
        url = metrics_url(*job)
        archive = read(url)
        if archive is None:
            return None, 1
        checksum = read(url + ".CHECKSUM")
        if checksum is None:
            return None, 2
        try:
            return last_values(*job, archive, checksum), 2
        except BinanceVisionEvidenceError:
            return None, 2

    found: dict[str, dict[int, tuple[int, float]]] = {}
    missing, requests = 0, 0
    with ThreadPoolExecutor(workers) as pool:
        for (symbol, _), (rows, asked) in zip(jobs, pool.map(one, jobs), strict=True):
            requests += asked
            missing += rows is None
            own = found.setdefault(symbol, {})
            for close, point in (rows or {}).items():
                if close not in own or own[close][0] < point[0]:
                    own[close] = point
    if maximum_missing_day_share is not None and missing > maximum_missing_day_share * len(jobs):
        raise RuntimeError(f"{missing} of {len(jobs)} days of open interest are missing")
    output = {s: [rows[c] for c in sorted(rows)] for s, rows in found.items() if rows}
    return output, {
        "provider": "binance_usdm", "dataset": "metrics", "coin_days": len(jobs),
        "missing_days": missing, "coins": len(spans), "coins_without_data": sorted(set(spans) - set(output)),
        "requests": requests, "rows_sha256": sha256_json([[s, output[s]] for s in sorted(output)]),
    }
