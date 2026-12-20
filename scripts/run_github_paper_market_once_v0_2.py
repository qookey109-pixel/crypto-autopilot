"""One owner-dispatched cash-only public check. No schedules, retries or order path."""
from __future__ import annotations

import argparse
import json
import math
import os
from dataclasses import dataclass, replace
from pathlib import Path

from reconcile_live_paper_run_v0_1 import verify_github_paper_ledger
from run_github_paper_market_pilot_v0_1 import (
    DeniedFeed, _check_market_time, _check_spread, _slot_owner, bounded, clock_ms,
    load, registry_gate, write_new,
)
from run_github_paper_remote_pilot_v0_1 import REMOTE, REPO, SHA, git

from crypto_autopilot.paper.cloud_genesis_v0_1 import initialize_cloud_paper_state
from crypto_autopilot.paper.cloud_pionex_client_v0_1 import CloudPaperPionexPublicClient
from crypto_autopilot.paper.run_claim_v0_1 import (
    LivePaperRunClaimPolicy,
    live_paper_run_slot_id,
)
from crypto_autopilot.paper.run_coordinator_v0_1 import (
    LivePaperRunCoordinatorPolicy, coordinate_live_paper_run_step,
)
from crypto_autopilot.paper.run_store_v0_1 import LocalPaperRunStore

ROOT = Path(__file__).resolve().parents[1]
SCOPE = "config/github_paper_market_once_v0_2.json"
SCOPE_BLOB = "0f90c8197d0d88102ce53b7ad4cdf5d62945bed1"
WORKFLOW = ".github/workflows/github-paper-market-once-v0-2.yml"
WORKFLOW_BLOB = "977caaf5c6e638fc3abc4e044b15efdb01862842"
PERMIT = "config/github_paper_market_once_v0_2_execution.json"
RECEIPT = "research/receipts/2026-12-14-github-paper-market-once-v0-2-execution.json"
RELEASE_FILES = {WORKFLOW, PERMIT, RECEIPT, "config/project_convergence_v0_1.json",
                 "research/status/cloud-paper-r2-writer-inventory-v0-1.json",
                 "tests/test_paper_market_once_release_v0_2.py"}
BRANCH = "paper-market-once-v0-2"
REF = "refs/heads/" + BRANCH
MAIN = "refs/heads/main"
SYMBOL = "BTC_USDT_PERP"
EXPIRY = "2026-12-15T04:00:00Z"
EXPIRES_MS = 1797307200000
STAGES = ("observe1", "verify1", "observe2", "verify2")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def oid(root, name="HEAD"):
    return git(root, "rev-parse", "--verify", name).stdout.strip()


def ref_at(root, ref):
    result = git(root, "ls-remote", "--exit-code", REMOTE, ref, check=False)
    if result.returncode == 2 and not result.stdout:
        return None
    fields = result.stdout.split()
    require(result.returncode == 0 and len(fields) == 2 and fields[1] == ref
            and SHA.fullmatch(fields[0]), "Invalid GitHub ref")
    return fields[0]


@dataclass(frozen=True)
class Run:
    run_id: str
    sha: str
    revision: str
    previous_tick_ms: int = 0

    def identity(self, number):
        return {"github_run_id": self.run_id, "main_sha": self.sha,
                "reviewed_revision": self.revision, "sequence": number}

    def checked_time(self) -> int:
        now = clock_ms()
        require(type(now) is int and now > self.previous_tick_ms,
                "Paper clock must advance past the verified tick")
        require(now < EXPIRES_MS, "Execution window expired")
        return now

    def guard(self, root, expected):
        require(ref_at(ROOT, MAIN) == self.sha, "Main changed")
        require(ref_at(root, REF) == expected, "Reservation or account changed")
        return self.checked_time()


