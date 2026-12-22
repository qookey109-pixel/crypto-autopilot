"""Project the recurring GitHub Paper account into a non-authoritative web view.

Reads a checkout of the append-only `paper-continuous-v0-1` branch. Every decision
is checked with the ledger's own reader before a number is shown. A ledger that
fails a check gives an UNVERIFIED view without numbers, never a partial one.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

from crypto_autopilot.paper.cloud_report_reader_v0_3 import (
    committed_report, latest_committed_slot,
)
from crypto_autopilot.paper.shared_record_store_v0_1 import SharedRecordStore

SCHEMA = "qookey-paper-account-projection-v0.1"
BRANCH = "paper-continuous-v0-1"
# Five days at one decision every two hours. Older ones stay in the ledger.
RECENT_DECISIONS = 60
CONTEXT_DAYS = 90
SAFETY_BOUNDARY = {
    "providerReadsPerformed": False,
    "ledgerWritesPerformed": False,
    "r2ReadsPerformed": False,
    "holdoutAccessed": False,
    "strategyPromotionAuthorized": False,
    "realMoneyOrderAuthorized": False,
    "liveTradingAuthorized": False,
}
LEDGER_ERRORS = (ValueError, TypeError, KeyError, RuntimeError, OSError)


def envelope(status: str, commit: str | None) -> dict[str, object]:
    return {
        "schema": SCHEMA,
        "authority": False,
        "mode": "PAPER_ONLY",
        "status": status,
        "source": {"branch": BRANCH, "commit": commit},
        "generatedAtUtc": None,
        "account": None,
        "performance": None,
        "positions": [],
        "trades": [],
        "equity": [],
        "decisions": None,
        "latestMarkets": [],
        "marketHistory": [],
        "marketContext": None,
        "safetyBoundary": SAFETY_BOUNDARY,
    }


def require(ok: object, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def read_chain(store: SharedRecordStore) -> list[dict]:
    """Return every report in order after checking that each follows the last."""
    slots = sorted(store.list_json_ids("cloud-result"), key=int)
    require(slots, "PAPER_LEDGER_EMPTY")
    latest = latest_committed_slot(
        store, current_slot=str(int(slots[-1]) + 1), before_external=lambda: None)
    require(latest == slots[-1], "PAPER_LEDGER_LATEST_MISMATCH")
    reports = []
    previous = None
    for sequence, slot in enumerate(slots, start=1):
        report = committed_report(store, slot)
        require(report is not None and report["previous_slot"] == previous
                and report["coordinator"]["sequence"] == sequence, "PAPER_LEDGER_CHAIN_BROKEN")
        authority = report["authority"]
        require(authority["paper_only"] is True and authority["real_money_orders"] is False,
                "PAPER_LEDGER_AUTHORITY_INVALID")
        reports.append(report)
        previous = slot
    return reports


def lifecycle_results(records: Sequence[Mapping]) -> list[dict[str, object]]:
    return [
        {**row["paper_lifecycle_report"]["result"],
         "strategy_family": row["paper_execution_evidence"]["decision"]["intent"]["strategy_family"]}
        for row in records
    ]


def latest_records(store: SharedRecordStore, report: Mapping) -> list[dict[str, object]]:
    """Every simulated trade, from the state that produced the latest account."""
    step = store.get_json("live-run-step", report["coordinator"]["step_id"])
    checkpoint = store.get_json("live-state", step["next_state_id"])["checkpoint_report"]
    require(checkpoint["account_snapshot"] == report["account"], "PAPER_ACCOUNT_MISMATCH")
    return lifecycle_results(checkpoint["next_account_input"]["records"])


def project_trades(records: Sequence[Mapping]) -> list[dict[str, object]]:
    trades = [
        {
            "id": row["lifecycle_id"],
            "symbol": row["symbol"],
            "side": row["side"],
            "strategyFamily": row["strategy_family"],
            "enteredAtMs": row["fills"][0]["time_ms"],
            "exitedAtMs": row["exit_time_ms"],
            "entryPrice": row["average_entry_price"],
            "exitPrice": row["exit_price"],
            "notionalUsd": row["filled_notional_usd"],
            "feesUsd": round(row["entry_fees_usd"] + row["exit_fee_usd"], 8),
            "netPnlUsd": row["net_pnl_usd"],
            "exitReason": row["reason"],
        }
        for row in records if row["status"] == "CLOSED"
    ]
    return sorted(trades, key=lambda row: (row["exitedAtMs"], row["id"]), reverse=True)


def project_positions(account: Mapping, records: Sequence[Mapping]) -> list[dict[str, object]]:
    entered = {row["lifecycle_id"]: row["fills"][0]["time_ms"]
               for row in records if row["status"] == "OPEN_POSITION"}
    return [
        {
            "id": row["lifecycle_id"],
            "symbol": row["symbol"],
            "side": row["side"],
            "strategyFamily": row["strategy_family"],
            "enteredAtMs": entered[row["lifecycle_id"]],
            "quantity": row["quantity"],
            "entryPrice": row["average_entry_price"],
            "markPrice": row["mark_price"],
            "markedAtMs": row["mark_time_ms"],
            "stopPrice": row["stop_price"],
            "targetPrice": row["target_price"],
            "notionalUsd": row["mark_notional_usd"],
            "unrealizedPnlUsd": row["unrealized_gross_pnl_usd"],
        }
        for row in account["open_positions"]
    ]


def max_drawdown_pct(equity: Sequence[float]) -> float:
    peak = equity[0]
    worst = 0.0
    for value in equity:
        peak = max(peak, value)
        worst = max(worst, (peak - value) / peak)
    return round(worst * 100, 6)


def project_performance(
    account: Mapping, trades: Sequence[Mapping], equity: Sequence[float],
) -> dict[str, object]:
    initial = account["initial_equity_usd"]
    results = [row["netPnlUsd"] for row in trades]
    require(len(results) == account["closed_position_count"]
            and math.isclose(sum(results), account["realized_closed_net_pnl_usd"], abs_tol=1e-4),
            "PAPER_TRADES_DO_NOT_MATCH_ACCOUNT")
    gains = sum(value for value in results if value > 0)
    losses = -sum(value for value in results if value < 0)
    has_traded = bool(results) or account["open_position_count"] > 0
    pnl = account["equity_usd"] - initial
    return {
        "hasTraded": has_traded,
        "totalPnlUsd": round(pnl, 8),
        "returnPct": round(pnl / initial * 100, 6),
        "closedTradeCount": len(results),
        "winCount": sum(value > 0 for value in results),
        # A ratio without trades is unknown. It is not zero.
        "winRatePct": (
            round(sum(value > 0 for value in results) / len(results) * 100, 6)
            if results else None),
        "profitFactor": round(gains / losses, 6) if losses else None,
        "maxDrawdownPct": max_drawdown_pct([initial, *equity]) if has_traded else None,
        "feesUsd": round(sum(row["feesUsd"] for row in trades)
                         + account["open_entry_fees_usd"], 8),
    }


def project_decision(report: Mapping) -> dict[str, object]:
    market = report["market"]
    known = market["context_status"] == "AVAILABLE"
    return {
        "slot": report["slot_id"],
        "decidedAtMs": report["tick_ms"],
        "state": report["state"],
        "reasonCodes": report["reason_codes"],
        "marketFailure": market.get("market_failure_reason"),
        "regime": market["opportunities"]["regime_state"] if known else None,
        "marketCount": len(market.get("decision_trace", [])),
        "equityUsd": report["account"]["equity_usd"],
        "openPositionCount": report["account"]["open_position_count"],
        "githubRunId": market["run_evidence"]["github_run_id"],
    }


def project_markets(report: Mapping) -> list[dict[str, object]]:
    """What the latest decision saw in each market and how far it got."""
    market = report["market"]
    evidence = market.get("market_evidence", {})
    rows = []
    for trace in market.get("decision_trace", []):
        technical = evidence.get(trace["symbol"], {}).get("technical") or {}
        route = trace["strategy_route"] or {}
        rows.append({
            "symbol": trace["symbol"],
            "close": technical.get("close"),
            "closedAtMs": technical.get("available_at_ms"),
            "rsi14": technical.get("rsi14"),
            "ema20": technical.get("ema20"),
            "inputStatus": trace["input_status"],
            "opportunityStatus": trace["opportunity_status"],
            "matches": [{"family": row["family"], "direction": row["direction"]}
                        for row in route.get("matches", [])],
        })
    return rows


def project_market_history(reports: Sequence[Mapping]) -> list[dict[str, object]]:
    """Price and average at recent decisions, for the markets of the latest one.

    Decisions within one hour read the same candle, which then counts once.
    """
    candles: dict[str, dict[int, dict[str, object]]] = {}
    for report in reports[-RECENT_DECISIONS:]:
        for row in project_markets(report):
            if row["closedAtMs"] is not None:
                candles.setdefault(row["symbol"], {})[row["closedAtMs"]] = {
                    "atMs": row["closedAtMs"], "close": row["close"], "ema20": row["ema20"]}
    return [
        {"symbol": row["symbol"], "points": list(candles.get(row["symbol"], {}).values())}
        for row in project_markets(reports[-1])
    ]


def project_market_context(reports: Sequence[Mapping]) -> dict[str, object] | None:
    """Daily closes behind the market regime. A later report replaces the same day."""
    contexts = [context for report in reports
                if (context := report["market"].get("daily_context") or {}).get("days")]
    if not contexts:
        return None
    days = {row["day"]: row for context in contexts for row in context["days"]}
    return {
        "attribution": contexts[-1]["attribution"],
        "days": [{
            "day": day,
            "btcClose": days[day]["btc_close"],
            "ethClose": days[day]["eth_close"],
            "altMarketCapUsd": days[day]["total3_value"],
            "btcDominancePct": days[day]["btc_dominance_pct"],
        } for day in sorted(days)[-CONTEXT_DAYS:]],
    }


def build_projection(ledger: Path, commit: str) -> dict[str, object]:
    store = SharedRecordStore(ledger.resolve())
    reports = read_chain(store)
    latest = reports[-1]
    account = latest["account"]
    records = latest_records(store, latest)
    trades = project_trades(records)
    equity = [report["account"]["equity_usd"] for report in reports]
    decisions = [project_decision(report) for report in reports]
    return {
        **envelope("READY", commit),
        "account": {
            "state": account["status"],
            "initialEquityUsd": account["initial_equity_usd"],
            "equityUsd": account["equity_usd"],
            "cashUsd": account["cash_usd"],
            "realizedPnlUsd": account["realized_closed_net_pnl_usd"],
            "unrealizedPnlUsd": account["unrealized_gross_pnl_usd"],
            "openPositionCount": account["open_position_count"],
        },
        "performance": project_performance(account, trades, equity),
        "positions": project_positions(account, records),
        "trades": trades,
        "equity": [{"atMs": report["tick_ms"], "equityUsd": value}
                   for report, value in zip(reports, equity, strict=True)],
        "decisions": {
            "total": len(decisions),
            "byState": dict(sorted(Counter(row["state"] for row in decisions).items())),
            "firstDecidedAtMs": decisions[0]["decidedAtMs"],
            "recent": decisions[:-RECENT_DECISIONS - 1:-1],
        },
        "latestMarkets": project_markets(latest),
        "marketHistory": project_market_history(reports),
        "marketContext": project_market_context(reports),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    commit = subprocess.run(
        ["git", "-C", str(args.checkout), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True).stdout.strip()
    try:
        projection = build_projection(args.checkout / "ledger", commit)
    except LEDGER_ERRORS as error:
        print(f"::warning::Paper ledger not verified: {type(error).__name__}: {error}")
        projection = envelope("UNVERIFIED", commit)
    projection["generatedAtUtc"] = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    args.output.write_text(
        json.dumps(projection, ensure_ascii=False, indent=1, allow_nan=False) + "\n",
        encoding="utf-8")
    print(f"Paper account projection: {projection['status']} at {commit}")


if __name__ == "__main__":
    main()
