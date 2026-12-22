"""The whole Shadow stage with a made-up strategy that exists only in this file."""
from __future__ import annotations

import hashlib
import json
import math
import sys
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_strategy_shadow_validation_v0_1 as runner  # noqa: E402
import test_paper_risk_entries_v0_1 as paper  # noqa: E402
from test_shadow_original_zip_audit_v0_1 import fixture as archive_fixture  # noqa: E402

from crypto_autopilot.backtest import FundingPoint  # noqa: E402
from crypto_autopilot.paper import qualified_entries_v0_1 as entries  # noqa: E402
from crypto_autopilot.research import strategy_shadow_v0_1 as shadow  # noqa: E402

HOUR_MS, DAY_MS = shadow.HOUR_MS, shadow.DAY_MS
START = 20_800 * DAY_MS
STRATEGY = "synthetic-dip"
SYMBOLS = ["BTC_USDT_PERP", "ETH_USDT_PERP", "SOL_USDT_PERP"]
CONTRACT = json.loads((ROOT / shadow.CONTRACT).read_text(encoding="utf-8"))
RISK = runner.risk_from_config(json.loads((ROOT / "config/strategy_v0_1.json").read_text()))
DAYS = CONTRACT["clock"]["window_days"]
REGISTERED, EARLIER = "b" * 40, "a" * 40


def price(hour: int) -> float:
    """A two-day wave, so buying below the average always recovers."""
    return 100 + 5 * math.sin(2 * math.pi * hour / 48)


@lru_cache(maxsize=None)
def bar(hour: int) -> dict:
    opening, close = price(hour), price(hour + 1)
    return {"time_ms": hour * HOUR_MS, "open": opening, "close": close,
            "high": max(opening, close) + 0.1, "low": min(opening, close) - 0.1, "volume": 10.0}


def capture(hours: float, sha: str = REGISTERED, symbols=SYMBOLS) -> shadow.Capture:
    published = START + round(hours * HOUR_MS)
    last = published // HOUR_MS
    rows = [bar(hour) for hour in range(last - 240, last)]
    return shadow.Capture(published, {
        "github": {"sha": sha, "run_id": str(round(hours * 100) + 100_000)},
        "collection": {"market_evidence": [
            {"symbol": symbol, "candles_60m": rows, "universe_market": {"ask_price": price(last)}}
            for symbol in symbols]},
    })


def captures(days: float = DAYS + 1, step: float = 7.3) -> list[shadow.Capture]:
    return [capture(-2.5 + step * i) for i in range(math.ceil((days * 24 + 2.5) / step) + 1)]


def dip(candles, ask):
    assert len(candles) == 240 and candles[-1].time_ms % HOUR_MS == 0
    return entries.EntryLevels(ask * 0.9, 102.0, 72 * HOUR_MS) if ask < 98 else None


def top(candles, ask):
    return entries.EntryLevels(ask - 2, ask + 50, 72 * HOUR_MS) if ask > 104 else None


def quiet(candles, ask):
    return None


def funding(symbol: str, start: int, end: int) -> list[FundingPoint]:
    return [FundingPoint(symbol, t, 0.0001) for t in range(start, end, 8 * HOUR_MS)]


def no_funding(*_):
    raise AssertionError("funding was read before the window was complete")


class ShadowCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "config").mkdir()
        (self.root / shadow.CONTRACT).write_bytes((ROOT / shadow.CONTRACT).read_bytes())
        self.registry = self.register()

    def register(self, rule=dip, **changes) -> dict:
        """Write a synthetic research receipt and a Shadow registry that names it."""
        code = entries.rule_sha256(rule)
        name = "research/receipts/synthetic-research.json"
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(json.dumps({
            "research_state": "RESEARCH_QUALIFIED", "strategy_id": STRATEGY,
            "implementation_sha256": code,
            "family_validation_report": {
                "family": "MEAN_REVERSION", "state": "FAMILY_EVIDENCE_READY_FOR_HUMAN_REVIEW"},
            **changes}))
        return {
            "schema": shadow.REGISTRY_SCHEMA, "automatic_promotion": False,
            "strategies": [{
                "strategy_id": STRATEGY, "version": "test-only",
                "strategy_family": "MEAN_REVERSION", "symbols": SYMBOLS,
                "implementation_sha256": code,
                "contract_sha256":
                    hashlib.sha256((self.root / shadow.CONTRACT).read_bytes()).hexdigest(),
                "research_receipt": {
                    "path": name,
                    "sha256": hashlib.sha256((self.root / name).read_bytes()).hexdigest()},
            }],
        }

    def load(self, rule=dip) -> shadow.ShadowStrategy:
        return shadow.load_shadow_strategies(self.registry, self.root, {STRATEGY: rule})[0]

    def evaluate(self, rows, rule=dip, read_funding=funding) -> dict:
        return shadow.evaluate_shadow(strategy=self.load(rule), captures=rows, contract=CONTRACT,
                                      risk=RISK, read_funding=read_funding)


