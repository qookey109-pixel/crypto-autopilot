"""Update the research traders, or the research league, from public Pionex candles.

Keeps the candles of earlier runs, asks Pionex only for new ones and calculates every
trader again from the fixed start. Complete days go to an append-only branch. The
view for the dashboard stays in the Actions cache. It needs no key and never reads or
writes the Paper account.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from run_coin_plans_v0_1 import PlanClient, RunStopped
from run_github_paper_remote_pilot_v0_1 import REMOTE, REPO, SHA, check_paper_push, git
from run_trend_family_evaluation_v0_1 import load_plan

from crypto_autopilot.exchanges.pionex_public import PionexAPIError
from crypto_autopilot.exchanges.pionex_usdt_pairs import PERP_SUFFIX, load_pair_rules
from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.models import Candle
from crypto_autopilot.research import hedged_funding_analyst_v0_1 as hedge
from crypto_autopilot.research import new_listing_analyst_v0_1 as listing
from crypto_autopilot.research import research_head_trader_v0_1 as head_trader
from crypto_autopilot.research import research_league_v0_1 as league
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research.trend_family_evaluation_v0_1 import risk_from_config, utc_ms

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "config/research_traders_v0_1.json"
LEAGUE = "config/research_league_v0_1.json"
HEADS = "config/research_head_traders_v0_1.json"
LISTINGS = "config/research_new_listing_v0_1.json"
VIEW_SCHEMAS = {CONFIG: "qookey-research-traders-view-v0.1",
                LEAGUE: "qookey-research-league-view-v0.1"}
STEP_MS, DAY_MS, SPOT_STEP_MS = traders.STEP_MS, traders.DAY_MS, hedge.BAR_MS
PAGE = 500
DAY_FILE = re.compile(r"days/\d{4}-\d{2}-\d{2}\.json")
README = ("Virtual trades of strategies that have not passed validation. Research only.\n"
          "Append-only. No real funds or orders, and no input for the Paper account.\n")
PROVIDER_ERRORS = (PionexAPIError, OSError, ValueError, KeyError, TypeError)
SAFETY_BOUNDARY = {
    "strategyValidated": False, "paperAccountInput": False, "holdoutEvaluated": False,
    "strategyPromotionAuthorized": False, "realMoneyOrderAuthorized": False,
    "liveTradingAuthorized": False,
}


def require(ok: object, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def load(path: str) -> dict[str, Any]:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def write(path: Path, value: object, **options: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, **options) + "\n",
                    encoding="utf-8")


def load_traders(config: Mapping[str, Any]) -> tuple[traders.Trader, ...]:
    registry = load("config/strategy_research_loop_v0_1.json")
    plans = {entry["plan"]: load_plan(entry["plan"]) for entry in config["traders"]}
    loaded = tuple(traders.load_trader(entry, plans[entry["plan"]], registry)
                   for entry in config["traders"])
    require(len({trader.trader_id for trader in loaded}) == len(loaded), "Repeated trader")
    return loaded


def load_analysts(
    config: Mapping[str, Any],
) -> tuple[league.Analyst, ...]:
    registry, plans, loaded = load("config/strategy_research_loop_v0_1.json"), {}, []
    for entry in config["analysts"]:
        if entry["kind"] == "RANKING":
            loaded.append(league.Ranking(entry["id"], entry["name"], **{
                key: entry[key] for key in ("lookback_days", "coins", "leverage", "short_weakest",
                                            "market_average_days")}))
            continue
        plan = plans.setdefault(entry["plan"], load_plan(entry["plan"]))
        if entry["kind"] == "FUNDING_RANKING":
            loaded.append(league.FundingRanking(entry["id"], entry["name"], entry["candidate_id"],
                                                plan))
            continue
        if entry["kind"] == "HEDGED":
            loaded.append(hedge.HedgedFunding(entry["id"], entry["name"], entry["candidate_id"],
                                              plan, tuple(entry["coins"])))
            continue
        loaded.append(traders.load_trader(entry, plan, registry))
    require(len({row["id"] for row in config["analysts"]}) == len(loaded), "Repeated analyst")
    return tuple(loaded)


def simulate(
    config: Mapping[str, Any], series: Mapping[str, traders.RunningSeries],
    heads: Mapping[str, Any] | None = None, older: head_trader.Older | None = None,
    spot: Mapping[str, list[Candle]] | None = None,
) -> list[dict[str, Any]]:
    start, end = utc_ms(config["start_utc"]), utc_ms(config["end_utc"])
    risk = risk_from_config(load("config/strategy_v0_1.json"))
    if "analysts" in config:
        rows = league.simulate(load_analysts(config), series, config=config, start_ms=start,
                               end_ms=end, risk=risk, spot=spot)
        if heads:
            rows += head_trader.simulate(
                heads, load(heads["table"]), series, older or {}, league_config=config,
                start_ms=start, end_ms=end, risk=risk)
        return rows
    return traders.simulate(
        load_traders(config), series, start_ms=start, end_ms=end,
        capital=float(config["virtual_equity_usd"]), cost=config["costs_bps_per_side"], risk=risk)


def load_listing_analyst(listings: Mapping[str, Any]) -> listing.NewListingShort:
    entry = listings["analyst"]
    analyst = listing.NewListingShort(entry["id"], entry["name"], entry["candidate_id"],
                                      load_plan(entry["plan"]))
    require(analyst.setting.setting_id == entry["candidate_id"], "The new-coin setting changed")
    return analyst


def simulate_listings(
    listings: Mapping[str, Any], config: Mapping[str, Any],
    series: Mapping[str, traders.RunningSeries], new: Mapping[str, listing.NewCoin],
) -> dict[str, Any]:
    return listing.account(
        load_listing_analyst(listings), series, new,
        capital=float(config["virtual_equity_usd"]), start_ms=utc_ms(listings["start_utc"]),
        end_ms=utc_ms(config["end_utc"]), cost=config["costs_bps_per_side"],
        ranking_rules=config["account_rules"]["ranking"],
        order_rules=config["order_rules"]["coins"],
        minimum_change_usd=listings["minimum_change_usd"])


def new_rows(
    read: Callable[[int | None], list[list[float]]], stored: list[list[float]], first_ms: int,
) -> list[list[float]]:
    """Page back until the stored rows or the first needed time. Stored rows never change."""
    known = stored[-1][0] if stored else first_ms - 1
    found: dict[float, list[float]] = {}
    end = None
    while True:
        page = read(end)
        fresh = [row for row in page if row[0] > known and row[0] not in found]
        found.update((row[0], row) for row in fresh)
        if len(fresh) < len(page) or not page:
            break
        end = int(min(row[0] for row in page)) - 1
    return [*stored, *(found[key] for key in sorted(found))]


def update_coin(
    client: PlanClient, symbol: str, saved: Mapping[str, list], *, now_ms: int,
    candles_from_ms: int, funding_from_ms: int,
) -> dict[str, list]:
    def candles(end: int | None) -> list[list[float]]:
        return [[c.time_ms, c.open, c.high, c.low, c.close, c.volume]
                for c in client.get_klines(symbol, "15M", limit=PAGE, end_time_ms=end)
                if c.time_ms + STEP_MS <= now_ms]

    def funding(end: int | None) -> list[list[float]]:
        return [[row.funding_time_ms, row.funding_rate]
                for row in client.get_funding_rates(symbol, limit=100, end_time_ms=end)
                if row.funding_time_ms <= now_ms]

    output = dict(saved)
    # Funding first. Candles without their funding would show a result that changes later.
    if now_ms >= funding_from_ms:
        output["funding"] = new_rows(funding, saved.get("funding", []), funding_from_ms)
    output["candles"] = new_rows(candles, saved.get("candles", []), candles_from_ms)
    return output


def update_spot(
    client: PlanClient, symbol: str, saved: list[list[float]], *, now_ms: int,
    candles_from_ms: int,
) -> list[list[float]]:
    """Add the new 4-hour spot candles of one coin. The last one may still be running.

    A position closes after one day without spot candles. A failed read therefore stops this
    coin for at most one day, so that it cannot change a day that is stored.
    """
    def candles(end: int | None) -> list[list[float]]:
        return [[c.time_ms, c.open, c.high, c.low, c.close, c.volume]
                for c in client.get_klines(symbol, "4H", limit=PAGE, end_time_ms=end)
                if c.time_ms <= now_ms]

    try:
        return new_rows(candles, saved, candles_from_ms)
    except PROVIDER_ERRORS:
        if not saved or now_ms < saved[-1][0] + SPOT_STEP_MS + DAY_MS:
            raise
        return saved


def running_series(
    coin: str, saved: Mapping[str, list], first_ms: int,
) -> traders.RunningSeries | None:
    """The stored candles of one coin up to the first missing one."""
    symbol = f"{coin}_USDT_PERP"
    candles = traders.unbroken(
        [Candle(int(row[0]), *row[1:]) for row in saved.get("candles", [])], first_ms)
    return traders.RunningSeries(
        symbol, candles, traders.funding_points(symbol, saved.get("funding", []))
    ) if candles else None


def refresh(
    client: PlanClient, folder: Path, config: Mapping[str, Any], now_ms: int,
) -> tuple[dict[str, traders.RunningSeries], dict[str, list[Candle]], list[str]]:
    """Read what is new for every coin. A failed coin keeps what it had."""
    first, start, end = (utc_ms(config[name]) for name in
                         ("candles_from_utc", "start_utc", "end_utc"))
    funding_from = start - int(config.get("funding_days_before_start", 0)) * DAY_MS
    hedged = {coin for row in config.get("analysts", ()) if row["kind"] == "HEDGED"
              for coin in row["coins"]}
    series, spot, failed = {}, {}, []
    for coin in config["coins"]:
        path, symbol = folder / f"{coin}.json", f"{coin}_USDT_PERP"
        saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        spot_path = folder / "spot" / path.name
        prices = json.loads(spot_path.read_text(encoding="utf-8")) if spot_path.is_file() else []
        try:
            if coin in hedged:
                prices = update_spot(client, f"{coin}_USDT", prices, now_ms=min(now_ms, end),
                                     candles_from_ms=first)
                write(spot_path, [row for row in prices if row[0] + SPOT_STEP_MS <= now_ms],
                      separators=(",", ":"))
            saved = update_coin(client, symbol, saved, now_ms=min(now_ms, end),
                                candles_from_ms=first, funding_from_ms=funding_from)
            write(path, saved, separators=(",", ":"))
        except (RunStopped, *PROVIDER_ERRORS):
            failed.append(coin)
        if coin in hedged:
            spot[coin] = [Candle(int(row[0]), *row[1:]) for row in prices]
        if item := running_series(coin, saved, first):
            series[coin] = item
    return series, spot, failed


def find_new_coins(
    client: PlanClient, saved: dict[str, Any], listings: Mapping[str, Any],
) -> None:
    """Add the perpetuals that Pionex listed since the fixed list was read."""
    rules, known = load_pair_rules(ROOT), set(listings["known_perpetuals"])
    for row in client.rows("/api/v1/common/symbols", "symbols", type="PERP"):
        symbol = str(row["symbol"])
        coin = symbol.removesuffix(PERP_SUFFIX)
        if (coin == symbol or coin in known or coin in saved or coin in rules.exclude
                or row.get("status") != "TRADING"
                or rules.classify(coin, row.get("baseCurrency")) != "crypto"):
            continue
        days = client.get_klines(symbol, "1D", limit=PAGE)
        if days:
            saved[coin] = {
                "listedDayMs": min(day.time_ms for day in days),
                "orderRule": [float(row[key]) for key in
                              ("baseStep", "minSizeMarket", "maxSizeMarket", "minNotional")]}


def refresh_listings(
    client: PlanClient, folder: Path, listings: Mapping[str, Any], now_ms: int, end_ms: int,
) -> tuple[dict[str, listing.NewCoin], dict[str, int], list[str]]:
    """Read the new coins until their position is closed.

    The second value says how far each coin that is still needed is known. A day is not stored
    before that, so a failed read cannot store a wrong day.
    """
    start, holding = utc_ms(listings["start_utc"]), load_listing_analyst(listings).setting.holding_days
    path = folder / "coins.json"
    saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    new, known, failed = {}, {}, []
    try:
        find_new_coins(client, saved, listings)
    except (RunStopped, *PROVIDER_ERRORS):
        failed.append("the list of new coins")
    write(path, saved)
    for coin, about in saved.items():
        listed, symbol = about["listedDayMs"], coin + PERP_SUFFIX
        if listed < start - DAY_MS:
            continue  # It traded before the list was read, so it only came back.
        candle_path = folder / f"{coin}.json"
        rows = json.loads(candle_path.read_text(encoding="utf-8")) if candle_path.is_file() else {}

        def first_ms() -> int:
            candles = rows.get("candles")
            return listing.first_whole_day(listed, int(candles[0][0]) if candles else -1)

        leaves = listing.leaves_at(first_ms(), holding)
        needed = (not rows.get("candles") or rows["candles"][-1][0] < leaves) \
            and now_ms < leaves + 2 * DAY_MS
        if needed:
            try:
                rows = update_coin(client, symbol, rows, now_ms=min(now_ms, end_ms),
                                   candles_from_ms=listed, funding_from_ms=listed)
                write(candle_path, rows, separators=(",", ":"))
            except (RunStopped, *PROVIDER_ERRORS):
                failed.append(coin)
        first = first_ms()
        item = running_series(coin, rows, first)
        new[coin] = listing.NewCoin(first, tuple(about["orderRule"]), item)
        if needed and first <= now_ms:
            known[coin] = item.end_ms if item else first
    return new, known, failed


def older_bars(
    client: PlanClient, folder: Path, coins: list[str], heads: Mapping[str, Any], before_ms: int,
) -> head_trader.Older:
    """Read the bars before the stored candles once. They never change after that.

    Without them a choice could differ in a later run, so a failed read stops the run.
    """
    output = {}
    for coin in coins:
        path = folder / f"{coin}.json"
        if path.is_file():
            saved = json.loads(path.read_text(encoding="utf-8"))
        else:
            saved = {}
            for name, rule in heads["older_bars"].items():
                first = utc_ms(rule["from_utc"])
                saved[name] = [
                    [c.time_ms, c.open, c.high, c.low, c.close, c.volume]
                    for c in client.get_klines(f"{coin}_USDT_PERP", rule["interval"],
                                               limit=rule["bars"], end_time_ms=before_ms - 1)
                    if first <= c.time_ms < before_ms]
            write(path, saved, separators=(",", ":"))
        output[coin] = {name: [Candle(int(row[0]), *row[1:]) for row in rows]
                        for name, rows in saved.items()}
    return output


def remote_head(remote: str, ref: str) -> str | None:
    result = git(ROOT, "ls-remote", "--exit-code", remote, ref, check=False)
    if result.returncode == 2 and not result.stdout:
        return None
    fields = result.stdout.split()
    require(result.returncode == 0 and len(fields) == 2 and SHA.fullmatch(fields[0]),
            "Research branch not verified")
    return fields[0]


def record_days(
    remote: str, work: Path, config: Mapping[str, Any], rows: list[dict[str, Any]],
    series: Mapping[str, traders.RunningSeries], provenance: Mapping[str, str],
    twins: Sequence[Mapping[str, Any]] = (),
    also_known: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Store each complete day once and compare the stored ones with this calculation."""
    branch, start = config["branch"], utc_ms(config["start_utc"])
    ref, parent = "refs/heads/" + branch, remote_head(remote, "refs/heads/" + branch)
    if parent is None:
        git(ROOT, "init", "--initial-branch=" + branch, str(work))
        (work / "README.md").write_text(README, encoding="utf-8")
    else:
        git(ROOT, "clone", "--depth", "1", "--single-branch", "--branch", branch, remote, str(work))
        require(git(work, "rev-parse", "HEAD").stdout.strip() == parent, "Branch moved")
    git(work, "config", "user.name", "Research traders")
    git(work, "config", "user.email", "research-traders@users.noreply.github.com")

    # A day counts once every coin has a candle after it, or one day later without them. At
    # the last candle the engine closes open positions and charges for it, so the value of a
    # day that ends there would change in the next run.
    ends = [item.end_ms for item in series.values()]
    known = max(min([*ends, *(also_known or {}).values()]), max(ends) - DAY_MS)
    if known < utc_ms(config["end_utc"]):
        known -= STEP_MS
    complete = (known - start) // DAY_MS
    added, changed, accounts = [], [], []
    for number in range(min(complete, len(rows[0]["days"]))):
        day = start + number * DAY_MS
        name = f"days/{datetime.fromtimestamp(day / 1000, UTC).date()}.json"
        # An analyst that joined later has no value for the days before.
        joined = [row for row in rows if row.get("startMs", start) <= day]
        record = traders.day_record(joined, day, {
            coin: traders.candles_sha256(item, day) for coin, item in series.items()}, twins)
        if (work / name).is_file():
            stored = json.loads((work / name).read_text(encoding="utf-8"))
            if traders.differences(stored, record):
                changed.append(name)
                accounts += [{"day": name[5:15], **row}
                             for row in traders.changed_accounts(stored, record)]
        else:
            write(work / name, {**record, "run": dict(provenance)}, indent=1, sort_keys=True)
            added.append(name)
    if added:
        git(work, "add", "--", ".")
        git(work, "commit", "-m", f"Record {len(added)} research trader day(s) up to {added[-1]}")
        diff = git(work, "diff-tree", "--root", "-r", "--no-commit-id", "--name-status",
                   "--no-renames", "HEAD").stdout.splitlines()
        require(all(row.startswith("A\t") and (DAY_FILE.fullmatch(row[2:]) or row[2:] == "README.md")
                    for row in diff), "Research records are append-only")
        size = sum(path.stat().st_size for path in work.glob("days/*.json"))
        require(size <= config["limits"]["maximum_branch_bytes"], "Research record cap reached")
        commit = git(work, "rev-parse", "HEAD").stdout.strip()
        require(remote_head(remote, ref) == parent, "Competing research writer")
        pushed = git(work, "push", "--porcelain", remote, "HEAD:" + ref)
        check_paper_push(pushed.stdout, ref=ref, creating=parent is None)
        require(remote_head(remote, ref) == commit, "Unconfirmed research write")
        parent = commit
    return {"branch": branch, "commit": parent, "storedDays": len(list(work.glob("days/*.json"))),
            "addedDays": added, "changedDays": changed, "changedAccounts": accounts}


