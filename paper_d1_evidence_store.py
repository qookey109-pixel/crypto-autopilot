"""Draft D1 object store for the PAPER coordinator. No runtime registration."""
from collections.abc import Callable, Mapping
from dataclasses import dataclass
import hashlib
import json
import re

from crypto_autopilot.paper.run_store_v0_1 import (
    PaperRunObjectAlreadyExistsError, PaperRunStoreReceipt,
)

SCHEMA = """CREATE TABLE paper_objects_v1 (
    namespace TEXT NOT NULL, kind TEXT NOT NULL, object_id TEXT NOT NULL,
    sha256 TEXT NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY(namespace,kind,object_id)
) WITHOUT ROWID"""
GET = "SELECT sha256,body FROM paper_objects_v1 WHERE namespace=? AND kind=? AND object_id=?"
INSERT = ("INSERT INTO paper_objects_v1 VALUES (?,?,?,?,?) "
          "ON CONFLICT(namespace,kind,object_id) DO NOTHING RETURNING sha256")
MAX_BODY = 131_072
MAX_WIRE = 256_000
# Candidate contract: reserve room for D1 metadata/envelope outside the JSON string.
MAX_WRAPPED_BODY = MAX_WIRE - 16_000
SAFE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", re.ASCII)

class StoreBlocked(RuntimeError):
    pass

@dataclass(frozen=True)
class QueryReceipt:
    changes: int
    rows: tuple[object, ...]
    meter: tuple[int, int, int] | None = None  # reads, writes, size; not a logical ACK

def bounded_body(body):
    if (type(body) is not str or len(body.encode()) > MAX_BODY
            or len(json.dumps(body, ensure_ascii=True).encode()) > MAX_WRAPPED_BODY):
        raise StoreBlocked("object outside bounded size")
    return body

def decode_wire(statement, args, raw):
    """Parse one fixed query's REST reply. Caller must meter and poison on errors.

    Logical insertion comes from the digest returned by the exact conditional
    INSERT. Provider metering stays available independently; this is not a
    credential holder, a budget grant, or a proof of hosted response behavior.
    """
    try:
        if type(raw) is not bytes or len(raw) > MAX_WIRE:
            raise ValueError
        envelope = json.loads(raw)
        if (type(envelope) is not dict or envelope.get("success") is not True
                or envelope.get("errors") not in (None, [])
                or type(envelope.get("result")) is not list or len(envelope["result"]) != 1):
            raise ValueError
        reply, = envelope["result"]
        if type(reply) is not dict or reply.get("success") is not True:
            raise ValueError
        meta, rows = reply.get("meta"), reply.get("results")
        if type(meta) is not dict or type(rows) is not list or len(rows) > 1:
            raise ValueError
        meter = tuple(meta.get(key) for key in ("rows_read", "rows_written", "size_after"))
        if any(type(n) is not int or n < 0 for n in meter):
            raise ValueError
        written = meter[1]
        if statement == INSERT and len(args) == 5:
            if rows:
                if rows != [{"sha256": args[3]}] or written < 1:
                    raise ValueError
                return QueryReceipt(1, (), meter)
            if written:
                raise ValueError
            return QueryReceipt(0, (), meter)
        if statement != GET or len(args) != 3 or written:
            raise ValueError
        if rows:
            row, = rows
            if (type(row) is not dict or set(row) != {"sha256", "body"}
                    or type(row["sha256"]) is not str or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"])):
                raise ValueError
            bounded_body(row["body"])
        return QueryReceipt(0, tuple(rows), meter)
    except (TypeError, ValueError, RecursionError):
        raise StoreBlocked("unverified D1 wire response") from None

def bound_component(value):
    if type(value) is not str or not SAFE.fullmatch(value):
        raise StoreBlocked("invalid namespace or object identity")
    return value

class EvidenceStore:
    """Append-only protocol adapter; admission lives before the credential holder.

    query(sql, args) must perform one authorized request and return verified
    statement metadata. reserve(sql) must fail closed before query on stale
    evidence, wrong account, unknown/insufficient usage, or expired authority.
    This store does not create schema, configure credentials, authorize scheduling,
    or allow evidence records to become trading authority.
    """
    def __init__(self, *, namespace, reserve: Callable, query: Callable):
        self.namespace = bound_component(namespace)
        self.reserve = reserve
        self.query = query
        self.failed = False

    def key(self, kind, object_id):
        return self.namespace,bound_component(kind),bound_component(object_id)

    def send(self, statement, args):
        if self.failed or statement not in (GET,INSERT):
            raise StoreBlocked("stopped or unapproved statement")
        try:
            self.reserve(statement)
            result = self.query(statement,args)
            if type(result) is not QueryReceipt or type(result.changes) is not int or result.changes not in (0,1):
                raise StoreBlocked("unverified D1 response")
            return result
        except Exception:
            self.failed = True
            raise

    def get_json(self, kind, object_id):
        rows = self.send(GET,self.key(kind,object_id)).rows
        if rows == ():
            return None
        try:
            row, = rows
            body = row["body"]
            bounded_body(body)
            if hashlib.sha256(body.encode()).hexdigest() != row["sha256"]:
                raise ValueError("object digest mismatch")
            payload = json.loads(body)
            if type(payload) is not dict:
                raise ValueError("stored object is not JSON object")
            return payload
        except (TypeError, KeyError, ValueError, StoreBlocked) as e:
            self.failed = True
            raise StoreBlocked("stored evidence failed validation") from e

    @staticmethod
    def encode(payload):
        if not isinstance(payload, Mapping):
            raise StoreBlocked("expected an object")
        body = json.dumps(dict(payload),sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
        return bounded_body(body)

    def create(self, kind, object_id, payload, *, allow_replay):
        k = self.key(kind,object_id)
        body = self.encode(payload)
        digest = hashlib.sha256(body.encode()).hexdigest()
        outcome = self.send(INSERT,(*k,digest,body))
        replayed = outcome.changes == 0
        if replayed:
            if not allow_replay:
                raise PaperRunObjectAlreadyExistsError("conditional create lost")
            seen = self.get_json(kind,object_id)
            if seen is None or self.encode(seen) != body:
                self.failed = True
                raise StoreBlocked("immutable object key conflict")
        return PaperRunStoreReceipt(backend="D1_EVIDENCE",kind=kind,object_id=object_id,
            location=f"paper-evidence:{self.namespace}/{kind}/{object_id}",bytes=len(body.encode()),replayed=replayed)

    def put_json(self, kind, object_id, payload):
        return self.create(kind,object_id,payload,allow_replay=True)

    def put_json_if_absent(self, kind, object_id, payload):
        return self.create(kind,object_id,payload,allow_replay=False)
