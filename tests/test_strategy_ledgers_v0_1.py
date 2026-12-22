"""Made-up strategies that each trade alone, next to the Paper account. No network access."""
from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import test_paper_risk_entries_v0_1 as path

from crypto_autopilot.paper import qualified_entries_v0_1 as entries
from crypto_autopilot.paper import strategy_ledgers_v0_1 as ledgers

HOUR_MS, DAY_MS = path.HOUR_MS, ledgers.DAY_MS
paper = path.paper


class StrategyLedgerTests(unittest.TestCase):
    work = path.PaperPathTests.work
    report = path.PaperPathTests.report
    cycle = path.PaperPathTests.cycle
    lose = path.PaperPathTests.lose

    def setUp(self) -> None:
        path.PaperPathTests.setUp(self)
        first = self.registry["strategies"][0]
        base = self.strategies[0]
        # Same signal, other market and a much longer holding time.
        slow = {**first, "strategy_id": "synthetic-slow", "symbols": ["ETH_USDT_PERP"],
                "maximum_holding_ms": 20 * DAY_MS}
        first["symbols"] = ["BTC_USDT_PERP"]
        self.registry["strategies"].append(slow)
        self.strategies = (base, replace(base, registration=slow, rule=lambda candles, ask:
                                         entries.EntryLevels(path.STOP, 380.0, 20 * DAY_MS)))
        self.fast, self.slow = (ledgers.ledger_name(item) for item in self.strategies)

    def both(self, hours: float, **options) -> dict:
        return self.cycle(hours, assets=("BTC", "ETH"), **options)

    def rows(self, result: dict) -> dict:
        return {row["ledger"]: row for row in result["strategy_ledgers"]}

    def checkout(self, commit: str) -> Path:
        work = self.work()
        paper.clone(self.remote, work, commit)
        return work

    def test_each_strategy_trades_alone_while_the_account_is_blocked(self) -> None:
        opened = self.both(0)
        rows = self.rows(opened)
        self.assertEqual({name: row["horizon"] for name, row in rows.items()},
                         {self.fast: "SHORT", self.slow: "LONG"})
        self.assertEqual([row["open_positions"] for row in rows.values()], [1, 1])

        work = self.checkout(opened["commit"])
        report = ledgers.latest_report(ledgers.open_ledger(work, self.fast))
        position, = report["account"]["open_positions"]
        self.assertEqual(position["symbol"], "BTC_USDT_PERP")
        # Alone, a strategy risks its full one percent. In the account two share two percent.
        self.assertAlmostEqual(position["entry_notional_usd"],
                               100 / ((path.ASK - path.STOP) / path.ASK), 4)
        self.assertNotIn("market_evidence", report["market"])
        source = paper.ledger(work).get_json("cloud-result", opened["slot"])["report_id"]
        self.assertEqual(report["market"]["account_report_id"], source)

        # The fast strategy leaves at its limit. The account still holds the slow position,
        # so only the strategy's own ledger can follow its next signal.
        closed = self.both(14)
        self.assertEqual(self.rows(closed)[self.fast]["closed_positions"], 1)
        self.assertEqual(closed["open_positions"], 1)
        again = self.both(16)
        self.assertEqual(self.rows(again)[self.fast]["open_positions"], 1)
        self.assertIn("POSITION_ALREADY_OPEN", again["reasons"])

    def test_the_account_decides_the_same_with_and_without_ledgers(self) -> None:
        with mock.patch.object(ledgers, "step_ledgers", return_value=[]):
            alone = [self.both(0), self.lose(2, assets=("BTC", "ETH"))]
        path.runner.ContinuousPaperTests.setUp(self)
        beside = [self.both(0), self.lose(2, assets=("BTC", "ETH"))]
        for left, right in zip(alone, beside, strict=True):
            self.assertEqual(left["report"]["coordinator"]["step_id"],
                             right["report"]["coordinator"]["step_id"])
            self.assertEqual(left["report"]["account"], right["report"]["account"])

    def test_a_ledger_is_only_stepped_when_something_can_change(self) -> None:
        # Without market data there is no entry, and no ledger has a position.
        self.assertEqual(self.both(0, market=path.Down)["strategy_ledgers"], [])
        self.both(2)
        # An exit needs no market data, and also works after the strategy was removed.
        closed = self.lose(4, market=path.Down, registered=False, assets=("BTC", "ETH"))
        self.assertEqual([row["closed_positions"] for row in closed["strategy_ledgers"]], [1, 1])
        self.assertEqual(self.both(6, registered=False)["strategy_ledgers"], [])

    def test_a_broken_ledger_stops_neither_the_account_nor_the_others(self) -> None:
        self.both(0)
        step = ledgers._step

        def fail(root, identity, strategy, cycle):
            report = step(root, identity, strategy, cycle)
            if identity["ledger"] == self.fast:
                raise RuntimeError("something private")
            return report

        with mock.patch.object(ledgers, "_step", fail):
            result = self.both(2)
        rows = self.rows(result)
        self.assertEqual(rows[self.fast],
                         {"ledger": self.fast, "status": "FAILED", "reason": "RuntimeError"})
        self.assertEqual(rows[self.slow]["status"], "RECORDED")
        slots = ledgers.open_ledger(self.checkout(result["commit"]), self.fast).list_json_ids(
            "cloud-result")
        self.assertEqual(len(slots), 1)
        # The next cycle continues where the last complete one ended.
        self.assertEqual(self.rows(self.both(4))[self.fast]["status"], "RECORDED")

    def test_a_full_or_crowded_folder_stops_only_the_ledgers(self) -> None:
        with mock.patch.object(ledgers, "MAX_LEDGERS", 1):
            rows = self.rows(self.both(0))
        self.assertEqual([rows[self.fast]["status"], rows[self.slow]["reason"]],
                         ["RECORDED", "TOO_MANY_LEDGERS"])
        with mock.patch.object(ledgers.step_ledgers, "__kwdefaults__", {"maximum_bytes": 1}):
            result = self.both(2)
        self.assertEqual(result["status"], "RECORDED")
        self.assertEqual({row["reason"] for row in result["strategy_ledgers"]},
                         {"LEDGER_SIZE_CAP_REACHED"})

    def test_changed_code_starts_a_new_ledger(self) -> None:
        changed = replace(self.strategies[0], registration={
            **self.strategies[0].registration, "implementation_sha256": "0" * 64})
        self.assertNotEqual(ledgers.ledger_name(changed), self.fast)

    def test_readback_rejects_an_unexpected_ledger_file(self) -> None:
        for name in ("books/../ledger/x.json", "books/no-hash/cloud-slot/1.json",
                     f"books/{self.fast}/other/1.json", f"books/{self.fast}/README.md"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Unexpected"):
                paper.ledger_object(name)

    def test_horizons_follow_the_tested_holding_time(self) -> None:
        self.assertEqual(
            [ledgers.horizon(limit) for limit in
             (12 * HOUR_MS, DAY_MS, DAY_MS + 1, 5 * DAY_MS, 7 * DAY_MS, 20 * DAY_MS, None)],
            ["SHORT", "SHORT", "SWING", "SWING", "SWING", "LONG", "LONG"])


class RegistrationTests(unittest.TestCase):
    def test_id_and_holding_time_are_checked_before_any_access(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for strategy_id in ("../account", "a/b", "", ".hidden", "x" * 65):
                registry = path.register(root, strategy=strategy_id or "x")
                registry["strategies"][0]["strategy_id"] = strategy_id
                with self.subTest(strategy_id=strategy_id), self.assertRaises(ValueError):
                    entries.load_qualified_strategies(registry, root, {strategy_id: path.rule})
            for change in ({"maximum_holding_ms": 0}, {"maximum_holding_ms": True}, {}):
                registry = path.register(root)
                del registry["strategies"][0]["maximum_holding_ms"]
                registry["strategies"][0].update(change)
                with self.subTest(change=change), self.assertRaisesRegex(
                        entries.StrategyNotExecutable, "STRATEGY_HOLDING_TIME_MISSING"):
                    entries.load_qualified_strategies(
                        registry, root, {path.STRATEGY: path.rule})

    def test_entry_with_another_holding_time_is_not_taken(self) -> None:
        case = StrategyLedgerTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.strategies = (replace(case.strategies[0], rule=lambda candles, ask:
                                   entries.EntryLevels(path.STOP, path.TARGET, HOUR_MS)),)
        case.registry["strategies"] = case.registry["strategies"][:1]
        result = case.cycle(0)
        self.assertEqual(result["open_positions"], 0)
        self.assertIn("HOLDING_TIME_DIFFERS_FROM_REGISTRY", result["reasons"])


if __name__ == "__main__":
    unittest.main()
