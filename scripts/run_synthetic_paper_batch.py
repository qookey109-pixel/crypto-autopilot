"""Bounded synthetic regression batch. No external input, ranking or promotion."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from crypto_autopilot.backtest import BacktestConfig, LongTradePlan, run_long_backtest
from crypto_autopilot.models import Candle
from crypto_autopilot.strategy_research_loop import (
    audit_paper_performance,
    build_candidate_registry,
    paper_ledger_from_backtest_result,
    paper_ledger_from_dict,
    policy_from_config,
)

CONFIG = Path(__file__).resolve().parents[1] / "config/strategy_research_loop_v0_1.json"
SYMBOL = "SYNTHETIC_FIXTURE"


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


def batch():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    if config["execution"]["repository_validation_and_synthetic_fixtures_authorized"] is not True:
        raise ValueError("Synthetic fixture scope missing")
    registry = build_candidate_registry(config)
    policy = policy_from_config(config)
    grid = [c for c in registry.candidates if c.family == "trend_following" and c.horizon == "INTRADAY"]
    if len(grid) != 8:
        raise ValueError("Unexpected fixture grid size")
    rows = []
    for case in ("flat", "triangle", "collision"):
        bars = _fixture(case)
        tape = [(b.time_ms, b.open, b.high, b.low, b.close, b.volume) for b in bars]
        fingerprint = hashlib.sha256(json.dumps(tape, allow_nan=False).encode()).hexdigest()
        for candidate in grid:
            result = run_long_backtest(
                candles_by_symbol={SYMBOL: bars},
                plans=list(_fixture_plans(bars, dict(candidate.parameters))),
                config=BacktestConfig(),
            )
            payload = paper_ledger_from_backtest_result(
                result, provider="synthetic_fixture", candidate_id=candidate.candidate_id,
                registry_sha256=registry.registry_sha256, edge_input_fingerprint=fingerprint,
            )
            audit = audit_paper_performance(paper_ledger_from_dict(payload), policy)
            rows.append({
                "case": case, "candidate_id": candidate.candidate_id,
                "input_sha256": fingerprint, "ledger_sha256": audit["ledger_sha256"],
                "trade_count": len(result.trades), "rejected_count": len(result.rejected_plans),
                "state": audit["state"], "reasons": audit["reasons"],
            })
    return {"source": "SYNTHETIC_FIXTURE", "registry_sha256": registry.registry_sha256,
            "eligible_for_promotion": False, "rows": rows}


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(batch(), sort_keys=True, allow_nan=False))
