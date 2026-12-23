from __future__ import annotations

import io
import json
import random
import tempfile
import unittest
from array import array
from pathlib import Path
from unittest import mock

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import crash_rebound_v0_1 as crash
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import pionex_all_coin_sources_v0_1 as sources
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from tests.test_binance_vision import checksum_for, make_zip
from tests.test_coin_long_short_v0_1 import DAY, FIRST, START, _load
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "crash-rebound-v0-1"
PLAN = _load("config/crash_rebound_plan_v0_1.json")
SHARED = _load("config/learned_rank_later_years_plan_v0_1.json")
HALF, HALVES = crash.HALF_MS, crash.DAY_HALVES
DAYS = (shared.utc_ms("2025-08-01T00:00:00Z") - START) // DAY
RULE = crash.Setting("x", 0.04, 24, 10)
FREE = {"fee": 0.0, "slippage": 0.0}
COSTS = {"fee": 5.0, "slippage": 5.0}


def _coin(symbol: str, prices, *, first_day: int = 0, rates=lambda half: 0.0, volume: float = 2e6):
    """A coin whose half hours close at `prices`. Each opens at the close before it."""

    prices, rows, before = list(prices), [], None
    for i in range(0, len(prices), 8):
        closes = prices[i : i + 8]
        opens = [closes[0] if before is None else before, *closes[:-1]]
        before = closes[-1]
        rows.append(sources.HalfHourCandle(
            START + first_day * DAY + i * HALF, opens[0], max(*opens, *closes),
            min(*opens, *closes), closes[-1], volume / 6 / closes[-1],
            array("d", opens), array("d", closes),
        ))
    funding = [
        FundingPoint(symbol, START + first_day * DAY + i * HALF, rates(i))
        for i in range(0, len(prices), 16)
    ]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series


def _lane(series) -> crash.Lane:
    every = frozenset(panel.month_start(START + d * DAY) for d in range(DAYS))
    return crash.Lane(panel.Coin(series, every))


def _path(days: int, *steps: tuple[int, float]) -> list[float]:
    """A flat price that is multiplied by a factor at the close of some half hours."""

    changes, price, output = dict(steps), 100.0, []
    for half in range(days * HALVES):
        price *= changes.get(half, 1.0)
        output.append(price)
    return output


def _run(lanes, days: range, cost=FREE, rule=RULE, multiple: float = 4.0) -> crash.Account:
    return crash.run_account(
        lanes, crash.entries(lanes, rule, days), rule, days, cost, multiple)


class EventTests(unittest.TestCase):
    def test_the_purchase_is_at_the_open_after_a_fall_of_four_percent(self) -> None:
        lane = _lane(_coin("A", _path(6, (50, 0.961), (100, 0.96), (150, 0.90))))
        origin = FIRST * HALVES
        # 3.9 percent is too little. The fall of 10 percent comes 50 half hours after the first.
        self.assertEqual(lane.crashes(RULE), [origin + 101, origin + 151])

    def test_later_falls_within_a_day_do_not_count(self) -> None:
        origin = FIRST * HALVES
        lane = _lane(_coin("A", _path(6, (100, 0.9), (147, 0.9), (148, 0.9))))
        self.assertEqual(lane.crashes(RULE), [origin + 101, origin + 149])

    def test_a_fall_in_two_steps_is_not_a_crash_and_a_later_day_changes_nothing(self) -> None:
        slow = _lane(_coin("A", _path(6, (100, 0.97), (101, 0.97))))
        self.assertEqual(slow.crashes(RULE), [])
        short = _lane(_coin("A", _path(3, (100, 0.9))))
        long = _lane(_coin("A", _path(6, (100, 0.9), (200, 0.5))))
        self.assertEqual(short.crashes(RULE), long.crashes(RULE)[:1])

    def test_only_eligible_months_are_traded(self) -> None:
        series = _coin("A", _path(200, (20 * HALVES, 0.9), (130 * HALVES, 0.9)))
        months = panel.eligible_months(series, SHARED["eligibility"])
        lane = crash.Lane(panel.Coin(series, months))
        found = crash.entries([lane], RULE, range(FIRST, FIRST + 200))
        self.assertEqual(found, {(FIRST + 130) * HALVES + 1: [0]})


