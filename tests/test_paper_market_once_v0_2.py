"""Exercise the actual four entry points with synthetic trades and file-only Git."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_github_paper_market_once_v0_2 as once  # noqa: E402


class OneTimeMarket(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.repo = self.temp / "code"
        self.remote = str(self.temp / "bare.git")
        self.now = once.EXPIRES_MS - 600_000
        self.enterContext(patch.dict(os.environ, {"GIT_ALLOW_PROTOCOL": "file",
                          "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}, clear=True))
        self.enterContext(patch.object(once, "ROOT", self.repo))
        self.enterContext(patch.object(once, "REMOTE", self.remote))
        self.enterContext(patch.object(once, "clock_ms", lambda: self.now))
        opener = self.enterContext(patch("crypto_autopilot.paper.cloud_pionex_client_v0_1.build_opener"))
        self.send = opener.return_value.open
        self.send.side_effect = self.reply
        once.git(self.temp, "init", "--bare", "--initial-branch=main", self.remote)
        once.git(self.temp, "init", "--initial-branch=main", str(self.repo))
        once.git(self.repo, "config", "user.name", "Synthetic integration")
        once.git(self.repo, "config", "user.email", "fixture@example.invalid")
        self.put(once.SCOPE, (ROOT / once.SCOPE).read_bytes())
        self.base = self.commit("Fixture runner base")
        for path in once.RELEASE_FILES:
            self.put(path, b"fixture\n")
        if (ROOT / once.WORKFLOW).exists():
            self.put(once.WORKFLOW, (ROOT / once.WORKFLOW).read_bytes())
        else:
            # Before release the workflow is intentionally absent from main.
            self.enterContext(patch.object(once, "WORKFLOW_BLOB", self.blob(once.WORKFLOW)))
        self.put(once.PERMIT, json.dumps({
            "schema": "github-paper-once-execution-v0.2", "prepared_scope_blob": once.SCOPE_BLOB,
            "revision": self.base, "workflow_blob": once.WORKFLOW_BLOB,
            "expires_at_utc": once.EXPIRY, "execution_enabled": True,
        }).encode())
        self.put(once.RECEIPT, json.dumps({
            "schema": "github-paper-once-release-v0.2",
            "status": "OWNER_DISPATCH_ONLY_AFTER_REVIEWED_MAIN_MERGE",
            "config": once.PERMIT, "config_git_blob_sha": self.blob(once.PERMIT),
            "reviewed_revision": self.base,
            "scope": "CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0",
        }).encode())
        self.sha = self.commit("Fixture release")
        self.context = dict(
            GITHUB_ACTIONS="true", GITHUB_REF_PROTECTED="true", RUNNER_ENVIRONMENT="github-hosted",
            GITHUB_REPOSITORY=once.REPO, GITHUB_ACTOR=once.REPO.split("/")[0],
            GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_NUMBER="1", GITHUB_RUN_ID="101",
            GITHUB_REF=once.MAIN, GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_SHA=self.sha,
            GITHUB_WORKFLOW_SHA=self.sha, RUNNER_TEMP=str(self.temp),
            GITHUB_WORKFLOW_REF=f"{once.REPO}/{once.WORKFLOW}@{once.MAIN}",
        )

    def blob(self, path):
        return once.git(self.repo, "hash-object", path).stdout.strip()

    def put(self, path, data):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def commit(self, title):
        once.git(self.repo, "add", "--", ".")
        once.git(self.repo, "commit", "-m", title)
        once.git(self.repo, "push", self.remote, "HEAD:refs/heads/main")
        return once.oid(self.repo)

    def reply(self, request, timeout):
        url = urlsplit(request.full_url)
        self.assertEqual((url.scheme, url.netloc, request.get_method()), ("https", "api.pionex.com", "GET"))
        index = self.send.call_count
        self.assertLessEqual(index, 4)
        self.assertEqual(url.path, "/api/v1/market/" + ("depth" if index % 2 else "trades"))
        self.assertEqual(parse_qs(url.query), {"symbol": [once.SYMBOL], "limit": ["20" if index % 2 else "100"]})
        self.assertIsNone(request.get_header("Authorization"))
        number = (index + 1) // 2
        claim = once.git(self.temp, "--git-dir", self.remote, "show",
                         f"{once.REF}:claims/{number}.json")
        self.assertEqual(json.loads(claim.stdout)["github_run_id"], "101")
        if index % 2:
            data = dict(updateTime=self.now - 60000, bids=[["100", "1"]], asks=[["101", "1"]])
        else:
            data = dict(trades=[dict(symbol=once.SYMBOL, tradeId="17", side="BUY", size="1",
                                     price="100.5", timestamp=self.now - 50)])
        reply = MagicMock()
        reply.__enter__.return_value = reply
        reply.getcode.return_value = 200
        reply.headers = {}
        reply.read.return_value = json.dumps({"result": True, "data": data}).encode()
        return reply

    def entry(self, stage, **extra):
        output = self.temp / f"output-{stage}"
        env = {**self.context, "GITHUB_JOB": stage, "GITHUB_OUTPUT": str(output), **extra}
        log = io.StringIO()
        with (patch.dict(os.environ, env), patch.object(sys, "argv", ["once", stage]),
              redirect_stdout(log)):
            once.main()
        result = json.loads(log.getvalue())
        self.assertEqual(output.read_text().splitlines(), ["commit=" + result["commit"]])
        return result

    def test_two_rounds_verified_without_duplicate_access(self):
        accounts = set()
        first = None
        for n in (1, 2):
            self.now += 30000
            previous = {"FIRST_VERIFIED": first} if first else {}
            write = self.entry(f"observe{n}", **previous)
            self.assertEqual((write["provider_calls"], write["remote_writes"]), (2, 2))
            read = self.entry(f"verify{n}", EXPECTED=write["commit"], **previous)
            self.assertEqual(read["status"], "REMOTE_ACCOUNT_VERIFIED")
            self.assertEqual((read["provider_calls"], read["remote_writes"]), (0, 0))
            self.assertEqual((read["sequence"], read["cash_usd"], read["positions"]), (n, 10000, 0))
            self.assertEqual((read["book_age_ms"], read["trade_age_ms"]), (60000, 50))
            self.assertEqual(read["commit"], once.ref_at(self.temp, once.REF))
            self.assertEqual(self.send.call_count, 2*n)
            accounts.update([write["account"], read["account"]])
            first = first or read["commit"]
        self.assertEqual(len(accounts), 1)
        self.assertEqual(once.git(self.temp, "--git-dir", self.remote, "rev-list", "--count",
                                  once.REF).stdout.strip(), "4")
        with self.assertRaisesRegex(ValueError, "account changed"):
            self.entry("observe1", RUNNER_TEMP=str(self.repo), GITHUB_RUN_ID="202")
        self.assertEqual(self.send.call_count, 4)
        print("ONCE_SYNTHETIC_ONLY observations=2 independent_clones=2 mock_requests=4 "
              "sequence=1,2 cash=10000 positions=0 commits=4")

    def test_wrong_context_or_missing_predecessor_has_no_effect(self):
        for key, bad in (("GITHUB_RUN_NUMBER", "2"), ("GITHUB_RUN_ATTEMPT", "2"),
                         ("GITHUB_REF", "refs/heads/topic"), ("GITHUB_REF_PROTECTED", "false"),
                         ("GITHUB_ACTOR", "another"), ("GITHUB_EVENT_NAME", "schedule"),
                         ("RUNNER_ENVIRONMENT", "self-hosted"), ("GITHUB_WORKFLOW_SHA", self.base)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.entry("observe1", **{key: bad})
        with self.assertRaisesRegex(ValueError, "Missing verified"):
            self.entry("observe2")
        with self.assertRaisesRegex(ValueError, "Missing observation"):
            self.entry("verify1")
        self.now = once.EXPIRES_MS
        with self.assertRaisesRegex(ValueError, "expired"):
            self.entry("observe1")
        self.assertIsNone(once.ref_at(self.temp, once.REF))
        self.send.assert_not_called()

    def test_reject_changed_receipt_and_main_drift(self):
        raw = (self.repo / once.RECEIPT).read_bytes()
        self.put(once.RECEIPT, b"{}")
        with self.assertRaisesRegex(ValueError, "receipt"):
            self.entry("observe1")
        self.put(once.RECEIPT, raw)
        self.put("drift", b"changed")
        self.commit("New revision")
        once.git(self.repo, "checkout", "--detach", self.sha)
        with self.assertRaisesRegex(ValueError, "Main changed"):
            self.entry("observe1")
        self.assertIsNone(once.ref_at(self.temp, once.REF))
        self.send.assert_not_called()

    def test_failed_send_leaves_one_claim_and_stops(self):
        self.send.side_effect = TimeoutError()
        from crypto_autopilot.paper.cloud_pionex_client_v0_1 import CloudPaperTransportBlocked
        with self.assertRaises(CloudPaperTransportBlocked):
            self.entry("observe1")
        claim = once.ref_at(self.temp, once.REF)
        self.assertIsNotNone(claim)
        with self.assertRaises(ValueError):
            self.entry("observe2", FIRST_VERIFIED=claim)
        with self.assertRaises(ValueError):
            self.entry("observe1", RUNNER_TEMP=str(self.repo))
        self.assertEqual(once.ref_at(self.temp, once.REF), claim)
        self.send.assert_called_once()

    def test_readback_rejects_unrelated_owner_and_changed_first_record(self):
        write = self.entry("observe1")
        with self.assertRaisesRegex(ValueError, "Wrong run"):
            self.entry("verify1", EXPECTED=write["commit"], GITHUB_RUN_ID="999")
        self.assertFalse((self.temp / "output-verify1").exists())
        writer = self.temp / "paper-once-observe1"
        (writer / "observations/1.json").write_text("{}")
        once.git(writer, "commit", "-am", "Synthetic corruption")
        once.git(writer, "push", self.remote, "HEAD:" + once.REF)
        with self.assertRaisesRegex(ValueError, "account changed"):
            self.entry("observe2", FIRST_VERIFIED=write["commit"])
        self.assertEqual(self.send.call_count, 2)

    def _verified_first(self) -> str:
        first = self.entry("observe1")["commit"]
        verified = self.entry("verify1", EXPECTED=first)
        self.assertEqual(verified["status"], "REMOTE_ACCOUNT_VERIFIED")
        self.assertEqual(verified["commit"], first)
        self.now += 30_000
        return first

    def test_second_writer_must_advance_past_the_verified_tick(self) -> None:
        self._check_second_clock("entry", 0, 0)

    def test_clock_regression_while_preparing_claim_stops_before_push(self) -> None:
        self._check_second_clock("reservation", 0, 0)

    def test_clock_regression_after_claim_stops_before_depth(self) -> None:
        self._check_second_clock("depth", 1, 0)

    def test_clock_regression_during_ownership_check_stops_before_trades(self) -> None:
        self._check_second_clock("trades", 1, 1)

    def test_clock_regression_at_capture_stops_before_ledger_append(self) -> None:
        self._check_second_clock("capture", 1, 2)

    def _check_second_clock(self, phase, expected_pushes, expected_requests) -> None:
        first = self._verified_first()
        prior = once.load(self.temp / "paper-once-verify1/observations/1.json")["captured_at_ms"]
        # Keep both market timestamps in range even when the writer clock regresses.
        self.now = prior if phase == "entry" else prior + 1
        git = once.git
        pushes = []

        def transport(root, command, *args, **kwargs):
            result = git(root, command, *args, **kwargs)
            if command == "commit" and phase == "reservation":
                self.now = prior - 1
            if command == "push":
                pushes.append(once.oid(root))
                if phase == "depth":
                    self.now = prior - 1
            if command == "ls-remote" and phase == "trades" and self.send.call_count == 3:
                self.now = prior
            return result

        def timed_reply(request, timeout):
            response = self.reply(request, timeout)
            if phase == "capture" and self.send.call_count == 4:
                self.now = prior
            return response

        self.send.side_effect = timed_reply
        with (patch.object(once, "git", transport),
              patch.object(once, "coordinate_live_paper_run_step",
                           wraps=once.coordinate_live_paper_run_step) as coordinate):
            try:
                reason = self.entry("observe2", FIRST_VERIFIED=first)["status"]
            except ValueError as error:
                reason = str(error)
        requests = self.send.call_count - 2
        tip = once.ref_at(self.temp, once.REF)
        print(f"PAPER_CLOCK_SYNTHETIC_ONLY {phase=} {reason=} pushes={len(pushes)} "
              f"mock_requests={requests} coordinator_calls={coordinate.call_count}")
        self.assertEqual((len(pushes), requests, coordinate.call_count),
                         (expected_pushes, expected_requests, 0))
        self.assertEqual(reason, "Paper clock must advance past the verified tick")
        self.assertFalse((self.temp / "output-observe2").exists())
        if not expected_pushes:
            self.assertEqual(tip, first)
            return

        # Never compensate for the already published claim or certify it as round two.
        self.assertEqual(pushes, [tip])
        parent = git(self.temp, "--git-dir", self.remote, "rev-parse", tip + "^")
        self.assertEqual(parent.stdout.strip(), first)
        changed = git(self.temp, "--git-dir", self.remote, "diff", "--name-only", first, tip)
        self.assertEqual(changed.stdout.splitlines(), ["claims/2.json"])
        with self.assertRaisesRegex(ValueError, "Unexpected account history"):
            self.entry("verify2", FIRST_VERIFIED=first, EXPECTED=tip)
        self.assertFalse((self.temp / "output-verify2").exists())
        self.assertEqual(once.ref_at(self.temp, once.REF), tip)
        self.assertEqual(self.send.call_count, 2 + expected_requests)

    def test_first_later_millisecond_allows_capture_and_late_readback(self) -> None:
        first = self._verified_first()
        prior = once.load(self.temp / "paper-once-verify1/observations/1.json")["captured_at_ms"]
        self.now = prior + 1
        second = self.entry("observe2", FIRST_VERIFIED=first)["commit"]
        self.now = once.EXPIRES_MS
        result = self.entry("verify2", FIRST_VERIFIED=first, EXPECTED=second)
        self.assertEqual((result["status"], result["sequence"]), ("REMOTE_ACCOUNT_VERIFIED", 2))
        self.assertEqual((result["provider_calls"], result["remote_writes"]), (0, 0))
        self._audit_clone(second, 2)

    def _lose_second_ack(self, push_number: int) -> tuple[str, str]:
        first = self._verified_first()
        git = once.git
        proposed = []

        def interrupt(root, command, *args, **kwargs):
            if command == "push":
                proposed.append(once.oid(root))
            result = git(root, command, *args, **kwargs)
            if command == "push" and len(proposed) == push_number:
                raise TimeoutError("lost push acknowledgement")
            return result

        with (patch.object(once, "git", interrupt),
              self.assertRaisesRegex(TimeoutError, "lost push")):
            self.entry("observe2", FIRST_VERIFIED=first)
        self.assertFalse((self.temp / "output-observe2").exists())
        self.assertEqual(len(proposed), push_number)
        self.assertEqual(once.ref_at(self.temp, once.REF), proposed[-1])
        self.assertEqual(self.send.call_count, 2 * push_number)
        self.send.side_effect = AssertionError("market access after interruption")

        def read_only_git(root, command, *args, **kwargs):
            if command == "push":
                raise AssertionError("push after interruption")
            return git(root, command, *args, **kwargs)

        self.enterContext(patch.object(once, "git", read_only_git))
        return first, proposed[-1]

    def _audit_clone(self, expected: str, sequence: int) -> None:
        reader = self.temp / "paper-once-verify2"
        self.assertEqual(once.oid(reader), expected)
        count = once.git(reader, "rev-list", "--count", "HEAD").stdout.strip()
        self.assertEqual(int(count), 2 + sequence)
        claims = sorted(p.name for p in (reader / "claims").iterdir())
        self.assertEqual(claims, ["1.json", "2.json"])
        events = sorted(p.name for p in (reader / "observations").iterdir())
        self.assertEqual(events, [f"{i}.json" for i in range(1, sequence + 1)])
        head = once.load(reader / "ledger/head.json")
        self.assertEqual(head["sequence"], sequence)
        event = once.load(reader / f"observations/{sequence}.json")
        self.assertEqual(head["step_id"], event["step_id"])

        # Inspect only the cloned object store in a separate interpreter, without repair.
        result = subprocess.run(
            [sys.executable, "scripts/reconcile_live_paper_run_v0_1.py",
             "--run-id", head["run_id"], "--store-backend", "local",
             "--local-root", str(reader / "ledger/objects")],
            cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src"), "GIT_ALLOW_PROTOCOL": "file"},
            capture_output=True, text=True, timeout=45, check=True,
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["state"], "RUN_CONSISTENT")
        self.assertEqual(report["step_count"], sequence)
        self.assertEqual(report["terminal_step_id"], head["step_id"])
        self.assertEqual(report["storage_receipts"], [])
        for key in ("provider_requests_performed", "account_state_mutations_performed",
                    "step_state_tick_rewrites_performed", "result_seal_writes_performed"):
            self.assertEqual(report[key], 0)
        self.assertEqual(once.git(reader, "status", "--porcelain").stdout, "")
        self.assertEqual(once.ref_at(self.temp, once.REF), expected)
        self.assertEqual(self.send.call_count, 2 * sequence)

    def test_lost_second_claim_ack_does_not_certify_a_partial_account(self) -> None:
        first, pending = self._lose_second_ack(1)
        with self.assertRaisesRegex(ValueError, "Unexpected account history"):
            self.entry("verify2", FIRST_VERIFIED=first, EXPECTED=pending)
        self.assertFalse((self.temp / "output-verify2").exists())
        # The inner ledger is still consistent at 1. It cannot certify observation 2.
        self._audit_clone(pending, 1)
        print("ONCE_SYNTHETIC_PENDING claims=2 observations=1 sequence=1 verify2=rejected")

    def test_lost_second_observation_ack_allows_read_only_reconciliation(self) -> None:
        first, durable = self._lose_second_ack(2)
        with self.assertRaisesRegex(ValueError, "Readback target changed"):
            self.entry("verify2", FIRST_VERIFIED=first, EXPECTED=first)
        verified = self.entry("verify2", FIRST_VERIFIED=first, EXPECTED=durable)
        self.assertEqual(verified["status"], "REMOTE_ACCOUNT_VERIFIED")
        self.assertEqual((verified["commit"], verified["sequence"]), (durable, 2))
        self.assertEqual((verified["cash_usd"], verified["positions"]), (10000, 0))
        self.assertEqual((verified["provider_calls"], verified["remote_writes"]), (0, 0))
        reader = self.temp / "paper-once-verify2"
        store = once.LocalPaperRunStore(reader / "ledger/objects")
        prior = once.load(reader / "observations/1.json")
        current = once.load(reader / "observations/2.json")
        self.assertEqual(prior["run_id"], current["run_id"])
        self.assertEqual(current["run_id"], verified["account"])
        with (patch.object(store, "put_json", side_effect=AssertionError("write on replay")),
              patch.object(store, "put_json_if_absent", side_effect=AssertionError("new claim"))):
            replay = once.coordinate_live_paper_run_step(
                run_name=once.BRANCH, tick_time_ms=current["captured_at_ms"],
                candidate_specs=(), feed=once.DeniedFeed(), store=store,
                previous_step=store.get_json("live-run-step", prior["step_id"]),
                policy=once.LivePaperRunCoordinatorPolicy(run_slot_claim_required=True),
                claim_policy=once.LivePaperRunClaimPolicy(),
            )
        self.assertEqual(replay["state"], "COMMITTED_STEP_REPLAYED")
        self.assertEqual(replay["step_id"], current["step_id"])
        self.assertEqual(replay["storage_receipts"], [])
        self.assertEqual(replay["persistent_objects_created"], 0)
        self.assertEqual(replay["provider_requests_performed"], 0)
        self._audit_clone(durable, 2)
        print("ONCE_SYNTHETIC_DURABLE sequence=2 commits=4 replay_requests=0 replay_writes=0")

    def test_push_requires_one_matching_ref_update(self) -> None:
        fast_forward = f" \tHEAD:{once.REF}\t0123456..abcdef0\n"
        created = f"*\tHEAD:{once.REF}\t[new branch]\n"
        for output, creating in (
            ("", True),
            ("Done\n", False),
            (fast_forward + fast_forward, False),
            (fast_forward.replace(once.REF, once.MAIN), False),
            (fast_forward.replace("HEAD:", "other:"), False),
            ("+" + fast_forward[1:], False),
            (fast_forward, True),
            (created, False),
        ):
            with self.subTest(output=output, creating=creating), self.assertRaises(ValueError):
                once.require_push_update(output, creating=creating)

    def test_identical_first_reservation_does_not_grant_market_access(self) -> None:
        self._same_commit_race(1, 1)

    def test_identical_second_reservation_does_not_grant_market_access(self) -> None:
        self._same_commit_race(2, 1)

    def test_identical_second_observation_requires_independent_readback(self) -> None:
        self._same_commit_race(2, 2)

    def _same_commit_race(self, number: int, contested_push: int) -> None:
        previous = {"FIRST_VERIFIED": self._verified_first()} if number == 2 else {}
        stage = f"observe{number}"
        git = once.git
        proposed = []

        def race(root, command, *args, **kwargs):
            if command == "push":
                proposed.append(once.oid(root))
                if len(proposed) == contested_push:
                    # The other writer delivers the exact same commit after the guard.
                    # Git exits successfully for the loser's up-to-date push too.
                    git(root, "push", self.remote, "HEAD:" + once.REF)
                    self.assertEqual(once.ref_at(self.temp, once.REF), proposed[-1])
            return git(root, command, *args, **kwargs)

        before = self.send.call_count
        with patch.object(once, "git", race):
            try:
                status = self.entry(stage, **previous)["status"]
            except ValueError as error:
                self.assertIn("Push did not update", str(error))
                status = "REJECTED"

        winner = proposed[contested_push - 1]
        unchanged = once.ref_at(self.temp, once.REF) == winner
        requests = self.send.call_count - before
        print(f"ONCE_SYNTHETIC_IDENTICAL {stage=} {contested_push=} {status=} "
              f"mock_requests={requests} {unchanged=}")
        self.assertEqual((status, requests, unchanged),
                         ("REJECTED", 2 * (contested_push - 1), True))
        self.assertEqual(len(proposed), contested_push)
        self.assertFalse((self.temp / f"output-{stage}").exists())
        if contested_push == 2:
            verified = self.entry("verify2", EXPECTED=winner, **previous)
            self.assertEqual(verified["status"], "REMOTE_ACCOUNT_VERIFIED")
            self.assertEqual((verified["provider_calls"], verified["remote_writes"]), (0, 0))
            self._audit_clone(winner, 2)

    def test_competing_second_claim_commit_stops_before_quote(self) -> None:
        first = self._verified_first()
        git = once.git
        winners = []

        def race(root, command, *args, **kwargs):
            if command == "push":
                # A competing commit wins between the guard and the non-forced push.
                tree = once.oid(root, "HEAD^{tree}")
                winner = git(root, "commit-tree", tree, "-p", first, "-m",
                             "Competing reservation").stdout.strip()
                git(root, "push", self.remote, winner + ":" + once.REF)
                winners.append(winner)
            return git(root, command, *args, **kwargs)

        with (patch.object(once, "git", race),
              self.assertRaises(subprocess.CalledProcessError) as failure):
            self.entry("observe2", FIRST_VERIFIED=first)
        self.assertEqual(failure.exception.cmd[-4:],
                         ["push", "--porcelain", self.remote, "HEAD:" + once.REF])
        self.assertEqual(winners, [once.ref_at(self.temp, once.REF)])
        self.assertFalse((self.temp / "output-observe2").exists())
        self.assertEqual(self.send.call_count, 2)
        print("ONCE_SYNTHETIC_CONFLICT losing_writer_requests=0 winner_preserved=true")

    def test_missing_ledger_claim_blocks_readback_and_the_next_quote(self) -> None:
        self._check_damaged_handoff("missing_claim", "required_slot_claim_missing")

    def test_saved_state_drift_blocks_readback_and_the_next_quote(self) -> None:
        self._check_damaged_handoff("state_drift", "persisted_step_state_mismatch")

    def test_non_append_only_step_blocks_readback_and_the_next_quote(self) -> None:
        self._check_damaged_handoff("mutable_step", "step_append_only_required")

    def test_claim_retry_permission_blocks_readback_and_the_next_quote(self) -> None:
        self._check_damaged_handoff("claim_retry", "invalid_claim_conflict_retry_flag")

    def test_disabled_claim_flag_cannot_opt_out_of_github_checks(self) -> None:
        self._check_damaged_handoff("claim_flag", "slot_claim_flag_required")

    def test_duplicate_claim_field_blocks_publication_before_capture(self) -> None:
        write_new = once.write_new

        def duplicate_owner(path, row):
            write_new(path, row)
            if path.parent.name == "claims":
                raw = path.read_text(encoding="utf-8")
                path.write_text('{"github_run_id":"999",' + raw[1:], encoding="utf-8")

        self._check_rejected_first_claim(
            duplicate_owner, "Duplicate Paper evidence field", "DUPLICATE_CLAIM",
        )

    def test_boolean_claim_sequence_blocks_publication_before_capture(self) -> None:
        write_new = once.write_new

        def boolean_sequence(path, row):
            if path.parent.name == "claims":
                self.assertEqual(row["sequence"], 1)
                row = {**row, "sequence": True}
            write_new(path, row)

        self._check_rejected_first_claim(boolean_sequence, "Sequence drift", "BOOLEAN_CLAIM")

    def _check_rejected_first_claim(self, writer, reason: str, label: str) -> None:
        with (patch.object(once, "write_new", writer),
              patch.object(once, "git", wraps=once.git) as transport):
            try:
                status = self.entry("observe1")["status"]
            except ValueError as error:
                self.assertIn(reason, str(error))
                status = "REJECTED"
        pushes = sum(call.args[1] == "push" for call in transport.call_args_list)
        print(f"ONCE_{label}_SYNTHETIC_ONLY {status=} "
              f"mock_requests={self.send.call_count} {pushes=}")
        self.assertEqual((status, self.send.call_count, pushes), ("REJECTED", 0, 0))
        self.assertIsNone(once.ref_at(self.temp, once.REF))
        self.assertFalse((self.temp / "output-observe1").exists())

    def test_float_observation_sequence_blocks_readback_and_next_quote(self) -> None:
        self._check_damaged_handoff("float_sequence", "Sequence drift")

    def test_duplicate_observation_field_blocks_readback_and_next_quote(self) -> None:
        self._check_damaged_handoff("duplicate_observation", "Duplicate Paper evidence field")

    def test_duplicate_account_field_blocks_readback_and_next_quote(self) -> None:
        self._check_damaged_handoff("duplicate_account", "Duplicate Paper evidence field")

    def _check_damaged_handoff(self, damage: str, reason: str) -> None:
        first = self.entry("observe1")["commit"]
        writer = self.temp / "paper-once-observe1"
        objects = writer / "ledger/objects"
        if damage == "missing_claim":
            # Keep the public reservation intact. Lose only the inner slot claim.
            claim, = (objects / "live-run-claim").glob("*.json")
            claim.unlink()
        elif damage == "extra_state":
            path = next((objects / "live-state").glob("*.json"))
            (path.parent / "unreferenced.json").write_bytes(path.read_bytes())
        elif damage == "float_sequence":
            path = writer / "observations/1.json"
            record = once.load(path)
            self.assertEqual(record["sequence"], 1)
            # Equal in Python, but a floating-point value is not a round number.
            path.write_text(json.dumps({**record, "sequence": 1.0}), encoding="utf-8")
        elif damage == "duplicate_observation":
            path = writer / "observations/1.json"
            raw = path.read_text(encoding="utf-8")
            # Escaped and literal spellings decode to the same member name.
            damaged = r'{"decisi\u006fn":"INVALID",' + raw[1:]
            self.assertEqual(json.loads(damaged)["decision"], "NO_TRADE")
            path.write_text(damaged, encoding="utf-8")
        elif damage == "duplicate_account":
            step, = (objects / "live-run-step").glob("*.json")
            path = objects / "live-state" / (once.load(step)["next_state_id"] + ".json")
            raw = path.read_text(encoding="utf-8")
            field = '"open_position_count":'
            self.assertIn(field, raw)
            damaged = raw.replace(field, field + "1," + field, 1)
            self.assertEqual(json.loads(damaged), json.loads(raw))
            path.write_text(damaged, encoding="utf-8")
        elif damage in ("claim_flag", "claim_retry", "mutable_step"):
            path, = (objects / "live-run-step").glob("*.json")
            record = once.load(path)
            if damage == "mutable_step":
                self.assertIs(record["authority"]["append_only_run_ledger"], True)
                record["authority"]["append_only_run_ledger"] = False
            elif damage == "claim_retry":
                record["authority"]["claim_conflict_auto_retry_authorized"] = True
            else:
                record["authority"]["paper_run_slot_claim_authorized"] = False
            path.write_text(json.dumps(record))
        else:
            step, = (objects / "live-run-step").glob("*.json")
            path = objects / "live-state" / (once.load(step)["next_state_id"] + ".json")
            saved = once.load(path)
            account = saved["checkpoint_report"]["account_snapshot"]
            self.assertEqual(account["open_position_count"], 0)
            account["open_position_count"] = False  # Equal in Python, distinct JSON.
            path.write_text(json.dumps(saved))

        # A fresh file-only remote has the same reservation and history length.
        # The clone and expected SHA agree, so neither check can detect this damage.
        once.git(writer, "add", "--", "ledger/objects", "observations/1.json")
        tree = once.git(writer, "write-tree").stdout.strip()
        parent = once.oid(writer, first + "^")
        damaged = once.git(writer, "commit-tree", tree, "-p", parent,
                           "-m", "Incomplete synthetic handoff").stdout.strip()
        self._serve_damaged(writer, damaged)
        self.now += 30_000

        def reject_write(*args, **kwargs):
            requests = self.send.call_count - 2
            unchanged = once.ref_at(self.temp, once.REF) == damaged
            raise AssertionError(f"Unexpected ledger write: {damage=} {requests=} {unchanged=}")

        for method in ("put_json", "put_json_if_absent"):
            self.enterContext(patch.object(once.LocalPaperRunStore, method, side_effect=reject_write))
        for stage, inputs in (("verify1", {"EXPECTED": damaged}),
                              ("observe2", {"FIRST_VERIFIED": damaged})):
            with self.subTest(stage=stage):
                with patch.object(once, "git", wraps=once.git) as transport:
                    try:
                        status = self.entry(stage, **inputs)["status"]
                    except ValueError as error:
                        self.assertIn(reason, str(error))
                        status = "REJECTED"
                pushes = sum(call.args[1] == "push" for call in transport.call_args_list)
                requests = self.send.call_count - 2
                unchanged = once.ref_at(self.temp, once.REF) == damaged
                print(f"PAPER_HANDOFF_SYNTHETIC_ONLY {damage=} {stage=} {status=} "
                      f"mock_requests={requests} {pushes=} {unchanged=}")
                self.assertEqual((status, requests, pushes, unchanged), ("REJECTED", 0, 0, True))
                self.assertFalse((self.temp / f"output-{stage}").exists())
                clone = self.temp / ("paper-once-" + stage)
                self.assertEqual(once.oid(clone), damaged)
                self.assertEqual(once.git(clone, "status", "--porcelain").stdout, "")

    def _serve_damaged(self, writer: Path, damaged: str) -> None:
        self.remote = str(self.temp / "damaged.git")
        once.git(self.temp, "init", "--bare", "--initial-branch=main", self.remote)
        once.git(self.repo, "push", self.remote, "HEAD:" + once.MAIN)
        once.git(writer, "push", self.remote, damaged + ":" + once.REF)
        self.enterContext(patch.object(once, "REMOTE", self.remote))

    def test_unreferenced_state_blocks_readback_and_the_next_quote(self) -> None:
        self._check_damaged_handoff("extra_state", "Unexpected observation changes")

    def test_second_commit_cannot_rewrite_a_verified_object(self) -> None:
        first = self._verified_first()
        writer = self.temp / "paper-once-observe2"
        publish = once.publish

        def rewrite_header(run, root, previous, message, *, observation=None):
            if observation is not None:
                # Same JSON value, different bytes in the already verified run header.
                header, = (root / "ledger/objects/live-run").glob("*.json")
                header.write_bytes(header.read_bytes() + b" ")
            return publish(run, root, previous, message, observation=observation)

        with patch.object(once, "publish", rewrite_header):
            try:
                status = self.entry("observe2", FIRST_VERIFIED=first)["status"]
            except ValueError as error:
                self.assertIn("Unexpected observation changes", str(error))
                status = "REJECTED"
        candidate = once.oid(writer)
        reservation = once.oid(writer, "HEAD^")
        self.assertEqual(once.oid(writer, "HEAD~2"), first)
        self.assertNotEqual(once.oid(writer, "HEAD:ledger/objects/live-run"),
                            once.oid(writer, "HEAD~2:ledger/objects/live-run"))
        pending = once.ref_at(self.temp, once.REF) == reservation
        print(f"PAPER_APPEND_SYNTHETIC_ONLY stage=observe2 {status=} {pending=}")
        with self.subTest(stage="observe2"):
            self.assertEqual((status, pending), ("REJECTED", True))
            self.assertFalse((self.temp / "output-observe2").exists())

        # Independently present that exact four-commit history to a fresh reader.
        self._serve_damaged(writer, candidate)
        with self.subTest(stage="verify2"), patch.object(once, "git", wraps=once.git) as transport:
            try:
                status = self.entry("verify2", FIRST_VERIFIED=first, EXPECTED=candidate)["status"]
            except ValueError as error:
                self.assertIn("Unexpected observation changes", str(error))
                status = "REJECTED"
            self.assertEqual(status, "REJECTED")
            self.assertFalse(any(call.args[1] == "push" for call in transport.call_args_list))
            self.assertFalse((self.temp / "output-verify2").exists())
            self.assertEqual(self.send.call_count, 4)
            self._audit_clone(candidate, 2)
            print("PAPER_APPEND_SYNTHETIC_ONLY stage=verify2 rejected=true unchanged=true")

    def test_exact_two_round_account_history(self):
        first = self._verified_first()

        second = self.entry(
            "observe2",
            FIRST_VERIFIED=first,
        )

        verified = self.entry(
            "verify2",
            FIRST_VERIFIED=first,
            EXPECTED=second["commit"],
        )

        self.assertEqual(
            verified["status"],
            "REMOTE_ACCOUNT_VERIFIED",
        )

        root = self.temp / "paper-once-verify2"
        commits, trees = once.account_history(root, 4)

        self.assertEqual(commits[1], first)
        self.assertEqual(commits[3], second["commit"])

        self.assertEqual(
            [len(tree) for tree in trees],
            [1, 10, 11, 17],
        )

        steps = sorted(
            (
                once.load(path)
                for path in (
                    root / "ledger/objects/live-run-step"
                ).glob("*.json")
            ),
            key=lambda step: step["sequence"],
        )

        self.assertEqual(len(steps), 2)

        first_step, second_step = steps

        self.assertEqual(
            second_step["previous_state_id"],
            first_step["next_state_id"],
        )

        self.assertEqual(
            second_step["previous_step_id"],
            first_step["step_id"],
        )

        self.assertEqual(
            first_step["run_id"],
            second_step["run_id"],
        )

        state_ids = {
            first_step["previous_state_id"],
            first_step["next_state_id"],
            second_step["next_state_id"],
        }

        self.assertEqual(len(state_ids), 3)

        self.assertEqual(
            {
                path.stem
                for path in (
                    root / "ledger/objects/live-state"
                ).glob("*.json")
            },
            state_ids,
        )

        for path, entry in trees[1].items():
            if path != "ledger/head.json":
                self.assertEqual(trees[3][path], entry)

        self.assertNotEqual(
            trees[1]["ledger/head.json"],
            trees[3]["ledger/head.json"],
        )

        self.assertEqual(self.send.call_count, 4)

        self._audit_clone(second["commit"], 2)

    def test_reservation_extra_file_blocks_push_and_quote(self):
        publish = once.publish

        def damage(
            run, root, previous, message, *, observation=None,
        ):
            if observation is None:
                (root / "claims/unexpected.json").write_text(
                    "{}",
                    encoding="utf-8",
                )

            return publish(
                run,
                root,
                previous,
                message,
                observation=observation,
            )

        with (
            patch.object(
                once,
                "publish",
                side_effect=damage,
            ),
            patch.object(
                once,
                "git",
                wraps=once.git,
            ) as transport,
        ):
            with self.assertRaisesRegex(
                ValueError,
                "Unexpected reservation changes",
            ):
                self.entry("observe1")

        self.assertFalse(
            any(
                call.args[1] == "push"
                for call in transport.call_args_list
            )
        )

        self.assertEqual(self.send.call_count, 0)

        self.assertIsNone(
            once.ref_at(self.temp, once.REF)
        )

        self.assertFalse(
            (self.temp / "output-observe1").exists()
        )

    def test_second_reservation_preserves_verified_header(self):
        first = self._verified_first()
        publish = once.publish

        def damage(
            run, root, previous, message, *, observation=None,
        ):
            if observation is None:
                header, = (
                    root / "ledger/objects/live-run"
                ).glob("*.json")

                header.write_bytes(
                    header.read_bytes() + b" "
                )

            return publish(
                run,
                root,
                previous,
                message,
                observation=observation,
            )

        with (
            patch.object(
                once,
                "publish",
                side_effect=damage,
            ),
            patch.object(
                once,
                "git",
                wraps=once.git,
            ) as transport,
        ):
            with self.assertRaisesRegex(
                ValueError,
                "Unexpected reservation changes",
            ):
                self.entry(
                    "observe2",
                    FIRST_VERIFIED=first,
                )

        self.assertFalse(
            any(
                call.args[1] == "push"
                for call in transport.call_args_list
            )
        )

        self.assertEqual(self.send.call_count, 2)

        self.assertEqual(
            once.ref_at(self.temp, once.REF),
            first,
        )

        self.assertFalse(
            (self.temp / "output-observe2").exists()
        )
