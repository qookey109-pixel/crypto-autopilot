from __future__ import annotations

import io
import json
import math
import random
import statistics
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.research import coin_long_short_v0_1 as pairs
from crypto_autopilot.research import low_volume_reversal_v0_1 as quiet
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.pionex_all_coin_sources_v0_1 import TakerCandle
from tests.test_coin_long_short_v0_1 import DAY, FIRST, START, STEP, _load
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "low-volume-reversal-v0-1"
SHARED = _load("config/learned_rank_later_years_plan_v0_1.json")
DAYS = (shared.utc_ms("2025-08-01T00:00:00Z") - START) // DAY
SETTING = quiet.Setting("x", 1, 30, 3)
RULES = {"days_to_replace_the_portfolio": 1, "minimum_ranked_coins": 20, "minimum_held_coins": 5}


def _coin(symbol: str, moves, values) -> shared.SymbolSeries:
    """A coin with its log price change and its traded value of each day."""

    price, rows = 100.0, []
    for day, (move, value) in enumerate(zip(moves, values, strict=True)):
        for bar in range(6):
            before = price
            price *= math.exp(move / 6)
            rows.append(TakerCandle(
                START + day * DAY + bar * STEP, before, max(before, price), min(before, price),
                price, value / 6 / price, value / 6, value / 12,
            ))
    funding = [FundingPoint(symbol, START + i * 2 * STEP, 1e-5) for i in range(len(moves) * 3)]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series


def _lane(series) -> quiet.Lane:
    every = frozenset(panel.month_start(START + d * DAY) for d in range(DAYS))
    return quiet.Lane(panel.Coin(series, every))


class SignalTests(unittest.TestCase):
    def test_the_shock_compares_the_last_day_with_the_30_days_before_it(self) -> None:
        rng = random.Random(1)
        values = [math.exp(rng.gauss(13, 0.4)) for _ in range(50)]
        before, last = values[-31:-1], values[-1]
        expected = math.log(last / statistics.fmean(before)) / statistics.stdev(
            math.log(v) for v in before)
        self.assertAlmostEqual(quiet.volume_shock(values, 30), expected)
        self.assertEqual(quiet.volume_shock(values[-31:], 30), quiet.volume_shock(values, 30))
        self.assertIsNone(quiet.volume_shock(values[-30:], 30))
        self.assertIsNone(quiet.volume_shock([*values[:-1], 0.0], 30))
        self.assertIsNone(quiet.volume_shock([*values[:-5], 0.0, *values[-4:]], 30))
        self.assertIsNone(quiet.volume_shock([5.0] * 40, 30))

    def test_the_shock_is_known_at_the_open_and_uses_no_later_day(self) -> None:
        rng = random.Random(2)
        moves = [rng.gauss(0, 0.03) for _ in range(80)]
        values = [math.exp(rng.gauss(13, 0.4)) for _ in range(80)]
        lane = _lane(_coin("A", moves, values))
        self.assertIsNone(lane.shock(FIRST, 30))
        self.assertIsNone(lane.shock(FIRST + 30, 30))
        self.assertAlmostEqual(lane.shock(FIRST + 31, 30), quiet.volume_shock(values[:31], 30))
        later = _lane(_coin("A", moves, [*values[:60], *[9e9] * 20]))
        for day in range(FIRST + 31, FIRST + 61):
            self.assertEqual(lane.shock(day, 30), later.shock(day, 30))
        self.assertNotEqual(lane.shock(FIRST + 61, 30), later.shock(FIRST + 61, 30))


