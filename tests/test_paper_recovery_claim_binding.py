"""Offline claim integrity at the normal Paper recovery CLI boundary."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state
from crypto_autopilot.paper.run_claim_v0_1 import LivePaperRunClaimPolicy
from crypto_autopilot.paper.run_coordinator_v0_1 import (
    LivePaperRunCoordinatorPolicy,
    coordinate_live_paper_run_step,
)
from crypto_autopilot.paper.run_store_v0_1 import LocalPaperRunStore

ROOT = Path(__file__).resolve().parents[1]


def snapshot(root: Path) -> dict[Path, bytes]:
    return {path.relative_to(root): path.read_bytes() for path in root.rglob("*.json")}


class RecoveryClaimBinding(unittest.TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.store = LocalPaperRunStore(self.root)
        self.first = self.commit("claim-check")
        self.second = self.commit("claim-check", self.first["run_step"])

    def commit(self, name, previous=None, *, required=True):
        return coordinate_live_paper_run_step(
            run_name=name, tick_time_ms=10_000 if previous is None else 20_000,
            previous_step=previous, candidate_specs=(), store=self.store, feed=Mock(spec_set=[]),
            initial_state=initialize_cloud_paper_state() if previous is None else None,
            policy=LivePaperRunCoordinatorPolicy(run_slot_claim_required=required),
            claim_policy=LivePaperRunClaimPolicy() if required else None,
        )

    def recover(self, *, repair=False):
        result = subprocess.run(
            [sys.executable, "scripts/reconcile_live_paper_run_v0_1.py",
             "--run-id", self.first["run_id"], "--store-backend", "local",
             "--local-root", str(self.root),
             *(["--repair-missing-result-seals"] if repair else [])],
            cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src")},
            text=True, capture_output=True, timeout=45,
        )
        return result.returncode, json.loads(result.stdout)

    def test_inconsistent_claim_blocks_audit_and_all_repairs(self) -> None:
        claim = self.root / "live-run-claim" / (self.second["claim_slot_id"] + ".json")
        original = json.loads(claim.read_bytes())
        # A bad second slot must also prevent a repair of the first slot.
        seal = self.root / "live-run-result" / (self.first["request_id"] + ".json")
        sealed = seal.read_bytes()
        for field, replacement in (
            ("missing", None), ("tick_time_ms", 20_001), ("candidate_specs_sha256", "0" * 64),
        ):
            if field == "missing":
                claim.unlink()
            else:
                claim.write_text(json.dumps({**original, field: replacement}))
            for repair in (False, True):
                with self.subTest(field=field, repair=repair):
                    if repair:
                        seal.unlink()
                    else:
                        seal.write_bytes(sealed)
                    before = snapshot(self.root)
                    code, report = self.recover(repair=repair)
                    print(f"PAPER_CLAIM_SYNTHETIC_ONLY {field=} {repair=} state={report['state']} "
                          f"writes={report['result_seal_writes_performed']}")
                    self.assertEqual((code, report["state"]), (3, "REVIEW_REQUIRED"))
                    self.assertEqual(report["run_id"], self.first["run_id"])
                    self.assertEqual(report["provider_requests_performed"], 0)
                    self.assertEqual(report["result_seal_writes_performed"], 0)
                    self.assertEqual(report["storage_receipts"], [])
                    self.assertEqual(snapshot(self.root), before)

    def test_valid_claims_allow_only_the_missing_seal_and_ignore_other_runs(self) -> None:
        unrelated = self.commit("other-run")
        (self.root / "live-run-claim" / (unrelated["claim_slot_id"] + ".json")).unlink()
        before = snapshot(self.root)
        seal = self.root / "live-run-result" / (self.first["request_id"] + ".json")
        seal.unlink()
        code, report = self.recover(repair=True)
        self.assertEqual((code, report["state"]), (0, "MISSING_RESULT_SEALS_REPAIRED"))
        self.assertEqual(report["result_seal_writes_performed"], 1)
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(self.recover()[1]["state"], "RUN_CONSISTENT")

    def test_legacy_steps_without_claims_remain_readable(self) -> None:
        self.first = self.commit("legacy-run", required=False)
        before = snapshot(self.root)
        code, report = self.recover()
        self.assertEqual((code, report["state"]), (0, "RUN_CONSISTENT"))
        self.assertEqual(snapshot(self.root), before)
