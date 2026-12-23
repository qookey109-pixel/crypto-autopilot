"""Shadow validation of research-qualified strategies on new market captures.

Shadow sits between research and the Paper account. It runs the entry
rule that the Paper account would run. Only captures made by a `main` commit that
already held the registration count, so the rule is older than its data. Results
stay hidden until a fixed window is complete.

The caller supplies verified collection reports and funding. This module reads no
provider, storage or account. A pass is what `strategy_promotion_v0_1` needs to
register the strategy for the Paper account.
"""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from crypto_autopilot.backtest import (
    BacktestConfig,
    BacktestResult,
    FundingPoint,
    LongTradePlan,
    run_long_backtest,
)
from crypto_autopilot.models import Candle
from crypto_autopilot.paper.cloud_candidate_adapter_v0_1 import (
    ELIGIBLE_QUALIFICATION_STATE,
    ELIGIBLE_REGISTRY_STATUS,
    REGISTRY_SCHEMA as PAPER_REGISTRY_SCHEMA,
    _canonical_sha256,
)
from crypto_autopilot.paper.qualified_entries_v0_1 import (
    ENTRY_RULES,
    EntryLevels,
    EntryRule,
    StrategyNotExecutable,
    read_receipt,
    rule_sha256,
    validate_paper_entries,
)
from crypto_autopilot.research.prospective_shadow_analysis_v0_1 import aggregate_shadow_records
from crypto_autopilot.research.prospective_shadow_test_v0_1 import (
    build_shadow_signal_record,
    evaluate_shadow_outcomes,
)
from crypto_autopilot.research.trend_family_evaluation_v0_1 import _daily_path, _drawdown_pct
from crypto_autopilot.risk import RiskConfig
from crypto_autopilot.strategy_edge_validation import EdgeValidationError, _annualized_sharpe

HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
CONTRACT = "config/strategy_shadow_validation_v0_1.json"
REGISTRY = "config/strategy_shadow_registry_v0_1.json"
REGISTRY_SCHEMA = "qookey-strategy-shadow-registry-v0.1"

COLLECTING = "COLLECTING"
DATA_GAP = "DATA_GAP"
NOT_ENOUGH_TRADES = "NOT_ENOUGH_TRADES"
NOT_PASSED = "NOT_PASSED"
PASSED = "PASSED"


class ShadowRejected(ValueError):
    """Shadow evidence or a registration that cannot be trusted."""


@dataclass(frozen=True, slots=True)
class ShadowStrategy:
    registration: Mapping[str, Any]
    rule: EntryRule