class SidesTests(unittest.TestCase):
    def _market(self, count: int) -> quiet.Market:
        """On the last day, coin n moves by n steps and every second coin is quiet."""

        rng, coins = random.Random(3), []
        for n in range(count):
            moves = [rng.gauss(0, 0.01) for _ in range(40)] + [0.001 * (n - count / 2), 0.0]
            values = [1e6 * math.exp(rng.gauss(0, 0.1)) for _ in range(40)]
            values += [3e5 if n % 2 else 3e6, 1e6]
            coins.append(_coin(f"C{n:02d}", moves, values))
        return quiet.Market([_lane(c) for c in coins], RULES, range(FIRST + 41, FIRST + 42))

    def test_quiet_losers_are_bought_and_quiet_winners_are_shorted(self) -> None:
        market = self._market(45)
        (long,), (short,) = market.sides(SETTING)
        self.assertEqual(len(long), 5)
        names = [{market.lanes[i].symbol for i in side} for side in (long, short)]
        odd = [{f"C{n:02d}" for n in group if n % 2} for group in (range(15), range(30, 45))]
        self.assertTrue(names[0] <= odd[0] and names[1] <= odd[1], names)
        self.assertAlmostEqual(sum(long.values()), 0.5)
        self.assertAlmostEqual(sum(short.values()), -0.5)

    def test_too_few_coins_stay_in_cash(self) -> None:
        market = self._market(19)
        self.assertEqual(market.sides(SETTING), ([{}], [{}]))
        for day in market.open:  # Twenty coins are enough. Each side then holds the fewest.
            self.assertEqual([len(s) for s in self._market(20).quiet(day, SETTING)], [5, 5])


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.path = cls.script.PLANS[NAME][0]
        cls.plan = cls.script.load_plan(cls.path)
        cls.policy = _load(cls.plan["decision"]["edge_policy"])

    def _world(self, taken_back: float, coins: int = 34) -> list[shared.SymbolSeries]:
        """After a quiet day, a part of the coin's own move is taken back the next day."""

        rng = random.Random(9)
        market = [rng.gauss(0, 0.03) for _ in range(DAYS)]
        output = []
        for coin in self.plan["data"]["coins"][:coins]:
            moves, values, own = [], [], 0.0
            for day in range(DAYS):
                back = taken_back * own if values and values[-1] < 1e6 else 0.0
                own = rng.gauss(0, 0.03)
                moves.append(market[day] + own - back)
                values.append(1e6 * math.exp(rng.gauss(0, 0.4)))
            output.append(_coin(coin["symbol"], moves, values))
        return output

    def _evaluate(self, taken_back: float) -> dict:
        return quiet.evaluate(
            series=self._world(taken_back), proposal=self.plan, registry_config={},
            edge_policy=self.policy, strategy_config={},
        )

    def test_a_strong_reversal_passes_and_noise_pays_the_costs(self) -> None:
        good = self._evaluate(0.3)
        result = good["result"]
        self.assertEqual(good["outcome"], "PIONEX_CLOSED_YEAR_TEST", result["checks"])
        self.assertEqual(good["schema"], "qookey-low-volume-reversal-report-v0.1")
        self.assertEqual(len(result["year_return_pct"]), 5)
        self.assertAlmostEqual(result["alpha_used"], 0.05 / 14)
        self.assertEqual(
            list(good["settings"].values()), [{"return_days": 1, "volume_days": 30, "groups": 3}])
        parts = result["result_parts_pct"]
        self.assertAlmostEqual(parts["slippage"], 2 * parts["fees"])
        self.assertFalse(any(good["authority"].values()))
        self.assertFalse(good["relabeled_as_pionex"])
        noise = self._evaluate(0.0)
        self.assertEqual(noise["outcome"], "REJECT")
        self.assertLess(max(noise["result"]["year_return_pct"]), 0)

    def test_the_plan_grants_one_run_on_the_shared_years(self) -> None:
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        self.assertIn(f"- {NAME}\n", (ROOT / receipt["workflow"]).read_text(encoding="utf-8"))
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"}
        )
        self.assertEqual(self.plan["data"], {**SHARED["data"], "taker_values": True})
        for name in ("partitions", "eligibility", "gates", "decision"):
            self.assertEqual(self.plan[name], SHARED[name])
        self.assertFalse(self.plan["partitions"]["pionex_validation_year_opened"])
        self.assertEqual(
            self.plan["limits"], _load("config/coin_long_short_plan_v0_1.json")["limits"])
        self.assertEqual({name: self.plan["rules"][name] for name in RULES}, RULES)
        self.assertEqual(self.plan["monthly_budget_usd"], 0)

    def test_only_the_slippage_is_higher_than_in_the_other_plans(self) -> None:
        for name in ("base", "stress"):
            here, usual = self.plan["costs_bps_per_side"][name], SHARED["costs_bps_per_side"][name]
            self.assertEqual(here, {"fee": usual["fee"], "slippage": usual["slippage"] + 5})

    def test_there_is_one_setting_and_every_earlier_test_is_counted(self) -> None:
        (setting,) = quiet.settings(self.plan)
        self.assertEqual((setting.return_days, setting.volume_days, setting.groups), (1, 30, 3))
        before = _load("config/crash_rebound_plan_v0_1.json")["trial_budget"]
        used = before["used_before"] + before["used_by_this_plan"]
        self.assertEqual(self.plan["trial_budget"]["used_before"], used)
        self.assertEqual(self.plan["strategy"]["versions_on_these_years"], used + 1)
        longer = {**self.plan, "rules": {**self.plan["rules"], "days_to_replace_the_portfolio": 7}}
        with self.assertRaises(pairs.CoinLongShortError):
            quiet.evaluate(series=(), proposal=longer, registry_config={}, edge_policy={},
                           strategy_config={})

    def test_the_workflow_script_runs_the_plan(self) -> None:
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        coins = self._world(0.0, coins=22)
        module = self.script.pionex_all_coin_sources_v0_1
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(module, "load_delisted", return_value=(coins, {})) as load,
            mock.patch.dict("os.environ", hosted),
            mock.patch("sys.argv", ["x", "--plan", NAME, "--output", f"{folder}/report.json"]),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            self.assertEqual(self.script.main(), 0)
            report = json.loads(Path(folder, "report.json").read_text(encoding="utf-8"))
        self.assertIs(load.call_args.args[1]["taker_values"], True)
        self.assertEqual(report["outcome"], "REJECT")
        (source,) = report["run"]["sources"]
        self.assertEqual(len(source["taker_values_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
