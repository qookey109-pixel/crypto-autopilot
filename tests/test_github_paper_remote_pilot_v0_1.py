"""Remote-stage acceptance uses a disposable Git server in the hosted runner."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from run_github_paper_ledger_fixture_v0_1 import advance  # noqa: E402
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
            reader = root / "three"
            with patch("run_github_paper_remote_pilot_v0_1.advance") as writer:
                result = run_stage(remote, reader, "verify", second["commit"])
                writer.assert_not_called()
            self.assertEqual(result["status"], "FIXTURE_REPLAY_NO_CHANGE")
            self.assert_unchanged(remote, reader, second["commit"])
            self.assertEqual(result["remote_writes"], 0)
            self.assertEqual(result["provider_calls"], 0)

    def assert_unchanged(self, remote, work, expected):
        self.assertEqual(remote_head(work.parent, remote), expected, "remote moved")
        tip = git(work, "rev-parse", "HEAD").stdout.strip()
        self.assertEqual(tip, expected, "unexpected commit in checkout")
        self.assertEqual(git(work, "status", "--porcelain", "--untracked-files=all").stdout, "")

    def test_identical_seed_push_cannot_claim_the_winners_write(self):
        self._check_push_outcome("seed")

    def test_identical_continuation_requires_independent_readback(self):
        self._check_push_outcome("continue")

    def test_lost_continuation_ack_does_not_retry_a_durable_write(self):
        self._check_push_outcome("continue", lose_ack=True)

    def _check_push_outcome(self, stage, *, lose_ack=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            remote = str(root / "remote.git")
            git(root, "init", "--bare", "--initial-branch=" + BRANCH, remote)
            first = None
            if stage == "continue":
                first = run_stage(remote, root / "one", "seed")["commit"]
            writer = root / "writer"
            attempts = []

            def race(work, command, *args, **kwargs):
                if command != "push":
                    return git(work, command, *args, **kwargs)
                attempts.append(git(work, "rev-parse", "HEAD").stdout.strip())
                self.assertEqual(len(attempts), 1, "unexpected retry")
                self.assertEqual(remote_head(root, remote), first)
                if not lose_ack:
                    # The competing sender wins after the final ref check with identical bytes.
                    git(work, "push", remote, "HEAD:refs/heads/" + BRANCH)
                    self.assertEqual(remote_head(root, remote), attempts[0])
                result = git(work, command, *args, **kwargs)
                self.assertEqual(result.returncode, 0)
                if lose_ack:
                    raise TimeoutError("lost fixture acknowledgement")
                return result

            with patch("run_github_paper_remote_pilot_v0_1.git", race):
                try:
                    result = run_stage(remote, writer, stage, first)
                    outcome = f"claimed_{result['remote_writes']}"
                except TimeoutError as error:
                    self.assertEqual(str(error), "lost fixture acknowledgement")
                    outcome = "unknown"
                except ValueError as error:
                    self.assertIn("Push did not update", str(error))
                    outcome = "rejected"

            tip, = attempts
            self.assert_unchanged(remote, writer, tip)
            reader = root / "reader"
            with patch("run_github_paper_remote_pilot_v0_1.advance") as advance_spy:
                if stage == "seed":
                    with self.assertRaisesRegex(ValueError, "existing fixture slot"):
                        run_stage(remote, reader, "verify", tip)
                else:
                    proof = run_stage(remote, reader, "verify", tip)
                    self.assertEqual(proof["status"], "FIXTURE_REPLAY_NO_CHANGE")
                    self.assertEqual((proof["sequence"], proof["commit"]), (2, tip))
                    self.assertEqual((proof["remote_writes"], proof["provider_calls"]), (0, 0))
                advance_spy.assert_not_called()
            self.assert_unchanged(remote, reader, tip)
            print(f"PAPER_PUSH_SYNTHETIC_ONLY {stage=} {lose_ack=} {outcome=} "
                  f"attempts={len(attempts)} tip_preserved=True")
            self.assertEqual(outcome, "unknown" if lose_ack else "rejected")

    def test_verify_cannot_complete_first_slot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            remote = str(root / "remote.git")
            git(root, "init", "--bare", "--initial-branch=" + BRANCH, remote)
            first = run_stage(remote, root / "one", "seed")
            reader = root / "reader"
            with self.assertRaisesRegex(ValueError, "existing fixture slot"):
                run_stage(remote, reader, "verify", first["commit"])
            self.assert_unchanged(remote, reader, first["commit"])
            self.assertEqual(json.loads((reader / "ledger/head.json").read_text())["sequence"], 1)

    def test_missing_ledger_and_off_schedule_predecessor_fail_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            remote = str(root / "remote.git")
            git(root, "init", "--bare", "--initial-branch=" + BRANCH, remote)
            writer = root / "writer"
            git(root, "init", "--initial-branch=" + BRANCH, str(writer))
            git(writer, "config", "user.name", "Paper fixture")
            git(writer, "config", "user.email", "fixture@example.invalid")
            git(writer, "commit", "--allow-empty", "-m", "Interrupted before first slot")
            git(writer, "push", remote, "HEAD:refs/heads/" + BRANCH)
            empty = remote_head(root, remote)
            for stage in ("continue", "verify"):
                with self.subTest(stage=stage):
                    work = root / stage
                    with self.assertRaises(ValueError):
                        run_stage(remote, work, stage, empty)
                    self.assert_unchanged(remote, work, empty)
                    self.assertFalse((work / "ledger").exists())

            # A first step at the second slot has the wrong predecessor time.
            wrong = advance(writer, 1_800_000)
            git(writer, "push", remote, "HEAD:refs/heads/" + BRANCH)
            resume = root / "resume"
            with self.assertRaisesRegex(ValueError, "predecessor"):
                run_stage(remote, resume, "continue", wrong["commit"])
            self.assert_unchanged(remote, resume, wrong["commit"])
            wrong_reader = root / "wrong-reader"
            with self.assertRaisesRegex(ValueError, "Independent replay mismatch"):
                run_stage(remote, wrong_reader, "verify", wrong["commit"])
            self.assert_unchanged(remote, wrong_reader, wrong["commit"])

    def test_matching_tip_cannot_hide_changed_claim_time(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            remote = str(root / "remote.git")
            git(root, "init", "--bare", "--initial-branch=" + BRANCH, remote)
            first = run_stage(remote, root / "one", "seed")
            writer = root / "two"
            run_stage(remote, writer, "continue", first["commit"])
            claims = (writer / "ledger/objects/live-run-claim").glob("*.json")
            prior = next(p for p in claims if json.loads(p.read_bytes())["sequence"] == 1)
            data = json.loads(prior.read_bytes())
            data["tick_time_ms"] += 1
            prior.write_text(json.dumps(data))
            git(writer, "commit", "-am", "Synthetic earlier claim drift")
            git(writer, "push", remote, "HEAD:refs/heads/" + BRANCH)
            expected = remote_head(root, remote)
            reader = root / "reader"
            with self.assertRaisesRegex(ValueError, "slot_claim_evidence_mismatch"):
                run_stage(remote, reader, "verify", expected)
            self.assert_unchanged(remote, reader, expected)
