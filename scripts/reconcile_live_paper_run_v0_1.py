from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, NamedTuple

from crypto_autopilot.paper.run_claim_v0_1 import live_paper_run_slot_id
from crypto_autopilot.paper.run_recovery_v0_1 import (
    live_paper_run_recovery_policy_from_config,
    reconcile_live_paper_run,
)
from crypto_autopilot.paper.run_store_v0_1 import (
    LocalPaperRunStore,
    PaperRunStoreReceipt,
    R2PaperRunStore,
    paper_run_store_policy_from_config,
    run_store_receipt_evidence,
)
from crypto_autopilot.storage.r2 import R2Store


def _state_digest(state: object) -> bytes:
    # JSON preserves distinctions such as false vs 0 that dict equality loses.
    encoded = json.dumps(state, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).digest()


_MISSING_RETRY_FLAG = object()


class _RequestEvidence(NamedTuple):
    tick_time_ms: object
    candidate_specs_sha256: object


class _StepEvidence(NamedTuple):
    append_only: object
    claim_required: object
    retry: object
    request: _RequestEvidence


class _EvidenceReview(Exception):
    def __init__(
        self, reason: str, object_id: str, *,
        subject: Literal["request", "slot", "state"] = "request",
    ) -> None:
        super().__init__(reason)
        self.blocked_key = f"blocked_{subject}_id"
        self.object_id = object_id


