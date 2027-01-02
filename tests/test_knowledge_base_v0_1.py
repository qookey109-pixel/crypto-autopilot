from __future__ import annotations

import importlib.util
import json
import math
import random
import subprocess
import sys
import unittest
from pathlib import Path

from crypto_autopilot.knowledge.bars import SERIES, Bars, KnowledgeError, TalibUnavailableError
from crypto_autopilot.knowledge.entries import check_entry, load_entries
from crypto_autopilot.knowledge.rules import needs_talib, plans, replay, signals, truth
from crypto_autopilot.models import Candle

ROOT = Path(__file__).resolve().parents[1]
ENTRIES = load_entries(ROOT)
HAS_TALIB = importlib.util.find_spec("talib") is not None
HOUR = 3_600_000


def random_candles(seed: int, count: int, gaps: float = 1.0) -> list[Candle]:
    """Prices without any pattern, with gaps so that every rule has a chance to fire."""

    rng, price, output = random.Random(seed), 100.0, []
    for i in range(count):
        opened = price * math.exp(gaps * rng.gauss(0, 0.008))
        path = [opened]
        for _ in range(6):
            path.append(path[-1] * math.exp(rng.gauss(0, 0.004)))
        price = path[-1]
        volume = rng.lognormvariate(3, 0.6)
        output.append(Candle(i * HOUR, opened, max(path), min(path), price, volume))
    return output


def context(candles: list[Candle], upside_down: bool = False) -> dict[str, list]:
    """Made-up funding, open interest and taker delta. In a mirrored market the other side pays."""

    rng, rate, size, funding, interest, delta = random.Random(99), 0.0, 1e6, [], [], []
    step = candles[1].time_ms - candles[0].time_ms
    for i, candle in enumerate(candles):
        rate = 0.97 * rate + rng.gauss(0, 0.0001)
        size *= math.exp(rng.gauss(0, 0.01))
        if abs(candle.close / candle.open - 1) > 0.027:
            size *= 0.6  # a violent candle closes many positions
        elif rng.random() < 0.006:
            size *= 1.6
        if i % 8 == 0:
            funding.append((candle.time_ms, -rate if upside_down else rate))
        interest.append((candle.time_ms + step - 60_000, size))
        bought = (candle.close - candle.open) * candle.volume
        delta.append((candle.time_ms, -bought if upside_down else bought))
    return {"funding": funding, "open_interest": interest, "taker_delta": delta}


def path_candles(points: list[tuple[int, float]], noise: float = 0.15) -> list[Candle]:
    """Candles along straight lines between the given (bar, price) points."""

    output, previous = [], points[0][1]
    for (start, first), (end, last) in zip(points, points[1:]):
        for i in range(start, end):
            close = first + (last - first) * (i + 1 - start) / (end - start)
            wick = noise * (2 if i + 1 == end else 1)  # a turn has the longest shadow
            high, low = max(previous, close) + wick, min(previous, close) - wick
            output.append(Candle(len(output) * HOUR, previous, high, low, close, 100.0))
            previous = close
    return output


def runnable() -> list[dict]:
    return [e for e in ENTRIES.values() if HAS_TALIB or not needs_talib(e["rule"])]


