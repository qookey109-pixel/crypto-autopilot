"""Remote-stage acceptance uses a disposable Git server in the hosted runner."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from run_github_paper_remote_pilot_v0_1 import BRANCH, git, remote_head, run_stage  # noqa: E402


class GitHubRemotePilotTests(unittest.TestCase):
    def test_seed_continue_verify_and_one_shot_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            remote = str(root / "remote.git")
            git(root, "init", "--bare", "--initial-branch=" + BRANCH, remote)
            first = run_stage(remote, root / "one", "seed")
            self.assertEqual(first["sequence"], 1)
            self.assertEqual(first["remote_writes"], 1)
            with self.assertRaisesRegex(ValueError, "already exists"):
                run_stage(remote, root / "duplicate", "seed")
            with self.assertRaisesRegex(ValueError, "parent mismatch"):
                run_stage(remote, root / "wrong", "continue", "0" * 40)
            self.assertEqual(remote_head(root, remote), first["commit"])
            second = run_stage(remote, root / "two", "continue", first["commit"])
            self.assertEqual(second["sequence"], 2)
            self.assertEqual(second["remote_writes"], 1)
            result = run_stage(remote, root / "three", "verify", second["commit"])
            self.assertEqual(result["remote_writes"], 0)
            self.assertEqual(result["provider_calls"], 0)
            self.assertEqual(remote_head(root, remote), second["commit"])
