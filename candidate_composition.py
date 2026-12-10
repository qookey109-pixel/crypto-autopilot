"""Synthetic integration only; never imported by live code."""
from datetime import timedelta
from paper_d1_evidence_store import StoreBlocked
from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state
from paper_d1_guarded_entry import Verification, run_candidate

def enter(*, slot, tick, state_now, permit_time, allocate, d1_factory, market_factory, enabled=False):
    identity=("test-account","test-db",slot)
    if enabled is not True:
        raise StoreBlocked("candidate disabled")
    # This call crosses the isolated SQLite-backed admission broker, before any
    # data or market factory. It is not a hosted identity/telemetry verifier.
    receipt=allocate()
    status=receipt.get("status")
    if status in ("BUDGET_BLOCKED","DUPLICATE","EVIDENCE_DENIED","REVIEW_REQUIRED"):
        raise StoreBlocked(status)
    if (status!="RESERVED" or (receipt.get("account"),receipt.get("database"),receipt.get("slot"))!=identity
            or type(receipt.get("tick")) is not int or receipt["tick"]!=tick):
        raise StoreBlocked("reservation not bound to this run")
    proof=Verification(*identity,permit_time,permit_time+timedelta(seconds=5),True,True,
        receipt["d1"],receipt["market"],tick)
    return run_candidate(identity=identity,namespace="combined-fixture",clock=state_now,
        recheck=lambda:proof,d1_factory=d1_factory,market_factory=market_factory,
        run_name="combined-paper-fixture",tick_time_ms=tick,candidate_specs=(),
        initial_state=initialize_cloud_paper_state(),enabled=enabled)
