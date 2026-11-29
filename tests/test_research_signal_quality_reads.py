"""Exercise the real SDK signer and retry loop with a synthetic HTTP transport."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from botocore.awsrequest import AWSResponse
from botocore.httpsession import URLLib3Session

from crypto_autopilot.research.signal_quality import ResearchSignalQualityError
from crypto_autopilot.research.signal_quality_reads import QualityReadAttempts
from crypto_autopilot.storage.r2 import R2Store
from scripts import check_research_signal_quality as runner


NS = "research/signal-layer/v0-2"
LATEST = NS + "/latest.json"
BASE = NS + "/runs/run=github-123-1/"


class QualityReadAttemptsTests(unittest.TestCase):
    def test_sdk_sends_only_the_three_expected_objects(self):
        store = R2Store(account_id="fixture", bucket="bucket", access_key_id="test", secret_access_key="test")
        meter = QualityReadAttempts(endpoint=store.endpoint_url, bucket=store.bucket, namespace=NS)
        store.client.meta.events.register("before-send.s3", meter.before_send)
        def reply(request):
            return AWSResponse(request.url, 200, {"content-length": "1"}, io.BytesIO(b"x"))

        with patch.object(URLLib3Session, "send", side_effect=reply) as transport:
            for key in (LATEST, BASE + "manifest.json", BASE + "signals.json"):
                self.assertEqual(store.get_bytes_if_exists(key), b"x")
            with self.assertRaises(ResearchSignalQualityError):
                store.get_bytes_if_exists(LATEST)
            self.assertEqual(transport.call_count, 3)
            self.assertEqual(meter.sends, 3)

    def test_retry_is_blocked_and_recorded_on_the_cli_path(self):
        def unavailable(request):
            body = b"<Error><Code>SlowDown</Code></Error>"
            return AWSResponse(request.url, 503, {}, SimpleNamespace(stream=lambda: iter([body])))

        env = {"CLOUDFLARE_ACCOUNT_ID": "fixture", "R2_BUCKET_NAME": "bucket",
               "R2_ACCESS_KEY_ID": "test", "R2_SECRET_ACCESS_KEY": "test",
               "AWS_MAX_ATTEMPTS": "3", "AWS_RETRY_MODE": "standard"}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"
            with (patch.dict(os.environ, env, clear=True), patch.object(sys, "argv", ["quality", "--output", str(path)]),
                  patch.object(URLLib3Session, "send", side_effect=unavailable) as transport):
                self.assertEqual(runner.main(), 2)
            report = json.loads(path.read_text())
            self.assertEqual(report["status"], "ALERT")
            self.assertEqual(report["decision"], "EVALUATION_FAILED")
            self.assertEqual(report["r2_admitted_get_attempts"], 1)
            self.assertEqual(transport.call_count, 1)

    def test_denied_scope_never_reaches_transport(self):
        endpoint = "https://fixture.r2.cloudflarestorage.com"
        for operation, method, url in (
            ("ListObjectsV2", "GET", endpoint + "/bucket"),
            ("PutObject", "PUT", endpoint + "/bucket/" + LATEST),
            ("GetObject", "GET", endpoint + "/other/" + LATEST),
            ("GetObject", "GET", endpoint + "/bucket/" + BASE + "signals.json"),
            ("GetObject", "GET", endpoint + "/bucket/" + LATEST + "?versionId=old"),
        ):
            with self.subTest(operation=operation, url=url):
                meter = QualityReadAttempts(endpoint=endpoint, bucket="bucket", namespace=NS)
                with self.assertRaises(ResearchSignalQualityError):
                    meter.before_send(event_name="before-send.s3." + operation, request=SimpleNamespace(method=method, url=url))
                self.assertEqual(meter.sends, 0)
                self.assertTrue(meter.blocked)
