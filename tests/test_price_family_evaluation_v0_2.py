from __future__ import annotations

import importlib.util
import json
import math
import random
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from crypto_autopilot.models import Candle
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

ROOT = Path(__file__).resolve().parents[1]
START = shared.utc_ms("2024-01-01T00:00:00Z")


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _script():
    path = ROOT / "scripts/run_trend_family_evaluation_v0_1.py"
    spec = importlib.util.spec_from_file_location("run_trend_family_evaluation_v0_1", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _series(closes, volumes=None, symbol="BTCUSDT") -> shared.SymbolSeries:
    # Repeat the last value to fill the day.
    closes = closes + [closes[-1]] * (-len(closes) % 96)
    volumes = volumes or [1.0]
    volumes = volumes + [volumes[-1]] * (len(closes) - len(volumes))
    candles, before = [], closes[0]
    for i, (close, volume) in enumerate(zip(closes, volumes)):
        high, low = max(before, close) + 0.1, min(before, close) - 0.1
        candles.append(Candle(START + i * shared.STEP_MS, before, high, low, close, volume))
        before = close
    return shared.SymbolSeries(symbol, tuple(candles), ())


def _noise(days: int, seed: int = 1, symbol: str = "BTCUSDT") -> shared.SymbolSeries:
    rng = random.Random(seed)
    closes = [
        100 * math.exp(0.08 * math.sin(i / 150) + rng.gauss(0, 0.002)) for i in range(days * 96)
    ]
    return _series(closes, [rng.uniform(1, 3) for _ in closes], symbol)


class PriceFamilyEvaluationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.script = _script()
        self.path = self.script.PLANS["breakout-reversion-v0-2"][0]
        self.plan = self.script.load_plan(self.path)
        self.rules = self.plan["rules"]
        self.registry = _load("config/strategy_research_loop_v0_1.json")
        self.trials = price.load_trials(self.plan, self.registry)

    def _candidate(self, family: str, **parameters):
        return next(
            c
            for c in self.trials
            if c.family == family
            and c.horizon == "INTRADAY"
            and parameters.items() <= dict(c.parameters).items()
        )

    def test_the_plan_shares_data_and_grants_one_run(self) -> None:
        first = _load("config/trend_family_historical_evaluation_proposal_v0_1.json")
        for name in ("data", "partitions", "costs_bps_per_side", "selection", "decision"):
            self.assertEqual(self.plan[name], first[name])
        for name in ("horizon_intervals", "maximum_holding_hours", "stop_atr14_multiple"):
            self.assertEqual(self.rules[name], first["rules"][name])
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        self.script.require_authority(
            self.plan,
            {
                "GITHUB_ACTIONS": "true",
                "GITHUB_REPOSITORY": self.script.REPOSITORY,
                "GITHUB_REF": "refs/heads/main",
                "GITHUB_RUN_ATTEMPT": "1",
            },
        )

    def test_every_price_candidate_counts_as_a_trial(self) -> None:
        self.assertEqual(len(self.trials), 96)
        self.plan["trial_registry"]["candidate_count_by_family"]["breakout"] = 35
        with self.assertRaises(shared.TrendEvaluationError):
            price.load_trials(self.plan, self.registry)

    def test_a_breakout_needs_a_new_high_and_volume(self) -> None:
        # The close leaves the range at bar 60 and stays above it.
        closes = [100 + 0.2 * (i % 2) for i in range(60)] + [102.0, 102.1, 102.0]
        loud = [1.0 + 0.1 * (i % 2) for i in range(60)] + [5.0, 1.0, 1.0]
        quiet = [1.0 + 0.1 * (i % 2) for i in range(60)] + [1.0, 1.0, 1.0]
        candidate = self._candidate(
            "breakout", donchian_window=20, atr_stop=2.0, minimum_volume_z=1.0
        )
        (plan,) = price.build_plans(_series(closes, loud), candidate, self.rules)
        self.assertEqual(plan.signal_time_ms, START + 60 * shared.STEP_MS)
        self.assertAlmostEqual(plan.target_price - 102.0, 2 * (102.0 - plan.stop_price))
        self.assertEqual(price.build_plans(_series(closes, quiet), candidate, self.rules), ())

    def test_a_reversion_targets_the_average(self) -> None:
        closes = [100 + 0.2 * (i % 2) for i in range(60)] + [98.0, 97.9]
        candidate = self._candidate("mean_reversion", lookback=20, z_entry=2.0, exit_window=5)
        (plan,) = price.build_plans(_series(closes), candidate, self.rules)
        self.assertEqual(plan.signal_time_ms, START + 60 * shared.STEP_MS)
        self.assertAlmostEqual(plan.target_price, sum(closes[41:61]) / 20)
        self.assertLess(plan.stop_price, 98.0)

    def test_holding_limits_follow_the_plan(self) -> None:
        reversion = self._candidate("mean_reversion", exit_window=5)
        breakout = self._candidate("breakout")
        self.assertEqual(price.holding_minutes(reversion, self.rules), 5 * 15)
        self.assertEqual(price.holding_minutes(breakout, self.rules), 12 * 60)

    def test_later_prices_never_change_earlier_plans(self) -> None:
        full = _noise(60)
        early = shared._until(full, START + 30 * shared.DAY_MS)
        seen = 0
        for candidate in self.trials[::7]:
            before = price.build_plans(early, candidate, self.rules)
            after = price.build_plans(full, candidate, self.rules)
            seen += len(before)
            self.assertEqual(before, after[: len(before)])
            self.assertTrue(
                all(p.signal_time_ms >= early.candles[-1].time_ms for p in after[len(before) :])
            )
        self.assertGreater(seen, 0)

    def _evaluate(self, select):
        stamps = [
            datetime.fromtimestamp((START + n * shared.DAY_MS) / 1000, timezone.utc)
            .isoformat()
            .replace("+00:00", "Z")
            for n in (0, 30, 60, 90, 130)
        ]
        self.plan["partitions"] = {
            "update_fold_boundaries_utc": stamps[:4],
            "update_end_exclusive_utc": stamps[3],
            "validation_start_utc": stamps[3],
            "validation_end_exclusive_utc": stamps[4],
        }
        # Two candidates per family keep the test short.
        few = [
            c
            for family in ("trend_following", "breakout", "mean_reversion")
            for c in [t for t in self.trials if t.family == family][:2]
        ]
        with (
            mock.patch.object(price, "load_trials", return_value=few),
            mock.patch.object(shared, "select_candidate", side_effect=select),
        ):
            return price.evaluate(
                series=[_noise(130, n, s) for n, s in enumerate(self.plan["data"]["symbols"])],
                proposal=self.plan,
                registry_config=self.registry,
                selection_policy=_load("config/zec_strategy_v0_3_selection_policy_v0_1.json"),
                edge_policy=_load("config/strategy_edge_validation_v0_1.json"),
                strategy_config=_load("config/strategy_v0_1.json"),
            )

    def test_validation_opens_only_for_a_family_with_a_candidate(self) -> None:
        def select(members, rows, policy):
            self.assertEqual({c.candidate_id for c in members}, set(rows))
            chosen = members[0] if members[0].family == "breakout" else None
            return {"selected_candidate_id": chosen and chosen.candidate_id}

        report = self._evaluate(select)
        families = report["families"]
        self.assertEqual(set(families), {"breakout", "mean_reversion"})
        self.assertEqual(report["trial_count"], 6)
        self.assertTrue(families["breakout"]["validation_opened"])
        self.assertEqual(set(families["breakout"]["validation"]), set(self.plan["data"]["symbols"]))
        self.assertFalse(families["mean_reversion"]["validation_opened"])
        self.assertEqual(families["mean_reversion"]["outcome"], "REJECT")
        self.assertFalse(any(report["authority"].values()))


class SourceAuditTests(unittest.TestCase):
    def test_every_bad_month_is_listed_before_any_evaluation(self) -> None:
        script = _script()
        data = _load("config/trend_family_historical_evaluation_proposal_v0_1.json")["data"]
        data = {**data, "symbols": ["BTCUSDT"], "end_exclusive_utc": "2022-10-01T00:00:00Z"}
        with self.assertRaisesRegex(RuntimeError, "(?s)BTCUSDT 2022-08.*BTCUSDT 2022-09"):
            script.load_series(data, lambda url: b"not an archive")

    def test_funding_uses_the_projects_long_history_tolerance(self) -> None:
        data = _load("config/trend_family_historical_evaluation_proposal_v0_1.json")["data"]
        coverage = _load(data["funding_timestamp_tolerance_source"])
        self.assertEqual(
            data["funding_timestamp_tolerance_ms"],
            coverage["coverage_edge_cadence_jitter_tolerance_ms"],
        )


if __name__ == "__main__":
    unittest.main()
