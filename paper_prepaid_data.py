"""Disabled candidate for prepaid D1 data sends. No token, HTTP client or scheduler."""
from dataclasses import dataclass
from threading import Lock
import hashlib
from paper_d1_evidence_store import GET, INSERT, StoreBlocked, bounded_body, bound_component, decode_wire

@dataclass(frozen=True)
class Target:
    account:str
    database:str
    job:str
    slot:str

@dataclass(frozen=True)
class Ticket:
    target:Target
    ordinal:int
    sql:str
    reads:int
    writes:int
    growth:int

class PrepaidData:
    """Only the independently protected broker may issue or recheck tickets.

    The caller must supply single-attempt transport, and must not retry a poisoned
    or ambiguous ticket in a new process. No authority is established here.
    """
    def __init__(self, *, target, claim, recheck, factory, starting_size, enabled=False):
        self.enabled=enabled is True
        self.target=target
        self.claim=claim
        self.recheck=recheck
        self.factory=factory
        self.transport=None
        self.size=starting_size
        self.attempts=0
        self.failed=False
        self.lock=Lock()

    def query(self,sql,args):
        with self.lock:
            if not self.enabled or self.failed:
                raise StoreBlocked("D1 data boundary disabled or stopped")
            try:
                if (type(self.target) is not Target or type(self.size) is not int or self.size<0
                        or sql not in (GET,INSERT) or type(args) is not tuple
                        or len(args)!=(3 if sql==GET else 5)):
                    raise StoreBlocked("unapproved D1 operation")
                for value in args[:3]:
                    bound_component(value)
                if sql==INSERT and hashlib.sha256(bounded_body(args[4]).encode()).hexdigest()!=args[3]:
                    raise StoreBlocked("unapproved D1 payload")
                if self.recheck(self.target) is not True:
                    raise StoreBlocked("account allowance is absent or stale")
                ordinal=self.attempts+1
                ticket=self.claim(self.target,sql,ordinal)
                if (type(ticket) is not Ticket or ticket.target!=self.target or type(ticket.ordinal) is not int
                        or ticket.ordinal!=ordinal or ticket.sql!=sql
                        or any(type(n) is not int or n<0 for n in (ticket.reads,ticket.writes,ticket.growth))
                        or ticket.reads<1 or (sql==INSERT and ticket.writes<1)):
                    raise StoreBlocked("prepaid statement not verified")
                self.attempts=ordinal
                if self.recheck(self.target) is not True:
                    raise StoreBlocked("account allowance expired after debit")
                if self.transport is None:
                    self.transport=self.factory()
                receipt=decode_wire(sql,args,self.transport(sql,args))
                reads,writes,size=receipt.meter
                if reads>ticket.reads or writes>ticket.writes or size>self.size+ticket.growth:
                    raise StoreBlocked("D1 metered ceiling exceeded")
                self.size=max(size,self.size)
                return receipt
            except Exception:
                self.failed=True
                raise
