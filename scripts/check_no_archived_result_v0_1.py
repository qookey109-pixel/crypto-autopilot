#!/usr/bin/env python3
"""Stop when the permanent archive already holds a result of this test.

GitHub deletes old runs, so its own list alone would one day allow a second try on used data.
An archive that can not be read also stops the run.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from run_evidence_archive_v0_1 import CONFIG, REMOTE, ROOT, require


def earlier_results(remote: str, workflow: str, title: str | None) -> list[int]:
    branch = json.loads((ROOT / CONFIG).read_text(encoding="utf-8"))["branch"]
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "archive"
        subprocess.run(["git", "clone", "--quiet", "--depth", "1", "--single-branch", "--branch", branch,
                        remote, str(target)], check=True, timeout=300)
        records = [json.loads(path.read_text(encoding="utf-8")) for path in target.glob("runs/*.json")]
    # A run that was deleted before it was archived has no workflow and can not match.
    runs = [r for r in records if (r.get("path") or "").split("@")[0] == f".github/workflows/{workflow}"]
    require(runs, "The archive holds no run of this workflow, so it can not be trusted")
    return sorted(r["id"] for r in runs
                  if r["conclusion"] == "success" and title in (None, r["display_title"]))


def main(arguments: list[str] | None = None, remote: str = REMOTE) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow", required=True)
    parser.add_argument("--title", help="only runs with this title count")
    options = parser.parse_args(arguments)
    found = earlier_results(remote, options.workflow, options.title)
    if found:
        print(f"::error::The archive already holds a result: run {found[0]}")
        return 1
    print("The archive holds no earlier result.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
