from __future__ import annotations

import importlib.util
import json
import math
import random
import unittest
from dataclasses import replace
from http.client import IncompleteRead
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

from crypto_autopilot.backtest import FundingPoint, _validate_candles
from crypto_autopilot.features.market import FundingRateObservation
from crypto_autopilot.models import Candle
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import pionex_all_coin_sources_v0_1 as sources
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

ROOT = Path(__file__).resolve().parents[1]
STEP, DAY = panel.STEP_MS, panel.DAY_MS
START = shared.utc_ms("2023-01-01T00:00:00Z")
HOLDOUT = shared.utc_ms("2026-08-28T00:00:00Z")
ELIGIBILITY = {
    "minimum_history_days": 90,
    "volume_median_days": 30,
    "minimum_median_daily_volume_usd": 100_000,
}


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _script():
    path = ROOT / "scripts/run_trend_family_evaluation_v0_1.py"
    spec = importlib.util.spec_from_file_location("run_trend_family_evaluation_v0_1", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _candles(days: int, seed: int, start: int = START, volume: float = 1_000.0) -> list[Candle]:
    rng, price, rows = random.Random(seed), 100.0, []
    for i in range(days * 6):
        before = price
        price *= math.exp(0.004 * math.sin(i / 60 + seed) + rng.gauss(0, 0.01))
        rows.append(
            Candle(
                start + i * STEP,
                before,
                max(before, price) * 1.004,
                min(before, price) * 0.996,
                price,
                # Breakouts compare volume with its recent variation.
                volume * (1 + i % 7 / 10),
            )
        )
    return rows


def _coin(symbol: str, days: int, seed: int, start: int = START) -> shared.SymbolSeries:
    funding = [FundingPoint(symbol, start + i * 2 * STEP, 0.0001) for i in range(days * 3)]
    (series,) = panel.contiguous_series(symbol, _candles(days, seed, start), funding)
    return series


def _wave(symbol: str, days: int, seed: int) -> shared.SymbolSeries:
    """A coin that rises 20 days and then falls 20 days, so a breakout strategy earns a lot."""

    rng, price, rows = random.Random(seed), 100.0, []
    for i in range(days * 6):
        before = price
        price *= math.exp((0.005 if i % 240 < 120 else -0.0047) + rng.gauss(0, 0.008))
        high, low = max(before, price) * 1.004, min(before, price) * 0.996
        rows.append(
            Candle(START + i * STEP, before, high, low, price, 1_000.0 * (1 + i % 7 / 10))
        )
    funding = [FundingPoint(symbol, START + i * 2 * STEP, 0.0001) for i in range(days * 3)]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series


class PanelRuleTests(unittest.TestCase):
    def test_a_gap_splits_a_coin_and_is_never_filled(self) -> None:
        rows = _candles(4, 1)
        parts = panel.contiguous_series("X", rows[1:9] + rows[11:], [])
        self.assertEqual([len(p.candles) for p in parts], [12])
        self.assertEqual(parts[0].candles[0].time_ms, START + 2 * DAY)
        self.assertEqual(parts[0].step_ms, STEP)
        self.assertEqual(panel.contiguous_series("X", rows[1:5], []), ())

    def test_eligibility_uses_earlier_days_only(self) -> None:
        series = _coin("X", 200, 2)
        months = panel.eligible_months(series, ELIGIBILITY)
        self.assertEqual(
            sorted(months),
            [shared.utc_ms(f"2023-{m:02d}-01T00:00:00Z") for m in (4, 5, 6, 7)],
        )
        june = shared.utc_ms("2023-06-01T00:00:00Z")
        quiet = tuple(
            replace(c, volume=0.0) if c.time_ms >= june else c for c in series.candles
        )
        later = panel.eligible_months(replace(series, candles=quiet), ELIGIBILITY)
        self.assertEqual({m for m in months if m <= june}, {m for m in later if m <= june})
        self.assertNotIn(shared.utc_ms("2023-07-01T00:00:00Z"), later)

    def test_a_thinly_traded_coin_is_never_eligible(self) -> None:
        (series,) = panel.contiguous_series("X", _candles(200, 3, volume=10.0), [])
        self.assertEqual(panel.eligible_coins([series], ELIGIBILITY), ())

    def test_the_average_counts_only_eligible_or_open_accounts(self) -> None:
        def window(symbol, first_day, eligible, returns, exposure):
            result = shared.WindowResult(0.0, 0, (), returns, exposure)
            return panel.CoinWindow(symbol, first_day, eligible, returns, result)

        rows = [
            window("A", 0, (True, True, False), (0.02, 0.04, 0.06), (0.0, 1.0, 1.0)),
            window("B", 1, (True, False), (0.0, 0.0), (0.0, 0.0)),
        ]
        combined = panel.combine(rows, 3)
        self.assertEqual(combined.daily_returns, (0.02, 0.02, 0.06))
        self.assertEqual(combined.market_returns, (0.02, 0.02, 0.0))
        self.assertEqual(combined.coins_per_day, (1, 2, 0))
        alone = panel.combine(rows, 3, without=frozenset({"A"}))
        self.assertEqual(alone.daily_returns, (0.0, 0.0, 0.0))


class PanelEvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.plan = cls.script.load_plan(cls.script.PLANS["pionex-all-coin-v0-1"][0])
        cls.policies = {
            "registry_config": _load("config/strategy_research_loop_v0_1.json"),
            "selection_policy": _load(cls.plan["selection"]["policy"]),
            "edge_policy": _load(cls.plan["decision"]["edge_policy"]),
            "strategy_config": _load(cls.plan["rules"]["risk_config"]),
        }
        cls.risk = shared.risk_from_config(cls.policies["strategy_config"])
        cls.strategies = panel.registered_strategies(cls.plan, cls.policies["registry_config"])
        cls.candidates = cls.strategies.trials

    def _candidate(self, family: str, horizon: str):
        return next(c for c in self.candidates if (c.family, c.horizon) == (family, horizon))

    def _evaluate(self, series, load_delisted, plan=None):
        return panel.evaluate(
            series=series, load_delisted=load_delisted, proposal=plan or self.plan, **self.policies
        )

    def test_each_registered_candidate_runs_on_two_bar_sizes(self) -> None:
        self.assertEqual(len({c.candidate_id for c in self.candidates}), 64)
        groups = {(c.family, c.horizon) for c in self.candidates}
        self.assertEqual(len(groups), 6)

    def test_daily_signals_wait_for_the_last_4h_candle(self) -> None:
        series = _coin("X", 400, 4)
        plans = panel.price.build_plans(
            series, self._candidate("breakout", "POSITION"), self.plan["rules"]
        )
        self.assertTrue(plans)
        self.assertEqual({(p.signal_time_ms + STEP) % DAY for p in plans}, {0})

    def test_positions_open_only_in_eligible_months(self) -> None:
        series = _coin("X", 400, 5)
        month = shared.utc_ms("2023-08-01T00:00:00Z")
        runner = panel._Runner(
            [panel.Coin(series, frozenset({month}))], self.plan, self.risk, self.strategies
        )
        candidate = self._candidate("breakout", "SWING")
        plans = runner.plans(candidate)
        (window,) = runner.windows(candidate, plans, month, month + 180 * DAY)
        self.assertTrue(window.result.trades)
        self.assertEqual(
            {panel.month_start(t.entry_time_ms) for t in window.result.trades}, {month}
        )
        self.assertGreater(len(plans[0]), window.result.trade_count)

    def test_update_results_ignore_the_validation_year(self) -> None:
        symbols = self.plan["data"]["symbols"][:2]
        days = (shared.utc_ms("2026-02-01T00:00:00Z") - START) // DAY
        series = [_coin(s, days, i) for i, s in enumerate(symbols)]
        cut = shared.utc_ms("2025-08-01T00:00:00Z")
        changed = [
            replace(
                item,
                candles=tuple(
                    Candle(c.time_ms, 5.0, 5.0, 5.0, 5.0, 1e6) if c.time_ms >= cut else c
                    for c in item.candles
                ),
            )
            for item in series
        ]
        candidates = self.candidates[:2]
        with mock.patch.object(panel, "panel_candidates", return_value=candidates):
            first, second = (self._evaluate(s, lambda: []) for s in (series, changed))
        self.assertEqual(
            first["groups"]["trend_following:SWING"]["candidates"],
            second["groups"]["trend_following:SWING"]["candidates"],
        )

    def _with_leader(self, passed_screen: bool, verdict: str = "PASS"):
        symbols = self.plan["data"]["symbols"][:3]
        days = (shared.utc_ms("2026-08-01T00:00:00Z") - START) // DAY
        series = [_coin(s, days, i) for i, s in enumerate(symbols)]
        candidate = self._candidate("breakout", "SWING")
        frozen = {"selected_candidate_id": candidate.candidate_id, "status": "CANDIDATE_FROZEN"}
        with (
            mock.patch.object(panel, "panel_candidates", return_value=(candidate,)),
            mock.patch.object(shared, "select_candidate", return_value=frozen),
            mock.patch.object(panel, "_screen", return_value={"passed": passed_screen}),
            mock.patch.object(
                panel, "validate_strategy_edge", return_value={"verdict": verdict}
            ) as edge,
        ):
            reads = []
            report = self._evaluate(series, lambda: reads.append(1) or [])
        return report["groups"]["breakout:SWING"], edge, reads

    def test_a_failed_screen_keeps_the_validation_year_closed(self) -> None:
        group, edge, reads = self._with_leader(False)
        self.assertEqual((group["validation_opened"], group["outcome"]), (False, "REJECT"))
        self.assertEqual((edge.call_count, len(reads)), (0, 1))

    def test_a_failed_edge_check_rejects_the_leader(self) -> None:
        group, edge, _ = self._with_leader(True, "REJECT")
        self.assertEqual((group["validation_opened"], group["outcome"]), (True, "REJECT"))
        evidence, policy = edge.call_args.args
        self.assertEqual(evidence.provider, "pionex_public_futures")
        self.assertEqual(len(evidence.validation_returns), 365)
        self.assertEqual(policy.alpha, 0.05)

    def test_a_clearly_good_strategy_passes_every_real_check(self) -> None:
        # 731 days do not divide into 8 equal blocks. An unequal block once rejected any strategy.
        days = (shared.utc_ms("2026-08-01T00:00:00Z") - START) // DAY
        series = [_wave(s, days, i) for i, s in enumerate(self.plan["data"]["symbols"][:3])]
        trials = tuple(
            c for c in self.candidates if (c.family, c.horizon) == ("breakout", "SWING")
        )[:5]
        frozen = {"selected_candidate_id": trials[0].candidate_id, "status": "CANDIDATE_FROZEN"}
        policy = _load("config/strategy_edge_validation_v0_2.json")
        quick = {
            **policy,
            "policy": {**policy["policy"], "bootstrap_samples": 99, "permutation_samples": 99},
        }
        with (
            mock.patch.dict(self.policies, {"edge_policy": quick}),
            mock.patch.object(panel, "panel_candidates", return_value=trials),
            mock.patch.object(shared, "select_candidate", return_value=frozen),
            mock.patch.object(panel, "_screen", return_value={"passed": True}),
            mock.patch.object(
                panel, "validate_strategy_edge", wraps=panel.validate_strategy_edge
            ) as edge,
        ):
            group = self._evaluate(series, lambda: [])["groups"]["breakout:SWING"]
        self.assertEqual(len(edge.call_args.args[0].update_returns_matrix), 728)
        result = group["validation"]["edge"]
        self.assertEqual(result["reasons"], ["all_frozen_edge_gates_pass"])
        self.assertEqual(result["schema"], "qookey-strategy-edge-validation-report-v0.2")
        self.assertEqual(group["outcome"], "FORWARD_SHADOW_REVIEW")

    def test_a_trial_that_rests_for_half_of_the_days_stops_the_run(self) -> None:
        # Column b trades in 4 of 8 blocks, so one half of the blocks shows no return at all.
        rows = [(0.01, 0.01 if day < 40 else 0.0) for day in range(80)]
        with self.assertRaisesRegex(panel.AllCoinEvaluationError, "b rests in half"):
            panel._require_active_trials(rows, ("a", "b"), 8)
        rows[-1] = (0.01, 0.01)
        panel._require_active_trials(rows, ("a", "b"), 8)

    def test_without_a_leader_no_delisted_coin_is_read(self) -> None:
        series = [_coin(self.plan["data"]["symbols"][0], 300, 9)]
        load = mock.Mock()
        with mock.patch.object(panel, "panel_candidates", return_value=self.candidates[:1]):
            report = self._evaluate(series, load)
        load.assert_not_called()
        self.assertFalse(any(g["validation_opened"] for g in report["groups"].values()))
        self.assertFalse(any(report["authority"].values()))

    def test_a_later_plan_brings_its_own_rules_and_keeps_earlier_trials(self) -> None:
        idea = [
            replace(c, candidate_id=f"idea-{c.candidate_id}", family="idea")
            for c in self.candidates
            if (c.family, c.horizon) == ("breakout", "SWING")
        ]
        build = mock.Mock(return_value=())
        strategies = panel.Strategies(
            (*self.candidates[:1], *idea),
            frozenset({"idea"}),
            lambda series, c, rules: build() if c.family == "idea" else (),
            lambda c, rules: 60,
        )
        report = panel.evaluate(
            series=[_coin(self.plan["data"]["symbols"][0], 300, 9)],
            load_delisted=mock.Mock(),
            proposal=self.plan,
            strategies=strategies,
            **self.policies,
        )
        self.assertEqual((report["trial_count"], build.call_count), (13, 12))
        statuses = {n: g["selection"]["status"] for n, g in report["groups"].items()}
        self.assertEqual(
            statuses,
            {
                "trend_following:SWING": "COMPARISON_ONLY",
                "idea:SWING": "NO_ELIGIBLE_CANDIDATE",
            },
        )

    def test_coins_that_disappeared_can_reject_a_leader(self) -> None:
        candidate = self._candidate("breakout", "SWING")
        month = shared.utc_ms("2023-08-01T00:00:00Z")
        fold = (month, month + 31 * DAY)

        def runner(value: float, symbol: str):
            fake = mock.Mock()
            result = shared.WindowResult(value, 5, (), (value,) * 31, (1.0,) * 31)
            fake.windows.return_value = (
                panel.CoinWindow(symbol, 0, (True,) * 31, (0.0,) * 31, result),
            )
            return fake

        gate = self.plan["breadth_gate"]
        screen = panel._screen(candidate, runner(0.001, "A"), runner(-0.01, "B"), [fold], gate)
        self.assertFalse(screen["checks"]["profit_with_delisted_coins"])
        self.assertFalse(screen["passed"])

    def test_a_coin_outside_the_plan_is_rejected(self) -> None:
        with self.assertRaises(panel.AllCoinEvaluationError):
            self._evaluate([_coin("NEW_USDT_PERP", 100, 1)], lambda: [])


class _Client:
    def __init__(self, first: int, last: int):
        self.first, self.last, self.cursors = first, last, []

    def _times(self, step: int, end: int) -> list[int]:
        self.cursors.append(end)
        top = min(end, self.last) // step * step
        return sorted(t for t in range(top, top - 500 * step, -step) if t >= self.first)

    def get_klines(self, symbol, interval, *, limit, end_time_ms):
        return [Candle(t, 1.0, 1.0, 1.0, 1.0, 1.0) for t in self._times(STEP, end_time_ms)]

    def get_funding_rates(self, symbol, *, limit, end_time_ms):
        return [FundingRateObservation(symbol, t, 0.0) for t in self._times(2 * STEP, end_time_ms)]


class SourceTests(unittest.TestCase):
    DATA = {
        "start_utc": "2023-01-01T00:00:00Z",
        "end_exclusive_utc": "2026-08-01T00:00:00Z",
        "source_interval": "4H",
        "maximum_requests": 40,
        "maximum_candle_range_error": 0.005,
        "symbols": ["X_USDT_PERP"],
    }

    def test_pages_join_without_reading_past_the_window(self) -> None:
        listed = shared.utc_ms("2024-01-01T08:00:00Z")
        client = _Client(listed, HOLDOUT + 90 * DAY)
        (series,), (receipt,), requests = sources.load_pionex(client, self.DATA)
        self.assertEqual(series.candles[0].time_ms, shared.utc_ms("2024-01-02T00:00:00Z"))
        end = shared.utc_ms(self.DATA["end_exclusive_utc"])
        self.assertEqual(series.candles[-1].time_ms, end - STEP)
        self.assertLess(max(client.cursors), end)
        self.assertEqual(receipt["candles"], (end - listed) // STEP)
        self.assertEqual(requests, len(client.cursors))

    def test_the_request_limit_stops_the_run(self) -> None:
        client = _Client(START, HOLDOUT)
        with self.assertRaisesRegex(sources.AllCoinSourceError, "request limit"):
            sources.load_pionex(client, {**self.DATA, "maximum_requests": 3})

    def test_a_short_provider_failure_is_retried_and_a_refusal_is_not(self) -> None:
        waits = []
        reader = sources._Reader(10, waits.append)
        busy = HTTPError("https://example.test", 429, "busy", None, None)
        self.assertEqual(reader(mock.Mock(side_effect=[busy, 7])), 7)
        self.assertEqual((waits, reader.requests), ([5], 2))
        cut = mock.Mock(side_effect=[ConnectionResetError(), IncompleteRead(b""), 7])
        self.assertEqual(reader(cut), 7)
        self.assertEqual(waits, [5, 5, 70])
        refused = HTTPError("https://example.test", 403, "no", None, None)
        with self.assertRaises(HTTPError):
            reader(mock.Mock(side_effect=refused))

    def test_candles_with_unknown_funding_are_dropped(self) -> None:
        rows = _candles(4, 1)
        funding = [FundingPoint("X", START + h * 3_600_000, 0.0) for h in (8, 16, 24, 72, 80)]
        kept = sources.without_unknown_funding(rows, funding)
        hours = [(c.time_ms - START) // 3_600_000 for c in kept]
        self.assertEqual(hours, [0, 4, 8, 12, 16, 20, 72, 76, 80, 84])

    def test_a_small_range_error_is_widened_and_a_large_one_removed(self) -> None:
        rows = [
            Candle(0, 5.971, 5.97, 5.79, 5.803, 1.0),
            Candle(STEP, 0.9485, 0.9562, 0.9486, 0.9536, 1.0),
            Candle(2 * STEP, 1.0, 1.1, 0.9, 1.0, 1.0),
            Candle(3 * STEP, 1.2, 1.1, 0.9, 1.0, 1.0),
            Candle(4 * STEP, 1.0, 1.1, 0.0, 1.0, 1.0),
            Candle(5 * STEP, 1.0, math.nan, 0.9, 1.0, 1.0),
        ]
        kept, repaired, removed = sources.with_valid_range(rows, 0.005)
        self.assertEqual([(c.high, c.low) for c in kept], [(5.971, 5.79), (0.9562, 0.9485), (1.1, 0.9)])
        self.assertEqual([(c.open, c.close) for c in kept], [(c.open, c.close) for c in rows[:3]])
        self.assertEqual((repaired, removed), (2, 3))

    def test_a_faulty_provider_candle_is_counted_in_the_source_receipt(self) -> None:
        client = _Client(shared.utc_ms("2024-01-01T08:00:00Z"), HOLDOUT)
        read = client.get_klines
        wrong = shared.utc_ms("2025-01-01T00:00:00Z")
        client.get_klines = lambda *a, **k: [
            replace(c, open=1.001) if c.time_ms == wrong else c for c in read(*a, **k)
        ]
        (series,), (receipt,), _ = sources.load_pionex(client, self.DATA)
        _validate_candles(series.candles, series.symbol)
        self.assertEqual(receipt["candles_range_repaired"], 1)
        self.assertEqual(receipt["candles_removed_as_invalid"], 0)

    def test_too_many_missing_delisted_months_stop_the_run(self) -> None:
        check = {
            "source_interval": "4h",
            "funding_timestamp_tolerance_ms": 50,
            "maximum_missing_month_share": 0.05,
            "coins": [{"symbol": "GONEUSDT", "first_month": "2020-01", "last_month": "2023-02"}],
        }
        seen = []
        with self.assertRaisesRegex(sources.AllCoinSourceError, "2 of 2"):
            sources.load_delisted(seen.append, check, self.DATA)
        self.assertEqual({url[-11:-4] for url in seen if url.endswith(".zip")}, {"2023-01", "2023-02"})


class PlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = _load("config/pionex_all_coin_evaluation_plan_v0_1.json")

    def test_the_window_ends_before_the_closed_holdout(self) -> None:
        end = shared.utc_ms(self.plan["data"]["end_exclusive_utc"])
        self.assertLess(end, HOLDOUT)
        self.assertEqual(
            self.plan["partitions"]["validation_end_exclusive_utc"],
            self.plan["data"]["end_exclusive_utc"],
        )
        self.assertFalse(self.plan["partitions"]["replacement_holdout_accessed"])

    def test_every_listed_contract_is_accounted_for(self) -> None:
        data = self.plan["data"]
        self.assertEqual(len(data["symbols"]), len(set(data["symbols"])))
        self.assertEqual(
            len(data["symbols"]) + len(data["left_out_listed_after_the_window"])
            + data["left_out_not_a_coin"],
            data["listed_usdt_perpetuals"],
        )

    def test_no_tokenized_asset_or_listed_coin_is_mixed_in(self) -> None:
        registry = _load("config/pionex_alternative_assets_v0_1.json")["registry"]
        tokenized = {name for names in registry.values() for name in names}
        listed = {s.removesuffix("_USDT_PERP") for s in self.plan["data"]["symbols"]}
        gone = {c["symbol"].removesuffix("USDT") for c in self.plan["delisted_check"]["coins"]}
        self.assertFalse(listed & tokenized)
        self.assertFalse(listed & gone)
        self.assertFalse(self.plan["delisted_check"]["relabeled_as_pionex"])

    def test_the_plan_approves_one_paper_free_run_only(self) -> None:
        allowed = {"execution_authorized", "provider_access_authorized", "workflow_created"}
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(granted, allowed)
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual(receipt["maximum_results"], 1)
        self.assertIn("real_money_order", receipt["not_authorized"])
        workflow = (ROOT / receipt["workflow"]).read_text(encoding="utf-8")
        self.assertIn("- pionex-all-coin-v0-1", workflow)


if __name__ == "__main__":
    unittest.main()
