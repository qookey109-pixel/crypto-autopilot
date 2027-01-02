"""Account limits for the recurring Paper account.

Per-trade risk, leverage, the daily loss limit and the daily position limit come
from the existing sizing policy, and exposure limits from the existing portfolio
policy. This module measures the account against them, and the drawdown of the whole
account against a reference line. The config says whether that line stops new entries.
"""
from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from crypto_autopilot.paper.cloud_loop_v0_1 import CloudLoopReviewRequired, digest
from crypto_autopilot.portfolio.admission_v0_1 import (
    PortfolioPolicy,
    portfolio_policy_from_config,
)
from crypto_autopilot.risk import PositionSizingPolicy, position_sizing_policy_from_config

CONFIG = "config/paper_account_risk_v0_1.json"
DAY_MS = 86_400_000
FIXED = {
    "schema": "qookey-paper-account-risk-v0.1",
    "status": "ACTIVE_VIRTUAL_ACCOUNT_ONLY",
    "position_sizing": "config/risk_position_sizing_v0_1.json",
    "portfolio_admission": "config/portfolio_admission_v0_1.json",
}
AT_DRAWDOWN_LIMIT = {"RECORD_AND_SHOW_ONLY": False,
                     "STOP_NEW_ENTRIES_KEEP_EXITS_UNTIL_REVIEWED_RESET": True}


class ReportStore(Protocol):
    def list_json_ids(self, kind: str) -> tuple[str, ...]: ...
    def get_json(self, kind: str, object_id: str) -> dict[str, Any] | None: ...


@dataclass(frozen=True, slots=True)
class AccountRiskPolicy:
    sizing: PositionSizingPolicy
    portfolio: PortfolioPolicy
    maximum_drawdown_fraction: float
    # A reviewed reset after a stop moves this forward. Evidence is never edited.
    drawdown_counted_from_slot: int = 0
    stops_at_drawdown_limit: bool = True

    def __post_init__(self) -> None:
        limit, first = self.maximum_drawdown_fraction, self.drawdown_counted_from_slot
        if type(limit) is not float or not 0 < limit < 1:
            raise ValueError("maximum_drawdown_fraction must be a number in (0, 1)")
        if type(first) is not int or first < 0:
            raise ValueError("drawdown_counted_from_slot must be a slot number")


def load_account_risk_policy(root: Path) -> AccountRiskPolicy:
    def read(name: str) -> dict[str, Any]:
        return json.loads((root / name).read_text(encoding="utf-8"))

    config = read(CONFIG)
    if {key: config.get(key) for key in FIXED} != FIXED:
        raise ValueError("Paper account risk scope changed without a code review")
    if config.get("at_drawdown_limit") not in AT_DRAWDOWN_LIMIT:
        raise ValueError("at_drawdown_limit is not a reviewed choice")
    portfolio = portfolio_policy_from_config(read(FIXED["portfolio_admission"]))
    if portfolio != PortfolioPolicy():
        # The existing Paper loop admits a basket under its built-in limits.
        raise ValueError("portfolio limits differ from the ones the Paper loop applies")
    return AccountRiskPolicy(
        sizing=position_sizing_policy_from_config(read(FIXED["position_sizing"])),
        portfolio=portfolio,
        maximum_drawdown_fraction=config["maximum_drawdown_fraction"],
        drawdown_counted_from_slot=config["drawdown_counted_from_slot"],
        stops_at_drawdown_limit=AT_DRAWDOWN_LIMIT[config["at_drawdown_limit"]],
    )


def recorded_equity(store: ReportStore, *, from_slot: int = 0) -> tuple[float, ...]:
    """Read the equity of every committed slot, oldest first, from verified reports."""
    output = []
    for slot in sorted(store.list_json_ids("cloud-result"), key=int):
        if int(slot) < from_slot:
            continue
        pointer = store.get_json("cloud-result", slot) or {}
        report = store.get_json("cloud-report", str(pointer.get("report_id")))
        if report is None or digest(report) != pointer.get("report_id"):
            raise CloudLoopReviewRequired("RESULT_REPORT_MISMATCH")
        output.append(float(report["account"]["equity_usd"]))
    return tuple(output)


def assess_account_risk(
    state: Mapping[str, Any], recorded: Sequence[float], *,
    tick_ms: int, policy: AccountRiskPolicy,
) -> dict[str, Any]:
    """Measure verified account state. The result is stored with the decision.

    The line uses the deepest drawdown since counting began, so it stays passed after a
    recovery. Entries stop there only when the policy says so, and then only a reviewed
    change of ``drawdown_counted_from_slot`` ends the stop.
    """
    checkpoint = state["checkpoint_report"]
    account = checkpoint["account_snapshot"]
    # A trade in the first slot must not hide its own loss.
    opening = () if policy.drawdown_counted_from_slot else (account["initial_equity_usd"],)
    peak = deepest = current = 0.0
    for equity in (*opening, *recorded, account["equity_usd"]):
        peak = max(peak, equity)
        current = 1 - equity / peak
        deepest = max(deepest, current)

    passed = round(deepest, 8) >= policy.maximum_drawdown_fraction
    today = tick_ms // DAY_MS
    realized, opened = 0.0, 0
    for record in checkpoint["next_account_input"]["records"]:
        result = record["paper_lifecycle_report"]["result"]
        if result["exit_time_ms"] is not None and result["exit_time_ms"] // DAY_MS == today:
            realized += result["net_pnl_usd"]
        if result["fills"] and result["fills"][0]["time_ms"] // DAY_MS == today:
            opened += 1
    # One R is the risk budget of one trade on the equity that began the day.
    one_r = (account["cash_usd"] - realized) * policy.sizing.risk_fraction_per_trade
    return {
        "schema": "qookey-paper-account-risk-report-v0.1",
        "equity_usd": account["equity_usd"],
        "peak_equity_usd": round(peak, 8),
        "drawdown_fraction": round(current, 8),
        "deepest_drawdown_fraction": round(deepest, 8),
        "maximum_drawdown_fraction": policy.maximum_drawdown_fraction,
        "drawdown_counted_from_slot": policy.drawdown_counted_from_slot,
        "drawdown_limit_passed": passed,
        "new_entries_stopped": passed and policy.stops_at_drawdown_limit,
        "realized_today_usd": round(realized, 8),
        "realized_daily_r": round(realized / one_r, 8) if one_r > 0 else 0.0,
        "daily_loss_limit_r": policy.sizing.daily_loss_limit_r,
        "new_positions_today": opened,
        "maximum_new_positions_per_day": policy.sizing.max_new_positions_per_day,
    }
