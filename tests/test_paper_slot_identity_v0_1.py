"""Check slot ownership on a disposable Git remote with synthetic quotes only."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_github_paper_market_pilot_v0_1 as pilot  # noqa: E402


def quote(slot, clock, before_send):
    before_send()
    before_send()
    now = clock()
    return {"provider": "PIONEX_PUBLIC", "symbol": pilot.SYMBOL,
            "slot_ms": slot, "captured_at_ms": now, "book_time_ms": now - 100,
            "trade_time_ms": now - 200, "bid": 100, "ask": 101,
            "trade_price": 100.5, "provider_calls": 2}


class SlotOwnerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.remote = str(self.root / "remote.git")
        pilot.git(self.root, "init", "--bare", "--initial-branch=" + pilot.BRANCH, self.remote)
        self.first, self.second = pilot.SLOTS
        self.seed = self.observe("first", self.first, "501")

    def observe(self, name, slot, owner, capture=quote):
        return pilot.run_slot(self.remote, self.root / name, slot, owner,
                              clock=lambda: slot + 1000, capture=capture)

    def test_reuse_stops_before_claim_or_capture(self):
        capture = Mock(wraps=quote)
        with self.assertRaisesRegex(ValueError, "Duplicate slot owner"):
            self.observe("reuse", self.second, "501", capture)
        capture.assert_not_called()
        self.assertEqual(pilot.remote_head(self.root, self.remote), self.seed["commit"])
        replay = self.observe("replay", self.first, "501", capture)
        self.assertEqual(replay["status"], "REPLAY_NO_CHANGE")
        self.assertEqual((replay["remote_writes"], replay["provider_calls"]), (0, 0))
        capture.assert_not_called()
        self.assertEqual(self.observe("valid", self.second, "502")["sequence"], 2)

    def test_malformed_owner_stops_before_remote_access(self):
        for bad in ("0", "0501", "１２３", "²"):
            with self.subTest(owner=bad), patch.object(pilot, "remote_head") as head:
                head.side_effect = AssertionError("Unexpected remote lookup")
                with self.assertRaisesRegex(ValueError, "identity"):
                    self.observe("invalid", self.second, bad)
                head.assert_not_called()

    def test_readback_rejects_duplicate_even_when_each_claim_matches_its_observation(self):
        result = self.observe("second", self.second, "502")
        good = pilot.readback(self.remote, self.root / "reader", result["commit"], self.second)
        self.assertEqual((good["status"], good["sequence"], good["cash_usd"]),
                         ("REMOTE_ACCOUNT_VERIFIED", 2, 10000))
        writer = self.root / "second"
        for folder in ("claims", "observations"):
            path = writer / folder / f"{self.first}.json"
            row = json.loads(path.read_text())
            row["job_run_id"] = "502"
            path.write_text(json.dumps(row, sort_keys=True) + "\n")
        pilot.git(writer, "commit", "-am", "Synthetic duplicate owner")
        changed = pilot.push(writer, self.remote, result["commit"])
        with self.assertRaisesRegex(ValueError, "Duplicate slot owner"):
            pilot.readback(self.remote, self.root / "changed", changed, self.second)
        self.assertEqual(pilot.remote_head(self.root, self.remote), changed)