class _RecoveryStore:
    """Check the scanned run before a repair and track uncertain seal writes."""

    def __init__(self, store: LocalPaperRunStore | R2PaperRunStore, run_id: str) -> None:
        self.store = store
        self.run_id = run_id
        self._steps: dict[str, _StepEvidence] = {}
        self._claims: dict[str, _RequestEvidence] = {}
        self._slots: set[str] = set()
        self._next_sequence = 0
        self._terminal_state_id: str | None = None
        self._successor_seen = False
        self._step_states: dict[tuple[str, str], tuple[str, bytes]] = {}
        self._state_mismatch: str | None = None
        self._result_issues: dict[str, str] = {}
        self.receipts: list[PaperRunStoreReceipt] = []
        self.unconfirmed: str | None = None

    def _remember_slot(self, kind: str, object_id: str, item: Mapping[str, object]) -> None:
        # A worker can stop after claiming a slot but before saving its step.
        # Derive the key from its parent, independently of the claim payload.
        if kind == "live-run":
            sequence = 1
            previous_step = None
            state_id = item.get("initial_state_id")
        elif kind == "live-run-step":
            prior = item.get("sequence")
            if type(prior) is not int or prior < 1:
                return
            sequence = prior + 1
            previous_step = object_id
            state_id = item.get("next_state_id")
        else:
            return
        if isinstance(state_id, str) and state_id:
            # Steps are listed by object ID, not by sequence.
            if sequence > self._next_sequence:
                self._next_sequence = sequence
                self._terminal_state_id = state_id
            self._slots.add(live_paper_run_slot_id(
                run_id=self.run_id, sequence=sequence,
                previous_step_id=previous_step, previous_state_id=state_id,
            ))

    def _remember_step_state(self, step: Mapping[str, object]) -> None:
        state_id = step.get("next_state_id")
        tick_id = step.get("tick_id")
        tick = step.get("tick_report")
        if (not isinstance(state_id, str) or not isinstance(tick_id, str)
                or not isinstance(tick, Mapping)):
            return  # The reconciler reports malformed steps.
        expected = (state_id, _state_digest(tick.get("next_state")))
        for key in (("live-state", state_id), ("live-tick", tick_id)):
            if self._step_states.setdefault(key, expected) != expected:
                self._state_mismatch = state_id

    def _check_unmatched(self, kind: str, object_id: str, *, missing: bool) -> None:
        # The frozen scan reads the header and steps before results and claims.
        # A listed key belonging to this run cannot disappear in the run filter.
        if kind == "live-run-claim" and object_id in self._slots:
            reason = "listed_claim_unavailable" if missing else "claim_run_mismatch"
            raise _EvidenceReview(reason, object_id, subject="slot")
        if kind == "live-run-result" and object_id in self._steps and not self.receipts:
            self._result_issues[object_id] = (
                "listed_result_unavailable" if missing else "result_run_mismatch"
            )

    def get_json(self, kind: str, object_id: str) -> dict[str, object] | None:
        item = self.store.get_json(kind, object_id)
        # States and ticks lack a run ID. Bind only the keys referenced by
        # this run's steps, including a state read again by the next step.
        expected = self._step_states.get((kind, object_id))
        if item is not None and expected is not None:
            state_id, digest = expected
            state = item if kind == "live-state" else item.get("next_state")
            if _state_digest(state) != digest:
                self._state_mismatch = state_id
        # The step scan precedes tick reads. Ticks link to a state and can
        # be shared across runs, so check the parent before filtering by run.
        if (kind == "live-tick" and item is not None and self._terminal_state_id is not None
                and item.get("previous_state_id") == self._terminal_state_id):
            self._successor_seen = True
        if item is None or item.get("run_id") != self.run_id:
            self._check_unmatched(kind, object_id, missing=item is None)
            return item

        self._remember_slot(kind, object_id, item)
        if kind == "live-run-step":
            self._remember_step_state(item)
        # Reuse the frozen reconciler's reads. It verifies the slot and request
        # IDs, but the slot deliberately excludes time and candidate inputs.
        request_id = item.get("request_id")
        if isinstance(request_id, str) and kind in ("live-run-step", "live-run-claim"):
            evidence = _RequestEvidence(
                item.get("tick_time_ms"), item.get("candidate_specs_sha256"),
            )
            authority = item.get("authority")
            if kind == "live-run-claim":
                self._claims[request_id] = evidence
            elif isinstance(authority, Mapping):
                self._steps[request_id] = _StepEvidence(
                    append_only=authority.get("append_only_run_ledger"),
                    claim_required=authority.get("paper_run_slot_claim_authorized", False),
                    retry=authority.get("claim_conflict_auto_retry_authorized", _MISSING_RETRY_FLAG),
                    request=evidence,
                )
        return item

    def verify_inventory(self, *, require_claims: bool = False) -> None:
        if self._state_mismatch is not None:
            raise _EvidenceReview(
                "persisted_step_state_mismatch", self._state_mismatch, subject="state",
            )
        # The reconciler already reports valid orphan ticks. This gate runs
        # only before a clean return or the first repair, when a successor
        # linked to the verified tip would otherwise have been ignored.
        if self._successor_seen and self._terminal_state_id is not None:
            raise _EvidenceReview(
                "unverified_tick_after_terminal_state", self._terminal_state_id, subject="state",
            )
        for request_id, step in self._steps.items():
            if request_id in self._result_issues:
                raise _EvidenceReview(self._result_issues[request_id], request_id)
            # The verified header is append-only, but the step ID excludes authority.
            if step.append_only is not True:
                raise _EvidenceReview("step_append_only_required", request_id)
            required = step.claim_required
            if not isinstance(required, bool):
                raise _EvidenceReview("invalid_slot_claim_flag", request_id)
            if require_claims and not required:
                raise _EvidenceReview("slot_claim_flag_required", request_id)
            observed = self._claims.get(request_id)
            # Only legacy steps without a declared or persisted claim may omit the flag.
            legacy = not required and observed is None and step.retry is _MISSING_RETRY_FLAG
            if not legacy and step.retry is not False:
                raise _EvidenceReview("invalid_claim_conflict_retry_flag", request_id)
            if observed is None and required:
                raise _EvidenceReview("required_slot_claim_missing", request_id)
            if observed is not None and observed != step.request:
                raise _EvidenceReview("slot_claim_evidence_mismatch", request_id)

    def list_json_ids(self, kind: str) -> tuple[str, ...]:
        return self.store.list_json_ids(kind)

    def put_json(
        self, kind: str, object_id: str, payload: Mapping[str, object],
    ) -> PaperRunStoreReceipt:
        if kind != "live-run-result":
            raise ValueError("recovery may write only a missing result seal")
        # Check every slot and result before even the first seal in a batch.
        if not self.receipts:
            self.verify_inventory()
        self.unconfirmed = object_id
        receipt = self.store.put_json(kind, object_id, payload)
        if (
            not isinstance(receipt, PaperRunStoreReceipt) or receipt.kind != kind
            or receipt.object_id != object_id or type(receipt.replayed) is not bool
        ):
            raise ValueError("recovery store returned an invalid seal receipt")
        self.receipts.append(receipt)
        self.unconfirmed = None
        return receipt


def verify_github_paper_ledger(
    *, store: LocalPaperRunStore, run_id: str, sequence: int, step_id: str,
) -> None:
    """Check the cloned run and its mandatory claims without repairing any evidence."""
    if not isinstance(store, LocalPaperRunStore):
        raise ValueError("Expected a GitHub Paper checkout")
    audit = _RecoveryStore(store, run_id)
    try:
        report = reconcile_live_paper_run(
            run_id=run_id, store=audit, repair_missing_result_seals=False,
        )
        if (report["state"] != "RUN_CONSISTENT" or report["terminal_step_id"] != step_id
                or report["step_count"] != sequence):
            raise ValueError("GitHub Paper ledger requires review")
        audit.verify_inventory(require_claims=True)
        if report["claim_count"] != sequence:
            raise ValueError("Expected one GitHub Paper claim per step")
    except _EvidenceReview as error:
        raise ValueError(f"GitHub Paper ledger requires review: {error}") from error