def build_view(
    config: Mapping[str, Any], rows: list[dict[str, Any]],
    series: Mapping[str, traders.RunningSeries], failed: list[str], now_ms: int,
) -> dict[str, Any]:
    start, capital = utc_ms(config["start_utc"]), float(config["virtual_equity_usd"])
    through = {coin: item.end_ms for coin, item in series.items()}
    # The league's last account is its control. It only repeats the positions of the others.
    controls = [row for row in rows if row["id"] == config.get("control", {}).get("id")]
    heads = [row for row in rows if "coinsNow" in row]
    # Another start means another period, so these accounts are not ranked with the others.
    late = [row for row in rows if "startMs" in row]
    rows = [row for row in rows if row not in (*controls, *heads, *late)]
    recent = slice(None, -traders.RECENT_TRADES - 1, -1)
    held = []
    for item in series.values():
        window = [c for c in item.candles if c.time_ms >= start]
        held.append(window[-1].close / window[0].open - 1 if window else 0.0)
    return {
        "schema": VIEW_SCHEMAS[LEAGUE if "analysts" in config else CONFIG], "authority": False, "mode": "RESEARCH_PAPER_ONLY",
        "status": "READY" if now_ms >= start else "WAITING", "source": "PIONEX_PUBLIC",
        "generatedAtMs": now_ms, "startMs": start, "endMs": utc_ms(config["end_utc"]),
        "dataThroughMs": max(through.values(), default=None),
        "coins": config["coins"], "failedCoins": failed,
        "lateCoins": sorted(coin for coin in config["coins"]
                            if through.get(coin, 0) < max(through.values(), default=0)),
        "initialEquityUsd": capital, "costsBpsPerSide": config["costs_bps_per_side"],
        "minimumClosedTrades": config["minimum_closed_trades_to_compare"],
        "buyAndHoldPct": round(sum(held) / len(held) * 100, 4) if held else None,
        "overview": traders.overview(rows, capital),
        "traders": [{**row, "closed": row["closed"][recent]} for row in rows],
        **({"headTraders": [{**row, "closed": row["closed"][recent]} for row in heads]}
           if heads else {}),
        **({"lateTraders": [{**row, "closed": row["closed"][recent]} for row in late]}
           if late else {}),
        **({"control": controls[0], "accountRules": config["account_rules"]} if controls else {}),
        "safetyBoundary": SAFETY_BOUNDARY,
    }


