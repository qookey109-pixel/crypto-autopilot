"""Hosted fixture: actual pilot orchestration against disposable Git remotes."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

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
