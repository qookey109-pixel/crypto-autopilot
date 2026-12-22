from __future__ import annotations

import copy
import importlib.util
import json
import math
import random
import unittest
from pathlib import Path
from unittest import mock

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import generated_batch_evaluation_v0_1 as batch
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

ROOT = Path(__file__).resolve().parents[1]
PLAN = "generated-pionex-batch-1-v0-1"
panel = batch.panel
START = shared.utc_ms("2023-01-01T00:00:00Z")


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _script():
    path = ROOT / "scripts/run_trend_family_evaluation_v0_1.py"
    spec = importlib.util.spec_from_file_location("run_trend_family_evaluation_v0_1", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _coin(symbol: str, days: int) -> shared.SymbolSeries:
    rng, price, candles = random.Random(symbol), 100.0, []
    for i in range(days * 6):
        before = price
        price *= math.exp(0.006 * math.sin(i / 90) + rng.gauss(0, 0.012))
        high, low = max(before, price) * 1.004, min(before, price) * 0.996
        volume = 10_000 * rng.lognormvariate(0, 0.5)
        candles.append(Candle(START + i * panel.STEP_MS, before, high, low, price, volume))
    funding = [FundingPoint(symbol, START + i * 2 * panel.STEP_MS, 0.0001) for i in range(days * 3)]
    (series,) = panel.contiguous_series(symbol, candles, funding)
    return series


class GeneratedPionexBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        script = _script()
        cls.path = script.PLANS[PLAN][0]
        cls.plan = script.load_plan(cls.path)
        cls.registry = _load("config/strategy_research_loop_v0_1.json")
        cls.strategies = batch.all_coin_strategies(cls.plan, cls.registry)
        cls.policies = {
            "registry_config": cls.registry,
            "selection_policy": _load(cls.plan["selection"]["policy"]),
            "edge_policy": _load(cls.plan["decision"]["edge_policy"]),
            "strategy_config": _load(cls.plan["rules"]["risk_config"]),
        }

    def test_the_plan_grants_one_run_on_the_all_coin_terms(self) -> None:
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        self.assertIn(f"- {PLAN}\n", (ROOT / receipt["workflow"]).read_text(encoding="utf-8"))
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"}
        )
        first = _load(self.plan["shared_plan"])
        for name in ("data", "partitions", "eligibility", "costs_bps_per_side", "selection",
                     "breadth_gate", "delisted_check"):
            self.assertEqual(self.plan[name], first[name])
        # The owner approved one corrected check for the plans that had no result yet.
        self.assertEqual(
            self.plan["decision"],
            {**first["decision"], "edge_policy": "config/strategy_edge_validation_v0_2.json"},
        )
        for name, value in first["rules"].items():
            self.assertEqual(self.plan["rules"][name], value)

    def test_the_plan_can_be_built_from_another_commit(self) -> None:
        script, opened = _script(), []

        def read(path: str) -> dict:
            opened.append(path)
            return _load(path)

        with mock.patch.object(script, "_load", side_effect=AssertionError):
            self.assertEqual(script.load_plan(self.path, read), self.plan)
        self.assertEqual(len(set(opened)), 6)

    def test_the_plan_binds_the_recorded_batch(self) -> None:
        self.assertEqual([len(g) for g in batch.load_batch(self.plan).values()], [4] * 6)
        changed = copy.deepcopy(self.plan)
        changed["generated_batch"]["batch_sha256"] = "0" * 64
        with self.assertRaises(shared.TrendEvaluationError):
            batch.load_batch(changed)

    def test_earlier_trials_count_and_cannot_lead(self) -> None:
        trials = self.strategies.trials
        self.assertEqual(len({c.candidate_id for c in trials}), 104)
        self.assertEqual(
            {c.candidate_id[:3] for c in trials if c.family in self.strategies.selectable}, {"sg-"}
        )
        self.assertEqual(sum(c.family in self.strategies.selectable for c in trials), 24)

    def test_every_trial_trades_with_its_own_rules(self) -> None:
        series = _coin("X_USDT_PERP", 900)
        built: dict[tuple[str, str], int] = {}
        for candidate in self.strategies.trials:
            plans = self.strategies.build_plans(series, candidate, self.plan["rules"])
            key = (candidate.family, candidate.horizon)
            built[key] = built.get(key, 0) + len(plans)
            self.assertTrue(all(p.plan_id.startswith(candidate.candidate_id) for p in plans))
            self.assertGreater(self.strategies.holding_minutes(candidate, self.plan["rules"]), 0)
        self.assertEqual(len(built), 6 + 4 + 6)
        generated = {k: n for k, n in built.items() if k[0] in self.strategies.selectable}
        self.assertTrue(all(generated.values()), generated)

    def test_a_run_reports_every_idea_and_keeps_validation_closed(self) -> None:
        report = batch.evaluate_all_coins(
            series=[_coin(self.plan["data"]["symbols"][0], 300)],
            load_delisted=mock.Mock(return_value=[]),
            proposal=self.plan,
            **self.policies,
        )
        self.assertEqual(report["schema"], "qookey-generated-pionex-batch-evaluation-report-v0.1")
        self.assertEqual((report["trial_count"], len(report["groups"])), (104, 16))
        compared = [
            name
            for name, group in report["groups"].items()
            if group["selection"]["status"] == "COMPARISON_ONLY"
        ]
        self.assertEqual(len(compared), 10)
        # One coin can never pass the check that asks for at least 30 of them.
        self.assertFalse(any(g["validation_opened"] for g in report["groups"].values()))
        self.assertFalse(any(report["authority"].values()))

    def test_three_batches_share_one_error_allowance(self) -> None:
        with mock.patch.object(panel, "evaluate", return_value={}) as evaluate:
            batch.evaluate_all_coins(proposal=self.plan, series=[], **self.policies)
        used = evaluate.call_args.kwargs["edge_policy"]["policy"]
        self.assertAlmostEqual(used["alpha"], 0.05 / 3)
        self.assertEqual(self.policies["edge_policy"]["policy"]["alpha"], 0.05)


if __name__ == "__main__":
    unittest.main()
