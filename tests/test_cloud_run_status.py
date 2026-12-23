import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path
import unittest

from crypto_autopilot.research.automation_health import WorkflowExpectation, evaluate_workflow

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "cloud_run_status", ROOT / "scripts/build_cloud_run_status.py")
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class CloudRunStatusTests(unittest.TestCase):
    def run_fixture(self, **updates):
        base = {
            "id": 123,
            "head_branch": "main",
            "head_sha": "a" * 40,
            "path": ".github/workflows/example.yml",
            "event": "schedule",
            "head_repository": {"full_name": module.REPOSITORY},
            "status": "completed",
            "conclusion": "success",
            "run_started_at": "2026-09-21T04:00:00Z",
            "created_at": "2026-09-21T03:59:00Z",
        }
        base.update(updates)
        return base

    def test_success_is_execution_only_not_business_result(self):
        result = module.project_run([self.run_fixture()], "example.yml")
        self.assertEqual(result["state"], "WORKFLOW_SUCCESS")
        self.assertEqual(result["runId"], 123)
        self.assertEqual(result["headSha"], "a" * 40)
        self.assertEqual(result["evidenceTimeUtc"], "2026-09-21T04:00:00Z")
        self.assertNotIn("datasetComplete", result)

    def test_only_main_schedule_run_counts_as_automatic_evidence(self):
        invalid = [
            {"head_branch": "feature"},
            {"event": "workflow_dispatch"},
            {"event": "pull_request"},
            {"head_repository": {"full_name": "fork/repo"}},
            {"path": ".github/workflows/other.yml"},
            {"head_sha": "invalid"},
        ]
        for update in invalid:
            result = module.project_run([self.run_fixture(**update)], "example.yml")
            self.assertEqual(result["state"], "UNVERIFIED")
            self.assertIsNone(result["runId"])

    def test_a_workflow_may_start_an_accepted_run_but_a_person_may_not(self):
        bot = {"login": "github-actions[bot]"}
        chained = dict(event="workflow_dispatch", run_attempt=1, actor=bot, triggering_actor=bot)
        accepting = WorkflowExpectation("example.yml", "continuous", "Example", 60,
                                        allowed_events=("schedule",), accept_workflow_started_runs=True)
        runs = [self.run_fixture(id=3, status="waiting", conclusion=None, **chained),
                self.run_fixture(id=2, **chained),
                self.run_fixture(id=1, **{**chained, "actor": {"login": "someone"}})]
        self.assertEqual([run["id"] for run in module.automatic_runs(runs, "example.yml", accepting)], [2])
        self.assertEqual(module.automatic_runs(runs, "example.yml"), [])

    def test_failures_are_counted_back_to_the_last_success(self):
        def streak(*conclusions):
            runs = [self.run_fixture(id=100 - age, conclusion=conclusion,
                                     run_started_at=f"2026-12-{20 - age:02d}T10:00:00Z")
                    for age, conclusion in enumerate(conclusions)]
            return module.failure_streak(runs, "example.yml")

        self.assertIsNone(streak("success", "failure"))
        self.assertIsNone(streak())
        # A cancelled run says nothing about the job, so it neither counts nor ends the streak.
        found = streak("failure", "cancelled", "timed_out", "success", "failure")
        self.assertEqual((found["count"], found["sinceUtc"], found["latestUtc"], found["mayBeLonger"]),
                         (2, "2026-12-18T10:00:00Z", "2026-12-20T10:00:00Z", False))
        self.assertTrue(streak(*["failure"] * 20)["mayBeLonger"])

    def test_a_repaired_job_names_its_later_manual_success(self):
        name = "binance-usdm-detailed-training-v0-1.yml"
        path = f".github/workflows/{name}"
        failed = self.run_fixture(id=5, path=path, conclusion="failure",
                                  run_started_at="2026-12-20T10:20:45Z")
        manual = self.run_fixture(id=6, path=path, event="workflow_dispatch", run_attempt=1,
                                  created_at="2026-12-22T09:18:50Z")

        def streak():
            def fetch(url):
                runs = [] if name not in url else [manual if "event=workflow_dispatch" in url else failed]
                return {"workflow_runs": runs}
            now = datetime(2026, 12, 22, 16, tzinfo=timezone.utc)
            return next(row["failureStreak"] for row in module.collect(fetch, now=now)["items"]
                        if row["workflow"] == name)

        self.assertEqual(streak()["laterManualSuccessUtc"], "2026-12-22T09:18:50Z")
        manual["created_at"] = "2026-12-19T09:18:50Z"
        self.assertIsNone(streak()["laterManualSuccessUtc"])
        manual.update(created_at="2026-12-22T09:18:50Z", conclusion="failure")
        self.assertIsNone(streak()["laterManualSuccessUtc"])

    def test_a_check_that_found_trouble_is_not_a_broken_check(self):
        name = "research-automation-health-v0-2.yml"
        check, report = module.CHECK_STEPS[name]
        workflow = (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")
        for step in (check, report):
            self.assertIn(f"- name: {step}\n", workflow)

        failed = self.run_fixture(id=5, path=f".github/workflows/{name}", conclusion="failure",
                                  run_started_at="2026-12-22T14:20:45Z")

        def found(**conclusions):
            steps = [{"name": step, "conclusion": conclusion} for step, conclusion in {
                "Set up job": "success", check: "failure", report: "success",
                "Upload": "success", "Post": "skipped", **conclusions}.items()]
            asked = []

            def fetch(url):
                if "/jobs" in url:
                    asked.append(url)
                    return {"jobs": [{"steps": steps}]}
                scheduled = name in url and "event=schedule" in url
                return {"workflow_runs": [failed] if scheduled else []}
            now = datetime(2026, 12, 22, 16, tzinfo=timezone.utc)
            streak = next(row["failureStreak"] for row in module.collect(fetch, now=now)["items"]
                          if row["workflow"] == name)
            self.assertEqual(asked, [f"{module.API}/actions/runs/5/jobs?per_page=100"])
            return streak["foundTroubleElsewhere"]

        self.assertIs(found(), True)
        # Without a complete report the check itself broke.
        self.assertIs(found(**{report: "failure"}), False)
        self.assertIs(found(**{check: "skipped", "Set up job": "failure", report: "failure"}), False)
        self.assertIs(found(Upload="cancelled"), False)

    def test_pilot_needs_both_jobs_and_readback_proof_before_reporting_cash(self):
        now = datetime(2026, 12, 13, 4, 10, tzinfo=timezone.utc)
        name = "github-paper-market-pilot-v0-1.yml"
        run = self.run_fixture(id=81, display_title="Paper pilot / 32 2 13 12 *",
                               path=".github/workflows/" + name, workflow_id=451308819, run_attempt=1,
                               created_at="2026-12-13T02:39:57Z", run_started_at="2026-12-13T02:40:00Z")
        jobs = [dict(name=job, run_id=81, head_sha=run["head_sha"], run_attempt=1,
                     status="completed", conclusion="success", steps=[])
                for job in ("observe", "verify")]
        observe = dict(name="Reserve slot, read Pionex, commit cash-only heartbeat",
                       status="completed", conclusion="success")
        readback = dict(name="Independent remote account readback",
                        status="completed", conclusion="success")
        jobs[0]["steps"].append(observe)
        jobs[1]["steps"].append(readback)
        expectation = WorkflowExpectation(name, "bounded", "Paper", 5400)

        def fetch(url):
            if url.endswith("/actions/runs/81/attempts/1/jobs"):
                return {"total_count": 2, "jobs": jobs}
            return {"workflow_runs": [run] if name in url else []}

        def slots():
            page = next(row["pilotSlots"] for row in module.collect(fetch, now=now)["items"]
                        if row["workflow"] == name)
            health = evaluate_workflow(expectation, [run], now=now, fetch_jobs=fetch)
            self.assertEqual(page, health["pilot_slots"])
            return page

        self.assertEqual([s["status"] for s in slots()], ["UNVERIFIED", "MISSED"])
        jobs[1]["steps"].append(dict(name="Confirm independent readback of USD 10000 and zero trades",
                                     status="completed", conclusion="success"))
        self.assertEqual(slots()[0]["cash_usd"], 10000)
        proof = jobs[1]["steps"][-1]
        for record, key, bad in (
            (run, "run_started_at", None), (run, "run_started_at", ""),
            (run, "created_at", None), (run, "created_at", "2026-12-13T02:40:01Z"),
            (run, "created_at", "2026-12-13T02:31:59Z"),
            (readback, "conclusion", "skipped"), (observe, "conclusion", "skipped"),
            (proof, "status", "in_progress"), (jobs[0], "status", "queued"),
            (jobs[1], "run_attempt", 2), (run, "run_attempt", True),
            (run, "workflow_id", 451308820), (jobs[1], "steps", [proof]),
            (jobs[1], "steps", [readback, readback, proof]),
            (jobs[1], "steps", [proof, readback]),
        ):
            with self.subTest(field=key, value=bad):
                original = record[key]
                try:
                    record[key] = bad
                    slot = slots()[0]
                    self.assertEqual(slot["status"], "UNVERIFIED")
                    self.assertNotIn("cash_usd", slot)
                    self.assertNotIn("trades", slot)
                finally:
                    record[key] = original
        self.assertEqual(slots()[0]["status"], "VERIFIED")
        for update in (dict(conclusion="skipped"), dict(head_sha="c" * 40), dict(run_id=99)):
            old = jobs[1]
            jobs[1] = dict(old, **update)
            self.assertNotIn("cash_usd", slots()[0])
            jobs[1] = old
        run["conclusion"] = "failure"
        self.assertEqual(slots()[0]["status"], "FAILED")
        run["run_started_at"] = "2026-12-13T03:35:00Z"
        self.assertEqual([s["status"] for s in slots()], ["MISSED", "MISSED"])

    def test_paper_queue_time_is_not_a_start_or_readback(self):
        name = "github-paper-market-pilot-v0-1.yml"
        run = self.run_fixture(id=82, display_title="Paper pilot / 32 3 13 12 *",
                               path=".github/workflows/" + name, workflow_id=451308819, run_attempt=1,
                               created_at="2026-12-13T03:32:00Z", run_started_at=None,
                               status="queued", conclusion=None)
        expectation = WorkflowExpectation(name, "bounded", "Paper", 5400)

        def slot(now):
            health = evaluate_workflow(expectation, [run], now=datetime.fromisoformat(now))
            return health["pilot_slots"][1]

        queued = slot("2026-12-13T03:35:00+00:00")
        self.assertIsNone(queued["started_at"])
        self.assertEqual(queued["status"], "WAITING")
        self.assertEqual(queued["run_id"], 82)
        self.assertEqual(slot("2026-12-13T04:02:00+00:00")["status"], "OVERDUE")
        run.update(status="completed", conclusion="failure", run_started_at="2026-12-13T04:02:00Z")
        late = slot("2026-12-13T04:03:00+00:00")
        self.assertEqual(late["status"], "MISSED")
        self.assertEqual(late["started_at"], "2026-12-13T04:02:00+00:00")
        self.assertNotIn("cash_usd", late)

    def test_latest_failure_supersedes_old_success(self):
        result = module.project_run([
            self.run_fixture(),
            self.run_fixture(id=124, conclusion="failure"),
        ], "example.yml")
        self.assertEqual(result["state"], "WORKFLOW_FAILED")
        self.assertEqual(result["runId"], 124)

    def test_monitor_definitions_match_v0_5_health_and_effective_split(self):
        definitions = module.load_monitor_definitions()
        self.assertEqual(len(definitions), 12)
        self.assertEqual(
            sum(row["lifecycleState"] == "CURRENT_EFFECTIVE" for row in definitions),
            11,
        )
        expired = [
            row for row in definitions
            if row["lifecycleState"] == "EXPIRED_BOUNDED_FROZEN_CRON_DECLARATION"
        ]
        self.assertEqual(len(expired), 1)
        self.assertEqual(
            expired[0]["workflow"],
            "provider-equivalence-v0-12-successor-metadata-capture.yml",
        )
        self.assertEqual(expired[0]["authorityState"], "HISTORICAL_WINDOW_ENDED")

    def test_collect_separates_execution_freshness_and_business_result(self):
        now = datetime(2026, 9, 21, 5, 0, tzinfo=timezone.utc)

        def fetch(url):
            workflow = url.split("/actions/workflows/", 1)[1].split("/runs", 1)[0]
            return {
                "workflow_runs": [
                    self.run_fixture(
                        id=200,
                        path=f".github/workflows/{workflow}",
                        run_started_at="2026-09-21T04:30:00Z",
                    )
                ]
            }

        result = module.collect(fetch, now=now)
        self.assertEqual(result["schema"], "qookey-cloud-run-status-v0.2")
        self.assertFalse(result["authority"])
        self.assertEqual(result["mode"], "GITHUB_ACTIONS_METADATA_ONLY")
        self.assertEqual(result["summary"]["repositoryCronDeclarationCount"], 12)
        self.assertEqual(result["summary"]["monitoredCronDeclarationCount"], 12)
        self.assertEqual(result["summary"]["currentEffectiveScheduleCount"], 7)
        self.assertEqual(result["summary"]["expiredScheduleCount"], 1)
        self.assertEqual(result["summary"]["pendingScheduleCount"], 4)
        self.assertEqual(result["summary"]["expiredFrozenCronDeclarationCount"], 1)
        self.assertEqual(len(result["items"]), 12)
        current = next(
            row for row in result["items"]
            if row["lifecycleState"] == "CURRENT_EFFECTIVE"
        )
        self.assertEqual(current["latestAutomaticRun"]["state"], "WORKFLOW_SUCCESS")
        self.assertEqual(current["freshnessState"], "FRESH")
        self.assertEqual(
            current["businessResult"]["status"],
            "UNKNOWN_FROM_GITHUB_RUN_METADATA",
        )
        expired = next(
            row for row in result["items"]
            if row["lifecycleState"] == "EXPIRED_BOUNDED_FROZEN_CRON_DECLARATION"
        )
        self.assertEqual(expired["freshnessState"], "EXPIRED_WINDOW")
        self.assertTrue(all(value is False for value in result["safetyBoundary"].values()))

    def test_effective_count_tracks_bounded_schedule_before_at_and_after_expiry(self):
        def fetch(_url):
            return {"workflow_runs": []}

        cases = [
            (datetime(2026, 9, 30, 23, 59, 59, tzinfo=timezone.utc), 7, 1, 4),
            (datetime(2026, 10, 1, 0, 0, 0, tzinfo=timezone.utc), 6, 2, 4),
            (datetime(2026, 10, 1, 0, 0, 0, 1, tzinfo=timezone.utc), 6, 2, 4),
            (datetime(2026, 12, 13, 2, 31, 59, tzinfo=timezone.utc), 7, 2, 3),
            (datetime(2026, 12, 13, 2, 32, tzinfo=timezone.utc), 8, 2, 2),
            (datetime(2026, 12, 13, 3, 15, tzinfo=timezone.utc), 8, 2, 2),
            (datetime(2026, 12, 13, 4, 2, tzinfo=timezone.utc), 7, 3, 2),
            (datetime(2026, 12, 22, 8, 0, tzinfo=timezone.utc), 8, 3, 1),
            (datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc), 9, 3, 0),
        ]
        for observed, effective, expired, pending in cases:
            with self.subTest(observed=observed.isoformat()):
                result = module.collect(fetch, now=observed)
                self.assertEqual(result["summary"]["repositoryCronDeclarationCount"], 12)
                self.assertEqual(result["summary"]["monitoredCronDeclarationCount"], 12)
                self.assertEqual(
                    result["summary"]["currentEffectiveScheduleCount"],
                    effective,
                )
                self.assertEqual(result["summary"]["expiredScheduleCount"], expired)
                self.assertEqual(result["summary"]["pendingScheduleCount"], pending)
                self.assertEqual(
                    result["summary"]["expiredFrozenCronDeclarationCount"],
                    1,
                )

    def test_schedule_projection_tracks_current_chaining_coordinator_and_zec_v04(self):
        projection = json.loads(module.SCHEDULE_PROJECTION.read_text(encoding="utf-8"))
        jobs = {row["id"]: row for row in projection["jobs"]}

        quality = jobs["research-signal-quality-v0-1"]
        self.assertEqual(
            quality["trigger"],
            ["schedule", "workflow_run", "workflow_dispatch"],
        )
        self.assertIn("上游成功後", quality["local_schedule"])
        self.assertIn("精確證據去重", quality["detail"])

        paper = jobs["live-paper-hourly-v0-2"]
        self.assertEqual(
            paper["workflow"],
            ".github/workflows/live-paper-run-coordinator-v0-1.yml",
        )
        self.assertEqual(
            paper["authority_link"],
            "config/live_paper_run_coordinator_v0_2.json",
        )
        self.assertIn("Coordinator V0.2", paper["detail"])

        zec = jobs["zec-v0-4-development"]
        self.assertEqual(
            zec["status"],
            "COMPLETE_NO_ELIGIBLE_DEVELOPMENT_CANDIDATE",
        )
        self.assertEqual(
            zec["authority_link"],
            "research/receipts/2026-09-21-zec-v0-4-development-run-35618367238-report.json",
        )

    def test_network_failure_is_secret_free_and_does_not_preserve_success(self):
        calls = []

        def fetch(url):
            calls.append(url)
            raise RuntimeError("SECRET_RESPONSE")

        result = module.collect(
            fetch,
            now=datetime(2026, 9, 21, 5, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(len(calls), 17)
        self.assertTrue(any("cloud-paper-billing-history-v0-1.yml" in call for call in calls))
        self.assertTrue(any("cloud-paper-billing-history-v0-2.yml" in call for call in calls))
        self.assertTrue(all(
            row["latestAutomaticRun"]["state"] == "QUERY_FAILED"
            for row in result["items"]
        ))
        self.assertNotIn("SECRET_RESPONSE", str(result))
        self.assertEqual(
            next(
                row for row in result["items"]
                if row["workflow"] == "resource-hub-supply-chain-v0-2.yml"
            )["freshnessState"],
            "QUERY_FAILED",
        )

    def test_active_until_marks_current_schedule_expired(self):
        definition = {
            "lifecycleState": "CURRENT_EFFECTIVE",
            "maxAgeSeconds": 7200,
            "activeFromUtc": "2026-09-20T00:00:00Z",
            "activeUntilUtc": "2026-09-21T04:30:00Z",
        }
        latest = {
            "state": "WORKFLOW_SUCCESS",
            "evidenceTimeUtc": "2026-09-21T04:20:00Z",
        }
        self.assertEqual(
            module.freshness_state(
                definition,
                latest,
                now=datetime(2026, 9, 21, 4, 30, tzinfo=timezone.utc),
            ),
            "EXPIRED_WINDOW",
        )

    def test_running_schedule_becomes_stalled_after_max_age(self):
        definition = {
            "lifecycleState": "CURRENT_EFFECTIVE",
            "maxAgeSeconds": 1800,
            "activeFromUtc": "2026-09-20T00:00:00Z",
            "activeUntilUtc": None,
        }
        latest = {
            "state": "RUNNING",
            "evidenceTimeUtc": "2026-09-21T04:00:00Z",
        }
        self.assertEqual(
            module.freshness_state(
                definition,
                latest,
                now=datetime(2026, 9, 21, 5, 0, tzinfo=timezone.utc),
            ),
            "STALLED",
        )

    def test_completed_btc_workflow_remains_retired_and_not_in_monitor_inventory(self):
        workflow = (ROOT / ".github/workflows/simulation-btc-v0-1.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("BTC Fixed Sample Simulation V0.1 — RETIRED", workflow)
        self.assertIn("pull_request:", workflow)
        self.assertNotIn("workflow_run:", workflow)
        self.assertNotIn(
            "simulation-btc-v0-1.yml",
            {row["workflow"] for row in module.load_monitor_definitions()},
        )


if __name__ == "__main__":
    unittest.main()
