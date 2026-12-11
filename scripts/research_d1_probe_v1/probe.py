"""Two isolated hosted runners contend for one-unit D1 budgets in opposite directions."""
import json
import os
import sys
import time
from datetime import datetime, timezone

from hosted_client import Admission, HostedD1Canary, Rejected

TABLE = "research_budget_probe_v1"
CLAIM = f"INSERT INTO {TABLE}(slot, owner) VALUES (?, ?) ON CONFLICT(slot) DO NOTHING"
READ = f"SELECT owner FROM {TABLE} WHERE slot=?"

def prepare():
    env = os.environ
    if (env["GITHUB_REPOSITORY"] != "qookey109-pixel/crypto-autopilot"
            or env["GITHUB_REF"] != "refs/heads/main"
            or env["GITHUB_EVENT_NAME"] != "workflow_dispatch"
            or env["GITHUB_RUN_ATTEMPT"] != "1"):
        raise Rejected("unapproved execution")
    cfg = json.loads(env["D1_PROBE_CONFIG"])
    if (cfg["run_id"], cfg["sha"]) != (env["GITHUB_RUN_ID"], env["GITHUB_SHA"]):
        raise Rejected("execution binding mismatch")
    evidence = dict(cfg["evidence"])
    for key in ("checked_at", "measured_through"):
        evidence[key] = datetime.fromisoformat(evidence[key])
    api = HostedD1Canary(account=cfg["account"], database=cfg["database"],
                         token=cfg["token"], admission=Admission(**evidence),
                         clock=lambda: datetime.now(timezone.utc))
    role = env["PROBE_ROLE"]
    peer = {"signal": "quality", "quality": "signal"}[role]
    return api, role, peer


def run():
    try:
        api, role, peer = prepare()
    except Exception:
        print(json.dumps({"d1_api_attempts": 0, "last_transport_outcome": "NOT_ATTEMPTED",
                          "d1_rows_read_confirmed": 0, "d1_rows_written_confirmed": 0}))
        raise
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
