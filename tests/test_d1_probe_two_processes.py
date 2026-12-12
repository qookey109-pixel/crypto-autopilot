"""Exercise the hosted probe entry point with two processes, SQLite and no network."""
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

PROBE = Path(__file__).resolve().parents[1] / "scripts" / "research_d1_probe_v1"
CHILD = r"""
import datetime
import io
import json
import os
import runpy
import socket
import sqlite3
import sys
from contextlib import closing
from unittest.mock import Mock

class FixedClock(datetime.datetime):
    elapsed = 0

    @classmethod
    def now(cls, tz=None):
        start = cls(2026, 12, 12, 4, 0, tzinfo=datetime.UTC)
        return (start + datetime.timedelta(seconds=cls.elapsed)).astimezone(tz)

datetime.datetime = FixedClock

sys.path.insert(0, sys.argv[1])
import hosted_client

socket.socket.connect = Mock(side_effect=AssertionError("network prohibited"))
socket.getaddrinfo = Mock(side_effect=AssertionError("DNS prohibited"))
role = os.environ["PROBE_ROLE"]
database = sys.argv[2]

class OfflineOpener:
    def open(self, req, timeout):
        with open(database + "." + role, "a") as log:
            log.write(req.get_method() + "\n")
        if req.get_method() == "GET":
            FixedClock.elapsed = int(os.environ["TARGET_DELAY"])
            result = dict(name=hosted_client.DATABASE_NAME,
                          uuid=json.loads(os.environ["D1_PROBE_CONFIG"])["database"])
        else:
            body = json.loads(req.data)
            with closing(sqlite3.connect(database, timeout=4)) as db:
                cursor = db.execute(body["sql"], body["params"])
                rows = [dict(owner=row[0]) for row in cursor.fetchall()]
                changes = db.total_changes
                db.commit()
            if changes and os.environ.get("CORRUPT_CLAIM"):
                changes = True  # JSON true is not a D1 change count.
            result = [dict(success=True, results=rows,
                           meta=dict(rows_read=len(rows), rows_written=int(changes),
                                     changes=changes, size_after=12288))]
        return io.BytesIO(json.dumps(dict(success=True, result=result)).encode())

hosted_client.build_opener = lambda *args: OfflineOpener()
runpy.run_module("probe", run_name="__main__")
"""


