"""Exercise the actual four entry points with synthetic trades and file-only Git."""
import io
import json
import os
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