class ShadowFlowTests(ShadowCase):
    def test_a_registered_strategy_reaches_review_and_only_then_the_paper_loader(self) -> None:
        report = self.evaluate(captures())
        self.assertEqual(report["state"], shadow.READY)
        self.assertEqual((report["stage"], report["provider"]), ("SHADOW", "PIONEX_PUBLIC"))
        self.assertEqual(report["window"]["days_observed"], DAYS)
        self.assertIs(report["authority"]["paper_admission_granted"], False)
        for row in report["results"].values():
            self.assertGreater(row["trade_count"], 5)
            self.assertGreater(row["return_pct"], row["stress_return_pct"])
            self.assertGreater(row["funding_usd"], 0)
        horizons = report["signal_horizons"]["summary"]
        self.assertEqual(horizons["record_count"],
                         sum(row["signals"] for row in report["results"].values()))
        self.assertIs(horizons["interpretation"]["automatic_router_change"], False)

        rules = {STRATEGY: dip}
        admitted = paper.register(self.root, STRATEGY, dip, report)
        self.assertEqual(len(entries.load_qualified_strategies(admitted, self.root, rules)), 1)
        open_window = self.evaluate(captures(days=20), read_funding=no_funding)
        early = paper.register(self.root, STRATEGY, dip, open_window)
        with self.assertRaisesRegex(entries.StrategyNotExecutable, "SHADOW_REVIEW_NOT_PASSED"):
            entries.load_qualified_strategies(early, self.root, rules)

    def test_the_same_window_always_gives_the_same_result(self) -> None:
        first, later = self.evaluate(captures()), self.evaluate(captures(DAYS + 20))
        self.assertEqual(first["results"], later["results"])
        self.assertEqual(first["window"], later["window"])

    def test_no_result_is_shown_before_the_window_is_complete(self) -> None:
        report = self.evaluate(captures(days=DAYS - 1), read_funding=no_funding)
        self.assertEqual(report["state"], shadow.COLLECTING)
        self.assertEqual(report["window"]["days_observed"], DAYS - 1)
        self.assertGreater(report["decisions"]["BTC_USDT_PERP"], 100)
        self.assertIsNone(report["results"])
        self.assertIsNone(report["signal_horizons"])
        self.assertEqual(self.evaluate([])["state"], shadow.COLLECTING)

    def test_only_captures_after_the_registration_count(self) -> None:
        rows = [capture(-30, EARLIER), capture(-20), capture(-10)]
        changed = json.loads(json.dumps(self.registry))
        changed["strategies"][0]["version"] = "another-version"
        history = {EARLIER: {}, REGISTERED: self.registry}
        kept = shadow.eligible_captures(self.load(), rows[::-1], history.__getitem__)
        self.assertEqual(kept, tuple(rows[1:]))
        history[REGISTERED] = changed
        self.assertEqual(shadow.eligible_captures(self.load(), rows, history.__getitem__), ())

    def test_entry_waits_for_the_hour_after_publication(self) -> None:
        rows = captures()
        published = {c.report["github"]["run_id"]: c.published_ms for c in rows}
        report = self.evaluate(rows)
        trades = [t for row in report["results"].values() for t in row["trades"]]
        for trade in trades:
            seen = published[trade["plan_id"].split(":")[1]]
            self.assertGreater(trade["entry_time_ms"], seen)
            self.assertLessEqual(trade["entry_time_ms"] - seen, HOUR_MS)
        exact = shadow.Capture(START, rows[0].report)
        self.assertEqual(exact.entry_ms, START + HOUR_MS)

    def test_a_losing_or_silent_strategy_is_not_ready(self) -> None:
        self.registry = self.register(top)
        losing = self.evaluate(captures(), top)
        self.assertEqual(losing["state"], shadow.NOT_PASSED)
        self.assertLess(losing["results"]["BTC_USDT_PERP"]["return_pct"], 0)
        self.registry = self.register(quiet)
        silent = self.evaluate(captures(), quiet)
        self.assertEqual(silent["state"], shadow.NOT_ENOUGH_TRADES)
        for name in ("win_rate", "annualized_sharpe", "profit_factor", "funding_usd"):
            self.assertIsNone(silent["results"]["BTC_USDT_PERP"][name])

    def test_missing_or_revised_data_gives_no_result(self) -> None:
        rows = captures()
        away = [capture((c.published_ms - START) / HOUR_MS, symbols=SYMBOLS[:2])
                if 200 < (c.published_ms - START) / HOUR_MS < 500 else c for c in rows]
        report = self.evaluate(away, read_funding=no_funding)
        self.assertEqual((report["state"], report["results"]), (shadow.DATA_GAP, None))
        self.assertGreater(report["missing_hours"]["SOL_USDT_PERP"], 0)
        self.assertEqual(report["missing_hours"]["BTC_USDT_PERP"], 0)
        report = self.evaluate(rows, read_funding=lambda *_: [])
        self.assertEqual(report["reasons"], ["FUNDING_MISSING"])
        revised = json.loads(json.dumps(rows[1].report))
        revised["collection"]["market_evidence"][0]["candles_60m"][100]["close"] += 0.01
        rows[1] = shadow.Capture(rows[1].published_ms, revised)
        with self.assertRaisesRegex(shadow.ShadowRejected, "CANDLE_REVISED"):
            self.evaluate(rows)


