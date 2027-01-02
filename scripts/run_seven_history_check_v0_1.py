"""Run the history check of the seven analysts once for every version of their rules.

It waits until all seven exist and the config is approved. It reads public Binance archives that
end before the closed year, keeps them in memory only, and writes one result file.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import pickle
import tempfile
import time
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import run_fed_liquidity_v0_1 as fed_reader
import run_research_seven_v0_1 as live
from run_trend_family_evaluation_v0_1 import fetch_published

from crypto_autopilot.lineage import sha256_bytes, sha256_json
from crypto_autopilot.research import analyst_seven_liquidity_v0_1 as fed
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
         for path in sorted(folder.glob(name))], known_facts()["liquidity"].releases])[:16]


def known_facts() -> dict[str, Any]:
    """Public numbers from outside the market, each with the time of its publication."""
    return {"liquidity": fed.Liquidity(
        row for row in fed_reader.merged(fed_reader.read(fed_reader.HISTORY))
        if row["published_ms"] < check.CLOSED_FROM_MS)}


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


def _stored(rule: str, index: int, month: int) -> Path:
    return STATE["folder"] / rule / f"{index:04d}-{month}.pickle"


def _plans(month: int) -> tuple[dict[str, int], dict[str, int]]:
    """Keep the orders of one month on disk, apart for every method and coin.

    Gives the number of orders of each method, and how many of them cannot be right.
    """
    config, pieces = STATE["config"], STATE["pieces"]
    found = check.month_plans(
        list(STATE["singles"].values()), pieces, month, cost=STATE["cost"],
        lookback_days=config["coins"]["lookback_days"], coins=config["coins"]["per_month"],
        facts=STATE["facts"])
    for rule, rows in found.items():
        by_piece = defaultdict(list)
        for index, plan in rows:
            by_piece[index].append(plan)
        for index, plans in by_piece.items():
            _stored(rule, index, month).write_bytes(pickle.dumps(plans, pickle.HIGHEST_PROTOCOL))
    return {rule: len(rows) for rule, rows in found.items()}, {
        rule: sum(not plan.possible(pieces[index].price(plan.at_ms)) for index, plan in rows)
        for rule, rows in found.items()}


def _orders(rule: str, indexes: Sequence[int], month: int) -> list[tuple[int, Any]]:
    paths = ((index, _stored(rule, index, month)) for index in indexes)
    return [(index, plan) for index, path in paths if path.is_file()
            for plan in pickle.loads(path.read_bytes())]  # noqa: S301 - written by this run


def _alone(index: int) -> list[tuple[str, list[dict[str, Any]]]]:
    """Every method by itself in one coin, so that no other method takes its money or place."""
    piece, output, coin = STATE["pieces"][index], [], None
    for rule, single in STATE["singles"].items():
        months = [m for m in sorted(piece.turnover) if _stored(rule, index, m).is_file()]
        if not months:
            continue
        coin = coin or piece.coin()
        account, _ = check.replay(
            single, partial(_orders, rule, [index]), check.Lanes(lambda *_, coin=coin: coin, 1),
            config=STATE["seven"], cost=STATE["cost"], start_ms=months[0],
            end_ms=min(piece.end_ms, STATE["end"]), facts=STATE["facts"])
        output.append((rule, [
            check.trade_row(trade, piece, STATE["bitcoin"]) for trade in account.closed]))
    return output


def _together(number: int) -> tuple[str, list[float], dict[str, Any]]:
    """The whole analyst with one account."""
    entry, config, pieces = STATE["seven"]["analysts"][number], STATE["config"], STATE["pieces"]
    longest = (check.seven.horizon_hours(entry) // 24 + 3) * check.DAY_MS
    before = config["coins"]["lookback_days"] * check.DAY_MS + longest
    its_methods = check.methods(entry)

    def window(index: int, month: int) -> check.seven.Coin:
        return pieces[index].coin(month - before, check.next_month(month) + longest)

    def orders(month: int) -> list[tuple[int, Any]]:
        indexes = check.universe(pieces, month, config["coins"]["per_month"])
        return [(index, replace(plan, order=method["order"])) for method in its_methods
                for index, plan in _orders(method["ruleId"], indexes, month)]
    about = {"trades": 0, "liquidations": 0}
    by_method: dict[str, Counter[str]] = defaultdict(Counter)

    def sink(trades: list[dict[str, Any]]) -> None:
        for trade in trades:
            about["trades"] += 1
            about["liquidations"] += trade["exitReason"] == "liquidation"
            by_method[trade["play"]].update(
                trades=1, **{name: trade[name] for name in ("netPnlUsd", "feesUsd", "fundingUsd")})
    _, days = check.replay(
        entry, orders, check.Lanes(window, 32), config=STATE["seven"], cost=STATE["cost"],
        start_ms=utc_ms(config["periods"]["check_start_utc"]), end_ms=STATE["end"],
        facts=STATE["facts"], sink=sink)
    return entry["id"], days, {**about, "byMethod": {
        name: {key: round(value, 2) for key, value in {**row, "beforeCostsUsd": sum(
            row[key] for key in ("netPnlUsd", "feesUsd", "fundingUsd"))}.items()}
        for name, row in by_method.items()}}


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


def check_models(config: Mapping[str, Any], singles: Mapping[str, Mapping[str, Any]]) -> None:
    """A trained method may only use trees that ended the agreed gap before each year."""
    folds = [(utc_ms(fold["train_end_exclusive_utc"]), utc_ms(fold["check"][0]))
             for fold in config["training_split"]["folds"]]
    for name in {single["rules"]["plays"][0]["rules"].get("model") for single in singles.values()}:
        if name is None:
            continue
        rows = [(utc_ms(row["train_end_exclusive_utc"]), utc_ms(row["use_from_utc"]))
                for row in load(name)["trainings"]]
        live.runner.require(
            [row for row in rows if row[1] < check.CLOSED_FROM_MS] == folds
            and max(end for end, _ in rows) <= check.CLOSED_FROM_MS,
            "A model has seen the years that it is checked on")


def evaluate(
    config: Mapping[str, Any], seven: Mapping[str, Any], pieces: list[check.Piece],
    earlier_rules: Sequence[str] = (), workers: int | None = None,
    facts: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    periods, cost = config["periods"], sum(config["costs_bps_per_side"].values()) / 10_000
    start, end = utc_ms(periods["check_start_utc"]), utc_ms(periods["end_exclusive_utc"])
    bitcoin = next(piece for piece in pieces if piece.name == "BTC"
                   and piece.first_ms <= utc_ms(periods["extra_year_start_utc"])
                   and piece.end_ms >= end)
    singles = check.single_methods(seven["analysts"])
    began, trades = time.monotonic(), defaultdict(list)

    def tell(step: str, **more: Any) -> None:
        print(json.dumps({"step": step, "seconds": round(time.monotonic() - began), **more}),
              flush=True)
    with tempfile.TemporaryDirectory() as folder:
        for rule in singles:
            (Path(folder) / rule).mkdir()
        STATE.update(config=config, seven=seven, pieces=pieces, cost=cost, end=end,
                     bitcoin=bitcoin, singles=singles, facts=facts, folder=Path(folder))
        with multiprocessing.get_context("fork").Pool(workers) as pool:
            count, wrong = Counter[str](), Counter[str]()
            for found, bad in pool.imap(_plans, check.months_between(
                    utc_ms(periods["extra_year_start_utc"]), end)):
                count.update(found)
                wrong.update(bad)
            tell("orders", count=sum(count.values()), impossible=sum(wrong.values()))
            for rows in pool.imap_unordered(_alone, range(len(pieces))):
                for rule, found in rows:
                    trades[rule].extend(found)
            tell("methods")
            accounts = pool.map(_together, range(len(seven["analysts"])), chunksize=1)
            tell("accounts")

    rules = sorted({*earlier_rules, *singles})
    tries = len(rules) * len(check.SITUATIONS)
    boundaries = [utc_ms(value) for value in periods["year_boundaries_utc"]]
    reports = []
    for rule, single in singles.items():
        found = sorted(trades[rule], key=lambda t: (t["enteredAtMs"], t["coin"]))
        extra = [trade["r"] for trade in found if trade["enteredAtMs"] < start]
        about = {"ruleId": rule, "name": single["name"], "inspiredBy": single["inspired_by"],
                 "accounts": single["accounts"], "ordersPossible": count[rule],
                 "ordersWithImpossiblePrices": wrong[rule]}
        reports.append({**check.method_report(
            about, [trade for trade in found if trade["enteredAtMs"] >= start],
            config["summary"], boundaries, recent_ms=utc_ms(periods["recent_start_utc"]),
            tries=tries), "extraYear": {"trades": len(extra), "averageR": round(
                sum(extra) / len(extra), 3) if extra else None}})
    capital = float(seven["virtual_equity_usd"])
    held = hold_bitcoin(bitcoin, capital, cost, start, end)
    main_ids = {entry["id"] for entry in seven["analysts"]
                if "follows" in entry and not entry.get("compare")}
    days = {name: values for name, values, _ in accounts}
    return {
        "methods": reports, "tries": {"rules": len(rules), "cells": tries, "ruleIds": rules},
        "accounts": {name: {"main": name in main_ids,
                            **check.account_report(values, capital, start, boundaries), **about}
                     for name, values, about in accounts},
        "holdBitcoin": check.account_report(held, capital, start, boundaries),
        "overlap": check.overlap({**{name: days[name] for name in days if name in main_ids},
                                  "hold-bitcoin": held}, capital)}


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
    check_models(config, check.single_methods(seven["analysts"]))
    earlier = {rule for path in sorted(args.earlier.glob("*.json"))
               for rule in json.loads(path.read_text(encoding="utf-8"))["tries"]["ruleIds"]}
    began = time.monotonic()
    pieces, receipt = read_history(config, fetch_published)
    print(json.dumps({"read": receipt, "seconds": round(time.monotonic() - began)}), flush=True)
    report = evaluate(config, seven, pieces, sorted(earlier), facts=known_facts())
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
