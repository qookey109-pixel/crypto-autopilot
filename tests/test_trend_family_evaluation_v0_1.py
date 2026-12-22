from __future__ import annotations

import copy
import importlib.util
import json
import math
import random
import unittest
from datetime import datetime, timezone
from http.client import IncompleteRead
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import trend_family_evaluation_v0_1 as trend
from crypto_autopilot.risk import RiskConfig

ROOT = Path(__file__).resolve().parents[1]
START = trend.utc_ms("2024-01-01T00:00:00Z")
FREE = {"fee": 0.0, "slippage": 0.0}


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _script():
    path = ROOT / "scripts/run_trend_family_evaluation_v0_1.py"
    spec = importlib.util.spec_from_file_location("run_trend_family_evaluation_v0_1", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _series(days: int, seed: int = 1, symbol: str = "BTCUSDT") -> trend.SymbolSeries:
    """Synthetic waves with noise, so that averages cross in both directions."""

    rng = random.Random(seed)
    price, candles = 100.0, []
    for i in range(days * 96):
        close = 100 * math.exp(0.08 * math.sin(i / 150) + rng.gauss(0, 0.002))
        high, low = max(price, close) * 1.002, min(price, close) * 0.998
        candles.append(Candle(START + i * trend.STEP_MS, price, high, low, close, 1.0))
        price = close
    funding = tuple(
        FundingPoint(symbol, START + i * 8 * 3_600_000, 0.0001) for i in range(days * 3)
    )
    return trend.SymbolSeries(symbol, tuple(candles), funding)


class TrendFamilyEvaluationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.proposal = _load("config/trend_family_historical_evaluation_proposal_v0_1.json")
        self.registry = _load("config/strategy_research_loop_v0_1.json")
        self.policy = _load("config/zec_strategy_v0_3_selection_policy_v0_1.json")
        self.candidates = trend.trend_candidates(self.proposal, self.registry)

    def _window(self, series, plans, **changes):
        options = {
            "start_ms": START,
            "end_ms": START + len(series.candles) * trend.STEP_MS,
            "cost": self.proposal["costs_bps_per_side"]["base"],
            "maximum_holding_minutes": 12 * 60,
            "risk": RiskConfig(),
            **changes,
        }
        return trend.run_window(series, plans, **options)

    def test_later_prices_never_change_earlier_plans(self) -> None:
        full = _series(40)
        early = trend._until(full, START + 20 * trend.DAY_MS)
        for candidate in (self.candidates[0], self.candidates[12], self.candidates[-1]):
            before = trend.build_plans(early, candidate, self.proposal["rules"])
            after = trend.build_plans(full, candidate, self.proposal["rules"])
            self.assertEqual(before, after[: len(before)])
            self.assertTrue(
                all(p.signal_time_ms >= early.candles[-1].time_ms for p in after[len(before) :])
            )

    def test_a_higher_interval_signal_waits_for_its_bar_to_close(self) -> None:
        swing = next(c for c in self.candidates if c.horizon == "SWING")
        plans = trend.build_plans(_series(60), swing, self.proposal["rules"])
        self.assertTrue(plans)
        for plan in plans:
            self.assertEqual((plan.signal_time_ms + trend.STEP_MS - START) % (4 * 3_600_000), 0)

    def test_confirmation_delays_the_same_cross(self) -> None:
        rules, series = self.proposal["rules"], _series(30)
        one, two = (
            next(
                c
                for c in self.candidates
                if c.horizon == "INTRADAY"
                and dict(c.parameters)
                == {"confirmation_bars": bars, "fast_window": 10, "slow_window": 50}
            )
            for bars in (1, 2)
        )
        first = {p.signal_time_ms for p in trend.build_plans(series, one, rules)}
        second = {p.signal_time_ms for p in trend.build_plans(series, two, rules)}
        self.assertTrue(second)
        self.assertLessEqual({t - trend.STEP_MS for t in second}, first)

    def test_daily_returns_compound_to_the_engine_result(self) -> None:
        series = _series(60)
        for candidate in (self.candidates[0], self.candidates[-1]):
            minutes = trend.holding_minutes(candidate, self.proposal["rules"])
            plans = trend.build_plans(series, candidate, self.proposal["rules"])
            result = self._window(series, plans, maximum_holding_minutes=minutes)
            self.assertGreater(result.trade_count, 0)
            self.assertEqual(len(result.daily_returns), 60)
            compounded = math.prod(1 + value for value in result.daily_returns) - 1
            self.assertAlmostEqual(compounded * 100, result.return_pct, places=5)
            self.assertGreater(max(result.daily_exposure), 0)

    def test_trade_details_add_up_to_the_net_result(self) -> None:
        series = _series(40)
        plans = trend.build_plans(series, self.candidates[0], self.proposal["rules"])
        window = self._window(series, plans)
        details = trend.trade_details({"BTCUSDT": [window]})
        costs = details["cost_breakdown"]
        self.assertAlmostEqual(costs["net_result_usd"], window.return_pct * 100, places=4)
        self.assertAlmostEqual(
            costs["result_before_costs_usd"],
            sum(t.quantity * (t.raw_exit_price - t.raw_entry_price) for t in window.trades),
            places=2,
        )
        self.assertEqual(sum(details["exit_reasons"].values()), window.trade_count)
        self.assertEqual(details["by_symbol"], {"BTCUSDT": [window.return_pct]})

    def test_costs_lower_the_result(self) -> None:
        series = _series(60)
        plans = trend.build_plans(series, self.candidates[0], self.proposal["rules"])
        free = self._window(series, plans, cost=FREE).return_pct
        stress = self._window(
            series, plans, cost=self.proposal["costs_bps_per_side"]["stress"]
        ).return_pct
        self.assertLess(stress, free)

    def test_gaps_and_partial_days_are_rejected(self) -> None:
        series = _series(3)
        for candles in (series.candles[:-1], series.candles[:50] + series.candles[51:]):
            with self.assertRaises(trend.TrendEvaluationError):
                trend.SymbolSeries("BTCUSDT", candles, ())

    def _summaries(self, value) -> dict:
        return {
            c.candidate_id: {
                "worst_fold_return_pct": value(c),
                "median_fold_return_pct": value(c),
                "worst_fold_drawdown_pct": 5.0,
                "fold_trades": [40, 40, 40],
                "total_trades": 120,
            }
            for c in self.candidates
        }

    def test_selection_needs_profit_trades_and_stable_neighbors(self) -> None:
        def status(summaries):
            return trend.select_candidate(self.candidates, summaries, self.policy)["status"]

        self.assertEqual(status(self._summaries(lambda c: -1.0)), "NO_ELIGIBLE_CANDIDATE")
        self.assertEqual(status(self._summaries(lambda c: 2.0)), "CANDIDATE_FROZEN")
        leader = self.candidates[3].candidate_id
        peak = self._summaries(lambda c: 9.0 if c.candidate_id == leader else 1.0)
        self.assertEqual(status(peak), "ISOLATED_PEAK_REJECTED")
        thin = self._summaries(lambda c: 2.0)
        for row in thin.values():
            row["fold_trades"] = [40, 29, 40]
        self.assertEqual(status(thin), "NO_ELIGIBLE_CANDIDATE")
        thin.popitem()
        with self.assertRaises(trend.TrendEvaluationError):
            status(thin)

    def _evaluate(self, select=None, edge=None):
        proposal = copy.deepcopy(self.proposal)
        days = [START + n * trend.DAY_MS for n in (0, 45, 90, 135, 200)]
        stamps = [
            datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat().replace("+00:00", "Z")
            for ms in days
        ]
        proposal["partitions"].update(
            update_fold_boundaries_utc=stamps[:4],
            update_end_exclusive_utc=stamps[3],
            validation_start_utc=stamps[3],
            validation_end_exclusive_utc=stamps[4],
        )
        # Three candidates keep the test short. The registry check runs above.
        few = self.candidates[-3:]
        patches = [mock.patch.object(trend, "trend_candidates", return_value=few)]
        if select:
            patches.append(mock.patch.object(trend, "select_candidate", side_effect=select))
        if edge:
            patches.append(mock.patch.object(trend, "validate_strategy_edge", side_effect=edge))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        symbols = proposal["data"]["symbols"]
        return trend.evaluate(
            series=[_series(200, seed, symbol) for seed, symbol in enumerate(symbols)],
            proposal=proposal,
            registry_config=self.registry,
            selection_policy=self.policy,
            edge_policy=_load("config/strategy_edge_validation_v0_1.json"),
            strategy_config=_load("config/strategy_v0_1.json"),
        )

    def _freeze(self, candidates, summaries, policy):
        return {"status": "CANDIDATE_FROZEN", "selected_candidate_id": candidates[0].candidate_id}

    def test_validation_stays_closed_without_a_candidate(self) -> None:
        with mock.patch.object(trend, "_market_returns") as market:
            report = self._evaluate()
            market.assert_not_called()
        self.assertIsNone(report["selection"]["selected_candidate_id"])
        self.assertEqual((report["validation_opened"], report["validation"]), (False, None))
        self.assertEqual(report["outcome"], "REJECT")

    def test_the_real_edge_validation_decides_every_symbol(self) -> None:
        report = self._evaluate(select=self._freeze)
        self.assertEqual(set(report["validation"]), set(self.proposal["data"]["symbols"]))
        for check in report["validation"].values():
            self.assertEqual(check["edge"]["schema"], "qookey-strategy-edge-validation-report-v0.1")
        # Three trials are below the frozen minimum of five.
        self.assertEqual(report["outcome"], "REJECT")
        self.assertFalse(any(report["authority"].values()))

    def test_one_failed_symbol_rejects_the_family(self) -> None:
        verdicts = iter(["PASS", "PASS", "REJECT"])
        report = self._evaluate(self._freeze, lambda *_: {"verdict": next(verdicts)})
        self.assertEqual(report["outcome"], "REJECT")


class TrendFamilyRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.script = _script()
        self.proposal = _load("config/trend_family_historical_evaluation_proposal_v0_1.json")
        self.environment = {
            "GITHUB_ACTIONS": "true",
            "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_RUN_ATTEMPT": "1",
        }

    def _unapproved(self) -> dict:
        proposal = copy.deepcopy(self.proposal)
        proposal["status"] = "PROPOSED_OWNER_APPROVAL_REQUIRED"
        return proposal

    def test_only_an_approved_first_attempt_on_main_may_run(self) -> None:
        require = self.script.require_authority
        require(self.proposal, self.environment)
        with self.assertRaises(self.script.NotAuthorizedError):
            require(self._unapproved(), self.environment)
        for change in ({"GITHUB_RUN_ATTEMPT": "2"}, {"GITHUB_REF": "refs/heads/other"}):
            with self.assertRaises(self.script.NotAuthorizedError):
                require(self.proposal, {**self.environment, **change})
        wider = copy.deepcopy(self.proposal)
        wider["authority"]["holdout_access_authorized"] = True
        with self.assertRaises(self.script.NotAuthorizedError):
            require(wider, self.environment)

    def test_an_unapproved_plan_stops_before_any_request(self) -> None:
        with (
            mock.patch.object(self.script, "urlopen") as urlopen,
            mock.patch.object(self.script, "_load", return_value=self._unapproved()),
            mock.patch("sys.argv", ["run", "--plan", "trend-v0-1", "--output", "unused.json"]),
            mock.patch.dict("os.environ", self.environment),
            self.assertRaises(self.script.NotAuthorizedError),
        ):
            self.script.main()
        urlopen.assert_not_called()

    def test_a_lost_connection_is_tried_again_and_a_refusal_is_not(self) -> None:
        def http(code: int) -> HTTPError:
            return HTTPError("https://example.test", code, "x", None, None)

        good = mock.MagicMock()
        good.__enter__.return_value.read.return_value = b"file"
        cut = mock.MagicMock()
        cut.__enter__.return_value.read.side_effect = IncompleteRead(b"fi")
        script = _script()
        for answers, expected in (
            ([ConnectionResetError(), good], (b"file", 2)),
            ([cut, http(503), good], (b"file", 3)),
            ([http(503)] * 4 + [good], (b"file", 5)),
            ([http(404)], (None, 1)),
        ):
            with (
                self.subTest(expected=expected),
                mock.patch.object(script, "urlopen", side_effect=answers) as opened,
                mock.patch.object(script.time, "sleep"),
            ):
                content = script.fetch_published("https://example.test")
                self.assertEqual((content, opened.call_count), expected)
        for answers in ([http(403)], [ConnectionResetError()] * 5):
            with (
                mock.patch.object(script, "urlopen", side_effect=answers) as opened,
                mock.patch.object(script.time, "sleep"),
                self.assertRaisesRegex(RuntimeError, "could not be read"),
            ):
                script.fetch("https://example.test")
            self.assertEqual(opened.call_count, len(answers))

    def test_months_and_request_limit(self) -> None:
        data = self.proposal["data"]
        periods = self.script.months(data["start_utc"], data["end_exclusive_utc"])
        self.assertEqual((periods[0], periods[-1], len(periods)), ("2022-08", "2026-07", 48))
        read = mock.Mock(return_value=b"")
        with self.assertRaisesRegex(RuntimeError, "request limit"):
            self.script.load_series({**data, "maximum_requests": 0}, read)
        read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
