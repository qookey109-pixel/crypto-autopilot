"""Update the seven analysts from the stored candles of the research league.

It sends no request to an exchange. Each analyst is calculated, recorded and reported alone: a
fault in one leaves the others as they are. It never reads or writes the Paper account.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import run_fed_liquidity_v0_1 as fed_reader
import run_research_traders_v0_1 as runner
from run_high_risk_contracts_v0_1 import stored_series

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import analyst_seven_plays_v0_1  # noqa: F401 - adds its methods
from crypto_autopilot.research import analyst_review_v0_1 as monthly
from crypto_autopilot.research import analyst_seven_v0_1 as seven
from crypto_autopilot.research import analyst_seven_liquidity_v0_1 as fed
from crypto_autopilot.research import analyst_top_v0_1 as top

CONFIG = "config/research_seven_v0_1.json"
VIEW_SCHEMA = "qookey-research-seven-view-v0.1"
SHARED = ("coins", "costs_bps_per_side", "candles_from_utc", "order_rules")
USES = {"REGIME", "ENTRY", "EXIT", "RISK", "TESTING"}


def load_config(path: str = CONFIG) -> dict[str, Any]:
    """The analysts with the coins, costs and order rules that they take from the league."""
    config = runner.load(path)
    market = runner.load(config["market_config"])
    return with_own_sizes({**{name: market[name] for name in SHARED}, **config})


def with_own_sizes(config: Mapping[str, Any]) -> dict[str, Any]:
    """The main accounts first. Each follows another account and handles its money, and the time
    that it holds, in its own way."""
    found = {entry["id"]: entry for entry in config["analysts"]}
    main = []
    for row in config.get("own_sizes", {}).get("accounts", ()):
        follows = found[row["of"]]
        changes = row["rule_changes"]
        plays = [{**play, "rules": {**play["rules"], **changes.get(play["name"], {})}}
                 for play in follows["rules"]["plays"]]
        runner.require(set(changes) <= {play["name"] for play in plays}, "Unknown method")
        main.append({**follows, "rules": {**follows["rules"], "plays": plays}, "id": row["id"], "branch": row["branch"], "follows": row["of"],
                     "sizing": row["sizing"],
                     "limits": {**follows.get("limits", {}), **row["limits"]}})
    loans = borrowed(config, main)
    replaced = {entry["follows"] for entry in loans}
    return {**config, "analysts": [
        *loans, *(entry for entry in main if entry["id"] not in replaced),
        *({**entry, "compare": True} for entry in main if entry["id"] in replaced),
        *config["analysts"]]}


def eighth(config: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The account of top. It comes last because it hears the others."""
    if "top" not in config:
        return []
    about = config["top"]
    return [{**{key: about[key] for key in ("id", "kind", "name", "branch", "rules", "sizing")},
             "inspired_by": "top", "limits": {**about["limits"], "borrow": {
                 **about["limits"]["borrow"], "rates": config["borrowed_accounts"]["rates"]}}}]