def _load_json(path: Path) -> dict[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return payload


def _build_store(
    backend: str,
    *,
    local_root: Path | None,
    store_config: dict[str, object],
):
    policy = paper_run_store_policy_from_config(store_config)
    if backend == "local":
        if not policy.local_json_authorized:
            raise ValueError("local Paper Run Store backend is not authorized")
        if local_root is None:
            raise ValueError("--local-root is required for local recovery")
        return LocalPaperRunStore(local_root.resolve())
    if backend == "r2":
        if not policy.r2_authorized:
            raise ValueError("R2 Paper Run Store backend is not authorized")
        required = {
            "R2_ACCOUNT_ID": os.environ.get("R2_ACCOUNT_ID"),
            "R2_BUCKET": os.environ.get("R2_BUCKET"),
            "R2_ACCESS_KEY_ID": os.environ.get("R2_ACCESS_KEY_ID"),
            "R2_SECRET_ACCESS_KEY": os.environ.get("R2_SECRET_ACCESS_KEY"),
        }
        missing = [key for key, value in required.items() if not value]
        if missing:
            raise ValueError(
                "missing R2 environment variables: " + ",".join(sorted(missing))
            )
        return R2PaperRunStore(
            R2Store(
                account_id=str(required["R2_ACCOUNT_ID"]),
                bucket=str(required["R2_BUCKET"]),
                access_key_id=str(required["R2_ACCESS_KEY_ID"]),
                secret_access_key=str(required["R2_SECRET_ACCESS_KEY"]),
            )
        )
    raise ValueError("unsupported recovery store backend")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Audit one persistent Live Paper run and optionally repair only "
            "missing immutable request-result seals. No provider call is made."
        )
    )
    parser.add_argument("--run-id", required=True)
    parser.add_argument(
        "--store-backend",
        choices=("local", "r2"),
        required=True,
    )
    parser.add_argument("--local-root", type=Path)
    parser.add_argument(
        "--repair-missing-result-seals",
        action="store_true",
    )
    parser.add_argument(
        "--recovery-config",
        type=Path,
        default=Path("config/live_paper_run_recovery_v0_1.json"),
    )
    parser.add_argument(
        "--store-config",
        type=Path,
        default=Path("config/paper_run_store_v0_1.json"),
    )
    args = parser.parse_args()
    writes: _RecoveryStore | None = None

    try:
        recovery_policy = live_paper_run_recovery_policy_from_config(
            _load_json(args.recovery_config)
        )
        store = _build_store(
            args.store_backend,
            local_root=args.local_root,
            store_config=_load_json(args.store_config),
        )
        writes = _RecoveryStore(store, args.run_id)
        report = reconcile_live_paper_run(
            run_id=args.run_id,
            store=writes,
            repair_missing_result_seals=args.repair_missing_result_seals,
            policy=recovery_policy,
        )
        if not writes.receipts and report["state"] != "REVIEW_REQUIRED":
            writes.verify_inventory()
        code = 0 if report["state"] != "REVIEW_REQUIRED" else 3
    except Exception as error:
        # The SDK can lose a response after committing a PUT. Keep enough
        # evidence for the operator even when reconciliation cannot finish.
        report = {
            "schema": "qookey-live-paper-run-recovery-report-v0.1",
            "state": "REJECT",
            "reason": f"input_policy_store_or_evidence_invalid:{error}",
            "provider_requests_performed": 0,
            "live_market_data_requests_performed": 0,
            "account_state_mutations_performed": 0,
            "step_state_tick_rewrites_performed": 0,
            "result_seal_writes_performed": 0,
            "authority": {
                "audit_and_result_seal_repair_only": True,
                "provider_access_authorized": False,
                "live_market_data_access_authorized": False,
                "account_state_mutation_authorized": False,
                "step_state_tick_rewrite_authorized": False,
                "automatic_schedule_authorized": False,
                "private_exchange_api_authorized": False,
                "holdout_access_authorized": False,
                "real_money_order_authorized": False,
                "live_real_trading_authorized": False
            }
        }
        code = 2
        if writes is not None and (writes.receipts or writes.unconfirmed is not None):
            known_created = sum(not item.replayed for item in writes.receipts)
            report.update({
                "state": "REVIEW_REQUIRED",
                "reason": f"result_seal_repair_incomplete:{type(error).__name__}",
                "run_id": args.run_id,
                "result_seal_writes_performed": known_created if writes.unconfirmed is None else None,
                "known_result_seal_writes": known_created,
                "unconfirmed_result_seal_request_id": writes.unconfirmed,
                "storage_receipts": [run_store_receipt_evidence(item) for item in writes.receipts],
            })
            code = 3
        elif isinstance(error, _EvidenceReview):
            report.update({
                "state": "REVIEW_REQUIRED",
                "reason": str(error),
                "run_id": args.run_id,
                error.blocked_key: error.object_id,
                "storage_receipts": [],
            })
            code = 3
        elif not isinstance(error, (OSError, ValueError, RuntimeError)):
            report.update({
                "state": "REVIEW_REQUIRED",
                "reason": f"reconciliation_failed:{type(error).__name__}",
            })
            code = 3

    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
