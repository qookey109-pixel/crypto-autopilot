"""Bounded synthetic regression batch. No external input, ranking or promotion."""
from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from crypto_autopilot.backtest import BacktestConfig, FundingPoint, LongTradePlan, run_long_backtest
from crypto_autopilot.models import Candle
from crypto_autopilot.research.frozen_trials_v0_1 import (
    RESEARCH_CONFIG_SHA256,
    build_frozen_registry,
    read_frozen_policy,
)
from crypto_autopilot.strategy_research_loop import (
    audit_paper_performance,
    paper_ledger_from_backtest_result,
    paper_ledger_from_dict,
    policy_from_config,
)

CONFIG = Path(__file__).resolve().parents[1] / "config/strategy_research_loop_v0_1.json"
SYMBOL = "SYNTHETIC_FIXTURE"
# Hosted synthetic references. See docs/SYNTHETIC_COST_CONTRACT_V0_1.md.
EXECUTION_SHA256 = "a8b84982d49ef68afa5cc0e232cf73fb2e34c6c47202a4ec1ebb33440186f9be"
FUNDING_SHA256 = "d491b11e59baa043410b418c9e69f3a355990298708759a2747836055ff9e183"
# Baseline CLI inputs from the unmodified V0.1 generator. Review changes as
# a new fixture version rather than accepting a digest computed from itself.
TAPE_SHA256 = {
    "flat": "8c50ae1198f18fbdf61268d6856fa3425782e04a9de4d81d50d89c616aab85e8",
    "triangle": "19535c50d4ffd05465e517ddb66c70b65b5fc0e569fef8550cc0678f061d7911",
    "collision": "0e1161b49501f691a7291d1874e99cdb8102fa29f74308ebea690c02f9826280",
}


def _fixture(case):
    # A flat tape, repeated triangles, or the same triangles with both
    # barriers inside every candle (conservative stop-first stress case).
    previous = 120.0
    bars = []
    wick = 7.0 if case == "collision" else 0.1
    for i in range(160 * 32):
        close = 120.0 if case == "flat" else 100.0 + abs(i % 160 - 80) / 4
        bars.append(Candle(time_ms=i * 900_000, open=previous, high=max(previous, close) + wick,
                           low=min(previous, close) - wick, close=close, volume=100.0))
        previous = close
    return bars


def _fixture_plans(bars, parameters):
    fast, slow = parameters["fast_window"], parameters["slow_window"]
    count = parameters["confirmation_bars"]
    if fast not in (10, 20) or slow not in (50, 100) or count not in (1, 2):
        raise ValueError("Outside the fixture grid")
    totals = [0.0]
    streak = 0
    for i, bar in enumerate(bars, 1):
        totals.append(totals[-1] + bar.close)
        if i < slow:
            continue
        above = (totals[i] - totals[i - fast]) * slow > (totals[i] - totals[i - slow]) * fast
        streak = streak + 1 if above else 0
        if streak == count:
            yield LongTradePlan(f"fixture-{i}", SYMBOL, bar.time_ms, bar.close * 0.98, bar.close * 1.04)


def _checked_fixture(case):
    bars = _fixture(case)
    if len(bars) != 5120 or any(b.time_ms != i * 900_000 for i, b in enumerate(bars)):
        raise ValueError(f"Unexpected 15-minute grid for {case}")
    tape = [(b.time_ms, b.open, b.high, b.low, b.close, b.volume) for b in bars]
    fingerprint = hashlib.sha256(json.dumps(tape, allow_nan=False).encode()).hexdigest()
    if fingerprint != TAPE_SHA256[case]:
        raise ValueError(f"Unexpected synthetic tape digest for {case}")
    return bars, fingerprint


def _funding_fixture():
    # Constructed four-hour cycle. No exchange calendar or rates are implied.
    return tuple(FundingPoint(SYMBOL, i * 14_400_000, (0.0003, -0.0002, 0.0)[(i - 1) % 3])
                 for i in range(1, 320))


