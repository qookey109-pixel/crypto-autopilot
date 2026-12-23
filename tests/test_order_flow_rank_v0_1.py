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
from crypto_autopilot.binance.vision import BinanceVisionArchiveKey, BinanceVisionEvidenceError
from crypto_autopilot.research import coin_long_short_v0_1 as pairs
from crypto_autopilot.research import order_flow_rank_v0_1 as flow
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import pionex_all_coin_sources_v0_1 as sources
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from tests.test_binance_vision import checksum_for, make_zip
from tests.test_coin_long_short_v0_1 import DAY, FIRST, RULES, START, STEP, _load
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "order-flow-rank-v0-1"
SHARED = _load("config/learned_rank_later_years_plan_v0_1.json")
DAYS = (shared.utc_ms("2025-08-01T00:00:00Z") - START) // DAY


def _coin(symbol: str, moves, balances) -> shared.SymbolSeries:
    """A coin with its price change and the log of buying over selling of each day."""

    price, rows = 100.0, []
    for day, (move, balance) in enumerate(zip(moves, balances, strict=True)):
        part = 1 / (1 + math.exp(-balance))
        for bar in range(6):
            before = price
            price *= math.exp(move / 6)
            rows.append(sources.TakerCandle(
                START + day * DAY + bar * STEP, before, max(before, price), min(before, price),
                price, 1e6 / price, 1e6, 1e6 * part,
            ))
    funding = [FundingPoint(symbol, START + i * 2 * STEP, 1e-5) for i in range(len(moves) * 3)]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series


def _lane(series) -> flow.Lane:
    every = frozenset(panel.month_start(START + d * DAY) for d in range(DAYS))
    return flow.Lane(panel.Coin(series, every))


class SignalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        rng = random.Random(3)
        cls.moves = [rng.gauss(0, 0.04) for _ in range(120)]
        cls.balances = [0.5 * m + rng.gauss(-0.02, 0.05) for m in cls.moves]
        cls.series = _coin("A", cls.moves, cls.balances)

    def test_the_weekly_flow_is_scaled_by_the_spread_of_the_last_30_days(self) -> None:
        found = flow.weekly_flow(self.series.candles)
        self.assertEqual(found[:29], [None] * 29)
        for day in (29, 77, 119):
            part = [1 / (1 + math.exp(-b)) for b in self.balances[day - 6 : day + 1]]
            week = math.log(sum(part) / sum(1 - p for p in part))
            spread = statistics.stdev(self.balances[day - 29 : day + 1])
            self.assertAlmostEqual(found[day], week / spread)

    def test_only_the_flow_beyond_the_price_is_left(self) -> None:
        rng = random.Random(4)
        x = [None, None, *(rng.gauss(0, 1) for _ in range(60))]
        y = [None if v is None else 3 + 2 * v + rng.gauss(0, 1) for v in x]
        y[10] = None
        found = list(flow.beyond_the_price(y, x))
        self.assertEqual([i for i, v in enumerate(found) if v is None], [0, 1, 10])
        for day in (5, 30, 61):
            rows = [(a, b) for a, b in zip(x[: day + 1], y[: day + 1]) if None not in (a, b)]
            line = statistics.linear_regression(*zip(*rows))
            self.assertAlmostEqual(found[day], y[day] - line.intercept - line.slope * x[day])
        explained = flow.beyond_the_price([None if v is None else 3 + 2 * v for v in x], x)
        self.assertLess(max(abs(v) for v in explained if v is not None), 1e-9)

    def test_the_score_is_known_at_the_open_and_uses_no_later_day(self) -> None:
        lane = _lane(self.series)
        self.assertIsNone(lane.score(FIRST, 7))
        self.assertIsNone(lane.score(FIRST + 29, 7))
        self.assertIsNotNone(lane.score(FIRST + 30, 7))
        shorter = _lane(_coin("A", self.moves[:60], self.balances[:60]))
        changed = _lane(_coin(
            "A", [*self.moves[:60], *[0.2] * 60], [*self.balances[:60], *[2.0] * 60]))
        for day in range(FIRST + 30, FIRST + 61):
            self.assertEqual(lane.score(day, 7), shorter.score(day, 7))
            self.assertEqual(lane.score(day, 7), changed.score(day, 7))
        self.assertNotEqual(lane.score(FIRST + 61, 7), changed.score(FIRST + 61, 7))
        with self.assertRaises(pairs.CoinLongShortError):
            lane.score(FIRST + 60, 14)

    def test_a_day_without_buyers_or_sellers_gives_no_score(self) -> None:
        candles = list(self.series.candles)
        for bar in range(50 * 6, 51 * 6):
            c = candles[bar]
            candles[bar] = sources.TakerCandle(
                c.time_ms, c.open, c.high, c.low, c.close, c.volume, c.value, 0.0)
        found = flow.weekly_flow(candles)
        self.assertEqual([d for d in range(29, 120) if found[d] is None], list(range(50, 80)))
        self.assertIsNone(flow.balance(1.0, 0.0))

    def test_the_most_bought_coins_are_bought_and_the_most_sold_are_shorted(self) -> None:
        rng = random.Random(6)
        coins = []
        for n in range(20):
            # Every coin has its own usual balance. Only the change of the last days counts.
            usual = rng.gauss(-0.05, 0.01)
            balances = [usual + (0.06 if day % 2 else -0.06) for day in range(60)]
            change = 0.04 * ((n >= 15) - (n < 5))
            balances[53:] = [value + change for value in balances[53:]]
            coins.append(_coin(f"C{n:02d}", [rng.gauss(0, 0.001) for _ in range(60)], balances))
        market = pairs.Market([_lane(c) for c in coins], RULES, range(FIRST + 60, FIRST + 61))
        # The coins end after 60 days, so the ranking of the next open is read directly.
        market.open[FIRST + 60] = list(range(20))
        ranked = [market.lanes[i].symbol for i in market.ranked(FIRST + 60, 7)]
        self.assertEqual(set(ranked[:5]), {f"C{n}" for n in range(15, 20)})
        self.assertEqual(set(ranked[-5:]), {f"C{n:02d}" for n in range(5)})


