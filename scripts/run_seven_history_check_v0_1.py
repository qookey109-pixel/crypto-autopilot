"""Run the history check of the seven analysts once for every version of their rules.

It waits until all seven exist and the config is approved. It reads public Binance archives that
end before the closed year, keeps them in memory only, and writes one result file.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import time
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import run_research_seven_v0_1 as live
from run_trend_family_evaluation_v0_1 import fetch_published

from crypto_autopilot.lineage import sha256_bytes, sha256_json
from crypto_autopilot.research import pionex_all_coin_sources_v0_1 as sources
from crypto_autopilot.research import seven_history_check_v0_1 as check
from crypto_autopilot.research.daily_breakout_earlier_years_v0_1 import split_at_redenominations
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "config/seven_history_check_v0_1.json"
RULE_FILES = ("analyst_seven*.py", "seven_history_check_v0_1.py")
SCHEMA = "qookey-seven-history-result-v0.1"
# Child processes share the candles of their parent, so nothing large is copied between them.
STATE: dict[str, Any] = {}


def load(path: str) -> dict[str, Any]:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def missing_people(config: Mapping[str, Any], entries: Sequence[Mapping[str, Any]]) -> list[str]:
    ready = {entry["inspired_by"] for entry in entries}
    return [name for name in config["required_people"] if name not in ready]


def check_scope(config: Mapping[str, Any]) -> None:
    allowed = {"execution_authorized"}
    live.runner.require(
        not any(value for name, value in config["authority"].items() if name not in allowed),
        "The history check may decide nothing")
    live.runner.require(
        utc_ms(config["periods"]["end_exclusive_utc"]) <= check.CLOSED_FROM_MS,
        "The closed year may not be read")


def result_id(config: Mapping[str, Any], seven: Mapping[str, Any]) -> str:
    """Changes with the rules, the code that trades them or this config, and with nothing else."""
    folder = ROOT / "src/crypto_autopilot/research"
    return sha256_json([
        {name: value for name, value in config.items() if name not in ("status", "authority")},
        [[entry[name] for name in ("id", "kind", "rules")] + [entry.get("limits")]
         for entry in seven["analysts"]], seven["limits_per_account"],
        [sha256_bytes(path.read_bytes()) for name in RULE_FILES
         for path in sorted(folder.glob(name))]])[:16]


def read_history(config: Mapping[str, Any], read: Any) -> tuple[list[check.Piece], dict[str, Any]]:
    data = {**load(config["data_plan"])["data"], **config["data_changes"],
            "end_exclusive_utc": config["periods"]["end_exclusive_utc"]}
    series, receipt = sources.load_delisted(read, data, data)
    series = split_at_redenominations(series, float(data["maximum_open_to_previous_close_ratio"]))
    pieces = []
    while series:
        # Each coin is dropped once its compact copy exists.
        *rest, item = series
        series = rest
        piece = check.piece_of(item, config["coins"]["eligibility"])
        if piece.turnover or piece.name == "BTC":
            pieces.append(piece)
    return sorted(pieces, key=lambda p: (p.name, p.first_ms)), {
        **receipt, "pieces": len(pieces),
        "candles": sum(len(piece.bars) for piece in pieces) // check.COLUMNS}


def _plans(month: int) -> dict[str, Any]:
    config = STATE["config"]
    return check.month_plans(
        STATE["seven"]["analysts"], STATE["pieces"], month, cost=STATE["cost"],
        lookback_days=config["coins"]["lookback_days"], coins=config["coins"]["per_month"])


def _alone(index: int) -> list[tuple[str, int, list[dict[str, Any]]]]:
    """Every method by itself in one coin, so that no other method takes its money or place."""
    piece, output = STATE["pieces"][index], []
    coin = None
    for entry in STATE["seven"]["analysts"]:
        by_order = defaultdict(list)
        for at, plan in STATE["plans"][entry["id"]]:
            if at == index:
                by_order[plan.order].append((index, plan))
        for order, plans in sorted(by_order.items()):
            coin = coin or piece.coin()
            account, _ = check.replay(
                entry, plans, check.Lanes(lambda *_, coin=coin: coin, 1), config=STATE["seven"],
                cost=STATE["cost"], start_ms=plans[0][1].at_ms // check.DAY_MS * check.DAY_MS,
                end_ms=min(piece.end_ms, STATE["end"]))
            output.append((entry["id"], order, [
                check.trade_row(trade, piece, STATE["bitcoin"]) for trade in account.closed]))
    return output


def _together(number: int) -> tuple[str, list[float], int]:
    """The whole analyst with one account."""
    entry, config = STATE["seven"]["analysts"][number], STATE["config"]
    longest = (check.seven.horizon_hours(entry) // 24 + 3) * check.DAY_MS
    pieces, start = STATE["pieces"], utc_ms(config["periods"]["check_start_utc"])

    def window(index: int, month: int) -> check.seven.Coin:
        return pieces[index].coin(month - config["coins"]["lookback_days"] * check.DAY_MS,
                                  check.next_month(month) + longest)
    plans = [item for item in STATE["plans"][entry["id"]] if item[1].at_ms >= start]
    account, days = check.replay(
        entry, plans, check.Lanes(window, 24), config=STATE["seven"], cost=STATE["cost"],
        start_ms=start, end_ms=STATE["end"])
    return entry["id"], days, len(account.closed)


def hold_bitcoin(piece: check.Piece, capital: float, cost: float, start: int, end: int) -> list[float]:
    """Buy once, pay the costs and the funding, and keep it."""
    size = capital / (piece.price(start) * (1 + cost))
    cash, days, points, i = 0.0, [], piece.funding, 0
    for day in range(start + check.DAY_MS, end + 1, check.DAY_MS):
        while i < len(points) and points[i].time_ms < day:
            if points[i].time_ms >= start:
                cash -= points[i].rate * size * piece.price(points[i].time_ms)
            i += 1
        days.append(size * piece.price(day) + cash)
    days[-1] -= cost * size * piece.price(end)
    return days


def evaluate(
    config: Mapping[str, Any], seven: Mapping[str, Any], pieces: list[check.Piece],
    earlier_rules: Sequence[str] = (), workers: int | None = None,
) -> dict[str, Any]:
    periods, cost = config["periods"], sum(config["costs_bps_per_side"].values()) / 10_000
    start, end = utc_ms(periods["check_start_utc"]), utc_ms(periods["end_exclusive_utc"])
    bitcoin = next(piece for piece in pieces if piece.name == "BTC"
                   and piece.first_ms <= utc_ms(periods["extra_year_start_utc"])
                   and piece.end_ms >= end)
    STATE.update(config=config, seven=seven, pieces=pieces, cost=cost, end=end, bitcoin=bitcoin,
                 plans=defaultdict(list))
    context = multiprocessing.get_context("fork")
    months = check.months_between(utc_ms(periods["extra_year_start_utc"]), end)
    with context.Pool(workers) as pool:
        for found in pool.imap(_plans, months):
            for name, plans in found.items():
                STATE["plans"][name].extend(plans)
    for plans in STATE["plans"].values():
        plans.sort(key=lambda item: item[1].at_ms)
    print(json.dumps({"plans": {k: len(v) for k, v in STATE["plans"].items()}}), flush=True)
    trades: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    with context.Pool(workers) as pool:  # A new pool sees the plans found above.
        for rows in pool.imap_unordered(_alone, range(len(pieces))):
            for name, order, found in rows:
                trades[name, order].extend(found)
        accounts = pool.map(_together, range(len(seven["analysts"])), chunksize=1)

    methods = [method for entry in seven["analysts"] for method in check.methods(entry)]
    rules = sorted({*earlier_rules, *(method["ruleId"] for method in methods)})
    tries = len(rules) * len(check.SITUATIONS)
    boundaries = [utc_ms(value) for value in periods["year_boundaries_utc"]]
    reports = []
    for method in methods:
        found = sorted(trades[method["analystId"], method["order"]],
                       key=lambda t: (t["enteredAtMs"], t["coin"]))
        extra = [trade["r"] for trade in found if trade["enteredAtMs"] < start]
        reports.append({**check.method_report(
            method, [trade for trade in found if trade["enteredAtMs"] >= start],
            config["summary"], boundaries, recent_ms=utc_ms(periods["recent_start_utc"]),
            tries=tries), "extraYear": {"trades": len(extra), "averageR": round(
                sum(extra) / len(extra), 3) if extra else None}})
    capital = float(seven["virtual_equity_usd"])
    held = hold_bitcoin(bitcoin, capital, cost, start, end)
    days = {name: values for name, values, _ in accounts}
    return {
        "methods": reports, "tries": {"rules": len(rules), "cells": tries, "ruleIds": rules},
        "accounts": {name: {**check.account_report(values, capital, start, boundaries),
                            "trades": count} for name, values, count in accounts},
        "holdBitcoin": check.account_report(held, capital, start, boundaries),
        "overlap": check.overlap({**days, "hold-bitcoin": held}, capital)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--earlier", type=Path, required=True, help="folder of the stored results")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config, seven = load(CONFIG), live.load_config()
    check_scope(config)
    waiting, identity = missing_people(config, seven["analysts"]), result_id(config, seven)
    if waiting or not config["authority"]["execution_authorized"]:
        print(json.dumps({"status": "WAITING", "missing": waiting}, ensure_ascii=False))
        return
    if (args.earlier / f"{identity}.json").is_file():
        print(json.dumps({"status": "ALREADY_DONE", "resultId": identity}))
        return
    expected = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": live.runner.REPO,
                "GITHUB_REF": "refs/heads/main"}
    live.runner.require(all(os.environ.get(key) == value for key, value in expected.items()),
                        "Only hosted main may run")
    earlier = {rule for path in sorted(args.earlier.glob("*.json"))
               for rule in json.loads(path.read_text(encoding="utf-8"))["tries"]["ruleIds"]}
    began = time.monotonic()
    pieces, receipt = read_history(config, fetch_published)
    print(json.dumps({"read": receipt, "seconds": round(time.monotonic() - began)}), flush=True)
    report = evaluate(config, seven, pieces, sorted(earlier))
    args.output.mkdir(parents=True, exist_ok=True)
    live.runner.write(args.output / f"{identity}.json", {
        "schema": SCHEMA, "resultId": identity, "provider": "BINANCE_USDM",
        "qualifiesAStrategy": False, "periods": config["periods"], "summaryRules": config["summary"],
        "source": receipt, **report,
        "run": {"mainSha": os.environ["GITHUB_SHA"], "githubRunId": os.environ["GITHUB_RUN_ID"],
                "calculatedAtMs": time.time_ns() // 1_000_000}}, indent=1, sort_keys=True)
    print(json.dumps({"status": "DONE", "resultId": identity,
                      "seconds": round(time.monotonic() - began)}))


if __name__ == "__main__":
    main()