def authorize(stage):
    env = os.environ
    fixed = {
        "GITHUB_REPOSITORY": REPO, "GITHUB_REF": MAIN, "GITHUB_ACTIONS": "true",
        "GITHUB_REF_PROTECTED": "true", "RUNNER_ENVIRONMENT": "github-hosted",
        "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_RUN_NUMBER": "1", "GITHUB_ACTOR": REPO.split("/")[0],
        "GITHUB_WORKFLOW_REF": f"{REPO}/{WORKFLOW}@{MAIN}", "GITHUB_JOB": stage,
    }
    require(stage in STAGES and all(env.get(k) == v for k, v in fixed.items()),
            "Owner dispatch on protected main, first run and attempt only")
    sha = env.get("GITHUB_SHA", "")
    require(SHA.fullmatch(sha) and sha == env.get("GITHUB_WORKFLOW_SHA")
            and sha == oid(ROOT), "Wrong checkout")
    run = Run(_slot_owner(env.get("GITHUB_RUN_ID")), sha, oid(ROOT, "HEAD^"))
    # Only a release commit on the reviewed implementation can open this gate.
    changed = git(ROOT, "diff", "--name-only", "--no-renames", "HEAD^", "HEAD").stdout
    require(set(changed.splitlines()) == RELEASE_FILES, "Unexpected release diff")
    require(oid(ROOT, "HEAD:" + WORKFLOW) == WORKFLOW_BLOB
            and oid(ROOT, "HEAD:" + SCOPE) == SCOPE_BLOB, "Workflow or scope changed")
    permit = load(ROOT / PERMIT)
    require(permit == {"schema": "github-paper-once-execution-v0.2",
                       "prepared_scope_blob": SCOPE_BLOB, "revision": run.revision,
                       "workflow_blob": WORKFLOW_BLOB, "expires_at_utc": EXPIRY,
                       "execution_enabled": True} and permit["execution_enabled"] is True,
            "Invalid one-time permit")
    receipt = load(ROOT / RECEIPT)
    require(receipt == {"schema": "github-paper-once-release-v0.2",
                        "status": "OWNER_DISPATCH_ONLY_AFTER_REVIEWED_MAIN_MERGE",
                        "config": PERMIT, "config_git_blob_sha": oid(ROOT, "HEAD:" + PERMIT),
                        "reviewed_revision": run.revision,
                        "scope": "CLOUD_ONLY / LOCAL_FILES_EXCLUDED_BY_USER / USD 0"},
            "Invalid release receipt")
    require(not git(ROOT, "diff", "--name-only", "HEAD", "--", "scripts", "src", "config",
                    WORKFLOW, RECEIPT).stdout, "Checkout modified")
    registry_gate()
    return run


def validate_quote(row):
    now = row["captured_at_ms"]
    require(type(now) is int and 0 < now < EXPIRES_MS and row["symbol"] == SYMBOL
            and row["provider"] == "PIONEX_PUBLIC" and type(row["provider_calls"]) is int
            and row["provider_calls"] == 2 and row["decision"] == "NO_TRADE", "Quote scope")
    for key in ("book_time_ms", "trade_time_ms"):
        _check_market_time(row[key], now)
    for key in ("bid", "ask", "trade_price"):
        price = row[key]
        require(type(price) in (int, float) and math.isfinite(price) and price > 0, "Price")
    _check_spread(row["bid"], row["ask"])


def capture(run, root, reservation):
    calls = 0
    book = None

    def before_send():
        nonlocal calls
        require(calls < 2, "Request cap")
        now = run.guard(root, reservation)
        if book is not None:
            _check_market_time(book.update_time_ms, now)
        calls += 1

    client = CloudPaperPionexPublicClient(before_send=before_send)
    book = client.get_order_book(SYMBOL, limit=20)
    require(book.symbol == SYMBOL and book.bids and book.asks
            and all(math.isfinite(v) and v > 0 for pair in (*book.bids, *book.asks)
                    for v in pair), "Invalid depth")
    bid = max(p for p, _ in book.bids)
    ask = min(p for p, _ in book.asks)
    _check_spread(bid, ask)
    _check_market_time(book.update_time_ms, run.checked_time())
    trades = client.get_recent_trades(SYMBOL, limit=100)
    require(trades and all(t.symbol == SYMBOL for t in trades), "Invalid trades")
    latest = max(trades, key=lambda t: t.time_ms)
    quote = {"symbol": SYMBOL, "provider": "PIONEX_PUBLIC", "provider_calls": calls,
             "captured_at_ms": run.checked_time(), "book_time_ms": book.update_time_ms,
             "trade_time_ms": latest.time_ms, "bid": bid, "ask": ask,
             "trade_price": latest.price, "decision": "NO_TRADE"}
    validate_quote(quote)
    return quote