class AccountTests(unittest.TestCase):
    DAYS = range(FIRST, FIRST + 5)

    def test_a_trade_lasts_one_day_and_earns_the_recovery(self) -> None:
        # Bought at 90 after half hour 60. The price rises 5 percent before the sale at 109.
        lane = _lane(_coin("A", _path(5, (60, 0.9), (80, 1.05), (109, 1.5))))
        account = _run([lane], self.DAYS)
        (trade,) = account.trades
        self.assertEqual((trade.entry, trade.exit), (lane.start + 61, lane.start + 109))
        self.assertAlmostEqual(trade.result, 0.1 * 0.05)
        self.assertAlmostEqual(account.daily[1], 0.1 * 0.05)
        self.assertEqual([round(v, 9) for v in account.daily[2:]], [0, 0, 0])
        self.assertAlmostEqual(sum(account.exposure) * HALVES, 48 * 0.1)

    def test_the_purchase_pays_four_times_the_slippage(self) -> None:
        lane = _lane(_coin("A", _path(5, (60, 0.9))))
        account = _run([lane], self.DAYS, COSTS)
        # Fee 0.05 percent twice, slippage 0.20 and 0.05 percent.
        self.assertAlmostEqual(account.trades[0].result, -0.1 * 0.0035)
        self.assertAlmostEqual(account.parts["fees"], -0.1 * 0.001)
        self.assertAlmostEqual(account.parts["slippage"], -0.1 * 0.0025)
        self.assertAlmostEqual(sum(account.parts.values()), account.trades[0].result)

    def test_funding_between_the_purchase_and_the_sale_is_paid(self) -> None:
        lane = _lane(_coin("A", _path(5, (47, 0.9)), rates=lambda half: 0.001))
        account = _run([lane], self.DAYS)
        # Bought at half hour 48 and sold at 96. Payments at 64, 80 and 96 belong to the holder.
        self.assertEqual(account.trades[0].entry - lane.start, 48)
        self.assertAlmostEqual(account.trades[0].result, -0.1 * 0.003)
        self.assertAlmostEqual(account.parts["funding"], -0.1 * 0.003)

    def test_coins_that_crash_together_share_the_free_places(self) -> None:
        early = [_lane(_coin(f"E{n}", _path(5, (50, 0.9)))) for n in range(4)]
        crowd = [_lane(_coin(f"L{n:02d}", _path(5, (60, 0.9)))) for n in range(12)]
        late = [_lane(_coin("Z", _path(5, (70, 0.9))))]
        account = _run([*early, *crowd, *late], self.DAYS)
        shares = [t.share for t in sorted(account.trades, key=lambda t: t.lane)]
        self.assertEqual(shares[:4], [0.1] * 4)
        for share in shares[4:]:
            self.assertAlmostEqual(share, 0.6 / 12)
        self.assertEqual(len(shares), 16)  # Nothing is left for the last coin.
        self.assertAlmostEqual(sum(shares), 1.0)

    def test_a_coin_that_disappears_is_sold_at_its_last_price(self) -> None:
        lane = _lane(_coin("GONE", _path(2, (60, 0.9), (90, 0.2))))
        account = _run([lane], self.DAYS)
        self.assertEqual(account.trades[0].exit, lane.end)
        self.assertAlmostEqual(account.trades[0].result, -0.1 * 0.8)
        self.assertAlmostEqual(account.daily[1] + account.daily[2], -0.08)
        self.assertGreater(account.largest_fall_pct, 7.99)

    def test_open_positions_are_sold_at_the_end(self) -> None:
        lane = _lane(_coin("A", _path(5, (4 * HALVES + 20, 0.9), (4 * HALVES + 30, 1.1))))
        account = _run([lane], self.DAYS, COSTS)
        self.assertEqual(account.trades[0].exit, self.DAYS.stop * HALVES)
        self.assertAlmostEqual(account.daily[-1], account.trades[0].result)


