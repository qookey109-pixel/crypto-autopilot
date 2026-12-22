"""Recurring cash-only GitHub Paper cycle. One wake-up records at most one slot.

A cron event only wakes this runner. It never names the slot: GitHub delivered
earlier events more than 14 hours late. A late wake-up records the slot that is
current when it runs. Slots without a run stay missing and are only counted.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
from collections import Counter
from collections.abc import Callable, Mapping
from functools import partial
from pathlib import Path

from run_github_paper_remote_pilot_v0_1 import REMOTE, REPO, SHA, check_paper_push, git
from run_prospective_shadow_collection_v0_1 import RequestBudget

from crypto_autopilot.exchanges.pionex_public import PionexAPIError
from crypto_autopilot.features.regime import MarketRegimeSnapshot
from crypto_autopilot.paper.cloud_candidate_adapter_v0_1 import (
    select_qualified_candidates, validate_strategy_registry,
)
from crypto_autopilot.paper.cloud_loop_v0_1 import (
    MAXIMUM_START_DELAY_MS, SLOT_MS, SLOT_OFFSET_MS, slot_id,
)
from crypto_autopilot.paper.cloud_loop_v0_3 import run_cloud_step
from crypto_autopilot.paper.cloud_market_v0_1 import (
    MarketInputRejected, analyze_capture, capture_market,
)
from crypto_autopilot.paper.cloud_pionex_client_v0_1 import (
    CloudPaperPionexPublicClient, CloudPaperTransportBlocked,
)
from crypto_autopilot.paper.cloud_report_reader_v0_3 import (
    committed_report, latest_committed_slot,
)
from crypto_autopilot.paper.daily_market_context_v0_1 import update_daily_context
from crypto_autopilot.paper.run_store_v0_1 import LocalPaperRunStore

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "config/github_paper_continuous_v0_1.json"
REGISTRY = "config/cloud_paper_strategy_registry_v0_1.json"
UNIVERSE = "config/crypto_universe_v0_1.json"
BREADTH = "config/market_regime_pionex_breadth_universe_v0_1.json"
CONTEXT_CONTRACT = "config/context_forward_capture_v0_1.json"
CONTEXT_LINEAGE = "config/context_source_lineage_v0_1.json"
WORKFLOW = ".github/workflows/github-paper-continuous-v0-1.yml"
BRANCH = "paper-continuous-v0-1"
REF = "refs/heads/" + BRANCH
MAIN = "refs/heads/main"
DAY_MS = 86_400_000
MAX_REQUESTS = 8
# Two BTC and ETH reference bars and 23 breadth markets.
MAX_CONTEXT_REQUESTS = 25
MAX_CYCLES_PER_DAY = 12
MAX_BYTES = 52_428_800
START_MARGIN_MS = 120_000
EQUITY_USD = 10_000
STAGES = ("observe", "verify")
README = "Virtual Paper account evidence. Append-only. No real funds or orders.\n"
SCOPE = {
    "schema": "github-paper-continuous-v0.1",
    "branch": BRANCH,
    "provider": "PIONEX_PUBLIC",
    "strategy_registry": REGISTRY,
    "crypto_universe": UNIVERSE,
    "late_wake_up": "RECORD_CURRENT_SLOT_NO_BACKFILL",
    "max_provider_requests_per_cycle": MAX_REQUESTS,
    "max_context_requests_per_cycle": {"pionex": MAX_CONTEXT_REQUESTS, "coinpaprika": 2},
    "max_cycles_per_utc_day": MAX_CYCLES_PER_DAY,
    "max_tracked_bytes": MAX_BYTES,
    "initial_virtual_equity_usd": EQUITY_USD,
    "non_empty_strategy_registry": "STOP_FOR_REVIEW",
    "monthly_budget_usd": 0,
    "deny": [
        "retry", "backfill", "force_push", "history_rewrite", "private_api", "cloudflare",
        "real_money", "orders", "holdout", "training", "strategy_registration",
        "promotion", "source_switch",
    ],
}
# CoinPaprika lets only its Enterprise plan share data, and this ledger is public.
# The switch therefore needs a recorded confirmation that this use is allowed.
CONTEXT_OFF = {"enabled": False, "public_storage": "NOT_CONFIRMED"}
CONTEXT_ON = {"enabled": True, "public_storage": "CONFIRMED_BY_PROVIDER"}
# One committed slot adds exactly these immutable objects. Genesis adds the run
# header, the opening state and the README as well.
SLOT_OBJECTS = Counter({
    "cloud-slot": 1, "cloud-report": 1, "cloud-result": 1, "live-run-claim": 1,
    "live-state": 1, "live-tick": 1, "live-run-step": 1, "live-run-result": 1,
})
GENESIS_OBJECTS = SLOT_OBJECTS + Counter({"live-run": 1, "live-state": 1, "README.md": 1})
LEDGER_PATH = re.compile(r"ledger/([a-z-]+)/[A-Za-z0-9._-]+\.json")
MARKET_ERRORS = (PionexAPIError, ValueError, TypeError, KeyError, OverflowError)
DailyContext = Callable[
    [list[Mapping[str, object]]], tuple[dict[str, object], MarketRegimeSnapshot | None]]


def require(ok: object, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def clock_ms() -> int:
    return time.time_ns() // 1_000_000


def scheduled_at(now: int) -> int:
    return (now - SLOT_OFFSET_MS) // SLOT_MS * SLOT_MS + SLOT_OFFSET_MS


def wait_ms(now: int) -> int:
    """Time to the next slot when the current one can no longer start safely."""
    elapsed = now - scheduled_at(now)
    if elapsed <= MAXIMUM_START_DELAY_MS - START_MARGIN_MS:
        return 0
    return SLOT_MS - elapsed


def load_scope(path: Path = ROOT / CONFIG) -> tuple[bool, bool]:
    """Return both switches. Nothing else can differ from the code."""
    config = json.loads(path.read_text(encoding="utf-8"))
    enabled = config.pop("execution_enabled", None)
    status = config.pop("status", None)
    context = config.pop("market_context", None)
    require(context in (CONTEXT_OFF, CONTEXT_ON), "Market context needs provider confirmation")
    require(config == SCOPE, "Paper scope changed without a runner review")
    require(type(enabled) is bool, "Paper switch must be boolean")
    require(status == ("OWNER_APPROVED" if enabled else "PREPARED_OWNER_APPROVAL_REQUIRED"),
            "Paper status does not match its switch")
    return enabled, context == CONTEXT_ON


def authorize(stage: str, env: Mapping[str, str], checkout_sha: str) -> dict[str, str]:
    fixed = {
        "GITHUB_REPOSITORY": REPO, "GITHUB_REF": MAIN, "GITHUB_ACTIONS": "true",
        "GITHUB_REF_PROTECTED": "true", "RUNNER_ENVIRONMENT": "github-hosted",
        "GITHUB_RUN_ATTEMPT": "1", "GITHUB_JOB": stage,
        "GITHUB_WORKFLOW_REF": f"{REPO}/{WORKFLOW}@{MAIN}",
    }
    require(stage in STAGES and all(env.get(k) == v for k, v in fixed.items()),
            "Protected main, first attempt only")
    event = env.get("GITHUB_EVENT_NAME")
    require(event == "schedule" or (event == "workflow_dispatch"
            and env.get("GITHUB_ACTOR") == REPO.split("/")[0]), "Schedule or owner only")
    sha = env.get("GITHUB_SHA", "")
    require(SHA.fullmatch(sha) and sha == checkout_sha, "Wrong checkout")
    run_id = env.get("GITHUB_RUN_ID", "")
    require(run_id.isascii() and run_id.isdecimal(), "Invalid run")
    return {"main_sha": sha, "github_run_id": run_id, "trigger": event}


def file_sha256(name: str) -> str:
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


def remote_head(root: Path, remote: str) -> str | None:
    result = git(root, "ls-remote", "--exit-code", remote, REF, check=False)
    if result.returncode == 2 and not result.stdout:
        return None
    fields = result.stdout.split()
    require(result.returncode == 0 and len(fields) == 2 and fields[1] == REF
            and SHA.fullmatch(fields[0]), "Paper ref not verified")
    return fields[0]


def ledger_kind(name: str) -> str:
    if name == "README.md":
        return name
    match = LEDGER_PATH.fullmatch(name)
    require(match and match[1] in GENESIS_OBJECTS, "Unexpected Paper file")
    return match[1]


def check_tree(root: Path) -> None:
    require(not git(root, "status", "--porcelain").stdout, "Dirty Paper checkout")
    total = 0
    for row in filter(None, git(root, "ls-files", "-s", "-z").stdout.split("\0")):
        meta, _, name = row.partition("\t")
        require(meta.startswith("100644 "), "Unexpected Paper file mode")
        ledger_kind(name)
        total += (root / name).stat().st_size
    require(total <= MAX_BYTES, "Paper ledger size cap reached")


def check_additions(root: Path, sequence: int) -> None:
    """The head commit may add one slot. It may not edit or remove evidence."""
    rows = git(root, "diff-tree", "--root", "-r", "--no-commit-id", "--name-status",
               "--no-renames", "HEAD").stdout.splitlines()
    changes = [row.split("\t") for row in rows]
    require(all(len(row) == 2 and row[0] == "A" for row in changes),
            "Paper evidence is append-only")
    expected = GENESIS_OBJECTS if sequence == 1 else SLOT_OBJECTS
    require(Counter(ledger_kind(name) for _, name in changes) == expected,
            "Unexpected Paper slot objects")


def clone(remote: str, work: Path, expected: str) -> None:
    # The parent commit is needed to prove that the latest one only adds files.
    git(work.parent, "clone", "--depth", "2", "--single-branch", "--branch", BRANCH,
        remote, str(work))
    require(git(work, "rev-parse", "HEAD").stdout.strip() == expected, "Paper ref moved")
    check_tree(work)


def ledger(root: Path) -> LocalPaperRunStore:
    return LocalPaperRunStore((root / "ledger").resolve())


def check_cash_only(report: Mapping[str, object]) -> None:
    account = report["account"]
    require(account["cash_usd"] == account["equity_usd"] == EQUITY_USD
            and account["open_position_count"] == account["closed_position_count"] == 0
            and report["candidate_count"] == 0
            and report["state"] in {"NO_TRADE", "REVIEW_REQUIRED"},
            "Cash-only account invariant failed")


class MarketSnapshot:
    """Read the shared snapshots before the tick, so none is newer than the tick."""

    def __init__(self, client: object) -> None:
        self.client = client
        self.requests = 0
        self.failure: str | None = None
        self.loaded: tuple = ()

    def _read(self, method: str, *args: object, **kwargs: object):
        self.requests += 1
        return getattr(self.client, method)(*args, **kwargs)

    def _attempt(self, action: Callable[[], object]) -> object | None:
        try:
            return action()
        except MARKET_ERRORS as error:
            # Only fixed reason codes reach the public ledger.
            known = isinstance(error, (MarketInputRejected, CloudPaperTransportBlocked))
            self.failure = str(error) if known else "MARKET_DATA_INVALID"
            return None

    def load(self) -> None:
        self.loaded = self._attempt(lambda: tuple(self._read(name) for name in (
            "list_perpetual_symbols", "list_perpetual_tickers", "list_perpetual_book_tickers",
        ))) or ()

    def list_perpetual_symbols(self):
        return self.loaded[0]

    def list_perpetual_tickers(self):
        return self.loaded[1]

    def list_perpetual_book_tickers(self):
        return self.loaded[2]

    def get_klines(self, *args: object, **kwargs: object):
        return self._read("get_klines", *args, **kwargs)

    def _analyze(self, tick: int, allowed: frozenset[str],
                 regime: MarketRegimeSnapshot | None) -> dict[str, object]:
        capture = capture_market(self, as_of_ms=tick, allowed_base_assets=allowed,
                                 before_request=lambda: None)
        if not capture.symbols:
            raise MarketInputRejected("NO_USABLE_MARKETS")
        return analyze_capture(capture, allowed_base_assets=allowed, regime=regime)

    def report(self, tick: int, allowed: frozenset[str],
               regime: MarketRegimeSnapshot | None = None) -> dict[str, object]:
        report = None
        if self.failure is None:
            report = self._attempt(lambda: self._analyze(tick, allowed, regime))
        if report is None:
            report = {
                "schema": "qookey-cloud-paper-market-report-v0.1",
                "provider": "PIONEX_PUBLIC", "as_of_ms": tick,
                "market_status": "REVIEW_REQUIRED", "context_status": "NOT_EVALUATED",
                "market_failure_reason": self.failure, "candidate_specs": [],
            }
        return {**report, "provider_requests_performed": self.requests}


def publish(root: Path, remote: str, parent: str | None, sequence: int, message: str) -> str:
    git(root, "add", "--", ".")
    git(root, "commit", "-m", message)
    check_tree(root)
    check_additions(root, sequence)
    commit = git(root, "rev-parse", "HEAD").stdout.strip()
    require(remote_head(root, remote) == parent, "Competing Paper writer")
    pushed = git(root, "push", "--porcelain", remote, "HEAD:" + REF)
    check_paper_push(pushed.stdout, ref=REF, creating=parent is None)
    require(remote_head(root, remote) == commit, "Unconfirmed Paper write. No retry")
    return commit


def run_cycle(
    remote: str, work: Path, *, client: object, registry: Mapping[str, object],
    allowed: frozenset[str], provenance: Mapping[str, object],
    clock: Callable[[], int] = clock_ms, sleep: Callable[[float], None] = time.sleep,
    daily_context: DailyContext | None = None,
) -> dict[str, object]:
    # Exits need a continuous trade tape, which irregular wake-ups cannot give.
    # A registered strategy therefore needs its own reviewed runner first.
    require(not validate_strategy_registry(registry), "STRATEGY_EXECUTION_REVIEW_REQUIRED")
    require(not work.exists(), "Fresh workspace required")
    woke = clock()
    delay = wait_ms(woke)
    if delay:
        sleep(delay / 1000)

    parent = remote_head(work.parent, remote)
    if parent is None:
        git(work.parent, "init", "--initial-branch=" + BRANCH, str(work))
        (work / "README.md").write_text(README, encoding="utf-8")
    else:
        clone(remote, work, parent)
    git(work, "config", "user.name", "GitHub Paper account")
    git(work, "config", "user.email", "github-paper@users.noreply.github.com")

    store = ledger(work)
    recorded = store.list_json_ids("cloud-result")
    starting = scheduled_at(clock())
    if slot_id(starting) in recorded:
        return {"status": "SLOT_ALREADY_RECORDED", "slot": slot_id(starting)}
    today = sum((int(slot) * SLOT_MS + SLOT_OFFSET_MS) // DAY_MS == starting // DAY_MS
                for slot in recorded)
    if today >= MAX_CYCLES_PER_DAY:
        return {"status": "DAILY_LIMIT_REACHED", "slot": slot_id(starting)}

    previous = max(recorded, key=int, default=None)
    context: dict[str, object] = {}
    regime = None
    if daily_context is not None:
        past = committed_report(store, previous)["market"] if previous else {}
        stored = past.get("daily_context", {}).get("observations", [])
        context["daily_context"], regime = daily_context(stored)
        # A slow provider must not push the decision past its start limit.
        delay = wait_ms(clock())
        if delay:
            sleep(delay / 1000)

    snapshot = MarketSnapshot(client)
    snapshot.load()
    tick = clock()
    slot = slot_id(scheduled_at(tick))
    evidence = {
        **provenance, "woke_at_ms": woke,
        "strategy_registry_sha256": file_sha256(REGISTRY),
        "crypto_universe_sha256": file_sha256(UNIVERSE),
        "scope_sha256": file_sha256(CONFIG),
        "slots_without_a_run": 0 if previous is None else int(slot) - int(previous) - 1,
    }

    def select(market: Mapping[str, object], state: Mapping[str, object]):
        selection = select_qualified_candidates(
            market, state, registry, allowed_base_assets=allowed)
        # The loop stores this same mapping in the immutable report.
        market["execution_selection_status"] = selection.status
        market["execution_selection_reasons"] = list(selection.reasons)
        return selection.candidates

    class NoExecutionFeed:
        def fetch_frame(self, *args: object, **kwargs: object):
            raise ValueError("Empty registry; execution feed denied")

    report = run_cloud_step(
        tick_ms=tick, scheduled_at_ms=scheduled_at(tick), previous_slot=previous,
        store=store, feed=NoExecutionFeed(),
        market_supplier=lambda: {
            **snapshot.report(tick, allowed, regime), **context, "run_evidence": evidence},
        candidate_supplier=select, strategy_registry=registry,
        before_external=lambda: None, run_name=BRANCH,
    )
    check_cash_only(report)
    sequence = report["coordinator"]["sequence"]
    commit = publish(work, remote, parent, sequence, f"Record Paper slot {slot}: {report['state']}")
    return {"status": "RECORDED", "commit": commit, **describe(report)}


def describe(report: Mapping[str, object]) -> dict[str, object]:
    return {
        "slot": report["slot_id"], "sequence": report["coordinator"]["sequence"],
        "tick_ms": report["tick_ms"], "decision": report["state"],
        "reasons": report["reason_codes"],
        "market_failure": report["market"].get("market_failure_reason"),
        "slots_without_a_run": report["market"]["run_evidence"]["slots_without_a_run"],
        "provider_requests": report["operation_counts"]["provider_requests"],
        "market_context": report["market"].get("daily_context", {}).get("status", "OFF"),
        "cash_usd": report["account"]["cash_usd"],
        "open_positions": report["account"]["open_position_count"],
    }


def verify_cycle(
    remote: str, work: Path, expected: str, *, clock: Callable[[], int] = clock_ms,
) -> dict[str, object]:
    """Re-read the pushed account from a fresh clone. No provider call or write."""
    require(SHA.fullmatch(expected) and not work.exists(), "Invalid readback target")
    require(remote_head(work.parent, remote) == expected, "Paper ref moved")
    clone(remote, work, expected)
    store = ledger(work)
    # The next slot is the upper bound, so a future-dated record is rejected.
    limit = str(int(slot_id(scheduled_at(clock()))) + 1)
    slot = latest_committed_slot(store, current_slot=limit, before_external=lambda: None)
    require(slot is not None, "Empty Paper ledger")
    report = committed_report(store, slot)
    check_cash_only(report)
    check_additions(work, report["coordinator"]["sequence"])
    require(remote_head(work, remote) == expected, "Paper ref moved")
    return {"status": "REMOTE_ACCOUNT_VERIFIED", "commit": expected, **describe(report)}


def context_reader(
    client: object, *, fetch: Callable[[str], bytes] | None = None,
    clock: Callable[[], int] = clock_ms,
) -> DailyContext:
    breadth = json.loads((ROOT / BREADTH).read_text(encoding="utf-8"))
    return partial(
        update_daily_context, clock=clock, get_klines=client.get_klines,
        fetch=fetch or RequestBudget().fetch_coinpaprika,
        contract=json.loads((ROOT / CONTEXT_CONTRACT).read_text(encoding="utf-8")),
        lineage=(ROOT / CONTEXT_LINEAGE).read_bytes(),
        members=breadth["membership"]["instruments"],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=STAGES)
    stage = parser.parse_args().stage
    enabled, context_enabled = load_scope()
    if not enabled:
        print(json.dumps({"status": "DISABLED", "provider_requests": 0, "remote_writes": 0}))
        return
    checkout = git(ROOT, "rev-parse", "HEAD").stdout.strip()
    provenance = authorize(stage, os.environ, checkout)
    work = Path(os.environ["RUNNER_TEMP"]).resolve() / ("paper-continuous-" + stage)
    if stage == "verify":
        result = verify_cycle(REMOTE, work, os.environ.get("EXPECTED", ""))
    else:
        sent = 0

        def before_send() -> None:
            nonlocal sent
            cap = MAX_REQUESTS + (MAX_CONTEXT_REQUESTS if context_enabled else 0)
            require(sent < cap, "Request cap")
            sent += 1

        universe = json.loads((ROOT / UNIVERSE).read_text(encoding="utf-8"))
        client = CloudPaperPionexPublicClient(before_send=before_send)
        result = run_cycle(
            REMOTE, work, client=client,
            registry=json.loads((ROOT / REGISTRY).read_text(encoding="utf-8")),
            allowed=frozenset(universe["base_assets"]), provenance=provenance,
            daily_context=context_reader(client) if context_enabled else None,
        )
    print(json.dumps(result, sort_keys=True))
    if result.get("decision") == "REVIEW_REQUIRED":
        print("::warning::Paper slot recorded without usable market data")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"commit={result.get('commit', '')}\n")
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write(f"### Paper {stage}\n\n```json\n"
                      + json.dumps(result, indent=2, sort_keys=True) + "\n```\n")


if __name__ == "__main__":
    main()