class EntryTests(unittest.TestCase):
    def test_pages_and_index_match_the_entries(self) -> None:
        done = subprocess.run(
            [sys.executable, "scripts/build_knowledge_base.py", "--check"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_no_entry_claims_a_proven_profit(self) -> None:
        for name, entry in ENTRIES.items():
            with self.subTest(entry=name):
                self.assertIn(entry["evidence"]["crypto_history"], ("NOT_TESTED", "REJECTED"))
                for text in entry["text"].values():
                    for claim in ("穩賺", "保證", "必賺", "勝率高"):
                        self.assertNotIn(claim, text)

    def test_an_untested_entry_cannot_name_a_tested_market(self) -> None:
        entry = json.loads(json.dumps(ENTRIES["candlestick.engulfing"]))
        entry["suited_market"]["tested"] = "上漲"
        with self.assertRaises(KnowledgeError):
            check_entry(entry)

    def test_a_statistic_needs_a_page_that_was_read(self) -> None:
        entry = json.loads(json.dumps(ENTRIES["candlestick.engulfing"]))
        for source in entry["sources"]:
            source["read"] = False
        with self.assertRaises(KnowledgeError):
            check_entry(entry)

    def test_knowledge_code_is_not_used_by_paper_or_analysts(self) -> None:
        users = [
            path.relative_to(ROOT).as_posix()
            for folder in ("src", "scripts")
            for path in (ROOT / folder).rglob("*.py")
            if "crypto_autopilot.knowledge" in path.read_text(encoding="utf-8")
            or "from ..knowledge" in path.read_text(encoding="utf-8")
        ]
        # The historical test reads the rules. It writes a report and no account or analyst uses it.
        self.assertEqual(sorted(users), [
            "scripts/build_knowledge_base.py",
            "scripts/run_knowledge_strategy_test_v0_1.py",
            "src/crypto_autopilot/research/knowledge_strategy_test_v0_1.py",
        ])


class CausalityTests(unittest.TestCase):
    def test_no_series_reads_a_future_candle(self) -> None:
        candles = random_candles(5, 330)
        extra = {
            "sma": {"period": 9}, "ema": {"period": 9}, "wma": {"period": 9},
            "stddev": {"period": 9}, "zscore": {"period": 9}, "highest": {"period": 9},
            "lowest": {"period": 9}, "midpoint": {"period": 9}, "cloud": {"edge": "top"},
            "swing": {"side": "low"}, "swing_age": {"side": "high"},
            "funding_rank": {"days": 1, "window_days": 2},
            "open_interest_shock": {"days": 0.25, "window_days": 2},
        }
        other = context(candles)
        whole = Bars(candles, **other)
        for name in SERIES:
            full = whole.series(name, **extra.get(name, {}))
            self.assertEqual(len(full), len(candles), name)
            for cut in (1, 60, 251, 329):
                with self.subTest(series=name, cut=cut):
                    part = Bars(candles[:cut], **other, step_ms=HOUR).series(name, **extra.get(name, {}))
                    self.assertEqual(part, full[:cut])

    def test_no_entry_changes_a_signal_when_later_candles_arrive(self) -> None:
        candles = random_candles(11, 900)
        other = context(candles)
        whole = Bars(candles, **other)
        cuts = [300, 455, 610, 777]
        parts = {cut: Bars(candles[:cut], **other) for cut in cuts}
        for entry in runnable():
            all_signals, all_plans = signals(entry, whole), plans(entry, whole)
            for cut in cuts:
                with self.subTest(entry=entry["id"], cut=cut):
                    self.assertEqual(
                        signals(entry, parts[cut]), tuple(s for s in all_signals if s.index < cut)
                    )
                    self.assertEqual(
                        plans(entry, parts[cut]),
                        tuple(p for p in all_plans if p.signal_index < cut),
                    )

    def test_every_plan_has_its_stop_and_target_on_the_right_side(self) -> None:
        candles = random_candles(12, 2500)
        bars = Bars(candles, **context(candles))
        for entry in runnable():
            with self.subTest(entry=entry["id"]):
                for plan in plans(entry, bars):
                    sign = 1 if plan.direction == "LONG" else -1
                    self.assertGreater(sign * (plan.reference_close - plan.stop), 0)
                    if plan.target is not None:
                        self.assertGreater(sign * (plan.target - plan.reference_close), 0)
                for trade in replay(entry, bars):
                    self.assertGreater(trade.entry_index, trade.plan.signal_index)
                    self.assertGreaterEqual(trade.exit_index, trade.entry_index)
                    self.assertTrue(math.isfinite(trade.result_r))


class RuleTests(unittest.TestCase):
    def test_a_rule_may_not_look_ahead_or_name_an_unknown_series(self) -> None:
        bars = Bars(random_candles(1, 30))
        for condition in (
            {">": [{"series": "close", "shift": -1}, 0]},
            {">": [{"series": "tomorrow"}, 0]},
            {">": [{"series": "sma", "params": {"length": 5}}, 0]},
            {"sometimes": []},
            {"all": []},
        ):
            with self.subTest(condition=condition), self.assertRaises(KnowledgeError):
                truth(bars, condition)

    def test_a_cross_counts_once(self) -> None:
        candles = path_candles([(0, 100), (10, 90), (20, 110)])
        hits = truth(Bars(candles), {"crosses_above": ["close", 100]})
        self.assertEqual(sum(hits), 1)

    def test_replay_stops_first_when_one_bar_touches_both_levels(self) -> None:
        entry = {
            "id": "strategy.example",
            "rule": {
                "detect": [],
                "setups": [
                    {
                        "direction": "LONG",
                        "when": {"crosses_above": ["close", 100]},
                        "stop": {"type": "SERIES", "value": 95},
                        "target": {"type": "SERIES", "value": 106},
                    }
                ],
            },
        }
        rows = [(99, 100, 98, 99), (99, 102, 98, 101), (101, 107, 94, 100)]
        candles = [Candle(i * HOUR, *row, 1.0) for i, row in enumerate(rows)]
        (trade,) = replay(entry, candles, cost_fraction_per_side=0)
        self.assertEqual((trade.reason, trade.exit_price), ("stop", 95))
        self.assertAlmostEqual(trade.result_r, -1)

    def test_a_long_plan_fits_the_backtest_engine_of_the_project(self) -> None:
        entry = ENTRIES["candlestick.star_no_gap"]
        found = [p for p in plans(entry, random_candles(2, 1500)) if p.direction == "LONG"]
        plan = found[0].long_trade_plan("BTC_USDT")
        self.assertEqual(plan.signal_time_ms, found[0].signal_time_ms)
        self.assertLess(plan.stop_price, plan.target_price)


@unittest.skipUnless(HAS_TALIB, "requirements/knowledge-base.txt is not installed")
class CandlestickTests(unittest.TestCase):
    def test_all_61_talib_candlesticks_have_an_entry(self) -> None:
        import talib

        wanted = set(talib.get_function_groups()["Pattern Recognition"])
        found = {e["talib"] for e in ENTRIES.values() if e["kind"] == "CANDLESTICK"} - {None}
        self.assertEqual(len(wanted), 61)
        self.assertEqual(found, wanted)

    def test_every_direction_of_every_candlestick_fires_on_its_example(self) -> None:
        path = ROOT / "tests" / "fixtures" / "knowledge_candlesticks_v0_1.json"
        seen = set()
        for case in json.loads(path.read_text(encoding="utf-8")):
            entry, last = ENTRIES[case["id"]], len(case["ohlc"]) - 1
            candles = [Candle(i * HOUR, *row, 100.0) for i, row in enumerate(case["ohlc"])]
            with self.subTest(entry=case["id"], direction=case["direction"]):
                hits = {(s.index, s.direction) for s in signals(entry, candles)}
                self.assertIn((last, case["direction"]), hits)
                if case["plan"]:
                    self.assertIn(last, {p.signal_index for p in plans(entry, candles)})
            seen.add((case["id"], case["direction"]))
        wanted = {
            (e["id"], d["direction"])
            for e in ENTRIES.values()
            if e["kind"] == "CANDLESTICK" and e["talib"]
            for d in e["rule"]["detect"]
        }
        self.assertEqual(seen, wanted)


@unittest.skipIf(HAS_TALIB, "TA-Lib is installed")
class WithoutTalibTests(unittest.TestCase):
    def test_a_talib_entry_fails_closed(self) -> None:
        with self.assertRaises(TalibUnavailableError):
            signals(ENTRIES["candlestick.engulfing"], random_candles(1, 40))


class GapFreeCandlestickTests(unittest.TestCase):
    """The project's own versions must work where every open equals the previous close."""

    def test_star(self) -> None:
        fall = [(100 - i, 100 - i - 1) for i in range(20)]
        closes = [*fall, (80, 77), (77, 77.1), (77.1, 79.5)]
        candles = [
            Candle(i * HOUR, o, max(o, c) + 0.2, min(o, c) - 0.2, c, 1.0)
            for i, (o, c) in enumerate(closes)
        ]
        found = plans(ENTRIES["candlestick.star_no_gap"], candles)
        self.assertEqual([(p.signal_index, p.direction) for p in found], [(22, "LONG")])

    def test_each_one_fires_in_both_directions_without_gaps(self) -> None:
        bars = Bars(random_candles(21, 20_000, gaps=0))
        for name in ENTRIES:
            if name.endswith("_no_gap"):
                with self.subTest(entry=name):
                    self.assertEqual(
                        {p.direction for p in plans(ENTRIES[name], bars)}, {"LONG", "SHORT"}
                    )



if __name__ == "__main__":
    unittest.main()
