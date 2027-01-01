#!/usr/bin/env python3
"""Record why finished results failed, on an append-only branch.

Each run catches up on every finished evaluation that has no record yet and then
looks at the simulated account. The original report is stored unchanged next to
its explanation. Nothing here reads market data or changes a strategy.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from build_paper_account_projection import read_chain
from run_github_paper_continuous_v0_1 import ledger
from run_github_paper_remote_pilot_v0_1 import REMOTE, REPO, SHA, check_paper_push, git
from run_trend_family_evaluation_v0_1 import load_plan

from crypto_autopilot.lineage import sha256_bytes
from crypto_autopilot.paper.cloud_candidate_adapter_v0_1 import validate_strategy_registry
from crypto_autopilot.paper.run_store_v0_1 import LocalPaperRunStore
from crypto_autopilot.paper.strategy_ledgers_v0_1 import ledger_names, open_ledger
from crypto_autopilot.research import strategy_feedback_v0_1 as feedback

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "config/strategy_feedback_v0_1.json"
REGISTRY = "config/paper_strategy_registry_v0_2.json"
PAPER_WORKFLOW = "GitHub Paper continuous account V0.1"
README = "Research feedback records. Append-only. No strategy, order or account is changed here.\n"
PATHS = re.compile(r"README\.md|(evidence|feedback|closed|proposals)/[a-z0-9_-]+\.json")
ERRORS = (ValueError, KeyError, TypeError, RuntimeError, OSError, subprocess.SubprocessError)


@dataclass(frozen=True, slots=True)
class Evaluation:
    run_id: str
    main_sha: str


Download = Callable[[Evaluation], bytes | None]
ReadAt = Callable[[str], Callable[[str], dict[str, Any]]]


def require(ok: object, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def load(path: str) -> dict[str, Any]:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def remote_head(remote: str, ref: str) -> str | None:
    result = git(ROOT, "ls-remote", "--exit-code", remote, ref, check=False)
    if result.returncode == 2 and not result.stdout:
        return None
    fields = result.stdout.split()
    require(result.returncode == 0 and len(fields) == 2 and SHA.fullmatch(fields[0]),
            "Feedback ref not verified")
    return fields[0]


def read_records(root: Path) -> list[dict[str, Any]]:
    """Every record, oldest first. Each kind has its own number that only grows."""

    records = [json.loads(p.read_text(encoding="utf-8")) for p in root.glob("feedback/*.json")]
    require(all(r["schema"] == feedback.RECORD for r in records), "Unexpected feedback record")
    return sorted(records, key=lambda r: (
        r["source"]["kind"], int(next(r["source"][k] for k in ("run_id", "slot", "days")
                                      if k in r["source"])),
        feedback.label(r) if "family" in r else ""))


def file_name(item: Evaluation, record: Mapping[str, Any]) -> str:
    return f"{item.run_id}-{re.sub('[/:]', '-', feedback.label(record).lower())}"


def record_evaluation(root: Path, item: Evaluation, body: bytes, read_at: ReadAt,
                      settings: Mapping[str, Any]) -> list[str]:
    report = json.loads(body)
    require((report["run"]["run_id"], report["run"]["main_sha"]) == (item.run_id, item.main_sha),
            "The report belongs to another run")
    records = feedback.evaluation_records(
        report, report_sha256=sha256_bytes(body), read=read_at(item.main_sha),
        load_plan=load_plan, settings=settings, earlier=read_records(root))
    # Write only after the whole report has been explained.
    files = {f"evidence/evaluation-{item.run_id}.json": body}
    for record in records:
        files[f"feedback/evaluation-{file_name(item, record)}.json"] = dump(record).encode()
        for closed in record["closed_combinations"]:
            name = f"{file_name(item, record)}-{closed['horizon'].lower()}"
            files[f"closed/{name}.json"] = dump(closed).encode()
    for path, content in files.items():
        (root / path).parent.mkdir(exist_ok=True)
        with (root / path).open("xb") as output:
            output.write(content)
    return [f"evaluation-{file_name(item, record)}" for record in records]


def record_proposals(root: Path, settings: Mapping[str, Any]) -> list[str]:
    """Hand each open request to the strategy generator once."""

    added = []
    (root / "proposals").mkdir(exist_ok=True)
    for item in feedback.proposals(
        read_records(root), settings["proposals"], f"https://github.com/{REPO}/actions/runs/"
    ):
        path = root / f"proposals/{item['proposal_id']}.json"
        if not path.exists():
            path.write_text(dump(item), encoding="utf-8")
            added.append(f"proposal-{item['proposal_id']}")
    return added


def closed_trades(store: LocalPaperRunStore, reports: Sequence[Mapping]) -> list[dict[str, Any]]:
    """Closed trades with the strategy that opened them, from the verified ledger."""

    strategy = {}
    for report in reports:
        for spec in report["market"].get("candidate_specs", ()):
            row = spec["candidate"]
            strategy[row["symbol"], row["strategy_family"], row["as_of_ms"]] = row["strategy_id"]
    step = store.get_json("live-run-step", reports[-1]["coordinator"]["step_id"])
    checkpoint = store.get_json("live-state", step["next_state_id"])["checkpoint_report"]
    require(checkpoint["account_snapshot"] == reports[-1]["account"], "Paper account mismatch")
    output = []
    for record in checkpoint["next_account_input"]["records"]:
        intent = record["paper_execution_evidence"]["decision"]["intent"]
        result = record["paper_lifecycle_report"]["result"]
        if result["status"] != "CLOSED":
            continue
        key = intent["symbol"], intent["strategy_family"], intent["as_of_ms"]
        output.append({
            "strategy_id": strategy[key],
            "net_pnl_usd": result["net_pnl_usd"],
            "fees_usd": result["entry_fees_usd"] + result["exit_fee_usd"],
            "r_multiple": result["net_pnl_usd"]
            / (intent["realized_risk_usd"] * result["fill_fraction"]),
            "exit_reason": result["reason"],
        })
    return output


def record_paper(root: Path, paper: Path, commit: str, registry: Mapping[str, Any],
                 settings: Mapping[str, Any], problems: list[str]) -> list[str]:
    """Add a record only when a conclusion about the account or a strategy has changed."""

    store = ledger(paper)  # The account's own reader, so a new storage form is followed.
    reports = read_chain(store)
    ledgers = {}
    for name in ledger_names(paper):
        try:
            own = open_ledger(paper, name)
            chain = read_chain(own)
            ledgers[name] = chain[-1], closed_trades(own, chain)
        except ERRORS as error:  # One broken ledger must not hide the others.
            problems.append(f"strategy ledger {name}: {type(error).__name__}: {error}")
    record = feedback.paper_record(
        reports, closed_trades(store, reports), commit=commit, ledgers=ledgers,
        registered={name: entry["implementation_sha256"]
                    for name, entry in validate_strategy_registry(registry).items()},
        policy=paper_policy(settings))
    return record_change(root, record, f"paper-{record['source']['slot']}")


def record_traders(root: Path, branch: Path, commit: str, config: Mapping[str, Any],
                   settings: Mapping[str, Any]) -> list[str]:
    """Add a record only when the conclusion about a research account has changed."""

    names = sorted(branch.glob("days/*.json"))
    if not names:
        return []
    def read(paths: Iterable[Path]) -> list[dict[str, Any]]:
        return [json.loads(path.read_text(encoding="utf-8")) for path in paths]

    if "review" in config:  # It is read once, on the day that its config fixed.
        reader, kind = ((feedback.score_record, "scores") if "weight_sets" in config else (
            feedback.review_record, feedback.REVIEWED[config["schema"]].lower().replace("_", "-")))
        record = reader(read(names), commit=commit, config=config, policy=paper_policy(settings))
        return [] if record is None else record_change(root, record, f"{kind}-review")
    reports = sorted(read(root.glob("evidence/*.json")), key=lambda r: int(r["run"]["run_id"]))
    record = feedback.trader_record(
        read(names), commit=commit, config=config, policy=paper_policy(settings),
        history=feedback.yearly_results(reports))
    kind = "league" if "analysts" in config else "traders"
    return record_change(root, record, f"{kind}-{names[-1].stem}")


def research_configs(sources: Mapping[str, str]) -> dict[str, dict[str, Any]]:
    """The accounts of the research area, each with the settings that it takes from another."""

    traders, league, scores, heads, listings, risk, pullback = (load(sources[name]) for name in (
        "research_traders", "research_league", "score_models", "research_head_traders",
        "research_new_listing", "high_risk_contracts", "fixed_risk_pullback"))
    shared = {k: league[k] for k in ("coins", "costs_bps_per_side")}
    late = {**listings["analyst"], "kind": "NEW_LISTING_SHORT", "start_utc": listings["start_utc"]}
    return {
        "research traders": traders,
        "research league": {**league, "head_traders": heads["head_traders"], "late_analysts": [late],
                            "head_table": f"strategy-fit-table-{load(heads['table'])['version']}"},
        "score models": {**shared, **scores},
        "leveraged accounts": {**shared, **risk, "coins": sorted(risk["liquidation"]["rates"])},
        "account with a small fixed risk": {**shared, **pullback},
    }


def paper_policy(settings: Mapping[str, Any]) -> dict[str, Any]:
    return load(settings["diagnosis"]["paper_policy"])["paper_performance_audit"]


def record_change(root: Path, record: Mapping[str, Any], name: str) -> list[str]:
    kind = record["source"]["kind"]
    known = [r for r in read_records(root) if r["source"]["kind"] == kind]
    path = root / f"feedback/{name}.json"
    # A record is never rewritten. A reader that changed is heard with the next complete day.
    if path.exists() or known and feedback.same_findings(known[-1], record):
        return []
    path.parent.mkdir(exist_ok=True)
    with path.open("x", encoding="utf-8") as output:
        output.write(dump(record))
    return [name]


def publish(root: Path, remote: str, ref: str, parent: str | None, limit: int,
            message: str) -> str:
    git(root, "add", "--", ".")
    git(root, "commit", "-m", message)
    rows = git(root, "diff-tree", "--root", "-r", "--no-commit-id", "--name-status",
               "--no-renames", "HEAD").stdout.splitlines()
    changes = [row.split("\t") for row in rows]
    require(changes and all(len(row) == 2 and row[0] == "A" and PATHS.fullmatch(row[1])
                            for row in changes), "Feedback records are append-only")
    tracked = git(root, "ls-files", "-z").stdout.split("\0")
    require(sum((root / name).stat().st_size for name in tracked if name) <= limit,
            "Feedback size cap reached")
    commit = git(root, "rev-parse", "HEAD").stdout.strip()
    require(remote_head(remote, ref) == parent, "Competing feedback writer")
    pushed = git(root, "push", "--porcelain", remote, "HEAD:" + ref)
    check_paper_push(pushed.stdout, ref=ref, creating=parent is None)
    require(remote_head(remote, ref) == commit, "Unconfirmed feedback write")
    return commit


def clone(remote: str, branch: str, target: Path, commit: str) -> None:
    git(ROOT, "clone", "--depth", "1", "--single-branch", "--branch", branch, remote, str(target))
    require(git(target, "rev-parse", "HEAD").stdout.strip() == commit, "Branch moved")


def run(
    remote: str, work: Path, *, evaluations: Sequence[Evaluation], download: Download,
    read_at: ReadAt, registry: Mapping[str, Any], settings: Mapping[str, Any],
) -> dict[str, Any]:
    branch, ref = settings["branch"], "refs/heads/" + settings["branch"]
    root = work / "feedback"
    parent = remote_head(remote, ref)
    if parent is None:
        git(ROOT, "init", "--initial-branch=" + branch, str(root))
        (root / "README.md").write_text(README, encoding="utf-8")
    else:
        clone(remote, branch, root, parent)
    git(root, "config", "user.name", "Strategy feedback")
    git(root, "config", "user.email", "strategy-feedback@users.noreply.github.com")

    added, problems = [], []
    for item in sorted(evaluations, key=lambda e: int(e.run_id)):
        if (root / f"evidence/evaluation-{item.run_id}.json").exists():
            continue
        try:
            body = download(item)
            require(body is not None, "The report is no longer available")
            added += record_evaluation(root, item, body, read_at, settings)
        except ERRORS as error:
            problems.append(f"evaluation {item.run_id}: {type(error).__name__}: {error}")
    added += record_proposals(root, settings)
    for name, source, record in (
        ("simulated account", settings["sources"]["paper_branch"], lambda path, head: record_paper(
            root, path, head, registry, settings, problems)),
        *((name, config["branch"], lambda path, head, config=config: record_traders(
            root, path, head, config, settings))
          for name, config in research_configs(settings["sources"]).items()),
    ):
        try:
            head = remote_head(remote, "refs/heads/" + source)
            if head is not None:
                clone(remote, source, work / source, head)
                added += record(work / source, head)
        except ERRORS as error:
            problems.append(f"{name}: {type(error).__name__}: {error}")

    commit = parent
    if added:
        commit = publish(root, remote, ref, parent, settings["max_tracked_bytes"],
                         "Record strategy feedback: " + ", ".join(added))
    return {"commit": commit, "added": added, "problems": problems,
            "summary": feedback.summarize(read_records(root))}


def hosted_evaluations(workflows: Sequence[str]) -> list[Evaluation]:
    output = []
    for name in workflows:
        found = json.loads(gh("api", f"repos/{REPO}/actions/workflows/{name}/runs"
                              "?status=success&branch=main&per_page=100"))
        output += [Evaluation(str(r["id"]), r["head_sha"]) for r in found["workflow_runs"]]
    return output


def gh(*arguments: str) -> str:
    return subprocess.run(["gh", *arguments], check=True, capture_output=True, text=True,
                          timeout=120).stdout


def hosted_download(item: Evaluation) -> bytes | None:
    listed = json.loads(gh("api", f"repos/{REPO}/actions/runs/{item.run_id}/artifacts"))
    name = f"family-evaluation-{item.run_id}"
    if not any(a["name"] == name and not a["expired"] for a in listed["artifacts"]):
        return None
    with tempfile.TemporaryDirectory() as folder:
        gh("run", "download", item.run_id, "--repo", REPO, "--name", name, "--dir", folder)
        return (Path(folder) / "report.json").read_bytes()


def hosted_read_at(sha: str) -> Callable[[str], dict[str, Any]]:
    """Read configs as they were when the evaluation ran."""

    require(SHA.fullmatch(sha), "Invalid evaluated commit")
    git(ROOT, "fetch", "--depth", "1", REMOTE, sha)
    return lambda path: json.loads(git(ROOT, "show", f"{sha}:{path}").stdout)


def describe(result: Mapping[str, Any]) -> str:
    summary = result["summary"]
    lines = ["### 績效回饋", "", f"- 新增紀錄：{len(result['added'])}",
             f"- 已結束的組合：{len(summary['closed_combinations'])}",
             f"- 待測試的修改建議：{len(summary['open_requests'])}",
             f"- 已撤回的建議：{len(summary['withdrawn_requests'])}"]
    lines += [f"- 已用掉的試驗次數（{provider}）：{count}"
              for provider, count in summary["trials_spent"].items()]
    lines += [f"- 未處理：{problem}" for problem in result["problems"]]
    return "\n".join(lines) + f"\n\n```json\n{dump(summary)}```\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("record")
    show = commands.add_parser("summary", help="summarize a checkout of the feedback branch")
    show.add_argument("--records", type=Path, required=True)
    arguments = parser.parse_args()
    if arguments.command == "summary":
        print(dump(feedback.summarize(read_records(arguments.records))), end="")
        return 0
    fixed = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": REPO, "GITHUB_REF": "refs/heads/main"}
    require(all(os.environ.get(k) == v for k, v in fixed.items()), "Hosted main only")
    settings = load(CONFIG)
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as folder:
        result = run(
            REMOTE, Path(folder).resolve(),
            evaluations=hosted_evaluations(settings["sources"]["evaluation_workflows"]),
            download=hosted_download, read_at=hosted_read_at, registry=load(REGISTRY),
            settings=settings)
    print(dump({k: result[k] for k in ("commit", "added", "problems")}), end="")
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as output:
        output.write(describe(result))
    for problem in result["problems"]:
        print("::warning::" + problem.replace("\n", " "))
    # The account wakes this job every two hours. A problem that is already known
    # from an evaluation must not fail every one of those runs again.
    return int(bool(result["problems"]) and os.environ.get("TRIGGER") != PAPER_WORKFLOW)


if __name__ == "__main__":
    raise SystemExit(main())
