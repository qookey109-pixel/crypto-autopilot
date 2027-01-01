"""Update the leveraged paper accounts from the stored candles of the research league.

It sends no request to an exchange and calculates every account again from the fixed start.
Complete days go to an append-only branch. It never reads or writes the Paper account.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import run_research_traders_v0_1 as runner

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import fixed_risk_pullback_v0_1 as pullback
from crypto_autopilot.research import high_risk_contracts_v0_1 as risk
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

CONFIG = "config/high_risk_contracts_v0_1.json"
PULLBACK = "config/fixed_risk_pullback_v0_1.json"
VIEW_SCHEMA = "qookey-high-risk-contracts-view-v0.1"
SHARED = ("coins", "costs_bps_per_side", "candles_from_utc")
RECENT_TRADES = 10


def stored_series(folder: Path, config: Mapping[str, Any]) -> dict[str, traders.RunningSeries]:
    first, series = utc_ms(config["candles_from_utc"]), {}
    for coin in config["coins"]:
        path = folder / f"{coin}.json"
        saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        item = runner.running_series(coin, saved, first)
        runner.require(item, f"No stored candles for {coin}")
        series[coin] = item
    return series


def load_config(path: str = CONFIG) -> dict[str, Any]:
    """The accounts with the coins and costs that they take from the league."""
    config = runner.load(path)
    market = runner.load(config["market_config"])
    return {**{name: market[name] for name in SHARED}, **config}


def run_pullback(
    config: Mapping[str, Any], *, market: Path, now_ms: int, remote: str | None,
    provenance: Mapping[str, str],
) -> dict[str, Any]:
    """The account with a fixed small risk. It has its own start, record and review."""
    series = stored_series(market, config)
    row, chance = pullback.simulate(series, config)
    view = {
        "status": "READY" if now_ms >= utc_ms(config["start_utc"]) else "WAITING",
        "startMs": utc_ms(config["start_utc"]), "reviewAtMs": utc_ms(config["review"]["at_utc"]),
        "worthATest": pullback.review(row, chance, config), "random": pullback.luck(chance),
        "account": {**row, "closed": row["closed"][:-RECENT_TRADES - 1:-1]},
    }
    if remote is not None:
        with tempfile.TemporaryDirectory() as folder:
            view["record"] = runner.record_days(
                remote, Path(folder) / "record", config, [row], series,
                {**provenance, "configSha256": sha256_json(config)}, chance)
    return view


def run(
    config: Mapping[str, Any], *, market: Path, league: Path, state: Path, now_ms: int,
    remote: str | None, provenance: Mapping[str, str], fixed: Mapping[str, Any],
) -> dict[str, Any]:
    series = stored_series(market, config)
    rows, chance = risk.simulate(series, config)
    league_view = json.loads(league.read_text(encoding="utf-8"))
    start = utc_ms(config["start_utc"])
    view = {
        "schema": VIEW_SCHEMA, "authority": False, "mode": "RESEARCH_PAPER_ONLY",
        "status": "READY" if now_ms >= start else "WAITING", "source": "PIONEX_PUBLIC",
        "generatedAtMs": now_ms, "startMs": start, "endMs": utc_ms(config["end_utc"]),
        "dataThroughMs": max(item.end_ms for item in series.values()),
        "initialEquityUsd": float(config["virtual_equity_usd"]),
        "costsBpsPerSide": config["costs_bps_per_side"],
        "minimumClosedTrades": config["minimum_closed_trades_to_compare"],
        "accounts": [{**row, "closed": row["closed"][:-RECENT_TRADES - 1:-1]} for row in rows],
        "random": risk.luck(chance), "mix": risk.mix(league_view, config),
        "reviewAtMs": utc_ms(config["review"]["at_utc"]),
        "worthATest": risk.review(rows, chance, config),
        "safetyBoundary": runner.SAFETY_BOUNDARY,
    }
    if remote is not None:
        with tempfile.TemporaryDirectory() as folder:
            view["record"] = runner.record_days(
                remote, Path(folder) / "record", config, rows, series, provenance, chance)
    view["fixedRisk"] = run_pullback(
        fixed, market=market, now_ms=now_ms, remote=remote, provenance=provenance)
    runner.write(state / "view.json", view, separators=(",", ":"))
    return view


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--market", type=Path, required=True)
    parser.add_argument("--league", type=Path, required=True, help="the newest view of the league")
    parser.add_argument("--record", action="store_true", help="write complete days to the branch")
    args = parser.parse_args()
    config, fixed = load_config(), load_config(PULLBACK)
    runner.require(all(item["status"] == "OWNER_APPROVED_RESEARCH_ONLY"
                       and not any(item["authority"].values()) for item in (config, fixed)),
                   "Research scope changed")
    provenance = {}
    if args.record:
        expected = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": runner.REPO,
                    "GITHUB_REF": "refs/heads/main"}
        runner.require(all(os.environ.get(key) == value for key, value in expected.items()),
                       "Only main can record")
        provenance = {"mainSha": os.environ["GITHUB_SHA"],
                      "githubRunId": os.environ["GITHUB_RUN_ID"],
                      "configSha256": sha256_json(config)}
    view = run(config, market=args.market, league=args.league, state=args.state,
               now_ms=time.time_ns() // 1_000_000,
               remote=runner.REMOTE if args.record else None, provenance=provenance, fixed=fixed)
    record = view.get("record", {})
    also = view["fixedRisk"].get("record", {})
    for name in [*record.get("changedDays", ()), *also.get("changedDays", ())]:
        print(f"::warning::{name} differs from the stored record. The stored one is kept.")
    print(json.dumps({
        "status": view["status"], "record": record, "random": view["random"],
        "worthATest": view["worthATest"],
        "fixedRisk": {key: view["fixedRisk"].get(key) for key in ("status", "random", "record")},
        "accounts": {row["id"]: [row["returnPct"], row["liquidatedPct"]]
                     for row in view["accounts"]}}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
