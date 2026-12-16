from __future__ import annotations

import copy
import hashlib
import json
import unittest
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from unittest import mock

from crypto_autopilot.historical import INTERVAL_MS
from crypto_autopilot.models import Candle
from crypto_autopilot.paper.simulation_readiness_v0_3 import (
    COVERAGE,
    END_MS,
    INTERVALS,
    RECEIPT_SCHEMA,
    START_MS,
    SYMBOL,
    V0_2_CONFIG_SHA256,
    V0_2_NAMESPACE,
    SimulationReadinessError,
    generate_plans,
    load_verified_sample,
    run_readiness,
)
from crypto_autopilot.storage.parquet import candles_to_parquet, parquet_to_candles
from crypto_autopilot.technical import build_technical_series

ROOT = Path(__file__).resolve().parents[1]


def sample() -> dict[str, list[Candle]]:
    result = {}
    for interval in INTERVALS:
        step = INTERVAL_MS[interval]
        count = (END_MS - START_MS) // step
        result[interval] = [
            Candle(
                time_ms=START_MS + index * step,
                open=100.0 + index * 0.05,
                high=100.05 + index * 0.05,
                low=99.50 + index * 0.05,
                close=100.04 + index * 0.05,
                volume=100.0,
            )
            for index in range(count)
        ]
    return result


def encode(source):
    run_id = "github-123456789-1"
    payloads, details = {}, []
    for interval in INTERVALS:
        candles = source[interval]
        parquet = candles_to_parquet(candles)
        payloads[interval] = parquet.payload
        details.append(
            {
                "interval": interval,
                "rows": len(candles),
                "first_time_ms": candles[0].time_ms,
                "last_time_ms": candles[-1].time_ms,
                "bytes": len(parquet.payload),
                "sha256": hashlib.sha256(parquet.payload).hexdigest(),
                "key": f"{V0_2_NAMESPACE}/run={run_id}/{interval}.parquet",
            }
        )
    return payloads, {
        "schema": RECEIPT_SCHEMA,
        "status": "PASS",
        "run_id": run_id,
        "provider": "pionex_public_futures",
        "symbol": SYMBOL,
        "config_sha256": V0_2_CONFIG_SHA256,
        "coverage_claim": COVERAGE,
        "start_utc": "2026-08-01T00:00:00Z",
        "end_exclusive_utc": "2026-08-28T00:00:00Z",
        "intervals": details,
        "holdout_accessed": False,
        "live_trading_authorized": False,
    }


