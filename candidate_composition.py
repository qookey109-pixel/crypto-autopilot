"""Synthetic integration only; never imported by live code."""
from datetime import timedelta
from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state
from paper_d1_guarded_entry import Verification, run_candidate

def enter(*, slot, tick, state_now, permit_time, allocate, d1_factory, market_factory, enabled=False):
    identity=("test-account","test-db",slot)
    # RED: individually valid candidates create a permit without a shared debit.
    proof=Verification(*identity,permit_time,permit_time+timedelta(seconds=5),True,True,18,2,tick)
    return run_candidate(identity=identity,namespace="combined-fixture",clock=state_now,
        recheck=lambda:proof,d1_factory=d1_factory,market_factory=market_factory,
        run_name="combined-paper-fixture",tick_time_ms=tick,candidate_specs=(),
        initial_state=initialize_cloud_paper_state(),enabled=enabled)
