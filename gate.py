"""Pure simulation of a bounded D1-only control ledger; no network client."""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import sqlite3

CEILINGS=(4_000_000,75_000,4_000_000_000)
WRITER="paper-d1-gateway"

@dataclass(frozen=True)
class DayGrant:
    account: str
    day: str
    expires: datetime
    d1_only: bool
    owner_no_other_writer: bool
    sole_writer_enforced: bool
    reads_bounded: bool
    charges_verified: bool
    starting_upper_bounds: tuple

def triplet(x):
    return isinstance(x,tuple) and len(x)==3 and all(type(n) is int and n>=0 for n in x)

def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS debit(
        account TEXT NOT NULL, day TEXT NOT NULL, slot TEXT NOT NULL,
        reads INTEGER NOT NULL, writes INTEGER NOT NULL, bytes INTEGER NOT NULL,
        PRIMARY KEY(account,day,slot))""")
    db.commit()

def run(db, grant, now, *, account, writer, slot, need, make_clients):
    if not isinstance(grant,DayGrant) or not all(isinstance(x,datetime) and x.utcoffset()==timedelta(0) for x in (now,grant.expires)):
        return "HOLD_UNKNOWN"
    if (account!=grant.account or writer!=WRITER or grant.day!=now.date().isoformat() or now>=grant.expires
        or not all(flag is True for flag in (grant.d1_only,grant.owner_no_other_writer,grant.sole_writer_enforced,
                                        grant.reads_bounded,grant.charges_verified))):
        return "HOLD_UNKNOWN"
    if not isinstance(slot,str) or not slot or not triplet(need) or not triplet(grant.starting_upper_bounds) or not any(need):
        return "HOLD_UNKNOWN"
    # Independent admission database in this proof; no D1 quota is spent reading it.
    # Commit the full worst case before any market or D1 client is constructed.
    try:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM debit WHERE account=? AND day=? AND slot=?",(account,grant.day,slot)).fetchone():
            db.rollback()
            return "HOLD_REPLAY"
        debit=db.execute("SELECT coalesce(sum(reads),0),coalesce(sum(writes),0),coalesce(sum(bytes),0) FROM debit WHERE account=? AND day=?",(account,grant.day)).fetchone()
        if any(a+b+c>=limit for a,b,c,limit in zip(grant.starting_upper_bounds,debit,need,CEILINGS,strict=True)):
            db.rollback()
            return "HOLD_BUDGET"
        db.execute("INSERT INTO debit VALUES (?,?,?,?,?,?)",(account,grant.day,slot,*need))
        db.commit()
    except sqlite3.Error:
        db.rollback()
        return "HOLD_CONTROL"
    try:
        make_clients()
    except Exception:
        # A lost or ambiguous response never refunds or causes an automatic retry.
        return "HOLD_UNCERTAIN"
    return "SYNTHETIC_ACCEPTED"