class ShadowRegistrationTests(ShadowCase):
    def rejected(self, reason: str, rule=dip) -> None:
        with self.assertRaisesRegex(ValueError, reason):
            self.load(rule)

    def test_changed_code_contract_or_evidence_is_rejected(self) -> None:
        self.rejected("STRATEGY_RULE_CHANGED", paper.rule)
        entry = self.registry["strategies"][0]
        with self.subTest("receipt"):
            entry["research_receipt"]["sha256"] = "0" * 64
            self.rejected("RESEARCH_RECEIPT_CHANGED")
        with self.subTest("contract"):
            (self.root / shadow.CONTRACT).write_text("{}")
            self.rejected("SHADOW_CONTRACT_CHANGED")

    def test_research_must_be_qualified_first(self) -> None:
        for change in (
            {"research_state": "IN_RESEARCH"},
            {"strategy_id": "another-strategy"},
            {"implementation_sha256": "0" * 64},
            {"family_validation_report": {"family": "MEAN_REVERSION", "state": "REJECT"}},
            {"family_validation_report": None},
        ):
            with self.subTest(change=change):
                self.registry = self.register(**change)
                self.rejected("RESEARCH_NOT_QUALIFIED")

    def test_registry_never_promotes_and_ids_are_unique(self) -> None:
        self.registry["strategies"] *= 2
        self.rejected("SHADOW_REGISTRY_INVALID")
        self.registry = {**self.register(), "automatic_promotion": True}
        self.rejected("SHADOW_REGISTRY_INVALID")


class ShadowContractTests(unittest.TestCase):
    def load(self, path: str) -> dict:
        return json.loads((ROOT / path).read_text(encoding="utf-8"))

    def test_shipped_registry_loads_with_the_shipped_rules(self) -> None:
        registry = self.load(shadow.REGISTRY)
        self.assertEqual(len(shadow.load_shadow_strategies(registry, ROOT)),
                         len(registry["strategies"]))

    def test_thresholds_come_from_the_existing_contracts(self) -> None:
        edge = self.load(CONTRACT["window_days_source"]["minimum_daily_observations"])["policy"]
        review = self.load(CONTRACT["window_days_source"]["minimum_review_days"])
        self.assertEqual(DAYS, max(edge["minimum_validation_observations"],
                                   review["review_window_days"]["minimum"]))
        self.assertEqual(CONTRACT["decision"]["minimum_annualized_sharpe"],
                         edge["minimum_validation_sharpe"])
        plan = self.load(CONTRACT["costs_source"])
        self.assertEqual(CONTRACT["costs_bps_per_side"], plan["costs_bps_per_side"])
        self.assertEqual(CONTRACT["decision"]["periods_per_year"],
                         plan["decision"]["periods_per_year"])

    def test_the_workflow_is_manual_and_read_only(self) -> None:
        text = (ROOT / CONTRACT["workflow"]).read_text(encoding="utf-8")
        self.assertNotIn("schedule:", text)
        self.assertNotIn("write", text)
        self.assertNotIn("secrets.", text)
        receipt = self.load(CONTRACT["authority_receipt"])
        self.assertEqual((receipt["registered_strategies"], receipt["schedule_added"]), (0, False))


