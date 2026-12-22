"""One virtual ledger for each registered strategy, so that strategies can be compared.

The recurring Paper account takes entries from all strategies under the limits of
the whole account. While it holds a position it opens no other one, so its record
cannot show how each strategy would have done. Every strategy therefore also trades
alone in its own ledger, with the same engine, prices, sizing and limits.

The Paper account is stepped first and never reads these ledgers. A fault in one
ledger drops only the new files of that ledger.
"""
from __future__ import annotations

import re
import shutil
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from crypto_autopilot.models import Candle
from crypto_autopilot.paper import account_risk_v0_1 as account_risk
from crypto_autopilot.paper.candle_gap_feed_v0_1 import CandleClient, CandleGapFeed
from crypto_autopilot.paper.cloud_candidate_adapter_v0_1 import EMPTY_REGISTRY_STATUS
from crypto_autopilot.paper.cloud_loop_v0_1 import CloudLoopReviewRequired
from crypto_autopilot.paper.cloud_loop_v0_3 import run_cloud_step
from crypto_autopilot.paper.cloud_report_reader_v0_3 import committed_report
from crypto_autopilot.paper.qualified_entries_v0_1 import QualifiedStrategy, choose_entries
from crypto_autopilot.paper.shared_record_store_v0_1 import SharedRecordStore

FOLDER = "books"
# The strategy and the first characters of its code hash. Changed code starts a new ledger.
LEDGER_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}-[0-9a-f]{12}")
DAY_MS = 86_400_000
# The longest holding time of each horizon. A strategy without a limit is long.
HORIZONS = (("SHORT", DAY_MS), ("SWING", 7 * DAY_MS))
# Order books must be at most 60 seconds away from the shared tick.
MAX_LEDGERS = 10
MAX_BYTES = 314_572_800
# The parts of the account's decision that a ledger repeats. The rest is found
# through the id of the account's report.
SHARED_FIELDS = ("schema", "provider", "as_of_ms", "market_status", "context_status",
                 "market_failure_reason")
DECISION_FIELDS = ("candidate_specs", "execution_selection_status", "execution_selection_reasons")


@dataclass(frozen=True, slots=True)
class Cycle:
    """What the Paper account already read and decided in this cycle."""

    report: Mapping[str, Any]
    report_id: str
    candles: Mapping[str, Sequence[Candle]]
    asks: Mapping[str, float]
    allowed_base_assets: frozenset[str]
    registry: Mapping[str, Any]
    policy: account_risk.AccountRiskPolicy
    client: CandleClient


def horizon(maximum_holding_ms: int | None) -> str:
    if maximum_holding_ms is not None:
        for name, limit in HORIZONS:
            if maximum_holding_ms <= limit:
                return name
    return "LONG"


def ledger_name(strategy: QualifiedStrategy) -> str:
    return f"{strategy.strategy_id}-{strategy.registration['implementation_sha256'][:12]}"


def ledger_names(root: Path) -> list[str]:
    folder = root / FOLDER
    return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []


def ledger_bytes(root: Path) -> int:
    return sum(path.stat().st_size for path in (root / FOLDER).rglob("*.json"))


def open_ledger(root: Path, name: str) -> SharedRecordStore:
    return SharedRecordStore((root / FOLDER / name).resolve())


def latest_report(store: SharedRecordStore) -> dict[str, Any] | None:
    slot = max(store.list_json_ids("cloud-result"), key=int, default=None)
    return None if slot is None else committed_report(store, slot)


def holds_position(store: SharedRecordStore, report: Mapping[str, Any]) -> bool:
    step = store.get_json("live-run-step", report["coordinator"]["step_id"])
    state = step and store.get_json("live-state", str(step["next_state_id"]))
    if not state:
        raise CloudLoopReviewRequired("PREVIOUS_STATE_PERSISTENCE_MISMATCH")
    return state["active_session"] is not None


