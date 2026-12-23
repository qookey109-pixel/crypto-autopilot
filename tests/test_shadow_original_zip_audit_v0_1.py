from __future__ import annotations

import copy
import hashlib
import io
import json
import unittest
from datetime import datetime, timedelta, timezone
from zipfile import ZIP_DEFLATED, ZipFile

from crypto_autopilot.research.prospective_shadow_continuity_v0_1 import (
    HOUR_MS,
    ContinuityReviewRequired,
    inspect_shadow_batch_continuity,
)
from crypto_autopilot.research.shadow_feature_coverage_v0_1 import inspect_shadow_feature_coverage
from crypto_autopilot.research.shadow_original_zip_audit_v0_1 import (
    OriginalZipReviewRequired,
    audit_existing_original_zip_batch,
    verify_existing_original_zip,
)
from test_prospective_shadow_continuity_v0_1 import SYMBOLS, report_fixture, resign


def canonical_digest(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode()).hexdigest()


def zip_report(report, *, extra=False):
    data = json.dumps(report, separators=(",", ":")).encode()
    output = io.BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as zipped:
        zipped.writestr("report.json", data)
        if extra:
            zipped.writestr("surprise.txt", "not part of the original contract")
    return output.getvalue()


def fixture(index):
    report = report_fixture(index)
    run_id = int(report["github"]["run_id"])
    artifact_id = 999000 + index
    run_number = index + 1
    created = datetime.fromtimestamp(
        report["collection"]["capture_timestamp_ms"] / 1000, tz=timezone.utc
    ).isoformat().replace("+00:00", "Z")
    raw = zip_report(report)
    digest = hashlib.sha256(raw).hexdigest()
    expected = {
        "run_id": run_id, "run_number": run_number,
        "artifact_id": artifact_id, "created_at_utc": created,
        "head_sha": report["github"]["sha"], "zip_sha256": digest,
    }
    run = {
        "id": run_id, "run_number": run_number, "run_attempt": 1,
        "event": "schedule", "name": "Prospective Shadow Collection V0.1",
        "path": ".github/workflows/prospective-shadow-collection-v0-1.yml",
        "head_branch": "main", "head_sha": report["github"]["sha"],
        "created_at": created, "status": "completed", "conclusion": "success",
    }
    artifact = {
        "id": artifact_id,
        "name": f"prospective-shadow-v0-1-{run_id}-1",
        "digest": "sha256:" + digest, "expired": False,
        "workflow_run": {"id": run_id},
    }
    jobs = [{
        "name": "collect", "status": "completed", "conclusion": "success",
        "run_id": run_id, "run_attempt": 1,
    }]
    return (raw, expected, run, artifact, jobs)


def replace_zip(item, report, **kw):
    raw, expected, run, artifact, jobs = copy.deepcopy(item)
    raw = zip_report(report, **kw)
    digest = hashlib.sha256(raw).hexdigest()
    expected["zip_sha256"] = digest
    artifact["digest"] = "sha256:" + digest
    return raw, expected, run, artifact, jobs


