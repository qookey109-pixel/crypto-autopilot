"""A made-up strategy through risk limits, entries and exits. No network access.

The strategy exists only in this file. The shipped registry stays empty.
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_github_paper_continuous_v0_1 as paper  # noqa: E402
import test_candle_gap_feed_v0_1 as gap  # noqa: E402
import test_github_paper_continuous_v0_1 as runner  # noqa: E402

from crypto_autopilot.features.market import OrderBookSnapshot  # noqa: E402
from crypto_autopilot.features.regime import MarketRegimeSnapshot  # noqa: E402
from crypto_autopilot.models import Candle  # noqa: E402
from crypto_autopilot.paper import account_risk_v0_1 as risk  # noqa: E402
from crypto_autopilot.paper import qualified_entries_v0_1 as entries  # noqa: E402
from crypto_autopilot.paper.candle_gap_feed_v0_1 import INTERVALS  # noqa: E402
from crypto_autopilot.paper.cloud_candidate_adapter_v0_1 import _canonical_sha256  # noqa: E402
from crypto_autopilot.paper.run_store_v0_1 import LocalPaperRunStore  # noqa: E402

START, HOUR_MS = runner.START, runner.HOUR_MS
STRATEGY = "synthetic-breakout"
FAMILY = "BREAKOUT"
ASK = 340.1
STOP, TARGET = 334.0, 352.0
HOLDING_MS = 12 * HOUR_MS
POLICY = risk.load_account_risk_policy(ROOT)
FAMILY_REPORT = {**gap.SPEC["candidate"]["family_validation_report"], "family": FAMILY}


def rule(candles, ask):
    """Always long. A real rule would read the candles."""
    assert len(candles) == 240 and ask == ASK
    return entries.EntryLevels(STOP, TARGET, HOLDING_MS)


class Market(runner.Market):
    """A 60M breakout, a current book and minute candles that a test may move."""

    def __init__(self, now: int, *, assets=("BTC",), bid: float = 340.0,
                 bars: dict | None = None) -> None:
        super().__init__(now)
        self.symbols = [asset + "_USDT_PERP" for asset in assets]
        self.bid, self.bars = bid, bars or {}

    def list_perpetual_bases(self):
        return {symbol: symbol.split("_")[0] for symbol in self.symbols}

    def list_perpetual_tickers(self):
        return [replace(super(Market, self).list_perpetual_tickers()[0], symbol=symbol)
                for symbol in self.symbols]

    def list_perpetual_book_tickers(self):
        return [replace(super(Market, self).list_perpetual_book_tickers()[0], symbol=symbol)
                for symbol in self.symbols]

    def get_order_book(self, symbol, *, limit):
        return OrderBookSnapshot(symbol=symbol, bids=((self.bid, 1e6),),
                                 asks=((self.bid + 0.1, 1e6),), update_time_ms=self.now)

    def get_klines(self, symbol, interval, *, limit, end_time_ms):
        if interval == "60M" and limit == 240:
            rows = super().get_klines(symbol, interval, limit=limit, end_time_ms=end_time_ms)
            # The last closed bar breaks above the range, so the router matches BREAKOUT.
            return [*rows[:-1], replace(rows[-1], high=343, close=342)]
        width = dict(INTERVALS)[interval]
        flat = (340.0, 340.2, 339.8, 340.0)
        times = [end_time_ms + 1 - (limit - i) * width for i in range(limit)]
        return [Candle(t, *self.bars.get(i, flat), 10.0) for i, t in enumerate(times)]


class Down(Market):
    def list_perpetual_tickers(self):
        raise ValueError("no market data")


def regime(now: int) -> MarketRegimeSnapshot:
    return MarketRegimeSnapshot(
        bar_time_ms=now - 24 * HOUR_MS, available_at_ms=now, btc_return=0.1, total3_return=0.2,
        eth_btc_return=0.1, btc_dominance_delta_pct_points=-1.0, alt_breadth_above_ema20=0.9,
        alt_breadth_positive_momentum=0.9, alt_expansion_votes=5, btc_concentration_votes=0,
        broad_risk_off_votes=0, state="ALT_EXPANSION")


def shadow_report(strategy: str, code: str) -> dict:
    report = {"strategy_id": strategy, "implementation_sha256": code,
              "state": "PASSED"}
    return {**report, "report_id": _canonical_sha256(report)}


def register(root: Path, strategy: str = STRATEGY, entry_rule=rule, shadow=None) -> dict:
    """Write synthetic receipts and return the registry that names them."""
    code = entries.rule_sha256(entry_rule)
    name, reviewed = "research/receipts/synthetic.json", "research/receipts/shadow.json"
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(json.dumps({"family_validation_report": FAMILY_REPORT}))
    (root / reviewed).write_text(json.dumps({
        "decision": "SHADOW_PASSED", "shadow_report": shadow or shadow_report(strategy, code)}))
    return {
        **runner.REGISTRY, "status": "QUALIFIED_PAPER_STRATEGIES_AVAILABLE",
        "strategies": [{
            "strategy_id": strategy, "strategy_family": FAMILY, "provider": "PIONEX_PUBLIC",
            "symbols": ["BTC_USDT_PERP", "ETH_USDT_PERP", "SOL_USDT_PERP"],
            "regimes": ["ALT_EXPANSION"], "implementation_sha256": code,
            "model_dependency": "NONE", "maximum_holding_ms": HOLDING_MS,
            "qualification": {
                "state": "PAPER_ELIGIBLE", "paper_execution_authorized": True,
                "receipt_path": name, "implementation_sha256": code,
                "receipt_sha256": hashlib.sha256((root / name).read_bytes()).hexdigest(),
                "shadow_receipt_path": reviewed,
                "shadow_receipt_sha256":
                    hashlib.sha256((root / reviewed).read_bytes()).hexdigest(),
                "family_validation_report_sha256": _canonical_sha256(FAMILY_REPORT),
                **dict.fromkeys(("holdout_accessed", "source_switch_authorized",
                                 "model_promotion_authorized", "real_money_order_authorized",
                                 "live_trading_authorized"), False),
            },
        }],
    }


class PaperPathTests(unittest.TestCase):
    """Whole cycles: registry, risk, entry, exit, ledger and independent readback."""

    work = runner.ContinuousPaperTests.work
    report = runner.ContinuousPaperTests.report

    def setUp(self) -> None:
        runner.ContinuousPaperTests.setUp(self)
        self.registry = register(self.root)
        self.strategies = entries.load_qualified_strategies(
            self.registry, self.root, {STRATEGY: rule})

    def cycle(self, hours: float, market=Market, *, policy=POLICY, registered=True,
              pairs=runner.PAIRS, regime_age_ms=0, **prices):
        now = START + round(hours * HOUR_MS)
        registry = self.registry if registered else runner.REGISTRY
        result = paper.run_cycle(
            self.remote, self.work(), client=market(now, **prices), registry=registry,
            pairs=pairs, provenance=runner.PROVENANCE,
            clock=lambda: now, daily_context=lambda previous: (
                {"status": "READY"}, regime(now - regime_age_ms)),
            strategies=self.strategies if registered else (), risk_policy=policy,
        )
        verified = paper.verify_cycle(self.remote, self.work(), result["commit"],
                                      registry=registry, clock=lambda: now)
        self.assertEqual(verified["equity_usd"], result["equity_usd"])
        return {**result, "report": self.report(result["commit"], result["slot"])}

    def lose(self, hours: float, **options):
        return self.cycle(hours, bars={30: (335, 335, 333, 334.5)}, **options)

    def test_a_regime_allows_entries_for_24_hours(self) -> None:
        day = 24 * HOUR_MS
        late = self.cycle(0, regime_age_ms=day + 1)
        self.assertEqual((late["decision"], late["open_positions"]), ("NO_TRADE", 0))
        self.assertIn("REGIME_UNAVAILABLE", late["reasons"])
        opened = self.cycle(2, regime_age_ms=day)
        self.assertEqual((opened["decision"], opened["open_positions"]), ("COMMITTED", 1))

    def test_entry_is_sized_by_risk_and_the_target_closes_it(self) -> None:
        opened = self.cycle(0)
        self.assertEqual((opened["decision"], opened["open_positions"]), ("COMMITTED", 1))
        position = opened["report"]["account"]["open_positions"][0]
        # One percent of 10,000 USD is at risk between the ask and the stop.
        self.assertAlmostEqual(position["entry_notional_usd"], 100 / ((ASK - STOP) / ASK), 4)
        self.assertEqual((position["stop_price"], position["target_price"]), (STOP, TARGET))
        self.assertEqual(opened["provider_requests"], 5)

        held = self.cycle(2)
        self.assertEqual(held["open_positions"], 1)
        self.assertIn("POSITION_ALREADY_OPEN", held["reasons"])
        self.assertEqual(held["account_risk"]["new_positions_today"], 1)

        closed = self.cycle(4, bars={30: (351, 353, 350, 352)}, bid=352.5)
        self.assertEqual((closed["open_positions"], closed["closed_positions"]), (0, 1))
        self.assertGreater(closed["cash_usd"], 10_150)
        self.assertEqual(closed["cash_usd"], closed["equity_usd"])
        self.assertTrue(closed["report"]["market"]["position_price_evidence"][0]["level_reached"])

    def test_stop_costs_about_one_r_and_is_counted_against_the_day(self) -> None:
        self.cycle(0)
        self.assertLess(self.lose(2)["cash_usd"], 9_900)
        again = self.cycle(4)
        self.assertAlmostEqual(again["account_risk"]["realized_daily_r"], -1.08, 1)
        self.assertEqual(again["open_positions"], 1)
        # The next position is one percent of the smaller account.
        self.assertLess(again["report"]["account"]["open_positions"][0]["entry_notional_usd"],
                        5_520)

    def test_position_leaves_at_the_bid_after_its_maximum_holding_time(self) -> None:
        self.cycle(0)
        self.assertEqual(self.cycle(11)["open_positions"], 1)
        # The run at 12 hours is missing. The next one sells at its own bid.
        closed = self.cycle(14, bid=345.0)
        self.assertEqual((closed["open_positions"], closed["closed_positions"]), (0, 1))
        price = closed["report"]["market"]["position_price_evidence"][0]
        self.assertEqual((price["level_reached"], price["bid"]), (False, 345.0))
        self.assertAlmostEqual(closed["cash_usd"], 10_072.45, 2)

    def test_a_stop_before_the_late_wake_up_goes_before_the_holding_time(self) -> None:
        self.cycle(0)
        self.assertLess(self.lose(14, bid=345.0)["cash_usd"], 9_900)

    def test_daily_limits_block_entries_until_the_next_utc_day(self) -> None:
        one = replace(POLICY, sizing=replace(POLICY.sizing, max_new_positions_per_day=1))
        self.cycle(0, policy=one)
        self.lose(2, policy=one)
        blocked = self.cycle(4, policy=one)
        self.assertIn("DAILY_POSITION_COUNT_GATE", blocked["reasons"])
        tight = replace(POLICY, sizing=replace(POLICY.sizing, daily_loss_limit_r=1.0))
        blocked = self.cycle(6, policy=tight)
        self.assertEqual((blocked["decision"], blocked["open_positions"]), ("NO_TRADE", 0))
        self.assertIn("DAILY_LOSS_GATE", blocked["reasons"])
        self.assertEqual(self.cycle(24, policy=tight)["open_positions"], 1)

    def test_several_signals_share_the_portfolio_limits(self) -> None:
        opened = self.cycle(0, assets=("BTC", "ETH", "SOL"))
        self.assertEqual(opened["open_positions"], 3)
        specs = opened["report"]["market"]["candidate_specs"]
        plans = [spec["candidate"]["position_sizing_plan"] for spec in specs]
        self.assertAlmostEqual(sum(plan["realized_risk_usd"] for plan in plans), 200, 2)
        self.assertEqual(self.cycle(2, assets=("BTC", "ETH", "SOL"))["provider_requests"], 12)

    def test_account_drawdown_stops_entries_until_a_reviewed_reset(self) -> None:
        strict = replace(POLICY, maximum_drawdown_fraction=0.005, stops_at_drawdown_limit=True)
        self.cycle(0, policy=strict)
        self.lose(2, policy=strict)
        for hours in (4, 24):
            stopped = self.cycle(hours, policy=strict)
            self.assertEqual((stopped["decision"], stopped["open_positions"]),
                             ("REVIEW_REQUIRED", 0))
            self.assertIn("ACCOUNT_DRAWDOWN_LIMIT", stopped["reasons"])
            self.assertTrue(stopped["account_risk"]["new_entries_stopped"])
        reset = replace(strict, drawdown_counted_from_slot=int(stopped["slot"]))
        self.assertEqual(self.cycle(26, policy=reset)["open_positions"], 1)

    def test_the_shipped_account_only_records_a_passed_line(self) -> None:
        self.assertFalse(POLICY.stops_at_drawdown_limit)
        shipped = replace(POLICY, maximum_drawdown_fraction=0.005)
        self.cycle(0, policy=shipped)
        self.lose(2, policy=shipped)
        later = self.cycle(26, policy=shipped)
        self.assertTrue(later["account_risk"]["drawdown_limit_passed"])
        self.assertFalse(later["account_risk"]["new_entries_stopped"])
        self.assertEqual(later["open_positions"], 1)

    def test_open_position_still_exits_when_entries_are_impossible(self) -> None:
        self.cycle(0)
        strict = replace(POLICY, maximum_drawdown_fraction=0.0001, stops_at_drawdown_limit=True)
        # The entry fee alone is beyond this limit, the feed is down and the
        # strategy has left the registry. The stop must still work.
        closed = self.lose(2, market=Down, policy=strict, registered=False)
        self.assertEqual((closed["open_positions"], closed["closed_positions"]), (0, 1))
        self.assertIn("ACCOUNT_DRAWDOWN_LIMIT", closed["reasons"])

    def test_ledger_keeps_each_trade_once_and_detects_a_changed_one(self) -> None:
        # The first trade is stored in full, as every slot was before.
        with mock.patch.object(paper, "SharedRecordStore", LocalPaperRunStore):
            self.cycle(0)
            self.lose(2)
        self.cycle(4)
        commit = self.lose(6)["commit"]
        work = self.work()
        paper.clone(self.remote, work, commit)
        store = paper.ledger(work)

        def states(source) -> list[list]:
            found = [source.get_json("live-state", name) for name in
                     store.list_json_ids("live-state")]
            found.sort(key=lambda state: state["last_tick_ms"])
            return [state["checkpoint_report"]["next_account_input"]["records"]
                    for state in found]

        raw, full = states(LocalPaperRunStore(store.root)), states(store)
        self.assertEqual([len(records) for records in full], [0, 1, 1, 2, 2])
        self.assertEqual(full[2], raw[2])
        # The closed first trade is one object, although two later states contain it.
        self.assertEqual(len({*raw[3], *raw[4]}), 3)
        self.assertEqual(len(store.list_json_ids(paper.RECORD_KIND)), 3)
        self.assertEqual(full[2][0], full[4][0])

        path = store.root / paper.RECORD_KIND / (raw[4][0] + ".json")
        path.write_text(path.read_text().replace("BTC_USDT_PERP", "ETH_USDT_PERP"))
        with self.assertRaisesRegex(ValueError, "RESULT_STEP_PERSISTENCE_INVALID"):
            paper.committed_report(store, store.list_json_ids("cloud-result")[-1])

    def test_only_coins_are_read(self) -> None:
        # A stock, a new name that looks like a stock token, an excluded coin and BTC.
        opened = self.cycle(0, assets=("OPENAI", "NEWX", "DOGE", "BTC"),
                            pairs=replace(runner.PAIRS, exclude=frozenset({"DOGE"})))
        self.assertEqual(list(opened["report"]["market"]["market_evidence"]), ["BTC_USDT_PERP"])
        self.assertEqual((opened["provider_requests"], opened["open_positions"]), (5, 1))

    def test_no_entry_without_context_or_signal(self) -> None:
        silent = replace(self.strategies[0], rule=lambda candles, ask: None)
        late = replace(self.strategies[0], rule=lambda candles, ask: entries.EntryLevels(1, 2, HOLDING_MS))
        for hours, strategy, reason in ((0, silent, "NO_ENTRY_SIGNAL"),
                                        (2, late, "PRICE_ALREADY_PAST_STOP_OR_TARGET")):
            self.strategies = (strategy,)
            result = self.cycle(hours)
            self.assertEqual((result["decision"], result["open_positions"]), ("NO_TRADE", 0))
            self.assertIn(reason, result["reasons"])
        now = START + 4 * HOUR_MS
        result = paper.run_cycle(
            self.remote, self.work(), client=Market(now), registry=self.registry,
            pairs=runner.PAIRS, provenance=runner.PROVENANCE, clock=lambda: now,
            strategies=self.strategies)
        self.assertEqual(result["decision"], "NO_TRADE")
        self.assertIn("REGIME_UNAVAILABLE", result["reasons"])


class StrategyBindingTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.registry = register(self.root)

    def rejected(self, reason: str, rules: dict | None = None) -> None:
        with self.assertRaisesRegex(entries.StrategyNotExecutable, reason):
            entries.load_qualified_strategies(
                self.registry, self.root, {STRATEGY: rule} if rules is None else rules)

    def test_shipped_registry_can_be_loaded_with_the_shipped_rules(self) -> None:
        self.assertEqual(
            len(entries.load_qualified_strategies(runner.REGISTRY, ROOT)),
            len(runner.REGISTRY["strategies"]))

    def test_code_or_evidence_that_was_not_reviewed_is_rejected(self) -> None:
        self.rejected("STRATEGY_RULE_MISSING", {})
        self.rejected("STRATEGY_RULE_CHANGED", {STRATEGY: gap.candle_window})
        receipt = self.root / "research/receipts/synthetic.json"
        original = receipt.read_text()
        receipt.write_text(original + " ")
        self.rejected("QUALIFICATION_RECEIPT_CHANGED")
        receipt.write_text(original)
        qualification = self.registry["strategies"][0]["qualification"]
        qualification["family_validation_report_sha256"] = "0" * 64
        self.rejected("FAMILY_VALIDATION_REPORT_MISMATCH")
        qualification["receipt_path"] = "research/receipts/../../outside.json"
        self.rejected("QUALIFICATION_RECEIPT_MISSING")

    def test_paper_needs_a_passed_shadow_review_of_the_same_code(self) -> None:
        code = entries.rule_sha256(rule)
        ready = shadow_report(STRATEGY, code)
        for report in (
            shadow_report("another-strategy", code),
            shadow_report(STRATEGY, "0" * 64),
            {**ready, "state": "NOT_PASSED"},
            {**ready, "results": "edited after the report"},
        ):
            with self.subTest(report=report):
                self.registry = register(self.root, shadow=report)
                self.rejected("SHADOW_NOT_PASSED")
        self.registry = register(self.root)
        qualification = self.registry["strategies"][0]["qualification"]
        qualification["shadow_receipt_sha256"] = "0" * 64
        self.rejected("SHADOW_RECEIPT_CHANGED")
        del qualification["shadow_receipt_path"]
        self.rejected("SHADOW_RECEIPT_MISSING")


class AccountRiskTests(unittest.TestCase):
    def assess(self, *recorded: float, limit: float = 0.1) -> dict:
        state = {"checkpoint_report": {
            "account_snapshot": {"equity_usd": recorded[-1], "cash_usd": recorded[-1],
                                 "initial_equity_usd": 10_000},
            "next_account_input": {"records": []}}}
        return risk.assess_account_risk(
            state, recorded, tick_ms=START,
            policy=replace(POLICY, maximum_drawdown_fraction=limit,
                           stops_at_drawdown_limit=True))

    def test_drawdown_is_measured_from_the_peak_and_stays_after_a_recovery(self) -> None:
        self.assertFalse(self.assess(10_000, 12_000, 10_801)["new_entries_stopped"])
        self.assertTrue(self.assess(10_000, 12_000, 10_800)["new_entries_stopped"])
        recovered = self.assess(10_000, 12_000, 10_800, 11_900)
        self.assertTrue(recovered["new_entries_stopped"])
        self.assertEqual(recovered["deepest_drawdown_fraction"], 0.1)
        self.assertLess(recovered["drawdown_fraction"], 0.01)
        self.assertTrue(self.assess(9_000)["new_entries_stopped"])

    def test_configuration_cannot_loosen_other_limits(self) -> None:
        names = (risk.CONFIG, risk.FIXED["position_sizing"], risk.FIXED["portfolio_admission"])
        shipped = {name: json.loads((ROOT / name).read_text(encoding="utf-8")) for name in names}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "config").mkdir()

            def load(name: str, changed: dict):
                for each in names:
                    (root / each).write_text(json.dumps(changed if each == name else shipped[each]))
                return risk.load_account_risk_policy(root)

            self.assertEqual(load("", {}), POLICY)
            config = shipped[risk.CONFIG]
            for change in ({"maximum_drawdown_fraction": 1.0}, {"maximum_drawdown_fraction": 0},
                           {"maximum_drawdown_fraction": "0.1"}, {"at_drawdown_limit": "IGNORE"},
                           {"drawdown_counted_from_slot": -1},
                           {"position_sizing": "config/other.json"}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    load(risk.CONFIG, {**config, **change})
            portfolio = shipped[names[2]]
            with self.assertRaisesRegex(ValueError, "portfolio limits differ"):
                load(names[2], {**portfolio, "policy": {
                    **portfolio["policy"], "maximum_gross_notional_fraction": 5.0}})


if __name__ == "__main__":
    unittest.main()