def _step(
    root: Path, identity: Mapping[str, Any], strategy: QualifiedStrategy | None, cycle: Cycle,
) -> dict[str, Any]:
    store = SharedRecordStore(root.resolve())
    market, tick = cycle.report["market"], cycle.report["tick_ms"]
    feed = CandleGapFeed(cycle.client)
    recorded = account_risk.recorded_equity(
        store, from_slot=cycle.policy.drawdown_counted_from_slot)
    if strategy is None:
        registry = {**cycle.registry, "status": EMPTY_REGISTRY_STATUS, "strategies": []}
    else:
        registry = {**cycle.registry, "strategies": [strategy.registration]}

    def select(own: dict[str, Any], state: Mapping[str, Any]):
        # The loop stores this same mapping in the immutable report.
        feed.bind(state)
        risk = account_risk.assess_account_risk(
            state, recorded, tick_ms=tick, policy=cycle.policy)
        own.update({"account_risk": risk, "position_price_evidence": feed.evidence})
        view = {**market, "candidate_specs": []}
        chosen = choose_entries(
            view, state, registry=registry, strategies=() if strategy is None else (strategy,),
            risk=risk, policy=cycle.policy, candles=cycle.candles, asks=cycle.asks,
            allowed_base_assets=cycle.allowed_base_assets)
        own.update({name: view[name] for name in DECISION_FIELDS})
        return chosen

    return run_cloud_step(
        tick_ms=tick, scheduled_at_ms=cycle.report["scheduled_at_ms"],
        previous_slot=max(store.list_json_ids("cloud-result"), key=int, default=None),
        store=store, feed=feed, candidate_supplier=select, strategy_registry=registry,
        market_supplier=lambda: {
            **{name: market[name] for name in SHARED_FIELDS if name in market},
            "account_report_id": cycle.report_id, "strategy": dict(identity),
            "provider_requests_performed": 0},
        before_external=lambda: None, run_name=f"{FOLDER}/{identity['ledger']}",
        maximum_market_requests=0,
    )


def _identity(strategy: QualifiedStrategy) -> dict[str, Any]:
    limit = strategy.registration["maximum_holding_ms"]
    return {
        "ledger": ledger_name(strategy), "strategy_id": strategy.strategy_id,
        "strategy_family": strategy.family, "horizon": horizon(limit),
        "maximum_holding_ms": limit,
        "implementation_sha256": strategy.registration["implementation_sha256"],
    }


def _fault(error: Exception) -> str:
    # The run log is public, so only fixed reason codes are repeated.
    code = str(error)
    return code if re.fullmatch(r"[A-Z0-9_]+", code) else type(error).__name__


def step_ledgers(
    root: Path, strategies: Sequence[QualifiedStrategy], cycle: Cycle, *,
    check: Callable[..., None], maximum_bytes: int = MAX_BYTES,
) -> list[dict[str, Any]]:
    """Step every ledger that has something to do, and say what happened in each.

    A ledger with an open position is stepped in every cycle, also after its strategy
    has left the registry. The others only when the daily market context allows an
    entry, because nothing can change in them before that.
    """
    registered = {ledger_name(strategy): strategy for strategy in strategies}
    can_enter = (cycle.report["market"].get("market_status") == "CAPTURED"
                 and cycle.report["market"].get("context_status") == "AVAILABLE")
    due: list[tuple[bool, str, dict[str, Any]]] = []
    output: list[dict[str, Any]] = []
    for name in sorted({*registered, *ledger_names(root)}):
        try:
            store = open_ledger(root, name)
            report = latest_report(store)
            held = report is not None and holds_position(store, report)
            strategy = registered.get(name)
            if held or (strategy is not None and can_enter):
                identity = (_identity(strategy) if strategy is not None
                            else report["market"]["strategy"])
                due.append((not held, name, identity))
        except Exception as error:  # One broken ledger must not stop the others.
            output.append({"ledger": name, "status": "FAILED", "reason": _fault(error)})

    size = ledger_bytes(root)
    for position, (_, name, identity) in enumerate(sorted(due, key=lambda row: row[:2])):
        if position >= MAX_LEDGERS or size >= maximum_bytes:
            output.append({"ledger": name, "status": "SKIPPED", "reason": (
                "TOO_MANY_LEDGERS" if position >= MAX_LEDGERS else "LEDGER_SIZE_CAP_REACHED")})
            continue
        try:
            with tempfile.TemporaryDirectory() as folder:
                draft, target = Path(folder).resolve() / name, root / FOLDER / name
                if target.exists():
                    shutil.copytree(target, draft)
                report = _step(draft, identity, registered.get(name), cycle)
                check(report, registered=name in registered)
                shutil.copytree(draft, target, dirs_exist_ok=True)
            output.append({"status": "RECORDED", **describe(report)})
        except Exception as error:
            output.append({"ledger": name, "status": "FAILED", "reason": _fault(error)})
    return output


def describe(report: Mapping[str, Any]) -> dict[str, Any]:
    account, identity = report["account"], report["market"]["strategy"]
    return {
        "ledger": identity["ledger"], "horizon": identity["horizon"],
        "decision": report["state"], "reasons": report["reason_codes"],
        "equity_usd": account["equity_usd"], "open_positions": account["open_position_count"],
        "closed_positions": account["closed_position_count"],
        "provider_requests": report["operation_counts"]["provider_requests"],
    }
