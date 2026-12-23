"""Turn the signals of qualified strategies into sized Paper candidates.

This is the step between a registered strategy and the existing Paper loop. A
strategy only names its stop, target and maximum holding time. Position size comes
from the existing risk engine, and the existing candidate adapter and portfolio
admission still decide whether the result may be used. No strategy is defined or
selected here.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from crypto_autopilot.models import Candle
from crypto_autopilot.paper.account_risk_v0_1 import AccountRiskPolicy
from crypto_autopilot.paper.cloud_candidate_adapter_v0_1 import (
    _canonical_sha256,
    select_qualified_candidates,
    validate_strategy_registry,
)
from crypto_autopilot.portfolio.admission_v0_1 import OVERLAP_GROUPS
from crypto_autopilot.risk import PositionSizingPolicy, plan_position_size

# A basket that uses a whole limit must not exceed it through rounding.
ROUNDING_MARGIN = 0.999999
# The id also names the ledger folder of the strategy.
STRATEGY_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


@dataclass(frozen=True, slots=True)
class EntryLevels:
    stop_price: float
    target_price: float
    # The limit that the strategy was tested with, or None if it had none.
    maximum_holding_ms: int | None


# Closed 60M candles, oldest first, and the current ask. None means no signal.
EntryRule = Callable[[Sequence[Candle], float], EntryLevels | None]

# A tested pull request adds a rule here together with its Shadow registration.
ENTRY_RULES: Mapping[str, EntryRule] = {}


class StrategyNotExecutable(ValueError):
    """A registered strategy whose code or evidence does not match its entry."""


@dataclass(frozen=True, slots=True)
class QualifiedStrategy:
    registration: Mapping[str, Any]
    family_report: Mapping[str, Any]
    rule: EntryRule

    @property
    def strategy_id(self) -> str:
        return str(self.registration["strategy_id"])

    @property
    def family(self) -> str:
        return str(self.registration["strategy_family"])


@dataclass(frozen=True, slots=True)
class EntryProposal:
    specs: tuple[Mapping[str, Any], ...] = ()
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _Signal:
    strategy: QualifiedStrategy
    route: Mapping[str, Any]
    regime: str
    ask: float
    levels: EntryLevels


def rule_sha256(rule: EntryRule) -> str:
    """Hash the source file of a rule, so an edited rule needs a new review."""
    source = inspect.getsourcefile(rule)
    if source is None:
        raise StrategyNotExecutable("STRATEGY_RULE_SOURCE_MISSING")
    return hashlib.sha256(Path(source).read_bytes()).hexdigest()


def read_receipt(root: Path, path: object, sha256: object, name: str) -> dict[str, Any]:
    """Read a committed receipt that the caller names by path and content hash."""
    target = (root / str(path)).resolve()
    if (root / "research/receipts").resolve() not in target.parents or not target.is_file():
        raise StrategyNotExecutable(f"{name}_RECEIPT_MISSING")
    body = target.read_bytes()
    if hashlib.sha256(body).hexdigest() != sha256:
        raise StrategyNotExecutable(f"{name}_RECEIPT_CHANGED")
    return json.loads(body)


def _require_shadow_pass(registration: Mapping[str, Any], root: Path) -> None:
    """Paper needs a passed Shadow report for exactly this strategy and code."""
    qualification = registration["qualification"]
    review = read_receipt(root, qualification.get("shadow_receipt_path"),
                          qualification.get("shadow_receipt_sha256"), "SHADOW")
    report = review.get("shadow_report")
    if (
        review.get("decision") != "SHADOW_PASSED"
        or not isinstance(report, dict)
        or report.get("state") != "PASSED"
        or report.get("report_id") != _canonical_sha256(
            {key: value for key, value in report.items() if key != "report_id"})
        or report.get("strategy_id") != registration["strategy_id"]
        or report.get("implementation_sha256") != registration["implementation_sha256"]
    ):
        raise StrategyNotExecutable("SHADOW_NOT_PASSED")


def validate_paper_entries(registry: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    """Check everything about the registrations that needs neither code nor receipts."""
    registrations: dict[str, Mapping[str, Any]] = validate_strategy_registry(registry)
    for strategy_id, registration in registrations.items():
        if STRATEGY_ID.fullmatch(strategy_id) is None:
            raise StrategyNotExecutable("STRATEGY_ID_INVALID")
        # The tested limit decides the horizon. None is a strategy without one.
        limit = registration.get("maximum_holding_ms", 0)
        if limit is not None and (type(limit) is not int or limit <= 0):
            raise StrategyNotExecutable("STRATEGY_HOLDING_TIME_MISSING")
        if registration["strategy_family"] not in OVERLAP_GROUPS:
            raise StrategyNotExecutable("STRATEGY_FAMILY_UNKNOWN")
    return registrations


def load_qualified_strategies(
    registry: Mapping[str, Any], root: Path,
    rules: Mapping[str, EntryRule] = ENTRY_RULES,
) -> tuple[QualifiedStrategy, ...]:
    """Bind each registration to its reviewed code and its recorded evidence."""
    output = []
    for strategy_id, registration in validate_paper_entries(registry).items():
        rule = rules.get(strategy_id)
        if rule is None:
            raise StrategyNotExecutable("STRATEGY_RULE_MISSING")
        if rule_sha256(rule) != registration["implementation_sha256"]:
            raise StrategyNotExecutable("STRATEGY_RULE_CHANGED_AFTER_QUALIFICATION")
        qualification = registration["qualification"]
        report = read_receipt(root, qualification["receipt_path"],
                              qualification["receipt_sha256"], "QUALIFICATION",
                              ).get("family_validation_report")
        if (not isinstance(report, dict) or _canonical_sha256(report)
                != qualification["family_validation_report_sha256"]):
            raise StrategyNotExecutable("FAMILY_VALIDATION_REPORT_MISMATCH")
        _require_shadow_pass(registration, root)
        output.append(QualifiedStrategy(registration, report, rule))
    return tuple(output)


def _regime(strategy: QualifiedStrategy, route: Mapping[str, Any]) -> str | None:
    """Return the regime under which the router matched this strategy, if any."""
    registration = strategy.registration
    if route["symbol"] not in registration["symbols"]:
        return None
    for match in route["matches"]:
        if (match["family"] == strategy.family and match["direction"] == "LONG"
                and match["regime_state"] in registration["regimes"]):
            return str(match["regime_state"])
    return None


def _signals(
    market: Mapping[str, Any], strategies: Sequence[QualifiedStrategy],
    candles: Mapping[str, Sequence[Candle]], asks: Mapping[str, float], account_as_of_ms: int,
) -> tuple[list[_Signal], list[str]]:
    signals, reasons = [], []
    # Routes keep the attention order of the existing opportunity engine.
    for route in market["routes"]:
        symbol = route["symbol"]
        for strategy in strategies:
            regime = _regime(strategy, route)
            if regime is None:
                continue
            if market["market_evidence"][symbol]["last_bar_ms"] < account_as_of_ms:
                reasons.append("SIGNAL_OLDER_THAN_LAST_ACCOUNT_CHANGE")
                continue
            ask = asks[symbol]
            levels = strategy.rule(candles[symbol], ask)
            if levels is None:
                continue
            if levels.maximum_holding_ms != strategy.registration["maximum_holding_ms"]:
                reasons.append("HOLDING_TIME_DIFFERS_FROM_REGISTRY")
                continue
            if not levels.stop_price < ask < levels.target_price:
                reasons.append("PRICE_ALREADY_PAST_STOP_OR_TARGET")
                continue
            signals.append(_Signal(strategy, route, regime, ask, levels))
            break  # One position per market.
    return signals, reasons


def _sizing_policy(
    policy: AccountRiskPolicy, equity: float, count: int, group_count: int,
) -> PositionSizingPolicy:
    """Share the existing portfolio limits equally between the new positions."""
    limits, sizing = policy.portfolio, policy.sizing
    risk = min(
        limits.maximum_symbol_realized_risk_fraction,
        limits.maximum_total_realized_risk_fraction / count,
        limits.maximum_overlap_group_realized_risk_fraction / group_count,
    ) * ROUNDING_MARGIN
    notional = equity * ROUNDING_MARGIN * min(
        limits.maximum_symbol_notional_fraction,
        limits.maximum_gross_notional_fraction / count,
    )
    if sizing.maximum_notional_usd is not None:
        notional = min(notional, sizing.maximum_notional_usd)
    return replace(
        sizing, risk_fraction_per_trade=min(sizing.risk_fraction_per_trade, risk),
        maximum_notional_usd=notional,
    )


def propose_entries(
    *, market: Mapping[str, Any], state: Mapping[str, Any],
    strategies: Sequence[QualifiedStrategy], candles: Mapping[str, Sequence[Candle]],
    asks: Mapping[str, float], risk: Mapping[str, Any], policy: AccountRiskPolicy,
) -> EntryProposal:
    """Size new entries, or say why there are none. Open positions are not touched."""
    if not strategies:
        return EntryProposal()
    if state["active_session"] is not None:
        return EntryProposal(reasons=("POSITION_ALREADY_OPEN",))
    if market.get("market_status") != "CAPTURED" or market.get("context_status") != "AVAILABLE":
        return EntryProposal()  # The report already names the missing input.
    room = policy.sizing.max_new_positions_per_day - risk["new_positions_today"]
    if room <= 0:
        return EntryProposal(reasons=("DAILY_POSITION_COUNT_GATE",))

    account = state["checkpoint_report"]["account_snapshot"]
    signals, reasons = _signals(market, strategies, candles, asks, account["as_of_ms"])
    if len(signals) > room:
        reasons.append("DAILY_POSITION_COUNT_GATE")
        signals = signals[:room]
    groups = Counter(OVERLAP_GROUPS[signal.strategy.family] for signal in signals)
    specs = []
    for signal in signals:
        family, registration = signal.strategy.family, signal.strategy.registration
        evidence = market["market_evidence"][signal.route["symbol"]]
        plan = plan_position_size(
            direction="LONG", equity_usd=account["equity_usd"], entry_price=signal.ask,
            stop_price=signal.levels.stop_price,
            realized_daily_r=risk["realized_daily_r"],
            new_positions_today=risk["new_positions_today"],
            policy=_sizing_policy(policy, account["equity_usd"], len(signals),
                                  groups[OVERLAP_GROUPS[family]]),
        )
        if plan.status != "SIZING_READY":
            reasons.append(plan.reason.upper())
            continue
        specs.append({
            "target_price": signal.levels.target_price,
            "maximum_holding_ms": signal.levels.maximum_holding_ms,
            "candidate": {
                "strategy_id": signal.strategy.strategy_id,
                "strategy_family": family,
                "symbol": signal.route["symbol"],
                "direction": plan.direction,
                "regime_state": signal.regime,
                "provider": registration["provider"],
                "as_of_ms": evidence["last_bar_ms"],
                "market_evidence_sha256": evidence["sha256"],
                "strategy_route_sha256": _canonical_sha256(signal.route),
                "qualification_receipt_sha256":
                    registration["qualification"]["receipt_sha256"],
                "strategy_implementation_sha256": registration["implementation_sha256"],
                "entry_price": plan.entry_price,
                "stop_price": plan.stop_price,
                "family_validation_report": signal.strategy.family_report,
                "position_sizing_plan": asdict(plan),
            },
        })
    if not specs and not reasons:
        reasons.append("NO_ENTRY_SIGNAL")
    return EntryProposal(tuple(specs), tuple(dict.fromkeys(reasons)))


def choose_entries(
    market: dict[str, Any], state: Mapping[str, Any], *, registry: Mapping[str, Any],
    strategies: Sequence[QualifiedStrategy], risk: Mapping[str, Any],
    policy: AccountRiskPolicy, candles: Mapping[str, Sequence[Candle]],
    asks: Mapping[str, float], allowed_base_assets: frozenset[str],
) -> tuple[Mapping[str, Any], ...]:
    """Return the entries of one account and write the reasons into its market report."""
    if risk["new_entries_stopped"]:
        market["execution_selection_status"] = "REVIEW_REQUIRED"
        market["execution_selection_reasons"] = ["ACCOUNT_DRAWDOWN_LIMIT"]
        return ()
    entries = propose_entries(
        market=market, state=state, strategies=strategies, risk=risk, policy=policy,
        candles=candles, asks=asks)
    market["candidate_specs"] = list(entries.specs)
    if entries.specs or not strategies:
        selection = select_qualified_candidates(
            market, state, registry, allowed_base_assets=allowed_base_assets)
        market["execution_selection_status"] = selection.status
        market["execution_selection_reasons"] = [*selection.reasons, *entries.reasons]
        return selection.candidates
    market["execution_selection_status"] = "NO_CANDIDATES"
    market["execution_selection_reasons"] = list(entries.reasons)
    return ()
