from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


class FrozenResearchPlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.states = _load("config/market_state_strategy_selection_plan_v0_1.json")
        self.pullback = _load("config/fibonacci_pullback_research_plan_v0_1.json")
        self.shared = _load(self.states["shared_plan"])

    def test_a_frozen_plan_grants_nothing(self) -> None:
        self.assertEqual(self.pullback["status"], "RULES_FROZEN_NOT_IMPLEMENTED")
        self.assertFalse(any(self.pullback["authority"].values()))
        self.assertEqual(set(self.pullback["authority"]), set(self.shared["authority"]))

    def test_the_market_state_plan_grants_one_run(self) -> None:
        receipt = _load(self.states["authority_receipt"])
        self.assertEqual(receipt["maximum_results"], 1)
        self.assertEqual(receipt["status"], self.states["status"])
        self.assertEqual(self.states["authority"], self.shared["authority"])

    def test_every_choice_is_tested_on_later_data(self) -> None:
        steps = self.states["walk_forward"]
        for step in steps:
            self.assertEqual(step["learn"][1], step["test"][0])
        for earlier, later in zip(steps, steps[1:]):
            self.assertEqual(earlier["test"][1], later["test"][0])
        parts = self.shared["partitions"]
        self.assertEqual(steps[-1]["test"][1], parts["validation_end_exclusive_utc"][:10])
        self.assertLess(steps[-1]["test"][1], parts["replacement_holdout_start_utc"][:10])

    def test_state_threshold_and_candidates_match_their_sources(self) -> None:
        state = self.states["market_state"]
        router = _load(state["threshold_source"])["policy"]
        self.assertEqual(state["ema20_slope_atr_floor"], router["trend_slope_atr_floor"])
        families = _load(self.states["candidate_plan"])["trial_registry"][
            "candidate_count_by_family"
        ]
        self.assertEqual(self.states["selection_rule"]["candidate_count"], sum(families.values()))

    def test_fibonacci_levels_have_a_control_group(self) -> None:
        grid, count = self.pullback["parameters"], self.pullback["candidate_count"]
        shapes = len(grid["horizons"]) * len(grid["swing_bars"])
        self.assertEqual(count["fibonacci"], shapes * len(grid["fibonacci_retracements"]))
        self.assertEqual(count["control"], shapes * len(grid["control_retracements"]))
        self.assertEqual(
            count["trials_including_earlier_families"],
            self.states["selection_rule"]["candidate_count"] + count["fibonacci"] + count["control"],
        )
        self.assertFalse(set(grid["fibonacci_retracements"]) & set(grid["control_retracements"]))


if __name__ == "__main__":
    unittest.main()
