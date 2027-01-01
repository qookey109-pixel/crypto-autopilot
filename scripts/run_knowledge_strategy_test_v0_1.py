#!/usr/bin/env python3
"""Test the untested strategies of the knowledge base once, on public history.

The run stores nothing but one aggregate report. `--table` turns that report into the table
behind the result cards. It needs no provider.
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import run_trend_family_evaluation_v0_1 as evaluation
from run_strategy_fit_v0_1 import ROOT, load, source_plan

from crypto_autopilot.exchanges.pionex_public import PionexPublicClient
from crypto_autopilot.knowledge.entries import load_entries
from crypto_autopilot.lineage import sha256_bytes, sha256_json
from crypto_autopilot.research import knowledge_strategy_sources_v0_1 as interest
from crypto_autopilot.research import knowledge_strategy_test_v0_1 as test
from crypto_autopilot.research import pionex_all_coin_sources_v0_1 as sources
from crypto_autopilot.research.strategy_fit_evaluation_v0_1 import rounded
from crypto_autopilot.research.trend_family_evaluation_v0_1 import SymbolSeries

PLAN = "config/knowledge_strategy_test_plan_v0_1.json"


def rules_sha256(plan: Mapping[str, Any], entries: Mapping[str, Mapping[str, Any]]) -> str:
    """One fingerprint of every rule that the plan tests."""
    return sha256_json({name: entries[f"strategy.{name}"]["rule"] for name in plan["strategies"]})


def spans(series: Iterable[SymbolSeries], start: str) -> dict[str, tuple[str, str]]:
    """The days on which each coin has candles, not before the start of the published values."""
    output: dict[str, tuple[str, str]] = {}
    for item in series:
        first, last = (
            datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date().isoformat()
            for ms in (item.candles[0].time_ms, item.candles[-1].time_ms))
        known = output.get(item.symbol, (first, last))
        output[item.symbol] = min(first, known[0]), max(last, known[1])
    return {s: (max(first, start), last) for s, (first, last) in output.items() if last >= start}


def binance_symbol(symbol: str, in_thousands: Iterable[str]) -> str:
    base = symbol.removesuffix("_USDT_PERP")
    return f"{'1000' if base in in_thousands else ''}{base}USDT"


def run(plan: Mapping[str, Any], entries: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    receipts: dict[str, Any] = {}
    settings = plan["open_interest"]

    def read_interest(
        name: str, wanted: Mapping[str, tuple[str, str]], share: float | None
    ) -> dict[str, list[tuple[int, float]]]:
        rows, receipts[name] = interest.load_open_interest(
            evaluation.fetch_published, wanted, maximum_requests=settings["maximum_requests"],
            maximum_missing_day_share=share)
        return rows

    proposal = evaluation.load_plan(plan["first"]["plan"])
    data = proposal["data"]
    series, receipts["first"] = sources.load_delisted(evaluation.fetch_published, data, data)
    receipts["first"]["rows_sha256"] = sha256_json([
        [s.symbol, [[c.time_ms, c.open, c.high, c.low, c.close, c.volume] for c in s.candles],
         [[p.time_ms, p.rate] for p in s.funding]] for s in series])
    first = {"series": series, "proposal": proposal, "open_interest": read_interest(
        "first_open_interest", spans(series, settings["start"]),
        settings["maximum_missing_day_share"])}

    def second(needs_interest: bool) -> dict[str, Any]:
        later = source_plan(plan["second"])
        client = PionexPublicClient(
            timeout_seconds=30, requests_per_second=float(later["data"]["requests_per_second"]))
        coins, rows, requests = sources.load_pionex(client, later["data"])
        gone, missing = sources.load_delisted(
            evaluation.fetch_published, later["delisted_check"], later["data"])
        receipts["second"] = {"requests": requests, "sources": rows, "delisted": missing}
        known: dict[str, Any] = {}
        if needs_interest:
            # Pionex publishes no open interest. Binance's values stay named as Binance's.
            names = {s.symbol: binance_symbol(s.symbol, settings["in_thousands"]) for s in coins}
            own = spans(coins, settings["start"])
            wanted = {**{names[s]: span for s, span in own.items()},
                      **spans(gone, settings["start"])}
            found = read_interest("second_open_interest", wanted, None)
            known = {**found, **{s: found[b] for s, b in names.items() if b in found}}
        return {"series": coins, "delisted": gone, "proposal": later, "open_interest": known}

    report = test.evaluate(
        plan=plan, entries=entries, first=first, load_second=second, workers=os.cpu_count() or 1)
    report["run"] = {
        "plan": PLAN, "rules_sha256": rules_sha256(plan, entries),
        "main_sha": os.environ["GITHUB_SHA"], "run_id": os.environ["GITHUB_RUN_ID"],
        "sources": receipts,
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--table", type=Path, help="a finished report to turn into the table")
    parser.add_argument("--version", default="v0.1")
    parser.add_argument("--valid-from")
    arguments = parser.parse_args()
    plan, entries = load(PLAN), load_entries(ROOT)
    if arguments.table:
        report = json.loads(arguments.table.read_text(encoding="utf-8"))
        table = test.build_table(
            report, plan, entries, version=arguments.version, valid_from_utc=arguments.valid_from,
            report_path=str(arguments.table.resolve().relative_to(ROOT)))
        arguments.output.write_text(
            json.dumps(table, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n",
            encoding="utf-8")
        return 0
    evaluation.require_authority(plan, dict(os.environ))
    if rules_sha256(plan, entries) != plan["rules_sha256"]:
        raise ValueError("the rules changed after the plan was written")
    text = json.dumps(rounded(run(plan, entries), 6), indent=1, sort_keys=True) + "\n"
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(text, encoding="utf-8")
    # The log keeps a readable copy of this aggregate report.
    print(text)
    print("report_sha256", sha256_bytes(text.encode("utf-8")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
