from __future__ import annotations

import importlib.util
import json
import math
import random
import unittest
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from crypto_autopilot.models import Candle
from crypto_autopilot.research import market_state_selection_v0_1 as market
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

ROOT = Path(__file__).resolve().parents[1]
START = shared.utc_ms("2024-01-01T00:00:00Z")
PLAN = "market-state-v0-1"


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _script():
    path = ROOT / "scripts/run_trend_family_evaluation_v0_1.py"
    spec = importlib.util.spec_from_file_location("run_trend_family_evaluation_v0_1", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _noise(days: int, seed: int = 1, symbol: str = "BTCUSDT") -> shared.SymbolSeries:
    rng = random.Random(seed)
    price, candles = 100.0, []
    for i in range(days * 96):
        close = 100 * math.exp(0.08 * math.sin(i / 150) + rng.gauss(0, 0.002))
        high, low = max(price, close) + 0.1, min(price, close) - 0.1
        candles.append(
            Candle(START + i * shared.STEP_MS, price, high, low, close, rng.uniform(1, 3))
        )
        price = close
    return shared.SymbolSeries(symbol, tuple(candles), ())


class MarketStateSelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        script = _script()
        self.plan = script.load_plan(script.PLANS[PLAN][0])
        self.registry = _load("config/strategy_research_loop_v0_1.json")
        self.trials = market.price.load_trials(self.plan, self.registry)
        self.by_id = {c.candidate_id: c for c in self.trials}
        self.risk = shared.risk_from_config(_load("config/strategy_v0_1.json"))

    def _few(self):
        return [
            c
            for family in ("trend_following", "breakout", "mean_reversion")
            for c in [t for t in self.trials if t.family == family][:2]
        ]

    def test_states_use_closed_bars_and_wait_for_confirmation(self) -> None:
        full = _noise(80)
        rule = self.plan["market_state"]
        states = market.market_states(full, rule)
        early = market.market_states(shared._until(full, START + 60 * shared.DAY_MS), rule)
        self.assertEqual(early, states[: len(early)])
        # EMA200 needs 200 bars, then six equal bars confirm the first state.
        self.assertEqual(set(states[:204]), {None})
        self.assertGreater(len(set(states)), 2)
        for i in range(205, len(states)):
            if states[i] != states[i - 1]:
                self.assertNotIn(states[i], states[i - 5 : i])

    def test_a_signal_sees_only_a_finished_four_hour_bar(self) -> None:
        series = _noise(1)
        last_bar = START + 15 * shared.STEP_MS
        self.assertEqual(market._state_bar(series, last_bar - shared.STEP_MS), -1)
        self.assertEqual(market._state_bar(series, last_bar), 0)

    def _sums(self, **returns):
        """One state with the given (return, trades) per year for each candidate."""

        empty = [[0.0, 0]] * 3
        return {
            name: {"UP": [list(cell) for cell in cells], "DOWN": empty, "RANGE": empty, None: empty}
            for name, cells in returns.items()
        }

    def test_the_choice_learns_from_past_years_only(self) -> None:
        sums = self._sums(
            steady=[(0.1, 30), (0.1, 30), (0.0, 30)],
            later=[(-0.1, 30), (9.0, 30), (9.0, 30)],
            thin=[(5.0, 29), (5.0, 29), (5.0, 29)],
        )
        self.assertEqual(market.choose(sums, 1, 30), {"UP": "steady", "DOWN": None, "RANGE": None})
        # A losing first year keeps "later" out in the second step as well.
        self.assertEqual(market.choose(sums, 2, 30)["UP"], "steady")
        self.assertEqual(market.choose_single(sums, 2, 30), "steady")
        self.assertAlmostEqual(market.walk_forward_score(sums, (1, 2), 30), 0.1)

    def test_only_labels_that_matter_beat_shifted_labels(self) -> None:
        rng = random.Random(3)
        size = 3 * 365 * 6
        labels = []
        while len(labels) < size:
            labels.extend([rng.choice(market.STATES)] * rng.randint(20, 80))
        labels = labels[:size]

        def percentile(value):
            rows = tuple(
                (0, bar * 3 // size, bar, value(labels[bar], rng)) for bar in range(0, size, 4)
            )
            return market.shift_percentile(
                market.TradeTable({"a": rows}),
                [labels],
                years=3,
                test_years=(1, 2),
                minimum_trades=30,
                shifts=100,
            )

        self.assertGreaterEqual(percentile(lambda state, _: 0.01 if state == "UP" else -0.01), 95)
        self.assertLess(percentile(lambda _, r: r.gauss(0, 0.01)), 95)

    def test_one_symbol_never_holds_two_positions(self) -> None:
        series = _noise(120)
        states = market.market_states(series, self.plan["market_state"])
        few = self._few()
        choice = dict(zip(market.STATES, (few[0].candidate_id, few[2].candidate_id, None)))
        seen = {}

        def record(runs, limit):
            seen["trades"] = [(t, i) for i, run in runs.items() for t in run.trades]
            return original(runs, limit)

        original = market._first_conflict
        with mock.patch.object(market, "_first_conflict", side_effect=record):
            result = market.run_choice(
                series,
                states,
                choice,
                self.by_id,
                start_ms=START,
                end_ms=START + 120 * shared.DAY_MS,
                cost=self.plan["costs_bps_per_side"]["base"],
                rules=self.plan["rules"],
                risk=self.risk,
            )
        trades = sorted(seen["trades"], key=lambda row: row[0].entry_time_ms)
        self.assertEqual(result.trade_count, len(trades))
        self.assertEqual({i for _, i in trades}, {few[0].candidate_id, few[2].candidate_id})
        for (first, _), (second, _) in zip(trades, trades[1:]):
            self.assertGreater(second.entry_time_ms, first.exit_time_ms)
        for trade, candidate_id in trades:
            state = states[market._state_bar(series, trade.signal_time_ms)]
            self.assertEqual(choice[state], candidate_id)
        days = Counter(t.entry_time_ms // shared.DAY_MS for t, _ in trades)
        self.assertLessEqual(max(days.values()), self.risk.max_new_trades_per_day)

    def _evaluate(self, percentile, choice):
        stamps = [
            datetime.fromtimestamp((START + n * shared.DAY_MS) / 1000, timezone.utc)
            .isoformat()
            .replace("+00:00", "Z")
            for n in (0, 60, 90, 120, 160)
        ]
        self.plan["partitions"] = {
            "update_fold_boundaries_utc": stamps[:4],
            "update_end_exclusive_utc": stamps[3],
            "validation_start_utc": stamps[3],
            "validation_end_exclusive_utc": stamps[4],
        }
        few = self._few()
        chosen = {s: few[4].candidate_id if choice else None for s in market.STATES}
        with (
            mock.patch.object(market.price, "load_trials", return_value=few),
            mock.patch.object(market, "shift_percentile", return_value=percentile),
            mock.patch.object(market, "choose", return_value=chosen),
            mock.patch.object(market, "choose_single", return_value=None),
        ):
            return market.evaluate(
                series=[_noise(160, n, s) for n, s in enumerate(self.plan["data"]["symbols"])],
                proposal=self.plan,
                registry_config=self.registry,
                selection_policy={},
                edge_policy=_load("config/strategy_edge_validation_v0_1.json"),
                strategy_config=_load("config/strategy_v0_1.json"),
            )

    def test_cash_or_lucky_labels_keep_the_validation_year_closed(self) -> None:
        for percentile, choice in ((100.0, False), (94.9, True)):
            with mock.patch.object(market, "_validate") as validate:
                report = self._evaluate(percentile, choice)
                validate.assert_not_called()
            self.assertFalse(report["validation_opened"])
            row = next(iter(report["candidates"].values()))
            self.assertEqual(set(row["by_market_state"]), set(market.STATES))
            self.assertIn("cost_breakdown", row)
            self.assertEqual(report["outcome"], "REJECT")

    def test_the_selector_is_validated_as_one_more_trial(self) -> None:
        # Mean reversion profits on this synthetic wave before costs.
        free = {"fee": 0.0, "slippage": 0.0}
        self.plan["costs_bps_per_side"] = {"base": free, "stress": free}
        with mock.patch.object(
            market, "validate_strategy_edge", return_value={"verdict": "PASS"}
        ) as edge:
            report = self._evaluate(95.0, True)
        self.assertTrue(report["validation_opened"], report["gates"])
        self.assertEqual(set(report["validation"]), set(self.plan["data"]["symbols"]))
        evidence = edge.call_args.args[0]
        self.assertEqual(evidence.selected_candidate_id, market.SELECTOR_ID)
        self.assertEqual(len(evidence.candidate_ids), 7)
        self.assertEqual(len(evidence.update_returns_matrix), 60)
        self.assertEqual(report["outcome"], "FORWARD_SHADOW_REVIEW")
        self.assertFalse(any(report["authority"].values()))


if __name__ == "__main__":
    unittest.main()
