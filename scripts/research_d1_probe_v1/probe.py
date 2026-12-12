"""Two isolated hosted runners contend for one-unit D1 budgets in opposite directions."""
import json
import os
import re
import sys
import time
from dataclasses import fields
from datetime import datetime, timezone

from hosted_client import Admission, HostedD1Canary, Rejected

TABLE = "research_budget_probe_v1"
CLAIM = f"INSERT INTO {TABLE}(slot, owner) VALUES (?, ?) ON CONFLICT(slot) DO NOTHING"
READ = f"SELECT owner FROM {TABLE} WHERE slot=?"

class InitializationRejected(Exception):
    """An allowlisted initialization reason safe for Actions logs."""


_STAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z| UTC|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def _parse_stamp(value, field):
    # Do not infer a timezone, round a watermark or use dispatch time as evidence.
    try:
        if not _STAMP.fullmatch(value) or value.endswith("-00:00"):
            raise ValueError
        for suffix in (" UTC", "Z"):
            if value.endswith(suffix):
                value = value.removesuffix(suffix) + "+00:00"
                break
        return datetime.fromisoformat(value).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise InitializationRejected(f"EVIDENCE_TIMESTAMP_INVALID:{field}") from None


def parse_evidence(raw):
    if not isinstance(raw, dict):
        raise InitializationRejected("EVIDENCE_OBJECT_REQUIRED")
    expected = {field.name: field.type for field in fields(Admission)}
    for name, field_type in expected.items():
        if name not in raw:
            raise InitializationRejected(f"EVIDENCE_MISSING:{name}")
        expected_type = str if field_type is datetime else field_type
        if type(raw[name]) is not expected_type:
            raise InitializationRejected(f"EVIDENCE_TYPE_INVALID:{name}")
    if raw.keys() - expected.keys():
        raise InitializationRejected("EVIDENCE_UNEXPECTED_FIELDS")
    evidence = dict(raw)
    for name in ("checked_at", "measured_through"):
        evidence[name] = _parse_stamp(evidence[name], name)
    return Admission(**evidence)


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InitializationRejected("CONFIG_DUPLICATE_FIELD")
        result[key] = value
    return result


def prepare():
    env = os.environ
    if (env["GITHUB_REPOSITORY"] != "qookey109-pixel/crypto-autopilot"
            or env["GITHUB_REF"] != "refs/heads/main"
            or env["GITHUB_EVENT_NAME"] != "workflow_dispatch"
            or env["GITHUB_RUN_ATTEMPT"] != "1"):
        raise Rejected("unapproved execution")
    raw_config = env.get("D1_PROBE_CONFIG")
    if not raw_config:
        raise InitializationRejected("CONFIG_MISSING")
    try:
        cfg = json.loads(raw_config, object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError):
        raise InitializationRejected("CONFIG_INVALID_JSON") from None
    if not isinstance(cfg, dict) or not {"run_id", "sha", "evidence", "account", "database", "token"} <= cfg.keys():
        raise InitializationRejected("CONFIG_FIELDS_INVALID")
    if (cfg["run_id"], cfg["sha"]) != (env["GITHUB_RUN_ID"], env["GITHUB_SHA"]):
        raise InitializationRejected("RUN_OR_SHA_MISMATCH")
    admission = parse_evidence(cfg["evidence"])
    try:
        admission.validate(account=cfg["account"], database=cfg["database"], now=datetime.now(timezone.utc))
    except Rejected as exc:
        reason = {
            "timestamp missing or ambiguous": "EVIDENCE_TIMESTAMP_INVALID",
            "staging evidence stale or wrong UTC day": "EVIDENCE_STALE",
            "unknown headroom": "EVIDENCE_HEADROOM_UNKNOWN",
            "insufficient reserved staging headroom": "EVIDENCE_HEADROOM_INSUFFICIENT",
        }.get(str(exc), "EVIDENCE_SCOPE_INVALID")
        raise InitializationRejected(reason) from None
    if not isinstance(cfg["token"], str) or len(cfg["token"]) < 20 or any(c.isspace() for c in cfg["token"]):
        raise InitializationRejected("TOKEN_FORMAT_INVALID")
    api = HostedD1Canary(account=cfg["account"], database=cfg["database"],
                         token=cfg["token"], admission=admission,
                         clock=lambda: datetime.now(timezone.utc))
    role = env["PROBE_ROLE"]
    peer = {"signal": "quality", "quality": "signal"}[role]
    return api, role, peer


def run():
    try:
        mode = os.environ.get("PROBE_MODE", "preflight")
        if mode not in ("preflight", "probe"):
            raise InitializationRejected("PROBE_MODE_INVALID")
        api, role, peer = prepare()
    except Exception as exc:
        reason = str(exc) if isinstance(exc, InitializationRejected) else "INITIALIZATION_FAILED"
        print(json.dumps({"initialization_reason": reason, "d1_api_attempts": 0, "last_transport_outcome": "NOT_ATTEMPTED",
                          "d1_rows_read_confirmed": 0, "d1_rows_written_confirmed": 0}))
        raise
    if mode == "preflight":
        print(json.dumps({"status": "CONFIG_VALIDATED_NO_TRANSPORT", "role": role,
                          "d1_api_attempts": 0, "last_transport_outcome": "NOT_ATTEMPTED"}))
        return
    local_slot = os.environ["GITHUB_RUN_ID"] + ":" + role
    peer_slot = os.environ["GITHUB_RUN_ID"] + ":" + peer
    try:
        api.verify_target()
        api.query(f"CREATE TABLE IF NOT EXISTS {TABLE}(slot TEXT PRIMARY KEY, owner TEXT NOT NULL)")
        if api.query(CLAIM, (local_slot, role))["meta"]["changes"] != 1:
            raise Rejected("expected fresh claim")
        for attempt in range(4):
            rows = api.query(READ, (peer_slot,))["results"]
            if rows == [{"owner": peer}]:
                break
            if rows or attempt == 3:
                raise Rejected("peer reservation unverified")
            time.sleep(5)
        for _ in range(2):
            result = api.query(CLAIM, (peer_slot, role))["meta"]
            if result["changes"] != 0 or result["rows_written"] != 0:
                raise Rejected("denial failed")
        if api.query(READ, (peer_slot,))["results"] != [{"owner": peer}]:
            raise Rejected("peer claim changed")
    finally:
        print(json.dumps({"role": role, "d1_api_attempts": api.calls,
                          "last_transport_outcome": api.last_outcome,
                          "d1_rows_read_confirmed": api.rows_read,
                          "d1_rows_written_confirmed": api.rows_written}))
    print("D1_PROBE_PASS")

if __name__ == "__main__":
    try:
        run()
    except Exception:
        sys.exit("D1_PROBE_BLOCKED_OR_UNVERIFIED")
