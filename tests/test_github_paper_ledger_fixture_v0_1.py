"""Exercise the actual fixture CLI against disposable Git remotes in hosted CI."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRANCH = "paper-ledger-fixture-v0-1"
SCRIPT = ROOT / "scripts/run_github_paper_ledger_fixture_v0_1.py"


def git(root, *args, check=True):
    return subprocess.run(["git", "-C", str(root), *args], check=check,
                          capture_output=True, text=True, timeout=30)


class GitHubPaperLedgerFixtureTests(unittest.TestCase):
    def test_fresh_checkout_replay_stale_writer_and_recovery(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            remote = root / "remote.git"
            git(root, "init", "--bare", "--initial-branch=" + BRANCH, str(remote))

            def clone(name):
                path = root / name
                git(root, "clone", str(remote), str(path))
                git(path, "config", "user.name", "Paper fixture")
                git(path, "config", "user.email", "fixture@example.invalid")
                return path

            def tick(path, slot, check=True):
                return subprocess.run(
                    [sys.executable, str(SCRIPT), "--checkout", str(path), "--slot-ms", str(slot)],
                    cwd=ROOT, capture_output=True, text=True, check=check, timeout=45,
                )

            first = clone("first")
            (first / "README.md").write_text("Isolated fixture only\n")
            git(first, "add", "README.md")
            git(first, "commit", "-m", "Fixture genesis branch")
            git(first, "push", "origin", "HEAD:refs/heads/" + BRANCH)
            one = json.loads(tick(first, 900_000).stdout)
            self.assertEqual(one["sequence"], 1)
            self.assertEqual(one["provider_calls"], 0)
            git(first, "push", "origin", "HEAD:refs/heads/" + BRANCH)

            second, stale = clone("second"), clone("stale")
            two = json.loads(tick(second, 1_800_000).stdout)
            self.assertEqual(two["sequence"], 2)
            git(second, "push", "origin", "HEAD:refs/heads/" + BRANCH)
            rival = json.loads(tick(stale, 2_700_000).stdout)
            self.assertEqual(rival["sequence"], 2)
            self.assertNotEqual(git(stale, "push", "origin", "HEAD:refs/heads/" + BRANCH,
                                    check=False).returncode, 0)

            fresh = clone("fresh")
            before = git(fresh, "rev-parse", "HEAD").stdout.strip()
            replay = json.loads(tick(fresh, 1_800_000).stdout)
            self.assertEqual(replay["status"], "FIXTURE_REPLAY_NO_CHANGE")
            self.assertEqual(replay["commit"], before)
            self.assertEqual(before, two["commit"])
            self.assertEqual(git(fresh, "status", "--porcelain").stdout, "")
            self.assertNotEqual(tick(fresh, 900_000, check=False).returncode, 0)
            self.assertEqual(json.loads(tick(fresh, 2_700_000).stdout)["sequence"], 3)
            git(fresh, "push", "origin", "HEAD:refs/heads/" + BRANCH)
            broken = clone("broken")
            head = broken / "ledger/head.json"
            head.unlink()
            git(broken, "add", "-u")
            git(broken, "commit", "-m", "Corrupt fixture head")
            self.assertNotEqual(tick(broken, 3_600_000, check=False).returncode, 0)
            self.assertFalse(head.exists())
