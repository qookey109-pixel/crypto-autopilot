"""Review-only, hosted D1 staging canary. No provider path, scheduler or production state."""
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

DATABASE_NAME = "crypto-paper-staging"
MAX_CALLS = 12
MAX_AGE_SECONDS = 50
KEY = "crypto-paper-staging-first-persistent-canary-v1"
PAYLOAD = json.dumps({"account":"paper-staging-only","initial_cents":1000000,
    "settlement_id":"synthetic-entry-001","delta_cents":2500},
    sort_keys=True,separators=(",",":"))

class Rejected(RuntimeError):
    pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

@dataclass(frozen=True)
class Admission:
    # Supplied only by a reviewed, protected runner; this object does not acquire
    # or prove evidence and must never use the data path to bootstrap permission.
    account: str
    database: str
    checked_at: datetime
    measured_through: datetime
    complete: bool
    workers_free: bool
    no_other_writer_during_this_run: bool
    reserved_calls: int
    rows_read_headroom: int
    rows_written_headroom: int
    storage_bytes_headroom: int

    def validate(self, *, account, database, now):
        if (self.account != account or self.database != database or self.complete is not True
                or self.workers_free is not True or self.no_other_writer_during_this_run is not True):
            raise Rejected("staging identity, free plan or evidence incomplete")
        dates = (self.checked_at, self.measured_through, now)
        if any(not isinstance(x, datetime) or x.utcoffset() is None for x in dates):
            raise Rejected("timestamp missing or ambiguous")
        seen, measured, current = (x.astimezone(timezone.utc) for x in dates)
        if not (measured <= seen <= current and measured.date() == current.date()
                and (current-measured).total_seconds() <= MAX_AGE_SECONDS):
            raise Rejected("staging evidence stale or wrong UTC day")
        numbers = (self.reserved_calls, self.rows_read_headroom, self.rows_written_headroom,
                   self.storage_bytes_headroom)
        if any(type(n) is not int or n < 0 for n in numbers):
            raise Rejected("unknown headroom")
        # Separate protected authority must justify these conservative caps before use.
        if (self.reserved_calls != MAX_CALLS or self.rows_read_headroom < 48000
                or self.rows_written_headroom < 120 or self.storage_bytes_headroom < 196608):
            raise Rejected("insufficient reserved staging headroom")

class HostedD1Canary:
    def __init__(self, *, account, database, token, admission, clock, opener_factory=None):
        if not re.fullmatch(r"[0-9a-f]{32}",account) or not re.fullmatch(
            r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",database):
            raise Rejected("invalid protected target identifiers")
        admission.validate(account=account,database=database,now=clock())
        if not isinstance(token,str) or len(token)<20 or any(c.isspace() for c in token):
            raise Rejected("missing staged access")
        self.account,self.database,self.admission,self.clock=account,database,admission,clock
        self.base=f"https://api.cloudflare.com/client/v4/accounts/{account}/d1/database/{database}"
        self.token=token
        self.opener=(opener_factory or (lambda: build_opener(NoRedirect())))()
        self.calls=0
        self.failed=False
        self.bound=False
        self.rows_read=self.rows_written=self.max_db_bytes=0

    def request(self, suffix="", body=None):
        if self.failed:
            raise Rejected("stop after ambiguous response")
        self.admission.validate(account=self.account,database=self.database,now=self.clock())
        if self.calls >= MAX_CALLS:
            raise Rejected("no retry or overdraft")
        self.calls += 1
        try:
            req=Request(self.base+suffix,
                headers={"Authorization":"Bearer "+self.token,"Content-Type":"application/json"},
                data=None if body is None else json.dumps(body).encode())
            with self.opener.open(req,timeout=4) as res:
                raw=res.read(128*1024+1)
            if len(raw)>128*1024:
                raise Rejected("response too large")
            data=json.loads(raw)
            if type(data) is not dict or data.get("success") is not True:
                raise Rejected("staging request not confirmed")
            return data["result"]
        except Exception as e:
            self.failed=True
            if isinstance(e,HTTPError):
                raise Rejected(f"staging request refused: HTTP {e.code}") from None
            raise Rejected("staging request not confirmed; no automatic retry") from None

    def verify_target(self):
        result=self.request()
        if not isinstance(result,dict) or result.get("name")!=DATABASE_NAME or result.get("uuid")!=self.database:
            self.failed=True
            raise Rejected("staging target mismatch")
        self.bound=True

    def query(self, sql, parameters=()):
        if not self.bound:
            raise Rejected("verify staging target first")
        result=self.request("/query",{"sql":sql,"params":list(parameters)})
        try:
            item,=result
            if item.get("success") is not True:
                raise ValueError("failed statement")
            meta=item["meta"]
            rr,rw,size=(meta[k] for k in ("rows_read","rows_written","size_after"))
            if any(type(n) is not int or n<0 for n in (rr,rw,size)) or rr>4000 or rw>10:
                raise ValueError("unverified statement cost")
            self.rows_read+=rr
            self.rows_written+=rw
            self.max_db_bytes=max(self.max_db_bytes,size)
            if self.max_db_bytes>196608:
                raise ValueError("unexpected staging database size")
            return item
        except Exception:
            self.failed=True
            raise Rejected("staging cost or response not verified") from None

    def prepare_empty_fixture(self):
        # Explicit canary schema initialization; no production table or account.
        self.query("CREATE TABLE IF NOT EXISTS q_paper_staging_canary (id TEXT PRIMARY KEY, digest TEXT NOT NULL, payload TEXT NOT NULL)")

    def persist(self):
        digest=hashlib.sha256(PAYLOAD.encode()).hexdigest()
        out=self.query("INSERT INTO q_paper_staging_canary VALUES (?,?,?) ON CONFLICT(id) DO NOTHING",
                       (KEY,digest,PAYLOAD))
        changes=out.get("meta",{}).get("changes")
        if type(changes) is not int or changes not in (0,1):
            self.failed=True
            raise Rejected("write status unknown")
        return changes

    def verify_single(self):
        digest=hashlib.sha256(PAYLOAD.encode()).hexdigest()
        rows=self.query("SELECT digest,payload FROM q_paper_staging_canary WHERE id=?",(KEY,)).get("results")
        if rows != [{"digest":digest,"payload":PAYLOAD}]:
            self.failed=True
            raise Rejected("staging canary missing, duplicated, or conflicted")
        return True

# Deliberately no command-line entry point: a reviewed protected wrapper must
# hold one run-wide reservation shared across the two phases/processes.
