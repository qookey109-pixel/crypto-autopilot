from __future__ import annotations

import json
import math
import random
import unittest
from dataclasses import replace
from pathlib import Path

from crypto_autopilot import strategy_edge_validation as v0_1
from crypto_autopilot.research import strategy_edge_validation_v0_2 as v0_2

ROOT = Path(__file__).parents[1]
DAYS = 728


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _evidence(skill: float, losers: float) -> v0_1.StrategyEdgeInput:
    """One strategy with a yearly Sharpe near `skill` and seven trials near `losers`."""

    rng = random.Random(5)
    ids = tuple(f"trial-{i}" for i in range(8))
    daily = [skill, *(losers * i / 7 for i in range(1, 8))]
    matrix = tuple(
        tuple(rng.gauss(value / math.sqrt(365), 1.0) / 100 for value in daily)
        for _ in range(DAYS)
    )
    market = tuple(rng.gauss(0.0, 0.01) for _ in range(365))
    positions = tuple(1.0 if value > 0 else 0.0 for value in market)
    later = tuple(rng.gauss(skill / math.sqrt(365), 1.0) / 100 for _ in range(365))
    return v0_1.StrategyEdgeInput(
        provider="synthetic_fixture",
        selected_candidate_id=ids[0],
        candidate_ids=ids,
        update_returns_matrix=matrix,
        update_benchmark_returns=(0.0,) * DAYS,
        validation_returns=later,
        validation_benchmark_returns=(0.0,) * 365,
        validation_market_returns=market,
        validation_positions=positions,
        periods_per_year=365,
        trial_registry=v0_1.TrialRegistryEvidence(True, ids, "a" * 64),
        partition_integrity_passed=True,
        evaluation_integrity_sha256="a" * 64,
    )


class LuckHurdleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.payload = _load("config/strategy_edge_validation_v0_2.json")
        cls.policy = replace(
            v0_2.policy_from_dict(cls.payload), bootstrap_samples=99, permutation_samples=99
        )

    def _both(self, skill: float, losers: float) -> tuple[dict, dict]:
        old = v0_1.validate_strategy_edge(_evidence(skill, losers), self.policy)
        return old, v0_2.replace_luck_hurdle(old, observations=DAYS, policy=self.policy)

    def test_only_one_method_differs_from_v0_1(self) -> None:
        first = _load("config/strategy_edge_validation_v0_1.json")
        for name in ("policy", "required_evidence", "methods", "decision", "authority"):
            self.assertEqual(self.payload[name], first[name])
        self.assertEqual(v0_2.policy_from_dict(self.payload), v0_1.EdgeValidationPolicy())

    def test_an_unknown_policy_is_refused(self) -> None:
        for change in ({"schema_version": "other"}, {"changed_method": {"trial_spread": "NONE"}}):
            with self.assertRaises(v0_1.EdgeValidationError):
                v0_2.policy_from_dict({**self.payload, **change})

    def test_losing_trials_do_not_raise_the_hurdle(self) -> None:
        old, new = self._both(skill=6.0, losers=-12.0)
        self.assertEqual(old["reasons"], [v0_2.FAILED])
        self.assertEqual((new["verdict"], new["reasons"]), ("PASS", ["all_frozen_edge_gates_pass"]))
        kept, before = new["methods"]["deflated_sharpe"], old["methods"]["deflated_sharpe"]
        self.assertEqual(kept["v0_1_probability"], before["probability"])
        self.assertLess(
            kept["expected_maximum_periodic_sharpe"], before["expected_maximum_periodic_sharpe"]
        )

    def test_a_strategy_without_skill_is_still_rejected(self) -> None:
        old, new = self._both(skill=0.0, losers=-12.0)
        self.assertIn(v0_2.FAILED, new["reasons"])
        self.assertEqual(set(new["reasons"]), set(old["reasons"]))

    def test_other_failures_stay(self) -> None:
        old, _ = self._both(skill=6.0, losers=-12.0)
        failed = {**old, "reasons": [*old["reasons"], "pbo_above_maximum"]}
        new = v0_2.replace_luck_hurdle(failed, observations=DAYS, policy=self.policy)
        self.assertEqual((new["verdict"], new["reasons"]), ("REJECT", ["pbo_above_maximum"]))
        early = {**old, "methods": {}, "reasons": ["trial_count_below_minimum"]}
        new = v0_2.replace_luck_hurdle(early, observations=DAYS, policy=self.policy)
        self.assertEqual((new["verdict"], new["reasons"]), ("REJECT", early["reasons"]))

    def test_more_trials_raise_the_hurdle(self) -> None:
        yearly = [v0_2.luck_hurdle(n, DAYS) * math.sqrt(365) for n in (10, 104, 1000)]
        self.assertEqual(yearly, sorted(yearly))
        self.assertAlmostEqual(yearly[1], 1.8, places=1)

    def test_plans_with_a_result_keep_v0_1(self) -> None:
        def policy(name: str) -> str:
            return _load(f"config/{name}.json")["edge_policy"]

        for name in ("generated_pionex_batch_1_evaluation_v0_1",
                     "channel_2140_methods_evaluation_plan_v0_1"):
            self.assertEqual(policy(name), "config/strategy_edge_validation_v0_2.json")
        first = _load("config/pionex_all_coin_evaluation_plan_v0_1.json")["decision"]
        self.assertEqual(first["edge_policy"], "config/strategy_edge_validation_v0_1.json")
        self.assertNotIn("edge_policy", _load("config/trendline_reversal_evaluation_plan_v0_1.json"))


if __name__ == "__main__":
    unittest.main()
