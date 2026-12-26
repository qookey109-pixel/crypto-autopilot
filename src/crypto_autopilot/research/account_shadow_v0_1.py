"""Shadow validation of strategies that trade many coins, judged as one account.

`strategy_shadow_v0_1` asks every coin for a profit, which fits a strategy of a few coins.
Here the frozen strategy code runs once on the market data of a fixed window that began after
its registration, and the thresholds apply to the whole account. A replay may hold long, short
or two-leg positions, because only the value of its account is judged.

Results stay hidden until the window is over. This module reads no provider or file of results.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.paper.qualified_entries_v0_1 import read_receipt
from crypto_autopilot.research import daily_breakout_earlier_years_v0_1 as fixed
from crypto_autopilot.research import hedged_funding_account_v0_1
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import pionex_all_coin_sources_v0_1 as sources
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.account_replay_v0_1 import Replay
from crypto_autopilot.research.strategy_shadow_v0_1 import (
    COLLECTING,
    NOT_ENOUGH_TRADES,
    NOT_PASSED,
    PASSED,
    ShadowRejected,
)

HOUR_MS, DAY_MS = 3_600_000, panel.DAY_MS
CONTRACT = "config/account_shadow_validation_v0_1.json"
REGISTRY = "config/account_shadow_registry_v0_1.json"
REGISTRY_SCHEMA = "qookey-account-shadow-registry-v0.1"

# The strategies that can be registered. Each reads its data with a client and its own plan.
Loader = Callable[[sources.PionexHistory, Mapping[str, Any]], Replay]
REPLAYS: Mapping[str, Loader] = {"hedged-funding": hedged_funding_account_v0_1.load}


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_path(loader: Loader) -> str:
    """The file of a loader, as a path in the repository."""

    return f"src/{loader.__module__.replace('.', '/')}.py"


def load_registered(
    registry: Mapping[str, Any], root: Path,
    replays: Mapping[str, Loader] = REPLAYS, *, schema: str = REGISTRY_SCHEMA,
    may_change: frozenset[str] = frozenset(),
) -> list[tuple[Mapping[str, Any], dict[str, Any]]]:
    """Return each registration with its plan. Any change since the registration stops the run.

    A later stage passes the files that no longer matter to it as `may_change`.
    """

    entries = registry.get("strategies")
    if (registry.get("schema") != schema or not isinstance(entries, list)
            or len({entry["strategy_id"] for entry in entries}) != len(entries)):
        raise ShadowRejected("ACCOUNT_SHADOW_REGISTRY_INVALID")
    contract = json.loads((root / CONTRACT).read_text(encoding="utf-8"))
    output = []
    for entry in entries:
        if entry["strategy_id"] not in replays:
            raise ShadowRejected("STRATEGY_REPLAY_MISSING")
        plan = json.loads((root / entry["plan"]).read_text(encoding="utf-8"))
        # The plan names the code that decides the result. The loader runs it over a period.
        bound = {CONTRACT, source_path(replays[entry["strategy_id"]]), entry["plan"],
                 *plan["frozen_code_sha256"]}
        if set(entry["sha256"]) != bound:
            raise ShadowRejected("ACCOUNT_SHADOW_REGISTRATION_INCOMPLETE")
        if any(file_sha256(root / path) != value for path, value in entry["sha256"].items()
               if path not in may_change):
            raise ShadowRejected("CODE_OR_PLAN_CHANGED_AFTER_REGISTRATION")
        if len(set(plan["data"]["symbols"])) < contract["applies_to"]["minimum_symbols"]:
            raise ShadowRejected("TOO_FEW_COINS_FOR_THE_ACCOUNT_RULE")
        research = entry["research_receipt"]
        receipt = read_receipt(root, research["path"], research["sha256"], "RESEARCH")
        if (receipt.get("plan") != entry["plan"]
                or receipt["result"]["outcome"] != plan["strategy"]["outcome_if_passed"]):
            raise ShadowRejected("RESEARCH_NOT_QUALIFIED")
        output.append((entry, plan))
    return output


def window(registered_ms: int, contract: Mapping[str, Any]) -> tuple[int, int]:
    start = (registered_ms // DAY_MS + 1) * DAY_MS
    return start, start + contract["clock"]["window_days"] * DAY_MS


def plan_for_window(
    plan: Mapping[str, Any], start_ms: int, end_ms: int, contract: Mapping[str, Any]
) -> dict[str, Any]:
    """The frozen plan with the dates of this window. Everything else stays."""

    data = contract["data"]
    first = max(start_ms - data["history_days_before_the_window"] * DAY_MS,
                shared.utc_ms(data["earliest_start_utc"]))
    dates = {name: datetime.fromtimestamp(value / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
             for name, value in (("start_utc", first), ("end_exclusive_utc", end_ms))}
    return {**plan, "data": {**plan["data"], **dates}}


def judge(
    replay: Replay, start_ms: int, end_ms: int, contract: Mapping[str, Any]
) -> dict[str, Any]:
    """Apply the thresholds to the account. Few trades never hide a loss."""

    rules, none = contract["decision"], frozenset[str]()
    base = replay(start_ms, end_ms, "base", none)
    ranked = sorted(base.by_coin, key=lambda coin: (-base.by_coin[coin], coin))
    best = ranked[: rules["best_coins_removed"]]
    stressed = panel._compound_pct(replay(start_ms, end_ms, "stress", none).daily_returns)
    trimmed = panel._compound_pct(
        replay(start_ms, end_ms, "base", frozenset(best)).daily_returns)
    sharpe = fixed._sharpe(base.daily_returns, rules["periods_per_year"])
    checks = {
        "sharpe_not_below_minimum":
            sharpe is not None and sharpe >= rules["minimum_annualized_sharpe"],
        "profit_after_stress_costs": stressed > 0,
        "profit_without_best_coins": trimmed > 0,
    }
    needed = math.ceil(rules["minimum_trades_per_year"] * contract["clock"]["window_days"] / 365)
    if base.trades and not all(checks.values()):
        state = NOT_PASSED
    else:
        state = PASSED if base.trades >= needed else NOT_ENOUGH_TRADES
    return {
        "state": state, "checks": checks, "trades": base.trades, "trades_needed": needed,
        "coins_traded": len(base.by_coin),
        "return_pct": panel._compound_pct(base.daily_returns),
        "stress_return_pct": stressed, "return_without_best_coins_pct": trimmed,
        "best_coins": best, "annualized_sharpe": sharpe,
        "daily_drawdown_pct": shared._drawdown_pct(base.daily_returns),
        "result_by_coin_usd": dict(base.by_coin),
    }


def evaluate(
    entry: Mapping[str, Any], plan: Mapping[str, Any], registered_ms: int, *, now_ms: int,
    contract: Mapping[str, Any], client: sources.PionexHistory,
    replays: Mapping[str, Loader] = REPLAYS,
) -> dict[str, Any]:
    """Report the dates while the window is open, and one fixed result afterwards."""

    start, end = window(registered_ms, contract)
    report = {
        "schema": "qookey-account-shadow-report-v0.1", "stage": "SHADOW",
        "strategy_id": entry["strategy_id"], "name": entry["name"], "sha256": entry["sha256"],
        "window": {"start_ms": start, "end_ms": end,
                   "days_observed": min(max(0, (now_ms - start) // DAY_MS),
                                        contract["clock"]["window_days"])},
        "state": COLLECTING, "result": None,
    }
    if now_ms < end + contract["clock"]["read_delay_hours"] * HOUR_MS:
        return with_id(report)
    dated = plan_for_window(plan, start, end, contract)
    result = judge(replays[entry["strategy_id"]](client, dated), start, end, contract)
    return with_id({**report, "state": result["state"], "result": result})


def with_id(report: Mapping[str, Any]) -> dict[str, Any]:
    """The report with a hash of its content, so that a receipt cannot be edited unseen."""

    body = {key: value for key, value in report.items() if key != "report_id"}
    return {**body, "report_id": sha256_json(body)}