def account_tree(root, commit):
    raw = git(root, "ls-tree", "-r", "-z", "--full-tree", commit).stdout
    require(not raw or raw.endswith("\0"), "Invalid evidence tree")
    entries = {}

    for record in raw.split("\0")[:-1]:
        metadata, separator, path = record.partition("\t")
        fields = metadata.split(" ")

        require(
            separator == "\t" and len(fields) == 3,
            "Invalid evidence tree",
        )

        mode, kind, blob = fields

        require(
            mode == "100644" and kind == "blob",
            "Invalid evidence tree mode",
        )
        require(
            SHA.fullmatch(blob) is not None,
            "Invalid evidence blob",
        )
        require(
            path not in entries
            and path.endswith(".json")
            and path.startswith(("claims/", "observations/", "ledger/"))
            and "\\" not in path
            and all(32 <= ord(char) < 127 for char in path)
            and all(
                part not in {"", ".", "..", ".git"}
                for part in path.split("/")
            ),
            "Invalid evidence tree path",
        )

        entries[path] = (mode, kind, blob)

    return entries


def _unique_evidence_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    record = dict(pairs)
    require(len(record) == len(pairs), "Duplicate Paper evidence field")
    return record


def account_history(root, count):
    require(
        git(
            root, "rev-parse", "--is-shallow-repository",
        ).stdout.strip() == "false",
        "Unexpected account history",
    )
    require(
        not git(
            root, "for-each-ref", "--format=%(refname)", "refs/replace/",
        ).stdout,
        "Unexpected replacement objects",
    )

    commits = git(
        root, "rev-list", "--reverse", "HEAD",
    ).stdout.splitlines()

    require(
        len(commits) == count,
        "Unexpected account history",
    )

    trees = []

    for index, commit in enumerate(commits):
        require(
            SHA.fullmatch(commit) is not None,
            "Unexpected account history",
        )

        parents = git(
            root, "rev-list", "--parents", "-n", "1", commit,
        ).stdout.split()

        expected = (
            [commit]
            if index == 0
            else [commit, commits[index - 1]]
        )

        require(
            parents == expected,
            "Unexpected account history",
        )

        trees.append(account_tree(root, commit))

    require(
        commits[-1] == oid(root),
        "Unexpected account history",
    )

    # Check the bounded checkout before readers discard repeated names.
    # The hook receives decoded keys at every level, including nested ledger objects.
    for path in trees[-1]:
        json.loads(
            (root / path).read_text(encoding="utf-8"),
            object_pairs_hook=_unique_evidence_fields,
        )

    return commits, trees


def require_delta(before, after, added, modified, reason):
    require(
        not added.intersection(before)
        and modified.issubset(before)
        and set(after) == set(before) | added,
        reason,
    )

    changed = {
        path for path in before
        if before[path] != after[path]
    }

    require(changed == modified, reason)


def _load_round_record(path: Path, number: int) -> dict:
    record = load(path)
    # JSON true and 1.0 both compare equal to 1 in Python.
    sequence = record.get("sequence")
    require(type(sequence) is int and sequence == number, "Sequence drift")
    return record


def audit_reservation(run, root, previous):
    number = 1 if previous is None else 2
    commits, trees = account_history(root, 2 * number - 1)

    if number == 2:
        require(
            commits[-2] == previous,
            "Wrong verified first commit",
        )

    before = {} if number == 1 else trees[-2]
    path = f"claims/{number}.json"

    require_delta(
        before,
        trees[-1],
        {path},
        set(),
        "Unexpected reservation changes",
    )

    require(
        _load_round_record(root / path, number) == {
            **run.identity(number),
            "previous_verified": previous,
        },
        "Wrong run or round",
    )


def audit_observation_delta(trees, number, step):
    prefix = "ledger/objects/"

    slot_id = live_paper_run_slot_id(
        run_id=step["run_id"],
        sequence=number,
        previous_step_id=step["previous_step_id"],
        previous_state_id=step["previous_state_id"],
    )

    added = {
        f"observations/{number}.json",
        f"{prefix}live-state/{step['next_state_id']}.json",
        f"{prefix}live-tick/{step['tick_id']}.json",
        f"{prefix}live-run-step/{step['step_id']}.json",
        f"{prefix}live-run-result/{step['request_id']}.json",
        f"{prefix}live-run-claim/{slot_id}.json",
    }

    modified = {"ledger/head.json"}

    if number == 1:
        added.update({
            "ledger/head.json",
            f"{prefix}live-run/{step['run_id']}.json",
            f"{prefix}live-state/{step['previous_state_id']}.json",
        })
        modified = set()

    index = 2 * (number - 1)

    require_delta(
        trees[index],
        trees[index + 1],
        added,
        modified,
        "Unexpected observation changes",
    )


