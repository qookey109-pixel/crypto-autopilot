from __future__ import annotations

import copy
import hashlib
import io
import json
import math
import random
import tempfile
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest import mock

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.binance.vision import BinanceVisionEvidenceError
from crypto_autopilot.models import Candle
from crypto_autopilot.research import funding_portfolio_v0_1 as slots
from crypto_autopilot.research import hedged_funding_v0_1 as hedged
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "funding-portfolio-earlier-years-v0-1"
STEP, DAY = panel.STEP_MS, panel.DAY_MS
START, END = (shared.utc_ms(f"{day}T00:00:00Z") for day in ("2020-01-01", "2023-08-01"))
DAYS = (END - START) // DAY


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _pair(symbol: str, days: int, rate, *, seed: int = 1, swing: float = 0.004):
    """A coin whose perpetual always trades at the spot price. `rate(day)` is one payment."""

    rng, price, rows = random.Random(seed), 100.0, []
    for i in range(days * 6):
        before = price
        price *= math.exp(rng.gauss(0, swing))
        high, low = max(before, price) * 1.001, min(before, price) * 0.999
        rows.append(Candle(START + i * STEP, before, high, low, price, 1e5))
    funding = [FundingPoint(symbol, START + i * 2 * STEP, rate(i // 3)) for i in range(days * 3)]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series, {c.time_ms: c for c in rows}


def _plan() -> dict:
    script = _script()
    return script.load_plan(script.PLANS[NAME][0])


class PortfolioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.plan = _plan()
        cls.candidate = next(
            c for c in hedged.settings(cls.plan)
            if dict(c.parameters) == {
                "lookback_days": 3, "entry_yearly_rate": 0.1, "exit_yearly_rate": 0.05
            }
        )

    def _portfolio(self, rates, count: int, days: int = 160) -> slots.Portfolio:
        plan = copy.deepcopy(self.plan)
        plan["strategy"]["slots"] = count
        pairs = [_pair(f"C{n}", days, rate, seed=n) for n, rate in enumerate(rates)]
        every = frozenset(panel.month_start(START + d * DAY) for d in range(days))
        return slots.Portfolio(
            [panel.Coin(series, every) for series, _ in pairs],
            {series.symbol: rows for series, rows in pairs},
            plan,
        )

    def _year(self, rates, count: int, **options) -> slots.Year:
        return self._portfolio(rates, count).year(
            self.candidate, START + 60 * DAY, START + 150 * DAY, **options
        )

    def _stays(self, year: slots.Year) -> list[tuple[str, int]]:
        return [(s.symbol, (s.first_day - START) // DAY) for s in year.stays]

    def test_free_slots_take_the_coins_with_the_highest_funding(self) -> None:
        rates = [lambda d, n=n: 0.0002 + n * 0.0001 for n in range(5)]
        year = self._year(rates, 2)
        self.assertEqual(self._stays(year), [("C4", 60), ("C3", 60)])
        self.assertEqual(self._stays(self._year(rates, 2, without=frozenset({"C4"}))),
                         [("C3", 60), ("C2", 60)])

    def test_a_slot_is_used_again_on_the_day_a_coin_leaves(self) -> None:
        # C1 pays most until day 99. The three-day rate is below the exit from day 103.
        rates = [lambda d: 0.0002, lambda d: 0.0005 if d < 100 else 0.0]
        year = self._year(rates, 1)
        self.assertEqual(self._stays(year), [("C1", 60), ("C0", 103)])
        self.assertEqual(len(year.stays[0].result.daily_returns), 44)
        self.assertEqual(set(year.exposure), {0.5})
        # The day of the change holds the closing costs of one coin and the opening costs of both.
        first, second = (s.result.daily_returns for s in year.stays)
        self.assertAlmostEqual(year.daily()[43], (1 + first[43]) * (1 + second[0]) - 1)

    def test_a_low_rate_leaves_the_money_in_cash(self) -> None:
        year = self._year([lambda d: 0.00005], 3)
        self.assertEqual((year.stays, set(year.daily())), ([], {0.0}))

    def test_one_slot_is_a_part_of_the_account(self) -> None:
        year = self._year([lambda d: 0.0005], 10)
        (stay,) = year.stays
        alone = 1.0
        for value in stay.result.daily_returns:
            alone *= 1 + value
        self.assertAlmostEqual(panel._compound_pct(year.daily()), (alone - 1) * 10)
        self.assertAlmostEqual(year.exposure[0], 0.05)

    def test_a_coin_that_leaves_the_spot_market_is_closed(self) -> None:
        portfolio = self._portfolio([lambda d: 0.0005], 1)
        prices = portfolio.spot["C0"]
        for moment in [t for t in prices if t >= START + 100 * DAY]:
            del prices[moment]
        year = portfolio.year(self.candidate, START + 60 * DAY, START + 150 * DAY)
        self.assertEqual(self._stays(year), [("C0", 60)])
        self.assertEqual(sum(value > 0 for value in year.exposure), 41)

    def test_later_data_changes_no_earlier_day(self) -> None:
        daily = []
        for late in (0.0005, -0.0005):
            rates = [
                lambda d, n=n, r=late: r if d >= 120 else 0.0003 * ((d // 20 + n) % 3)
                for n in range(6)
            ]
            daily.append(self._year(rates, 2).daily())
        self.assertEqual(daily[0][:60], daily[1][:60])
        self.assertNotEqual(daily[0], daily[1])


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.plan = _plan()
        cls.policies = {
            "registry_config": {},
            "edge_policy": _load(cls.plan["decision"]["edge_policy"]),
            "strategy_config": _load(cls.plan["rules"]["risk_config"]),
        }
        cls.small = copy.deepcopy(cls.plan)
        cls.small["strategy"]["slots"] = 2
        cls.small["gates"].update(
            minimum_judged_coins=6, best_coins_removed=1, minimum_trades_per_year=5
        )
        cls.symbols = [c["symbol"] for c in cls.plan["data"]["coins"]][:8]

    def _evaluate(self, rate, symbols=None, days: int = DAYS):
        pairs = [
            _pair(s, days, lambda d, n=n: rate(d, n), seed=n)
            for n, s in enumerate(symbols or self.symbols)
        ]
        return slots.evaluate(
            series=[series for series, _ in pairs],
            spot={series.symbol: rows for series, rows in pairs},
            proposal=self.small, **self.policies,
        )

    def test_high_funding_that_moves_between_coins_passes(self) -> None:
        report = self._evaluate(lambda d, n: 0.0008 if (d // 60 + n) % 4 == 0 else 0.0)
        result = report["result"]
        self.assertEqual(report["outcome"], "PIONEX_CLOSED_YEAR_TEST", result["checks"])
        self.assertGreater(result["total_return_pct"], result["always_hedged_total_return_pct"])
        self.assertAlmostEqual(result["alpha_used"], 0.05 / 6)
        self.assertEqual(len(report["setting_year_return_pct"]), 8)
        self.assertEqual(result["breadth"]["coins_judged"], 8)
        self.assertGreater(result["result_parts"]["funding_usd"], 0)
        self.assertFalse(any(report["authority"].values()))

    def test_a_late_time_stamp_gives_no_extra_payment(self) -> None:
        reports = []
        for late in (0, 7):
            pairs = [_pair(s, DAYS, lambda d: 0.0004, seed=n) for n, s in enumerate(self.symbols)]
            reports.append(slots.evaluate(
                series=[
                    replace(series, funding=tuple(
                        replace(p, time_ms=p.time_ms + late) for p in series.funding))
                    for series, _ in pairs
                ],
                spot={series.symbol: rows for series, rows in pairs},
                proposal=self.small, **self.policies,
            ))
        self.assertEqual(reports[0], reports[1])

    def test_equal_funding_is_not_better_than_always_hedged(self) -> None:
        report = self._evaluate(lambda d, n: 0.0003)
        self.assertFalse(report["result"]["checks"]["better_than_always_hedged"])
        self.assertEqual(report["outcome"], "REJECT")

    def test_less_than_dollar_interest_is_rejected(self) -> None:
        # Less than two weeks of high funding in each half year, and nothing else.
        report = self._evaluate(lambda d, n: 0.0006 if d % 180 < 12 + n % 2 else 0.0)
        result = report["result"]
        self.assertGreater(result["total_return_pct"], 0)
        self.assertLess(result["total_return_pct"], result["dollar_interest_total_return_pct"])
        self.assertFalse(result["checks"]["better_than_dollar_interest"])
        self.assertEqual(report["outcome"], "REJECT")

    def test_dollar_interest_follows_the_calendar_year(self) -> None:
        rates = self.plan["dollar_interest"]["yearly"]
        daily = slots.dollar_interest(rates, shared.utc_ms("2020-08-01T00:00:00Z"), END)
        self.assertEqual(len(daily), 1095)
        self.assertAlmostEqual(daily[0] * 365, 0.0035)
        self.assertAlmostEqual(daily[-1] * 365, 0.0507)
        self.assertAlmostEqual(panel._compound_pct(daily), 5.3, delta=0.2)

    def test_later_years_and_unknown_coins_are_refused(self) -> None:
        for symbols, days in ((self.symbols[:1], DAYS + 1), (["NOT_IN_THE_PLAN"], 200)):
            with self.assertRaises(slots.FundingPortfolioError):
                self._evaluate(lambda d, n: 0.0, symbols, days)


class _Archives:
    """Monthly spot files with one price per month."""

    def __init__(self, missing=(), broken=()):
        self.missing, self.broken, self.urls = missing, broken, []

    def __call__(self, url: str) -> bytes | None:
        self.urls.append(url)
        name = url.removesuffix(".CHECKSUM").rsplit("/", 1)[1].removesuffix(".zip")
        pair, period = name.split("-4h-")
        if (pair, period) in self.missing:
            return None
        first = shared.utc_ms(f"{period}-01T00:00:00Z")
        rows = [f"{first + i * STEP},2,3,1,2,1000,{first + (i + 1) * STEP - 1},0,1,0,0,0"
                for i in range(12)]
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(zipfile.ZipInfo(f"{name}.csv"), "\n".join(rows))
        payload = buffer.getvalue()
        if not url.endswith(".CHECKSUM"):
            return payload
        digest = "0" * 64 if (pair, period) in self.broken else hashlib.sha256(payload).hexdigest()
        return f"{digest}  {name}.zip\n".encode()


class SpotSourceTests(unittest.TestCase):
    DATA = {
        "start_utc": "2020-01-01T00:00:00Z", "end_exclusive_utc": "2023-08-01T00:00:00Z",
        "source_interval": "4h", "spot_provider": "binance_spot",
        "maximum_missing_month_share": 0.5,
        "spot_pairs": {"1000SHIBUSDT": ["SHIBUSDT", 1000]},
        "coins": [
            {"symbol": "1000SHIBUSDT", "first_month": "2021-11", "last_month": "2022-02"},
            {"symbol": "BTCUSDT", "first_month": "2019-12", "last_month": "2020-02"},
        ],
    }

    def test_each_month_is_read_and_units_are_converted(self) -> None:
        archives = _Archives(missing={("SHIBUSDT", "2021-12")})
        spot, receipt = slots.load_binance_spot(archives, self.DATA)
        self.assertEqual((receipt["coin_months"], receipt["missing_months"]),
                         (6, ["1000SHIBUSDT 2021-12"]))
        self.assertEqual([len(rows) for rows in spot.values()], [36, 24])
        candle = spot["1000SHIBUSDT"][shared.utc_ms("2021-11-01T00:00:00Z")]
        self.assertEqual((candle.close, candle.volume), (2000.0, 1.0))
        self.assertTrue(all("/data/spot/monthly/klines/" in url for url in archives.urls))

    def test_a_changed_file_and_too_many_missing_months_stop_the_run(self) -> None:
        with self.assertRaises(BinanceVisionEvidenceError):
            slots.load_binance_spot(_Archives(broken={("BTCUSDT", "2020-01")}), self.DATA)
        strict = {**self.DATA, "maximum_missing_month_share": 0.05}
        with self.assertRaisesRegex(slots.FundingPortfolioError, "1 of 6 spot months"):
            slots.load_binance_spot(_Archives(missing={("BTCUSDT", "2020-01")}), strict)


class PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = _script()
        cls.path = cls.script.PLANS[NAME][0]
        cls.plan = cls.script.load_plan(cls.path)

    def test_the_plan_grants_one_run(self) -> None:
        receipt = _load(self.plan["authority_receipt"])
        self.assertEqual((receipt["plan"], receipt["maximum_results"]), (self.path, 1))
        self.assertIn(f"- {NAME}\n", (ROOT / receipt["workflow"]).read_text(encoding="utf-8"))
        granted = {name for name, value in self.plan["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"}
        )
        self.assertEqual(self.plan["monthly_budget_usd"], 0)

    def test_only_the_account_differs_from_the_rejected_plan(self) -> None:
        earlier, years = _load("config/hedged_funding_plan_v0_1.json"), _load(self.plan["shared_plan"])
        for name in ("rules", "costs_bps_per_side", "gates"):
            self.assertEqual(self.plan[name], earlier[name])
        self.assertEqual(self.plan["strategy"]["parameters"], earlier["strategy"]["parameters"])
        self.assertEqual(self.plan["partitions"], years["partitions"])
        self.assertEqual(self.plan["eligibility"], years["eligibility"])
        self.assertEqual(self.plan["data"]["coins"], years["data"]["coins"])
        self.assertLessEqual(shared.utc_ms(self.plan["data"]["end_exclusive_utc"]),
                             shared.utc_ms(earlier["partitions"]["year_boundaries_utc"][0]))

    def test_every_earlier_version_on_these_years_is_counted(self) -> None:
        versions = 1  # The long and short ranking.
        for name in ("daily_breakout", "trendline_break", "volume_thrust"):
            versions += len(_load(f"config/{name}_earlier_years_plan_v0_1.json")
                            ["strategy"]["versions"])
        self.assertEqual(self.plan["trial_budget"]["used_before"], versions)
        self.assertEqual(self.plan["strategy"]["versions_on_these_years"], versions + 1)

    def test_every_contract_on_1000_coins_names_its_spot_pair(self) -> None:
        pairs = self.plan["data"]["spot_pairs"]
        thousands = {c["symbol"] for c in self.plan["data"]["coins"]
                     if c["symbol"].startswith("1000")}
        self.assertEqual({s for s, (_, units) in pairs.items() if units == 1000}, thousands)
        self.assertTrue(all(pairs[s][0] == s.removeprefix("1000") for s in thousands))

    def test_the_workflow_script_reads_both_markets(self) -> None:
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": self.script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        symbols = [c["symbol"] for c in self.plan["data"]["coins"]][:2]
        pairs = [_pair(s, DAYS, lambda d: 0.0004, seed=n) for n, s in enumerate(symbols)]
        spot = {series.symbol: rows for series, rows in pairs}
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(self.script.pionex_all_coin_sources_v0_1, "load_delisted",
                              return_value=([series for series, _ in pairs], {})),
            mock.patch.object(self.script.funding_portfolio_v0_1, "load_binance_spot",
                              return_value=(spot, {"provider": "binance_spot"})),
            mock.patch.dict("os.environ", hosted),
            mock.patch("sys.argv", ["x", "--plan", NAME, "--output", f"{folder}/report.json"]),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            self.assertEqual(self.script.main(), 0)
            report = json.loads(Path(folder, "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["schema"], "qookey-funding-portfolio-report-v0.1")
        self.assertEqual(report["run"]["sources"][1], {"provider": "binance_spot"})
        self.assertEqual(report["outcome"], "REJECT")  # Too few coins for the gate.


if __name__ == "__main__":
    unittest.main()
