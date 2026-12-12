"""Two isolated hosted runners contend for one-unit D1 budgets in opposite directions."""
import json
import os
import re
import sys
import time
from dataclasses import fields
from datetime import datetime, timezone

from hosted_client import MAX_AGE_SECONDS, MAX_CALLS, Admission, HostedD1Canary, Rejected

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


# Absolute caps mirror the D1 project_safety_ceiling in cloud_free_tier_policy_v0_1.
# A protected estimate may reserve less, never more. No quota is inferred here.
_BUDGETS = (
    ("rows_read_headroom", "READ", 80_000, 4_000_000),
    ("rows_written_headroom", "WRITE", 200, 75_000),
    ("storage_bytes_headroom", "STORAGE", 196_608, 4_000_000_000),
)


def evidence_issues(raw, now):
    """Explain independent blockers on rejected preflights using only fixed labels."""
    if type(raw) is not dict:
        return ["EVIDENCE_OBJECT_REQUIRED"]
    issues = []

    def stamp(field, label):
        value = raw.get(field)
        if type(value) is not str:
            issues.append(label + "_TIME_UNKNOWN")
            return None
        try:
            return _parse_stamp(value, field)
        except InitializationRejected:
            issues.append(label + "_TIME_INVALID")
            return None

    seen = stamp("checked_at", "CHECK")
    measured = stamp("measured_through", "COVERAGE")
    if seen and seen > now:
        issues.append("CHECK_IN_FUTURE")
    if measured:
        if measured > now:
            issues.append("COVERAGE_IN_FUTURE")
        elif measured.date() != now.date():
            issues.append("COVERAGE_WRONG_UTC_DAY")
        elif (now - measured).total_seconds() > MAX_AGE_SECONDS:
            issues.append("COVERAGE_EXPIRED")
        if seen and measured > seen:
            issues.append("COVERAGE_AFTER_CHECK")
    for key, label in (("complete", "COVERAGE_INCOMPLETE"),
                       ("workers_free", "FREE_PLAN_UNPROVEN"),
                       ("no_other_writer_during_this_run", "EXCLUSIVE_WRITER_UNPROVEN")):
        if raw.get(key) is not True:
            issues.append(label)
    if type(raw.get("reserved_calls")) is not int or raw["reserved_calls"] != 2 * MAX_CALLS:
        issues.append("CALL_RESERVATION_INVALID")
    for key, label, minimum, maximum in _BUDGETS:
        amount = raw.get(key)
        if type(amount) is not int or amount < 0:
            issues.append(label + "_BUDGET_UNKNOWN")
        elif amount < minimum:
            issues.append(label + "_BUDGET_INSUFFICIENT")
        elif amount > maximum:
            issues.append(label + "_BUDGET_OVER_CEILING")
    return issues


def validate_evidence(cfg, now):
    admission = parse_evidence(cfg["evidence"])
    try:
        admission.validate(account=cfg["account"], database=cfg["database"], now=now)
    except Rejected as exc:
        reason = {
            "timestamp missing or ambiguous": "EVIDENCE_TIMESTAMP_INVALID",
            "staging evidence stale or wrong UTC day": "EVIDENCE_STALE",
            "unknown headroom": "EVIDENCE_HEADROOM_UNKNOWN",
            "insufficient reserved staging headroom": "EVIDENCE_HEADROOM_INSUFFICIENT",
        }.get(str(exc), "EVIDENCE_SCOPE_INVALID")
        raise InitializationRejected(reason) from None
    if any(getattr(admission, key) > maximum for key, _, _, maximum in _BUDGETS):
        raise InitializationRejected("EVIDENCE_HEADROOM_OVER_CEILING")
    return admission


def prepare(mode):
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
    now = datetime.now(timezone.utc)
    try:
        admission = validate_evidence(cfg, now)
    except InitializationRejected as exc:
        if mode == "preflight":
            exc.issues = evidence_issues(cfg["evidence"], now)
        raise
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
        api, role, peer = prepare(mode)
    except Exception as exc:
        reason = str(exc) if isinstance(exc, InitializationRejected) else "INITIALIZATION_FAILED"
        report = {"initialization_reason": reason, "d1_api_attempts": 0,
                  "last_transport_outcome": "NOT_ATTEMPTED",
                  "d1_rows_read_confirmed": 0, "d1_rows_written_confirmed": 0}
        if isinstance(exc, InitializationRejected) and getattr(exc, "issues", None):
            report["evidence_issues"] = exc.issues
        print(json.dumps(report))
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
        claim = api.query(CLAIM, (local_slot, role))["meta"]
        if type(claim["changes"]) is not int or claim["changes"] != 1 or claim["rows_written"] < 1:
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
            if type(result["changes"]) is not int or result["changes"] != 0 or result["rows_written"] != 0:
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