class SourceTests(unittest.TestCase):
    CHECK = {
        "source_interval": "4h", "funding_timestamp_tolerance_ms": 50,
        "maximum_missing_month_share": 0.0,
        "coins": [{"symbol": "AUSDT", "first_month": "2020-01", "last_month": "2020-01"}],
    }
    YEAR = {"start_utc": "2020-01-01T00:00:00Z", "end_exclusive_utc": "2020-02-01T00:00:00Z"}

    def _read(self, bought: str = "60"):
        """One month of a coin, as the archives publish it."""

        bars = [
            f"{START + i * STEP},100,102,99,101,2,{START + (i + 1) * STEP - 1},200,9,0.6,{bought},0"
            for i in range(31 * 6)
        ]
        rates = [f"{START + i * 2 * STEP},8,0.0001" for i in range(31 * 3)]

        def read(url: str) -> bytes:
            name = url.rsplit("/", 1)[1].removesuffix(".CHECKSUM")
            header = "calc_time,funding_interval_hours,last_funding_rate"
            rows = [header, *rates] if "fundingRate" in name else bars
            payload = make_zip(name.replace(".zip", ".csv"), rows)
            return checksum_for(name, payload).encode() if url.endswith("CHECKSUM") else payload

        return read

    def test_the_taker_values_come_from_the_same_files_and_change_nothing_else(self) -> None:
        plain, _ = sources.load_delisted(self._read(), self.CHECK, self.YEAR)
        check = {**self.CHECK, "taker_values": True}
        (item,), receipt = sources.load_delisted(self._read(), check, self.YEAR)
        self.assertEqual(receipt["missing_months"], [])
        self.assertEqual((item.candles[0].value, item.candles[0].taker_buy_value), (200.0, 60.0))
        for name in ("time_ms", "open", "high", "low", "close", "volume"):
            self.assertEqual(
                [getattr(c, name) for c in item.candles],
                [getattr(c, name) for c in plain[0].candles],
            )
        self.assertFalse(hasattr(plain[0].candles[0], "value"))

    def test_impossible_or_missing_taker_values_are_refused(self) -> None:
        key = BinanceVisionArchiveKey("klines", "monthly", "AUSDT", "4h", "2020-01")
        for bought in ("201", "-1", "none"):
            archive = self._read(bought)(key.url)
            candles = sources.ingest_kline_archive(
                key, archive_bytes=archive, checksum_payload=checksum_for(key.filename, archive)
            ).candles
            with self.assertRaises(BinanceVisionEvidenceError):
                sources.with_taker_values(key, archive, candles)


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.path = cls.script.PLANS[NAME][0]
        cls.plan = cls.script.load_plan(cls.path)
        cls.policy = _load(cls.plan["decision"]["edge_policy"])

    def _world(self, effect: float, coins: int = 34) -> list[shared.SymbolSeries]:
        """Buying beyond the price moves the coin by `effect` a day in the next week."""

        rng = random.Random(9)
        market = [rng.gauss(0, 0.03) for _ in range(DAYS)]
        output = []
        for coin in self.plan["data"]["coins"][:coins]:
            extra, moves, balances = [], [], []
            for day in range(DAYS):
                push = sum(extra[-7:]) / math.sqrt(7)
                move = market[day] + effect * push + rng.gauss(0, 0.02)
                extra.append(rng.gauss(0, 1))
                moves.append(move)
                balances.append(0.6 * move + 0.05 * extra[-1])
            output.append(_coin(coin["symbol"], moves, balances))
        return output

    def _evaluate(self, effect: float) -> dict:
        return flow.evaluate(
            series=self._world(effect), proposal=self.plan, registry_config={},
            edge_policy=self.policy, strategy_config={},
        )

    def test_flow_that_tells_the_future_passes_and_noise_does_not(self) -> None:
        good = self._evaluate(0.002)
        result = good["result"]
        self.assertEqual(good["outcome"], "PIONEX_CLOSED_YEAR_TEST", result["checks"])
        self.assertEqual(good["schema"], "qookey-order-flow-rank-report-v0.1")
        self.assertEqual(len(result["year_return_pct"]), 5)
        self.assertAlmostEqual(result["alpha_used"], 0.05 / 12)
        self.assertLess(abs(result["market_beta"]), 0.05)
        self.assertLessEqual(result["average_exposure"]["both_sides"], 1.0)
        self.assertEqual(list(good["settings"].values()), [{"lookback_days": 7, "side_share": 0.2}])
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
        self.assertEqual(self.plan["data"], {**SHARED["data"], "taker_values": True})
        for name in ("partitions", "eligibility", "costs_bps_per_side", "gates"):
            self.assertEqual(self.plan[name], SHARED[name])
        self.assertFalse(self.plan["partitions"]["pionex_validation_year_opened"])
        earlier = _load("config/coin_long_short_plan_v0_1.json")
        self.assertEqual(self.plan["limits"], earlier["limits"])
        self.assertEqual(self.plan["rules"]["days_to_replace_the_portfolio"], 7)
        self.assertNotIn("model", self.plan["rules"])
        self.assertEqual(self.plan["monthly_budget_usd"], 0)

    def test_there_is_one_setting_and_every_earlier_test_is_counted(self) -> None:
        (setting,) = flow.settings(self.plan)
        self.assertEqual((setting.lookback_days, setting.side_share), (7, 0.2))
        before = _load("config/new_listing_short_plan_v0_1.json")["trial_budget"]
        used = before["used_before"] + before["used_by_this_plan"]
        self.assertEqual(self.plan["trial_budget"]["used_before"], used)
        self.assertEqual(self.plan["strategy"]["versions_on_these_years"], used + 1)

    def test_the_workflow_script_runs_the_plan_and_seals_the_taker_values(self) -> None:
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        coins = self._world(0.0, coins=12)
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
        self.assertEqual(report["outcome"], "REJECT")  # Too few coins for the limit.
        self.assertFalse(report["relabeled_as_pionex"])
        (source,) = report["run"]["sources"]
        self.assertEqual(len(source["taker_values_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