def audit(run, root, number, first):
    bounded(root)
    require(
        not git(root, "status", "--porcelain").stdout,
        "Dirty evidence",
    )

    commits, trees = account_history(root, 2 * number)

    for n in range(1, number + 1):
        index = 2 * (n - 1)
        before = {} if n == 1 else trees[index - 1]
        reservation = trees[index]
        path = f"claims/{n}.json"

        require_delta(
            before,
            reservation,
            {path},
            set(),
            "Claim changed after reservation",
        )

        require(
            reservation[path] == trees[-1].get(path),
            "Claim changed after reservation",
        )

    if number == 2:
        require(
            commits[1] == first,
            "Wrong verified first commit",
        )

        unchanged = git(
            root, "diff", "--name-only", first, "HEAD", "--",
            "claims/1.json", "observations/1.json",
        )

        require(
            not unchanged.stdout,
            "First observation changed",
        )

    expected = {
        f"{n}.json"
        for n in range(1, number + 1)
    }

    for folder in ("claims", "observations"):
        require(
            {p.name for p in (root / folder).iterdir()} == expected,
            "Incomplete record",
        )

    head = _load_round_record(root / "ledger/head.json", number)

    store = LocalPaperRunStore(
        (root / "ledger/objects").resolve()
    )

    verify_github_paper_ledger(
        store=store,
        run_id=head["run_id"],
        sequence=number,
        step_id=head["step_id"],
    )

    step_id = head["step_id"]
    limit = EXPIRES_MS
    latest = None

    for n in range(number, 0, -1):
        claim = _load_round_record(root / f"claims/{n}.json", n)
        row = _load_round_record(root / f"observations/{n}.json", n)
        identity = run.identity(n)

        require(
            claim == {
                **identity,
                "previous_verified": first if n == 2 else None,
            }
            and all(row[k] == v for k, v in identity.items()),
            "Wrong run or round",
        )

        validate_quote(row)

        step = store.get_json("live-run-step", step_id)

        require(
            step
            and step["run_name"] == BRANCH
            and step["sequence"] == n
            and not step["candidate_specs"]
            and row["step_id"] == step_id
            and row["run_id"] == head["run_id"]
            and step["tick_time_ms"]
            == row["captured_at_ms"] < limit,
            "Unbound tick",
        )

        tick = step["tick_report"]
        state = tick["next_state"]
        cash = state["checkpoint_report"]["account_snapshot"]

        require(
            state["active_session"] is None
            and tick["provider_requests_performed"] == 0
            and cash["cash_usd"] == cash["equity_usd"] == 10000
            and cash["open_position_count"]
            == cash["closed_position_count"] == 0,
            "Cash-only invariant failed",
        )

        audit_observation_delta(trees, n, step)

        latest = latest or step

        step_id, limit = (
            step["previous_step_id"],
            row["captured_at_ms"],
        )

    require(
        step_id is None,
        "Unexpected predecessor",
    )

    return latest


def require_push_update(output: str, *, creating: bool) -> None:
    # A second sender of the same commit gets exit code 0 and the same remote SHA.
    # Porcelain marks that no-op with '='. Preserve the space that means fast-forward.
    rows = [line.split("\t") for line in output.splitlines() if "\t" in line]
    require(len(rows) == 1 and len(rows[0]) == 3, "Missing or ambiguous push status")
    flag, mapping, summary = rows[0]
    require(
        flag == ("*" if creating else " ")
        and mapping in {"HEAD:" + REF, REF + ":" + REF}
        and summary.strip(),
        "Push did not update the expected Paper ref. No retry",
    )


