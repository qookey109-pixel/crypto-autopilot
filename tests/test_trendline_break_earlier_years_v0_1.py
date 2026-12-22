from __future__ import annotations

import copy
import importlib.util
import json
import math
import random
import statistics
import unittest
from pathlib import Path

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import daily_breakout_earlier_years_v0_1 as early
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import price_family_evaluation_v0_2 as price
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research import trendline_break_earlier_years_v0_1 as later
from crypto_autopilot.research import trendline_reversal_v0_1 as trendline

ROOT = Path(__file__).resolve().parents[1]
NAME, BREAKOUTS = "trendline-break-earlier-years-v0-1", "daily-breakout-earlier-years-v0-1"
STEP, DAY = panel.STEP_MS, panel.DAY_MS
START = shared.utc_ms("2020-01-01T00:00:00Z")
DAYS = (shared.utc_ms("2023-08-01T00:00:00Z") - START) // DAY


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _script():
    path = ROOT / "scripts/run_trend_family_evaluation_v0_1.py"
    spec = importlib.util.spec_from_file_location("run_trend_family_evaluation_v0_1", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _coin(symbol: str, seed: int, days: int = DAYS) -> shared.SymbolSeries:
    """Invented prices without any pattern."""

    rng, value, rows = random.Random(seed), 100.0, []
    for i in range(days * 6):
        before = value
        value *= math.exp(rng.gauss(0, 0.018))
        rows.append(
            Candle(
                START + i * STEP,
                before,
                max(before, value) * (1 + abs(rng.gauss(0, 0.009))),
                min(before, value) * (1 - abs(rng.gauss(0, 0.009))),
                value,
                1e5 * math.exp(rng.gauss(0, 0.6)),
            )
        )
    funding = [FundingPoint(symbol, START + i * 2 * STEP, 0.0001) for i in range(days * 3)]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series


class TrendlineBreakTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.plan = cls.script.load_plan(cls.script.PLANS[NAME][0])
        cls.breakouts = cls.script.load_plan(cls.script.PLANS[BREAKOUTS][0])
        cls.registry = _load("config/strategy_research_loop_v0_1.json")
        cls.series = [_coin("BTCUSDT", 1), _coin("ETHUSDT", 2), _coin("LUNAUSDT", 3, days=700)]
        small = copy.deepcopy(cls.plan)
        small["gates"].update(
            minimum_judged_coins=2, best_coins_removed=1, minimum_trades_per_year=1
        )
        evaluate = cls.script.PLANS[NAME][1]
        cls.report = evaluate(
            series=cls.series,
            proposal=small,
            registry_config=cls.registry,
            edge_policy=_load(cls.plan["decision"]["edge_policy"]),
            strategy_config=_load(cls.plan["rules"]["risk_config"]),
        )

    def test_it_trades_the_four_daily_settings_of_the_pionex_control_group(self) -> None:
        settings = later.members(self.plan)
        self.assertEqual(
            [c.candidate_id for c in settings],
            [
                "sr-v0-1-0005-6664894c8e0a-1d",
                "sr-v0-1-0006-be66addde5be-1d",
                "sr-v0-1-0007-5f5152398143-1d",
                "sr-v0-1-0008-7cf923637943-1d",
            ],
        )
        self.assertEqual(self.report["settings"], {c.candidate_id: dict(c.parameters) for c in settings})
        first = self.script.load_plan("config/trendline_reversal_evaluation_plan_v0_1.json")
        for name, value in first["rules"].items():
            self.assertEqual(self.plan["rules"][name], value)

    def test_a_changed_number_of_settings_stops_the_run(self) -> None:
        plan = {**self.plan, "strategy": {**self.plan["strategy"], "settings": 3}}
        with self.assertRaisesRegex(early.EarlierYearsError, "trendline settings"):
            later.members(plan)

    def test_data_costs_and_limits_come_from_the_daily_breakout_plan(self) -> None:
        own = _load(self.script.PLANS[NAME][0])
        self.assertEqual(own["shared_plan"], self.script.PLANS[BREAKOUTS][0])
        for name in own["taken_from_shared_plan"]:
            self.assertNotIn(name, own)
            self.assertEqual(self.plan[name], self.breakouts[name])
        self.assertFalse(self.plan["partitions"]["pionex_validation_year_opened"])

    def test_the_result_is_one_version_with_the_average_of_all_settings(self) -> None:
        self.assertEqual(list(self.report["versions"]), [early.EVERY_SIGNAL])
        version = self.report["versions"][early.EVERY_SIGNAL]
        settings = self.report["setting_year_return_pct"][early.EVERY_SIGNAL]
        self.assertGreater(min(version["year_trades_per_setting"]), 0)
        for year, value in enumerate(version["year_return_pct"]):
            mean = statistics.fmean(row[year] for row in settings.values())
            self.assertAlmostEqual(value, mean, delta=0.05 * max(1.0, abs(mean)))
        self.assertIsNone(self.report["coverage"]["share_of_days_bitcoin_rises"])
        self.assertEqual(self.report["schema"], "qookey-trendline-break-earlier-years-report-v0.1")
        self.assertFalse(any(self.report["authority"].values()))

    def test_the_error_allowance_counts_the_two_breakout_versions(self) -> None:
        budget = self.plan["trial_budget"]
        total = budget["used_before"] + budget["used_by_this_plan"]
        self.assertEqual(budget["used_before"], len(self.breakouts["strategy"]["versions"]))
        self.assertEqual(self.plan["strategy"]["versions_on_these_years"], total)
        version = self.report["versions"][early.EVERY_SIGNAL]
        self.assertAlmostEqual(version["alpha_used"], 0.05 / 3)
        self.assertEqual(
            version["outcome"],
            "FORWARD_SHADOW_REVIEW" if all(version["checks"].values()) else "REJECT",
        )

    def test_its_signals_are_not_the_daily_breakouts(self) -> None:
        own = breakouts = near = 0
        for seed in range(12):
            series = _coin("ETHUSDT", 100 + seed, days=1000)
            days = {
                plan.signal_time_ms // DAY
                for c in early.members(self.breakouts, self.registry)
                for plan in price.build_plans(series, c, self.breakouts["rules"])
            }
            breakouts += len(days)
            for c in later.members(self.plan):
                for plan in trendline.build_plans(series, c, self.plan["rules"]):
                    day = plan.signal_time_ms // DAY
                    own += 1
                    near += any(day - 3 <= other <= day + 3 for other in days)
        self.assertGreater(own, 200)
        self.assertGreater(breakouts, 100)
        self.assertLess(near / own, 0.3)

    def test_the_plan_approves_one_research_run_only(self) -> None:
        allowed = {"execution_authorized", "provider_access_authorized", "workflow_created"}
        self.assertEqual({k for k, v in self.plan["authority"].items() if v}, allowed)
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual(receipt["maximum_results"], 1)
        self.assertEqual(receipt["plan"], self.script.PLANS[NAME][0])
        self.assertIn("pionex_validation_year_access", receipt["not_authorized"])
        workflow = (ROOT / receipt["workflow"]).read_text(encoding="utf-8")
        self.assertIn(f"- {NAME}\n", workflow)


if __name__ == "__main__":
    unittest.main()
