"""Check the existing synthetic trend batch at the signal and execution boundaries."""
import json
import unittest

from crypto_autopilot.backtest import run_long_backtest
from crypto_autopilot.strategy_research_loop import build_candidate_registry
from scripts.run_synthetic_paper_batch import CONFIG, SYMBOL, _fixture, _fixture_plans


def reference_times(bars, parameters):
    """Direct window slices, with no cumulative sums or signal generator state."""
    fast = parameters["fast_window"]
    slow = parameters["slow_window"]
    count = parameters["confirmation_bars"]
    closes = [bar.close for bar in bars]
    above = [False] * (slow - 1)
    for end in range(slow, len(bars) + 1):
        above.append(sum(closes[end-fast:end]) * slow > sum(closes[end-slow:end]) * fast)
    return [bars[i].time_ms for i in range(slow + count - 2, len(bars))
            if all(above[i-count+1:i+1]) and not above[i-count]]


class SyntheticTrendClockTests(unittest.TestCase):
    def test_all_intraday_fixtures_stop_at_signal_and_fill_only_next_bar(self):
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        self.assertIs(config["execution"]["repository_validation_and_synthetic_fixtures_authorized"], True)
        grid = [candidate for candidate in build_candidate_registry(config).candidates
                if candidate.family == "trend_following" and candidate.horizon == "INTRADAY"]
        self.assertEqual(len({item.candidate_id for item in grid}), 8)
        for case in ("flat", "triangle", "collision"):
            bars = _fixture(case)
            for item in grid:
                with self.subTest(case=case, candidate=item.candidate_id):
                    self.check_clock(bars, dict(item.parameters), case)

    def check_clock(self, bars, parameters, case):
        consumed = []

        def stream():
            for bar in bars:
                consumed.append(bar.time_ms)
                yield bar

        plans = []
        for plan in _fixture_plans(stream(), parameters):
            # Even reading and discarding a later candle must fail this check.
            self.assertEqual(consumed[-1], plan.signal_time_ms)
            plans.append(plan)
        self.assertEqual(len(consumed), len(bars))
        self.assertEqual([p.signal_time_ms for p in plans], reference_times(bars, parameters))
        if case == "flat":
            self.assertFalse(plans)
            return

        self.assertTrue(plans)
        first = plans[0]
        end = consumed.index(first.signal_time_ms) + 1
        prefix = bars[:end]
        self.assertEqual(list(_fixture_plans(prefix[:-1], parameters)), [])
        self.assertEqual(list(_fixture_plans(prefix, parameters)), [first])
        closed = run_long_backtest(candles_by_symbol={SYMBOL: prefix}, plans=[first])
        self.assertFalse(closed.trades)
        self.assertEqual(closed.rejected_plans, ((first.plan_id, "no_future_entry_bar"),))
        self.assertEqual(closed.final_equity_usd, closed.initial_equity_usd)

        extended = run_long_backtest(candles_by_symbol={SYMBOL: bars[:end+1]}, plans=[first])
        self.assertEqual(extended.rejected_plans, ())
        self.assertEqual(len(extended.trades), 1)
        trade = extended.trades[0]
        self.assertEqual(trade.entry_time_ms, bars[end].time_ms)
        self.assertEqual(trade.raw_entry_price, bars[end].open)
        if case == "collision":
            self.assertEqual(trade.exit_reason, "stop_same_bar_collision")
