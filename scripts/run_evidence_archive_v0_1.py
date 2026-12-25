#!/usr/bin/env python3
"""Copy results that GitHub will delete to an append-only branch.

A run is archived once, after it has ended: its metadata in ``runs/<id>.json``, the files
of its artifacts under ``artifacts/<id>/`` and, when a cited run left no artifact, its log
in ``logs/<id>.log.gz``. What expires first goes first. Nothing here changes a result.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import zipfile
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "config/evidence_archive_v0_1.json"
REPO = "qookey109-pixel/crypto-autopilot"
REMOTE = f"https://github.com/{REPO}.git"
README = ("Copies of run results that GitHub deletes. Append-only.\n\n"
          "See docs/EVIDENCE_ARCHIVE_V0_1.md on main.\n")
CITATION = re.compile(r'actions/runs/(\d+)|"(?:workflow_|github_)?run_id"\s*:\s*"?(\d{9,})')
PATHS = re.compile(r"README\.md|runs/\d+\.json|artifacts/\d+/.+|logs/\d+\.log\.gz")
SECRET = re.compile(rb"gh[opsur]_[A-Za-z0-9]{36}|github_pat_\w{60}|AKIA[0-9A-Z]{16}|"
                    rb"-----BEGIN [A-Z ]*PRIVATE KEY-----")
KEPT_FIELDS = ("id", "name", "display_title", "path", "event", "head_branch", "head_sha", "run_number",
               "run_attempt", "status", "conclusion", "created_at", "run_started_at", "updated_at",
               "html_url")

Fetch = Callable[[str], bytes]


class Gone(Exception):
    """GitHub no longer has it."""


def require(ok: object, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def dump(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def sha256(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def when(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def cited_runs(root: Path, places: Iterable[str]) -> set[int]:
    found = set()
    for place in places:
        paths = root.glob(place) if "*" in place else (root / place).rglob("*")
        for path in paths:
            if path.suffix in {".md", ".json"}:
                for match in CITATION.finditer(path.read_text(encoding="utf-8")):
                    found.add(int(match[1] or match[2]))
    return found


def is_wanted(name: str, cited: bool, settings: Mapping[str, Any]) -> bool:
    prefixes = settings["keep_artifacts"] + (settings["keep_artifacts_when_cited"] if cited else [])
    return name.startswith(tuple(prefixes))


def queue(artifacts: Iterable[Mapping[str, Any]], cited: set[int], done: set[int],
          settings: Mapping[str, Any]) -> list[tuple[int, list[Mapping[str, Any]]]]:
    """Runs to archive. First those with files, by expiry, then the ones that are only cited."""

    files: dict[int, list[Mapping[str, Any]]] = {}
    for item in artifacts:
        run_id = item["workflow_run"]["id"]
        if (run_id not in done and not item["expired"]
                and is_wanted(item["name"], run_id in cited, settings)):
            files.setdefault(run_id, []).append(item)
    first = sorted(files, key=lambda run_id: (min(a["expires_at"] for a in files[run_id]), run_id))
    # Newer cited runs still have a log, so they go before those that lost it.
    rest = sorted(cited - done - set(files), reverse=True)
    return [(run_id, files.get(run_id, [])) for run_id in (*first, *rest)]


def unpack(body: bytes, limit: int) -> dict[str, bytes]:
    output = {}
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        entries = [entry for entry in archive.infolist() if not entry.is_dir()]
        require(sum(entry.file_size for entry in entries) <= limit, "Too large for the archive")
        for entry in entries:
            path = PurePosixPath(entry.filename)
            require(not path.is_absolute() and ".." not in path.parts and "\\" not in entry.filename
                    and ".git" not in path.parts, "Unsafe path in an artifact")
            output[str(path)] = archive.read(entry)
    return output


def stored(path: str, body: bytes, limits: Mapping[str, int]) -> tuple[str, bytes]:
    if len(body) <= limits["compress_above_bytes"]:
        return path, body
    return path + ".gz", gzip.compress(body, mtime=0)


def archive_run(run_id: int, artifacts: Iterable[Mapping[str, Any]], fetch: Fetch, now: datetime,
                settings: Mapping[str, Any]) -> dict[str, bytes]:
    """Every file of one run, or none when a part of it can not be read."""

    limits = settings["limits"]
    try:
        run = json.loads(fetch(f"actions/runs/{run_id}"))
    except Gone:
        return {f"runs/{run_id}.json": dump({"id": run_id, "record": "GONE_BEFORE_ARCHIVING"})}
    if run["status"] != "completed":
        return {}
    files, kept = {}, []
    for item in artifacts:
        body = fetch(f"actions/artifacts/{item['id']}/zip")
        if item.get("digest"):
            require(item["digest"] == "sha256:" + sha256(body), "Artifact differs from its digest")
        contents = []
        for name, content in unpack(body, limits["max_file_bytes"]).items():
            path, saved = stored(f"artifacts/{run_id}/{item['name']}/{name}", content, limits)
            files[path] = saved
            contents.append({"path": path, "bytes": len(content), "sha256": sha256(content)})
            require(not SECRET.search(content), "Possible secret in an artifact")
        kept.append({k: item.get(k) for k in ("id", "name", "digest", "created_at", "expires_at")}
                    | {"files": contents})
    record = {k: run.get(k) for k in KEPT_FIELDS} | {
        "archived_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "artifacts": kept}
    if not kept and Path(run["path"].split("@")[0]).name not in settings["no_log_for"]:
        record["log"] = None
        if now - when(run["updated_at"]) < timedelta(days=limits["log_retention_days"]):
            try:
                parts = unpack(fetch(f"actions/runs/{run_id}/logs"), limits["max_file_bytes"])
                # The top level holds one file per job. The folders repeat it step by step.
                body = b"".join(f"===== {name}\n".encode() + parts[name]
                                for name in sorted(parts) if "/" not in name)
                require(not SECRET.search(body), "Possible secret in a log")
                path = f"logs/{run_id}.log.gz"
                files[path] = gzip.compress(body, mtime=0)
                record["log"] = {"path": path, "bytes": len(body), "sha256": sha256(body)}
            except Gone:
                pass
    files[f"runs/{run_id}.json"] = dump(record)
    return files


def git(root: Path, *arguments: str, check: bool = True) -> str:
    return subprocess.run(["git", "-C", str(root), *arguments], check=check, capture_output=True,
                          text=True, timeout=600).stdout


def remote_head(remote: str, ref: str) -> str | None:
    fields = git(ROOT, "ls-remote", remote, ref).split()
    return fields[0] if fields else None


def open_branch(remote: str, branch: str, target: Path) -> str | None:
    parent = remote_head(remote, "refs/heads/" + branch)
    if parent is None:
        git(ROOT, "init", "--initial-branch=" + branch, str(target))
        (target / "README.md").write_text(README, encoding="utf-8")
    else:
        git(ROOT, "clone", "--depth", "1", "--single-branch", "--branch", branch, remote, str(target))
        require(git(target, "rev-parse", "HEAD").strip() == parent, "Branch moved")
    git(target, "config", "user.name", "Evidence archive")
    git(target, "config", "user.email", "evidence-archive@users.noreply.github.com")
    return parent


def publish(root: Path, remote: str, branch: str, parent: str | None, limit: int, message: str) -> str:
    ref = "refs/heads/" + branch
    # An artifact may hold a .gitignore or a name that git ignores.
    git(root, "add", "--force", "--", ".")
    git(root, "commit", "-m", message)
    rows = [row.split("\t") for row in git(
        root, "-c", "core.quotePath=false", "diff-tree", "--root", "-r", "--no-commit-id",
        "--name-status", "--no-renames", "HEAD").splitlines()]
    require(rows and all(row[0] == "A" and PATHS.fullmatch(row[1]) for row in rows),
            "The archive is append-only")
    size = sum(path.stat().st_size for path in root.rglob("*")
               if path.is_file() and ".git" not in path.relative_to(root).parts)
    require(size <= limit, "Archive size cap reached")
    commit = git(root, "rev-parse", "HEAD").strip()
    # Without force, a push fails when another writer was first.
    git(root, "push", remote, "HEAD:" + ref)
    require(remote_head(remote, ref) == commit, "Unconfirmed archive write")
    return commit


def run(remote: str, work: Path, *, artifacts: Iterable[Mapping[str, Any]], cited: set[int],
        fetch: Fetch, may_continue: Callable[[], bool], now: datetime,
        settings: Mapping[str, Any]) -> dict[str, Any]:
    root = work / "archive"
    parent = open_branch(remote, settings["branch"], root)
    done = {int(path.stem) for path in root.glob("runs/*.json")}
    waiting = queue(artifacts, cited, done, settings)
    added, problems, tried = [], [], 0
    for run_id, items in waiting[:settings["limits"]["max_runs_per_job"]]:
        if tried % 20 == 0 and not may_continue():
            break
        tried += 1
        try:
            files = archive_run(run_id, items, fetch, now, settings)
        except (Gone, ValueError, KeyError, OSError, zipfile.BadZipFile,
                subprocess.SubprocessError) as error:
            problems.append(f"run {run_id}: {type(error).__name__}: {error}")
            continue
        for path, body in files.items():
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                output.write(body)
        if files:
            added.append(run_id)
    commit = parent
    if added:
        commit = publish(root, remote, settings["branch"], parent,
                         settings["limits"]["max_tracked_bytes"], f"Archive {len(added)} runs")
    return {"commit": commit, "added": len(added), "left": len(waiting) - tried, "problems": problems}


def fetch_from_github(path: str) -> bytes:
    result = subprocess.run(["gh", "api", f"repos/{REPO}/{path}"], capture_output=True, timeout=120)
    if result.returncode:
        reason = result.stderr.decode(errors="replace").strip()
        if "HTTP 404" in reason or "HTTP 410" in reason:
            raise Gone(path)
        raise OSError(reason[-300:])
    return result.stdout


def hosted_artifacts() -> list[dict[str, Any]]:
    output: dict[int, dict[str, Any]] = {}
    for page in range(1, 301):
        rows = json.loads(fetch_from_github(f"actions/artifacts?per_page=100&page={page}"))["artifacts"]
        output |= {row["id"]: row for row in rows}
        if len(rows) < 100:
            return list(output.values())
    raise ValueError("More artifacts than this can list")


def requests_left() -> int:
    body = subprocess.run(["gh", "api", "rate_limit"], check=True, capture_output=True, timeout=60).stdout
    return json.loads(body)["resources"]["core"]["remaining"]


def main() -> int:
    fixed = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": REPO, "GITHUB_REF": "refs/heads/main"}
    require(all(os.environ.get(k) == v for k, v in fixed.items()), "Hosted main only")
    settings = json.loads((ROOT / CONFIG).read_text(encoding="utf-8"))
    reserve = settings["limits"]["keep_free_api_requests"]
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as folder:
        result = run(REMOTE, Path(folder).resolve(), artifacts=hosted_artifacts(),
                     cited=cited_runs(ROOT, settings["cited_in"]), fetch=fetch_from_github,
                     may_continue=lambda: requests_left() > reserve,
                     now=datetime.now(timezone.utc), settings=settings)
    print(dump(result).decode(), end="")
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as output:
        output.write(f"### 結果保存\n\n- 新增：{result['added']}\n- 下次再存：{result['left']}\n"
                     + "".join(f"- 未處理：{problem}\n" for problem in result["problems"]))
    for problem in result["problems"]:
        print("::warning::" + problem.replace("\n", " "))
    return int(bool(result["problems"]))


if __name__ == "__main__":
    raise SystemExit(main())
