from __future__ import annotations

import gzip
import io
import json
import re
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import run_evidence_archive_v0_1 as archive

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_no_archived_result_v0_1 as once  # noqa: E402

SETTINGS = json.loads((ROOT / archive.CONFIG).read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 25, 18, tzinfo=timezone.utc)


def zipped(files: dict[str, bytes]) -> bytes:
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as output:
        for name, content in files.items():
            output.writestr(name, content)
    return body.getvalue()


def artifact(number: int, run_id: int, name: str, body: bytes, expires: str = "2027-01-01T00:00:00Z") -> dict:
    return {"id": number, "name": name, "digest": "sha256:" + archive.sha256(body), "expired": False,
            "created_at": "2026-12-01T00:00:00Z", "expires_at": expires, "workflow_run": {"id": run_id}}


def workflow_run(run_id: int, **changes: object) -> bytes:
    return json.dumps({"id": run_id, "name": "Test", "path": ".github/workflows/test.yml",
                       "status": "completed", "conclusion": "success",
                       "updated_at": "2026-12-01T00:00:00Z", **changes}).encode()


class GitHub:
    def __init__(self, answers: dict[str, bytes]) -> None:
        self.answers, self.asked = answers, []

    def __call__(self, path: str) -> bytes:
        self.asked.append(path)
        if path not in self.answers:
            raise archive.Gone(path)
        return self.answers[path]


@pytest.fixture
def remote(tmp_path: Path) -> str:
    path = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-q", str(path)], check=True)
    return str(path)


def go(remote: str, work: Path, github: GitHub, artifacts: list[dict], cited: set[int] = frozenset(),
       may_continue=lambda: True) -> dict:
    work.mkdir()
    return archive.run(remote, work, artifacts=artifacts, cited=set(cited), fetch=github,
                       may_continue=may_continue, now=NOW, settings=SETTINGS)


def saved(remote: str, path: str) -> bytes:
    return subprocess.run(["git", "-C", remote, "show", f"{SETTINGS['branch']}:{path}"],
                          check=True, capture_output=True).stdout


def test_reports_and_logs_are_saved_once_and_can_be_checked(remote: str, tmp_path: Path) -> None:
    large = json.dumps(list(range(20000))).encode()
    body = zipped({"report.json": b"{}\n", "more/large.json": large})
    log = zipped({"0_job.txt": b"result: 42\n", "job/1_step.txt": b"result: 42\n"})
    github = GitHub({"actions/runs/1": workflow_run(1), "actions/artifacts/10/zip": body,
                     "actions/runs/2": workflow_run(2), "actions/runs/2/logs": log})
    items = [artifact(10, 1, "strategy-fit-1", body)]
    result = go(remote, tmp_path / "a", github, items, {2})
    assert (result["added"], result["left"], result["problems"]) == (2, 0, [])
    assert saved(remote, "artifacts/1/strategy-fit-1/report.json") == b"{}\n"
    record = json.loads(saved(remote, "runs/1.json"))
    entry = next(f for f in record["artifacts"][0]["files"] if f["path"].endswith(".gz"))
    content = gzip.decompress(saved(remote, entry["path"]))
    assert content == large and archive.sha256(content) == entry["sha256"]
    assert gzip.decompress(saved(remote, "logs/2.log.gz")) == b"===== 0_job.txt\nresult: 42\n"

    github.asked.clear()
    again = go(remote, tmp_path / "b", github, items, {2})
    assert (again["added"], again["commit"], github.asked) == (0, result["commit"], [])


def test_what_expires_first_goes_first_and_the_request_reserve_is_kept(remote: str, tmp_path: Path) -> None:
    body = zipped({"report.json": b"{}"})
    items = [artifact(n, n, f"zec-{n}", body, f"2027-01-{31 - n:02}T00:00:00Z") for n in range(1, 31)]
    github = GitHub({f"actions/artifacts/{n}/zip": body for n in range(1, 31)}
                    | {f"actions/runs/{n}": workflow_run(n) for n in range(1, 31)})
    assert [run_id for run_id, _ in archive.queue(items, {99}, {30}, SETTINGS)] == [*range(29, 0, -1), 99]
    answers = iter([True, False])
    result = go(remote, tmp_path / "a", github, items, may_continue=lambda: next(answers))
    assert (result["added"], result["left"]) == (20, 10)
    assert go(remote, tmp_path / "b", github, items)["added"] == 10


def test_one_bad_run_is_reported_and_does_not_stop_the_others(remote: str, tmp_path: Path) -> None:
    good = zipped({"report.json": b"{}"})
    secret = zipped({"report.json": b"ghp_" + b"a" * 36})
    outside = zipped({"../report.json": b"{}"})
    items = [artifact(1, 1, "zec-1", good), artifact(2, 2, "zec-2", secret), artifact(3, 3, "zec-3", outside),
             artifact(4, 4, "zec-4", good), artifact(5, 5, "zec-5", good), artifact(6, 6, "zec-6", good)]
    github = GitHub({f"actions/runs/{n}": workflow_run(n) for n in range(1, 7)} | {
        "actions/runs/6": workflow_run(6, status="in_progress"),
        "actions/artifacts/1/zip": good, "actions/artifacts/2/zip": secret,
        "actions/artifacts/3/zip": outside, "actions/artifacts/4/zip": good + b"changed"})
    result = go(remote, tmp_path / "a", github, items)
    assert result["added"] == 1
    assert [p.split(":")[0] for p in result["problems"]] == ["run 2", "run 3", "run 4", "run 5"]
    tree = subprocess.run(["git", "-C", remote, "ls-tree", "-r", "--name-only", SETTINGS["branch"]],
                          check=True, capture_output=True, text=True).stdout.split()
    assert tree == ["README.md", "artifacts/1/zec-1/report.json", "runs/1.json"]


