"""Exercise the fixed synthetic batch and independent ledger audit CLIs together."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from crypto_autopilot.backtest import BacktestConfig, run_long_backtest
from crypto_autopilot.strategy_research_loop import (
    build_candidate_registry,
    paper_ledger_from_backtest_result,
)
from scripts.run_synthetic_paper_batch import CONFIG, SYMBOL, _fixture, _fixture_plans

ROOT = Path(__file__).resolve().parents[1]


def cli(script, *args, code=0):
    run = subprocess.run([sys.executable, "scripts/" + script, *args], cwd=ROOT,
                         text=True, capture_output=True, timeout=60)
    if run.returncode != code:
        raise AssertionError((script, run.returncode, run.stderr[:500]))
    return json.loads(run.stdout)


class SyntheticLedgerReplayTests(unittest.TestCase):
    def test_batch_rebuild_and_fresh_process_audit(self):
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        self.assertIs(config["execution"]["repository_validation_and_synthetic_fixtures_authorized"], True)
        self.assertIs(config["candidate_search"]["execution_authorized"], False)
        self.assertIs(config["composition"]["automatic_promotion"], False)
        registry = build_candidate_registry(config)
        grid = [item for item in registry.candidates
                if item.family == "trend_following" and item.horizon == "INTRADAY"]
        self.assertEqual(len(grid), 8)
        batch = cli("run_synthetic_paper_batch.py")
        self.assertEqual(batch["source"], "SYNTHETIC_FIXTURE")
        self.assertIs(batch["eligible_for_promotion"], False)
        self.assertEqual(batch["registry_sha256"], registry.registry_sha256)
        rows = {(row["case"], row["candidate_id"]): row for row in batch["rows"]}
        self.assertEqual(len(rows), len(batch["rows"]))
        self.assertEqual(len(rows), 24)
        states = Counter()
        with TemporaryDirectory() as folder:
            for case in ("flat", "triangle", "collision"):
                bars = _fixture(case)
                tape = [(b.time_ms, b.open, b.high, b.low, b.close, b.volume) for b in bars]
                fingerprint = hashlib.sha256(json.dumps(tape, allow_nan=False).encode()).hexdigest()
                for candidate in grid:
                    row = rows.pop((case, candidate.candidate_id))
                    self.assertEqual(row["input_sha256"], fingerprint)
                    result = run_long_backtest(
                        candles_by_symbol={SYMBOL: bars},
                        plans=list(_fixture_plans(bars, dict(candidate.parameters))),
                        config=BacktestConfig(),
                    )
                    payload = paper_ledger_from_backtest_result(
                        result, provider="synthetic_fixture", candidate_id=candidate.candidate_id,
                        registry_sha256=registry.registry_sha256, edge_input_fingerprint=fingerprint,
                    )
                    self.assertEqual(payload["ledger_sha256"], row["ledger_sha256"])
                    path = Path(folder) / (payload["ledger_sha256"] + ".json")
                    raw = json.dumps(payload, allow_nan=False, sort_keys=True).encode()
                    with path.open("xb") as stream:
                        stream.write(raw)
                    code = 0 if row["state"] == "ACCEPTABLE_FOR_CONTINUED_PAPER_RESEARCH" else 2
                    audit = cli("run_strategy_research_loop.py", "audit", "--ledger", path, code=code)
                    self.assertEqual(path.read_bytes(), raw)
                    for key in ("state", "reasons", "candidate_id", "ledger_sha256"):
                        self.assertEqual(audit[key], row[key])
                    self.assertEqual(audit["edge_input_fingerprint"], fingerprint)
                    self.assertEqual(audit["registry_sha256"], registry.registry_sha256)
                    metrics = audit["metrics"]
                    self.assertEqual(metrics["trade_count"], len(result.trades))
                    self.assertEqual(row["trade_count"], len(result.trades))
                    self.assertEqual(row["rejected_count"], len(result.rejected_plans))
                    self.assertAlmostEqual(metrics["final_equity_usd"], result.final_equity_usd, places=6)
                    self.assertAlmostEqual(metrics["actual_maximum_drawdown_fraction"] * 100,
                                           result.metrics.max_drawdown_pct, places=6)
                    for key in ("total_fees_usd", "total_funding_usd", "total_slippage_cost_usd"):
                        self.assertAlmostEqual(metrics[key], getattr(result.metrics, key), places=6)
                    for key in ("provider_requests_performed", "holdout_accessed", "trade_plan_authorized",
                                "real_money_order_authorized", "live_trading_authorized"):
                        self.assertIs(audit["authority"][key], False)
                    self.assertEqual(audit["authority"]["model_promotion_authority"], 0)
                    states[audit["state"]] += 1

            # Mutate an isolated copy, leaving the 24 original ledgers untouched.
            changed = Path(folder) / "changed.json"
            payload["initial_equity_usd"] += 1
            changed.write_text(json.dumps(payload), encoding="utf-8")
            rejected = cli("run_strategy_research_loop.py", "audit", "--ledger", changed, code=2)
            self.assertEqual(rejected["state"], "REJECT")
            self.assertIn("SHA-256 mismatch", rejected["reasons"][0])
            self.assertEqual(path.read_bytes(), raw)
        self.assertFalse(rows)
        self.assertEqual(states, {"INSUFFICIENT_SAMPLE": 8, "FRAGILE_REVIEW_REQUIRED": 8,
                                  "ACCEPTABLE_FOR_CONTINUED_PAPER_RESEARCH": 8})
        print("SYNTHETIC_LEDGER_REPLAY", json.dumps({
            "fresh_process_audits": sum(states.values()), "states": states,
            "tampered_copy": rejected["state"], "eligible_for_promotion": False,
        }, sort_keys=True))