def publish(run, root, previous, message, *, observation=None):
    git(root, "add", "--", ".")
    git(root, "commit", "-m", message)
    commit = oid(root)
    bounded(root)

    if observation is None:
        audit_reservation(run, root, previous)
        run.guard(root, previous)
    else:
        audit(run, root, *observation)

        # Preserve an in-window observation even when persistence takes longer.
        require(
            ref_at(root, REF) == previous,
            "Reservation changed",
        )

    require(
        oid(root) == commit,
        "Evidence commit changed before publication",
    )

    result = git(root, "push", "--porcelain", REMOTE, "HEAD:" + REF)
    require_push_update(result.stdout, creating=previous is None)

    require(
        ref_at(root, REF) == commit,
        "Unconfirmed write. No retry",
    )

    return commit


def observe(run, root, number, first):
    previous = audit(run, root, 1, None) if number == 2 else None
    if previous is not None:
        # Use only the audited predecessor. Recheck after ref lookups and at capture.
        run = replace(run, previous_tick_ms=previous["tick_time_ms"])
        run.checked_time()
    git(root, "config", "user.name", "GitHub Paper acceptance")
    git(root, "config", "user.email", "github-paper-pilot@users.noreply.github.com")
    identity = run.identity(number)
    write_new(root / f"claims/{number}.json", {**identity, "previous_verified": first})
    reserved = publish(run, root, first, f"Reserve observation {number}")
    quote = capture(run, root, reserved)
    store = LocalPaperRunStore((root / "ledger/objects").resolve())
    step = coordinate_live_paper_run_step(
        run_name=BRANCH, tick_time_ms=quote["captured_at_ms"], candidate_specs=(),
        feed=DeniedFeed(), store=store, previous_step=previous,
        initial_state=initialize_cloud_paper_state() if previous is None else None,
        policy=LivePaperRunCoordinatorPolicy(run_slot_claim_required=True),
        claim_policy=LivePaperRunClaimPolicy(),
    )
    require(step["state"] == "LIVE_PAPER_RUN_STEP_COMMITTED" and step["sequence"] == number
            and step["provider_requests_performed"] == 0, "Unexpected Paper result")
    head = {k: step[k] for k in ("sequence", "run_id", "step_id")}
    write_new(root / f"observations/{number}.json", {**identity, **quote, **head})
    (root / "ledger/head.json").write_text(json.dumps(head, sort_keys=True) + "\n")
    return publish(run, root, reserved, f"Store cash-only observation {number}",
                   observation=(number, first))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=STAGES)
    stage = parser.parse_args().stage
    run = authorize(stage)
    number = int(stage[-1])
    writer = stage.startswith("observe")
    first = os.environ.get("FIRST_VERIFIED") if number == 2 else None
    expected = first if writer else os.environ.get("EXPECTED")
    if number == 2:
        require(SHA.fullmatch(first or ""), "Missing verified first round")
    if not writer:
        require(SHA.fullmatch(expected or ""), "Missing observation commit")
    root = Path(os.environ["RUNNER_TEMP"]).resolve() / ("paper-once-" + stage)
    require(not root.exists(), "Fresh workspace required")
    if writer:
        run.guard(root.parent, expected)
    else:
        require(ref_at(root.parent, REF) == expected, "Readback target changed")
    if expected is None:
        git(root.parent, "init", "--initial-branch=" + BRANCH, str(root))
    else:
        git(root.parent, "clone", "--single-branch", "--branch", BRANCH, REMOTE, str(root))
        require(oid(root) == expected, "Wrong clone")
    if writer:
        commit = observe(run, root, number, first)
    else:
        commit = expected
        audit(run, root, number, first)
    require(ref_at(root, REF) == commit, "Final remote mismatch")
    row = _load_round_record(root / f"observations/{number}.json", number)
    result = {**run.identity(number), "commit": commit, "account": row["run_id"],
              "status": "OBSERVED" if writer else "REMOTE_ACCOUNT_VERIFIED",
              "cash_usd": 10000, "positions": 0, "decision": "NO_TRADE",
              "provider_calls": row["provider_calls"] if writer else 0,
              "remote_writes": 2 if writer else 0,
              "book_age_ms": row["captured_at_ms"] - row["book_time_ms"],
              "trade_age_ms": row["captured_at_ms"] - row["trade_time_ms"]}
    print(json.dumps(result, sort_keys=True))
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"commit={commit}\n")


if __name__ == "__main__":
    main()
