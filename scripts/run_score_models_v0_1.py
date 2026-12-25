"""Let the 48 score models trade on paper with the stored candles of the research league.

It sends no request to an exchange. The league saves its candles once a day, and this
run calculates every model again from the fixed start. Complete days go to an append-only
branch. It never reads or writes the Paper account.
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
from crypto_autopilot.research import research_league_v0_1 as league
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research import score_models_v0_1 as scores
from crypto_autopilot.research.trend_family_evaluation_v0_1 import risk_from_config, utc_ms

CONFIG = "config/score_models_v0_1.json"
VIEW_SCHEMA = "qookey-score-models-view-v0.1"
SHARED = ("coins", "order_rules", "costs_bps_per_side", "account_rules", "candles_from_utc")
RECENT_TRADES = 10


def load_config() -> dict[str, Any]:
    """The contest with the coins and account rules that it takes from the league."""
    config = runner.load(CONFIG)
    market = runner.load(config["market_config"])
    return {**{name: market[name] for name in SHARED}, **config}


def stored_series(folder: Path, config: Mapping[str, Any]) -> dict[str, traders.RunningSeries]:
    first, series = utc_ms(config["candles_from_utc"]), {}
    for coin in config["coins"]:
        path = folder / f"{coin}.json"
        saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        item = runner.running_series(coin, saved, first)
        runner.require(item, f"No stored candles for {coin}")
        series[coin] = item
    return series


def run(
    config: Mapping[str, Any], *, market: Path, state: Path, now_ms: int, remote: str | None,
    provenance: Mapping[str, str],
) -> dict[str, Any]:
    series = stored_series(market, config)
    start, end = utc_ms(config["start_utc"]), utc_ms(config["end_utc"])
    capital = float(config["virtual_equity_usd"])
    rows, twins = scores.simulate(
        series, config, start_ms=start, end_ms=end,
        risk=risk_from_config(runner.load("config/strategy_v0_1.json")))
    control = league.equal_split(config["control"], twins, capital=capital, start_ms=start)
    view = {
        **runner.build_view(config, [*rows, control], series, [], now_ms),
        "schema": VIEW_SCHEMA, "luck": scores.luck(rows, twins),
        "reviewAtMs": utc_ms(config["review"]["at_utc"]),
        "worthATest": scores.review(
            rows, twins, at_ms=utc_ms(config["review"]["at_utc"]), capital=capital,
            minimum_closed=config["minimum_closed_trades_to_compare"]),
    }
    for row in view["traders"]:
        row["closed"] = row["closed"][:RECENT_TRADES]
    if remote is not None:
        with tempfile.TemporaryDirectory() as folder:
            view["record"] = runner.record_days(
                remote, Path(folder) / "record", config, [*rows, control], series, provenance,
                twins)
    runner.write(state / "view.json", view, separators=(",", ":"))
    return view


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--market", type=Path, required=True)
    parser.add_argument("--record", action="store_true", help="write complete days to the branch")
    args = parser.parse_args()
    config = load_config()
    runner.require(config["status"] == "OWNER_APPROVED_RESEARCH_ONLY"
                   and not any(config["authority"].values()), "Research scope changed")
    provenance = {}
    if args.record:
        fixed = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": runner.REPO,
                 "GITHUB_REF": "refs/heads/main"}
        runner.require(all(os.environ.get(key) == value for key, value in fixed.items()),
                       "Only main can record")
        provenance = {"mainSha": os.environ["GITHUB_SHA"],
                      "githubRunId": os.environ["GITHUB_RUN_ID"],
                      "configSha256": sha256_json(config)}
    view = run(config, market=args.market, state=args.state,
               now_ms=time.time_ns() // 1_000_000,
               remote=runner.REMOTE if args.record else None, provenance=provenance)
    record = view.get("record", {})
    for name in record.get("changedDays", ()):
        print(f"::warning::{name} differs from the stored record. The stored one is kept.")
    print(json.dumps({
        "status": view["status"], "record": record, "luck": view["luck"],
        "worthATest": view["worthATest"], "overview": view["overview"],
        "returnPct": {row["id"]: row["returnPct"] for row in view["traders"]}},
        ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