def test_cited_runs_keep_their_record_when_the_log_or_the_run_is_gone(remote: str, tmp_path: Path) -> None:
    github = GitHub({"actions/runs/1": workflow_run(1, updated_at="2026-08-18T00:00:00Z"),
                     "actions/runs/2": workflow_run(2, path=".github/workflows/ci.yml"),
                     "actions/runs/3": workflow_run(3)})
    result = go(remote, tmp_path / "a", github, [], {1, 2, 3, 4})
    assert (result["added"], result["problems"]) == (4, [])
    assert not {"actions/runs/1/logs", "actions/runs/2/logs"} & set(github.asked)
    assert json.loads(saved(remote, "runs/1.json"))["log"] is None
    assert "log" not in json.loads(saved(remote, "runs/2.json"))
    assert json.loads(saved(remote, "runs/3.json"))["log"] is None
    assert json.loads(saved(remote, "runs/4.json"))["record"] == "GONE_BEFORE_ARCHIVING"


def test_a_saved_file_can_not_be_changed(remote: str, tmp_path: Path) -> None:
    body = zipped({"report.json": b"{}"})
    github = GitHub({"actions/runs/1": workflow_run(1), "actions/artifacts/1/zip": body})
    result = go(remote, tmp_path / "a", github, [artifact(1, 1, "zec-1", body)])
    root = tmp_path / "copy"
    parent = archive.open_branch(remote, SETTINGS["branch"], root)
    (root / "runs/1.json").write_text("{}")
    with pytest.raises(ValueError, match="append-only"):
        archive.publish(root, remote, SETTINGS["branch"], parent, 10**6, "Change")
    assert archive.remote_head(remote, "refs/heads/" + SETTINGS["branch"]) == result["commit"]


def test_citations_are_found_in_links_and_receipts(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/a.md").write_text("[run](https://github.com/a/b/actions/runs/36931736281/artifacts/1)")
    (tmp_path / "docs/b.json").write_text('{"workflow_run_id": "35054729471", "run_id": 34918219864}')
    (tmp_path / "README.md").write_text("actions/runs/32108454930")
    assert archive.cited_runs(tmp_path, SETTINGS["cited_in"]) == {
        36931736281, 35054729471, 34918219864, 32108454930}


def test_every_uploaded_artifact_has_a_decision() -> None:
    groups = [SETTINGS["keep_artifacts"], SETTINGS["keep_artifacts_when_cited"], [*SETTINGS["skip_artifacts"]]]
    names = []
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        uploads = re.findall(r"uses: actions/upload-artifact@.*\n\s+with:\n(?:\s+#.*\n)*\s+name: (\S+)", text)
        assert len(uploads) == text.count("uses: actions/upload-artifact@"), path.name
        names += uploads
    assert names
    for name in names:
        matches = [prefix for group in groups for prefix in group if name.startswith(prefix)]
        assert len(matches) == 1, f"{name}: choose keep or skip in {archive.CONFIG}"


def test_workflow_only_adds_to_its_own_branch() -> None:
    text = (ROOT / ".github/workflows/evidence-archive-v0-1.yml").read_text(encoding="utf-8")
    assert "schedule:" not in text and "secrets." not in text
    assert "actions: read" in text and "actions: write" not in text
    title = (ROOT / ".github/workflows/resource-hub-supply-chain-v0-2.yml").read_text(encoding="utf-8")
    assert f'workflows: ["{title.splitlines()[0].removeprefix("name: ")}"]' in text
    receipt = json.loads((ROOT / SETTINGS["authority_receipt"]).read_text(encoding="utf-8"))
    assert receipt["config"] == archive.CONFIG and receipt["monthly_budget_usd"] == 0


ONCE = ("trend-family-evaluation-v0-1.yml", "strategy-fit-v0-1.yml", "forecast-history-trial-v0-1.yml")


def test_an_archived_success_blocks_a_second_try(remote: str, tmp_path: Path) -> None:
    path = f".github/workflows/{ONCE[0]}"
    github = GitHub({"actions/runs/1": workflow_run(1, path=path, display_title="Family evaluation a"),
                     "actions/runs/2": workflow_run(2, path=path, display_title="Family evaluation b",
                                                    conclusion="failure")})
    go(remote, tmp_path / "a", github, [], {1, 2, 3})

    def check(title: str) -> int:
        return once.main(["--workflow", ONCE[0], "--title", title], remote)

    assert check("Family evaluation a") == 1
    # A run that stopped before a result may be started again.
    assert check("Family evaluation b") == 0
    assert once.main(["--workflow", ONCE[0]], remote) == 1
    with pytest.raises(ValueError, match="can not be trusted"):
        once.main(["--workflow", ONCE[1]], remote)


def test_an_unreadable_archive_blocks_the_run(remote: str, tmp_path: Path) -> None:
    for place in (remote, str(tmp_path / "missing")):
        with pytest.raises(subprocess.CalledProcessError):
            once.main(["--workflow", ONCE[0]], place)


def test_every_test_that_may_run_once_asks_both_lists() -> None:
    found = []
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        if "Stop if a result already exists" in text:
            found.append(path.name)
            step = text.split("Stop if a result already exists")[1].split("      - name:")[0]
            assert 'test "$prior" = "0"' in step
            assert f"check_no_archived_result_v0_1.py --workflow {path.name}" in step
            assert "|| " not in step and "continue-on-error" not in step
            uploads = re.findall(r"          name: (\S+)", text)
            assert uploads and all(name.startswith(tuple(SETTINGS["keep_artifacts"])) for name in uploads)
    assert sorted(ONCE) == found
