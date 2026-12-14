"""The Shadow diagnostics and the synthetic batch must use the same frozen trials."""

import json
import unittest
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from crypto_autopilot import strategy_research_loop as loop
from scripts import run_synthetic_paper_batch as batch
from scripts import shadow_window_preflight as pre

RECEIPT = pre.ROOT / "research/receipts/2026-08-28-strategy-research-loop-v0-1-prepared.json"
REGISTRY = "a72fd246aad74b8715d1128064be35362cdc2176a738fb9256c2c66e9c76b654"


class FrozenTrialTests(unittest.TestCase):
    def assert_blocked(self, reason):
        for name, invoke in (
            ("screen", pre.report),
            ("funding", lambda: pre.funding_context([], 1)),
            ("split", lambda: pre.split_capacity([], 1)),
            ("batch", batch.batch),
            ("stress", lambda: batch.batch(funding_stress=True)),
        ):
            with (
                self.subTest(entry=name),
                patch.object(batch, "_fixture_plans",
                             side_effect=AssertionError("signal reached")) as plans,
                patch.object(batch, "run_long_backtest") as engine,
            ):
                with self.assertRaisesRegex(ValueError, reason):
                    invoke()
                plans.assert_not_called()
                engine.assert_not_called()

    def test_same_size_grid_or_audit_drift_stops_before_signals(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "copy.json"
            raw = pre.POLICY.read_bytes()
            for case, old, new in (
                ("duplicate", b'"confirmation_bars": [1, 2]', b'"confirmation_bars": [1, 1]'),
                ("seed", b'"deterministic_seed": 20260828', b'"deterministic_seed": 20260829'),
            ):
                self.assertEqual(raw.count(old), 1)
                path.write_bytes(raw.replace(old, new))
                registry = loop.build_candidate_registry(json.loads(path.read_bytes()))
                self.assertEqual(len({c.candidate_id for c in registry.candidates}), 120)
                self.assertEqual(sum(c.family == "trend_following" and c.horizon == "INTRADAY"
                                     for c in registry.candidates), 8)
                hypotheses = {c.hypothesis_sha256 for c in registry.candidates}
                self.assertEqual(len(hypotheses), 108 if case == "duplicate" else 120)
                self.assertEqual(registry.registry_sha256 == REGISTRY, case == "seed")
                with (
                    self.subTest(case=case),
                    patch.object(pre, "POLICY", path),
                    patch.object(batch, "CONFIG", path),
                ):
                    self.assert_blocked("Research policy digest mismatch")

    def test_compiled_order_and_claimed_digest_are_both_checked(self):
        original = loop.build_candidate_registry(json.loads(pre.POLICY.read_bytes()))
        for case, changed in (
            ("order", replace(original, candidates=original.candidates[::-1])),
            ("digest", replace(original, registry_sha256="0" * 64)),
        ):
            with (
                self.subTest(case=case),
                patch.object(loop, "CandidateRegistry", return_value=changed),
            ):
                self.assert_blocked("Trial registry digest mismatch")

    def test_normal_reports_share_reviewed_inputs(self):
        receipt = json.loads(RECEIPT.read_bytes())["artifacts"]["config"]
        self.assertEqual(pre.POLICY, batch.CONFIG)
        self.assertEqual(pre.POLICY, pre.ROOT / receipt["path"])
        self.assertEqual(sha256(pre.POLICY.read_bytes()).hexdigest(), receipt["sha256"])
        screen = pre.report()
        funding = pre.funding_context([], 1)
        split = pre.split_capacity([], 1)
        for result in (screen, funding, split):
            self.assertIs(result["backtest_executed"], False)
            self.assertIs(result["automatic_promotion"], False)
            self.assertEqual(result.get("research_config_sha256"), receipt["sha256"])
        self.assertEqual(screen["screen"]["registry_sha256"], REGISTRY)
        self.assertEqual(funding["research_registry_sha256"], REGISTRY)
        self.assertEqual(split["research_registry_sha256"], REGISTRY)
        for stress in (False, True):
            report = batch.batch(funding_stress=stress)
            self.assertEqual(report["research_config_sha256"], receipt["sha256"])
            self.assertEqual(report["registry_sha256"], REGISTRY)
            self.assertIs(report["eligible_for_promotion"], False)
            self.assertEqual(len(report["rows"]), 24)
        print("FROZEN_TRIAL_INPUTS", receipt["sha256"], REGISTRY, "120 trials, 8 intraday trend")


class SyntheticExecutionTests(unittest.TestCase):
    def test_execution_record_matches_reviewed_defaults_in_both_modes(self):
        expected = {
            "schema": "synthetic-execution-v0.1",
            "backtest": {
                "initial_equity_usd": 10000.0, "taker_fee_bps": 5.0, "slippage_bps": 2.0,
                "risk": {
                    "risk_fraction_per_trade": 0.01, "max_leverage": 3.0,
                    "daily_loss_limit_r": 3.0, "max_new_trades_per_day": 3,
                },
                "conservative_same_bar_exit": True,
                "max_holding_minutes": None, "kill_switch_time_ms": None,
            },
        }
        self.assertEqual(asdict(batch.BacktestConfig()), expected["backtest"])
        encoded = json.dumps(expected, sort_keys=True, separators=(",", ":"), allow_nan=False)
        checksum = sha256(encoded.encode()).hexdigest()
        print("SYNTHETIC_EXECUTION_REFERENCE", checksum)
        for stress in (False, True):
            with self.subTest(stress=stress):
                report = batch.batch(funding_stress=stress)
                self.assertEqual(report.get("execution"), {**expected, "sha256": checksum})

    def assert_stops_before_signals(self, stress, reason):
        with (
            patch.object(batch, "_fixture_plans",
                         side_effect=AssertionError("signal reached")) as plans,
            patch.object(batch, "run_long_backtest") as engine,
        ):
            with self.assertRaisesRegex(ValueError, reason):
                batch.batch(funding_stress=stress)
            plans.assert_not_called()
            engine.assert_not_called()

    def test_default_drift_cannot_reuse_the_batch(self):
        original = batch.BacktestConfig()
        for field, value in (
            ("initial_equity_usd", 10001.0), ("taker_fee_bps", 6.0), ("slippage_bps", 3.0),
            ("conservative_same_bar_exit", False), ("max_holding_minutes", 60),
            ("kill_switch_time_ms", 0), ("risk_fraction_per_trade", 0.005),
            ("max_leverage", 2.0), ("daily_loss_limit_r", 2.0), ("max_new_trades_per_day", 2),
        ):
            change = {field: value}
            if hasattr(original.risk, field):
                change = {"risk": replace(original.risk, **change)}
            altered = replace(original, **change)
            for stress in (False, True):
                with (
                    self.subTest(field=field, stress=stress),
                    patch.object(batch, "BacktestConfig", return_value=altered),
                ):
                    self.assert_stops_before_signals(stress, "execution")

    def test_funding_inventory_distinguishes_equal_values_with_different_encodings(self):
        points = batch._funding_fixture()
        zero = points[2]
        for changed in (replace(zero, rate=False), replace(zero, time_ms=float(zero.time_ms))):
            self.assertEqual(changed, zero)
            data = (*points[:2], changed, *points[3:])
            with (
                self.subTest(point=changed),
                patch.object(batch, "_funding_fixture", return_value=data),
            ):
                self.assert_stops_before_signals(True, "funding inventory")

    def test_one_pass_calendar_reaches_every_engine_call_intact(self):
        points = batch._funding_fixture()
        engine = batch.run_long_backtest

        def check_inventory(**kwargs):
            actual = kwargs["funding_points"]
            self.assertEqual(len(tuple(actual)), 319)
            self.assertIsInstance(actual, tuple)
            self.assertEqual(actual, points)
            return engine(**kwargs)

        with (
            patch.object(batch, "_funding_fixture", return_value=iter(points)),
            patch.object(batch, "run_long_backtest", side_effect=check_inventory) as checked,
        ):
            report = batch.batch(funding_stress=True)
        self.assertEqual(checked.call_count, 24)
        self.assertEqual(report["funding_stress"]["events"], 319)