class MomentTests(unittest.TestCase):
    def test_a_recovery_is_found_and_wild_prices_alone_are_not(self) -> None:
        def p_value(recovery: float, seed: int) -> float:
            rng, lanes = random.Random(seed), []
            for n in range(6):
                prices, price, wild = [], 100.0, 0
                for half in range(700 * HALVES):
                    crashed = rng.random() < 0.002
                    price *= 1 + rng.gauss(0, 0.012 if wild else 0.004)
                    # The usual drift pays for the crashes, so a random moment is a fair game.
                    price *= 1 + recovery / HALVES * (wild > 0) + 0.06 * (0.002 - crashed)
                    wild = HALVES if crashed else max(0, wild - 1)
                    prices.append(price)
                lanes.append(_lane(_coin(f"C{n}", prices)))
            account = _run(lanes, range(FIRST, FIRST + 700))
            return crash.moment_test(lanes, account.trades, samples=199, seed=1)["p_value"]

        self.assertLessEqual(p_value(0.05, 1), 0.01)
        noise = [p_value(0.0, seed) for seed in range(2, 12)]
        self.assertGreater(min(noise), 0.01)
        self.assertGreater(sum(noise) / len(noise), 0.3)
        self.assertGreater(p_value(-0.05, 1), 0.9)

    def test_coins_that_crash_together_move_together(self) -> None:
        lanes = [_lane(_coin(f"C{n}", _path(31, (500, 0.9), (505, 1.1)))) for n in range(5)]
        account = _run(lanes, range(FIRST, FIRST + 31))
        test = crash.moment_test(lanes, account.trades, samples=99, seed=1)
        self.assertAlmostEqual(test["observed_average_gain_per_trade_in_account_pct"], 1.0)
        # One month has no spread, so nothing can be certain.
        self.assertEqual((test["observed_certainty"], test["p_value"]), (0.0, 1.0))