def borrowed(config: Mapping[str, Any], main: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Traders whose own way needs borrowed money have their main account here. The account that
    it follows stays beside it and shows the same methods without a loan."""
    about = config.get("borrowed_accounts", {"accounts": ()})
    found, rows = {entry["id"]: entry for entry in main}, []
    for row in about["accounts"]:
        follows = found[row["of"]]
        runner.require(set(row["borrow"]["plays"]) <= {
            play["name"] for play in follows["rules"]["plays"]}, "Unknown method")
        rows.append({**follows, **{key: row[key] for key in ("id", "branch", "name", "sizing")},
                     "follows": row["of"], "limits": {
                         **follows["limits"], **row["limits"],
                         "borrow": {**row["borrow"], "rates": about["rates"]}}})
    return rows


def read_knowledge(root: Path = runner.ROOT / "knowledge") -> dict[str, dict[str, Any]]:
    """Every entry and research note with its name, its fingerprint and whether it failed."""
    found = {}
    for path in sorted((root / "entries").glob("*/*.json")):
        entry = json.loads(path.read_text(encoding="utf-8"))
        found[entry["id"]] = {"name": entry["name"]["zh"], "sha256": sha256_json(entry),
                              "rejected": entry["evidence"]["crypto_history"] == "REJECTED"}
    index = json.loads((root / "research/index.json").read_text(encoding="utf-8"))
    for group in index["groups"]:
        for topic in group["topics"]:
            found["note." + topic["id"]] = {
                "name": topic["question"], "sha256": sha256_json(topic), "rejected": False}
    return found


def knowledge_of(entry: Mapping[str, Any], library: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """What one analyst may use. A changed entry is named for a review and changes no trade."""
    about = entry["knowledge"]
    pinned = about["sha256"]
    return {
        "uses": [library[name]["name"] for name in about["uses"] if name in library],
        "changed": sorted(name for name in pinned
                          if name not in library or library[name]["sha256"] != pinned[name]),
        "private": about["private"],
        "notWritten": [f"{row['method']}（{row['reason']}）" for row in about.get("not_written", ())],
    }


def liquidity_now(entry: Mapping[str, Any], source: fed.Liquidity, now_ms: int) -> dict[str, Any]:
    """What the analyst reads in the newest numbers, for the page."""
    rule = entry["rules"]["liquidity"]
    known = [row for row in source.releases if row["published_ms"] <= now_ms]
    if len(known) <= rule["weeks"]:
        return {"state": None, "publishedMs": None, "changePct": None}
    last, before = known[-1], known[-1 - rule["weeks"]]
    return {"state": source.state(now_ms, **rule), "publishedMs": last["published_ms"],
            "changePct": round((source.net(last) / source.net(before) - 1) * 100, 2)}


def run(
    config: Mapping[str, Any], *, market: Path, state: Path, now_ms: int, remote: str | None,
    provenance: Mapping[str, str], releases: Sequence[Mapping[str, int]] = (),
) -> dict[str, Any]:
    series, library = stored_series(market, config), read_knowledge()
    facts = {"liquidity": fed.Liquidity(releases)}
    rows, records, failed = [], {}, []
    by_id = {entry["id"]: seven.candidate_id(entry) for entry in config["analysts"]}
    voices: list[top.Voice] = []
    for entry in (*config["analysts"], *eighth(config)):
        kept: dict[str, Any] = {}
        try:
            row = seven.simulate(entry, series, config, {**facts, "voices": voices}, kept)
        except Exception as error:  # noqa: BLE001 - one analyst must not stop another
            print(f"::error::{entry['id']} could not be calculated: {error!r}")
            failed.append({"id": entry["id"], "name": entry["name"],
                           "inspiredBy": entry["inspired_by"], "step": "CALCULATE"})
            continue
        if "follows" in entry and "compare" not in entry:
            voices.append(top.Voice(entry["inspired_by"], kept["analyst"], kept["plans"],
                                    (*row["closed"], *row["open"])))
        if entry["kind"] == "TOP":
            row |= {"main": True, "parts": top.parts(row)}
        rows.append({**row, **(
                         {"knowledge": knowledge_of(entry, library)} if "knowledge" in entry else {}),
                     "sizing": entry.get("sizing", config["common_sizing"]), **(
            {"main": not entry.get("compare"), "followsId": by_id[entry["follows"]]}
            if "follows" in entry else {}), **(
            {"liquidity": liquidity_now(entry, facts["liquidity"], now_ms)}
            if "liquidity" in entry["rules"] else {})})
        if remote is None:
            continue
        try:
            with tempfile.TemporaryDirectory() as folder:
                records[entry["id"]] = runner.record_days(
                    remote, Path(folder) / "record", {**config, "branch": entry["branch"]}, [row],
                    series, {**provenance, "analystSha256": sha256_json(entry)})
        except Exception as error:  # noqa: BLE001 - the other records must still be written
            print(f"::error::{entry['id']} could not be recorded: {error!r}")
            failed.append({"id": entry["id"], "name": entry["name"],
                           "inspiredBy": entry["inspired_by"], "step": "RECORD"})
    runner.require(rows, "No analyst could be calculated")
    start = seven.utc_ms(config["start_utc"])
    bitcoin = series["BTC"].candles if "BTC" in series else ()
    rules = {**config["review"], "capital": config["virtual_equity_usd"]}
    through = max(item.end_ms for item in series.values())
    for row in rows:
        row["review"] = monthly.review(
            row, start_ms=start, through_ms=through, rules=rules, bitcoin=bitcoin)
    view = {
        **runner.build_view(config, rows, series, [], now_ms), "schema": VIEW_SCHEMA,
        "failedAnalysts": failed,
        "preparing": [{"id": row["id"], "name": row["name"], "inspiredBy": row["inspired_by"],
                       "reason": row["reason"]} for row in config["preparing"]],
        "accountLimits": config["limits_per_account"],
        "bitcoinHoldPct": monthly.hold_return(bitcoin, start),
        "overlap": monthly.overlap(
            [row for row in rows if row.get("main") and "parts" not in row] or rows, capital=config["virtual_equity_usd"],
                                   rules=config["overlap"]),
    }
    if records:
        view["record"] = {
            "branches": {name: record["branch"] for name, record in records.items()},
            **{key: [item for record in records.values() for item in record[key]]
               for key in ("addedDays", "changedDays", "changedAccounts")}}
    runner.write(state / "view.json", view, separators=(",", ":"))
    return view


def check_scope(config: Mapping[str, Any]) -> None:
    runner.require(config["status"] == "OWNER_APPROVED_RESEARCH_ONLY"
                   and not any(config["authority"].values()), "Research scope changed")
    for key in ("id", "branch"):
        values = [entry[key] for entry in (*config["analysts"], *eighth(config))]
        runner.require(len(set(values)) == len(values), f"Two analysts share one {key}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--market", type=Path, required=True)
    parser.add_argument("--liquidity", type=Path, help="the newest weeks beside the history")
    parser.add_argument("--record", action="store_true", help="write complete days to the branches")
    args = parser.parse_args()
    config = load_config()
    check_scope(config)
    provenance = {}
    if args.record:
        expected = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": runner.REPO,
                    "GITHUB_REF": "refs/heads/main"}
        runner.require(all(os.environ.get(key) == value for key, value in expected.items()),
                       "Only main can record")
        provenance = {"mainSha": os.environ["GITHUB_SHA"],
                      "githubRunId": os.environ["GITHUB_RUN_ID"],
                      "configSha256": sha256_json(config)}
    view = run(config, market=args.market, state=args.state, now_ms=time.time_ns() // 1_000_000,
               remote=runner.REMOTE if args.record else None, provenance=provenance,
               releases=fed_reader.merged(fed_reader.read(fed_reader.HISTORY), *(
                   [fed_reader.read(args.liquidity)] if args.liquidity else [])))
    for name in view.get("record", {}).get("changedDays", ()):
        print(f"::warning::{name} differs from the stored record. The stored one is kept.")
    print(json.dumps({
        "status": view["status"], "record": view.get("record"), "failed": view["failedAnalysts"],
        "analysts": {row["id"]: {key: row[key] for key in (
            "returnPct", "closedCount", "ordersPlaced", "ordersUnfilled")} for row in view["traders"]},
        "knowledgeToReview": {row["id"]: row["knowledge"]["changed"] for row in view["traders"]
                              if row.get("knowledge", {}).get("changed")}}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