class SimulationReadinessV03Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.candles = sample()
        cls.payloads, cls.receipt = encode(cls.candles)

    def test_verified_parquet_is_required_and_hash_bound(self):
        decoded = load_verified_sample(self.payloads, self.receipt)
        self.assertEqual(tuple(decoded), INTERVALS)
        bad = dict(self.payloads)
        bad["15M"] = bad["15M"][:-1] + bytes([bad["15M"][-1] ^ 1])
        with self.assertRaisesRegex(SimulationReadinessError, "SHA-256"):
            load_verified_sample(bad, self.receipt)

    def test_missing_interval_or_bad_receipt_fails_closed(self):
        missing = dict(self.payloads)
        missing.pop("4H")
        with self.assertRaisesRegex(SimulationReadinessError, "three V0.2"):
            load_verified_sample(missing, self.receipt)
        bad_receipt = dict(self.receipt)
        bad_receipt["holdout_accessed"] = True
        with self.assertRaisesRegex(SimulationReadinessError, "holdout_accessed"):
            load_verified_sample(self.payloads, bad_receipt)

    def test_receipt_requires_json_booleans_and_integer_coverage(self):
        for flag in ("holdout_accessed", "live_trading_authorized"):
            for value in (0, 0.0):
                with self.subTest(flag=flag, value_type=type(value).__name__):
                    with self.assertRaisesRegex(SimulationReadinessError, flag):
                        load_verified_sample(self.payloads, {**self.receipt, flag: value})

        for index, item in enumerate(self.receipt["intervals"]):
            for key in ("rows", "first_time_ms", "last_time_ms", "bytes"):
                receipt = copy.deepcopy(self.receipt)
                receipt["intervals"][index][key] = float(item[key])
                with self.subTest(interval=item["interval"], field=key):
                    with self.assertRaisesRegex(SimulationReadinessError, "receipt coverage"):
                        load_verified_sample(self.payloads, receipt)
        receipt = copy.deepcopy(self.receipt)
        receipt["intervals"][-1]["bytes"] = True
        with self.assertRaisesRegex(SimulationReadinessError, "receipt coverage"):
            load_verified_sample(self.payloads, receipt)

    def test_last_payload_digest_is_checked_before_any_candle_decoding(self):
        bad = dict(self.payloads)
        bad["4H"] = bad["4H"][:-1] + bytes([bad["4H"][-1] ^ 1])
        with mock.patch("crypto_autopilot.storage.parquet.parquet_to_candles",
                        wraps=parquet_to_candles) as decode:
            with self.assertRaisesRegex(SimulationReadinessError, "SHA-256"):
                load_verified_sample(bad, self.receipt)
            self.assertEqual(decode.call_count, 0)

    def test_matching_digests_cannot_hide_lossy_parquet_inputs(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        table = pq.ParquetFile(BytesIO(self.payloads["4H"])).read(use_threads=False)
        times = table.column("time_ms").to_pylist()
        shifted = [float(t) for t in times]
        shifted[1] += 0.5  # int() would restore the expected timestamp.
        for name, values in (
            ("time_ms", shifted),
            ("time_ms", [str(t) for t in times]),
            ("volume", [False] * len(times)),
            ("close", [str(v) for v in table.column("close").to_pylist()]),
        ):
            with self.subTest(column=name, value_type=type(values[0]).__name__):
                index = table.schema.get_field_index(name)
                changed = table.set_column(index, name, pa.array(values))
                buffer = BytesIO()
                pq.write_table(changed, buffer, compression="zstd")
                data = buffer.getvalue()
                receipt = copy.deepcopy(self.receipt)
                receipt["intervals"][-1].update(
                    bytes=len(data), sha256=hashlib.sha256(data).hexdigest()
                )
                with self.assertRaisesRegex(SimulationReadinessError, name):
                    run_readiness({**self.payloads, "4H": data}, receipt)

    def _repack_four_hour(self, table):
        import pyarrow.parquet as pq

        # Exercise the final row group without relying on optional footer statistics.
        buffer = BytesIO()
        pq.write_table(table, buffer, compression="zstd", row_group_size=81, write_statistics=False)
        data = buffer.getvalue()
        receipt = copy.deepcopy(self.receipt)
        receipt["intervals"][-1].update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        return {**self.payloads, "4H": data}, receipt

    def test_rehashed_incomplete_or_rounded_values_stop_both_paths_before_decode(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        from test_simulation_funding_v0_1 import funding_report

        from crypto_autopilot.paper.simulation_funding_v0_1 import (
            run_readiness_with_verified_funding,
        )

        table = pq.ParquetFile(BytesIO(self.payloads["4H"])).read(use_threads=False)
        n = table.num_rows

        def replace(source, name, values, dtype):
            index = source.schema.get_field_index(name)
            return source.set_column(index, name, pa.array(values, type=dtype))

        # Converting to float first would conceal open > high in the final candle.
        impossible = table
        for name in ("open", "high", "low", "close"):
            last = 2**53 + int(name == "open")
            impossible = replace(impossible, name, [100] * (n - 1) + [last], pa.int64())
        times = table.column("time_ms").to_pylist()
        rounded = replace(table, "volume", [0] * (n - 1) + [2**63 + 1], pa.uint64())
        missing = replace(table, "volume", [1.0] * (n - 1) + [None], pa.float64())
        missing_time = replace(table, "time_ms", times[:-1] + [None], pa.int64())
        cases = (
            ("rounded price", impossible, "4H open"),
            ("rounded volume", rounded, "4H volume"),
            ("missing volume", missing, "4H volume"),
            ("missing time", missing_time, "4H time_ms"),
            ("short file", table.slice(0, n - 1), "row count.*4H"),
        )
        for case, changed, reason in cases:
            payloads, receipt = self._repack_four_hour(changed)
            for run, args in (
                (run_readiness, ()),
                (run_readiness_with_verified_funding, (funding_report(),)),
            ):
                with self.subTest(case=case, entry=run.__name__), mock.patch(
                    "crypto_autopilot.storage.parquet.parquet_to_candles", wraps=parquet_to_candles
                ) as decode:
                    with self.assertRaisesRegex(SimulationReadinessError, reason):
                        run(payloads, receipt, *args)
                    decode.assert_not_called()

    def test_exact_large_integers_and_zero_volume_survive_parquet_readback(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        table = pq.ParquetFile(BytesIO(self.payloads["4H"])).read(use_threads=False)
        index = table.schema.get_field_index("volume")
        for dtype, value in ((pa.int64(), 2**53 + 2), (pa.uint64(), 2**63)):
            with self.subTest(dtype=dtype):
                volume = pa.array([0] * (table.num_rows - 1) + [value], type=dtype)
                changed = table.set_column(index, "volume", volume)
                payloads, receipt = self._repack_four_hour(changed)
                candles = load_verified_sample(payloads, receipt)["4H"]
                self.assertEqual(candles[0].volume, 0.0)
                self.assertEqual(int(candles[-1].volume), value)

    def test_plans_are_candle_derived_and_causal(self):
        plans = generate_plans(self.candles)
        self.assertGreater(len(plans), 0)
        self.assertTrue(all(plan.plan_id.startswith("simulation-v0.3-") for plan in plans))
        last = self.candles["15M"][-1]
        changed = {key: list(value) for key, value in self.candles.items()}
        changed["15M"][-1] = Candle(
            last.time_ms,
            last.open,
            last.high + 5.0,
            last.low - 5.0,
            last.close - 0.01,
            last.volume * 5.0,
        )
        revised = generate_plans(changed)
        self.assertEqual(
            tuple(plan for plan in plans if plan.signal_time_ms < last.time_ms),
            tuple(plan for plan in revised if plan.signal_time_ms < last.time_ms),
        )

    def test_unready_higher_close_blocks_only_its_own_decisions(self) -> None:
        entry_step = INTERVAL_MS["15M"]
        baseline = generate_plans(self.candles)
        decisions = {plan.signal_time_ms + entry_step for plan in baseline}
        for interval in ("60M", "4H"):
            with self.subTest(interval=interval):
                step = INTERVAL_MS[interval]
                bars = self.candles[interval]
                # After warmup, make the rolling volume denominator zero for two closes.
                n = len(bars) // 2
                changed = list(bars)
                changed[n - 20:n + 1] = [replace(c, volume=0.0) for c in bars[n - 20:n + 1]]
                blocked = START_MS + n * step
                resumed = blocked + 2 * step
                full = build_technical_series(changed, interval)
                for count, ready in ((n - 1, True), (n, False), (n + 1, False), (n + 2, True)):
                    prefix = build_technical_series(changed[:count], interval)
                    self.assertEqual(prefix[-1], full[count - 1])
                    self.assertEqual(prefix[-1].ready, ready)

                # Prove sensitivity before, throughout and after the exact close boundary.
                slots = set(range(blocked, resumed, entry_step))
                self.assertTrue((slots | {blocked - entry_step, resumed}) <= decisions)
                revised = generate_plans({**self.candles, interval: changed})
                leaked = [p for p in revised if p.signal_time_ms + entry_step in slots]
                self.assertEqual(len(leaked), 0)
                expected = tuple(p for p in baseline if p.signal_time_ms + entry_step not in slots)
                self.assertEqual(revised, expected)

    def test_fractional_volume_blocks_only_empty_higher_timeframe_windows(self) -> None:
        entry_step = INTERVAL_MS["15M"]
        baseline = generate_plans(self.candles)
        decisions = {plan.signal_time_ms + entry_step for plan in baseline}
        for interval in ("60M", "4H"):
            with self.subTest(interval=interval):
                bars = self.candles[interval]
                n = len(bars) // 2
                changed = [
                    replace(c, volume=0.0 if n - 20 <= i <= n else 0.3)
                    for i, c in enumerate(bars)
                ]
                blocked = START_MS + n * INTERVAL_MS[interval]
                resumed = blocked + 2 * INTERVAL_MS[interval]
                slots = set(range(blocked, resumed, entry_step))
                self.assertTrue((slots | {blocked - entry_step, resumed}) <= decisions)
                revised = generate_plans({**self.candles, interval: changed})
                self.assertFalse(any(p.signal_time_ms + entry_step in slots for p in revised))
                expected = tuple(p for p in baseline if p.signal_time_ms + entry_step not in slots)
                self.assertEqual(revised, expected)

    def test_stale_context_cannot_create_a_trade_with_or_without_funding(self) -> None:
        from test_simulation_funding_v0_1 import funding_report

        from crypto_autopilot.paper.simulation_funding_v0_1 import (
            run_readiness_with_verified_funding,
        )

        # Isolate one breakout while the next 4H candle is still open.
        signal = START_MS + 100 * INTERVAL_MS["4H"]
        step = INTERVAL_MS["15M"]
        entries = [
            c if c.time_ms == signal - step else replace(c, high=c.high + 1.0)
            for c in self.candles["15M"]
        ]
        control = {**self.candles, "15M": entries}
        context = list(control["4H"])
        context[80:100] = [replace(c, volume=0.0) for c in context[80:100]]
        valid = encode(control)
        unavailable = encode({**control, "4H": context})
        for run, args in (
            (run_readiness, ()),
            (run_readiness_with_verified_funding, (funding_report(),)),
        ):
            with self.subTest(entry=run.__name__):
                positive = run(*valid, *args)
                self.assertEqual(positive["generated_plan_count"], 1)
                (trade,) = positive["result"].trades
                self.assertEqual(trade.signal_time_ms, signal)
                self.assertEqual(trade.entry_time_ms, signal + step)
                blocked = run(*unavailable, *args)
                counts = (blocked["generated_plan_count"], blocked["executed_trade_count"])
                self.assertEqual(counts, (0, 0))
                self.assertTrue(blocked["status"].endswith("_NO_SIGNAL"))
                self.assertFalse(blocked["pipeline_exercised"])
                self.assertFalse(blocked["full_simulation_ready"])

    def test_pipeline_pass_is_kline_only_not_full_ready(self):
        report = run_readiness(self.payloads, self.receipt)
        self.assertEqual(report["status"], "PIPELINE_PASS_KLINE_ONLY")
        self.assertTrue(report["pipeline_exercised"])
        self.assertFalse(report["full_simulation_ready"])
        self.assertGreater(report["generated_plan_count"], 0)
        self.assertGreater(report["executed_trade_count"], 0)
        self.assertIn("historical_funding_evidence_missing", report["blockers"])
        result = report["result"]
        self.assertTrue(all(t.entry_time_ms > t.signal_time_ms for t in result.trades))

    def test_prepared_contract_does_not_authorize_production(self):
        config_bytes = (ROOT / "config/simulation_readiness_v0_3.json").read_bytes()
        config = json.loads(config_bytes)
        receipt = json.loads(
            (ROOT / "research/receipts/2026-09-11-simulation-readiness-v0-3-prepared.json").read_bytes()
        )
        self.assertEqual(hashlib.sha256(config_bytes).hexdigest(), receipt["config_sha256"])
        self.assertTrue(config["authority"]["synthetic_fixture_validation"])
        for key, value in config["authority"].items():
            if key != "synthetic_fixture_validation":
                self.assertFalse(value, key)


if __name__ == "__main__":
    unittest.main()
