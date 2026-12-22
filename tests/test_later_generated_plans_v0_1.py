"""The second generated Pionex batch, and the first batch's best idea on earlier years."""

from __future__ import annotations

import importlib.util
import json
import math
import random
import unittest
from pathlib import Path
from unittest import mock

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import channel_2140_methods_v0_1 as methods
from crypto_autopilot.research import daily_breakout_earlier_years_v0_1 as early
from crypto_autopilot.research import generated_idea_earlier_years_v0_1 as idea
from crypto_autopilot.research import later_generated_batch_evaluation_v0_1 as later
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

ROOT = Path(__file__).resolve().parents[1]
BATCH, THRUST = "generated-pionex-batch-2-v0-1", "volume-thrust-earlier-years-v0-1"
STEP, DAY = panel.STEP_MS, panel.DAY_MS


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _script():
    path = ROOT / "scripts/run_trend_family_evaluation_v0_1.py"
    spec = importlib.util.spec_from_file_location("run_trend_family_evaluation_v0_1", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _coin(symbol: str, start: str, days: int) -> shared.SymbolSeries:
    rng, price, candles = random.Random(symbol), 100.0, []
    first = shared.utc_ms(start)
    for i in range(days * 6):
        before = price
        price *= math.exp(0.004 * math.sin(i / 90) + rng.gauss(0, 0.014))
        high, low = max(before, price) * 1.004, min(before, price) * 0.996
        volume = 1e5 * rng.lognormvariate(0, 0.6)
        candles.append(Candle(first + i * STEP, before, high, low, price, volume))
    funding = [FundingPoint(symbol, first + i * 2 * STEP, 0.0001) for i in range(days * 3)]
    (series,) = panel.contiguous_series(symbol, candles, funding)
    return series


class _Plans(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.plans = {n: cls.script.load_plan(cls.script.PLANS[n][0]) for n in (BATCH, THRUST)}
        cls.registry = _load("config/strategy_research_loop_v0_1.json")

    def _policies(self, name: str) -> dict:
        plan = self.plans[name]
        return {
            "proposal": plan,
            "registry_config": self.registry,
            "edge_policy": _load(plan["decision"]["edge_policy"]),
            "strategy_config": _load(plan["rules"]["risk_config"]),
        }


class AuthorityTests(_Plans):
    def test_each_plan_grants_one_research_run(self) -> None:
        for name, plan in self.plans.items():
            receipt = _load(plan["authority_receipt"])
            self.assertEqual(receipt["plan"], self.script.PLANS[name][0])
            self.assertEqual(receipt["maximum_results"], 1)
            workflow = (ROOT / receipt["workflow"]).read_text(encoding="utf-8")
            self.assertIn(f"- {name}\n", workflow)
            self.assertEqual(
                {k for k, v in plan["authority"].items() if v},
                {"execution_authorized", "provider_access_authorized", "workflow_created"},
            )


class SecondBatchTests(_Plans):
    def test_every_earlier_trial_counts_and_none_can_lead(self) -> None:
        plan = self.plans[BATCH]
        strategies = later.strategies(plan, self.registry)
        earlier = methods.strategies(plan["earlier_plan"], self.registry).trials
        self.assertEqual(strategies.trials[: len(earlier)], earlier)
        self.assertEqual((len(earlier), len(strategies.trials)), (136, 160))
        self.assertFalse({c.family for c in earlier} & strategies.selectable)
        leading = [c for c in strategies.trials if c.family in strategies.selectable]
        self.assertEqual({c.candidate_id for c in leading}, {c.candidate_id for c in strategies.trials[136:]})

    def test_earlier_trials_keep_the_terms_of_their_own_plan(self) -> None:
        plan = self.plans[BATCH]
        for name in ("data", "partitions", "eligibility", "costs_bps_per_side", "breadth_gate",
                     "delisted_check", "decision"):
            self.assertEqual(plan[name], plan["earlier_plan"][name])
        for name, value in plan["earlier_plan"]["rules"].items():
            self.assertEqual(plan["rules"][name], value)

    def test_a_wrong_trial_count_stops_the_run(self) -> None:
        plan = self.plans[BATCH]
        count = {**plan["candidate_count"], "trials_including_earlier_plans": 159}
        with self.assertRaisesRegex(panel.AllCoinEvaluationError, "trial count"):
            later.strategies({**plan, "candidate_count": count}, self.registry)

    def test_a_run_reports_all_groups_with_a_third_of_the_allowance(self) -> None:
        inputs = {**self._policies(BATCH), "load_delisted": list}
        inputs["selection_policy"] = _load(self.plans[BATCH]["selection"]["policy"])
        symbol = self.plans[BATCH]["data"]["symbols"][0]
        series = [_coin(symbol, "2023-01-01T00:00:00Z", 900)]
        with mock.patch.object(panel, "evaluate", wraps=panel.evaluate) as evaluate:
            report = later.evaluate(series=series, **inputs)
        used = evaluate.call_args.kwargs["edge_policy"]
        self.assertEqual(used["schema_version"], "strategy_edge_validation_v0_2")
        self.assertAlmostEqual(used["policy"]["alpha"], 0.05 / 3)
        self.assertEqual((report["trial_count"], len(report["groups"])), (160, 30))
        judged = [g for g in report["groups"].values()
                  if g["selection"]["status"] != "COMPARISON_ONLY"]
        self.assertEqual(len(judged), 6)
        for group in judged:
            self.assertGreater(sum(c["total_trades"] for c in group["candidates"].values()), 0)
        self.assertFalse(any(report["authority"].values()))


class EarlierYearsTests(_Plans):
    def test_it_trades_the_four_settings_of_the_pionex_batch(self) -> None:
        settings = idea.members(self.plans[THRUST])
        first = self.script.load_plan("config/generated_pionex_batch_1_evaluation_v0_1.json")
        batch = idea.generated.load_batch(first)
        self.assertEqual(settings, batch["volume_thrust/none/SWING/wide"])
        for name in ("direction", "entry", "same_bar_stop_and_target", "horizon_intervals",
                     "maximum_holding_hours", "exits", "risk_config"):
            self.assertEqual(self.plans[THRUST]["rules"][name], first["rules"][name])
        self.assertEqual(self.plans[THRUST]["costs_bps_per_side"], first["costs_bps_per_side"])

    def test_a_changed_idea_stops_the_run(self) -> None:
        plan = self.plans[THRUST]
        for change in ({"settings": 3}, {"idea": "volume_thrust/none/SWING/quick"}):
            with self.assertRaisesRegex(early.EarlierYearsError, "settings of the idea"):
                idea.members({**plan, "strategy": {**plan["strategy"], **change}})

    def test_the_result_is_one_version_and_counts_the_three_before_it(self) -> None:
        plan, script = self.plans[THRUST], self.script
        before = [
            script.load_plan(script.PLANS[name][0])["strategy"]["versions"]
            for name in ("daily-breakout-earlier-years-v0-1", "trendline-break-earlier-years-v0-1")
        ]
        self.assertEqual(plan["trial_budget"]["used_before"], sum(map(len, before)))
        start, days = "2020-01-01T00:00:00Z", 1308
        series = [_coin(symbol, start, days) for symbol in ("BTCUSDT", "ETHUSDT")]
        report = idea.evaluate(series=series, **self._policies(THRUST))
        self.assertEqual(report["schema"], "qookey-generated-idea-earlier-years-report-v0.1")
        self.assertEqual(list(report["versions"]), [early.EVERY_SIGNAL])
        version = report["versions"][early.EVERY_SIGNAL]
        self.assertAlmostEqual(version["alpha_used"], 0.05 / 4)
        self.assertGreater(min(version["year_trades_per_setting"]), 0)
        self.assertEqual(report["outcome"], "REJECT")  # Two coins are too few.
        self.assertFalse(any(report["authority"].values()))
        ends = shared.utc_ms(plan["data"]["end_exclusive_utc"])
        self.assertEqual(ends, shared.utc_ms("2023-08-01T00:00:00Z"))


if __name__ == "__main__":
    unittest.main()