class D1ProbeTwoProcesses(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "isolated.db"
        self.stamp = datetime(2026, 12, 12, 4, 0, tzinfo=UTC)
        self.marker = "synthetic-private-marker-for-redaction"

    def start(self, role, *, mode="probe", corrupt_claim=False, delay=0, **overrides):
        stamp = self.stamp.isoformat()
        evidence = dict(
            account="a" * 32, database="12345678-1234-1234-1234-123456789abc",
            checked_at=stamp, measured_through=stamp, complete=True, workers_free=True,
            no_other_writer_during_this_run=True, reserved_calls=20, rows_read_headroom=80000,
            rows_written_headroom=200, storage_bytes_headroom=196608,
        )
        evidence.update(overrides)
        cfg = dict(account=evidence["account"], database=evidence["database"],
                   token=self.marker, run_id="101", sha="fixture", evidence=evidence)
        env = dict(
            GITHUB_REPOSITORY="qookey109-pixel/crypto-autopilot", GITHUB_REF="refs/heads/main",
            GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_RUN_ATTEMPT="1",
            GITHUB_RUN_ID="101", GITHUB_SHA="fixture", PROBE_ROLE=role,
            D1_PROBE_CONFIG=json.dumps(cfg), PROBE_MODE=mode, TARGET_DELAY=str(delay),
        )
        if corrupt_claim:
            env["CORRUPT_CLAIM"] = "yes"
        if mode is None:
            del env["PROBE_MODE"]
        if mode == "duplicate":
            env["PROBE_MODE"] = "probe"
            env["D1_PROBE_CONFIG"] = env["D1_PROBE_CONFIG"].replace(
                '"checked_at":', '"checked_at": "shadow", "checked_at":',
            )
        proc = subprocess.Popen(
            [sys.executable, "-I", "-c", CHILD, str(PROBE), str(self.path)],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        return proc

    def finish(self, proc, role, reason=None):
        out, err = proc.communicate(timeout=25)
        self.assertNotIn(self.marker, out + err)
        result = json.loads(out.splitlines()[0])
        trace = Path(str(self.path) + "." + role)
        if reason:
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("D1_PROBE_BLOCKED_OR_UNVERIFIED", err)
            self.assertEqual(result["initialization_reason"], reason)
            self.assertEqual(result["d1_api_attempts"], 0)
            self.assertFalse(trace.exists())
            return
        self.assertEqual(proc.returncode, 0, err)
        self.assertEqual(out.splitlines()[1:], ["D1_PROBE_PASS"])
        self.assertEqual(result["role"], role)
        methods = trace.read_text().splitlines()
        self.assertEqual(methods, ["GET"] + ["POST"] * (len(methods) - 1))
        self.assertEqual(result["d1_api_attempts"], len(methods))
        self.assertGreaterEqual(len(methods), 7)
        self.assertLessEqual(len(methods), 10)
        self.assertEqual(result["d1_rows_written_confirmed"], 1)

    def test_both_roles_reject_invalid_evidence_before_any_send(self):
        for role in ("signal", "quality"):
            for update, reason in (
                (dict(checked_at=self.stamp.replace(tzinfo=None).isoformat()),
                 "EVIDENCE_TIMESTAMP_INVALID:checked_at"),
                (dict(measured_through=self.marker), "EVIDENCE_TIMESTAMP_INVALID:measured_through"),
                (dict(measured_through=(self.stamp - timedelta(seconds=301)).isoformat()),
                 "EVIDENCE_STALE"),
                (dict(rows_read_headroom="80000"), "EVIDENCE_TYPE_INVALID:rows_read_headroom"),
                (dict(complete="true"), "EVIDENCE_TYPE_INVALID:complete"),
            ):
                with self.subTest(role=role, reason=reason):
                    self.finish(self.start(role, **update), role, reason)
        self.assertFalse(self.path.exists())

    def test_two_independent_runners_keep_one_claim_each_after_reopen(self):
        jobs = {role: self.start(role) for role in ("signal", "quality")}
        for role, proc in jobs.items():
            self.finish(proc, role)
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT slot, owner FROM research_budget_probe_v1 ORDER BY slot")
            self.assertEqual(rows.fetchall(), [("101:quality", "quality"), ("101:signal", "signal")])

    def test_preflight_accepts_explicit_equivalent_times_without_transport(self):
        for role in ("signal", "quality"):
            for stamp in ("2026-12-12T04:00:00Z", "2026-12-12 04:00:00 UTC",
                          "2026-12-12T12:00:00+08:00", "2026-12-12T04:00:00.000000+00:00"):
                with self.subTest(role=role, stamp=stamp):
                    proc = self.start(role, mode="preflight", checked_at=stamp,
                                      measured_through="2026-12-12 03:55:00 UTC")
                    out, err = proc.communicate(timeout=25)
                    self.assertNotIn(self.marker, out + err)
                    self.assertEqual(proc.returncode, 0, err)
                    self.assertEqual(json.loads(out), {
                        "status": "CONFIG_VALIDATED_NO_TRANSPORT", "role": role,
                        "d1_api_attempts": 0, "last_transport_outcome": "NOT_ATTEMPTED",
                    })
                    self.assertFalse(Path(str(self.path) + "." + role).exists())
        self.assertFalse(self.path.exists())

    def test_reject_invalid_mode_and_ambiguous_clock_without_transport(self):
        for role in ("signal", "quality"):
            for mode, update, reason in (
                ("duplicate", {}, "CONFIG_DUPLICATE_FIELD"),
                ("preflight", dict(checked_at="2026-12-12T04:00:00-00:00"), "EVIDENCE_TIMESTAMP_INVALID:checked_at"),
                ("preflight", dict(checked_at="2026-12-12T04:00:00+00:60"), "EVIDENCE_TIMESTAMP_INVALID:checked_at"),
                ("invalid", dict(checked_at=self.marker), "PROBE_MODE_INVALID"),
                ("preflight", dict(checked_at="2026-12-12T04:00:00"), "EVIDENCE_TIMESTAMP_INVALID:checked_at"),
                ("preflight", dict(checked_at="2026-12-12T04:00:01Z"), "EVIDENCE_STALE"),
                ("preflight", dict(checked_at="2026-12-12T03:59:59Z"), "EVIDENCE_STALE"),
                ("preflight", dict(measured_through="2026-12-12T03:54:59.999999Z"), "EVIDENCE_STALE"),
                ("preflight", dict(no_other_writer_during_this_run=False), "EVIDENCE_SCOPE_INVALID"),
                ("preflight", dict(reserved_calls=19), "EVIDENCE_HEADROOM_INSUFFICIENT"),
                ("probe", dict(checked_at="2026-12-12T04:00:00 UTC+8"), "EVIDENCE_TIMESTAMP_INVALID:checked_at"),
            ):
                with self.subTest(role=role, mode=mode, reason=reason):
                    self.finish(self.start(role, mode=mode, **update), role, reason)
        self.assertFalse(self.path.exists())

    def test_omitting_mode_only_validates_configuration(self):
        proc = self.start("signal", mode=None)
        out, err = proc.communicate(timeout=25)
        self.assertEqual(proc.returncode, 0, err)
        self.assertEqual(json.loads(out)["status"], "CONFIG_VALIDATED_NO_TRANSPORT")
        self.assertFalse(Path(str(self.path) + ".signal").exists())
        self.assertFalse(self.path.exists())

    def check_diagnosis(self, expected, **updates):
        proc = self.start("signal", mode="preflight", **updates)
        out, err = proc.communicate(timeout=25)
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn(self.marker, out + err)
        self.assertNotIn("a" * 32, out + err)
        result = json.loads(out)
        self.assertEqual(result["d1_api_attempts"], 0)
        self.assertFalse(Path(str(self.path) + ".signal").exists())
        self.assertFalse(self.path.exists())
        self.assertCountEqual(result.get("evidence_issues", []), expected)
        return result

    def test_known_dashboard_receipt_is_not_a_coverage_watermark(self):
        path = PROBE.parents[1] / "research/receipts/2026-12-10-cloud-paper-shared-quota-observation.json"
        receipt = json.loads(path.read_text())
        self.assertTrue(receipt["d1"]["below_project_safety_ceilings_at_observation"])
        self.assertIsNone(receipt["reading_data_through_utc"])
        self.assertEqual(receipt["enforcement"]["unbounded_external_consumers"], "UNKNOWN")
        # Missing observations remain unknown. Do not substitute the UI refresh time.
        result = self.check_diagnosis(
            ["CHECK_TIME_INVALID", "COVERAGE_TIME_UNKNOWN", "COVERAGE_INCOMPLETE",
             "EXCLUSIVE_WRITER_UNPROVEN", "READ_BUDGET_UNKNOWN", "WRITE_BUDGET_UNKNOWN",
             "STORAGE_BUDGET_UNKNOWN"],
            checked_at=self.marker, measured_through=receipt["reading_data_through_utc"],
            complete=False, no_other_writer_during_this_run=False,
            rows_read_headroom=None, rows_written_headroom=None, storage_bytes_headroom=None,
        )
        self.assertEqual(result["initialization_reason"], "EVIDENCE_TYPE_INVALID:measured_through")

    def test_coverage_and_check_time_are_diagnosed_independently(self):
        for stamp, cause in (
            ("2026-12-12T04:00:01Z", "COVERAGE_IN_FUTURE"),
            ("2026-12-12T03:54:59Z", "COVERAGE_EXPIRED"),
            ("2026-12-11T23:59:59Z", "COVERAGE_WRONG_UTC_DAY"),
            ("2026-12-12 04:00:00", "COVERAGE_TIME_INVALID"),
        ):
            with self.subTest(cause=cause):
                self.check_diagnosis(["CHECK_TIME_INVALID", cause],
                                     measured_through=stamp, checked_at=self.marker)
        self.check_diagnosis(["CHECK_IN_FUTURE"], checked_at="2026-12-12T04:00:01Z")
        self.check_diagnosis(["COVERAGE_AFTER_CHECK"], checked_at="2026-12-12T03:59:59Z")

    def test_overstated_budgets_never_pass_preflight_or_reach_transport(self):
        policy = json.loads((PROBE.parents[1] / "config/cloud_free_tier_policy_v0_1.json").read_text())
        caps = policy["cloudflare"]["d1"]["project_safety_ceiling"]
        inflated = dict(rows_read_headroom=caps["rows_read_per_day"] + 1,
                        rows_written_headroom=caps["rows_written_per_day"] + 1,
                        storage_bytes_headroom=int(caps["storage_gb_total"] * 10**9) + 1)
        self.check_diagnosis(["READ_BUDGET_OVER_CEILING", "WRITE_BUDGET_OVER_CEILING",
                              "STORAGE_BUDGET_OVER_CEILING"], **inflated)
        for field, value in inflated.items():
            with self.subTest(field=field):
                self.finish(self.start("quality", **{field: value}), "quality",
                            "EVIDENCE_HEADROOM_OVER_CEILING")

    def test_boolean_changes_is_not_a_confirmed_claim(self):
        jobs = [self.start(role, corrupt_claim=True) for role in ("signal", "quality")]
        for proc in jobs:
            out, err = proc.communicate(timeout=25)
            self.assertNotIn(self.marker, out + err)
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn("D1_PROBE_PASS", out)
            self.assertEqual(json.loads(out)["d1_api_attempts"], 3)

    def test_coverage_expires_between_target_confirmation_and_first_sql(self):
        proc = self.start("signal", measured_through="2026-12-12T03:55:01Z", delay=2)
        out, err = proc.communicate(timeout=25)
        self.assertNotIn(self.marker, out + err)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("D1_PROBE_BLOCKED_OR_UNVERIFIED", err)
        self.assertEqual(json.loads(out)["d1_api_attempts"], 1)
        self.assertEqual(Path(str(self.path) + ".signal").read_text().splitlines(), ["GET"])
        self.assertFalse(self.path.exists())
