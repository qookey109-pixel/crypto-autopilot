"""One simulated book for each qualified strategy that trades many coins.

The shared Paper account holds one basket of long positions at a time. A strategy that holds
many coins, shorts or two legs therefore gets its own book of virtual money. The book runs the
same frozen code as the Shadow window. Each UTC day is calculated from closed prices and is
stored once, so a late run changes when a result is seen but not the result.

Nothing here sends an order or reads the shared account.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.paper.account_risk_v0_1 import AccountRiskPolicy
from crypto_autopilot.paper.qualified_entries_v0_1 import read_receipt
from crypto_autopilot.research.account_replay_v0_1 import AccountRun, Position, Replay
from crypto_autopilot.research.account_shadow_v0_1 import (
    CONTRACT,
    REGISTRY,
    REPLAYS,
    Loader,
    load_registered,
    with_id,
)
from crypto_autopilot.research.strategy_promotion_v0_1 import AUTHORITY, _dump
from crypto_autopilot.research.strategy_shadow_v0_1 import PASSED

CONFIG = "config/paper_account_books_v0_1.json"
SCHEMA = "qookey-paper-account-books-v0.1"
DAY_SCHEMA = "qookey-paper-account-book-day-v0.1"
DAY_MS = 86_400_000
ACTIVE, STOPPED = "ACTIVE", "STOPPED_AT_DRAWDOWN_LIMIT"


class BookError(ValueError):
    """A registration or a stored book that cannot be trusted."""


def load_books(
    config: Mapping[str, Any], root: Path, replays: Mapping[str, Loader] = REPLAYS
) -> list[tuple[Mapping[str, Any], dict[str, Any]]]:
    """Bind every registered book to its code, its plan, its research and its passed Shadow."""

    # The Shadow contract has done its work, so a later version of it does not matter here.
    entries = load_registered(config, root, replays, schema=SCHEMA,
                              may_change=frozenset({CONTRACT}))
    if len(entries) > config["maximum_strategies"]:
        raise BookError("TOO_MANY_BOOKS")
    for entry, _ in entries:
        proof = entry["shadow_receipt"]
        receipt = read_receipt(root, proof["path"], proof["sha256"], "SHADOW")
        report = receipt["shadow_report"]
        if (receipt["decision"] != "SHADOW_PASSED" or report["state"] != PASSED
                or report != with_id(report) or report["strategy_id"] != entry["strategy_id"]
                or report["sha256"] != entry["sha256"]):
            raise BookError("SHADOW_NOT_PASSED")
    return entries


def promote(
    root: Path, report: Mapping[str, Any], *, day: str, replays: Mapping[str, Loader] = REPLAYS
) -> list[Mapping[str, Any]]:
    """Move every passed strategy from the Shadow registry to the books.

    It judges nothing. Both files stay as they are when the loader of the books rejects one.
    """

    shadow = json.loads((root / REGISTRY).read_text(encoding="utf-8"))
    config = json.loads((root / CONFIG).read_text(encoding="utf-8"))
    known = {entry["strategy_id"]: entry for entry, _ in load_registered(shadow, root, replays)}
    promoted = []
    for item in report["strategies"]:
        if item["state"] != PASSED:
            continue
        entry = known.get(item["strategy_id"])
        if entry is None or item["sha256"] != entry["sha256"]:
            raise BookError("REPORT_OF_ANOTHER_REGISTRATION")
        body = _dump({
            "schema": "qookey-account-shadow-passed-v0.1", "date": day,
            "decision": "SHADOW_PASSED", "decided_by": "RULES_OF_THE_SHADOW_CONTRACT",
            "authority": AUTHORITY, "run": report["run"], "shadow_report": item,
        })
        path = f"research/receipts/{day}-{entry['strategy_id']}-account-shadow-passed.json"
        (root / path).write_bytes(body)
        promoted.append({**entry, "shadow_receipt": {
            "path": path, "sha256": hashlib.sha256(body).hexdigest()}})
    if promoted:
        names = {entry["strategy_id"] for entry in promoted}
        config["strategies"] = [*config["strategies"], *promoted]
        load_books(config, root, replays)
        shadow["strategies"] = [
            entry for entry in shadow["strategies"] if entry["strategy_id"] not in names]
        (root / CONFIG).write_bytes(_dump(config))
        (root / REGISTRY).write_bytes(_dump(shadow))
    return promoted


def book_name(entry: Mapping[str, Any]) -> str:
    """The folder of a book. Any other registration starts a new one."""

    return f"{entry['strategy_id']}-{sha256_json(entry)[:12]}"


def day_name(day_ms: int) -> str:
    return datetime.fromtimestamp(day_ms / 1000, UTC).strftime("%Y-%m-%d")


def quarter_start(day_ms: int) -> int:
    day = datetime.fromtimestamp(day_ms / 1000, UTC)
    first = datetime(day.year, (day.month - 1) // 3 * 3 + 1, 1, tzinfo=UTC)
    return int(first.timestamp() * 1000)


def _coins(positions: Sequence[Position], base: float) -> list[dict[str, Any]]:
    """Positions of all settings together, one row for each coin."""

    rows: dict[str, dict[str, Any]] = {}
    for position in positions:
        row = rows.setdefault(position.symbol, {
            "symbol": position.symbol, "legs": {}, "entered_ms": position.entered_ms,
            "net_pnl_usd": 0.0})
        row["entered_ms"] = min(row["entered_ms"], position.entered_ms)
        row["net_pnl_usd"] += position.net * base
        for leg in position.legs:
            key = (leg.market, leg.side)
            row["legs"][key] = row["legs"].get(key, 0.0) + leg.notional * base
    return [
        {**row, "net_pnl_usd": round(row["net_pnl_usd"], 4),
         "legs": [{"market": market, "side": side, "notional_usd": round(value, 2)}
                  for (market, side), value in sorted(row["legs"].items())]}
        for _, row in sorted(rows.items())
    ]


def _check_exposure(
    holdings: Sequence[Mapping[str, Any]], equity: float, policy: AccountRiskPolicy
) -> float:
    """Both legs of a coin count in full, as they would for a real account."""

    sizes = [sum(leg["notional_usd"] for leg in row["legs"]) for row in holdings]
    limits = policy.portfolio
    if (sum(sizes) > limits.maximum_gross_notional_fraction * equity
            or max(sizes, default=0) > limits.maximum_symbol_notional_fraction * equity):
        raise BookError("EXPOSURE_LIMIT_EXCEEDED")
    return round(sum(sizes), 2)


def next_day(
    replay: Replay, stored: Sequence[Mapping[str, Any]], *, start_ms: int, capital: float,
    policy: AccountRiskPolicy,
) -> dict[str, Any]:
    """Calculate the day after the stored ones. Nothing in a stored day is used but its value."""

    day = start_ms + len(stored) * DAY_MS
    period = max(start_ms, quarter_start(day))
    before = stored[-1] if stored else None
    base = capital
    for row in stored:
        if row["closes_at_ms"] == period:
            base = row["equity_usd"]
    run: AccountRun = replay(period, day + DAY_MS, "base", frozenset())
    if len(run.daily_returns) != (day + DAY_MS - period) // DAY_MS:
        raise BookError("DAY_NOT_COMPLETE")
    equity = base * math.prod(1 + value for value in run.daily_returns)
    if not math.isfinite(equity) or equity <= 0:
        raise BookError("EQUITY_NOT_POSITIVE")
    peak = max([capital, *(row["equity_usd"] for row in stored)])
    stopped = policy.stops_at_drawdown_limit and (
        equity <= peak * (1 - policy.maximum_drawdown_fraction))
    holdings = _coins([p for p in run.positions if p.exited_ms is None], base)
    closed = _coins([p for p in run.positions if p.exited_ms == day], base)
    if before and day == period:
        # The slots start again, so everything that was open was sold at the last close.
        closed = [{**row, "reason": "new_quarter"} for row in before["holdings"]]
    if stopped:
        closed += [{**row, "reason": "drawdown_limit"} for row in holdings]
        holdings = []
    exposure = _check_exposure(holdings, equity, policy)
    return {
        "schema": DAY_SCHEMA, "state": STOPPED if stopped else ACTIVE,
        "closes_at_ms": day + DAY_MS, "equity_usd": round(equity, 4),
        "gross_exposure_usd": exposure, "holdings": holdings, "closed": closed,
    }


def read_days(folder: Path, start_ms: int) -> list[dict[str, Any]]:
    """The stored days in order. A gap, an odd file or a day after a stop is rejected."""

    paths = sorted(folder.glob("*.json")) if folder.is_dir() else []
    days = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    for number, (path, row) in enumerate(zip(paths, days, strict=True)):
        day = start_ms + number * DAY_MS
        if (path.stem != day_name(day) or row["closes_at_ms"] != day + DAY_MS
                or row["schema"] != DAY_SCHEMA
                or (row["state"] == STOPPED and number != len(days) - 1)):
            raise BookError("STORED_BOOK_INVALID")
    return days
