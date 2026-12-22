#!/usr/bin/env python3
"""Fail closed before a queued Pages artifact can replace newer main content."""

from __future__ import annotations

import argparse
import json
import os
import re
from fnmatch import fnmatch
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


SHA = re.compile(r"[0-9a-f]{40}\Z")
CONTENT_HASH = re.compile(r"[0-9a-f]{64}\Z")
WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/dashboard-github-pages.yml"
COMPARE_FILE_LIMIT = 300
PUBLISHED_HASH_URL = (
    "https://qookey109-pixel.github.io/crypto-autopilot/data/content-hash.txt"
)


def site_paths(workflow: str) -> list[str]:
    """Paths whose change on main starts a new Pages run."""
    push = workflow.split("\n  push:\n", 1)[1].split("\n  pull_request:\n", 1)[0]
    paths = re.findall(r'^      - "([^"]+)"$', push.split("    paths:\n", 1)[1], re.MULTILINE)
    if not paths:
        raise ValueError("no push paths in the Pages workflow")
    return paths


def newer_run_expected(comparison: dict[str, object], paths: list[str]) -> bool:
    """True when main holds a newer site change, which has its own run.

    Commits that leave the site alone start no run, so waiting for one would
    leave the site on its old version.
    """
    files = comparison.get("files")
    if comparison.get("status") != "ahead" or not isinstance(files, list):
        return True
    if len(files) >= COMPARE_FILE_LIMIT:
        return True
    names = {file.get(key) for file in files for key in ("filename", "previous_filename")} - {None}
    return any(fnmatch(name, path) for name in names for path in paths)


def deployment_decision(
    *,
    expected_sha: str,
    current_main_sha: str,
    content_hash: str,
    published_hash: str,
    newer_site_change: bool = True,
) -> str:
    if not SHA.fullmatch(expected_sha) or not SHA.fullmatch(current_main_sha):
        raise ValueError("invalid main commit SHA")
    if not CONTENT_HASH.fullmatch(content_hash):
        raise ValueError("invalid dashboard content hash")
    if expected_sha != current_main_sha and newer_site_change:
        return "STALE_MAIN"
    if content_hash == published_hash:
        return "UNCHANGED_CONTENT"
    return "DEPLOY"


def read_repository(repository: str, token: str, path: str) -> dict[str, object]:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("invalid GitHub repository")
    if not token:
        raise ValueError("missing GitHub token")
    request = Request(
        f"https://api.github.com/repos/{repository}/{path}",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "qookey-dashboard-deploy-guard",
        },
    )
    with urlopen(request, timeout=10) as response:
        return json.load(response)


def read_published_hash() -> str:
    request = Request(
        PUBLISHED_HASH_URL,
        headers={"User-Agent": "qookey-dashboard-deploy-guard"},
    )
    try:
        with urlopen(request, timeout=10) as response:
            return response.read(256).decode("ascii").strip()
    except HTTPError as exc:
        if exc.code == 404:
            return ""
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--expected-sha", required=True)
    parser.add_argument("--content-hash", required=True)
    parser.add_argument("--github-output", type=Path, required=True)
    args = parser.parse_args()
    token = os.environ.get("GITHUB_TOKEN", "")
    main_ref = read_repository(args.repository, token, "git/ref/heads/main")
    current_main_sha = str(main_ref["object"]["sha"])
    newer_site_change = current_main_sha != args.expected_sha and newer_run_expected(
        read_repository(
            args.repository, token, f"compare/{args.expected_sha}...{current_main_sha}"
        ),
        site_paths(WORKFLOW.read_text(encoding="utf-8")),
    )
    # A stale artifact needs no Pages request; a current artifact needs one
    # final comparison because another run may have deployed while it waited.
    published_hash = "" if newer_site_change else read_published_hash()
    decision = deployment_decision(
        expected_sha=args.expected_sha,
        current_main_sha=current_main_sha,
        content_hash=args.content_hash,
        published_hash=published_hash,
        newer_site_change=newer_site_change,
    )
    with args.github_output.open("a", encoding="utf-8") as output:
        output.write(f"deploy_required={str(decision == 'DEPLOY').lower()}\n")
        output.write(f"decision={decision}\n")
    print(f"Dashboard deployment decision: {decision}")


if __name__ == "__main__":
    main()
