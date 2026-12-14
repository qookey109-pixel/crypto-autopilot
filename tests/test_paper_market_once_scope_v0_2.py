"""Verify the prepared one-time scope without dispatch or provider access."""
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PaperOnceScope(unittest.TestCase):
    def test_prepared_scope_is_bound_and_disabled(self):
        raw = (ROOT / "config/github_paper_market_once_v0_2.json").read_bytes()
        receipt = json.loads((ROOT / "research/receipts/2026-12-14-github-paper-market-once-v0-2-prepared.json").read_bytes())
        digest = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False)
        self.assertEqual(digest.hexdigest(), receipt["config_git_blob_sha"])
        scope = json.loads(raw)
        self.assertIs(scope["execution_enabled"], False)
        self.assertIsNone(scope["revision"])
        self.assertIsNone(scope["expires_at_utc"])
        self.assertIs(receipt["provider_access_authorized"], False)
        self.assertIs(receipt["workflow_enabled"], False)
        self.assertEqual(scope["requests_per_round"], ["depth", "trades"])
        self.assertEqual(scope["max_runs"] * scope["rounds"] * len(scope["requests_per_round"]), 4)
        self.assertEqual(scope["max_total_public_requests"], 4)
        self.assertEqual(scope["maximum_market_age_ms"], 60000)
        self.assertEqual(scope["initial_virtual_equity_usd"], 10000)
        self.assertEqual(scope["max_fills"], 0)
        self.assertEqual(scope["decision"], "NO_TRADE")
        self.assertIs(scope["require_first_verified_before_second"], True)
        old = json.loads((ROOT / "config/github_paper_market_pilot_v0_1.json").read_bytes())
        self.assertNotEqual(scope["branch"], old["branch"])
        self.assertIn("schedule", scope["deny"])
        self.assertIn("retry", scope["deny"])
