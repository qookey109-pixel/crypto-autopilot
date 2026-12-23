"""Recurring Paper cycles against disposable Git remotes. No network access."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_github_paper_continuous_v0_1 as paper  # noqa: E402

from crypto_autopilot.models import BookTicker, Candle, MarketTicker  # noqa: E402
from crypto_autopilot.exchanges.pionex_usdt_pairs import load_pair_rules  # noqa: E402
from crypto_autopilot.paper.cloud_pionex_client_v0_1 import (  # noqa: E402
    CloudPaperTransportBlocked,
)

HOUR_MS = 3_600_000
START = int(datetime(2026, 12, 22, 8, 7, 5, tzinfo=UTC).timestamp() * 1000)
SYMBOL = "BTC_USDT_PERP"
REGISTRY = {**json.loads((ROOT / paper.REGISTRY).read_text(encoding="utf-8")),
            "status": "EMPTY_NO_ELIGIBLE_STRATEGIES", "strategies": []}
PAIRS = load_pair_rules(ROOT)
PROVENANCE = {"main_sha": "a" * 40, "github_run_id": "1", "trigger": "schedule"}


class Market:
    """Synthetic public market whose books are stamped when they are read."""

    def __init__(self, now: int) -> None:
        self.now = now

    def list_perpetual_bases(self):
        return {SYMBOL: "BTC"}

    def list_perpetual_tickers(self):
        return [MarketTicker(symbol=SYMBOL, close=340, base_volume=1000,
                             quote_amount=1_000_000, trade_count=100)]

    def list_perpetual_book_tickers(self):
        return [BookTicker(symbol=SYMBOL, bid_price=340, bid_size=10, ask_price=340.1,
                           ask_size=10, timestamp_ms=self.now)]

    def get_klines(self, symbol, interval, *, limit, end_time_ms):
        end = self.now // HOUR_MS * HOUR_MS
        return [Candle(time_ms=end - (240 - i) * HOUR_MS, open=100 + i, high=102 + i,
                       low=99 + i, close=101 + i, volume=1000) for i in range(240)]


class DeniedMarket:
    def __getattr__(self, name):
        raise AssertionError("No provider access expected")


class ContinuousPaperTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.remote = str(self.root / "remote.git")
        self.count = 0
        paper.git(self.root, "init", "--bare", "--initial-branch=" + paper.BRANCH, self.remote)

    def work(self) -> Path:
        self.count += 1
        return self.root / f"work{self.count}"

    def cycle(self, now: int, client: object | None = None, registry: dict = REGISTRY) -> dict:
        def no_sleep(seconds: float) -> None:
            raise AssertionError("Unexpected wait")

        return paper.run_cycle(
            self.remote, self.work(), client=client or Market(now), registry=registry,
            pairs=PAIRS, provenance=PROVENANCE, clock=lambda: now, sleep=no_sleep,
        )

    def head(self) -> str | None:
        return paper.remote_head(self.root, self.remote)

    def report(self, commit: str, slot: str) -> dict:
        work = self.work()
        paper.clone(self.remote, work, commit)
        return paper.committed_report(paper.ledger(work), slot)

    def test_account_continues_after_a_late_wake_up_without_backfill(self) -> None:
        first = self.cycle(START)
        late = START + 14 * HOUR_MS + 45 * 60_000
        second = self.cycle(late)
        self.assertEqual([first["sequence"], second["sequence"]], [1, 2])
        self.assertEqual([first["decision"], second["decision"]], ["NO_TRADE", "NO_TRADE"])
        self.assertEqual(first["slots_without_a_run"], 0)
        self.assertEqual(second["slots_without_a_run"], 58)
        self.assertEqual(self.head(), second["commit"])

        verified = paper.verify_cycle(self.remote, self.work(), second["commit"],
                                      registry=REGISTRY, clock=lambda: late + 60_000)
        self.assertEqual(verified["status"], "REMOTE_ACCOUNT_VERIFIED")
        self.assertEqual((verified["sequence"], verified["cash_usd"]), (2, 10_000))

    def test_every_decision_keeps_its_evidence(self) -> None:
        result = self.cycle(START)
        report = self.report(result["commit"], result["slot"])
        self.assertIn("NO_ELIGIBLE_STRATEGY", report["reason_codes"])
        market = report["market"]
        self.assertEqual(market["market_status"], "CAPTURED")
        self.assertEqual(market["market_evidence"][SYMBOL]["bar_count"], 240)
        self.assertEqual([row["symbol"] for row in market["decision_trace"]], [SYMBOL])
        self.assertEqual(market["execution_selection_status"], "NO_CANDIDATES")
        self.assertEqual(market["provider_requests_performed"], 4)
        self.assertEqual(result["market_context"], "OFF")
        self.assertNotIn("daily_context", market)
        self.assertEqual(market["position_price_evidence"], [])
        self.assertEqual(market["account_risk"]["drawdown_fraction"], 0)
        self.assertFalse(market["account_risk"]["new_entries_stopped"])
        evidence = market["run_evidence"]
        self.assertEqual(evidence["main_sha"], "a" * 40)
        self.assertEqual(evidence["strategy_registry_sha256"], paper.file_sha256(paper.REGISTRY))

    def test_repeated_wake_up_in_one_slot_changes_nothing(self) -> None:
        commit = self.cycle(START)["commit"]
        again = self.cycle(START + 60_000, DeniedMarket())
        self.assertEqual(again["status"], "SLOT_ALREADY_RECORDED")
        self.assertNotIn("commit", again)
        self.assertEqual(self.head(), commit)

    def test_market_failure_is_recorded_and_the_account_recovers(self) -> None:
        class Down(Market):
            def list_perpetual_tickers(self):
                raise CloudPaperTransportBlocked("PIONEX_REQUEST_FAILED")

        class Malformed(Market):
            def get_klines(self, *args, **kwargs):
                raise ValueError("could not convert: private provider text")

        failed = self.cycle(START, Down(START))
        self.assertEqual(failed["decision"], "REVIEW_REQUIRED")
        self.assertEqual(failed["market_failure"], "PIONEX_REQUEST_FAILED")
        self.assertEqual(failed["provider_requests"], 2)
        later = START + 2 * HOUR_MS
        self.assertEqual(self.cycle(later, Malformed(later))["market_failure"],
                         "MARKET_DATA_INVALID")
        final = self.cycle(START + 4 * HOUR_MS)
        self.assertEqual((final["sequence"], final["decision"]), (3, "NO_TRADE"))

    def test_crash_before_publication_leaves_no_claim(self) -> None:
        class Crash(Market):
            def get_klines(self, *args, **kwargs):
                raise MemoryError

        with self.assertRaises(MemoryError):
            self.cycle(START, Crash(START))
        self.assertIsNone(self.head())
        self.assertEqual(self.cycle(START + 60_000)["sequence"], 1)

    def test_competing_writer_wins_once(self) -> None:
        self.cycle(START)
        later = START + 2 * HOUR_MS
        case = self

        class Rival(Market):
            commit = None

            def get_klines(self, *args, **kwargs):
                if self.commit is None:
                    Rival.commit = case.cycle(later)["commit"]
                return super().get_klines(*args, **kwargs)

        with self.assertRaisesRegex(ValueError, "Competing Paper writer"):
            self.cycle(later, Rival(later))
        self.assertEqual(self.head(), Rival.commit)

    def test_edited_evidence_is_rejected(self) -> None:
        result = self.cycle(START)
        work = self.work()
        paper.clone(self.remote, work, result["commit"])
        report = next((work / "ledger/cloud-report").iterdir())
        report.write_text(report.read_text().replace("NO_TRADE", "COMMITTED"))
        paper.git(work, "-c", "user.name=x", "-c", "user.email=x@example.invalid",
                  "commit", "-am", "edit")
        paper.git(work, "push", self.remote, "HEAD:" + paper.REF)
        with self.assertRaises(ValueError):
            paper.verify_cycle(self.remote, self.work(), self.head(), registry=REGISTRY,
                               clock=lambda: START)
        with self.assertRaises(ValueError):
            self.cycle(START + 2 * HOUR_MS)

    def test_deleted_evidence_is_rejected(self) -> None:
        self.cycle(START)
        second = self.cycle(START + 2 * HOUR_MS)
        work = self.work()
        paper.clone(self.remote, work, second["commit"])
        paper.git(work, "rm", "README.md")
        paper.git(work, "-c", "user.name=x", "-c", "user.email=x@example.invalid",
                  "commit", "-m", "delete")
        with self.assertRaisesRegex(ValueError, "append-only"):
            paper.check_additions(work, 2)

    def test_registered_strategy_stops_before_any_access(self) -> None:
        registry = {**REGISTRY, "status": "QUALIFIED_PAPER_STRATEGIES_AVAILABLE",
                    "strategies": [{"strategy_id": "unreviewed"}]}
        with self.assertRaises(ValueError):
            self.cycle(START, DeniedMarket(), registry)
        self.assertIsNone(self.head())

    def test_one_cycle_in_each_two_hour_window(self) -> None:
        commit = self.cycle(START)["commit"]  # 08:07 UTC
        blocked = self.cycle(START + 105 * 60_000, DeniedMarket())  # 09:52, the last slot
        self.assertEqual(blocked["status"], "WINDOW_ALREADY_RECORDED")
        self.assertNotIn("commit", blocked)
        self.assertEqual(self.head(), commit)
        self.assertEqual(self.cycle(START + 120 * 60_000)["sequence"], 2)

    def test_wake_up_too_late_for_a_slot_waits_for_the_next(self) -> None:
        slot = paper.scheduled_at(START)
        self.assertEqual(paper.wait_ms(slot), 0)
        self.assertEqual(paper.wait_ms(slot + 480_000), 0)
        self.assertEqual(paper.wait_ms(slot + 480_001), 419_999)
        now = [slot + 700_000]
        result = paper.run_cycle(
            self.remote, self.work(), client=Market(slot + 900_000), registry=REGISTRY,
            pairs=PAIRS, provenance=PROVENANCE, clock=lambda: now[0],
            sleep=lambda seconds: now.__setitem__(0, now[0] + round(seconds * 1000)),
        )
        self.assertEqual(result["slot"], paper.slot_id(slot + 900_000))


class AuthorityTests(unittest.TestCase):
    ENV = {
        "GITHUB_REPOSITORY": paper.REPO, "GITHUB_REF": paper.MAIN, "GITHUB_ACTIONS": "true",
        "GITHUB_REF_PROTECTED": "true", "RUNNER_ENVIRONMENT": "github-hosted",
        "GITHUB_RUN_ATTEMPT": "1", "GITHUB_JOB": "observe", "GITHUB_EVENT_NAME": "schedule",
        "GITHUB_WORKFLOW_REF": f"{paper.REPO}/{paper.WORKFLOW}@{paper.MAIN}",
        "GITHUB_SHA": "a" * 40, "GITHUB_RUN_ID": "123",
    }

    def test_switch_off_stops_before_any_access(self) -> None:
        denied = AssertionError("No access expected")
        with patch.object(paper, "load_scope", return_value=(False, False)), \
                patch.object(paper, "git", side_effect=denied), \
                patch.object(paper, "authorize", side_effect=denied), \
                patch.object(sys, "argv", ["paper", "observe"]), \
                redirect_stdout(io.StringIO()) as output:
            paper.main()
        self.assertEqual(json.loads(output.getvalue()),
                         {"status": "DISABLED", "provider_requests": 0, "remote_writes": 0})

    def test_approved_workflow_can_only_write_the_paper_branch_from_one_job(self) -> None:
        self.assertEqual(paper.load_scope(), (True, True))
        workflow = (ROOT / paper.WORKFLOW).read_text(encoding="utf-8")
        self.assertIn('- cron: "37 */2 * * *"', workflow)
        self.assertIn("\npermissions: {}\n", workflow)
        self.assertEqual(workflow.count("contents: write"), 1)
        self.assertEqual(workflow.count("persist-credentials: false"), 2)
        for denied in ("secrets.", "pull_request", "actions: write"):
            self.assertNotIn(denied, workflow)

    def test_scope_cannot_be_widened_in_configuration(self) -> None:
        shipped = json.loads((ROOT / paper.CONFIG).read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scope.json"
            for change in ({"max_provider_requests_per_cycle": 9}, {"deny": []},
                           {"extra": True}, {"execution_enabled": 1},
                           {"execution_enabled": False}, {"market_context_enabled": None},
                           {"max_context_requests_per_cycle": {"pionex": 24, "coinmetrics": 1}}):
                path.write_text(json.dumps({**shipped, **change}))
                with self.subTest(change=change), self.assertRaises(ValueError):
                    paper.load_scope(path)
            path.write_text(json.dumps(
                {**shipped, "execution_enabled": False,
                 "status": "PREPARED_OWNER_APPROVAL_REQUIRED"}))
            self.assertEqual(paper.load_scope(path), (False, True))
            path.write_text(json.dumps({**shipped, "market_context_enabled": False}))
            self.assertEqual(paper.load_scope(path), (True, False))

    def test_only_known_starters_on_protected_main_can_run(self) -> None:
        self.assertEqual(paper.authorize("observe", self.ENV, "a" * 40)["trigger"], "schedule")
        owner = {"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_ACTOR": "qookey109-pixel"}
        workflow = {**owner, "GITHUB_ACTOR": "github-actions[bot]"}
        for starter in (owner, workflow):
            paper.authorize("observe", {**self.ENV, **starter}, "a" * 40)
        for change in (
            {"GITHUB_REF": "refs/heads/other"}, {"GITHUB_REF_PROTECTED": "false"},
            {"GITHUB_RUN_ATTEMPT": "2"}, {"GITHUB_JOB": "verify"},
            {"GITHUB_EVENT_NAME": "pull_request"}, {"GITHUB_REPOSITORY": "fork/repo"},
            {**owner, "GITHUB_ACTOR": "someone"}, {"GITHUB_SHA": "b" * 40},
            {**workflow, "GITHUB_REF": "refs/heads/other"},
            {**workflow, "GITHUB_EVENT_NAME": "push"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                paper.authorize("observe", {**self.ENV, **change}, "a" * 40)


if __name__ == "__main__":
    unittest.main()
