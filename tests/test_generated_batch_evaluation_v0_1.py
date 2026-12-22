from __future__ import annotations

import copy
import importlib.util
import json
import math
import random
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from crypto_autopilot.models import Candle
from crypto_autopilot.research import generated_batch_evaluation_v0_1 as batch
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

ROOT = Path(__file__).resolve().parents[1]
START = shared.utc_ms("2024-01-01T00:00:00Z")


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _script():
    path = ROOT / "scripts/run_trend_family_evaluation_v0_1.py"
    spec = importlib.util.spec_from_file_location("run_trend_family_evaluation_v0_1", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _noise(days: int, seed: int, symbol: str) -> shared.SymbolSeries:
    rng, candles, before = random.Random(seed), [], 100.0
    for i in range(days * 96):
        close = 100 * math.exp(0.08 * math.sin(i / 150) + rng.gauss(0, 0.002))
        high, low = max(before, close) + 0.1, min(before, close) - 0.1
        volume = rng.lognormvariate(0, 0.5)
        candles.append(Candle(START + i * shared.STEP_MS, before, high, low, close, volume))
        before = close
    return shared.SymbolSeries(symbol, tuple(candles), ())


class GeneratedBatchEvaluationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.script = _script()
        self.path = self.script.PLANS["generated-batch-1-v0-1"][0]
        self.plan = self.script.load_plan(self.path)
        self.registry = _load("config/strategy_research_loop_v0_1.json")

    def test_the_plan_grants_one_run_and_nothing_else(self) -> None:
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"}
        )
        first = _load(self.plan["shared_plan"])
        for name in ("data", "partitions", "costs_bps_per_side", "selection", "decision"):
            self.assertEqual(self.plan[name], first[name])

    def test_the_plan_binds_the_recorded_batch(self) -> None:
        groups = batch.load_batch(self.plan)
        self.assertEqual([len(g) for g in groups.values()], [4] * 6)
        changed = copy.deepcopy(self.plan)
        changed["generated_batch"]["batch_sha256"] = "0" * 64
        with self.assertRaises(shared.TrendEvaluationError):
            batch.load_batch(changed)

    def test_every_trial_has_a_plan_builder(self) -> None:
        trials = (
            *batch.price.load_trials(self.plan, self.registry),
            *batch.pullback.pullback_candidates(self.plan["earlier_pullback_plan"]),
            *(c for g in batch.load_batch(self.plan).values() for c in g),
        )
        self.assertEqual(
            len({c.candidate_id for c in trials}),
            self.plan["candidate_count"]["trials_including_earlier_families"],
        )
        series = _noise(60, 1, "BTCUSDT")
        families: dict[str, set[str]] = {}
        for candidate in trials:
            if candidate.horizon != "SWING":
                plans = batch.build_plans(series, candidate, self.plan["rules"])
                families.setdefault(candidate.family, set()).update(p.plan_id for p in plans)
                self.assertTrue(all(p.plan_id.startswith(candidate.candidate_id) for p in plans))
        self.assertEqual(len(families), 8)
        self.assertTrue(all(families.values()), families.keys())

    def _evaluate(self, winners: dict[str, float]):
        """Run two ideas on short noise. Each named idea wins with the given worst year."""

        stamps = [
            datetime.fromtimestamp((START + n * shared.DAY_MS) / 1000, timezone.utc)
            .isoformat()
            .replace("+00:00", "Z")
            for n in (0, 20, 40, 60, 95)
        ]
        self.plan["partitions"] = {
            "update_fold_boundaries_utc": stamps[:4],
            "update_end_exclusive_utc": stamps[3],
            "validation_start_utc": stamps[3],
            "validation_end_exclusive_utc": stamps[4],
        }
        groups = {k: g[:2] for k, g in batch.load_batch(self.plan).items() if "MULTIDAY" in k}
        groups = dict(list(groups.items())[:2])
        names = list(groups)
        self.plan["candidate_count"]["trials_including_earlier_families"] = 8
        earlier = batch.price.load_trials(self.plan, self.registry)[8:10]
        pullbacks = batch.pullback.pullback_candidates(self.plan["earlier_pullback_plan"])[6:8]

        def select(members, rows, policy):
            name = next(n for n in names if groups[n] == members)
            self.assertEqual(set(rows), {c.candidate_id for c in members})
            if name not in winners:
                return {"selected_candidate_id": None}
            rows[members[0].candidate_id]["worst_fold_return_pct"] = winners[name]
            return {"selected_candidate_id": members[0].candidate_id}

        with (
            mock.patch.object(batch, "load_batch", return_value=groups),
            mock.patch.object(batch.price, "load_trials", return_value=earlier),
            mock.patch.object(batch.pullback, "pullback_candidates", return_value=pullbacks),
            mock.patch.object(shared, "select_candidate", side_effect=select),
            mock.patch.object(
                shared, "validate_strategy_edge", return_value={"verdict": "REJECT"}
            ) as edge,
        ):
            report = batch.evaluate(
                series=[_noise(95, n, s) for n, s in enumerate(self.plan["data"]["symbols"])],
                proposal=self.plan,
                registry_config=self.registry,
                selection_policy={},
                edge_policy=_load("config/strategy_edge_validation_v0_1.json"),
                strategy_config=_load("config/strategy_v0_1.json"),
            )
        return report, edge, groups

    def _names(self) -> list[str]:
        return [k for k in batch.load_batch(self.plan) if "MULTIDAY" in k][:2]

    def test_no_winner_leaves_validation_closed(self) -> None:
        report, edge, _ = self._evaluate({})
        edge.assert_not_called()
        self.assertFalse(report["validation_opened"])
        self.assertEqual(report["outcome"], "REJECT")

    def test_only_the_best_worst_year_opens_validation(self) -> None:
        one, two = self._names()
        report, edge, groups = self._evaluate({one: 1.0, two: 2.0})
        self.assertEqual(len(report["idea_winner_ids"]), 2)
        self.assertEqual(report["selected_candidate_id"], groups[two][0].candidate_id)
        # One check per symbol, and each counts every earlier trial.
        self.assertEqual(edge.call_count, len(self.plan["data"]["symbols"]))
        self.assertEqual(len(edge.call_args.args[0].candidate_ids), 8)
        self.assertEqual(report["outcome"], "REJECT")
        self.assertFalse(any(report["authority"].values()))


if __name__ == "__main__":
    unittest.main()