class PureExistingShadowZipAuditTests(unittest.TestCase):
    def test_workflow_started_run_passes_only_when_the_caller_accepts_it(self):
        report = report_fixture(0)
        report["github"]["event_name"] = "workflow_dispatch"
        item = replace_zip(fixture(0), report)
        bot = {"login": "github-actions[bot]"}
        item[2].update(event="workflow_dispatch", actor=bot, triggering_actor=bot)
        verify_existing_original_zip(*item, accept_workflow_started=True)
        with self.assertRaisesRegex(OriginalZipReviewRequired, "GITHUB_RUN_IDENTITY"):
            verify_existing_original_zip(*item)
        for change, code in (
            ({"triggering_actor": {"login": "a-person"}}, "GITHUB_RUN_IDENTITY"),
            ({"event": "schedule"}, "EMBEDDED_RUN_PROVENANCE"),
        ):
            changed = copy.deepcopy(item)
            changed[2].update(change)
            with self.assertRaisesRegex(OriginalZipReviewRequired, code):
                verify_existing_original_zip(*changed, accept_workflow_started=True)

    def test_valid_archive_and_two_consistent_natural_runs(self):
        item = fixture(0)
        report = verify_existing_original_zip(*item)
        self.assertEqual(report["github"]["run_id"], "10000")
        result = audit_existing_original_zip_batch([fixture(1), fixture(0)])
        self.assertEqual(result["report_count"], 2)
        self.assertEqual(result["status"], "PARTIAL_OBSERVATION_ONLY")
        self.assertEqual(result["continuity"]["shared_overlapping_candles_consistent"], 1180)
        self.assertFalse(result["github_source_metadata_independently_authenticated"])
        self.assertFalse(result["production_eligibility_proven"])
        self.assertFalse(result["execution_authority"])
        self.assertFalse(result["continuity"]["source_archive_digests_authenticated"])

    def test_actual_bytes_and_artifact_digest_must_match(self):
        raw, expected, run, artifact, jobs = fixture(0)
        cases = [
            (raw + b"extra", expected, run, artifact, jobs),
            (raw, {**expected, "zip_sha256": "a" * 64}, run, artifact, jobs),
            (raw, expected, run, {**artifact, "digest": "sha256:" + "a" * 64}, jobs),
        ]
        for row in cases:
            with self.subTest(case=len(row[0])), self.assertRaises(OriginalZipReviewRequired):
                verify_existing_original_zip(*row)

    def test_archive_metadata_must_agree_with_run_and_download(self):
        raw, expected, run, artifact, jobs = fixture(0)
        origin = dict(artifact["workflow_run"], head_branch="main", head_sha=run["head_sha"])
        full = dict(artifact, workflow_run=origin, size_in_bytes=len(raw))
        verified = verify_existing_original_zip(raw, expected, run, full, jobs)
        self.assertEqual(verified, verify_existing_original_zip(raw, expected, run, artifact, jobs))

        for field, bad in (("head_sha", "different-sha"), ("head_branch", "other"),
                           ("head_sha", None), ("id", float(run["id"]))):
            changed = dict(full, workflow_run={**origin, field: bad})
            with self.subTest(field=field, bad=bad), self.assertRaisesRegex(
                OriginalZipReviewRequired, "GITHUB_ARTIFACT_RUN_LINEAGE"
            ):
                verify_existing_original_zip(raw, expected, run, changed, jobs)
        for size in (len(raw) + 1, float(len(raw)), None):
            with self.subTest(size=size), self.assertRaisesRegex(
                OriginalZipReviewRequired, "GITHUB_ARTIFACT_SIZE"
            ):
                verify_existing_original_zip(raw, expected, run, dict(full, size_in_bytes=size), jobs)

    def test_collector_metadata_cannot_contradict_archive_source(self):
        raw, expected, run, artifact, jobs = fixture(0)
        job = dict(jobs[0], head_sha=run["head_sha"], head_branch="main")
        self.assertEqual(verify_existing_original_zip(raw, expected, run, artifact, [job]),
                         verify_existing_original_zip(raw, expected, run, artifact, jobs))
        for field, bad in (("head_sha", "different-sha"), ("head_branch", "other"),
                           ("run_attempt", True), ("run_id", float(run["id"]))):
            with self.subTest(field=field), self.assertRaisesRegex(OriginalZipReviewRequired, "COLLECT_JOB"):
                verify_existing_original_zip(raw, expected, run, artifact, [{**job, field: bad}])
        for field, bad in (("run_attempt", True), ("run_number", float(run["run_number"]))):
            with self.subTest(field=field), self.assertRaisesRegex(OriginalZipReviewRequired, "GITHUB_RUN_IDENTITY"):
                verify_existing_original_zip(raw, expected, {**run, field: bad}, artifact, jobs)

    def test_source_run_identity_and_collector_job_fail_closed(self):
        base = fixture(0)
        for group, field, bad in (
            (1, "head_sha", "b" * 40),
            (1, "created_at_utc", "2026-10-10T00:00:00Z"),
            (2, "event", "workflow_dispatch"),
            (2, "run_attempt", 2),
            (2, "head_branch", "research"),
            (2, "conclusion", "failure"),
            (2, "path", "other.yml"),
            (3, "expired", True),
            (3, "workflow_run", {"id": 0}),
        ):
            values = copy.deepcopy(base)
            values[group][field] = bad
            with self.subTest(group=group, field=field), self.assertRaises(
                OriginalZipReviewRequired
            ):
                verify_existing_original_zip(*values)

        values = copy.deepcopy(base)
        values[4][0]["conclusion"] = "failure"
        with self.assertRaisesRegex(OriginalZipReviewRequired, "COLLECT_JOB"):
            verify_existing_original_zip(*values)

    def test_zip_layout_bombs_and_embedded_provenance_rejected(self):
        original = fixture(0)
        report = verify_existing_original_zip(*original)
        for changed in (
            replace_zip(original, report, extra=True),
            replace_zip(original, {**report, "github": {
                **report["github"], "event_name": "workflow_dispatch",
            }}),
        ):
            with self.assertRaises(OriginalZipReviewRequired):
                verify_existing_original_zip(*changed)
        giant_zip = io.BytesIO()
        with ZipFile(giant_zip, "w", compression=ZIP_DEFLATED) as z:
            z.writestr("report.json", " " * (2_097_152 + 1))
        raw, expected, run, artifact, jobs = copy.deepcopy(original)
        raw = giant_zip.getvalue()
        expected["zip_sha256"] = hashlib.sha256(raw).hexdigest()
        artifact["digest"] = "sha256:" + expected["zip_sha256"]
        with self.assertRaisesRegex(OriginalZipReviewRequired, "ZIP_CONTENT_BOUND"):
            verify_existing_original_zip(raw, expected, run, artifact, jobs)

    def test_optional_publication_times_must_form_a_possible_timeline(self):
        raw, expected, run, artifact, jobs = fixture(0)
        stamp = run["created_at"]
        origin = datetime.fromisoformat(stamp)

        def at(seconds):
            return (origin + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")

        started = dict(run, run_started_at=stamp, updated_at=at(4))
        uploaded = dict(artifact, created_at=at(3))
        full = (raw, expected, started, uploaded, jobs)
        self.assertEqual(verify_existing_original_zip(*full),
                         verify_existing_original_zip(raw, expected, run, artifact, jobs))
        for group, field, value in (
            (2, "run_started_at", at(-1)),
            (2, "run_started_at", at(1)),  # The capture predates this start.
            (2, "updated_at", at(2)),  # The artifact was created after publication.
            (3, "created_at", at(-1)),
            (2, "run_started_at", None),
            (3, "created_at", "not-a-time"),
            (2, "updated_at", stamp[:-1]),
        ):
            item = copy.deepcopy(full)
            item[group][field] = value
            with self.subTest(group=group, field=field, value=value), self.assertRaisesRegex(
                OriginalZipReviewRequired, "RUN_TIME|PUBLICATION_CLOCK"
            ):
                verify_existing_original_zip(*item)

    def test_capture_at_upload_second_and_after_publication(self):
        raw, expected, run, artifact, jobs = fixture(0)
        stamp = run["created_at"]
        full = (raw, expected, dict(run, updated_at=stamp), dict(artifact, created_at=stamp), jobs)
        same_second = replace_zip(full, report_fixture(0, capture_shift_ms=999))
        self.assertEqual(audit_existing_original_zip_batch([same_second])["report_count"], 1)

        late = report_fixture(0, capture_shift_ms=1000)
        for source in (full, (raw, expected, full[2], artifact, jobs),
                       (raw, expected, run, full[3], jobs)):
            with self.subTest(run=source[2].keys(), artifact=source[3].keys()), self.assertRaisesRegex(
                OriginalZipReviewRequired, "PUBLICATION_CLOCK"
            ):
                audit_existing_original_zip_batch([replace_zip(source, late)])

    def test_capture_time_cannot_be_backdated_or_future_leaked(self):
        original = fixture(0)
        report = copy.deepcopy(verify_existing_original_zip(*original))
        report["collection"]["capture_timestamp_ms"] += 180_001
        record = report["collection"]
        record["record_id"] = canonical_digest({
            k: v for k, v in record.items() if k != "record_id"
        })
        with self.assertRaisesRegex(OriginalZipReviewRequired, "CAPTURE_VS_RUN_CLOCK"):
            verify_existing_original_zip(*replace_zip(original, report))

    def test_cross_batch_revision_detected_even_if_rehashed(self):
        original = fixture(1)
        changed = copy.deepcopy(verify_existing_original_zip(*original))
        # Later window has four newly closed hours; -8 is in the shared history.
        candle = changed["collection"]["market_evidence"][0]["candles_60m"][-8]
        candle["close"] += 1
        market = changed["collection"]["market_evidence"][0]
        market["candles_sha256"] = canonical_digest(market["candles_60m"])
        record = changed["collection"]
        record["record_id"] = canonical_digest({
            k: v for k, v in record.items() if k != "record_id"
        })
        changed_zip = replace_zip(original, changed)
        self.assertEqual(
            verify_existing_original_zip(*changed_zip)["github"]["run_id"], "10001"
        )
        with self.assertRaisesRegex(OriginalZipReviewRequired, "REVISED_OVERLAPPING_CANDLE"):
            audit_existing_original_zip_batch([fixture(0), changed_zip])

    def test_rotated_market_cannot_revise_history_after_rehash(self):
        first, last = fixture(0), fixture(2)
        rotated = report_fixture(1, symbols=(*SYMBOLS[:4], "LINK_USDT_PERP"))
        middle = replace_zip(fixture(1), rotated)
        # The fifth symbol disappears for one batch. Its return is legitimate.
        rows = [last, first, middle]
        result = audit_existing_original_zip_batch(rows)
        self.assertEqual(result["status"], "PARTIAL_OBSERVATION_ONLY")
        self.assertEqual(result["continuity"]["shared_overlapping_candles_consistent"], 2 * 4 * 236)
        reports = [verify_existing_original_zip(*row) for row in rows]
        coverage = inspect_shadow_feature_coverage(reports)
        self.assertEqual(coverage["unique_closed_60m_symbol_time_pairs"], 5 * 248 + 240)

        # The ninth candle from the end is the last hour shared with the first batch.
        market = reports[0]["collection"]["market_evidence"][-1]
        prior = reports[1]["collection"]["market_evidence"][-1]["candles_60m"][-1]
        self.assertEqual(market["candles_60m"][-9], prior)
        market["candles_60m"][-9]["volume"] += 1
        market["candles_sha256"] = canonical_digest(market["candles_60m"])
        resign(reports[0])
        revised = replace_zip(last, reports[0])
        self.assertEqual(verify_existing_original_zip(*revised), reports[0])
        for check in (inspect_shadow_batch_continuity, inspect_shadow_feature_coverage):
            with self.subTest(check=check.__name__), self.assertRaisesRegex(
                ContinuityReviewRequired, "^REVISED_OVERLAPPING_CANDLE$"
            ):
                check(reports)
        with self.assertRaisesRegex(
            OriginalZipReviewRequired, "^BATCH_REVISED_OVERLAPPING_CANDLE$"
        ):
            audit_existing_original_zip_batch([revised, first, middle])

    def _check_invalid_market(self, report, reason):
        market = report["collection"]["market_evidence"][-1]
        market["candles_sha256"] = canonical_digest(market["candles_60m"])
        resign(report)
        forged = replace_zip(fixture(0), report)
        for check in (inspect_shadow_batch_continuity, inspect_shadow_feature_coverage):
            with self.subTest(check=check.__name__), self.assertRaisesRegex(
                ContinuityReviewRequired, f"^{reason}$"
            ):
                check([report])
        with self.subTest(check="batch"), self.assertRaisesRegex(
            OriginalZipReviewRequired, f"^REPORT_{reason}$"
        ):
            audit_existing_original_zip_batch([forged])

    def test_rehashed_invalid_hours_never_count_as_coverage(self):
        for case in ("shifted", "pre_epoch"):
            report = report_fixture(0)
            candles = report["collection"]["market_evidence"][-1]["candles_60m"]
            # Preserve both the 240-bar count and every one-hour interval.
            shift = 1 if case == "shifted" else candles[0]["time_ms"] + HOUR_MS
            for candle in candles:
                candle["time_ms"] -= shift
            with self.subTest(case=case):
                self._check_invalid_market(report, "CANDLE_TIME_GRID")

    def test_rehashed_invalid_ohlcv_never_counts_as_coverage(self):
        template = report_fixture(0)
        original = template["collection"]["market_evidence"][-1]["candles_60m"][117]
        for case, change in (
            ("missing", None),
            ("null", {"close": None}),
            ("boolean", {"volume": False}),
            ("string", {"open": str(original["open"])}),
            ("overflow", {"volume": 10**400}),
            ("zero_price", {"low": 0}),
            ("negative_volume", {"volume": -0.01}),
            ("open_below_low", {"open": original["low"] - 1}),
            ("close_above_high", {"close": original["high"] + 1}),
        ):
            report = copy.deepcopy(template)
            bar = report["collection"]["market_evidence"][-1]["candles_60m"][117]
            if change is None:
                del bar["volume"]
            else:
                bar.update(change)
            with self.subTest(case=case):
                self._check_invalid_market(report, "CANDLE_OHLCV")

    def test_nonfinite_report_requires_review_before_hash_comparison(self):
        report = report_fixture(0)
        report["collection"]["market_evidence"][0]["candles_60m"][1]["high"] = float("inf")
        with self.assertRaisesRegex(ContinuityReviewRequired, "^NONCANONICAL_RECORD$"):
            inspect_shadow_feature_coverage([report])
        with self.assertRaisesRegex(OriginalZipReviewRequired, "^REPORT_NONCANONICAL_RECORD$"):
            verify_existing_original_zip(*replace_zip(fixture(0), report))

    def test_zero_volume_flat_bar_keeps_its_actual_source_lag(self):
        report = report_fixture(0, source_lag_hours=4)
        market = report["collection"]["market_evidence"][0]
        market["candles_60m"][0].update(open=1, high=1, low=1, close=1, volume=0)
        market["candles_sha256"] = canonical_digest(market["candles_60m"])
        resign(report)
        item = replace_zip(fixture(0), report)
        self.assertEqual(verify_existing_original_zip(*item), report)
        result = audit_existing_original_zip_batch([item])
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertEqual(result["continuity"]["maximum_source_lag_minutes"], 240)
        coverage = inspect_shadow_feature_coverage([report])
        self.assertEqual(coverage["unique_closed_60m_symbol_time_pairs"], 1200)
        self.assertFalse(result["execution_authority"])

    def test_duplication_and_unsupported_batch_shape_are_rejected(self):
        item = fixture(0)
        with self.assertRaisesRegex(OriginalZipReviewRequired, "DUPLICATE_SOURCE"):
            audit_existing_original_zip_batch([item, item])
        with self.assertRaisesRegex(OriginalZipReviewRequired, "BATCH_COUNT"):
            audit_existing_original_zip_batch([])
        with self.assertRaisesRegex(OriginalZipReviewRequired, "BATCH_ROW"):
            audit_existing_original_zip_batch([(1, 2)])

    def test_research_context_count_cannot_become_production_authority(self):
        items = [fixture(i) for i in range(21)]
        result = audit_existing_original_zip_batch(items)
        self.assertEqual(result["report_count"], 21)
        self.assertEqual(result["continuity"]["context_warmup_state"], "COUNT_REACHED_NOT_VALIDATED")
        self.assertFalse(result["production_eligibility_proven"])
        self.assertFalse(result["execution_authority"])
        self.assertFalse(result["github_source_metadata_independently_authenticated"])


if __name__ == "__main__":
    unittest.main()
