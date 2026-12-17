"""Synthetic contract checks. The pins here identify fixtures only."""

import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research.ai_lab_v0_1 import (
    Sample,
    SubmittedPoint,
    SyntheticCloseBatch,
    SyntheticClosePlan,
    benchmark,
)


def series(size):
    return tuple(Sample(i * 60, i * 60 + 5, 10 + i) for i in range(size))


def last_close(plan, data):
    points = []
    for i in range(plan.window, len(data)):
        req = plan.request(data[i - plan.window:i])
        points.append(SubmittedPoint(req.request_sha256, req.origin_ms, req.target_ms,
                                     req.values[-1]))
    return tuple(points)


class SyntheticClosePlanTests(unittest.TestCase):
    def setUp(self):
        self.plan = SyntheticClosePlan(
            code_revision="a" * 40, environment_sha256="b" * 64,
            model_config_sha256="c" * 64, license_sha256="d" * 64,
            seed=0, interval_ms=60, window=3, computed_horizon_bars=1,
            max_output_points=2, max_cpu_ms=500, max_memory_bytes=8192,
            max_temp_bytes=0,
        )
        self.data = series(5)

    def test_preflight_round_trip_and_one_step_parity(self):
        plan, data = self.plan, self.data
        saved = json.loads(json.dumps(plan.preflight(data), allow_nan=False))
        self.assertEqual(saved["scope"], "SYNTHETIC_RESEARCH_ONLY")
        self.assertFalse(saved["execution_authorized"])
        self.assertFalse(saved["execution_verified"])
        self.assertEqual(saved["experiment_sha256"], sha256_json(saved["experiment"]))
        self.assertEqual(saved["experiment"]["max_download_bytes"], 0)
        self.assertEqual(saved["experiment"]["max_attempts"], 1)
        restored = SyntheticClosePlan(**saved["experiment"]["settings"])
        result = restored.compare(data, points=last_close(restored, data),
                                  expected_evaluation_sha256=saved["evaluation_sha256"])
        self.assertEqual(result["preflight"], saved)
        comparison = result["comparison"]
        self.assertFalse(comparison["execution_verified"])
        self.assertEqual(comparison["experiment_sha256"], saved["experiment_sha256"])
        self.assertEqual(comparison["baseline"], benchmark(data, interval_ms=60, window=3))
        self.assertEqual(saved["input_sha256"], comparison["baseline"]["input_sha256"])
        rows = [[r.close_ms, r.available_ms, float(r.close)] for r in data]
        self.assertEqual(saved["input_sha256"], sha256_json([60, 3, rows]))
        self.assertEqual((comparison["submitted"]["count"], comparison["submitted"]["mae"]),
                         (2, 1))

    def test_account_for_every_declared_output_but_only_score_step_one(self):
        plan = replace(self.plan, window=512, computed_horizon_bars=96,
                       max_output_points=192, weights_sha256="e" * 64)
        data = series(514)
        saved = plan.preflight(data)
        self.assertEqual((saved["origins"], saved["planned_output_points"]), (2, 192))
        result = plan.compare(data, points=last_close(plan, data),
                              expected_evaluation_sha256=saved["evaluation_sha256"])
        self.assertEqual(result["comparison"]["submitted"]["count"], 2)
        self.assertEqual(result["comparison"]["baseline"]["horizon_bars"], 1)
        with self.assertRaisesRegex(ValueError, "output budget"):
            replace(plan, max_output_points=191).preflight(data)
        print("AI_CLOSE_PLAN_SYNTHETIC_ONLY window=512 origins=2 planned=192 scored=2")

    def test_final_label_changes_evaluation_but_never_a_request(self):
        plan, data = self.plan, self.data
        changed = data[:-1] + (replace(data[-1], close=50),)
        saved = plan.preflight(data)
        self.assertEqual(last_close(plan, data), last_close(plan, changed))
        self.assertEqual(saved["experiment_sha256"], plan.preflight(changed)["experiment_sha256"])
        with patch("crypto_autopilot.research.ai_lab_v0_1._score", side_effect=self.fail):
            for other in (changed, data[:-1],
                          data[:-1] + (replace(data[-1], available_ms=246),)):
                with self.assertRaisesRegex(ValueError, "evaluation"):
                    plan.compare(other, points=last_close(plan, other),
                                 expected_evaluation_sha256=saved["evaluation_sha256"])

    def test_same_rows_cannot_reuse_another_plans_evaluation_or_partial_submissions(self):
        plan, data = self.plan, self.data
        saved = plan.preflight(data)
        other = replace(plan, seed=1)
        self.assertEqual(other.preflight(data)["input_sha256"], saved["input_sha256"])
        with self.assertRaisesRegex(ValueError, "evaluation"):
            other.compare(data, points=last_close(other, data),
                          expected_evaluation_sha256=saved["evaluation_sha256"])
        with self.assertRaisesRegex(ValueError, "coverage"):
            plan.compare(data, points=last_close(plan, data)[:1],
                         expected_evaluation_sha256=saved["evaluation_sha256"])

    def test_each_pin_or_limit_invalidates_old_replies_even_with_a_new_evaluation(self):
        plan = replace(self.plan, weights_sha256="e" * 64, tokenizer_sha256="f" * 64,
                       max_output_points=10)
        changes = dict(code_revision="1" * 40, environment_sha256="1" * 64,
                       model_config_sha256="1" * 64, license_sha256="1" * 64,
                       weights_sha256="1" * 64, tokenizer_sha256="1" * 64, seed=1,
                       computed_horizon_bars=2, max_output_points=11, max_cpu_ms=501,
                       max_memory_bytes=8193, max_temp_bytes=1)
        points = last_close(plan, self.data)
        for name, value in changes.items():
            with self.subTest(field=name):
                new = replace(plan, **{name: value})
                saved = new.preflight(self.data)
                with self.assertRaisesRegex(ValueError, "unmatched submission"):
                    new.compare(self.data, points=points,
                                expected_evaluation_sha256=saved["evaluation_sha256"])

    def test_malformed_pins_limits_or_history_are_rejected(self):
        for change in (dict(code_revision="main"), dict(environment_sha256="A" * 64),
                       dict(license_sha256=None), dict(model_config_sha256="b" * 64 + " "),
                       dict(weights_sha256=""), dict(tokenizer_sha256="1" * 64),
                       dict(seed=True), dict(seed=-1), dict(window=513), dict(interval_ms=0),
                       dict(computed_horizon_bars=0), dict(max_output_points=1.0),
                       dict(max_cpu_ms=False), dict(max_memory_bytes=0), dict(max_temp_bytes=-1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(self.plan, **change)
        with self.assertRaises(ValueError):
            self.plan.request(self.data[:2])
        with self.assertRaises(ValueError):
            self.plan.preflight(self.data[:2] + self.data[3:])

    def batch(self):
        longer = replace(self.plan, model_config_sha256="e" * 64, computed_horizon_bars=96,
                         max_output_points=192, max_temp_bytes=7)
        return SyntheticCloseBatch(plans=(self.plan, longer), max_output_points=194,
                                   max_cpu_ms=1000, max_memory_bytes=16384, max_temp_bytes=7)

    def test_batch_restored_preflight_and_common_scoring(self):
        batch, data = self.batch(), self.data
        saved = json.loads(json.dumps(batch.preflight(data), allow_nan=False))
        digest = saved.pop("batch_sha256")
        self.assertEqual(sha256_json(saved), digest)
        self.assertEqual(saved["scope"], "SYNTHETIC_RESEARCH_ONLY")
        self.assertFalse(saved["execution_authorized"])
        self.assertFalse(saved["execution_verified"])
        self.assertEqual(saved["planned_output_points"], 194)
        plans = tuple(SyntheticClosePlan(**m["experiment"]["settings"]) for m in saved["members"])
        restored = SyntheticCloseBatch(plans=plans, **saved["limits"])
        a, b = (last_close(p, data) for p in plans)
        groups = (a, (b[0], replace(b[1], predicted=20)))
        result = restored.compare(data, submissions=groups, expected_batch_sha256=digest)
        self.assertEqual(result["preflight"], batch.preflight(data))
        self.assertEqual(result["baseline"], benchmark(data, interval_ms=60, window=3))
        self.assertEqual(len(result["submitted"]), 2)
        for plan, member, group in zip(plans, saved["members"], groups, strict=True):
            single = plan.compare(data, points=group,
                                  expected_evaluation_sha256=member["evaluation_sha256"])
            scores = result["submitted"][member["experiment_sha256"]]
            self.assertEqual(scores, single["comparison"]["submitted"])
            self.assertEqual(scores["count"], 2)
            self.assertEqual(member["input_sha256"], result["baseline"]["input_sha256"])
        print("AI_CLOSE_BATCH_SYNTHETIC_ONLY plans=2 origins=2 planned=194 scored=4")

    def test_batch_budget_and_member_bounds(self):
        batch, data = self.batch(), self.data
        a, b = batch.plans
        for change in (dict(plans=(a,)), dict(plans=(a, b, a, b)), dict(plans=[a, b]),
                       dict(plans=(a, None)), dict(plans=(a, a)),
                       dict(plans=(a, replace(b, window=2))),
                       dict(plans=(a, replace(b, interval_ms=61))), dict(max_output_points=193),
                       dict(max_cpu_ms=999), dict(max_memory_bytes=16383), dict(max_temp_bytes=6),
                       dict(max_cpu_ms=1000.0), dict(max_output_points=194.0),
                       dict(plans=(a, replace(b, max_temp_bytes=0)), max_temp_bytes=False),
                       dict(plans=(a, replace(b, max_output_points=191)))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(batch, **change).preflight(data)
        three = replace(batch, plans=(a, b, replace(a, seed=1)), max_cpu_ms=1500,
                        max_memory_bytes=24576, max_output_points=196)
        saved = three.preflight(data)
        self.assertEqual(saved["planned_output_points"], 196)
        replies = tuple(last_close(p, data) for p in three.plans)
        result = three.compare(data, submissions=replies,
                               expected_batch_sha256=saved["batch_sha256"])
        self.assertEqual(list(result["submitted"]),
                         [m["experiment_sha256"] for m in saved["members"]])

    def test_batch_rejects_changed_cutoffs_order_and_caps_before_scoring(self):
        batch, data = self.batch(), self.data
        digest = batch.preflight(data)["batch_sha256"]
        groups = tuple(last_close(p, data) for p in batch.plans)
        changed = data[:-1] + (replace(data[-1], close=55),)
        later = data[:-1] + (replace(data[-1], available_ms=data[-1].available_ms + 1),)
        self.assertEqual(groups, tuple(last_close(p, changed) for p in batch.plans))
        with patch("crypto_autopilot.research.ai_lab_v0_1._score", side_effect=self.fail):
            for other, rows in ((batch, changed), (batch, later), (batch, data[:-1]),
                                (replace(batch, max_cpu_ms=1001), data),
                                (replace(batch, plans=batch.plans[::-1]), data)):
                with self.subTest(rows=rows, batch=other):
                    with self.assertRaisesRegex(ValueError, "batch fingerprint"):
                        other.compare(rows, submissions=groups, expected_batch_sha256=digest)

    def test_batch_invalid_final_reply_prevents_every_score(self):
        batch, data = self.batch(), self.data
        digest = batch.preflight(data)["batch_sha256"]
        a, b = (last_close(p, data) for p in batch.plans)
        with patch("crypto_autopilot.research.ai_lab_v0_1._score", side_effect=self.fail):
            for groups in ((a,), (a, b, b), [a, b], (a, a), (b, a), (a, b[:-1]),
                           (a, b[::-1]), (a, (b[0], b[0])), (a, (b[0], a[1])),
                           (a, (b[0], replace(b[1], predicted=float("nan"))))):
                with self.subTest(groups=groups), self.assertRaises(ValueError):
                    batch.compare(data, submissions=groups, expected_batch_sha256=digest)
