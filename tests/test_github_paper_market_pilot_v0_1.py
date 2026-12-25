"""Hosted fixture: actual pilot orchestration against disposable Git remotes."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_github_paper_market_pilot_v0_1 as pilot  # noqa: E402
from run_github_paper_market_pilot_v0_1 import (  # noqa: E402
    BRANCH,
    SLOTS,
    check_observation,
    git,
    readback,
    remote_head,
    run_slot,
)


def quote(slot, clock, before_send):
    before_send()
    before_send()
    now = clock()
    return {"provider": "PIONEX_PUBLIC", "symbol": "BTC_USDT_PERP",
            "slot_ms": slot, "captured_at_ms": now, "book_time_ms": now - 100,
            "trade_time_ms": now - 200, "bid": 100.0, "ask": 101.0,
            "trade_price": 100.5, "provider_calls": 2}


def denied(*args):
    raise AssertionError("No provider access expected")


class MarketPilotTests(unittest.TestCase):
    def test_two_slots_and_independent_readback(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            remote = str(root / "remote.git")
            git(root, "init", "--bare", "--initial-branch=" + BRANCH, remote)
            for i, slot in enumerate(SLOTS):
                result = run_slot(remote, root / f"w{i}", slot, str(i + 1),
                                  clock=lambda: slot + 1000, capture=quote)
                self.assertEqual(result["status"], "NO_TRADE_NO_ELIGIBLE_STRATEGY")
                self.assertEqual(result["sequence"], i + 1)
                self.assertEqual(result["provider_calls"], 2)
                self.assertEqual(result["remote_writes"], 2)
                verified = readback(remote, root / f"r{i}", result["commit"], slot)
                self.assertEqual(verified["remote_writes"], 0)
                self.assertEqual(verified["cash_usd"], 10000)
                replay = run_slot(remote, root / f"p{i}", slot, "99",
                                  clock=lambda: slot + 1000, capture=denied)
                self.assertEqual(replay["status"], "REPLAY_NO_CHANGE")
                self.assertEqual(replay["commit"], result["commit"])
                self.assertEqual(replay["provider_calls"], 0)

    def test_restart_after_lost_final_push_reply(self):
        """A durable write with a missing acknowledgement is already complete."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            remote = str(root / "remote.git")
            git(root, "init", "--bare", "--initial-branch=" + BRANCH, remote)
            slot = SLOTS[0]
            original_push = pilot.push

            def drop_reply(work, target, expected):
                commit = original_push(work, target, expected)
                if expected is not None:  # Only the observation, after the claim.
                    raise TimeoutError("lost final acknowledgement")
                return commit

            with patch.object(pilot, "push", drop_reply):
                with self.assertRaisesRegex(TimeoutError, "lost final acknowledgement"):
                    run_slot(remote, root / "first", slot, "1",
                             clock=lambda: slot + 1000, capture=quote)

            durable = remote_head(root, remote)
            self.assertEqual(durable, git(root / "first", "rev-parse", "HEAD").stdout.strip())
            # A new interpreter knows only the remote and the original slot.
            restart = """
import json
import sys
from pathlib import Path
sys.path[:0] = ["scripts", "src"]
from run_github_paper_market_pilot_v0_1 import run_slot

def deny_capture(*args):
    raise AssertionError("A replay must never fetch a quote")

slot = int(sys.argv[3])
result = run_slot(sys.argv[1], Path(sys.argv[2]), slot, "2",
                  clock=lambda: slot + 1000, capture=deny_capture)
print(json.dumps(result))
"""
            proc = subprocess.run(
                [sys.executable, "-c", restart, remote, str(root / "retry"), str(slot)],
                cwd=ROOT, check=True, stdout=subprocess.PIPE, text=True, timeout=60,
            )
            self.assertEqual(json.loads(proc.stdout), {
                "status": "REPLAY_NO_CHANGE", "commit": durable, "slot_ms": slot,
                "provider_calls": 0, "remote_writes": 0,
            })
            # Reconcile an independent clone, then inspect its persisted event.
            reader = root / "reader"
            receipt = readback(remote, reader, durable, slot)
            self.assertEqual(receipt["status"], "REMOTE_ACCOUNT_VERIFIED")
            self.assertEqual((receipt["sequence"], receipt["cash_usd"]), (1, 10000))
            self.assertEqual((receipt["provider_calls"], receipt["remote_writes"]), (0, 0))
            events = list((reader / "observations").glob("*.json"))
            self.assertEqual([p.name for p in events], [f"{slot}.json"])
            self.assertEqual(json.loads(events[0].read_text())["job_run_id"], "1")
            self.assertEqual(remote_head(root, remote), durable)

            # The retry did not acquire ownership. Only a fresh owner may take slot 2.
            second = SLOTS[1]
            with self.assertRaisesRegex(ValueError, "Duplicate slot owner"):
                run_slot(remote, root / "invalid", second, "1",
                         clock=lambda: second + 1000, capture=denied)
            self.assertEqual(remote_head(root, remote), durable)
            fresh = run_slot(remote, root / "next", second, "2",
                             clock=lambda: second + 1000, capture=quote)
            verified = readback(remote, root / "next-reader", fresh["commit"], second)
            self.assertEqual((verified["sequence"], verified["cash_usd"]), (2, 10000))
            self.assertEqual((verified["provider_calls"], verified["remote_writes"]), (0, 0))
            copied = root / "next-reader" / "observations"
            self.assertEqual((copied / events[0].name).read_bytes(), events[0].read_bytes())
            self.assertEqual(json.loads((copied / f"{second}.json").read_text())["job_run_id"], "2")

    def test_pending_claim_blocks_retry_and_next_slot(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            remote = str(root / "remote.git")
            git(root, "init", "--bare", "--initial-branch=" + BRANCH, remote)

            def fail(slot, clock, before_send):
                before_send()
                raise ValueError("transport failure")

            with self.assertRaisesRegex(ValueError, "transport failure"):
                run_slot(remote, root / "one", SLOTS[0], "1",
                         clock=lambda: SLOTS[0] + 1000, capture=fail)
            head = remote_head(root, remote)
            for i, slot in enumerate(SLOTS):
                with self.assertRaises((OSError, ValueError)):
                    run_slot(remote, root / f"blocked{i}", slot, "2",
                             clock=lambda: slot + 1000, capture=denied)
                self.assertEqual(remote_head(root, remote), head)

    def test_policy_window_and_market_age(self):
        config = json.loads((ROOT / "config/github_paper_market_pilot_v0_1.json").read_text())
        self.assertEqual(config["nominal_slots_ms"], list(SLOTS))
        self.assertEqual(config["branch"], BRANCH)
        slot = SLOTS[0]
        row = quote(slot, lambda: slot + 1000, lambda: None)
        check_observation(row, slot)
        for update in ({"book_time_ms": slot - 60_001}, {"trade_time_ms": slot + 1001},
                       {"bid": 102}, {"trade_price": float("nan")}, {"provider_calls": 3},
                       {"captured_at_ms": slot + 1_800_000}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                check_observation({**row, **update}, slot)

    def test_pilot_uses_exact_public_requests_after_durable_claim(self):
        slot = SLOTS[0]
        calls = []

        def open_fixture(req, timeout):
            url = urlsplit(req.full_url)
            self.assertEqual((req.get_method(), url.scheme, url.netloc),
                             ("GET", "https", "api.pionex.com"))
            self.assertIsNone(req.get_header("Authorization"))
            self.assertIsNotNone(remote_head(root, remote))
            calls.append((url.path, parse_qs(url.query)))
            if url.path == "/api/v1/market/depth":
                data = dict(updateTime=slot, bids=[["100", "1"]], asks=[["101", "2"]])
            else:
                data = dict(trades=[dict(symbol="BTC_USDT_PERP", timestamp=slot + 100,
                                         tradeId="1", price="100.5", size="1", side="BUY")])
            response = MagicMock()
            response.__enter__.return_value = response
            response.getcode.return_value = 200
            response.headers = {}
            response.read.return_value = json.dumps({"result": True, "data": data}).encode()
            return response

        with tempfile.TemporaryDirectory() as folder, patch(
            "crypto_autopilot.paper.cloud_pionex_client_v0_1.build_opener"
        ) as opener:
            root = Path(folder).resolve()
            remote = str(root / "remote.git")
            git(root, "init", "--bare", "--initial-branch=" + BRANCH, remote)
            opener.return_value.open.side_effect = open_fixture
            result = run_slot(remote, root / "first", slot, "7", clock=lambda: slot + 1000)
            self.assertEqual(result["status"], "NO_TRADE_NO_ELIGIBLE_STRATEGY")
            self.assertEqual(readback(remote, root / "verify", result["commit"], slot)["cash_usd"], 10000)
            self.assertEqual(calls, [
                ("/api/v1/market/depth", {"symbol": ["BTC_USDT_PERP"], "limit": ["20"]}),
                ("/api/v1/market/trades", {"symbol": ["BTC_USDT_PERP"], "limit": ["100"]}),
            ])

    def test_window_expiring_during_claim_check_denies_first_request(self):
        with tempfile.TemporaryDirectory() as folder, patch(
            "crypto_autopilot.paper.cloud_pionex_client_v0_1.build_opener"
        ) as opener:
            root = Path(folder).resolve()
            remote = str(root / "remote.git")
            git(root, "init", "--bare", "--initial-branch=" + BRANCH, remote)
            slot = SLOTS[0]
            ticks = iter([slot, slot + 1_799_999, slot + 1_800_000])
            with self.assertRaisesRegex(ValueError, "Outside authorized windows"):
                run_slot(remote, root / "first", slot, "7", clock=lambda: next(ticks))
            opener.assert_not_called()

    def test_hosted_entry_rejects_late_first_even_during_second_slot(self):
        env = dict(GITHUB_ACTIONS="true", GITHUB_REPOSITORY=pilot.REPO, GITHUB_REF="refs/heads/main",
                   GITHUB_EVENT_NAME="schedule", GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_ID="912",
                   PILOT_CRON="32 2 13 12 *")
        for now in (SLOTS[0] + 1_800_000, SLOTS[1], SLOTS[1] + 1_800_000):
            with self.subTest(now=now), patch.dict(os.environ, env, clear=True), \
                    patch.object(sys, "argv", ["pilot", "--work", "unused"]), \
                    patch.object(pilot, "clock_ms", return_value=now), \
                    patch.object(pilot, "run_slot", side_effect=AssertionError("late run dispatched")) as run:
                with self.assertRaisesRegex(ValueError, "MISSED"):
                    pilot.main()
                run.assert_not_called()

    def test_main_reopens_only_this_attempt_and_emits_cash_after_verification(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            remote = str(root / "remote.git")
            git(root, "init", "--bare", "--initial-branch=" + BRANCH, remote)
            env = dict(GITHUB_ACTIONS="true", GITHUB_REPOSITORY=pilot.REPO,
                       GITHUB_REF="refs/heads/main", GITHUB_EVENT_NAME="schedule",
                       GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_ID="815", PILOT_CRON="32 2 13 12 *",
                       GITHUB_OUTPUT=str(root / "output"))
            slot = SLOTS[0]
            result = run_slot(remote, root / "seed", slot, "815", clock=lambda: slot + 1000, capture=quote)
            for attempt in ("816", "815"):
                env["GITHUB_RUN_ID"] = attempt
                argv = ["pilot", "--work", str(root / attempt), "--slot", str(slot),
                        "--expected", result["commit"]]
                with patch.dict(os.environ, env, clear=True), patch.object(pilot, "REMOTE", remote), \
                        patch.object(sys, "argv", argv):
                    if attempt != "815":
                        with self.assertRaisesRegex(ValueError, "not bound"):
                            pilot.main()
                        self.assertFalse((root / "output").exists())
                    else:
                        pilot.main()
                        self.assertIn("verified_cash=10000", (root / "output").read_text().splitlines())
                self.assertEqual(remote_head(root, remote), result["commit"])
