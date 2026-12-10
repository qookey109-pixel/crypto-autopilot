"""Disabled candidate composition: one protected gate for D1 and public Pionex."""
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Lock

from crypto_autopilot.exchanges.pionex_public import PionexPublicClient
from crypto_autopilot.paper.live_v0_1 import PionexLivePaperFeed
from crypto_autopilot.paper.run_coordinator_v0_3 import (
    LivePaperRunCoordinatorPolicy, coordinate_live_paper_run_step,
)
from crypto_autopilot.paper.run_claim_v0_1 import LivePaperRunClaimPolicy
from paper_d1_evidence_store import EvidenceStore, StoreBlocked

MARKET_PATHS = frozenset(("/api/v1/market/depth","/api/v1/market/trades"))

@dataclass(frozen=True)
class Verification:
    account: str
    database: str
    slot: str
    as_of: datetime
    expires: datetime
    complete: bool
    workers_free: bool
    reserved_d1: int
    reserved_market: int
    tick_time_ms: int

# Bound only the pinned coordinator + append-only adapter data path.
# 7 conditional inserts, 3 mandatory reads, up to 6 immutable collision
# readbacks, and 2 predecessor reads. Shared admission and D1 row/size
# metering must be reserved separately at the credential holder.
COORDINATOR_D1_REQUEST_BOUND = 18

class EntryGate:
    """The provider callback supplies an already-reserved, trusted envelope.

    Recheck must read protected control-plane evidence, not query the D1 ledger
    or Pionex. This module neither issues evidence nor claims global reservation.
    """
    def __init__(self, *, identity, clock, recheck, enabled=False):
        if enabled is not True:
            raise StoreBlocked("candidate disabled")
        self.identity=identity
        self.clock=clock
        self.recheck=recheck
        self.failed=False
        self.last_time=None
        self.initial=None
        self.count={"d1":0,"market":0}
        self.lock=Lock()
        self.verify()

    def verify(self):
        if self.failed:
            raise StoreBlocked("run previously stopped")
        try:
            now=self.clock()
            q=self.recheck()
            if not isinstance(q,Verification) or (q.account,q.database,q.slot)!=self.identity:
                raise StoreBlocked("missing or wrong-target admission")
            if q.complete is not True or q.workers_free is not True:
                raise StoreBlocked("quota unknown or Free unverified")
            if any(not isinstance(t,datetime) or t.utcoffset() is None for t in (now,q.as_of,q.expires)):
                raise StoreBlocked("untrusted time")
            if self.last_time is not None and now < self.last_time:
                raise StoreBlocked("clock moved backwards")
            current=now.astimezone(timezone.utc)
            if not q.as_of <= now < q.expires or q.as_of.astimezone(timezone.utc).date()!=current.date():
                raise StoreBlocked("evidence expired or inconsistent")
            if (now-q.as_of).total_seconds()>50:
                raise StoreBlocked("evidence stale")
            sizes=(q.reserved_d1,q.reserved_market)
            if any(type(n) is not int or n<0 for n in sizes) or q.reserved_d1<COORDINATOR_D1_REQUEST_BOUND:
                raise StoreBlocked("whole-run capacity not reserved")
            if self.initial is None:
                self.initial=q
            elif q!=self.initial:
                raise StoreBlocked("run reservation changed")
            self.last_time=now
            return q
        except Exception:
            self.failed=True
            raise

    def before_send(self, channel):
        with self.lock:
            q=self.verify()
            cap=q.reserved_d1 if channel=="d1" else q.reserved_market
            if self.count[channel]>=cap:
                self.failed=True
                raise StoreBlocked("reserved request capacity used")
            self.count[channel]+=1

class GuardedPublicFeedClient(PionexPublicClient):
    """Only the injected, reviewed single-request public transport can send."""
    def __init__(self, gate, transport_factory):
        self.gate=gate
        self.transport_factory=transport_factory
        self.transport=None

    def _get_json(self,path,params):
        if path not in MARKET_PATHS:
            self.gate.failed=True
            raise StoreBlocked("unapproved market path")
        self.gate.before_send("market")
        try:
            if self.transport is None:
                self.transport=self.transport_factory()
            return self.transport(path,params)
        except Exception:
            self.gate.failed=True
            raise

def run_candidate(*, identity, namespace, clock, recheck, d1_factory, market_factory,
                  run_name,tick_time_ms,candidate_specs,initial_state=None,previous_step=None,
                  enabled=False,recover=None):
    gate=EntryGate(identity=identity,clock=clock,recheck=recheck,enabled=enabled)
    if type(tick_time_ms) is not int or type(gate.initial.tick_time_ms) is not int or gate.initial.tick_time_ms!=tick_time_ms:
        raise StoreBlocked("unapproved tick for protected slot")
    wire=None
    def query(statement,args):
        nonlocal wire
        if wire is None:
            wire=d1_factory()
        return wire(statement,args)
    store=EvidenceStore(namespace=namespace,reserve=lambda _:gate.before_send("d1"),query=query)
    if recover is not None:
        if initial_state is not None or previous_step is not None:
            raise StoreBlocked("caller supplied a checkpoint")
        initial_state,previous_step=recover(store)
    feed=PionexLivePaperFeed(GuardedPublicFeedClient(gate,market_factory))
    return coordinate_live_paper_run_step(run_name=run_name,tick_time_ms=tick_time_ms,
        candidate_specs=candidate_specs,feed=feed,store=store,initial_state=initial_state,
        previous_step=previous_step,policy=LivePaperRunCoordinatorPolicy(
            compact_tick_reference=True,run_slot_claim_required=True),
        claim_policy=LivePaperRunClaimPolicy())
