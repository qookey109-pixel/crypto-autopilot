"""Disabled staging-only preflight; never opens a data or market client."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from hmac import compare_digest
import re

class Blocked(RuntimeError):
    pass

@dataclass(frozen=True)
class Target:
    account: str
    database: str

@dataclass(frozen=True)
class Review:
    fingerprint: str    # independent, protected setting (not derived from submitted credentials)
    ref: str
    attempt: int
    utc_day: date
    expires: datetime
    scope: str

@dataclass(frozen=True)
class Usage:
    fingerprint: str
    through: datetime
    observed: datetime
    reads: int
    writes: int
    bytes_stored: int

def footprint(target):
    if not isinstance(target, Target) or not re.fullmatch(r"[0-9a-f]{32}", target.account) or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", target.database):
        raise Blocked("invalid target")
    return sha256(("crypto-paper-d1-staging-v2\x00"+target.account+"\x00"+target.database).encode("ascii")).hexdigest()

def gate(target, review, usage, *, ref, attempt, now, pending, proposed):
    # caller must supply protected Review and authenticated Usage, not dashboard estimates
    for item in (now, getattr(review, "expires", None), getattr(usage, "observed", None), getattr(usage, "through", None)):
        if not isinstance(item, datetime) or item.utcoffset()!=timedelta(0):
            raise Blocked("UTC evidence unavailable")
    if not isinstance(review,Review) or not isinstance(usage,Usage):
        raise Blocked("missing protected evidence")
    fp=footprint(target)
    if not compare_digest(review.fingerprint,fp) or not compare_digest(usage.fingerprint,fp):
        raise Blocked("wrong account or database")
    if review.scope!="SYNTHETIC_STAGING_ONLY" or review.ref!=ref or attempt!=1 or review.attempt!=1:
        raise Blocked("wrong invocation")
    if not (review.utc_day==now.date()==usage.through.date() and
            now < review.expires and usage.through <= usage.observed <= now and
            now-usage.through <= timedelta(minutes=5)):
        raise Blocked("stale evidence or UTC rollover")
    if not isinstance(pending,tuple) or not isinstance(proposed,tuple) or len(pending)!=3 or len(proposed)!=3:
        raise Blocked("unknown reservations")
    base=(usage.reads,usage.writes,usage.bytes_stored)
    if any(type(n) is not int or n<0 for n in (*base,*pending,*proposed)):
        raise Blocked("unknown usage or reservations")
    if any(a+b+c>=limit for a,b,c,limit in zip(base,pending,proposed,(4_000_000,75_000,4_000_000_000),strict=True)):
        raise Blocked("insufficient headroom")
    return True  # permits a synthetic stage step; no credential binding in this module
