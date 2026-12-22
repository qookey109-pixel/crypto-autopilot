from __future__ import annotations

import copy
import importlib.util
import json
import math
import random
import statistics
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import daily_breakout_earlier_years_v0_1 as early
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import pionex_all_coin_sources_v0_1 as sources
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

ROOT = Path(__file__).resolve().parents[1]
NAME = "daily-breakout-earlier-years-v0-1"
STEP, DAY = panel.STEP_MS, panel.DAY_MS
START = shared.utc_ms("2020-01-01T00:00:00Z")
END = shared.utc_ms("2023-08-01T00:00:00Z")
DAYS = (END - START) // DAY


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _script():
    path = ROOT / "scripts/run_trend_family_evaluation_v0_1.py"
    spec = importlib.util.spec_from_file_location("run_trend_family_evaluation_v0_1", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _coin(symbol: str, seed: int, days: int = DAYS, drift: float = 0.0) -> shared.SymbolSeries:
    """A coin with long waves, so that daily breakouts happen."""

    rng, price, rows = random.Random(seed), 100.0, []
    for i in range(days * 6):
        before = price
        price *= math.exp(drift + 0.006 * math.sin(i / 90 + seed) + rng.gauss(0, 0.008))
        rows.append(
            Candle(
                START + i * STEP,
                before,
                max(before, price) * 1.003,
                min(before, price) * 0.997,
                price,
                1e5 * (1 + rng.random()),
            )
        )
    funding = [FundingPoint(symbol, START + i * 2 * STEP, 0.0001) for i in range(days * 3)]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.plan = cls.script.load_plan(cls.script.PLANS[NAME][0])
        cls.policies = {
            "registry_config": _load("config/strategy_research_loop_v0_1.json"),
            "edge_policy": _load(cls.plan["decision"]["edge_policy"]),
            "strategy_config": _load(cls.plan["rules"]["risk_config"]),
        }
        cls.series = [_coin("BTCUSDT", 1), _coin("ETHUSDT", 2), _coin("LUNAUSDT", 3, days=700)]
        cls.small = copy.deepcopy(cls.plan)
        cls.small["gates"].update(
            minimum_judged_coins=2, best_coins_removed=1, minimum_trades_per_year=1
        )
        cls.report = cls._evaluate(cls.series, cls.small)

    @classmethod
    def _evaluate(cls, series, plan):
        return early.evaluate(series=series, proposal=plan, **cls.policies)

    def test_the_result_is_the_average_of_all_settings(self) -> None:
        for name, version in self.report["versions"].items():
            settings = self.report["setting_year_return_pct"][name]
            self.assertEqual(len(settings), 12)
            for year, value in enumerate(version["year_return_pct"]):
                mean = statistics.fmean(row[year] for row in settings.values())
                # Equal shares are restored every day, so the match is close but not exact.
                self.assertAlmostEqual(value, mean, delta=0.05 * max(1.0, abs(mean)))
            self.assertGreater(min(version["year_trades_per_setting"]), 0)

    def test_the_bitcoin_version_only_drops_signals(self) -> None:
        every, rising = (self.report["versions"][n] for n in self.plan["strategy"]["versions"])
        self.assertLess(
            sum(rising["year_trades_per_setting"]), sum(every["year_trades_per_setting"])
        )
        share = self.report["coverage"]["share_of_days_bitcoin_rises"]
        self.assertTrue(all(0 < value < 1 for value in share))

    def test_a_rising_day_is_known_at_its_own_close(self) -> None:
        series = self.series[0]
        rising = early.rising_days([series], "BTCUSDT", 200)
        cut = START + 500 * DAY
        earlier = early.rising_days([shared._until(series, cut)], "BTCUSDT", 200)
        self.assertEqual(earlier, {day for day in rising if day < cut})
        self.assertGreaterEqual(min(rising), START + 199 * DAY)

    def test_every_check_must_pass(self) -> None:
        version = self.report["versions"]["EVERY_SIGNAL"]
        self.assertEqual(
            version["outcome"],
            "FORWARD_SHADOW_REVIEW" if all(version["checks"].values()) else "REJECT",
        )
        self.assertEqual(version["alpha_used"], 0.025)
        strict = copy.deepcopy(self.small)
        strict["gates"]["minimum_judged_coins"] = 4
        report = self._evaluate(self.series, strict)
        self.assertFalse(report["versions"]["EVERY_SIGNAL"]["checks"]["enough_coins"])
        self.assertEqual(report["outcome"], "REJECT")

    def test_a_pass_only_leads_to_a_review(self) -> None:
        good = {"p_value": 0.001}
        with (
            mock.patch.object(early, "stationary_bootstrap_mean_test", return_value=good),
            mock.patch.object(early, "circular_shift_signal_permutation", return_value=good),
            mock.patch.object(early.panel, "_compound_pct", return_value=1.0),
        ):
            loose = copy.deepcopy(self.small)
            loose["gates"]["minimum_share_of_coins_with_profit"] = 0.0
            report = self._evaluate(self.series, loose)
        self.assertEqual(report["outcome"], "FORWARD_SHADOW_REVIEW")
        self.assertFalse(any(report["authority"].values()))
        self.assertIs(report["relabeled_as_pionex"], False)

    def test_a_coin_outside_the_plan_is_rejected(self) -> None:
        with self.assertRaisesRegex(early.EarlierYearsError, "outside the plan"):
            self._evaluate([_coin("DEFIUSDT", 1, days=400)], self.small)

    def test_a_new_price_unit_is_never_a_profit(self) -> None:
        series = _coin("ETHUSDT", 4, days=300)
        cut = 150 * 6 + 2
        candles = tuple(
            c
            if i < cut
            else replace(c, open=c.open * 100, high=c.high * 100, low=c.low * 100, close=c.close * 100)
            for i, c in enumerate(series.candles)
        )
        changed = shared.SymbolSeries("ETHUSDT", candles, series.funding, STEP)
        first, second = early.split_at_redenominations([changed], 2.0)
        self.assertEqual(first.candles[-1].time_ms, START + 150 * DAY - STEP)
        self.assertEqual(second.candles[0].time_ms, START + 151 * DAY)
        self.assertEqual(early.split_at_redenominations([series], 2.0), (series,))

    def test_the_script_reads_every_coin_and_reports_a_fingerprint(self) -> None:
        receipt = {"coin_months": 3, "missing_months": []}

        def load(read, check, data):
            self.assertIs(check, data)
            read("https://example.test/file.zip")
            return self.series, dict(receipt)

        sources = self.script.pionex_all_coin_sources_v0_1
        with (
            mock.patch.object(self.script, "fetch_published", return_value=b""),
            mock.patch.object(sources, "load_delisted", side_effect=load),
        ):
            report, (source,), requests = self.script.run_every_binance_coin(
                self.plan, lambda **values: {"coins": len(values["series"])}, {}
            )
        self.assertEqual((report, requests), ({"coins": 3}, 1))
        self.assertEqual(source["candles"], sum(len(s.candles) for s in self.series))
        self.assertEqual(len(source["rows_sha256"]), 64)


class DailyFileTests(unittest.TestCase):
    CHECK = {
        "source_interval": "4h",
        "funding_timestamp_tolerance_ms": 50,
        "maximum_missing_month_share": 0.05,
        "coins": [{"symbol": "XUSDT", "first_month": "2022-03", "last_month": "2022-04"}],
        "daily_files": [{"days": ["2022-04-01", "2022-04-02"], "symbols": ["XUSDT"]}],
    }
    DATA = {"start_utc": "2020-01-01T00:00:00Z", "end_exclusive_utc": "2023-08-01T00:00:00Z"}

    def _load(self, read, check):
        def candles(key, **_):
            day = shared.utc_ms(f"{key.period if len(key.period) > 7 else key.period + '-01'}T00:00:00Z")
            first, days = {"2022-03": (0, 31), "2022-04": (2, 28)}.get(key.period, (0, 1))
            rows = (day + first * DAY + i * STEP for i in range(days * 6))
            return SimpleNamespace(candles=[Candle(t, 1.0, 1.0, 1.0, 1.0, 1.0) for t in rows])

        with (
            mock.patch.object(sources, "ingest_kline_archive", side_effect=candles),
            mock.patch.object(
                sources, "ingest_funding_archive", return_value=SimpleNamespace(observations=[])
            ),
        ):
            return sources.load_delisted(read, check, self.DATA)

    def test_named_days_close_the_gap_of_a_monthly_file(self) -> None:
        (series,), receipt = self._load(lambda url: b"", self.CHECK)
        self.assertEqual(len(series.candles), 61 * 6)
        self.assertEqual(receipt, {"coin_months": 2, "missing_months": []})
        without = {k: v for k, v in self.CHECK.items() if k != "daily_files"}
        parts, _ = self._load(lambda url: b"", without)
        self.assertEqual([len(p.candles) for p in parts], [31 * 6, 28 * 6])

    def test_a_missing_daily_file_stops_the_run(self) -> None:
        with self.assertRaisesRegex(sources.AllCoinSourceError, "daily file missing: XUSDT"):
            self._load(lambda url: None if "/daily/" in url else b"", self.CHECK)


class PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        script = _script()
        cls.plan = script.load_plan(script.PLANS[NAME][0])
        cls.shared = _load("config/pionex_all_coin_evaluation_plan_v0_1.json")

    def test_the_years_end_before_the_data_that_shaped_the_idea(self) -> None:
        years = self.plan["partitions"]["year_boundaries_utc"]
        self.assertEqual(years[-1], self.shared["partitions"]["update_start_utc"])
        self.assertEqual(self.plan["data"]["end_exclusive_utc"], years[-1])
        self.assertFalse(self.plan["partitions"]["pionex_validation_year_opened"])
        self.assertFalse(self.plan["partitions"]["replacement_holdout_accessed"])

    def test_rules_costs_and_limits_are_the_ones_already_used(self) -> None:
        for name in ("rules", "costs_bps_per_side", "eligibility", "trial_registry"):
            self.assertEqual(self.plan[name], self.shared[name])
        for name, value in self.shared["breadth_gate"].items():
            self.assertEqual(self.plan["gates"][name], value)
        policy = _load(self.shared["selection"]["policy"])["eligibility"]
        self.assertEqual(
            self.plan["gates"]["minimum_trades_per_year"], policy["minimum_realized_trades_per_fold"]
        )
        self.assertEqual(self.plan["decision"]["edge_policy"], self.shared["decision"]["edge_policy"])

    def test_coins_that_disappeared_are_included_and_indexes_are_not(self) -> None:
        data = self.plan["data"]
        symbols = [c["symbol"] for c in data["coins"]]
        self.assertEqual(len(symbols), len(set(symbols)))
        self.assertLessEqual({"LUNAUSDT", "BTTUSDT", "FTTUSDT", "SRMUSDT"}, set(symbols))
        self.assertFalse(set(symbols) & set(data["left_out_not_a_coin"]))
        for item in data["daily_files"]:
            self.assertLessEqual(set(item["symbols"]), set(symbols))
        for coin in data["coins"]:
            self.assertLessEqual("2020-01", coin["first_month"])
            self.assertLessEqual(coin["first_month"], coin["last_month"])
            self.assertLessEqual(coin["last_month"], "2023-07")

    def test_the_plan_approves_one_research_run_only(self) -> None:
        allowed = {"execution_authorized", "provider_access_authorized", "workflow_created"}
        self.assertEqual({k for k, v in self.plan["authority"].items() if v}, allowed)
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual(receipt["maximum_results"], 1)
        self.assertIn("pionex_validation_year_access", receipt["not_authorized"])
        workflow = (ROOT / receipt["workflow"]).read_text(encoding="utf-8")
        self.assertIn(f"- {NAME}\n", workflow)


if __name__ == "__main__":
    unittest.main()
