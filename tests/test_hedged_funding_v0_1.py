from __future__ import annotations

import copy
import io
import json
import math
import random
import tempfile
import unittest
from dataclasses import replace
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import hedged_funding_v0_1 as hedged
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.daily_breakout_earlier_years_v0_1 import _Run
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "hedged-funding-v0-1"
START = shared.utc_ms("2023-01-01T00:00:00Z")
DAYS = (shared.utc_ms("2025-08-01T00:00:00Z") - START) // panel.DAY_MS
STEP, DAY = panel.STEP_MS, panel.DAY_MS
FREE = {"fee": 0.0, "slippage": 0.0, "spot_fee": 0.0, "spot_slippage": 0.0}


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _pair(symbol: str, days: int, rate=lambda i: 0.0003, *, seed: int = 1, swing: float = 0.01):
    """A coin whose perpetual always trades at the spot price."""

    rng, price, rows = random.Random(seed), 100.0, []
    for i in range(days * 6):
        before = price
        price *= math.exp(rng.gauss(0, swing))
        high, low = max(before, price) * 1.001, min(before, price) * 0.999
        rows.append(Candle(START + i * STEP, before, high, low, price, 1e5))
    funding = [FundingPoint(symbol, START + i * 2 * STEP, rate(i)) for i in range(days * 3)]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series, {symbol: {c.time_ms: c for c in rows}}


class AccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.plan = _load("config/hedged_funding_plan_v0_1.json")
        cls.rules, cls.costs = cls.plan["rules"], cls.plan["costs_bps_per_side"]
        cls.candidate = hedged.settings(cls.plan)[0]

    def _run(self, series, spot, cost=FREE, plans=None, days=None):
        if plans is None:
            plans = [
                hedged.HoldDay(series.symbol, c.time_ms)
                for c in series.candles
                if (c.time_ms + STEP) % DAY == 0
            ]
        end = series.candles[-1].time_ms + STEP
        return hedged.run_window(
            series, plans, start_ms=START + DAY, end_ms=end if days is None else START + days * DAY,
            cost=cost, maximum_holding_minutes=0, risk=None, spot=spot, rules=self.rules,
        )

    def test_price_moves_cancel_and_funding_remains(self) -> None:
        series, spot = _pair("X_USDT_PERP", 60, swing=0.002)
        result = self._run(series, spot)
        (trade,) = result.trades
        self.assertAlmostEqual(trade.price_gap_usd, 0.0, places=6)
        # 59 days with 3 payments each. The payment at the moment of entry is not received.
        expected = (59 * 3 - 1) * 0.0003 * self.rules["spot_share_of_account"] * 100
        self.assertAlmostEqual(result.return_pct, expected, delta=0.1 * expected)
        self.assertEqual(len(result.daily_returns), 59)
        self.assertEqual(set(result.daily_exposure), {0.5})

    def test_both_legs_pay_costs_on_both_sides(self) -> None:
        series, spot = _pair("X_USDT_PERP", 10, rate=lambda i: 0.0, swing=0.0)
        result = self._run(series, spot, self.costs["base"])
        # Four fills: 15 bps for each spot fill and 10 bps for each short fill, on half the account.
        self.assertAlmostEqual(result.return_pct, -0.5 * 2 * (0.15 + 0.10), places=3)
        (trade,) = result.trades
        self.assertAlmostEqual(
            trade.net_pnl_usd, trade.funding_usd + trade.price_gap_usd - trade.costs_usd
        )

    def test_negative_funding_is_paid(self) -> None:
        series, spot = _pair("X_USDT_PERP", 10, rate=lambda i: -0.001, swing=0.0)
        self.assertLess(self._run(series, spot).return_pct, 0)

    def test_a_wider_gap_between_the_legs_loses_money(self) -> None:
        series, spot = _pair("X_USDT_PERP", 10, rate=lambda i: 0.0, swing=0.0)
        candles = list(series.candles)
        candles[-1] = replace(candles[-1], close=102.0, high=102.0)
        result = self._run(replace(series, candles=tuple(candles)), spot)
        self.assertAlmostEqual(result.return_pct, -0.5 * 2.0, places=6)

    def test_a_jump_takes_the_margin_of_the_short(self) -> None:
        series, spot = _pair("X_USDT_PERP", 10, rate=lambda i: 0.0, swing=0.0)
        candles = list(series.candles)
        candles[20] = replace(candles[20], high=195.0)
        result = self._run(replace(series, candles=tuple(candles)), spot)
        self.assertTrue(result.trades[0].liquidated)
        # The spot leg did not rise at the close, so the whole margin is lost.
        self.assertAlmostEqual(result.trades[0].net_pnl_usd, -5_000.0, places=6)
        candles[20] = replace(candles[20], high=185.0)
        result = self._run(replace(series, candles=tuple(candles)), spot)
        self.assertFalse(result.trades[0].liquidated)

    def test_a_slow_rise_is_rebalanced_before_a_liquidation(self) -> None:
        symbol, rows = "X_USDT_PERP", []
        for i in range(60 * 6):
            price = 100.0 * 1.005**i
            rows.append(
                Candle(START + i * STEP, price, price * 1.006, price, price * 1.005, 1e5)
            )
        (series,) = panel.contiguous_series(symbol, rows, [])
        result = self._run(series, {symbol: {c.time_ms: c for c in rows}}, self.costs["base"])
        self.assertEqual([t.liquidated for t in result.trades], [False])
        self.assertLess(result.return_pct, -0.25)
        self.assertGreater(result.return_pct, -3.0)

    def test_missing_spot_candles_end_the_position_after_one_day(self) -> None:
        series, spot = _pair("X_USDT_PERP", 10, rate=lambda i: 0.0, swing=0.0)
        symbol, gone = series.symbol, START + 3 * DAY
        rows = {t: c for t, c in spot[symbol].items() if t < gone}
        result = self._run(series, {symbol: rows})
        (trade,) = result.trades
        self.assertAlmostEqual(trade.net_pnl_usd, -5_000.0 * 0.01, places=6)
        self.assertEqual(sum(value > 0 for value in result.daily_exposure), 3)

    def test_a_day_without_a_signal_ends_the_position(self) -> None:
        series, spot = _pair("X_USDT_PERP", 10)
        keep = [hedged.HoldDay(series.symbol, START + d * DAY - STEP) for d in (1, 2, 5)]
        result = self._run(series, spot, plans=keep)
        self.assertEqual(result.trade_count, 2)
        self.assertEqual([v > 0 for v in result.daily_exposure][:6],
                         [True, True, False, False, True, False])


class SignalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.plan = _load("config/hedged_funding_plan_v0_1.json")
        cls.rules = cls.plan["rules"]

    def _days(self, series, spot, **parameters):
        candidate = hedged.settings(self.plan)[0]
        merged = {**dict(candidate.parameters), **parameters}
        candidate = replace(candidate, parameters=tuple(sorted(merged.items())))
        return hedged.hold_days(series, candidate, self.rules, spot=spot)

    def test_entry_and_exit_follow_the_funding(self) -> None:
        def rate(i: int) -> float:  # High for days 40 to 59, just positive until 79, then negative.
            day = i // 3
            return 0.0004 if 40 <= day < 60 else 0.00002 if day < 80 else -0.0002

        series, spot = _pair("X_USDT_PERP", 100, rate)
        held = self._days(
            series, spot, lookback_days=3, entry_yearly_rate=0.2, exit_yearly_rate=0.0
        )
        days = [(h.signal_time_ms + STEP - START) // DAY for h in held]
        self.assertEqual((days[0], days[-1]), (42, 80))
        self.assertEqual(days, list(range(42, 81)))
        early = self._days(
            series, spot, lookback_days=3, entry_yearly_rate=0.2, exit_yearly_rate=0.05
        )
        self.assertLess(len(early), len(held))

    def test_later_data_changes_no_earlier_decision(self) -> None:
        rng = random.Random(3)
        series, spot = _pair("X_USDT_PERP", 200, lambda i: rng.gauss(0.0001, 0.0002))
        cut = START + 120 * DAY
        before = [h for h in self._days(series, spot) if h.signal_time_ms < cut]
        short = shared._until(series, cut)
        self.assertTrue(before)
        self.assertEqual(list(self._days(short, spot)), before)

    def test_an_untradable_coin_is_never_entered(self) -> None:
        series, spot = _pair("X_USDT_PERP", 100)
        self.assertTrue(self._days(series, spot))
        symbol = series.symbol
        for change in (lambda c: replace(c, volume=1.0),
                       lambda c: Candle(c.time_ms, 1.0, 1.0, 1.0, 1.0, 1e7)):
            other = {symbol: {t: change(c) for t, c in spot[symbol].items()}}
            self.assertEqual(self._days(series, other), ())
        self.assertEqual(self._days(series, {}), ())


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.plan = cls.script.load_plan(cls.script.PLANS[NAME][0])
        cls.policies = {
            "registry_config": {},
            "edge_policy": _load(cls.plan["decision"]["edge_policy"]),
            "strategy_config": _load(cls.plan["rules"]["risk_config"]),
        }
        cls.small = copy.deepcopy(cls.plan)
        cls.small["gates"].update(
            minimum_judged_coins=3, best_coins_removed=1, minimum_trades_per_year=1
        )
        cls.symbols = cls.plan["data"]["symbols"][:4]

    def _evaluate(self, rate):
        pairs = [_pair(s, DAYS, rate, seed=i) for i, s in enumerate(self.symbols)]
        spot = {symbol: rows for _, one in pairs for symbol, rows in one.items()}
        return hedged.evaluate(
            series=[series for series, _ in pairs], spot=spot, proposal=self.small, **self.policies
        )

    def test_funding_that_changes_sign_passes_and_beats_always_hedged(self) -> None:
        report = self._evaluate(lambda i: 0.0003 if i % 360 < 200 else -0.0002)
        result = report["result"]
        self.assertEqual(report["outcome"], "EARLIER_YEARS_TEST")
        self.assertTrue(all(result["checks"].values()))
        self.assertGreater(result["result_parts"]["funding_usd"], 0)
        self.assertEqual(len(report["setting_year_return_pct"]), 8)
        self.assertFalse(any(report["authority"].values()))

    def test_funding_below_the_costs_is_rejected(self) -> None:
        report = self._evaluate(lambda i: 0.0003 if i % 24 < 12 else -0.0003)
        self.assertEqual(report["outcome"], "REJECT")
        self.assertFalse(report["result"]["checks"]["profit_in_every_year"])

    def test_a_coin_outside_the_plan_is_refused(self) -> None:
        series, spot = _pair("NOT_IN_THE_PLAN", 200)
        with self.assertRaises(hedged.HedgedFundingError):
            hedged.evaluate(series=[series], spot=spot, proposal=self.plan, **self.policies)

    def test_the_shared_panel_runs_this_account(self) -> None:
        series, spot = _pair(self.symbols[0], DAYS)
        coins = panel.eligible_coins([series], self.plan["eligibility"])
        candidate = hedged.settings(self.plan)[0]
        runner = panel._Runner(
            coins, self.plan, None,
            panel.Strategies(
                (candidate,), frozenset(), partial(hedged.hold_days, spot=spot),
                lambda c, r: 0, partial(hedged.run_window, spot=spot, rules=self.plan["rules"]),
            ),
        )
        fold = (shared.utc_ms("2023-08-01T00:00:00Z"), shared.utc_ms("2024-08-01T00:00:00Z"))
        run = _Run(runner, (candidate,), {candidate.candidate_id: runner.plans(candidate)},
                   (fold,), "base")
        # A rule that already holds at the start of the year opens on the first day.
        self.assertGreater(run.panels(0)[0].daily_exposure[0], 0)
        self.assertEqual(run.trades(0), 1)


class _Client:
    def __init__(self, rows):
        self.rows, self.names = rows, []

    def get_klines(self, symbol, interval, *, limit, end_time_ms):
        self.names.append(symbol)
        return [c for c in self.rows if c.time_ms <= end_time_ms][-limit:]


class _Exchange:
    """Answers like the public client, with the same price for both legs."""

    def __init__(self, **_):
        self.coins = {}

    def _coin(self, symbol):
        if symbol not in self.coins:
            self.coins[symbol] = _pair(symbol, DAYS, seed=sum(map(ord, symbol)))[0]
        return self.coins[symbol]

    def get_klines(self, symbol, interval, *, limit, end_time_ms):
        candles = self._coin(symbol.removesuffix("_PERP") + "_PERP").candles
        return candles[: max(0, (end_time_ms - START) // STEP + 1)][-limit:]

    def get_funding_rates(self, symbol, *, limit, end_time_ms):
        return [
            SimpleNamespace(funding_time_ms=p.time_ms, funding_rate=p.rate)
            for p in self._coin(symbol).funding
            if p.time_ms <= end_time_ms
        ][-limit:]


class PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.path = cls.script.PLANS[NAME][0]
        cls.plan = cls.script.load_plan(cls.path)

    def test_the_plan_grants_one_run_and_keeps_the_closed_year(self) -> None:
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        self.assertIn(f"- {NAME}\n", (ROOT / receipt["workflow"]).read_text(encoding="utf-8"))
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"}
        )
        closed = _load("config/pionex_all_coin_evaluation_plan_v0_1.json")
        limit = closed["partitions"]["validation_start_utc"]
        self.assertEqual(self.plan["data"]["end_exclusive_utc"], limit)
        self.assertEqual(self.plan["partitions"]["year_boundaries_utc"][-1], limit)
        self.assertEqual(self.plan["eligibility"], closed["eligibility"])
        self.assertLessEqual(set(self.plan["data"]["symbols"]), set(closed["data"]["symbols"]))
        self.assertEqual(len(self.plan["data"]["symbols"]), self.plan["data"]["coin_count"])
        self.assertEqual(self.plan["monthly_budget_usd"], 0)

    def test_the_workflow_script_reads_both_markets(self) -> None:
        plan = copy.deepcopy(self.plan)
        plan["data"]["symbols"] = plan["data"]["symbols"][:2]
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(self.script, "PionexPublicClient", _Exchange),
            mock.patch.object(self.script, "load_plan", return_value=plan),
            mock.patch.dict("os.environ", hosted),
            mock.patch("sys.argv", ["x", "--plan", NAME, "--output", f"{folder}/report.json"]),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            self.assertEqual(self.script.main(), 0)
            report = json.loads(Path(folder, "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["schema"], "qookey-hedged-funding-report-v0.1")
        self.assertEqual(report["coverage"]["coins_with_spot_candles"], 2)
        self.assertEqual(
            [row["symbol"] for row in report["run"]["sources"]],
            [*plan["data"]["symbols"], *(s.removesuffix("_PERP") for s in plan["data"]["symbols"])],
        )
        self.assertEqual(report["outcome"], "REJECT")  # Two coins are not enough.

    def test_eight_settings_are_fixed(self) -> None:
        found = hedged.settings(self.plan)
        self.assertEqual(len({c.candidate_id for c in found}), 8)
        changed = copy.deepcopy(self.plan)
        changed["strategy"]["parameters"]["lookback_days"].append(14)
        with self.assertRaises(hedged.HedgedFundingError):
            hedged.settings(changed)

    def test_spot_candles_are_read_from_the_spot_pair(self) -> None:
        series, _ = _pair("BTC_USDT_PERP", 200)
        client = _Client(series.candles)
        data = {**self.plan["data"], "symbols": ["BTC_USDT_PERP"],
                "end_exclusive_utc": "2023-07-20T00:00:00Z"}
        spot, receipts, requests = hedged.load_spot(client, data, sleep=lambda s: None)
        self.assertEqual(set(client.names), {"BTC_USDT"})
        self.assertEqual(len(spot["BTC_USDT_PERP"]), 200 * 6)
        self.assertEqual((receipts[0]["candles"], requests), (1200, 3))


if __name__ == "__main__":
    unittest.main()
