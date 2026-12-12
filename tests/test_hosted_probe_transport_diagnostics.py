"""Execute the workflow's probe module with a fake HTTP opener."""
import io
import json
import os
import runpy
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

DIRECTORY = Path(__file__).resolve().parents[1] / "scripts/research_d1_probe_v1"


class ProbeDiagnosticsTests(unittest.TestCase):
    def test_entry_point_reports_only_transport_attempts(self):
        marker = "private-fixture-marker-for-redaction"
        now = datetime.now(timezone.utc).isoformat()
        evidence = dict(account="a" * 32, database="12345678-1234-1234-1234-123456789abc",
                        checked_at=now, measured_through=now, complete=True, workers_free=True,
                        no_other_writer_during_this_run=True, reserved_calls=20, rows_read_headroom=80000,
                        rows_written_headroom=200, storage_bytes_headroom=196608)
        config = dict(account=evidence["account"], database=evidence["database"], token=marker,
                      run_id="101", sha="fixture", evidence=evidence)
        env = dict(GITHUB_REPOSITORY="qookey109-pixel/crypto-autopilot", GITHUB_REF="refs/heads/main",
                   GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_ID="101",
                   GITHUB_SHA="fixture", PROBE_ROLE="signal", PROBE_MODE="probe")
        with patch.object(sys, "path", [str(DIRECTORY), *sys.path]):
            import hosted_client
            for scenario, attempts in (("initialization", 0), ("invalid_json", 0), ("missing_evidence", 0), ("invalid_timestamp", 0), ("request_build", 0), ("timeout", 1)):
                with self.subTest(scenario=scenario):
                    output = io.StringIO()
                    opener = Mock()
                    opener.open.side_effect = TimeoutError(marker)
                    settings = dict(env, D1_PROBE_CONFIG="" if scenario == "initialization" else json.dumps(config))
                    if scenario == "invalid_json":
                        settings["D1_PROBE_CONFIG"] = marker
                    if scenario in ("missing_evidence", "invalid_timestamp"):
                        altered = dict(evidence)
                        if scenario == "missing_evidence":
                            del altered["checked_at"]
                        else:
                            altered["measured_through"] = marker
                        settings["D1_PROBE_CONFIG"] = json.dumps(dict(config, evidence=altered))
                    with (patch.dict(os.environ, settings, clear=True),
                          patch.object(hosted_client, "build_opener", return_value=opener),
                          patch.object(hosted_client, "Request", wraps=hosted_client.Request) as request,
                          redirect_stdout(output), redirect_stderr(output), self.assertRaises(SystemExit) as stopped):
                        if scenario == "request_build":
                            request.side_effect = ValueError(marker)
                        runpy.run_module("probe", run_name="__main__")
                    self.assertEqual(stopped.exception.code, "D1_PROBE_BLOCKED_OR_UNVERIFIED")
                    self.assertNotIn(marker, output.getvalue())
                    report = json.loads(output.getvalue())
                    expected = {
                        "initialization": "CONFIG_MISSING",
                        "invalid_json": "CONFIG_INVALID_JSON",
                        "missing_evidence": "EVIDENCE_MISSING:checked_at",
                        "invalid_timestamp": "EVIDENCE_TIMESTAMP_INVALID:measured_through",
                    }
                    if scenario in expected:
                        self.assertEqual(report["initialization_reason"], expected[scenario])
                    self.assertEqual(report["d1_api_attempts"], attempts)
                    self.assertEqual(opener.open.call_count, attempts)
                    self.assertEqual(report["last_transport_outcome"], "UNKNOWN" if attempts else "NOT_ATTEMPTED")
