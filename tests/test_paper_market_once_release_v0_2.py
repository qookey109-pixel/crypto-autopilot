"""Release bindings and job dependencies. This test cannot dispatch a workflow."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_github_paper_market_once_v0_2 as once  # noqa: E402


def blob(path):
    data = (ROOT / path).read_bytes()
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()


class PaperOnceRelease(unittest.TestCase):
    def test_pinned_release(self):
        permit = json.loads((ROOT / once.PERMIT).read_bytes())
        receipt = json.loads((ROOT / once.RECEIPT).read_bytes())
        self.assertEqual(permit["revision"], "ac4cc9d270f2435d03a917bba6ec1cd42495b1c5")
        self.assertEqual(receipt["reviewed_revision"], permit["revision"])
        self.assertEqual(receipt["config_git_blob_sha"], blob(once.PERMIT))
        self.assertEqual(permit["prepared_scope_blob"], blob(once.SCOPE))
        self.assertEqual(permit["workflow_blob"], blob(once.WORKFLOW))
        self.assertEqual(permit["workflow_blob"], once.WORKFLOW_BLOB)
        self.assertEqual(permit["expires_at_utc"], once.EXPIRY)
        self.assertIs(permit["execution_enabled"], True)
        self.assertEqual(receipt["status"], "OWNER_DISPATCH_ONLY_AFTER_REVIEWED_MAIN_MERGE")
        print("PAPER_ONCE_RELEASE reviewed_revision", permit["revision"], "manual_only")

    def test_checked_in_release_through_the_admission_function(self):
        # PR CI has a synthetic merge and a shallow checkout. Substitute only
        # Git metadata and dispatch context. Read the exact release files.
        revision = "ac4cc9d270f2435d03a917bba6ec1cd42495b1c5"
        fake_head = "a" * 40
        refs = {"HEAD": fake_head, "HEAD^": revision}
        for path in (once.SCOPE, once.WORKFLOW, once.PERMIT):
            refs["HEAD:" + path] = blob(path)

        def diff(root, command, *args):
            self.assertEqual(command, "diff")
            changed = "\n".join(once.RELEASE_FILES) if "HEAD^" in args else ""
            return Mock(stdout=changed)

        env = dict(GITHUB_REPOSITORY=once.REPO, GITHUB_REF=once.MAIN,
                   GITHUB_ACTIONS="true", GITHUB_REF_PROTECTED="true",
                   RUNNER_ENVIRONMENT="github-hosted", GITHUB_EVENT_NAME="workflow_dispatch",
                   GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_NUMBER="1", GITHUB_RUN_ID="111",
                   GITHUB_ACTOR=once.REPO.split("/")[0], GITHUB_SHA=fake_head,
                   GITHUB_WORKFLOW_SHA=fake_head,
                   GITHUB_WORKFLOW_REF=f"{once.REPO}/{once.WORKFLOW}@{once.MAIN}")
        with (patch.dict(os.environ, env, clear=True),
              patch.object(once, "oid", lambda root, name="HEAD": refs[name]),
              patch.object(once, "git", diff)):
            for stage in once.STAGES:
                os.environ["GITHUB_JOB"] = stage
                self.assertEqual(once.authorize(stage).revision, revision)
            refs["HEAD^"] = "b" * 40
            with self.assertRaisesRegex(ValueError, "permit"):
                once.authorize(stage)

    def test_only_owner_dispatch_and_read_only_verification(self):
        workflow = (ROOT / once.WORKFLOW).read_text()
        self.assertEqual(workflow.split("\non:\n")[1].split("permissions:")[0], "  workflow_dispatch:\n")
        for guard in ("github.actor == github.repository_owner", "github.ref == 'refs/heads/main'",
                      "github.run_number == 1", "github.run_attempt == 1", "!github.event.repository.private"):
            self.assertIn(guard, workflow)
        self.assertEqual(workflow.count("contents: write"), 2)
        self.assertEqual(workflow.count("fetch-depth: 2"), 4)
        self.assertNotIn("continue-on-error", workflow)
        for stage, parent in zip(once.STAGES, ("admit", "observe1", "verify1", "[verify1, observe2]"),
                                 strict=True):
            body = workflow.split("\n  " + stage + ":\n")[1]
            block = re.split(r"(?m)^  [a-z0-9]+:$", body, maxsplit=1)[0]
            self.assertIn(f"needs: {parent}", block)
            self.assertIn("run_github_paper_market_once_v0_2.py " + stage, block)
            if stage.startswith("verify"):
                self.assertIn("contents: read", block)
                self.assertNotIn("setup-git", block)
                self.assertIn(f"needs.observe{stage[-1]}.outputs.commit", block)
            if stage.endswith("2"):
                self.assertIn("needs.verify1.outputs.commit", block)