def run(
    config: Mapping[str, Any], *, client: PlanClient, state: Path, now_ms: int,
    remote: str | None, provenance: Mapping[str, str], market: Path | None = None,
    heads: Mapping[str, Any] | None = None, listings: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    folder = market or state / "market"
    series, spot, failed = refresh(client, folder, config, now_ms)
    require(set(series) == set(config["coins"]), "A coin has no candles yet")
    older = older_bars(client, folder / "older", config["coins"], heads,
                       utc_ms(config["candles_from_utc"])) if heads else None
    rows = simulate(config, series, heads, older, spot)
    waiting: dict[str, int] = {}
    if listings:
        new, waiting, missed = refresh_listings(client, folder / "new", listings, now_ms,
                                                utc_ms(config["end_utc"]))
        failed += missed
        rows.append(simulate_listings(listings, config, series, new))
    view = build_view(config, rows, series, failed, now_ms)
    if remote is not None:
        with tempfile.TemporaryDirectory() as folder:
            view["record"] = record_days(remote, Path(folder) / "record", config, rows, series,
                                         provenance, also_known=waiting)
    write(state / "view.json", view, separators=(",", ":"))
    return view


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", choices=(CONFIG, LEAGUE), default=CONFIG)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--market", type=Path, help="candles, when they are kept elsewhere")
    parser.add_argument("--record", action="store_true", help="write complete days to the branch")
    args = parser.parse_args()
    config = load(args.config)
    require(config["status"] == "OWNER_APPROVED_RESEARCH_ONLY"
            and not any(config["authority"].values()), "Research scope changed")
    heads = load(HEADS) if args.config == LEAGUE else None
    if heads:
        require(heads["status"] == "OWNER_APPROVED_RESEARCH_ONLY" and heads["league"] == LEAGUE
                and not any(heads["authority"].values()), "Head trader scope changed")
    listings = load(LISTINGS) if args.config == LEAGUE else None
    if listings:
        require(listings["status"] == "OWNER_APPROVED_RESEARCH_ONLY"
                and listings["league"] == LEAGUE and not any(listings["authority"].values()),
                "New listing scope changed")
    provenance = {}
    if args.record:
        fixed = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": REPO,
                 "GITHUB_REF": "refs/heads/main"}
        require(all(os.environ.get(key) == value for key, value in fixed.items()),
                "Only main can record")
        provenance = {"mainSha": os.environ["GITHUB_SHA"], "githubRunId": os.environ["GITHUB_RUN_ID"],
                      "configSha256": sha256_json(config)}
        if heads:
            provenance |= {"headTradersSha256": sha256_json(heads),
                           "strategyTableSha256": sha256_json(load(heads["table"]))}
        if listings:
            provenance["newListingSha256"] = sha256_json(listings)
    limits = config["limits"]
    client = PlanClient(
        request_limit=limits["requests_per_run"],
        failure_limit=limits["stop_after_consecutive_failures"],
        requests_per_second=limits["requests_per_second"])
    view = run(config, client=client, state=args.state, now_ms=time.time_ns() // 1_000_000,
               remote=REMOTE if args.record else None, provenance=provenance, market=args.market,
               heads=heads, listings=listings)
    record = view.get("record", {})
    for name in view["failedCoins"]:
        print(f"::warning::No new candles for {name}: {client.stopped_by or 'read failed'}")
    for name in record.get("changedDays", ()):
        print(f"::warning::{name} differs from the stored record. The stored one is kept.")
    print(json.dumps({
        "status": view["status"], "requests": client.requests, "record": record,
        "overview": view["overview"], "buyAndHoldPct": view["buyAndHoldPct"],
        "returnPct": {row["id"]: row["returnPct"]
                      for row in [*view["traders"], *view.get("headTraders", ()),
                                   *view.get("lateTraders", ())]},
        "headTradersNow": {row["id"]: row["coinsNow"] for row in view.get("headTraders", ())}},
        ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
