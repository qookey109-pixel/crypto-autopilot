"""Bounded GitHub-only synthetic remote pilot; no market or Cloudflare access."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

from run_github_paper_ledger_fixture_v0_1 import BRANCH, SLOT_MS, advance, verify_replay

REPO = "qookey109-pixel/crypto-autopilot"
REMOTE = "https://github.com/" + REPO + ".git"
REF = "refs/heads/" + BRANCH
MAX_BYTES = 1_048_576
SHA = re.compile(r"[0-9a-f]{40}")


def git(root, *args, check=True):
    return subprocess.run(
        ["git", "-C", str(root), *args], check=check, capture_output=True,
        text=True, timeout=45,
    )


def remote_head(root, remote):
    result = git(root, "ls-remote", "--exit-code", remote, REF, check=False)
    if result.returncode == 2 and not result.stdout:
        return None
    parts = result.stdout.strip().split()
    if (result.returncode or len(parts) != 2 or parts[1] != REF
            or not SHA.fullmatch(parts[0])):
        raise ValueError("Remote ref not verified")
    return parts[0]


def assert_bounded(root):
    entries = git(root, "ls-files", "-z").stdout.split("\0")
    total = 0
    for name in filter(None, entries):
        path = root / name
        if (name != "README.md" and not name.startswith("ledger/")) or path.is_symlink():
            raise ValueError("Unexpected pilot file")
        total += path.stat().st_size
    if total > MAX_BYTES:
        raise ValueError("Pilot size limit")


def check_paper_push(output: str, *, ref: str, creating: bool) -> None:
    # A second sender of the same commit gets exit code 0 and the same remote SHA.
    # Porcelain marks that no-op with '='. Preserve the space that means fast-forward.
    rows = [line.split("\t") for line in output.splitlines() if "\t" in line]
    if len(rows) != 1 or len(rows[0]) != 3:
        raise ValueError("Missing or ambiguous push status")
    flag, mapping, summary = rows[0]
    if (flag != ("*" if creating else " ")
            or mapping not in {"HEAD:" + ref, ref + ":" + ref}
            or not summary.strip()):
        raise ValueError("Push did not update the expected Paper ref. No retry")


def run_stage(remote, work, stage, expected=None):
    if stage not in ("seed", "continue", "verify"):
        raise ValueError("Unknown pilot stage")
    if work.exists():
        raise ValueError("Expected fresh workspace")
    parent = work.parent
    before = remote_head(parent, remote)
    if stage == "seed":
        if before is not None or expected is not None:
            raise ValueError("Pilot branch already exists; no retry or reset")
        git(parent, "init", "--initial-branch=" + BRANCH, str(work))
    else:
        if not isinstance(expected, str) or not SHA.fullmatch(expected) or before != expected:
            raise ValueError("Remote parent mismatch")
        git(parent, "clone", "--single-branch", "--branch", BRANCH, remote, str(work))
        if git(work, "rev-parse", "HEAD").stdout.strip() != expected:
            raise ValueError("Clone did not recover expected commit")
        assert_bounded(work)

    if stage == "verify":
        result = verify_replay(work, 2 * SLOT_MS)
        if (result["status"] != "FIXTURE_REPLAY_NO_CHANGE"
                or result["sequence"] != 2 or result["commit"] != expected
                or remote_head(parent, remote) != expected
                or git(work, "status", "--porcelain").stdout):
            raise ValueError("Independent replay mismatch")
        return {**result, "stage": stage, "remote_writes": 0}

    git(work, "config", "user.name", "GitHub Paper fixture")
    git(work, "config", "user.email", "github-paper-fixture@users.noreply.github.com")
    if stage == "seed":
        (work / "README.md").write_text("Synthetic virtual Paper fixture only; no market trades.\n")
        git(work, "add", "README.md")
        git(work, "commit", "-m", "Initialize isolated Paper pilot branch")
        result = advance(work, SLOT_MS)
    else:
        result = advance(work, 2 * SLOT_MS, expected_previous=(1, SLOT_MS))
    assert_bounded(work)
    sequence = 1 if stage == "seed" else 2
    if (result["sequence"] != sequence
            or result["status"] != "FIXTURE_COMMITTED_LOCALLY"
            or remote_head(parent, remote) != before):
        raise ValueError("Concurrent change or unexpected fixture result")
    # Only the fixed branch, no force, one attempt. An ambiguous push is not retried.
    pushed = git(work, "push", "--porcelain", remote, "HEAD:" + REF)
    check_paper_push(pushed.stdout, ref=REF, creating=stage == "seed")
    if remote_head(parent, remote) != result["commit"]:
        raise ValueError("Remote write readback mismatch")
    return {**result, "stage": stage, "remote_writes": 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("seed", "continue", "verify"), required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--expected")
    args = parser.parse_args()
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("GITHUB_REPOSITORY") != REPO
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
            or os.environ.get("GITHUB_RUN_ATTEMPT") != "1"):
        raise ValueError("Protected main manual first attempt only")
    result = run_stage(REMOTE, args.work.resolve(), args.stage, args.expected)
    print(json.dumps(result, sort_keys=True))
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write("commit=" + result["commit"] + "\n")


if __name__ == "__main__":
    main()
