"""Offline deadline and account checks on disposable, file-only Git remotes."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_github_paper_market_pilot_v0_1 as pilot  # noqa: E402


def response(data):
    reply = MagicMock()
    reply.__enter__.return_value = reply
    reply.getcode.return_value = 200
    reply.headers = {}
    reply.read.return_value = json.dumps({"result": True, "data": data}).encode()
    return reply


def quotes(slot, bid="100"):
    return [
        response(dict(updateTime=slot, bids=[[bid, "1"]], asks=[["101", "2"]])),
        response(dict(trades=[dict(symbol=pilot.SYMBOL, timestamp=slot + 100,
                                   tradeId="1", price="100.5", size="1", side="BUY")])),
    ]


class PaperMarketDeadlines(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(folder).resolve()
        self.remote = str(self.root / "fixture.git")
        self.enterContext(patch.dict(os.environ, {"GIT_ALLOW_PROTOCOL": "file"}, clear=True))
        self.enterContext(patch.object(pilot, "REMOTE", self.remote))
        opener = self.enterContext(patch(
            "crypto_autopilot.paper.cloud_pionex_client_v0_1.build_opener"
        ))
        self.send = opener.return_value.open
        pilot.git(self.root, "init", "--bare", "--initial-branch=" + pilot.BRANCH, self.remote)
        self.slot = pilot.SLOTS[0]

    def test_deadline_during_reservation_does_not_publish_a_claim(self):
        now = self.slot + pilot.LATE_MS - 1
        original = pilot.remote_head

        def slow_lookup(root, remote):
            nonlocal now
            result = original(root, remote)
            # The last ownership check before the reservation takes one millisecond.
            if (self.root / "writer" / "claims").exists():
                now = self.slot + pilot.LATE_MS
            return result

        with patch.object(pilot, "remote_head", slow_lookup):
            with self.assertRaisesRegex(ValueError, "Outside authorized windows"):
                pilot.run_slot(self.remote, self.root / "writer", self.slot, "1", clock=lambda: now)
        self.send.assert_not_called()
        self.assertIsNone(original(self.root, self.remote))

    def test_expiry_during_first_request_check_preserves_only_the_reservation(self):
        now = self.slot + pilot.LATE_MS - 1
        original = pilot.remote_head
        published = None

        def slow_lookup(root, remote):
            nonlocal now, published
            result = original(root, remote)
            if published is not None:
                now += 1
            published = result
            return result

        with patch.object(pilot, "remote_head", slow_lookup):
            with self.assertRaisesRegex(ValueError, "Outside authorized windows"):
                pilot.run_slot(self.remote, self.root / "writer", self.slot, "5", clock=lambda: now)
        self.send.assert_not_called()
        self.assertIsNotNone(published)
        self.assertEqual(original(self.root, self.remote), published)

    def test_book_expires_during_second_ownership_check(self):
        now = self.slot + pilot.AGE_MS
        self.send.side_effect = quotes(self.slot)
        original = pilot.remote_head

        def slow_lookup(root, remote):
            nonlocal now
            result = original(root, remote)
            if self.send.call_count == 1:
                now += 1
            return result

        with patch.object(pilot, "remote_head", slow_lookup):
            with self.assertRaisesRegex(ValueError, "stale"):
                pilot.run_slot(self.remote, self.root / "writer", self.slot, "2", clock=lambda: now)
        self.send.assert_called_once()
        pending = original(self.root, self.remote)
        self.assertIsNotNone(pending)
        with self.assertRaises((FileNotFoundError, ValueError)):
            pilot.run_slot(self.remote, self.root / "retry", self.slot, "3", clock=lambda: now)
        self.assertEqual(original(self.root, self.remote), pending)
        self.send.assert_called_once()

    def test_crossed_book_stops_before_trades(self):
        self.send.side_effect = quotes(self.slot, bid="102")
        with self.assertRaisesRegex(ValueError, "Crossed"):
            pilot.capture_market(self.slot, lambda: self.slot + 500, lambda: None)
        self.send.assert_called_once()

    def test_book_expires_while_trades_are_in_flight(self):
        replies = iter(quotes(self.slot))
        now = self.slot + pilot.AGE_MS

        def delayed_reply(*args, **kwargs):
            nonlocal now
            if self.send.call_count == 2:
                now += 1
            return next(replies)

        self.send.side_effect = delayed_reply
        with self.assertRaisesRegex(ValueError, "stale"):
            pilot.run_slot(self.remote, self.root / "writer", self.slot, "4", clock=lambda: now)
        self.assertEqual(self.send.call_count, 2)
        files = pilot.git(self.root, "--git-dir", self.remote, "ls-tree", "-r", "--name-only", "HEAD")
        self.assertEqual(files.stdout.splitlines(), ["README.md", f"claims/{self.slot}.json"])

    def entry(self, name, cron, owner, slot, *extra):
        work = self.root / name
        output = self.root / (name + ".out")
        env = dict(GITHUB_ACTIONS="true", GITHUB_REPOSITORY=pilot.REPO,
                   GITHUB_REF="refs/heads/main", GITHUB_EVENT_NAME="schedule",
                   GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_ID=owner, PILOT_CRON=cron,
                   GITHUB_OUTPUT=str(output))
        log = io.StringIO()
        with (
            patch.dict(os.environ, env),
            patch.object(sys, "argv", ["pilot", "--work", str(work), *extra]),
            patch.object(pilot.time, "time_ns", return_value=(slot + 60_000) * 1_000_000),
            redirect_stdout(log),
        ):
            pilot.main()
        return json.loads(log.getvalue()), output.read_text().splitlines()

    def test_two_synthetic_entries_at_age_limit_recover_the_same_cash_account(self):
        first = None
        for seq, (cron, slot) in enumerate(pilot.WINDOWS.items(), 1):
            owner = str(800 + seq)
            self.send.side_effect = quotes(slot)
            observed, outputs = self.entry(f"observe{seq}", cron, owner, slot)
            commit = pilot.remote_head(self.root, self.remote)
            self.assertEqual(observed["commit"], commit)
            self.assertEqual(observed["status"], "NO_TRADE_NO_ELIGIBLE_STRATEGY")
            self.assertEqual((observed["provider_calls"], observed["remote_writes"]), (2, 2))
            self.assertEqual(outputs, [f"commit={commit}", f"slot={slot}"])
            self.assertEqual(self.send.call_count, 2 * seq)
            verified, outputs = self.entry(f"verify{seq}", cron, owner, slot,
                                           "--expected", commit, "--slot", str(slot))
            self.assertEqual(verified, dict(status="REMOTE_ACCOUNT_VERIFIED", commit=commit,
                                             slot_ms=slot, sequence=seq, cash_usd=10000,
                                             provider_calls=0, remote_writes=0))
            self.assertEqual(outputs, ["verified_cash=10000", f"commit={commit}", f"slot={slot}"])
            self.assertEqual(self.send.call_count, 2 * seq)
            self.assertEqual(pilot.remote_head(self.root, self.remote), commit)
            work = self.root / f"verify{seq}"
            head, step = pilot.audit(work)
            self.assertEqual(head["sequence"], seq)
            account = step["tick_report"]["next_state"]["checkpoint_report"]["account_snapshot"]
            self.assertEqual((account["cash_usd"], account["open_position_count"],
                              account["closed_position_count"]), (10000, 0, 0))
            if first is None:
                first = head
            else:
                self.assertEqual((head["run_id"], step["previous_step_id"]),
                                 (first["run_id"], first["step_id"]))
                for folder in ("claims", "observations"):
                    path = Path(folder, f"{self.slot}.json")
                    self.assertEqual((work / path).read_bytes(),
                                     (self.root / "verify1" / path).read_bytes())
        print("PAPER_MARKET_SYNTHETIC file_only=true mocked_requests=4 "
              "fresh_readbacks=2 sequence=1,2 cash_usd=10000 positions=0 decision=NO_TRADE")
