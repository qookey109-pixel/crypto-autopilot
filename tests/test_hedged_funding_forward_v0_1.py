from __future__ import annotations

import copy
import hashlib
import io
import json
import math
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import hedged_funding_forward_v0_1 as forward
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "hedged-funding-forward-v0-1"
STEP, DAY = panel.STEP_MS, panel.DAY_MS
START, END = (shared.utc_ms(f"{day}T00:00:00Z") for day in ("2026-09-04", "2027-07-01"))
DAYS = (END - START) // DAY
SAME = ("eligibility", "costs_bps_per_side", "rules")


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _pair(symbol: str, rate, *, days: int = DAYS, seed: int = 1):
    """A coin whose perpetual always trades at the spot price. `rate(day)` is one payment."""

    rng, price, rows = random.Random(seed), 100.0, []
    for i in range(days * 6):
        before = price
        price *= math.exp(rng.gauss(0, 0.004))
        high, low = max(before, price) * 1.001, min(before, price) * 0.999
        rows.append(Candle(START + i * STEP, before, high, low, price, 1e5))
    funding = [FundingPoint(symbol, START + i * 2 * STEP, rate(i // 3)) for i in range(days * 3)]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series, {c.time_ms: c for c in rows}


class ForwardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.path = cls.script.PLANS[NAME][0]
        cls.plan = cls.script.load_plan(cls.path)
        cls.policies = {
            "registry_config": {},
            "edge_policy": _load(cls.plan["decision"]["edge_policy"]),
            "strategy_config": _load(cls.plan["rules"]["risk_config"]),
        }

    def _evaluate(self, rate, *, leaves: int = 0) -> dict:
        """36 coins. The last `leaves` coins stop trading 40 days before the end."""

        symbols = self.plan["data"]["symbols"][:36]
        pairs = [
            _pair(s, lambda d, n=n: rate(d, n), seed=n,
                  days=DAYS - 40 if n >= len(symbols) - leaves else DAYS)
            for n, s in enumerate(symbols)
        ]
        plan = copy.deepcopy(self.plan)
        plan["data"]["symbols"] = symbols
        return forward.evaluate(
            series=[series for series, _ in pairs],
            spot={series.symbol: rows for series, rows in pairs},
            proposal=plan, **self.policies,
        )

    def test_high_funding_that_moves_between_coins_passes(self) -> None:
        report = self._evaluate(lambda d, n: 0.0008 if (d // 20 + n) % 4 == 0 else 0.0)
        result = report["result"]
        self.assertEqual(report["outcome"], "SHADOW_WITH_BOTH_LEGS", result["checks"])
        self.assertEqual(result["outcome"], report["outcome"])
        self.assertEqual(len(result["checks"]), 11)
        self.assertEqual(len(result["year_return_pct"]), 2)
        self.assertAlmostEqual(result["alpha_used"], 0.05 / 4)
        self.assertEqual(result["coins_that_left"], [])
        self.assertEqual(report["schema"], "qookey-hedged-funding-forward-report-v0.1")
        self.assertFalse(any(report["authority"].values()))

    def test_no_funding_and_less_than_dollar_interest_are_rejected(self) -> None:
        nothing = self._evaluate(lambda d, n: 0.0)["result"]
        self.assertEqual((nothing["outcome"], nothing["total_return_pct"]), ("REJECT", 0.0))
        little = self._evaluate(lambda d, n: 0.0006 if d % 90 < 11 + n % 2 else 0.0)["result"]
        self.assertGreater(little["total_return_pct"], 0)
        self.assertAlmostEqual(little["dollar_interest_total_return_pct"], 2.17, delta=0.02)
        self.assertFalse(little["checks"]["better_than_dollar_interest"])
        self.assertEqual(little["outcome"], "REJECT")

    def test_each_coin_that_left_costs_a_part_of_one_slot(self) -> None:
        def rate(day: int, coin: int) -> float:
            return 0.0008 if (day // 20 + coin) % 4 == 0 else 0.0

        report = self._evaluate(rate, leaves=3)
        result = report["result"]
        self.assertEqual(result["coins_that_left"], sorted(self.plan["data"]["symbols"][33:36]))
        self.assertAlmostEqual(result["charge_for_coins_that_left_pct"], 0.3)
        ahead = result["total_return_pct"] - result["dollar_interest_total_return_pct"]
        self.assertIs(result["checks"]["profit_covers_coins_that_left"], ahead > 0.3)
        series, spot = _pair("A", lambda d: 0.0)
        self.assertEqual(forward.coins_that_left(["A"], [series], {"A": spot}, END), [])
        early = {at: c for at, c in spot.items() if at < END - DAY}
        self.assertEqual(forward.coins_that_left(["A"], [series], {"A": early}, END), ["A"])
        self.assertEqual(forward.coins_that_left(["A", "B"], [series], {"A": spot}, END), ["B"])

    def test_strategy_costs_and_rules_are_those_of_the_finished_plans(self) -> None:
        first = _load("config/hedged_funding_plan_v0_1.json")
        slots = _load("config/funding_portfolio_earlier_years_plan_v0_1.json")
        for name in SAME:
            self.assertEqual(self.plan[name], first[name])
        for name in ("parameters", "slots", "entry", "exit", "control", "settings"):
            self.assertEqual(self.plan["strategy"][name], slots["strategy"][name])
        for name, value in self.plan["gates"].items():
            if name not in ("minimum_trades_per_year", "why_eight"):
                self.assertEqual(value, first["gates"][name])
        self.assertGreaterEqual(4 * self.plan["gates"]["minimum_trades_per_year"],
                                first["gates"]["minimum_trades_per_year"])
        self.assertLessEqual(set(self.plan["data"]["symbols"]), set(first["data"]["symbols"]))
        self.assertEqual(len(self.plan["data"]["symbols"]), self.plan["data"]["coin_count"])

    def test_the_window_is_new_and_leaves_the_sealed_days_out(self) -> None:
        edges = [shared.utc_ms(v) for v in self.plan["partitions"]["year_boundaries_utc"]]
        self.assertGreater(edges[0], shared.utc_ms(f"{self.plan['status_date']}T00:00:00Z"))
        self.assertGreaterEqual(shared.utc_ms(self.plan["data"]["start_utc"]),
                                shared.utc_ms("2026-09-04T00:00:00Z"))
        self.assertEqual(shared.utc_ms(self.plan["data"]["end_exclusive_utc"]), edges[-1])
        self.assertGreaterEqual(shared.utc_ms(self.plan["not_before_utc"]), edges[-1])

    def test_the_code_of_the_strategy_has_not_changed(self) -> None:
        for path, digest in self.plan["frozen_code_sha256"].items():
            self.assertEqual(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), digest, path)

    def test_the_owner_approved_one_run_with_the_same_limits(self) -> None:
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        self.assertEqual(receipt["not_before_utc"], self.plan["not_before_utc"])
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"}
        )

    def test_it_runs_only_after_approval_and_after_the_window(self) -> None:
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        ended = shared.utc_ms(self.plan["not_before_utc"]) / 1000
        waiting = {**self.plan, "status": "WAITING_FOR_OWNER"}
        with mock.patch.object(self.script.time, "time", return_value=ended):
            self.script.require_authority(self.plan, hosted)
            with self.assertRaises(self.script.NotAuthorizedError):
                self.script.require_authority(waiting, hosted)
        with mock.patch.object(self.script.time, "time", return_value=ended - 1):
            with self.assertRaises(self.script.NotAuthorizedError):
                self.script.require_authority(self.plan, hosted)

        pairs = [_pair(s, lambda d: 0.0004, seed=n)
                 for n, s in enumerate(self.plan["data"]["symbols"][:2])]
        spot = {series.symbol: rows for series, rows in pairs}
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(self.script.time, "time", return_value=ended),
            mock.patch.object(self.script.pionex_all_coin_sources_v0_1, "load_pionex",
                              return_value=([series for series, _ in pairs], [], 1)),
            mock.patch.object(self.script.hedged_funding_v0_1, "load_spot",
                              return_value=(spot, [], 1)),
            mock.patch.dict("os.environ", hosted),
            mock.patch("sys.argv", ["x", "--plan", NAME, "--output", f"{folder}/report.json"]),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            self.assertEqual(self.script.main(), 0)
            report = json.loads(Path(folder, "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["run"]["plan"], self.path)
        self.assertEqual(report["outcome"], "REJECT")  # Too few coins for the gate.
        self.assertIn(f"- {NAME}\n", (ROOT / ".github/workflows/trend-family-evaluation-v0-1.yml")
                      .read_text(encoding="utf-8"))
        self.assertEqual(self.plan["monthly_budget_usd"], 0)


if __name__ == "__main__":
    unittest.main()
