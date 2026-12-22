from __future__ import annotations

import json
import unittest
from datetime import datetime
from pathlib import Path

from crypto_autopilot.strategy_research_loop import build_candidate_registry

ROOT = Path(__file__).resolve().parents[1]


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class TrendFamilyHistoricalEvaluationProposalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.proposal = _load("config/trend_family_historical_evaluation_proposal_v0_1.json")

    def test_approval_covers_one_public_data_run_only(self) -> None:
        receipt = _load(self.proposal["authority_receipt"])
        self.assertEqual(self.proposal["status"], receipt["status"])
        self.assertEqual(receipt["maximum_results"], 1)
        granted = {name for name, value in self.proposal["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"}
        )
        workflow = (ROOT / receipt["workflow"]).read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        for forbidden in ("schedule:", "push:", "secrets.", "contents: write"):
            self.assertNotIn(forbidden, workflow)

    def test_candidates_match_the_existing_registry(self) -> None:
        family = self.proposal["family"]
        registry = build_candidate_registry(_load(family["registry_config"]))
        selected = [c for c in registry.candidates if c.family == family["registry_family"]]
        self.assertEqual(registry.registry_sha256, family["registry_sha256"])
        self.assertEqual(len(selected), family["candidate_count"])
        self.assertEqual(
            {c.horizon for c in selected}, set(self.proposal["rules"]["horizon_intervals"])
        )
        library = _load("config/strategy_library_v0_1.json")
        self.assertIn(family["library_family"], {f["family"] for f in library["families"]})

    def test_partitions_are_disjoint_and_stay_before_the_holdout(self) -> None:
        parts = self.proposal["partitions"]
        folds = [_utc(value) for value in parts["update_fold_boundaries_utc"]]
        self.assertEqual(folds, sorted(set(folds)))
        self.assertEqual(folds[0], _utc(parts["update_start_utc"]))
        self.assertEqual(folds[-1], _utc(parts["update_end_exclusive_utc"]))
        self.assertLessEqual(
            _utc(parts["update_end_exclusive_utc"]), _utc(parts["validation_start_utc"])
        )
        self.assertEqual(
            _utc(parts["validation_end_exclusive_utc"]),
            _utc(self.proposal["data"]["end_exclusive_utc"]),
        )
        history = _load("config/binance_usdm_detailed_history_v0_1_2.json")
        self.assertEqual(
            parts["replacement_holdout_start_utc"],
            history["scope"]["replacement_holdout_start_utc"],
        )
        self.assertLess(
            _utc(parts["validation_end_exclusive_utc"]),
            _utc(parts["replacement_holdout_start_utc"]),
        )

    def test_request_limit_covers_every_archive_and_checksum(self) -> None:
        data = self.proposal["data"]
        start, end = _utc(data["start_utc"]), _utc(data["end_exclusive_utc"])
        months = (end.year - start.year) * 12 + end.month - start.month
        # Klines and funding, each with an archive and a checksum file.
        self.assertEqual(data["maximum_requests"], len(data["symbols"]) * months * 2 * 2)


if __name__ == "__main__":
    unittest.main()
