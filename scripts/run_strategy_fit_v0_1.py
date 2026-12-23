#!/usr/bin/env python3
"""Compare the finished strategies per market situation once, on public history.

The run reads the learning years only and stores nothing but one aggregate report.
`--table` turns that report into the versioned table that the website and the
research traders read. It needs no provider.
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import run_trend_family_evaluation_v0_1 as evaluation

from crypto_autopilot.exchanges.pionex_public import PionexPublicClient
from crypto_autopilot.lineage import sha256_bytes
from crypto_autopilot.research import channel_2140_methods_v0_1 as methods
from crypto_autopilot.research import later_generated_batch_evaluation_v0_1 as later
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import pionex_all_coin_sources_v0_1 as sources
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import strategy_fit_evaluation_v0_1 as fit
from crypto_autopilot.research import strategy_fit_v0_1 as live
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research import generated_batch_evaluation_v0_1 as generated

ROOT = Path(__file__).resolve().parents[1]
PLAN = "config/strategy_fit_plan_v0_1.json"
REGISTRY = "config/strategy_research_loop_v0_1.json"


def load(path: str) -> dict[str, Any]:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def source_plan(settings: Mapping[str, Any]) -> dict[str, Any]:
    """The finished plan with its data cut off before the validation year."""
    plan = evaluation.load_plan(settings["plan"])
    changes = {name: settings[name] for name in ("end_exclusive_utc", "maximum_requests")}
    if changes["end_exclusive_utc"] != plan["partitions"]["update_end_exclusive_utc"]:
        raise ValueError("the run must end with the learning years")
    return {**plan, "data": {**plan["data"], **changes}}


def pionex_strategies(plan: Mapping[str, Any], registry: Mapping[str, Any]) -> panel.Strategies:
    return later.strategies(plan, registry)


def binance_strategies(plan: Mapping[str, Any], registry: Mapping[str, Any]) -> panel.Strategies:
    batch = tuple(c for members in generated.load_batch(plan).values() for c in members)
    return panel.Strategies(
        (*price.load_trials(plan, registry), *batch), frozenset(), methods.build_plans)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--table", type=Path, help="a finished report to turn into the table")
    parser.add_argument("--website", type=Path, help="with --table: the copy that the website shows")
    parser.add_argument("--version", default="v0.1")
    parser.add_argument("--valid-from")
    arguments = parser.parse_args()
    plan = load(PLAN)
    if arguments.table:
        report = json.loads(arguments.table.read_text(encoding="utf-8"))
        table = fit.build_table(
            report, plan, version=arguments.version, valid_from_utc=arguments.valid_from,
            report_path=str(arguments.table.resolve().relative_to(ROOT)))
        for path, content in ((arguments.output, table), (arguments.website, live.public_table(table))):
            if path:
                path.write_text(
                    json.dumps(content, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
                    + "\n", encoding="utf-8")
        return 0

    evaluation.require_authority(plan, dict(os.environ))
    registry = load(REGISTRY)
    receipts: dict[str, Any] = {}

    def pionex() -> dict[str, Any]:
        proposal = source_plan(plan["sources"]["PIONEX_ALL_COINS"])
        data = proposal["data"]
        client = PionexPublicClient(
            timeout_seconds=30, requests_per_second=float(data["requests_per_second"]))
        series, rows, requests = sources.load_pionex(client, data)
        gone, missing = sources.load_delisted(
            evaluation.fetch_published, proposal["delisted_check"], data)
        receipts["PIONEX_ALL_COINS"] = {
            "requests": requests, "sources": rows, "delisted": missing}
        return {
            "coins": panel.eligible_coins(series, proposal["eligibility"]),
            "delisted": panel.eligible_coins(gone, proposal["eligibility"]),
            "strategies": pionex_strategies(proposal, registry),
            "proposal": proposal,
            "risk": shared.risk_from_config(load(proposal["rules"]["risk_config"])),
        }

    def binance() -> dict[str, Any]:
        proposal = source_plan(plan["sources"]["BINANCE_BTC_ETH_SOL"])
        series, rows, requests = evaluation.load_series(proposal["data"], evaluation.fetch)
        receipts["BINANCE_BTC_ETH_SOL"] = {"requests": requests, "sources": rows}
        return {
            "coins": [fit.every_month(item) for item in series],
            "delisted": None,
            "strategies": binance_strategies(proposal, registry),
            "proposal": proposal,
            "risk": shared.risk_from_config(load(proposal["rules"]["risk_config"])),
        }

    report = fit.evaluate(
        plan=plan, sources={"PIONEX_ALL_COINS": pionex, "BINANCE_BTC_ETH_SOL": binance})
    report["run"] = {
        "plan": PLAN,
        "main_sha": os.environ["GITHUB_SHA"],
        "run_id": os.environ["GITHUB_RUN_ID"],
        "provider_requests": {name: row["requests"] for name, row in receipts.items()},
        "sources": receipts,
    }
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(fit.rounded(report, 6), indent=1, sort_keys=True) + "\n"
    arguments.output.write_text(text, encoding="utf-8")
    # The log keeps a readable copy of this aggregate report.
    print(text)
    print("report_sha256", sha256_bytes(text.encode("utf-8")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