class SourceTests(unittest.TestCase):
    QUARTER = 15 * 60_000

    def _quarters(self, count: int, first: int = 0) -> list[Candle]:
        return [
            Candle(START + i * self.QUARTER, 100 + i, 103 + i, 99 + i, 101 + i, 2.0)
            for i in range(first, first + count)
        ]

    def test_quarter_hours_become_half_hours_and_four_hour_candles(self) -> None:
        rows = self._quarters(33)
        first, second = sources.with_half_hours(rows)
        self.assertEqual((first.time_ms, second.time_ms), (START, START + panel.STEP_MS))
        self.assertEqual(list(first.opens), [100, 102, 104, 106, 108, 110, 112, 114])
        self.assertEqual(list(first.closes), [102, 104, 106, 108, 110, 112, 114, 116])
        self.assertEqual((first.open, first.high, first.low, first.close, first.volume),
                         (100, 118, 99, 116, 32.0))

    def test_an_incomplete_candle_is_left_out(self) -> None:
        rows = self._quarters(48)
        del rows[20]
        self.assertEqual([c.time_ms for c in sources.with_half_hours(rows)],
                         [START, START + 2 * panel.STEP_MS])
        self.assertEqual(len(sources.with_half_hours(self._quarters(40, first=5))), 1)

    def test_the_archives_are_read_in_quarter_hours(self) -> None:
        check = {
            "source_interval": "15m", "half_hours": True, "funding_timestamp_tolerance_ms": 50,
            "maximum_missing_month_share": 0.0,
            "coins": [{"symbol": "AUSDT", "first_month": "2020-01", "last_month": "2020-01"}],
        }
        year = {"start_utc": "2020-01-01T00:00:00Z", "end_exclusive_utc": "2020-02-01T00:00:00Z"}
        bars = [f"{START + i * self.QUARTER},100,102,99,101,2,0,200,9,1,60,0" for i in range(31 * 96)]
        rates = ["calc_time,funding_interval_hours,last_funding_rate",
                 *(f"{START + i * 16 * HALF},8,0.0001" for i in range(31 * 3))]

        def read(url: str) -> bytes:
            name = url.rsplit("/", 1)[1].removesuffix(".CHECKSUM")
            self.assertTrue("-15m-" in name or "fundingRate" in name)
            payload = make_zip(
                name.replace(".zip", ".csv"), rates if "fundingRate" in name else bars)
            return checksum_for(name, payload).encode() if url.endswith("CHECKSUM") else payload

        (item,), receipt = sources.load_delisted(read, check, year)
        self.assertEqual((len(item.candles), receipt["missing_months"]), (31 * 6, []))
        self.assertEqual(_lane(item).end - _lane(item).start, 31 * HALVES)


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.path = cls.script.PLANS[NAME][0]
        cls.plan = cls.script.load_plan(cls.path)

    def _world(self, recovery: float, coins: int = 32) -> list[shared.SymbolSeries]:
        """Calm coins that crash now and then, and recover by `recovery` within a day."""

        rng, output = random.Random(5), []
        for coin in self.plan["data"]["coins"][:coins]:
            price, prices, left = 100.0, [], 0
            for _ in range(DAYS * 8):
                # One draw for three hours keeps the test fast.
                move = rng.gauss(0, 0.004)
                crashed = not left and rng.random() < 0.004
                for half in range(6):
                    price *= 1 + move / 6 - 0.06 * (crashed and half == 0)
                    price *= 1 + (recovery / HALVES if left else 0.0)
                    left = HALVES if crashed and half == 0 else max(0, left - 1)
                    prices.append(price)
            output.append(_coin(coin["symbol"], prices))
        return output

    def _evaluate(self, recovery: float) -> dict:
        return crash.evaluate(
            series=self._world(recovery), proposal=self.plan, registry_config={},
            edge_policy=_load(self.plan["decision"]["edge_policy"]), strategy_config={},
        )

    def test_coins_that_recover_pass_and_noise_does_not(self) -> None:
        good = self._evaluate(0.03)
        result = good["result"]
        self.assertEqual(good["outcome"], "PIONEX_CLOSED_YEAR_TEST", result["checks"])
        self.assertEqual(good["schema"], "qookey-crash-rebound-report-v0.1")
        self.assertAlmostEqual(result["alpha_used"], 0.05 / 13)
        self.assertEqual(len(result["checks"]), 8)
        self.assertEqual(list(good["settings"].values()), [
            {"drop": 0.04, "holding_hours": 24, "places": 10}])
        for year in result["year_trades"]:
            self.assertGreater(year["trades"], 100)
            self.assertAlmostEqual(year["average_result_pct"], 2.6, delta=0.4)
        self.assertGreaterEqual(result["half_hour_drawdown_pct"], result["daily_drawdown_pct"])
        self.assertLessEqual(result["largest_daily_exposure"], 1 + 1e-9)
        self.assertFalse(any(good["authority"].values()))
        self.assertEqual(self._evaluate(0.0)["outcome"], "REJECT")

    def test_the_plan_grants_one_run_on_the_shared_years(self) -> None:
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        self.assertIn(f"- {NAME}\n", (ROOT / receipt["workflow"]).read_text(encoding="utf-8"))
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"}
        )
        self.assertEqual(
            self.plan["data"], {**SHARED["data"], "source_interval": "15m", "half_hours": True})
        for name in ("partitions", "eligibility", "costs_bps_per_side", "gates"):
            self.assertEqual(self.plan[name], SHARED[name])
        self.assertFalse(self.plan["partitions"]["pionex_validation_year_opened"])
        self.assertEqual(self.plan["rules"], PLAN["rules"])
        self.assertEqual(self.plan["rules"]["direction"], "LONG_ONLY")
        self.assertEqual(self.plan["monthly_budget_usd"], 0)

    def test_there_is_one_setting_and_every_earlier_test_is_counted(self) -> None:
        (setting,) = crash.settings(self.plan)
        self.assertEqual((setting.drop, setting.holding_hours, setting.places), (0.04, 24, 10))
        more = {"strategy": {"parameters": {**PLAN["strategy"]["parameters"], "drop": [0.03, 0.04]}}}
        with self.assertRaises(crash.CrashReboundError):
            crash.settings(more)
        before = _load("config/order_flow_rank_plan_v0_1.json")["trial_budget"]
        used = before["used_before"] + before["used_by_this_plan"]
        self.assertEqual(self.plan["trial_budget"]["used_before"], used)
        self.assertEqual(self.plan["strategy"]["versions_on_these_years"], used + 1)

    def test_the_workflow_script_runs_the_plan(self) -> None:
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        coins = self._world(0.0, coins=6)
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
        self.assertIs(load.call_args.args[1]["half_hours"], True)
        self.assertEqual(report["outcome"], "REJECT")  # Too few coins for the limit.
        self.assertEqual(len(report["run"]["sources"][0]["half_hours_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
