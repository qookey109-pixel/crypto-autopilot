"""The Shadow diagnostics and the synthetic batch must use the same frozen trials."""

import json
import unittest
from dataclasses import replace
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