@dataclass(frozen=True, slots=True)
class Capture:
    """One verified collection report and the time its archive became available."""

    published_ms: int
    report: Mapping[str, Any]

    @property
    def main_sha(self) -> str:
        return str(self.report["github"]["sha"])

    @property
    def entry_ms(self) -> int:
        """The first full UTC hour that starts after publication."""
        return (self.published_ms // HOUR_MS + 1) * HOUR_MS

    def markets(self) -> dict[str, Mapping[str, Any]]:
        return {row["symbol"]: row for row in self.report["collection"]["market_evidence"]}


@dataclass(frozen=True, slots=True)
class _Signal:
    symbol: str
    capture: Capture
    ask: float
    levels: EntryLevels


FundingReader = Callable[[str, int, int], Sequence[FundingPoint]]


def paper_registration(
    entry: Mapping[str, Any], family_report: Mapping[str, Any], shadow_receipt: Mapping[str, str]
) -> dict[str, Any]:
    """The Paper registration of a Shadow entry. Nothing in it is chosen after the test."""

    copied = ("strategy_id", "name", "version", "strategy_family", "symbols", "regimes",
              "model_dependency", "maximum_holding_ms", "implementation_sha256")
    if any(key not in entry for key in copied):
        raise ShadowRejected("SHADOW_REGISTRATION_INCOMPLETE")
    return {
        **{key: entry[key] for key in copied},
        "provider": "PIONEX_PUBLIC",
        "qualification": {
            "state": ELIGIBLE_QUALIFICATION_STATE,
            "paper_execution_authorized": True,
            "implementation_sha256": entry["implementation_sha256"],
            "receipt_path": entry["research_receipt"]["path"],
            "receipt_sha256": entry["research_receipt"]["sha256"],
            "family_validation_report_sha256": _canonical_sha256(family_report),
            "shadow_receipt_path": shadow_receipt["path"],
            "shadow_receipt_sha256": shadow_receipt["sha256"],
            "holdout_accessed": False,
            "source_switch_authorized": False,
            "model_promotion_authorized": False,
            "real_money_order_authorized": False,
            "live_trading_authorized": False,
        },
    }


def load_shadow_strategies(
    registry: Mapping[str, Any], root: Path, rules: Mapping[str, EntryRule] = ENTRY_RULES
) -> tuple[ShadowStrategy, ...]:
    """Bind each registration to its code, this contract and its research receipt."""

    entries = registry.get("strategies")
    if (
        registry.get("schema") != REGISTRY_SCHEMA
        or registry.get("automatic_promotion") is not True
        or not isinstance(entries, list)
        or len({entry["strategy_id"] for entry in entries}) != len(entries)
    ):
        raise ShadowRejected("SHADOW_REGISTRY_INVALID")
    contract = hashlib.sha256((root / CONTRACT).read_bytes()).hexdigest()
    output = []
    for entry in entries:
        code = entry["implementation_sha256"]
        rule = rules.get(entry["strategy_id"])
        if rule is None:
            raise StrategyNotExecutable("STRATEGY_RULE_MISSING")
        if rule_sha256(rule) != code:
            raise StrategyNotExecutable("STRATEGY_RULE_CHANGED_AFTER_REGISTRATION")
        if entry["contract_sha256"] != contract:
            raise ShadowRejected("SHADOW_CONTRACT_CHANGED_AFTER_REGISTRATION")
        if not entry["symbols"] or len(set(entry["symbols"])) != len(entry["symbols"]):
            raise ShadowRejected("SHADOW_SYMBOLS_INVALID")
        research = entry["research_receipt"]
        receipt = read_receipt(root, research["path"], research["sha256"], "RESEARCH")
        family = receipt.get("family_validation_report") or {}
        if (
            receipt.get("research_state") != "RESEARCH_QUALIFIED"
            or receipt.get("strategy_id") != entry["strategy_id"]
            or receipt.get("implementation_sha256") != code
            or family.get("family") != entry["strategy_family"]
            or family.get("state") != "FAMILY_EVIDENCE_READY_FOR_HUMAN_REVIEW"
        ):
            raise ShadowRejected("RESEARCH_NOT_QUALIFIED")
        # A missing Paper field must show now, not after the observation window.
        validate_paper_entries({
            "schema": PAPER_REGISTRY_SCHEMA, "status": ELIGIBLE_REGISTRY_STATUS,
            "production_fixture_admission": False, "automatic_promotion": True,
            "strategies": [paper_registration(entry, family, research)],
        })
        output.append(ShadowStrategy(entry, rule))
    return tuple(output)


def eligible_captures(
    strategy: ShadowStrategy,
    captures: Sequence[Capture],
    registry_at: Callable[[str], Mapping[str, Any]],
) -> tuple[Capture, ...]:
    """Keep captures whose own `main` commit already held this exact registration."""

    return tuple(
        sorted(
            (c for c in captures
             if strategy.registration in registry_at(c.main_sha).get("strategies", [])),
            key=lambda c: c.published_ms,
        )
    )


def _history(captures: Sequence[Capture], symbol: str) -> dict[int, Candle]:
    history: dict[int, Candle] = {}
    for capture in captures:
        market = capture.markets().get(symbol)
        for row in market["candles_60m"] if market else ():
            candle = Candle(**row)
            if history.setdefault(candle.time_ms, candle) != candle:
                raise ShadowRejected("CANDLE_REVISED_BETWEEN_CAPTURES")
    return history


def _signals(strategy: ShadowStrategy, captures: Sequence[Capture]) -> list[_Signal]:
    signals = []
    for capture in captures:
        markets = capture.markets()
        for symbol in strategy.registration["symbols"]:
            if symbol not in markets:
                continue
            candles = tuple(Candle(**row) for row in markets[symbol]["candles_60m"])
            ask = float(markets[symbol]["universe_market"]["ask_price"])
            levels = strategy.rule(candles, ask)
            if levels is not None and levels.stop_price < ask < levels.target_price:
                signals.append(_Signal(symbol, capture, ask, levels))
    return signals


def _holding_minutes(signals: Sequence[_Signal]) -> int | None:
    limits = {signal.levels.maximum_holding_ms for signal in signals}
    if len(limits) > 1:
        raise ShadowRejected("HOLDING_TIME_VARIES")
    limit = limits.pop() if limits else None
    return None if limit is None else limit // 60_000


def _horizon_summary(
    strategy: ShadowStrategy, signals: Sequence[_Signal],
    candles: Mapping[str, Sequence[Candle]], end: int,
) -> dict[str, object]:
    """Describe the signals with the existing fixed-horizon Shadow records."""

    pairs = []
    for signal in signals:
        record = build_shadow_signal_record(
            symbol=signal.symbol,
            as_of_ms=signal.capture.entry_ms,
            reference_price=signal.ask,
            qookey_candidate={
                "strategy_id": strategy.registration["strategy_id"],
                "version": strategy.registration["version"],
                "collection_run_id": signal.capture.report["github"]["run_id"],
                "direction": "LONG",
                "router_evaluated": False,
                **asdict(signal.levels),
            },
            router_result="MATCH",
            qookey_detected_at_ms=signal.capture.published_ms,
        )
        outcome = evaluate_shadow_outcomes(
            signal=record, candles=candles[signal.symbol], interval="60M", evaluated_at_ms=end
        )
        pairs.append({"signal": record, "outcome": outcome})
    return {"summary": aggregate_shadow_records(pairs), "records": pairs}


def _symbol_result(
    symbol: str, signals: Sequence[_Signal], candles: Sequence[Candle],
    funding: Sequence[FundingPoint], contract: Mapping[str, Any], risk: RiskConfig,
    holding: int | None,
) -> dict[str, Any]:
    plans = [
        LongTradePlan(
            plan_id=f"{symbol}:{signal.capture.report['github']['run_id']}",
            symbol=symbol,
            # The engine fills at the open of the first bar after this time.
            signal_time_ms=signal.capture.entry_ms - HOUR_MS,
            stop_price=signal.levels.stop_price,
            target_price=signal.levels.target_price,
        )
        for signal in signals
    ]

    def run(cost: Mapping[str, float]) -> tuple[BacktestConfig, BacktestResult]:
        config = BacktestConfig(
            taker_fee_bps=cost["fee"], slippage_bps=cost["slippage"], risk=risk,
            max_holding_minutes=holding,
        )
        return config, run_long_backtest(
            candles_by_symbol={symbol: tuple(candles)}, plans=plans, funding_points=funding,
            config=config,
        )

    costs, decision = contract["costs_bps_per_side"], contract["decision"]
    config, base = run(costs["base"])
    stress = run(costs["stress"])[1].metrics.return_pct
    daily, _ = _daily_path(
        candles, funding, base.trades, config.initial_equity_usd, config.taker_fee_bps, HOUR_MS
    )
    try:
        sharpe = _annualized_sharpe(daily, decision["periods_per_year"])
    except EdgeValidationError:
        sharpe = None  # The account never moved.
    traded = base.metrics.trade_count > 0
    return {
        "signals": len(plans),
        "rejected_signals": dict(Counter(reason for _, reason in base.rejected_plans)),
        "trade_count": base.metrics.trade_count,
        "return_pct": base.metrics.return_pct,
        "stress_return_pct": stress,
        "annualized_sharpe": sharpe,
        "win_rate": base.metrics.win_rate if traded else None,
        "profit_factor": base.metrics.profit_factor,
        "daily_drawdown_pct": _drawdown_pct(daily),
        "funding_usd": base.metrics.total_funding_usd if traded else None,
        "buy_and_hold_return_pct": (candles[-1].close / candles[0].open - 1) * 100,
        "trades": [asdict(trade) for trade in base.trades],
        "passed": sharpe is not None
        and sharpe >= decision["minimum_annualized_sharpe"]
        and stress > 0,
    }


def _state(
    results: Mapping[str, Mapping[str, Any]], minimum_trades: int
) -> tuple[str, list[str]]:
    failed = [s for s, row in results.items() if row["trade_count"] and not row["passed"]]
    if failed:
        return NOT_PASSED, [f"{symbol}:RESULT_BELOW_THRESHOLD" for symbol in failed]
    silent = [s for s, row in results.items() if not row["trade_count"]]
    if silent:
        return NOT_ENOUGH_TRADES, [f"{symbol}:NO_TRADE_IN_WINDOW" for symbol in silent]
    trades = sum(row["trade_count"] for row in results.values())
    if trades < minimum_trades:
        return NOT_ENOUGH_TRADES, [f"{trades}_OF_{minimum_trades}_TRADES"]
    return PASSED, ["ALL_SYMBOLS_MEET_THE_EXISTING_THRESHOLDS"]


def evaluate_shadow(
    *,
    strategy: ShadowStrategy,
    captures: Sequence[Capture],
    contract: Mapping[str, Any],
    risk: RiskConfig,
    read_funding: FundingReader,
) -> dict[str, Any]:
    """Report progress while the window is open, and one fixed result afterwards.

    `captures` must come from `eligible_captures`. Funding is read only when the
    window is complete.
    """

    registration = strategy.registration
    report = {
        "schema": "qookey-strategy-shadow-report-v0.1",
        "stage": "SHADOW",
        "provider": contract["source"]["provider"],
        **{key: registration[key]
           for key in ("strategy_id", "version", "strategy_family", "implementation_sha256",
                       "contract_sha256", "research_receipt")},
        "capture_run_ids": [c.report["github"]["run_id"] for c in captures],
        "state": COLLECTING,
        "reasons": ["WINDOW_NOT_COMPLETE"],
        "window": None,
        "decisions": None,
        "missing_hours": None,
        "results": None,
        "signal_horizons": None,
        "limitations": [
            "Signals that appear and end between two captures are not seen.",
            "The strategy router and market regime are not evaluated here.",
            "A few weeks of trades check direction and behaviour. They do not prove an edge.",
        ],
        "authority": {
            "paper_registration_after_a_pass": True,
            "real_money_order_authorized": False,
        },
    }
    if captures:
        report.update(_evaluate_window(strategy, captures, contract, risk, read_funding))
    return {**report, "report_id": _canonical_sha256(report)}


def _evaluate_window(
    strategy: ShadowStrategy, captures: Sequence[Capture], contract: Mapping[str, Any],
    risk: RiskConfig, read_funding: FundingReader,
) -> dict[str, Any]:
    symbols, days = strategy.registration["symbols"], contract["clock"]["window_days"]
    start = -(-captures[0].published_ms // DAY_MS) * DAY_MS
    end = start + days * DAY_MS
    history = {symbol: _history(captures, symbol) for symbol in symbols}
    known = {s: min(max(rows) + HOUR_MS, end) if rows else start for s, rows in history.items()}
    inside = [c for c in captures if start <= c.entry_ms < end]
    missing = {
        s: sum(hour not in history[s] for hour in range(start, known[s], HOUR_MS))
        for s in symbols
    }
    progress = {
        "window": {
            "start_ms": start, "end_ms": end, "days_required": days,
            "days_observed": max(0, (min(known.values()) - start) // DAY_MS),
        },
        "decisions": {s: sum(s in c.markets() for c in inside) for s in symbols},
        "missing_hours": missing,
    }
    if any(missing.values()):
        # A capture holds the last 240 hours, so a later one cannot fill this.
        return {**progress, "state": DATA_GAP, "reasons": ["CANDLE_HOURS_MISSING"]}
    if min(known.values()) < end:
        return progress

    funding = {symbol: tuple(read_funding(symbol, start, end)) for symbol in symbols}
    if not all(funding.values()):
        return {**progress, "state": DATA_GAP, "reasons": ["FUNDING_MISSING"]}
    candles = {
        s: tuple(history[s][hour] for hour in range(start, end, HOUR_MS)) for s in symbols
    }
    signals = _signals(strategy, inside)
    holding = _holding_minutes(signals)
    results = {
        symbol: _symbol_result(
            symbol, [s for s in signals if s.symbol == symbol], candles[symbol],
            funding[symbol], contract, risk, holding,
        )
        for symbol in symbols
    }
    yearly = contract["decision"]["minimum_trades_per_year"]
    state, reasons = _state(results, math.ceil(yearly * days / 365))
    return {
        **progress, "state": state, "reasons": reasons, "results": results,
        "signal_horizons": _horizon_summary(strategy, signals, candles, end),
    }
