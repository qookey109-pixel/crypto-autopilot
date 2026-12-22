from __future__ import annotations

import dataclasses
import importlib.util
import json
import math
import random
import unittest
from pathlib import Path

from crypto_autopilot.backtest import FundingPoint, LongTradePlan
from crypto_autopilot.models import Candle
from crypto_autopilot.research import channel_2140_methods_v0_1 as methods
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import short_and_grid_windows_v0_1 as windows
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

ROOT = Path(__file__).resolve().parents[1]
START = shared.utc_ms("2024-01-01T00:00:00Z")
STEP = panel.STEP_MS
RUN = "channel-2140-methods-v0-1"
FREE = {"fee": 0.0, "slippage": 0.0}
COST = {"fee": 5.0, "slippage": 5.0}


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _script():
    name = "run_trend_family_evaluation_v0_1"
    spec = importlib.util.spec_from_file_location(name, ROOT / f"scripts/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCRIPT = _script()
PATH, EVALUATE = SCRIPT.PLANS[RUN]
PLAN = SCRIPT.load_plan(PATH)
RISK = shared.risk_from_config(_load("config/strategy_v0_1.json"))


def _series(bars, funding=()) -> shared.SymbolSeries:
    """Candles from (open, high, low, close), filled up to whole days."""

    bars = list(bars)
    bars += [(bars[-1][3],) * 4] * (-len(bars) % 6)
    candles = tuple(Candle(START + i * STEP, *bar, 1.0) for i, bar in enumerate(bars))
    return shared.SymbolSeries("A", candles, tuple(funding), STEP)


def _walk(seed: int, days: int, step: float = 0.02) -> shared.SymbolSeries:
    rng, price, bars = random.Random(seed), 100.0, []
    for _ in range(days * 6):
        before, price = price, price * math.exp(rng.gauss(0, step))
        high = max(before, price) * (1 + 0.4 * step * rng.random())
        low = min(before, price) * (1 - 0.4 * step * rng.random())
        bars.append((before, high, low, price))
    return _series(bars)


def _run(series, plans, cost=FREE, minutes=480 * 60) -> shared.WindowResult:
    return windows.run_window(
        series,
        plans,
        start_ms=START,
        end_ms=series.candles[-1].time_ms + STEP,
        cost=cost,
        maximum_holding_minutes=minutes,
        risk=RISK,
    )


class ShortWindowTests(unittest.TestCase):
    def test_a_short_is_the_long_of_the_engine_upside_down(self) -> None:
        # With mirrored prices and no costs, both must agree trade by trade.
        series, mirror = _walk(3, 200, 0.01), 400.0
        flipped = _series(
            (mirror - c.open, mirror - c.low, mirror - c.high, mirror - c.close)
            for c in series.candles
        )
        shorts, longs = [], []
        for i in range(10, len(series.candles) - 6, 7):
            time_ms, close = series.candles[i].time_ms, series.candles[i].close
            stop, target = close + 3 + i % 4, close - 5 - i % 3
            shorts.append(windows.ShortTradePlan(f"{i:05}", "A", time_ms, stop, target))
            longs.append(LongTradePlan(f"{i:05}", "A", time_ms, mirror - stop, mirror - target))
        # Leverage depends on the price level, so the cap is moved out of the way.
        risk = dataclasses.replace(RISK, max_leverage=100.0)
        options = {
            "start_ms": START,
            "end_ms": series.candles[-1].time_ms + STEP,
            "cost": FREE,
            "maximum_holding_minutes": 10 * 24 * 60,
            "risk": risk,
        }
        short = windows.run_window(series, shorts, **options)
        long = shared.run_window(flipped, longs, **options)
        self.assertGreater(short.trade_count, 30)
        self.assertGreater(len({t.exit_reason for t in short.trades}), 2)
        for a, b in zip(short.trades, long.trades, strict=True):
            self.assertEqual(
                (a.plan_id, a.exit_time_ms, a.exit_reason),
                (b.plan_id, b.exit_time_ms, b.exit_reason),
            )
            self.assertAlmostEqual(a.net_pnl_usd, b.net_pnl_usd, places=3)
        for a, b in zip(short.daily_returns, long.daily_returns, strict=True):
            self.assertAlmostEqual(a, b, places=6)
        self.assertLessEqual(max(short.daily_exposure), 0)
        self.assertLess(min(short.daily_exposure), 0)

    def test_costs_and_funding_of_one_short(self) -> None:
        funding = [FundingPoint("A", START + n * STEP, 0.001) for n in (1, 2, 3)]
        series = _series([(100,) * 4, (100,) * 4, (100, 100, 89, 90)], funding)
        (trade,) = _run(series, [windows.ShortTradePlan("p", "A", START, 110.0, 90.0)], COST).trades
        entry, leave = 100 * 0.9995, 90 * 1.0005
        size = 100 / (110 - entry)
        self.assertAlmostEqual(trade.quantity, -size, places=6)
        self.assertAlmostEqual(trade.fees_usd, size * (entry + leave) * 0.0005, places=6)
        # Funding at the entry counts as settled. The exit candle still pays the short.
        self.assertAlmostEqual(trade.funding_usd, -size * entry * 0.001, places=6)
        self.assertAlmostEqual(
            trade.net_pnl_usd, size * (entry - leave) - trade.fees_usd - trade.funding_usd
        )

    def test_the_stop_comes_first_and_a_gap_costs_more(self) -> None:
        plan = [windows.ShortTradePlan("p", "A", START, 110.0, 90.0)]
        both = _run(_series([(100,) * 4, (100, 111, 89, 100)]), plan).trades[0]
        self.assertEqual(both.exit_reason, "stop_same_bar_collision")
        self.assertAlmostEqual(both.r_multiple, -1)
        gap = _run(_series([(100,) * 4, (100,) * 4, (120, 121, 119, 120)]), plan).trades[0]
        self.assertEqual((gap.exit_reason, gap.raw_exit_price), ("stop_gap", 120))
        self.assertAlmostEqual(gap.r_multiple, -2)

    def test_a_short_never_loses_more_than_the_account(self) -> None:
        plan = [windows.ShortTradePlan("p", "A", START, 101.0, 90.0)]
        result = _run(_series([(100,) * 4, (100,) * 4, (5_000,) * 4]), plan)
        self.assertEqual(result.trades[0].exit_reason, "account_lost")
        self.assertAlmostEqual(result.return_pct, -99)

    def test_the_leverage_cap_rejects_a_short(self) -> None:
        plan = [windows.ShortTradePlan("p", "A", START, 100.2, 90.0)]
        result = _run(_series([(100,) * 4] * 6), plan)
        self.assertEqual(result.rejected_plans, (("required_leverage_exceeds_cap", 1),))


class GridWindowTests(unittest.TestCase):
    PLAN = windows.GridPlan("g", "A", START, (100.0, 110.0, 120.0, 130.0, 140.0), 90.0)

    def _grid(self, *bars, cost=FREE, funding=(), plan=None) -> shared.WindowResult:
        return _run(_series([(bars[0][0],) * 4, *bars], funding), [plan or self.PLAN], cost)

    def test_each_round_trip_earns_one_cell(self) -> None:
        # Start at 125: only the unit of the cell 130 to 140 is bought at once.
        result = self._grid(
            (125, 125, 119, 119),  # buys at 120
            (119, 131, 119, 131),  # sells it at 130
            (131, 131, 119, 119),  # buys at 120 again
            (119, 141, 119, 141),  # sells at 130 and 140, and the grid ends
        )
        (trade,) = result.trades
        units = 100 / ((100 - 90) + (110 - 90) + (120 - 90) + (125 - 90))
        self.assertAlmostEqual(trade.net_pnl_usd, units * (10 + 10 + 15), places=6)
        self.assertEqual(trade.exit_reason, "target")
        self.assertAlmostEqual(result.return_pct, trade.net_pnl_usd / 100)

    def test_the_worst_case_is_one_percent_and_buying_ends_there(self) -> None:
        falling = [(p, p, p - 5, p - 5) for p in range(125, 60, -5)]
        (trade,) = self._grid(*falling, *[(60, 145, 60, 145)] * 6).trades
        self.assertEqual(trade.exit_reason, "stop")
        self.assertAlmostEqual(trade.r_multiple, -1, places=6)
        self.assertAlmostEqual(trade.risk_usd, 100)
        self.assertLess(trade.notional_usd, 10_000 * RISK.max_leverage)

    def test_the_shortest_path_inside_a_candle_is_used(self) -> None:
        # A rising candle visits its low first, a falling one its high first.
        rising = self._grid((121, 131, 119, 125), (125, 141, 125, 141)).trades[0]
        falling = self._grid((121, 131, 119, 120.5), (120.5, 141, 120.5, 141)).trades[0]
        units = rising.quantity / 4
        self.assertAlmostEqual(rising.net_pnl_usd, units * (10 + 19), places=6)
        self.assertAlmostEqual(falling.net_pnl_usd, units * (10 + 19), places=6)
        # A candle that reaches the stop gets no credit for its high.
        stopped = self._grid((121, 139, 89, 121)).trades[0]
        self.assertAlmostEqual(stopped.r_multiple, -1, places=6)

    def test_costs_on_every_fill_and_funding_on_held_units(self) -> None:
        bars = [(125, 125, 119, 119), (119, 141, 119, 141)]
        free = self._grid(*bars).trades[0]
        paid = self._grid(*bars, cost=COST).trades[0]
        unit = paid.quantity / 4
        traded = unit * (125 + 120 + 130 + 140)
        self.assertAlmostEqual(paid.slippage_cost_usd, traded * 0.0005, places=6)
        self.assertAlmostEqual(paid.fees_usd, traded * 0.0005, places=3)
        self.assertLess(paid.r_multiple, free.r_multiple)
        funding = [FundingPoint("A", START + 2 * STEP, 0.01)]
        charged = self._grid(*bars, funding=funding).trades[0]
        self.assertAlmostEqual(charged.funding_usd, charged.quantity / 4 * 2 * 119 * 0.01)
        self.assertAlmostEqual(charged.net_pnl_usd, free.net_pnl_usd - charged.funding_usd)

    def test_daily_returns_add_up_to_the_result(self) -> None:
        series, plans = _walk(5, 300), []
        for i in range(5, len(series.candles), 40):
            close = series.candles[i].close
            lines = tuple(close * v for v in (0.9, 0.95, 1.0, 1.05, 1.1))
            time_ms = series.candles[i].time_ms
            plans.append(windows.GridPlan(f"{i:05}", "A", time_ms, lines, close * 0.85))
        result = _run(series, plans, COST)
        self.assertGreater(result.trade_count, 20)
        self.assertAlmostEqual(panel._compound_pct(result.daily_returns), result.return_pct)
        self.assertGreaterEqual(min(result.daily_exposure), 0)
        self.assertLessEqual(max(result.daily_exposure), RISK.max_leverage)

    def test_a_grid_outside_its_range_or_without_a_fill_is_no_trade(self) -> None:
        outside = self._grid(*[(145,) * 4] * 5)
        self.assertEqual(outside.rejected_plans, (("start_outside_range", 1),))
        unused = self._grid((135, 141, 135, 141), *[(141,) * 4] * 5)
        self.assertEqual((unused.trade_count, unused.return_pct), (0, 0))
        self.assertEqual(unused.rejected_plans, (("never_filled", 1),))

    def test_a_grid_needs_rising_lines_above_its_stop(self) -> None:
        for lines, stop in (((100.0, 90.0, 110.0), 80.0), ((100.0, 110.0, 120.0), 100.0)):
            with self.assertRaises(ValueError):
                windows.GridPlan("g", "A", START, lines, stop)


class PlanRuleTests(unittest.TestCase):
    def _candidate(self, family: str, horizon: str = "SWING", **parameters):
        return next(
            c
            for c in methods.method_candidates(PLAN)
            if (c.family, c.horizon) == (family, horizon) and dict(c.parameters) == parameters
        )

    def _shorts(self, *after, family: str = methods.SHORT, extension: float = 1.0):
        """A swing high at 120.5 and a low at 99.5, then the given closes."""

        closes = [*range(100, 121, 2), *range(118, 99, -2), *range(102, 119, 2), *after]
        # Wicks grow a little, because equal highs are no swing points.
        bars = [(c, c + 0.5, c - 0.5, c) for c in closes]
        candidate = self._candidate(family, swing_bars=3, target_extension=extension)
        return methods.build_plans(_series(bars), candidate, PLAN["rules"])

    def test_a_failed_break_sells_with_its_peak_as_stop(self) -> None:
        (plan,) = self._shorts(122, 125, 121, 118, 116, 114)
        self.assertEqual(plan.stop_price, 125.5)
        self.assertAlmostEqual(plan.target_price, 99.5)
        # The signal is the first close below 120.5: the fourth close after 118.
        self.assertEqual(plan.signal_time_ms, START + 33 * STEP)
        (near,) = self._shorts(122, 125, 121, 118, 116, 114, extension=0.786)
        self.assertAlmostEqual(near.target_price, 120.5 * (99.5 / 120.5) ** 0.786)

    def test_a_break_that_holds_gives_no_short(self) -> None:
        self.assertEqual(self._shorts(122, 125, 126, 127, 128, 129, 130, 118, 116), ())
        self.assertEqual(self._shorts(119, 118, 117, 116, 115), ())

    def test_the_control_needs_a_wick_without_a_close_above(self) -> None:
        self.assertEqual(self._shorts(122, 125, 121, 118, family=methods.SHORT_CONTROL), ())
        # The candle at 120.2 reaches 120.7 and closes below 120.5.
        (plan,) = self._shorts(120.2, 118, 116, family=methods.SHORT_CONTROL)
        self.assertAlmostEqual(plan.stop_price, 120.7)
        self.assertEqual(self._shorts(120.2, 118, 116), ())

    def _wave(self, bars: int, drift: float = 0.0, height: float = 0.10) -> shared.SymbolSeries:
        closes = [
            100 * math.exp(height * math.sin(i * math.tau / 24) + drift * i) for i in range(bars)
        ]
        opens = [closes[0], *closes]
        return _series(
            (o, max(o, c) * 1.0005, min(o, c) * 0.9995, c) for o, c in zip(opens, closes)
        )

    def _grids(self, series, family: str = methods.GRID):
        candidate = self._candidate(family, range_bars=60, cells=4)
        return methods.build_plans(series, candidate, PLAN["rules"])

    def test_a_sideways_range_starts_one_grid(self) -> None:
        series = self._wave(120)
        (grid,) = self._grids(series)
        self.assertEqual(len(grid.lines), 5)
        self.assertAlmostEqual(grid.lines[0], 100 * math.exp(-0.10) * 0.9995, places=2)
        self.assertAlmostEqual(grid.lines[-1], 100 * math.exp(0.10) * 1.0005, places=2)
        steps = {round(b / a, 9) for a, b in zip((grid.stop_price, *grid.lines), grid.lines)}
        self.assertEqual(len(steps), 1)
        (hold,) = self._grids(series, methods.GRID_CONTROL)
        self.assertIsInstance(hold, LongTradePlan)
        self.assertEqual(
            (hold.stop_price, hold.signal_time_ms), (grid.stop_price, grid.signal_time_ms)
        )
        self.assertAlmostEqual(hold.target_price, grid.lines[-1])

    def test_a_trend_or_a_narrow_range_starts_none(self) -> None:
        self.assertEqual(self._grids(self._wave(240, drift=0.01)), ())
        self.assertEqual(self._grids(self._wave(240, height=0.015)), ())

    def test_later_prices_never_change_earlier_plans(self) -> None:
        full = _walk(11, 900)
        early = shared._until(full, START + 600 * shared.DAY_MS)
        seen = dict.fromkeys((*methods.CONTROLS, *methods.CONTROLS.values()), 0)
        for candidate in methods.method_candidates(PLAN):
            before = methods.build_plans(early, candidate, PLAN["rules"])
            after = methods.build_plans(full, candidate, PLAN["rules"])
            self.assertEqual(before, after[: len(before)])
            self.assertTrue(
                all(p.signal_time_ms >= early.candles[-1].time_ms for p in after[len(before) :])
            )
            seen[candidate.family] += len(before)
        self.assertGreater(min(seen.values()), 0)


class RunTests(unittest.TestCase):
    def test_long_plans_give_the_same_result_as_before(self) -> None:
        series = _walk(2, 400)
        trials = methods.strategies(PLAN, _load("config/strategy_research_loop_v0_1.json")).trials
        candidate = next(c for c in trials if c.family == "trend_following")
        plans = methods.build_plans(series, candidate, PLAN["rules"])
        self.assertTrue(plans)
        options = {
            "start_ms": START,
            "end_ms": series.candles[-1].time_ms + STEP,
            "cost": COST,
            "maximum_holding_minutes": 480 * 60,
            "risk": RISK,
        }
        self.assertEqual(
            windows.run_window(series, plans, **options),
            shared.run_window(series, plans, **options),
        )
        self.assertIs(panel.Strategies((), frozenset()).run_window, shared.run_window)

    def test_an_open_short_counts_outside_the_eligible_months(self) -> None:
        result = shared.WindowResult(0.0, 1, (), (0.1, 0.1), (-0.5, 0.0))
        window = panel.CoinWindow("A", 0, (False, False), (0.0, 0.0), result)
        self.assertEqual(panel.combine([window], 2).daily_returns, (0.1, 0.0))

    def test_data_costs_and_gates_come_from_the_all_coin_plan(self) -> None:
        base, own = _load(PLAN["shared_plan"]), _load(PATH)
        names = ("data", "partitions", "eligibility", "costs_bps_per_side", "breadth_gate")
        for name in (*names, "delisted_check", "selection", "trial_registry"):
            self.assertEqual(PLAN[name], base[name])
        self.assertEqual(
            PLAN["decision"], {**base["decision"], "edge_policy": own["edge_policy"]}
        )
        self.assertFalse(set(own["rules"]) & set(base["rules"]))
        for name, value in {**base["rules"], **own["rules"]}.items():
            self.assertEqual(PLAN["rules"][name], value)

    def test_every_trial_on_this_history_is_counted(self) -> None:
        count, own = PLAN["candidate_count"], methods.method_candidates(PLAN)
        strategies = methods.strategies(PLAN, _load("config/strategy_research_loop_v0_1.json"))
        self.assertEqual(len({c.candidate_id for c in strategies.trials}), count["all_trials"])
        self.assertEqual(len(own), count["methods"])
        for method, control in methods.CONTROLS.items():
            members, same = ([c for c in own if c.family == family] for family in (method, control))
            self.assertEqual(
                [(c.horizon, c.parameters) for c in members],
                [(c.horizon, c.parameters) for c in same],
            )
            self.assertEqual({len(shared._neighbors(members, c)) for c in members}, {2})
        budget = _load("config/strategy_trial_budget_pionex_v0_1.json")
        trials = {a["name"]: a["trials"] for a in budget["allocations"]}
        self.assertEqual(trials["channel_2140_methods"], len(own))
        self.assertLessEqual(sum(trials.values()), budget["maximum_trials"])

    def test_one_report_for_both_methods(self) -> None:
        series, start = [], shared.utc_ms("2023-01-01T00:00:00Z") - START
        for n, symbol in enumerate(PLAN["data"]["symbols"][:2]):
            moved = (
                dataclasses.replace(c, time_ms=c.time_ms + start, volume=1e6)
                for c in _walk(20 + n, 960).candles
            )
            series.append(shared.SymbolSeries(symbol, tuple(moved), (), STEP))
        report = EVALUATE(
            series=series,
            load_delisted=lambda: [],
            proposal=PLAN,
            registry_config=_load("config/strategy_research_loop_v0_1.json"),
            selection_policy=_load(PLAN["selection"]["policy"]),
            edge_policy=_load(PLAN["decision"]["edge_policy"]),
            strategy_config=_load(PLAN["rules"]["risk_config"]),
        )
        self.assertEqual(report["schema"], "qookey-channel-2140-methods-evaluation-report-v0.1")
        self.assertEqual(report["trial_count"], 136)
        self.assertEqual(
            set(report["comparison"]),
            {f"{m}:{h}" for m in methods.CONTROLS for h in PLAN["horizons"]},
        )
        selectable = {
            f"{m}:{h}" for m in PLAN["acceptance"]["selectable"] for h in PLAN["horizons"]
        }
        for name, group in report["groups"].items():
            compared = group["selection"]["status"] == "COMPARISON_ONLY"
            self.assertEqual(compared, name not in selectable)
        for name in selectable:
            rows = report["groups"][name]["candidates"].values()
            self.assertGreater(max(row["total_trades"] for row in rows), 0)
        self.assertFalse(any(report["authority"].values()))
        json.dumps(report)

    def test_the_method_must_beat_its_control_in_every_year(self) -> None:
        def groups(returns):
            return {
                f"{family}:SWING": {"candidates": {"a": {"fold_return_pct": values}}}
                for family, values in ((methods.GRID, returns), (methods.GRID_CONTROL, [1.0, 1.0]))
            }

        for returns, better in (([2.0, 1.5], True), ([9.0, 0.5], False)):
            result = methods.compare_with_control(groups(returns), methods.GRID, "SWING")
            self.assertEqual(result["better_than_control"], better)

    def test_the_receipt_approves_one_paper_free_run(self) -> None:
        allowed = {"execution_authorized", "provider_access_authorized", "workflow_created"}
        granted = {name for name, value in PLAN["authority"].items() if value}
        self.assertEqual(granted, allowed)
        receipt = _load(PLAN["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (PATH, 1))
        self.assertIn("real_money_order", receipt["not_authorized"])
        workflow = (ROOT / receipt["workflow"]).read_text(encoding="utf-8")
        self.assertIn(f"- {RUN}\n", workflow)


if __name__ == "__main__":
    unittest.main()
