"""Recurring virtual GitHub Paper cycle. One wake-up records at most one slot.

A cron event only wakes this runner. It never names the slot: GitHub delivered
earlier events more than 14 hours late. A late wake-up records the slot that is
current when it runs. Slots without a run stay missing and are only counted.

Entries need a strategy in the reviewed registry. With an empty registry every
cycle stays in cash. Positions that are already open are managed in every cycle.
Each registered strategy also trades alone in its own ledger under books/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from pathlib import Path

from run_github_paper_remote_pilot_v0_1 import REMOTE, REPO, SHA, check_paper_push, git

from crypto_autopilot.exchanges.pionex_public import PionexAPIError
from crypto_autopilot.exchanges.pionex_usdt_pairs import (
    CONFIG as PAIRS, PairRules, load_pair_rules,
)
from crypto_autopilot.features.regime import MarketRegimeSnapshot
from crypto_autopilot.models import Candle
from crypto_autopilot.paper import account_risk_v0_1 as account_risk
from crypto_autopilot.paper import strategy_ledgers_v0_1 as strategy_ledgers
from crypto_autopilot.paper.candle_gap_feed_v0_1 import CandleGapFeed
from crypto_autopilot.paper.cloud_candidate_adapter_v0_1 import validate_strategy_registry
from crypto_autopilot.paper.cloud_loop_v0_1 import (
    MAXIMUM_START_DELAY_MS, SLOT_MS, SLOT_OFFSET_MS, slot_id,
)
from crypto_autopilot.paper.cloud_loop_v0_3 import run_cloud_step
from crypto_autopilot.paper.cloud_market_v0_1 import (
    REGIME_VALID_HOURS, MarketCapture, MarketInputRejected, analyze_capture, capture_market,
)
from crypto_autopilot.paper.cloud_pionex_client_v0_1 import (
    CloudPaperPionexPublicClient, CloudPaperTransportBlocked,
)
from crypto_autopilot.paper.cloud_report_reader_v0_3 import (
    committed_report, latest_committed_slot,
)
from crypto_autopilot.paper.daily_market_context_v0_1 import update_daily_context
from crypto_autopilot.paper.qualified_entries_v0_1 import (
    QualifiedStrategy, choose_entries, load_qualified_strategies,
)
from crypto_autopilot.paper.shared_record_store_v0_1 import RECORD_KIND, SharedRecordStore
from crypto_autopilot.universe import base_asset_from_symbol

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "config/github_paper_continuous_v0_1.json"
REGISTRY = "config/paper_strategy_registry_v0_2.json"
BREADTH = "config/market_regime_pionex_breadth_universe_v0_1.json"
WORKFLOW = ".github/workflows/github-paper-continuous-v0-1.yml"
BRANCH = "paper-continuous-v0-1"
REF = "refs/heads/" + BRANCH
MAIN = "refs/heads/main"
# Besides the schedule, the owner and a workflow of this repository can start a run.
STARTERS = [REPO.split("/")[0], "github-actions[bot]"]
DAY_MS = 86_400_000
# Of all Pionex USDT coins, a cycle reads candles for this many of the most traded.
MAX_MARKETS = 20
# Symbols, tickers and book tickers, then one candle window for each market.
MAX_REQUESTS = 3 + MAX_MARKETS
# One candle window for each of the 23 breadth markets.
MAX_CONTEXT_REQUESTS = 23
MAX_POSITIONS = 3
# One order book and one candle window for each position.
MAX_POSITION_REQUESTS = 2 * MAX_POSITIONS
MAX_LEDGER_REQUESTS = MAX_POSITION_REQUESTS * strategy_ledgers.MAX_LEDGERS
# The UTC day has this many equal windows. Each records at most one cycle.
MAX_CYCLES_PER_DAY = 12
MAX_BYTES = 209_715_200
START_MARGIN_MS = 120_000
EQUITY_USD = 10_000
STAGES = ("observe", "verify")
README = "Virtual Paper account evidence. Append-only. No real funds or orders.\n"
SCOPE = {
    "schema": "github-paper-continuous-v0.1",
    "branch": BRANCH,
    "provider": "PIONEX_PUBLIC",
    "strategy_registry": REGISTRY,
    "pair_list": PAIRS,
    "dispatch_starters": STARTERS,
    "late_wake_up": "RECORD_CURRENT_SLOT_NO_BACKFILL",
    "max_provider_requests_per_cycle": MAX_REQUESTS,
    "max_context_requests_per_cycle": {"pionex": MAX_CONTEXT_REQUESTS, "coinmetrics": 1},
    "market_context_valid_hours": REGIME_VALID_HOURS,
    "max_position_requests_per_cycle": MAX_POSITION_REQUESTS,
    "max_cycles_per_utc_day": MAX_CYCLES_PER_DAY,
    "max_tracked_bytes": MAX_BYTES,
    "initial_virtual_equity_usd": EQUITY_USD,
    "account_risk": account_risk.CONFIG,
    "non_empty_strategy_registry": "SIMULATE_REVIEWED_STRATEGIES_WITHIN_ACCOUNT_RISK",
    "strategy_ledgers": "ONE_PER_REGISTERED_STRATEGY_FOR_COMPARISON",
    "max_strategy_ledger_requests_per_cycle": MAX_LEDGER_REQUESTS,
    "max_strategy_ledger_bytes": strategy_ledgers.MAX_BYTES,
    "monthly_budget_usd": 0,
    "deny": [
        "retry", "backfill", "force_push", "history_rewrite", "private_api", "cloudflare",
        "real_money", "orders", "holdout", "training", "strategy_registration",
        "promotion", "source_switch",
    ],
}
# One committed slot adds exactly these immutable objects, and one record for each
# position that it opened, updated or closed. Genesis adds the run header, the
# opening state and the README as well.
SLOT_OBJECTS = Counter({
    "cloud-slot": 1, "cloud-report": 1, "cloud-result": 1, "live-run-claim": 1,
    "live-state": 1, "live-tick": 1, "live-run-step": 1, "live-run-result": 1,
})
GENESIS_OBJECTS = SLOT_OBJECTS + Counter({"live-run": 1, "live-state": 1, "README.md": 1})
LEDGER_PATH = re.compile(
    rf"(ledger|{strategy_ledgers.FOLDER}/{strategy_ledgers.LEDGER_NAME.pattern})"
    r"/([a-z-]+)/[A-Za-z0-9._-]+\.json")
MARKET_ERRORS = (PionexAPIError, ValueError, TypeError, KeyError, OverflowError)
DailyContext = Callable[
    [Mapping[str, object]], tuple[dict[str, object], MarketRegimeSnapshot | None]]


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
    context = config.pop("market_context_enabled", None)
    require(config == SCOPE, "Paper scope changed without a runner review")
    require(type(enabled) is type(context) is bool, "Paper switches must be boolean")
    require(status == ("OWNER_APPROVED" if enabled else "PREPARED_OWNER_APPROVAL_REQUIRED"),
            "Paper status does not match its switch")
    return enabled, context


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
            and env.get("GITHUB_ACTOR") in STARTERS), "Unknown starter")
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


def ledger_object(name: str) -> tuple[str, str]:
    """Return the ledger that a file belongs to and the kind of object it holds."""
    if name == "README.md":
        return "ledger", name
    match = LEDGER_PATH.fullmatch(name)
    require(match and match[2] in {*GENESIS_OBJECTS, RECORD_KIND}, "Unexpected Paper file")
    return match[1], match[2]


def check_tree(root: Path) -> int:
    """Return the size of the account ledger. A full or unexpected one is rejected.

    The strategy ledgers have their own cap, which only stops those ledgers.
    """
    require(not git(root, "status", "--porcelain").stdout, "Dirty Paper checkout")
    total = 0
    for row in filter(None, git(root, "ls-files", "-s", "-z").stdout.split("\0")):
        meta, _, name = row.partition("\t")
        require(meta.startswith("100644 "), "Unexpected Paper file mode")
        if ledger_object(name)[0] == "ledger":
            total += (root / name).stat().st_size
    require(total <= MAX_BYTES, "Paper ledger size cap reached")
    return total


def check_additions(root: Path, sequence: int) -> list[str]:
    """The head commit may add one slot. It may not edit or remove evidence.

    Return the names of the strategy ledgers that it also added one slot to.
    """
    rows = git(root, "diff-tree", "--root", "-r", "--no-commit-id", "--name-status",
               "--no-renames", "HEAD").stdout.splitlines()
    changes = [row.split("\t") for row in rows]
    require(all(len(row) == 2 and row[0] == "A" for row in changes),
            "Paper evidence is append-only")
    added: dict[str, Counter[str]] = {"ledger": Counter()}
    for _, name in changes:
        owner, kind = ledger_object(name)
        added.setdefault(owner, Counter())[kind] += 1
    for owner, objects in added.items():
        expected = SLOT_OBJECTS
        if owner == "ledger" and sequence == 1:
            expected = GENESIS_OBJECTS
        elif owner != "ledger" and len(list((root / owner / "cloud-result").iterdir())) == 1:
            expected = GENESIS_OBJECTS - Counter({"README.md": 1})
        require(objects.pop(RECORD_KIND, 0) <= MAX_POSITIONS and objects == expected,
                "Unexpected Paper slot objects")
    return sorted(owner.partition("/")[2] for owner in added if owner != "ledger")


def clone(remote: str, work: Path, expected: str) -> None:
    # The parent commit is needed to prove that the latest one only adds files.
    git(work.parent, "clone", "--depth", "2", "--single-branch", "--branch", BRANCH,
        remote, str(work))
    require(git(work, "rev-parse", "HEAD").stdout.strip() == expected, "Paper ref moved")
    check_tree(work)


def ledger(root: Path) -> SharedRecordStore:
    return SharedRecordStore((root / "ledger").resolve())


def check_account(report: Mapping[str, object], *, registered: bool) -> None:
    """The books must balance, and an account without a trade still holds its cash."""
    account = report["account"]
    require(math.isclose(account["cash_usd"], EQUITY_USD + account["realized_closed_net_pnl_usd"]
                         - account["open_entry_fees_usd"], rel_tol=0, abs_tol=1e-6)
            and math.isclose(account["equity_usd"], account["cash_usd"]
                             + account["unrealized_gross_pnl_usd"], rel_tol=0, abs_tol=1e-6),
            "Paper account does not balance")
    traded = account["open_position_count"] or account["closed_position_count"]
    require(traded or account["cash_usd"] == account["equity_usd"] == EQUITY_USD,
            "Untraded account changed")
    require(registered or report["candidate_count"] == 0, "Entry without a registered strategy")
    require(report["state"] in {"NO_TRADE", "REVIEW_REQUIRED", "COMMITTED"},
            "Unknown Paper decision")


class MarketSnapshot:
    """Read the shared snapshots before the tick, so none is newer than the tick."""

    def __init__(self, client: object) -> None:
        self.client = client
        self.requests = 0
        self.failure: str | None = None
        self.loaded: tuple = ()
        self.capture: MarketCapture | None = None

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
            "list_perpetual_bases", "list_perpetual_tickers", "list_perpetual_book_tickers",
        ))) or ()

    def coins(self, pairs: PairRules) -> frozenset[str]:
        """Every coin that Pionex lists now against USDT, without stocks and the like."""
        listed = self.loaded[0] if self.loaded else {}
        bases = ((base_asset_from_symbol(symbol), asset) for symbol, asset in listed.items())
        return frozenset(base for base, asset in bases if base and base not in pairs.exclude
                         and pairs.classify(base, asset) == "crypto")

    def candles(self) -> Mapping[str, Sequence[Candle]]:
        return self.capture.candles if self.capture else {}

    def asks(self) -> dict[str, float]:
        books = self.capture.books if self.capture else ()
        return {book.symbol: book.ask_price for book in books}

    def list_perpetual_symbols(self):
        return sorted(self.loaded[0])

    def list_perpetual_tickers(self):
        return self.loaded[1]

    def list_perpetual_book_tickers(self):
        return self.loaded[2]

    def get_klines(self, *args: object, **kwargs: object):
        return self._read("get_klines", *args, **kwargs)

    def _analyze(self, tick: int, allowed: frozenset[str], strategy_symbols: frozenset[str],
                 regime: MarketRegimeSnapshot | None) -> dict[str, object]:
        capture = capture_market(self, as_of_ms=tick, allowed_base_assets=allowed,
                                 before_request=lambda: None, target_size=MAX_MARKETS,
                                 first_symbols=strategy_symbols)
        if not capture.symbols:
            raise MarketInputRejected("NO_USABLE_MARKETS")
        self.capture = capture
        return analyze_capture(capture, allowed_base_assets=allowed, regime=regime)

    def report(self, tick: int, allowed: frozenset[str], strategy_symbols: frozenset[str],
               regime: MarketRegimeSnapshot | None = None) -> dict[str, object]:
        report = None
        if self.failure is None:
            report = self._attempt(lambda: self._analyze(tick, allowed, strategy_symbols, regime))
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
    pairs: PairRules, provenance: Mapping[str, object],
    clock: Callable[[], int] = clock_ms, sleep: Callable[[float], None] = time.sleep,
    daily_context: DailyContext | None = None,
    strategies: Sequence[QualifiedStrategy] = (),
    risk_policy: account_risk.AccountRiskPolicy | None = None,
) -> dict[str, object]:
    registered = validate_strategy_registry(registry)
    require({strategy.strategy_id for strategy in strategies} == set(registered),
            "STRATEGY_EXECUTION_REVIEW_REQUIRED")
    strategy_symbols = frozenset(
        symbol for entry in registered.values() for symbol in entry["symbols"])
    policy = risk_policy or account_risk.load_account_risk_policy(ROOT)
    require(policy.sizing.max_new_positions_per_day <= MAX_POSITIONS,
            "Position cap is below the daily position limit")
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
    window_ms = DAY_MS // MAX_CYCLES_PER_DAY
    if any((int(slot) * SLOT_MS + SLOT_OFFSET_MS) // window_ms == starting // window_ms
           for slot in recorded):
        return {"status": "WINDOW_ALREADY_RECORDED", "slot": slot_id(starting)}

    previous = max(recorded, key=int, default=None)
    context: dict[str, object] = {}
    regime = None
    if daily_context is not None:
        past = committed_report(store, previous)["market"] if previous else {}
        context["daily_context"], regime = daily_context(past.get("daily_context", {}))
        # A slow provider must not push the decision past its start limit.
        delay = wait_ms(clock())
        if delay:
            sleep(delay / 1000)

    snapshot = MarketSnapshot(client)
    snapshot.load()
    allowed = snapshot.coins(pairs)
    tick = clock()
    slot = slot_id(scheduled_at(tick))
    recorded_equity = account_risk.recorded_equity(
        store, from_slot=policy.drawdown_counted_from_slot)
    feed = CandleGapFeed(client)
    evidence = {
        **provenance, "woke_at_ms": woke,
        "strategy_registry_sha256": file_sha256(REGISTRY),
        "pair_list_sha256": file_sha256(PAIRS),
        "scope_sha256": file_sha256(CONFIG),
        "account_risk_sha256": file_sha256(account_risk.CONFIG),
        "slots_without_a_run": 0 if previous is None else int(slot) - int(previous) - 1,
    }

    def select(market: dict[str, object], state: Mapping[str, object]):
        # The loop stores this same mapping in the immutable report.
        feed.bind(state)
        risk = account_risk.assess_account_risk(
            state, recorded_equity, tick_ms=tick, policy=policy)
        market.update({"account_risk": risk, "position_price_evidence": feed.evidence})
        return choose_entries(
            market, state, registry=registry, strategies=strategies, risk=risk, policy=policy,
            candles=snapshot.candles(), asks=snapshot.asks(), allowed_base_assets=allowed)

    report = run_cloud_step(
        tick_ms=tick, scheduled_at_ms=scheduled_at(tick), previous_slot=previous,
        store=store, feed=feed,
        market_supplier=lambda: {
            **snapshot.report(tick, allowed, strategy_symbols, regime), **context, "run_evidence": evidence},
        candidate_supplier=select, strategy_registry=registry,
        before_external=lambda: None, run_name=BRANCH, maximum_market_requests=MAX_REQUESTS,
    )
    check_account(report, registered=bool(registered))
    ledgers = strategy_ledgers.step_ledgers(work, strategies, strategy_ledgers.Cycle(
        report=report, report_id=store.get_json("cloud-result", slot)["report_id"],
        candles=snapshot.candles(), asks=snapshot.asks(), allowed_base_assets=allowed,
        registry=registry, policy=policy, client=client), check=check_account)
    sequence = report["coordinator"]["sequence"]
    commit = publish(work, remote, parent, sequence, f"Record Paper slot {slot}: {report['state']}")
    return {"status": "RECORDED", "commit": commit, "ledger_bytes": check_tree(work),
            "strategy_ledgers": ledgers,
            "strategy_ledger_bytes": strategy_ledgers.ledger_bytes(work), **describe(report)}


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
        "equity_usd": report["account"]["equity_usd"],
        "open_positions": report["account"]["open_position_count"],
        "closed_positions": report["account"]["closed_position_count"],
        "account_risk": report["market"].get("account_risk"),
    }


def verify_cycle(
    remote: str, work: Path, expected: str, *, registry: Mapping[str, object],
    clock: Callable[[], int] = clock_ms,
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
    check_account(report, registered=bool(validate_strategy_registry(registry)))
    ledgers = []
    for name in check_additions(work, report["coordinator"]["sequence"]):
        own = strategy_ledgers.open_ledger(work, name)
        require(latest_committed_slot(own, current_slot=limit, before_external=lambda: None)
                == slot, "Strategy ledger is not at the account's slot")
        entry = committed_report(own, slot)
        check_account(entry, registered=True)
        ledgers.append(strategy_ledgers.describe(entry))
    require(remote_head(work, remote) == expected, "Paper ref moved")
    return {"status": "REMOTE_ACCOUNT_VERIFIED", "commit": expected,
            "strategy_ledgers": ledgers, **describe(report)}


def context_reader(client: object, clock: Callable[[], int] = clock_ms) -> partial:
    breadth = json.loads((ROOT / BREADTH).read_text(encoding="utf-8"))
    return partial(update_daily_context, clock=clock, get_klines=client.get_klines,
                   members=breadth["membership"]["instruments"])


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
    registry = json.loads((ROOT / REGISTRY).read_text(encoding="utf-8"))
    if stage == "verify":
        result = verify_cycle(REMOTE, work, os.environ.get("EXPECTED", ""), registry=registry)
    else:
        sent = 0

        def before_send() -> None:
            nonlocal sent
            cap = (MAX_REQUESTS + MAX_POSITION_REQUESTS + MAX_LEDGER_REQUESTS
                   + (MAX_CONTEXT_REQUESTS if context_enabled else 0))
            require(sent < cap, "Request cap")
            sent += 1

        client = CloudPaperPionexPublicClient(before_send=before_send)
        result = run_cycle(
            REMOTE, work, client=client,
            registry=registry, strategies=load_qualified_strategies(registry, ROOT),
            pairs=load_pair_rules(ROOT), provenance=provenance,
            daily_context=context_reader(client) if context_enabled else None,
        )
    print(json.dumps(result, sort_keys=True))
    if result.get("decision") == "REVIEW_REQUIRED":
        print("::warning::Paper slot needs review: " + ", ".join(result["reasons"]))
    for row in result.get("strategy_ledgers", ()):
        if row.get("reason"):
            print(f"::warning::Strategy ledger {row['ledger']} {row['status']}: {row['reason']}")
    if result.get("strategy_ledger_bytes", 0) > strategy_ledgers.MAX_BYTES * 0.8:
        print("::warning::Strategy ledgers are over 80% full. They stop at 100%")
    if result.get("ledger_bytes", 0) > MAX_BYTES * 0.8:
        print("::warning::Paper ledger is over 80% full. Positions stop being managed at 100%")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"commit={result.get('commit', '')}\n")
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write(f"### Paper {stage}\n\n```json\n"
                      + json.dumps(result, indent=2, sort_keys=True) + "\n```\n")


if __name__ == "__main__":
    main()
