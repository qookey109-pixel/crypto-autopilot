"""Only synthetic volumes. No provider, account or production dataset."""
import math
import unittest
from dataclasses import replace
from statistics import mean

from test_cloud_candidate_windows_v0_1 import SOL, supplied
from test_cloud_paper_market_v0_1 import NOW, Client, bars
from test_simulation_readiness_v0_3 import encode, sample

from crypto_autopilot.historical import INTERVAL_MS
from crypto_autopilot.paper.cloud_candidate_windows_v0_1 import prepare_candidate_windows
from crypto_autopilot.paper.cloud_market_v0_1 import analyze_capture, capture_market
from crypto_autopilot.paper.simulation_readiness_v0_3 import START_MS, run_readiness
from crypto_autopilot.paper.volume_window_v0_1 import build_volume_checked_series
from crypto_autopilot.technical import build_technical_series


class VolumeWindowTests(unittest.TestCase):
    def test_only_last_twenty_volumes_count_at_each_close(self) -> None:
        volumes = [2.0**60] + [1.0] * 20 + [2.0] * 19 + [1.0] + [0.0] * 20 + [2.0**-60]
        rows = [replace(c, volume=v) for c, v in zip(bars()[:len(volumes)], volumes, strict=True)]
        result = build_volume_checked_series(rows, "60M")
        original = build_technical_series(rows, "60M")
        self.assertEqual(result[:19], original[:19])
        self.assertEqual(len(result), len(rows))
        for i in range(19, len(rows)):
            # Independent calculation on a fresh slice at each cutoff.
            expected = mean(volumes[i - 19:i + 1])
            snapshot = result[i]
            self.assertEqual(snapshot.volume_sma20, expected, i)
            if expected:
                self.assertAlmostEqual(snapshot.volume_ratio, volumes[i] / expected)
            else:
                self.assertIsNone(snapshot.volume_ratio)
            self.assertEqual(replace(snapshot, volume_sma20=original[i].volume_sma20,
                                     volume_ratio=original[i].volume_ratio), original[i])
        self.assertEqual(result[:41], build_volume_checked_series(rows[:41], "60M"))
        self.assertEqual(result[-1].volume_ratio, 20.0)

    def test_finite_average_even_when_the_intermediate_sum_overflows_float(self) -> None:
        rows = [replace(c, volume=1e308) for c in bars()[:20]]
        snapshot = build_volume_checked_series(rows, "60M")[-1]
        self.assertEqual(snapshot.volume_sma20, 1e308)
        self.assertEqual(snapshot.volume_ratio, 1.0)

    def test_unrepresentable_mean_does_not_fabricate_a_zero_or_a_ratio(self) -> None:
        rows = [replace(c, volume=0.0) for c in bars()[:22]]
        rows[20] = replace(rows[20], volume=math.ulp(0.0))
        rows[21] = replace(rows[21], volume=1.0)
        zero, tiny, active = build_volume_checked_series(rows, "60M")[-3:]
        self.assertEqual((zero.volume_sma20, zero.volume_ratio), (0.0, None))
        self.assertEqual(tiny.volume, math.ulp(0.0))
        self.assertEqual((tiny.volume_sma20, tiny.volume_ratio), (None, None))
        self.assertEqual((active.volume_sma20, active.volume_ratio), (0.05, 20.0))

    def test_paper_evidence_is_independent_of_expired_volume(self) -> None:
        allowed = frozenset({"BTC"})
        capture = capture_market(
            Client(), as_of_ms=NOW, allowed_base_assets=allowed, before_request=lambda: None,
        )
        (symbol,) = capture.symbols
        rows = capture.candles[symbol]
        for first in (1.0, 2.0**60):
            volumes = [first] + [1.0] * (len(rows) - 21) + [2.0] * 19 + [1.0]
            changed = tuple(replace(c, volume=v) for c, v in zip(rows, volumes, strict=True))
            report = analyze_capture(replace(capture, candles={symbol: changed}),
                                     allowed_base_assets=allowed)
            evidence = report["market_evidence"][symbol]["technical"]
            self.assertEqual(evidence["bar_time_ms"], rows[-1].time_ms)
            self.assertAlmostEqual(evidence["volume_ratio"], 20 / 39)
            self.assertEqual(report["candidate_specs"], [])

    def test_aligned_candidate_windows_recover_to_unit_ratio(self) -> None:
        data = supplied(SOL)
        for group, count, volume in (("cached", 5, 1.6), ("setup", 20, 0.4), ("entry", 80, 0.1)):
            window = data[group][SOL]
            quiet = tuple(replace(c, volume=0.0) for c in window.bars[:-count])
            active = tuple(replace(c, volume=volume) for c in window.bars[-count:])
            data[group][SOL] = replace(window, bars=quiet + active)
        result = prepare_candidate_windows(**data)
        self.assertEqual(result.setup_60m[SOL].volume_ratio, 1.0)
        self.assertEqual(result.context.candidate_technical[SOL].volume_ratio, 1.0)
        self.assertFalse(result.context.strategy_authorized)

    def test_simulation_uses_the_unchanged_one_times_volume_gate(self) -> None:
        data = sample()
        step = INTERVAL_MS["15M"]
        signal = START_MS + 100 * INTERVAL_MS["4H"]
        index = (signal - START_MS) // step
        # Isolate one possible breakout and vary only the supplied volumes.
        entries = [c if c.time_ms == signal - step else replace(c, high=c.high + 1.0)
                   for c in data["15M"]]
        for case, first, usual, previous, current, expected in (
            ("equal", 0.0, 0.0, 0.1, 0.1, 1),
            ("below", 0.0, 0.0, 0.1, math.nextafter(0.1, 0.0), 0),
            ("expired_spike", 2.0**60, 1.0, 2.0, 1.0, 0),
        ):
            with self.subTest(case=case):
                prefix = [first] + [usual] * (index - 20)
                volumes = prefix + [previous] * 19 + [current]
                changed = [replace(c, volume=v)
                           for c, v in zip(entries[:index + 1], volumes, strict=True)]
                report = run_readiness(*encode({**data, "15M": changed + entries[index + 1:]}))
                print(f"VOLUME_GATE_SYNTHETIC_ONLY case={case} "
                      f"plans={report['generated_plan_count']} "
                      f"fills={report['executed_trade_count']}")
                self.assertEqual(report["generated_plan_count"], expected)
                self.assertEqual(report["executed_trade_count"], expected)
                self.assertFalse(report["full_simulation_ready"])
