"""Two independent schedule windows. GitHub metadata only, no execution authority."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re

WORKFLOW = "github-paper-market-pilot-v0-1.yml"
WORKFLOW_ID = 451308819
REPO = "qookey109-pixel/crypto-autopilot"
WINDOWS = {"32 2 13 12 *": 1797129120000, "32 3 13 12 *": 1797132720000}
WINDOW_MS = 1_800_000
ALERTS = {"MISSED", "FAILED", "UNVERIFIED", "DUPLICATE", "OVERDUE"}
OBSERVE_STEP = "Reserve slot, read Pionex, commit cash-only heartbeat"
READBACK_STEP = "Independent remote account readback"
PROOF_STEP = "Confirm independent readback of USD 10000 and zero trades"


def parse_time(value):
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else None
    except (ValueError, OverflowError):
        return None


def _completed_steps(job, expected):
    # Ignore setup/cleanup but require each evidence step once and in order.
    steps = [s for s in job["steps"] if s["name"] in expected]
    return ([s["name"] for s in steps] == expected
            and all(s["status"] == "completed" and s["conclusion"] == "success" for s in steps))


def _verified(run, fetch):
    # A successful workflow can contain skipped jobs. Require the verifier's
    # explicit post-readback step in the original attempt for this exact SHA.
    try:
        url = f"https://api.github.com/repos/{REPO}/actions/runs/{run['id']}/attempts/1/jobs"
        data = fetch(url)
        jobs = data["jobs"]
        if data["total_count"] != 2 or len(jobs) != 2:
            return False
        if {job["name"] for job in jobs} != {"observe", "verify"}:
            return False
        if not all(type(job["run_id"]) is int and job["run_id"] == run["id"]
                   and type(job["run_attempt"]) is int and job["run_attempt"] == 1
                   and job["head_sha"] == run["head_sha"] and job["status"] == "completed"
                   and job["conclusion"] == "success" for job in jobs):
            return False
        by_name = {job["name"]: job for job in jobs}
        return (_completed_steps(by_name["observe"], [OBSERVE_STEP])
                and _completed_steps(by_name["verify"], [READBACK_STEP, PROOF_STEP]))
    except Exception:
        return False


def pilot_slots(runs, now, fetch=None):
    slots = []
    for cron, ms in WINDOWS.items():
        start = datetime.fromtimestamp(ms / 1000, timezone.utc)
        end = start + timedelta(milliseconds=WINDOW_MS)
        entry = {"slot_ms": ms, "started_at": None, "run_id": None, "status": "PENDING"}
        slots.append(entry)
        if now < start:
            continue
        if not isinstance(runs, (list, tuple)):
            entry["status"] = "UNVERIFIED"
            continue
        matching = [r for r in runs if isinstance(r, dict)
                    and r.get("event") == "schedule" and r.get("head_branch") == "main"
                    and r.get("path") == ".github/workflows/" + WORKFLOW
                    and isinstance(r.get("head_repository"), dict)
                    and r["head_repository"].get("full_name") == REPO
                    and r.get("display_title") == "Paper pilot / " + cron]
        if not matching:
            entry["status"] = "MISSED" if now >= end else "WAITING"
            continue
        if len(matching) != 1:
            entry["status"] = "DUPLICATE"
            continue
        run = matching[0]
        entry["status"] = "UNVERIFIED"
        if (type(run.get("id")) is not int or run["id"] <= 0
                or type(run.get("workflow_id")) is not int or run["workflow_id"] != WORKFLOW_ID
                or type(run.get("run_attempt")) is not int or run["run_attempt"] != 1
                or not re.fullmatch("[0-9a-f]{40}", str(run.get("head_sha", "")))):
            continue
        entry["run_id"] = run["id"]
        # Creation can precede runner admission. Never substitute it for a start.
        created = parse_time(run.get("created_at"))
        if not created or not start <= created <= now:
            continue
        if run.get("run_started_at") is None and run.get("status") in (
                "queued", "waiting", "pending", "requested"):
            entry["status"] = "OVERDUE" if now >= end else "WAITING"
            continue
        started = parse_time(run.get("run_started_at"))
        if not started or not created <= started <= now:
            continue
        entry["started_at"] = started.isoformat()
        if started >= end:
            entry["status"] = "MISSED"
        elif run.get("status") in ("queued", "in_progress", "waiting", "pending", "requested"):
            entry["status"] = "OVERDUE" if now >= end + timedelta(minutes=10) else "RUNNING"
        elif run.get("status") == "completed":
            if run.get("conclusion") != "success":
                entry["status"] = "FAILED"
            elif fetch is not None and _verified(run, fetch):
                entry.update(status="VERIFIED", cash_usd=10000, trades=0)
    return slots
