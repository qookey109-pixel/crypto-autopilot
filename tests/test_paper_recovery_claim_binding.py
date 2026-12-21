"""Offline claim and result integrity at the normal Paper recovery CLI boundary."""

import io
import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state
from crypto_autopilot.paper.run_claim_v0_1 import LivePaperRunClaimPolicy
from crypto_autopilot.paper.run_coordinator_v0_1 import (
    LivePaperRunCoordinatorPolicy,
    coordinate_live_paper_run_step,
)
from crypto_autopilot.paper.run_store_v0_1 import LocalPaperRunStore
from scripts import reconcile_live_paper_run_v0_1 as recovery_cli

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

    def interrupt_after_claim(self, previous: dict | None = None) -> Path:
        slots = self.root / "live-run-claim"
        before = set(slots.glob("*.json"))
        with (
            patch("crypto_autopilot.paper.run_coordinator_v0_1.run_live_paper_tick",
                  side_effect=InterruptedError("stop after claim")),
            self.assertRaisesRegex(InterruptedError, "stop after claim"),
        ):
            self.commit("interrupted", previous)
        (claim,) = set(slots.glob("*.json")) - before
        return claim

    def check_blocked_slot(self, code: int, report: dict, claim: Path, reason: str) -> None:
        print(f"PAPER_PENDING_CLAIM_SYNTHETIC_ONLY expected={reason} state={report['state']} "
              f"writes={report['result_seal_writes_performed']}")
        self.assertEqual((code, report["state"]), (3, "REVIEW_REQUIRED"))
        self.assertEqual(report["reason"], reason)
        self.assertEqual(report["blocked_slot_id"], claim.stem)
        self.assertNotIn("blocked_request_id", report)
        self.assertEqual(report["storage_receipts"], [])
        for key in ("provider_requests_performed", "live_market_data_requests_performed",
                    "result_seal_writes_performed", "account_state_mutations_performed",
                    "step_state_tick_rewrites_performed"):
            self.assertEqual(report[key], 0)

    def test_first_claim_without_owner_cannot_certify_an_empty_run(self) -> None:
        claim = self.interrupt_after_claim()
        payload = json.loads(claim.read_bytes())
        run_id = payload.pop("run_id")
        claim.write_text(json.dumps(payload))
        before = snapshot(self.root)
        code, report = self.recover(run_id)
        self.check_blocked_slot(code, report, claim, "claim_run_mismatch")
        self.assertEqual(snapshot(self.root), before)

    def test_foreign_next_claim_blocks_clean_audit_and_earlier_seal_repair(self) -> None:
        first = self.commit("interrupted")
        claim = self.interrupt_after_claim(first["run_step"])
        other = self.commit("other-owner")
        foreign = claim.parent / (other["claim_slot_id"] + ".json")
        claim.write_bytes(foreign.read_bytes())
        seal = self.root / "live-run-result" / (first["request_id"] + ".json")
        for repair in (False, True):
            with self.subTest(repair=repair):
                if repair:
                    seal.unlink()
                before = snapshot(self.root)
                code, report = self.recover(first["run_id"], repair=repair)
                self.check_blocked_slot(code, report, claim, "claim_run_mismatch")
                self.assertEqual(snapshot(self.root), before)
                self.assertNotIn(other["run_id"], json.dumps(report))
                self.assertNotIn(other["request_id"], json.dumps(report))

    def test_next_claim_disappearing_after_listing_stops_before_first_put(self) -> None:
        first = self.commit("interrupted")
        claim = self.interrupt_after_claim(first["run_step"])
        (self.root / "live-run-result" / (first["request_id"] + ".json")).unlink()
        before = snapshot(self.root)
        read = self.store.get_json

        def unavailable(kind: str, object_id: str) -> dict | None:
            if kind == "live-run-claim" and object_id == claim.stem:
                return None
            return read(kind, object_id)

        argv = ["reconcile", "--run-id", first["run_id"], "--store-backend", "local",
                "--local-root", str(self.root), "--repair-missing-result-seals"]
        output = io.StringIO()
        with (
            patch("sys.argv", argv), redirect_stdout(output),
            patch.object(recovery_cli, "_build_store", return_value=self.store),
            patch.object(self.store, "get_json", side_effect=unavailable) as reads,
            patch.object(self.store, "put_json", wraps=self.store.put_json) as write,
        ):
            code = recovery_cli.main()
        report = json.loads(output.getvalue())
        self.check_blocked_slot(code, report, claim, "listed_claim_unavailable")
        write.assert_not_called()
        self.assertEqual(sum(c.args == ("live-run-claim", claim.stem)
                             for c in reads.call_args_list), 1)
        self.assertEqual(snapshot(self.root), before)

    def test_unrelated_damaged_claim_does_not_block_a_different_run(self) -> None:
        claim = self.interrupt_after_claim()
        claim.write_bytes(b"{}")
        healthy = self.commit("other-owner")
        before = snapshot(self.root)
        code, report = self.recover(healthy["run_id"])
        self.assertEqual((code, report["state"]), (0, "RUN_CONSISTENT"))
        self.assertEqual(snapshot(self.root), before)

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

    def test_foreign_or_unidentified_result_blocks_the_entire_repair(self) -> None:
        first = self.commit("seal-check")
        second = self.commit("seal-check", first["run_step"])
        other = self.commit("different-account")
        # The reconciler repairs in request ID order. Place the conflict last.
        earlier, blocked = sorted([first["request_id"], second["request_id"]])
        folder = self.root / "live-run-result"
        missing = folder / (earlier + ".json")
        conflict = folder / (blocked + ".json")
        foreign = (folder / (other["request_id"] + ".json")).read_bytes()
        unidentified = json.loads(conflict.read_bytes())
        del unidentified["run_id"]
        cases = (("foreign", foreign), ("unidentified", json.dumps(unidentified).encode()))
        for case, payload in cases:
            for repair in (False, True):
                with self.subTest(case=case, repair=repair):
                    missing.unlink(missing_ok=True)
                    conflict.write_bytes(payload)
                    before = snapshot(self.root)
                    code, report = self.recover(first["run_id"], repair=repair)
                    print(f"PAPER_RESULT_SYNTHETIC_ONLY {case=} {repair=} state={report['state']} "
                          f"earlier_created={missing.exists()}")
                    self.assertFalse(missing.exists())
                    self.assertEqual(snapshot(self.root), before)
                    self.assertEqual((code, report["state"]), (3, "REVIEW_REQUIRED"))
                    self.assertEqual(report["reason"], "result_run_mismatch")
                    self.assertEqual(report["blocked_request_id"], blocked)
                    self.assertEqual(report["provider_requests_performed"], 0)
                    self.assertEqual(report["result_seal_writes_performed"], 0)
                    self.assertEqual(report["storage_receipts"], [])
                    self.assertNotIn(other["run_id"], json.dumps(report))

    def test_listed_result_disappearing_during_scan_never_triggers_a_put(self) -> None:
        step = self.commit("seal-read")
        request_id = step["request_id"]
        before = snapshot(self.root)
        read = self.store.get_json

        def inconsistent_read(kind, object_id):
            if kind == "live-run-result" and object_id == request_id:
                return None
            return read(kind, object_id)

        for repair in (False, True):
            argv = ["reconcile", "--run-id", step["run_id"], "--store-backend", "local",
                    "--local-root", str(self.root)]
            if repair:
                argv.append("--repair-missing-result-seals")
            output = io.StringIO()
            with (
                self.subTest(repair=repair), patch("sys.argv", argv),
                patch.object(recovery_cli, "_build_store", return_value=self.store),
                patch.object(self.store, "get_json", side_effect=inconsistent_read),
                patch.object(self.store, "put_json", wraps=self.store.put_json) as write,
                redirect_stdout(output),
            ):
                code = recovery_cli.main()
                report = json.loads(output.getvalue())
                self.assertEqual(write.call_count, 0)
                self.assertEqual((code, report["state"]), (3, "REVIEW_REQUIRED"))
                self.assertEqual(report["reason"], "listed_result_unavailable")
                self.assertEqual(report["blocked_request_id"], request_id)
                self.assertEqual(report["provider_requests_performed"], 0)
                self.assertEqual(report["result_seal_writes_performed"], 0)
                self.assertEqual(snapshot(self.root), before)

    def test_result_published_by_another_repair_is_a_replay(self) -> None:
        self._check_competing_repair(identical=True)

    def test_conflicting_result_published_after_scan_is_preserved(self) -> None:
        self._check_competing_repair(identical=False)

    def _check_competing_repair(self, *, identical: bool) -> None:
        step = self.commit("repair-race")
        other = self.commit("other-run")
        folder = self.root / "live-run-result"
        seal = folder / (step["request_id"] + ".json")
        foreign = (folder / (other["request_id"] + ".json")).read_bytes()
        expected = snapshot(self.root)
        argv = ["reconcile", "--run-id", step["run_id"], "--store-backend", "local",
                "--local-root", str(self.root), "--repair-missing-result-seals"]
        sync = os.fsync

        seal.unlink()
        if not identical:
            expected[seal.relative_to(self.root)] = foreign

        def publish_first(fd: int) -> None:
            # The outer CLI has scanned the run and flushed its private file.
            sync(fd)
            if identical:
                code, winner = self.recover(step["run_id"], repair=True)
                self.assertEqual((code, winner["result_seal_writes_performed"]), (0, 1))
                self.assertEqual(winner["provider_requests_performed"], 0)
            else:
                with seal.open("xb") as handle:
                    handle.write(foreign)
            self.assertEqual(snapshot(self.root), expected)

        output = io.StringIO()
        with (
            patch("sys.argv", argv), patch("os.fsync", publish_first),
            redirect_stdout(output),
        ):
            code = recovery_cli.main()
        report = json.loads(output.getvalue())
        print(f"PAPER_SEAL_RACE_SYNTHETIC_ONLY {identical=} state={report['state']} "
              f"writes={report['result_seal_writes_performed']} "
              f"winner_preserved={snapshot(self.root) == expected}")
        self.assertEqual(snapshot(self.root), expected)
        self.assertEqual(report["provider_requests_performed"], 0)
        self.assertEqual(report["account_state_mutations_performed"], 0)
        if identical:
            self.assertEqual((code, report["result_seal_writes_performed"]), (0, 0))
            self.assertTrue(report["storage_receipts"][0]["receipt"]["replayed"])
        else:
            self.assertEqual((code, report["state"]), (3, "REVIEW_REQUIRED"))
            self.assertEqual(report["reason"], "result_seal_repair_incomplete:ValueError")
            self.assertEqual(report["known_result_seal_writes"], 0)
            self.assertEqual(
                report["unconfirmed_result_seal_request_id"], step["request_id"]
            )
            self.assertIsNone(report["result_seal_writes_performed"])
        code, audit = self.recover(step["run_id"])
        expected_audit = (0, "RUN_CONSISTENT") if identical else (3, "REVIEW_REQUIRED")
        self.assertEqual((code, audit["state"]), expected_audit)
        self.assertEqual(audit["result_seal_writes_performed"], 0)
        self.assertEqual(audit["provider_requests_performed"], 0)
        self.assertEqual(snapshot(self.root), expected)
        self.assertFalse(list(folder.glob("*.tmp")))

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
        original = step.read_bytes()
        for claim, retry in ((True, True), (False, True), (False, False)):
            with self.subTest(claim=claim, retry=retry):
                payload = json.loads(original)
                if not claim:
                    del payload["authority"]["paper_run_slot_claim_authorized"]
                if not retry:
                    del payload["authority"]["claim_conflict_auto_retry_authorized"]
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

    def test_step_must_confirm_append_only_before_audit_or_earlier_repair(self) -> None:
        first = self.commit("append-only")
        second = self.commit("append-only", first["run_step"])
        step = self.root / "live-run-step" / (second["step_id"] + ".json")
        seal = self.root / "live-run-result" / (first["request_id"] + ".json")
        original = step.read_bytes()
        key = "append_only_run_ledger"
        self.assertIs(json.loads(original)["authority"][key], True)
        for repair in (False, True):
            for case in ("disabled", "missing", "numeric", "null"):
                with self.subTest(case=case, repair=repair):
                    if repair:
                        seal.unlink(missing_ok=True)
                    payload = json.loads(original)
                    if case == "missing":
                        del payload["authority"][key]
                    else:
                        payload["authority"][key] = {"disabled": False, "numeric": 1, "null": None}[case]
                    step.write_text(json.dumps(payload))
                    before = snapshot(self.root)
                    code, report = self.recover(first["run_id"], repair=repair)
                    unchanged = snapshot(self.root) == before
                    print(f"PAPER_APPEND_ONLY_SYNTHETIC_ONLY {case=} {repair=} "
                          f"state={report['state']} writes={report['result_seal_writes_performed']} "
                          f"{unchanged=}")
                    self.assertEqual((code, report["state"]), (3, "REVIEW_REQUIRED"))
                    self.assertEqual(report["reason"], "step_append_only_required")
                    self.assertEqual(report["blocked_request_id"], second["request_id"])
                    self.assertEqual(report["storage_receipts"], [])
                    self.assertEqual(report["provider_requests_performed"], 0)
                    self.assertEqual(report["result_seal_writes_performed"], 0)
                    self.assertTrue(unchanged)

    def test_claim_retry_flag_blocks_audit_and_earlier_seal_repair(self) -> None:
        first = self.commit("claim-check")
        second = self.commit("claim-check", first["run_step"])
        step = self.root / "live-run-step" / (second["step_id"] + ".json")
        seal = self.root / "live-run-result" / (first["request_id"] + ".json")
        key = "claim_conflict_auto_retry_authorized"
        original = step.read_bytes()
        self.assertIs(json.loads(original)["authority"][key], False)
        for repair in (False, True):
            for case in ("enabled", "numeric", "null", "missing", "hidden_claim"):
                with self.subTest(case=case, repair=repair):
                    if repair:
                        seal.unlink(missing_ok=True)
                    payload = json.loads(original)
                    authority = payload["authority"]
                    if case in ("missing", "hidden_claim"):
                        del authority[key]
                        if case == "hidden_claim":
                            del authority["paper_run_slot_claim_authorized"]
                    else:
                        authority[key] = {"enabled": True, "numeric": 0, "null": None}[case]
                    step.write_text(json.dumps(payload))
                    before = snapshot(self.root)
                    code, report = self.recover(first["run_id"], repair=repair)
                    unchanged = snapshot(self.root) == before
                    print(f"PAPER_RETRY_FLAG_SYNTHETIC_ONLY {case=} {repair=} "
                          f"state={report['state']} writes={report['result_seal_writes_performed']} "
                          f"{unchanged=}")
                    self.assertEqual((code, report["state"]), (3, "REVIEW_REQUIRED"))
                    self.assertEqual(report["reason"], "invalid_claim_conflict_retry_flag")
                    self.assertEqual(report["blocked_request_id"], second["request_id"])
                    self.assertEqual(report["storage_receipts"], [])
                    self.assertEqual(report["provider_requests_performed"], 0)
                    self.assertEqual(report["result_seal_writes_performed"], 0)
                    self.assertTrue(unchanged)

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

    def interrupt_after_tick(self, previous: dict | None = None) -> Path:
        # Reproduce a legacy interruption without a pending claim masking the tick.
        before = set(self.store.list_json_ids("live-tick"))
        put = self.store.put_json

        def stop_after_save(kind, object_id, payload):
            receipt = put(kind, object_id, payload)
            if kind == "live-tick":
                raise InterruptedError("tick saved before step")
            return receipt

        with (
            patch.object(self.store, "put_json", side_effect=stop_after_save),
            self.assertRaisesRegex(InterruptedError, "tick saved before step"),
        ):
            self.commit("lost-tick", previous, required=False)
        (tick_id,) = set(self.store.list_json_ids("live-tick")) - before
        return self.root / "live-tick" / (tick_id + ".json")

    def check_blocked_tick(self, run_id: str, state_id: str, *, repair: bool) -> None:
        self.check_blocked_state(
            run_id, state_id, "unverified_tick_after_terminal_state", repair=repair,
        )

    def check_blocked_state(
        self, run_id: str, state_id: str, reason: str, *, repair: bool,
    ) -> None:
        before = snapshot(self.root)
        code, report = self.recover(run_id, repair=repair)
        tag = ("PAPER_ORPHAN_TICK_SYNTHETIC_ONLY" if reason == "unverified_tick_after_terminal_state"
               else "PAPER_STATE_SYNTHETIC_ONLY")
        print(f"{tag} {repair=} state={report['state']} "
              f"writes={report['result_seal_writes_performed']} "
              f"unchanged={snapshot(self.root) == before}")
        self.assertEqual((code, report["state"]), (3, "REVIEW_REQUIRED"))
        self.assertEqual(report["reason"], reason)
        self.assertEqual(report["blocked_state_id"], state_id)
        self.assertNotIn("untrusted", json.dumps(report))
        self.assertEqual(report["storage_receipts"], [])
        for key in ("provider_requests_performed", "live_market_data_requests_performed",
                    "result_seal_writes_performed", "account_state_mutations_performed",
                    "step_state_tick_rewrites_performed"):
            self.assertEqual(report[key], 0)
        self.assertEqual(snapshot(self.root), before)

    def test_damaged_orphan_tick_prevents_empty_retry(self) -> None:
        tick = self.interrupt_after_tick()
        (run_id,) = self.store.list_json_ids("live-run")
        self.assertEqual(self.store.list_json_ids("live-run-step"), ())
        self.assertEqual(self.store.list_json_ids("live-run-claim"), ())
        payload = json.loads(tick.read_bytes())
        code, report = self.recover(run_id)
        self.assertEqual((code, report["state"]), (3, "REVIEW_REQUIRED"))
        self.assertIn("ambiguous_orphan_tick_after_initial_state:" + tick.stem, report["issues"])
        for change in ({"next_state": None}, {"tick_id": "untrusted-id"}):
            with self.subTest(field=next(iter(change))):
                tick.write_text(json.dumps({**payload, **change}))
                self.check_blocked_tick(run_id, payload["previous_state_id"], repair=False)

    def test_misfiled_orphan_tick_blocks_audit_and_earlier_seal_repair(self) -> None:
        first = self.commit("lost-tick", required=False)
        step = first["run_step"]
        tick = self.interrupt_after_tick(step)
        self.assertEqual(self.store.list_json_ids("live-run-step"), (first["step_id"],))
        tick.rename(tick.with_name("untrusted-key.json"))
        for repair in (False, True):
            with self.subTest(repair=repair):
                if repair:
                    (self.root / "live-run-result" / (first["request_id"] + ".json")).unlink()
                self.check_blocked_tick(first["run_id"], step["next_state_id"], repair=repair)

    def test_damaged_tick_for_another_state_does_not_prevent_repair(self) -> None:
        first = self.commit("unrelated")
        self.store.put_json("live-tick", "other", {"previous_state_id": "other-state"})
        before = snapshot(self.root)
        (self.root / "live-run-result" / (first["request_id"] + ".json")).unlink()
        code, report = self.recover(first["run_id"], repair=True)
        self.assertEqual((code, report["state"]), (0, "MISSING_RESULT_SEALS_REPAIRED"))
        self.assertEqual(report["result_seal_writes_performed"], 1)
        self.assertEqual(snapshot(self.root), before)

    def test_audit_rejects_genesis_drift_that_already_blocks_continuation(self) -> None:
        first = self.commit("genesis-drift")
        step = first["run_step"]
        path = self.root / "live-state" / (step["next_state_id"] + ".json")
        payload = json.loads(path.read_bytes())
        self.assertEqual(payload, step["tick_report"]["next_state"])
        origin = payload["checkpoint_report"]["origin"]
        self.assertEqual(origin["trade_count"], 0)
        origin["trade_count"] = 1
        path.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ValueError, "persisted previous live paper state differs"):
            self.commit("genesis-drift", step)
        self.check_blocked_state(
            first["run_id"], path.stem, "persisted_step_state_mismatch", repair=False,
        )

    def test_later_state_type_drift_blocks_earlier_seal_repair(self) -> None:
        first = self.commit("state-type")
        second = self.commit("state-type", first["run_step"])
        path = self.root / "live-state" / (second["run_step"]["next_state_id"] + ".json")
        payload = json.loads(path.read_bytes())
        account = payload["checkpoint_report"]["account_snapshot"]
        self.assertEqual(account["open_position_count"], 0)
        # False compares equal to zero in Python, but changes the stored JSON.
        account["open_position_count"] = False
        path.write_text(json.dumps(payload))
        (self.root / "live-run-result" / (first["request_id"] + ".json")).unlink()
        self.check_blocked_state(
            first["run_id"], path.stem, "persisted_step_state_mismatch", repair=True,
        )

    def test_typed_state_drift_in_first_saved_tick_blocks_multi_step_audit(self) -> None:
        first = self.commit("tick-state")
        step = first["run_step"]
        self.commit("tick-state", step)
        path = self.root / "live-tick" / (step["tick_id"] + ".json")
        tick = json.loads(path.read_bytes())
        tick["next_state"]["checkpoint_report"]["origin"]["trade_count"] = False
        path.write_text(json.dumps(tick))
        self.check_blocked_state(
            first["run_id"], step["next_state_id"], "persisted_step_state_mismatch", repair=False,
        )

    def test_reordered_state_still_permits_one_seal_and_clean_restart(self) -> None:
        first = self.commit("reorder")
        path = self.root / "live-state" / (first["run_step"]["next_state_id"] + ".json")
        payload = json.loads(path.read_bytes())
        path.write_text(json.dumps(dict(reversed(payload.items())), indent=2))
        expected = snapshot(self.root)
        (self.root / "live-run-result" / (first["request_id"] + ".json")).unlink()
        code, report = self.recover(first["run_id"], repair=True)
        self.assertEqual((code, report["state"]), (0, "MISSING_RESULT_SEALS_REPAIRED"))
        self.assertEqual(report["result_seal_writes_performed"], 1)
        self.assertEqual(snapshot(self.root), expected)
        code, audit = self.recover(first["run_id"])
        self.assertEqual((code, audit["state"]), (0, "RUN_CONSISTENT"))
        self.assertEqual(snapshot(self.root), expected)
