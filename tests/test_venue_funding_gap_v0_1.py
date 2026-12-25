from __future__ import annotations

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
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research import venue_funding_gap_v0_1 as gaps
from tests.test_daily_breakout_earlier_years_v0_1 import _script

ROOT = Path(__file__).resolve().parents[1]
NAME = "venue-funding-gap-v0-1"
DAY, HOUR = panel.DAY_MS, gaps.HOUR_MS


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


PLAN = _load("config/venue_funding_gap_plan_v0_1.json")
START, END = (shared.utc_ms(PLAN["data"][k]) for k in ("start_utc", "end_exclusive_utc"))
RULES = PLAN["rules"]
FREE = {"fee": 0.0, "slippage": 0.0, "second_fee": 0.0, "second_slippage": 0.0}
COSTS = PLAN["costs_bps_per_side"]["base"]


def _market(symbol, closes, first=lambda day: 0.0, second=lambda day: 0.0, *, start=START,
            basis=lambda step: 1.0, volume=3e6):
    """One coin on both exchanges. `closes` holds one price for every 8 hours.

    `first` and `second` give the funding of one whole day on each exchange.
    """

    rows, bars, before = [], {}, closes[0]
    for i, close in enumerate(closes):
        moment, middle = start + i * gaps.STEP_MS, (before + close) / 2
        for k, (a, b) in enumerate(((before, middle), (middle, close))):
            rows.append(Candle(moment + k * panel.STEP_MS, a, max(a, b), min(a, b), b, 1e6))
        one, two = before * basis(i), close * basis(i)
        bars[moment] = gaps.Bar(one, max(one, two), min(one, two), two, volume / 3 / two)
        before = close
    days = len(closes) // 3
    funding = [FundingPoint(symbol, start + i * gaps.STEP_MS, first(i // 3) / 3)
               for i in range(days * 3)]
    hourly = [(start + i * HOUR, second(i // 24) / 24) for i in range(days * 24)]
    (series,) = panel.contiguous_series(symbol, rows, funding)
    return series, gaps.Venue(bars, hourly)


def _pair(symbol, closes, first=lambda day: 0.0, second=lambda day: 0.0, **options) -> gaps.Pair:
    series, venue = _market(symbol, closes, first, second, **options)
    every = frozenset(panel.month_start(START + d * DAY) for d in range(len(closes) // 3))
    return gaps.Pair(panel.Coin(series, every), venue, RULES)


def _held(pair, day, side, end, cost=FREE):
    return gaps.stay(pair, day, side, end, cost, exit_yearly_rate=None)


class PairTests(unittest.TestCase):
    def test_the_gap_is_the_yearly_difference_of_closed_days(self) -> None:
        pair = _pair("A", [100.0] * 150, lambda d: 0.001, lambda d: 0.003 if d < 40 else 9.0)
        self.assertAlmostEqual(pair.gap(40, 7), 0.002 * 365)
        self.assertGreater(pair.gap(41, 7), 100)
        self.assertIsNone(pair.gap(6, 7))

    def test_too_few_payments_leave_the_gap_unknown(self) -> None:
        series, venue = _market("A", [100.0] * 150, second=lambda d: 0.001)
        hourly = [p for p in venue.funding if not 40 * DAY <= p[0] - START < 40 * DAY + 5 * HOUR]
        months = frozenset({panel.month_start(START)})
        pair = gaps.Pair(panel.Coin(series, months), gaps.Venue(venue.bars, hourly), RULES)
        self.assertIsNotNone(pair.gap(40, 7))
        self.assertIsNone(pair.gap(41, 7))
        self.assertIsNone(pair.gap(47, 7))
        self.assertIsNotNone(pair.gap(48, 7))

    def test_a_pair_needs_volume_and_one_price(self) -> None:
        self.assertTrue(_pair("A", [100.0] * 150).tradable(30))
        self.assertFalse(_pair("A", [100.0] * 150).tradable(29))
        self.assertFalse(_pair("A", [100.0] * 150, volume=0.9e6).tradable(40))
        self.assertFalse(_pair("A", [100.0] * 150, basis=lambda i: 1.06).tradable(40))
        # What happens later on the same day is not known at its open.
        late = _pair("A", [100.0] * 150, basis=lambda i: 1.06 if i >= 120 else 1.0)
        self.assertTrue(late.tradable(40))
        self.assertFalse(late.tradable(41))


class StayTests(unittest.TestCase):
    def test_the_short_side_receives_the_gap_and_the_price_cancels(self) -> None:
        rng, price, closes = random.Random(1), 100.0, []
        for _ in range(180):
            price *= math.exp(rng.gauss(0, 0.01))
            closes.append(price)
        pair = _pair("A", closes, lambda d: 0.001, lambda d: 0.003)
        found = _held(pair, 40, 1, 50)
        self.assertAlmostEqual(found.price_gap, 0.0, places=12)
        self.assertAlmostEqual(found.funding, 0.5 * 0.002 * 10, delta=0.001)
        other = _held(pair, 40, -1, 50)
        self.assertAlmostEqual(other.funding, -found.funding, delta=0.001)

    def test_the_payment_at_the_open_belongs_to_the_holder_before(self) -> None:
        series, venue = _market("A", [100.0] * 150)
        paid = [(START + 40 * DAY, 0.01), (START + 41 * DAY, 0.02), (START + 42 * DAY, 0.04)]
        pair = gaps.Pair(panel.Coin(series, frozenset()), gaps.Venue(venue.bars, paid), RULES)
        self.assertAlmostEqual(_held(pair, 40, 1, 42).funding, 0.5 * 0.06)
        self.assertAlmostEqual(_held(pair, 41, 1, 42).funding, 0.5 * 0.04)

    def test_four_fills_pay_their_costs(self) -> None:
        found = _held(_pair("A", [100.0] * 150), 40, 1, 42, COSTS)
        self.assertAlmostEqual(found.costs, 0.0025, places=5)
        self.assertAlmostEqual(found.result, -found.costs)
        whole = math.prod(1 + v for v in found.daily) - 1
        self.assertAlmostEqual(whole, found.result)

    def test_a_gap_between_the_prices_is_earned_when_it_closes(self) -> None:
        # The second exchange is 2 percent higher until step 126.
        pair = _pair("A", [100.0] * 150, basis=lambda i: 1.02 if i < 126 else 1.0)
        found = _held(pair, 40, 1, 45)
        self.assertAlmostEqual(found.price_gap, 0.5 * 0.02 / 1.02, places=6)
        self.assertAlmostEqual(_held(pair, 40, -1, 45).price_gap, -found.price_gap)

    def test_the_position_ends_when_the_gap_is_gone(self) -> None:
        pair = _pair("A", [100.0] * 180, second=lambda d: 0.001 if d < 45 else 0.0)
        found = gaps.stay(pair, 40, 1, 60, FREE, exit_yearly_rate=0.05, lookback=3)
        # Closed days 45, 46 and 47 are the first three without a gap.
        self.assertEqual((len(found.daily), found.held[-1]), (9, 0.0))
        self.assertAlmostEqual(found.funding, 0.5 * 0.001 * 5, places=4)

    def test_a_large_move_resets_both_margins(self) -> None:
        pair = _pair("A", [100.0] * 122 + [135.0] * 28)
        found = _held(pair, 40, 1, 45, COSTS)
        self.assertEqual((found.rebalances, found.liquidated), (1, False))
        self.assertAlmostEqual(found.price_gap, 0.0)

    def test_a_doubled_price_in_one_candle_takes_the_margin_of_the_short(self) -> None:
        pair = _pair("A", [100.0] * 122 + [200.0] * 28)
        found = _held(pair, 40, 1, 45)
        self.assertTrue(found.liquidated)
        self.assertEqual(len(found.daily), 1)
        # The short loses its half. The other leg gains as much.
        self.assertAlmostEqual(found.result, 0.0)
        half_way = _pair("A", [100.0] * 122 + [195.0, 100.0] + [100.0] * 26)
        self.assertAlmostEqual(_held(half_way, 40, 1, 45).result, 0.475 - 0.5)

    def test_a_market_that_ends_costs_one_percent(self) -> None:
        series, venue = _market("A", [100.0] * 180)
        bars = {t: b for t, b in venue.bars.items() if t < START + 42 * DAY}
        gone = gaps.Pair(panel.Coin(series, frozenset()), gaps.Venue(bars, ()), RULES)
        found = _held(gone, 40, 1, 60)
        self.assertEqual(len(found.daily), 3)
        self.assertAlmostEqual(found.result, -0.005)
        short = _pair("A", [100.0] * 126)
        self.assertAlmostEqual(_held(short, 40, 1, 60).result, -0.005)


class YearTests(unittest.TestCase):
    SETTING = gaps.Setting("x", 3, 0.1, 0.05)

    def _run(self, pairs, slots=2, **options) -> gaps.Year:
        return gaps.run_year(
            pairs, self.SETTING, slots, START + 40 * DAY, START + 59 * DAY, FREE, **options)

    def test_the_widest_gap_goes_first_in_either_direction(self) -> None:
        flat = [100.0] * 180
        pairs = [
            _pair("A", flat, second=lambda d: 0.001), _pair("B", flat, first=lambda d: 0.004),
            _pair("C", flat, second=lambda d: 0.002), _pair("D", flat, second=lambda d: 0.0001),
        ]
        year = self._run(pairs)
        self.assertEqual([(s.symbol, s.side) for s in year.stays], [("B", -1), ("C", 1)])
        self.assertTrue(all(s.funding > 0 for s in year.stays))
        rest = self._run(pairs, 4, without=frozenset({"B"}))
        self.assertEqual([s.symbol for s in rest.stays], ["C", "A"])
        self.assertAlmostEqual(rest.account.exposure[0], 0.5)

    def test_a_free_slot_is_used_again_on_the_day_of_the_exit(self) -> None:
        flat = [100.0] * 180
        pairs = [_pair("A", flat, second=lambda d: 0.004 if d < 45 else 0.0),
                 _pair("B", flat, second=lambda d: 0.001)]
        year = self._run(pairs, 1)
        self.assertEqual([(s.symbol, s.first_day) for s in year.stays], [("A", 40), ("B", 48)])
        self.assertEqual(set(year.account.exposure), {1.0})

    def test_a_liquidation_frees_the_slot_on_the_next_day(self) -> None:
        pairs = [_pair("A", [100.0] * 136 + [200.0] * 44, second=lambda d: 0.004),
                 _pair("B", [100.0] * 180, second=lambda d: 0.001)]
        year = self._run(pairs, 1)
        self.assertEqual([(s.symbol, s.first_day) for s in year.stays], [("A", 40), ("A", 46)])

    def test_the_control_is_always_short_on_the_second_exchange(self) -> None:
        pair = _pair("A", [100.0] * 180, first=lambda d: 0.001)
        daily = gaps.always_short_the_second([pair], START + 40 * DAY, START + 59 * DAY, FREE)
        self.assertAlmostEqual(sum(daily), -0.5 * 0.001 * 19, places=3)


class SourceTests(unittest.TestCase):
    def _load(self, *, drop=(), volume=3e6, late=0):
        start = shared.utc_ms(PLAN["data"]["second_venue"]["funding_start_utc"])
        first, days = start, 50
        data = {**PLAN["data"], "coins": [{"symbol": "1000PEPEUSDT"}]}
        waits: list[float] = []

        def post(body):
            if body["type"] == "candleSnapshot":
                self.assertEqual(body["req"]["coin"], "kPEPE")
                self.assertEqual(body["req"]["endTime"], END - 1)
                return [{"t": first + i * gaps.STEP_MS, "o": "2", "h": "3", "l": "1", "c": "2",
                         "v": str(volume / 6)} for i in range(days * 3)]
            rows = [{"time": first + i * HOUR + late, "fundingRate": "0.00001"}
                    for i in range(days * 24) if i not in drop]
            return [r for r in rows if r["time"] >= body["startTime"]][:500]

        return *gaps.load_second_venue(
            post, data, RULES, sleep=waits.append, clock=lambda: 0.0), waits, start

    def test_candles_and_payments_are_read_page_by_page(self) -> None:
        venues, receipt, waits, start = self._load(late=700)
        venue = venues["1000PEPEUSDT"]
        self.assertEqual(len(venue.bars), 150)
        # Day 30 is the first tradable one, and the payments start ten days before.
        self.assertEqual(venue.funding[0], (start + 20 * DAY, 0.00001))
        self.assertEqual(len(venue.funding), 30 * 24)
        self.assertEqual((receipt["requests"], receipt["missing_payments"]), (3, 0))
        # 1000 of weight in a minute: 23.5 for the candles, then 46 for a full page.
        self.assertAlmostEqual(waits[1], 23.5 * 0.06)
        self.assertAlmostEqual(waits[2] - waits[1], 46 * 0.06)

    def test_a_coin_without_volume_is_left_out(self) -> None:
        venues, receipt, waits, _ = self._load(volume=0.9e6)
        self.assertEqual((venues, len(waits)), ({}, 1))
        self.assertEqual(receipt["coins"][0]["funding_rows"], 0)

    def test_missing_or_late_payments_stop_the_run(self) -> None:
        with self.assertRaisesRegex(gaps.VenueFundingGapError, "payments are missing"):
            self._load(drop=range(600, 640))
        venues, _, _, _ = self._load(late=5 * 60_000)
        self.assertEqual(venues["1000PEPEUSDT"].funding, [])
        self.assertEqual(self._load(drop=(600, 601))[1]["missing_payments"], 2)


def world(seed: int, edge: float, coins: int = 40, noise: float = 0.001):
    """Coins whose funding gap wanders slowly. `edge` is its usual size in a year.

    The two prices differ by noise only, so without a gap there is nothing to earn.
    """

    rng, series, venues = random.Random(seed), [], {}
    days = (END - START) // DAY
    for coin in PLAN["data"]["coins"][:coins]:
        price, closes, basis, level, gap = 100.0, [], [], 0.0, []
        for _ in range(days):
            level = 0.9 * level + rng.gauss(0, 0.44)
            gap.append((edge * level + rng.gauss(0, 0.1)) / 365)
        for _ in range(days * 3):
            price *= math.exp(rng.gauss(0, 0.025))
            closes.append(price)
            basis.append(1 + rng.gauss(0, noise))
        item, venue = _market(
            coin["symbol"], closes, lambda d: 0.0003, lambda d, g=gap: 0.0003 + g[d],
            basis=basis.__getitem__,
        )
        series.append(item)
        venues[coin["symbol"]] = venue
    return series, venues


def judge(seed: int, edge: float, **options) -> dict:
    series, venues = world(seed, edge, **options)
    return gaps.evaluate(
        series=series, second_venue=venues, proposal=PLAN, registry_config={},
        edge_policy=_load(PLAN["decision"]["edge_policy"]), strategy_config={},
    )


class EvaluationTests(unittest.TestCase):
    def test_a_lasting_gap_passes_and_a_short_one_does_not(self) -> None:
        good = judge(1, 0.6)
        result = good["result"]
        self.assertEqual(good["outcome"], "PIONEX_CLOSED_YEAR_TEST", result["checks"])
        self.assertEqual((len(result["checks"]), len(good["settings"])), (10, 8))
        self.assertAlmostEqual(result["alpha_used"], 0.05 / 7)
        self.assertFalse(any(good["authority"].values()))
        parts = result["result_parts"]
        self.assertGreater(parts["funding_usd"], parts["costs_usd"])
        self.assertAlmostEqual(
            sum(row["net_result_usd"] for row in result["by_coin"].values()),
            parts["funding_usd"] + parts["price_gap_usd"] - parts["costs_usd"], places=6)
        bad = judge(1, 0.0)
        self.assertEqual(bad["outcome"], "REJECT")
        self.assertLess(bad["result"]["total_return_pct"], 0)

    def test_later_prices_are_refused(self) -> None:
        series, venues = world(1, 0.0, coins=1)
        (symbol,) = venues
        venue = gaps.Venue(venues[symbol].bars, [*venues[symbol].funding, (END, 0.0)])
        with self.assertRaisesRegex(gaps.VenueFundingGapError, "later years"):
            gaps.evaluate(series=series, second_venue={symbol: venue}, proposal=PLAN,
                          registry_config={}, edge_policy={}, strategy_config={})

    def test_the_plan_keeps_the_rules_of_hedged_funding(self) -> None:
        old = _load("config/hedged_funding_plan_v0_1.json")
        slots = _load("config/funding_portfolio_earlier_years_plan_v0_1.json")
        self.assertEqual(PLAN["strategy"]["parameters"], slots["strategy"]["parameters"])
        self.assertEqual(PLAN["strategy"]["slots"], slots["strategy"]["slots"])
        self.assertEqual(PLAN["eligibility"], old["eligibility"])
        for name, value in PLAN["gates"].items():
            if name != "note":
                self.assertEqual(value, old["gates"][name])
        for name in ("rebalance_move", "margin_share_lost_at_liquidation",
                     "maximum_price_gap_at_entry"):
            self.assertEqual(RULES[name], old["rules"][name])
        for level, costs in PLAN["costs_bps_per_side"].items():
            if level in ("base", "stress"):
                self.assertEqual(list(costs.values()), list(
                    old["costs_bps_per_side"][level].values()))

    def test_the_plan_grants_one_run_and_counts_the_earlier_ones(self) -> None:
        receipt = _load(PLAN["authority_receipt"])
        self.assertEqual(receipt["plan"], "config/venue_funding_gap_plan_v0_1.json")
        self.assertEqual(receipt["maximum_results"], 1)
        self.assertIn(f"- {NAME}\n", (ROOT / receipt["workflow"]).read_text(encoding="utf-8"))
        granted = {name for name, value in PLAN["authority"].items() if value}
        self.assertEqual(
            granted, {"execution_authorized", "provider_access_authorized", "workflow_created"})
        budget = PLAN["trial_budget"]
        self.assertEqual(PLAN["strategy"]["versions_on_these_years"], budget["used_before"] + 1)
        self.assertEqual(PLAN["partitions"]["year_boundaries_utc"][-1], "2025-08-01T00:00:00Z")
        known = {c["symbol"] for c in _load(
            "config/learned_rank_later_years_plan_v0_1.json")["data"]["coins"]}
        coins = [c["symbol"] for c in PLAN["data"]["coins"]]
        self.assertEqual(len(coins), PLAN["data"]["coin_count"])
        self.assertLessEqual(set(coins), known)
        self.assertLessEqual(set(PLAN["data"]["second_venue"]["names"]), set(coins))

    def test_the_workflow_script_runs_the_plan(self) -> None:
        script = _script()
        self.assertEqual(script.load_plan(script.PLANS[NAME][0]), PLAN)
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": script.REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "0" * 40, "GITHUB_RUN_ID": "1",
        }
        series, venues = world(1, 0.0, coins=3)
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(script.pionex_all_coin_sources_v0_1, "load_delisted",
                              return_value=(series, {})),
            mock.patch.object(script.venue_funding_gap_v0_1, "load_second_venue",
                              return_value=(venues, {"requests": 5})),
            mock.patch.dict("os.environ", hosted),
            mock.patch("sys.argv", ["x", "--plan", NAME, "--output", f"{folder}/report.json"]),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            self.assertEqual(script.main(), 0)
            report = json.loads(Path(folder, "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["outcome"], "REJECT")  # Too few coins for the limit.
        self.assertEqual(report["run"]["provider_requests"], 5)
        self.assertEqual(len(report["run"]["sources"]), 2)


if __name__ == "__main__":
    unittest.main()