def _digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def _checked_execution(costs: BacktestConfig) -> dict[str, object]:
    record = {"schema": "synthetic-execution-v0.1", "backtest": asdict(costs)}
    checksum = _digest(record)
    if checksum != EXECUTION_SHA256:
        raise ValueError("Unexpected synthetic execution settings")
    return {**record, "sha256": checksum}


def _funding_manifest(points, costs):
    expected = [(SYMBOL, bar * 900_000, (3, -2, 0)[i % 3] / 10_000)
                for i, bar in enumerate(range(16, 5120, 16))]
    events = [(p.symbol, p.time_ms, p.rate) for p in points]
    checksum = _digest(events)
    if events != expected or checksum != FUNDING_SHA256:
        raise ValueError("Unexpected synthetic funding inventory")
    return {"scenario": "synthetic-funding-v0.1", "events": len(events),
            "funding_sha256": checksum, "taker_fee_bps": costs.taker_fee_bps,
            "slippage_bps": costs.slippage_bps, "initial_equity_usd": costs.initial_equity_usd}


def batch(*, funding_stress=False):
    config = read_frozen_policy(CONFIG)
    if config["execution"]["repository_validation_and_synthetic_fixtures_authorized"] is not True:
        raise ValueError("Synthetic fixture scope missing")
    registry = build_frozen_registry(config)
    policy = policy_from_config(config)
    grid = [c for c in registry.candidates if c.family == "trend_following" and c.horizon == "INTRADAY"]
    if len(grid) != 8:
        raise ValueError("Unexpected fixture grid size")
    # Validate the whole batch before generating any signals or ledger rows.
    costs = BacktestConfig()
    execution = _checked_execution(costs)
    fixtures = {case: _checked_fixture(case) for case in ("flat", "triangle", "collision")}
    # Validate and reuse one snapshot even if the calendar is produced lazily.
    points = tuple(_funding_fixture()) if funding_stress else ()
    manifest = _funding_manifest(points, costs) if funding_stress else None
    rows = []
    for case, (bars, tape_sha) in fixtures.items():
        fingerprint = _digest({**manifest, "tape_sha256": tape_sha}) if manifest else tape_sha
        for candidate in grid:
            result = run_long_backtest(
                candles_by_symbol={SYMBOL: bars},
                plans=list(_fixture_plans(bars, dict(candidate.parameters))),
                config=costs, funding_points=points,
            )
            payload = paper_ledger_from_backtest_result(
                result, provider="synthetic_fixture", candidate_id=candidate.candidate_id,
                registry_sha256=registry.registry_sha256, edge_input_fingerprint=fingerprint,
            )
            audit = audit_paper_performance(paper_ledger_from_dict(payload), policy)
            row = {
                "case": case, "candidate_id": candidate.candidate_id,
                "input_sha256": fingerprint, "ledger_sha256": audit["ledger_sha256"],
                "trade_count": len(result.trades), "rejected_count": len(result.rejected_plans),
                "state": audit["state"], "reasons": audit["reasons"],
            }
            if manifest:
                row["tape_sha256"] = tape_sha
                for key in ("total_funding_usd", "total_fees_usd", "total_slippage_cost_usd",
                            "actual_maximum_drawdown_fraction"):
                    row[key] = audit["metrics"][key]
            rows.append(row)
    report = {"source": "SYNTHETIC_FIXTURE", "registry_sha256": registry.registry_sha256,
              "research_config_sha256": RESEARCH_CONFIG_SHA256, "execution": execution,
              "eligible_for_promotion": False, "rows": rows}
    if manifest:
        report["funding_stress"] = manifest
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--funding-stress", action="store_true",
                        help="Use the fixed synthetic funding calendar and report audited costs")
    args = parser.parse_args()
    print(json.dumps(batch(funding_stress=args.funding_stress), sort_keys=True, allow_nan=False))
