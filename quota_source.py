"""Synthetic-only adapter: provider reporting windows are not completeness evidence."""
from dataclasses import dataclass
from datetime import datetime, timedelta

PRODUCTS=frozenset(("D1","R2","Workers"))
@dataclass(frozen=True)
class Proof:
    account: str
    products: frozenset
    measured_through: datetime
    covered_writers: frozenset
    pending_complete: bool
    gross_usage_usd_zero: bool

def observation(response, protected_proof, *, when, account, writers):
    # Reads of the already supplied response only; this function never contacts a provider.
    # Protected proof must be supplied by a separately validated channel; this adapter
    # never constructs it from analytics rows, query boundaries, HTTP Date or a dashboard.
    if not isinstance(response,dict) or response.get("success") is not True:
        return "BLOCKED_SOURCE_ERROR"
    if not isinstance(protected_proof,Proof):
        return "BLOCKED_NO_COMPLETENESS_TIMESTAMP"
    p=protected_proof
    if p.account!=account or p.products!=PRODUCTS or not writers or p.covered_writers!=writers:
        return "BLOCKED_COVERAGE"
    if p.pending_complete is not True or p.gross_usage_usd_zero is not True:
        return "BLOCKED_UNVERIFIED_COST"
    if not all(isinstance(x,datetime) and x.utcoffset()==timedelta(0) for x in (when,p.measured_through)):
        return "BLOCKED_NO_COMPLETENESS_TIMESTAMP"
    if not (when.date()==p.measured_through.date() and timedelta(0)<=when-p.measured_through<=timedelta(minutes=5)):
        return "BLOCKED_STALE"
    return "READY_FOR_SEPARATE_BUDGET_CHECK"
