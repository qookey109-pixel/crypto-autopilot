#!/usr/bin/env python3
"""Draw and screen the next batch of strategy ideas on synthetic candles."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as all_coin
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import strategy_generator_v0_1 as generator
from crypto_autopilot.research.trend_family_evaluation_v0_1 import risk_from_config
from crypto_autopilot.strategy_research_loop import StrategyCandidate

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = {
    "v0.1": "config/strategy_generation_v0_1.json",
    "v0.2": "config/strategy_generation_v0_2.json",
}
PRICE_PLAN = "config/price_family_historical_evaluation_v0_2.json"

_lab: generator.Laboratory


def _load(path: str | Path) -> Any:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def laboratory(config: dict[str, Any]) -> generator.Laboratory:
    plan = _load(config["shared_plan"])
    return generator.Laboratory(config, plan, risk_from_config(_load(plan["rules"]["risk_config"])))


def _start_worker(config: dict[str, Any]) -> None:
    global _lab
    _lab = laboratory(config)


def _screen_one(
    config: dict[str, Any], tried: set[str], item: tuple[generator.Idea, str]
) -> generator.Screened:
    return generator.screen_idea(_lab, config, *item, tried)


def screen(
    config: dict[str, Any],
    workers: int,
    drawn: Sequence[tuple[generator.Idea, str]],
    tried: set[str],
) -> list[generator.Screened]:
    with ProcessPoolExecutor(workers, initializer=_start_worker, initargs=(config,)) as pool:
        return list(pool.map(partial(_screen_one, config, tried), drawn))


def registered_trials(
    config: dict[str, Any],
) -> tuple[tuple[StrategyCandidate, ...], dict[str, Any]]:
    """Return the candidates that another plan tries on the same history, and their rules."""

    if "registered_plan" in config:
        plan = _load(config["registered_plan"])
        registry = _load(plan["trial_registry"]["registry_config"])
        return all_coin.panel_candidates(plan, registry), plan["rules"]
    plan = _load(PRICE_PLAN)
    registry = _load(plan["trial_registry"]["registry_config"])
    rules = {**_load(plan["shared_plan"])["rules"], **plan["rules"]}
    return price.load_trials(plan, registry), rules


def _read_folder(folder: Path | None) -> list[Any]:
    if folder is None:
        return []
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]


def closed_on_this_history(config: dict[str, Any], closed: list[Any]) -> list[Any]:
    """A family that failed on other prices stays open here."""

    provider = _load(config["trial_budget"])["data"]["provider"]
    kept = []
    for item in closed:
        window = {k: v for k, v in item["data_window"].items() if k != "symbols"}
        if window["provider"] == provider:
            kept.append({**item, "data_window": window})  # The budget names the coins.
    return kept


def next_ledger(
    config: dict[str, Any],
    ledger: dict[str, Any],
    proposals: list[Any],
    closed: list[Any],
    workers: int,
) -> dict[str, Any]:
    registered, rules = registered_trials(config)
    return generator.add_batch(
        ledger,
        config=config,
        budget=_load(config["trial_budget"]),
        lab=laboratory(config),
        registered=registered,
        registered_rules=rules,
        proposals=proposals,
        closed=closed,
        screen=partial(screen, config, workers),
    )


def _text(ledger: dict[str, Any]) -> str:
    return json.dumps(ledger, indent=1, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--next", action="store_true", help="add one batch to the ledger")
    mode.add_argument("--reproduce", action="store_true", help="rebuild every recorded batch")
    parser.add_argument("--version", choices=sorted(CONFIGS), default="v0.1")
    parser.add_argument("--proposals", type=Path, help="folder with feedback proposals")
    parser.add_argument("--closed", type=Path, help="folder with closed families and horizons")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    arguments = parser.parse_args()
    config = _load(CONFIGS[arguments.version])
    path = ROOT / config["ledger"]
    current = _load(config["ledger"]) if path.exists() else generator.new_ledger(config)
    if arguments.reproduce:
        rebuilt = generator.new_ledger(config)
        for batch in current["batches"]:
            rebuilt = next_ledger(
                config, rebuilt, batch["proposals"], batch["closed"], arguments.workers
            )
        if rebuilt != current:
            raise SystemExit("the recorded batches could not be reproduced")
        print("reproduced", len(current["batches"]), generator.ledger_sha256(current))
        return 0
    proposals = _read_folder(arguments.proposals)
    closed = closed_on_this_history(config, _read_folder(arguments.closed))
    updated = next_ledger(config, current, proposals, closed, arguments.workers)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_text(updated), encoding="utf-8")
    ideas = updated["batches"][-1]["ideas"]
    print(json.dumps(Counter(row["status"] for row in ideas), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
