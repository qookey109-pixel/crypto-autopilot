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

    def commit(self, name, previous=None, *, required=True):
        return coordinate_live_paper_run_step(
            run_name=name, tick_time_ms=10_000 if previous is None else 20_000,
            previous_step=previous, candidate_specs=(), store=self.store, feed=Mock(spec_set=[]),
            initial_state=initialize_cloud_paper_state() if previous is None else None,
            policy=LivePaperRunCoordinatorPolicy(run_slot_claim_required=required),
            claim_policy=LivePaperRunClaimPolicy() if required else None,
        )

    def recover(self, run_id, *, repair=False):
        result = subprocess.run(
            [sys.executable, "scripts/reconcile_live_paper_run_v0_1.py",
             "--run-id", run_id, "--store-backend", "local",
             "--local-root", str(self.root),
             *(["--repair-missing-result-seals"] if repair else [])],
            cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src")},
            text=True, capture_output=True, timeout=45,
        )
        return result.returncode, json.loads(result.stdout)

    def test_inconsistent_claim_blocks_audit_and_all_repairs(self) -> None:
        first = self.commit("claim-check")
        second = self.commit("claim-check", first["run_step"])
        claim = self.root / "live-run-claim" / (second["claim_slot_id"] + ".json")
        original = json.loads(claim.read_bytes())
        # A bad second slot must also prevent a repair of the first slot.
        seal = self.root / "live-run-result" / (first["request_id"] + ".json")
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
                    code, report = self.recover(first["run_id"], repair=repair)
                    print(f"PAPER_CLAIM_SYNTHETIC_ONLY {field=} {repair=} state={report['state']} "
                          f"writes={report['result_seal_writes_performed']}")
                    self.assertEqual((code, report["state"]), (3, "REVIEW_REQUIRED"))
                    self.assertEqual(report["run_id"], first["run_id"])
                    self.assertEqual(report["blocked_request_id"], second["request_id"])
                    self.assertEqual(
                        report["reason"],
                        "required_slot_claim_missing" if field == "missing"
                        else "slot_claim_evidence_mismatch",
                    )
                    self.assertEqual(report["provider_requests_performed"], 0)
                    self.assertEqual(report["result_seal_writes_performed"], 0)
                    self.assertEqual(report["storage_receipts"], [])
                    self.assertEqual(snapshot(self.root), before)

    def test_valid_claims_allow_only_the_missing_seal_and_ignore_other_runs(self) -> None:
        first = self.commit("claim-check")
        self.commit("claim-check", first["run_step"])
        unrelated = self.commit("other-run")
        (self.root / "live-run-claim" / (unrelated["claim_slot_id"] + ".json")).unlink()
        before = snapshot(self.root)
        seal = self.root / "live-run-result" / (first["request_id"] + ".json")
        seal.unlink()
        code, report = self.recover(first["run_id"], repair=True)
        self.assertEqual((code, report["state"]), (0, "MISSING_RESULT_SEALS_REPAIRED"))
        self.assertEqual(report["result_seal_writes_performed"], 1)
        self.assertEqual(snapshot(self.root), before)
        code, audit = self.recover(first["run_id"])
        self.assertEqual((code, audit["state"]), (0, "RUN_CONSISTENT"))
        self.assertEqual(snapshot(self.root), before)

    def test_legacy_steps_without_claims_remain_readable(self) -> None:
        first = self.commit("legacy-run", required=False)
        step = self.root / "live-run-step" / (first["step_id"] + ".json")
        for flag_present in (True, False):
            with self.subTest(flag_present=flag_present):
                if not flag_present:
                    payload = json.loads(step.read_bytes())
                    del payload["authority"]["paper_run_slot_claim_authorized"]
                    step.write_text(json.dumps(payload))
                before = snapshot(self.root)
                code, report = self.recover(first["run_id"])
                self.assertEqual((code, report["state"]), (0, "RUN_CONSISTENT"))
                self.assertEqual(snapshot(self.root), before)

    def test_shared_terminal_state_still_requires_orphan_review(self) -> None:
        first = self.commit("claim-check")
        second = self.commit("claim-check", first["run_step"])
        legacy = self.commit("legacy-run", required=False)
        self.assertEqual(first["run_step"]["next_state_id"], legacy["run_step"]["next_state_id"])
        before = snapshot(self.root)
        code, report = self.recover(legacy["run_id"])
        self.assertEqual((code, report["state"]), (3, "REVIEW_REQUIRED"))
        self.assertIn(
            "ambiguous_orphan_tick_after_terminal_state:" + second["run_step"]["tick_id"],
            report["issues"],
        )
        self.assertEqual(snapshot(self.root), before)

    def test_numeric_claim_flag_cannot_opt_out_of_verification(self) -> None:
        first = self.commit("claim-check")
        step = self.root / "live-run-step" / (first["step_id"] + ".json")
        payload = json.loads(step.read_bytes())
        payload["authority"]["paper_run_slot_claim_authorized"] = 0
        step.write_text(json.dumps(payload))
        before = snapshot(self.root)
        code, report = self.recover(first["run_id"])
        self.assertEqual((code, report["state"]), (3, "REVIEW_REQUIRED"))
        self.assertEqual(report["reason"], "invalid_slot_claim_flag")
        self.assertEqual(report["blocked_request_id"], first["request_id"])
        self.assertEqual(snapshot(self.root), before)
