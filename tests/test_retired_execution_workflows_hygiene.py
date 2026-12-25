from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

RETIRED = (
    "historical-backfill-pilot.yml",
    "diagnose-v0-2-self-hosted-mac-binance-transport.yml",
    "binance-2025-r2-pilot.yml",
    "binance-vision-live-proof.yml",
    "binance-vision-r2-proof.yml",
    "binance-funding-r2-v0-2-preflight.yml",
    "binance-funding-r2-v0-2-materialize.yml",
    "m1b-m1a-dataset-upload.yml",
    "m1b-r2-roundtrip.yml",
    "binance-2025-coverage-scan.yml",
    "binance-funding-source-proof.yml",
    "binance-funding-coverage.yml",
    "binance-max-coverage-discovery.yml",
    "m1a-acquisition.yml",
    "pionex-binance-equivalence-proof.yml",
    "pionex-binance-equivalence-v0-1-forensics.yml",
    "historical-universe-long-horizon-review.yml",
)


class RetiredExecutionWorkflowHygieneTests(unittest.TestCase):
    def test_retired_historical_execution_workflows_stay_removed(self) -> None:
        index = json.loads(
            (ROOT / "config/project_convergence_v0_1.json").read_text(encoding="utf-8")
        )
        removed = index["removed_workflows"]["files"]
        self.assertEqual(removed, sorted(set(removed)))
        self.assertLessEqual(set(RETIRED), set(removed))
        for name in removed:
            with self.subTest(workflow=name):
                self.assertFalse((WORKFLOWS / name).exists())

    def test_v0_10_schedule_is_retired_and_v0_12_is_active_and_unique(self) -> None:
        retired = (
            WORKFLOWS / "provider-equivalence-v0-10-render-metadata-capture.yml"
        ).read_text(encoding="utf-8")
        current = (
            WORKFLOWS / "provider-equivalence-v0-12-successor-metadata-capture.yml"
        ).read_text(encoding="utf-8")
        old = (WORKFLOWS / "provider-equivalence-v0-2-metadata-capture.yml").read_text(
            encoding="utf-8"
        )
        self.assertFalse(any(line == "  schedule:" for line in retired.splitlines()))
        self.assertTrue(any(line == "  schedule:" for line in current.splitlines()))
        self.assertFalse(any(line == "  schedule:" for line in old.splitlines()))
        for cron in (
            '    - cron: "17,47 2-23 4 9 *"',
            '    - cron: "17,47 * 5,6,7,8,9,10,11 9 *"',
            '    - cron: "17,47 0-3 12 9 *"',
        ):
            self.assertIn(cron, current)


if __name__ == "__main__":
    unittest.main()