class ShadowRunnerTests(ShadowCase):
    def api(self, count: int = 3):
        """Serve verified synthetic archives the way the GitHub API does."""
        items = [archive_fixture(index) for index in range(count)]
        runs = [item[2] for item in items]
        for _, expected, _, artifact, _ in items:
            made = datetime.fromisoformat(expected["created_at_utc"].replace("Z", "+00:00"))
            artifact["created_at"] = (
                made + timedelta(seconds=5)).isoformat().replace("+00:00", "Z")

        def call(path: str) -> bytes:
            if path.startswith("actions/workflows/"):
                return json.dumps({"workflow_runs": runs}).encode()
            if path.startswith("actions/artifacts?"):
                return json.dumps({"artifacts": [item[3] for item in items]}).encode()
            for raw, _, run, artifact, jobs in items:
                if path == f"actions/artifacts/{artifact['id']}/zip":
                    return raw
                if path == f"actions/runs/{run['id']}/jobs":
                    return json.dumps({"jobs": jobs}).encode()
            raise AssertionError(path)

        return call, items

    def run_once(self, call, strategies=(), history=lambda sha: {}) -> dict:
        return runner.evaluate(call, CONTRACT, strategies, history, no_funding, datetime.now(UTC))

    def test_empty_registry_only_checks_the_archives(self) -> None:
        call, items = self.api()
        items[1][3]["digest"] = "sha256:" + "0" * 64
        items[2][3]["expired"] = True
        report = self.run_once(call)
        self.assertEqual((report["status"], report["strategies"]), ("NO_REGISTERED_STRATEGY", []))
        self.assertEqual(report["archives_checked"], 3)
        self.assertEqual([row["reason"] for row in report["archives_rejected"]],
                         ["ORIGINAL_ZIP_DIGEST", "ARCHIVE_NOT_AVAILABLE"])
        self.assertEqual(report["continuity"]["report_count"], 1)

    def test_registered_strategy_reads_only_its_own_captures(self) -> None:
        call, _ = self.api()
        report = self.run_once(call, (self.load(),), lambda sha: self.registry)
        self.assertEqual(report["archives_checked"], 3)
        self.assertEqual(report["strategies"][0]["state"], shadow.COLLECTING)
        self.assertEqual(len(report["strategies"][0]["capture_run_ids"]), 3)
        earlier = self.run_once(call, (self.load(),))
        self.assertEqual((earlier["archives_checked"], earlier["strategies"][0]["window"]),
                         (0, None))

    def test_only_hosted_main_may_run(self) -> None:
        main = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": runner.REPOSITORY,
                "GITHUB_REF": "refs/heads/main"}
        runner.require_authority(CONTRACT, main)
        with self.assertRaisesRegex(RuntimeError, "only hosted main"):
            runner.require_authority(CONTRACT, {**main, "GITHUB_REF": "refs/pull/1/merge"})
        wider = {**CONTRACT, "authority": {**CONTRACT["authority"],
                                           "paper_submission_authorized": True}}
        with self.assertRaisesRegex(RuntimeError, "does not grant"):
            runner.require_authority(wider, main)

    def test_registry_is_read_from_the_commit_of_the_capture(self) -> None:
        head = runner.subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
                                     capture_output=True, text=True).stdout.strip()
        self.assertIsInstance(runner.registry_at(head), dict)
        with self.assertRaises(runner.subprocess.CalledProcessError):
            runner.registry_at("0" * 40)


if __name__ == "__main__":
    unittest.main()
