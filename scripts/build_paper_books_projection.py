"""Show the simulated books of the many-coin strategies on the site.

Reads a checkout of the append-only branch. A book that fails a check is named without numbers.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from crypto_autopilot.paper import account_books_v0_1 as books

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "qookey-paper-books-projection-v0.1"
RECENT_TRADES = 30
SAFETY_BOUNDARY = {
    "holdoutEvaluated": False, "strategyPromotionAuthorized": False,
    "realMoneyOrderAuthorized": False, "liveTradingAuthorized": False,
}


def coin(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "coin": row["symbol"].removesuffix("_USDT_PERP"), "enteredAtMs": row["entered_ms"],
        "netPnlUsd": row["net_pnl_usd"],
        "legs": [{"market": leg["market"], "side": leg["side"], "notionalUsd": leg["notional_usd"]}
                 for leg in row["legs"]]}


def project(folder: Path, capital: float) -> dict[str, Any]:
    first = json.loads(min(folder.glob("*.json")).read_text(encoding="utf-8"))
    days = books.read_days(folder, first["closes_at_ms"] - books.DAY_MS)
    peak, drawdown = capital, 0.0
    for row in days:
        peak = max(peak, row["equity_usd"])
        drawdown = max(drawdown, 1 - row["equity_usd"] / peak)
    last = days[-1]
    closed = []
    for day in reversed(days):
        for row in day["closed"]:
            # A strategy leaves at an open. The limit closes at the end of the day.
            late = row.get("reason") == "drawdown_limit"
            closed.append({**coin(row), "reason": row.get("reason"),
                           "exitedAtMs": day["closes_at_ms"] - (0 if late else books.DAY_MS)})
    return {
        "id": folder.name, "name": last["name"], "state": last["state"],
        "startMs": first["closes_at_ms"] - books.DAY_MS, "dataThroughMs": last["closes_at_ms"],
        "recordedAtMs": last["recorded_at_ms"], "equityUsd": last["equity_usd"],
        "returnPct": round((last["equity_usd"] / capital - 1) * 100, 4),
        "maxDrawdownPct": round(drawdown * 100, 4), "grossExposureUsd": last["gross_exposure_usd"],
        "holdings": [coin(row) for row in last["holdings"]],
        "closedCount": len(closed), "closed": closed[:RECENT_TRADES],
        "days": [{"atMs": row["closes_at_ms"], "equityUsd": row["equity_usd"]} for row in days],
    }


def build(checkout: Path | None, config: Mapping[str, Any]) -> dict[str, Any]:
    capital = float(config["virtual_equity_usd"])
    output: list[dict[str, Any]] = []
    unverified = []
    for folder in sorted(checkout.glob("*-????????????")) if checkout else ():
        try:
            output.append(project(folder, capital))
        except (ValueError, KeyError, TypeError, OSError):
            unverified.append(folder.name)
    return {
        "schema": SCHEMA, "authority": False, "mode": "PAPER_ONLY",
        "status": "READY", "initialEquityUsd": capital,
        "registered": [entry["name"] for entry in config["strategies"]],
        "books": output, "unverified": unverified, "safetyBoundary": SAFETY_BOUNDARY,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, help="leave out while no book exists")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads((ROOT / books.CONFIG).read_text(encoding="utf-8"))
    view = build(args.checkout, config)
    args.output.write_text(
        json.dumps(view, ensure_ascii=False, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Paper books: {len(view['books'])} shown, {len(view['unverified'])} not verified")


if __name__ == "__main__":
    main()
