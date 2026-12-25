from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from crypto_autopilot.exchanges.pionex_public import PionexAPIError
from crypto_autopilot.models import Candle
from crypto_autopilot.research import new_listing_analyst_v0_1 as listing
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import run_research_traders_v0_1 as runner  # noqa: E402
from test_research_traders_v0_1 import FakeClient, walk  # noqa: E402

CONFIG, LISTINGS = runner.load(runner.LEAGUE), runner.load(runner.LISTINGS)
STEP, DAY = traders.STEP_MS, traders.DAY_MS
START, FIRST = utc_ms(LISTINGS["start_utc"]), utc_ms(CONFIG["candles_from_utc"])
OLD = CONFIG["coins"][:24]
OLDER = {coin: walk(seed, 100) for seed, coin in enumerate(OLD)}
RULE = (0.001, 0.001, 1e12, 1.0)
LISTED = START + 10 * 3_600_000


def falling(listed: int = LISTED, *, days: int = 20, volume: float = 5_000.0) -> list[Candle]:
    """A coin that loses 0.1 percent every quarter of an hour for its first days."""
    rows, price = [], 100.0
    for i in range(days * 96):
        rows.append(Candle(listed + i * STEP, price, price, price * 0.999, price * 0.999, volume))
        price *= 0.999
    return rows


def account(now: int, new: dict[str, list[Candle]]) -> dict:
    # The made-up prices are far from the real ones, so the real steps would be too coarse.
    config = {**CONFIG, "order_rules": {"coins": dict.fromkeys(OLD, (0.001, 0.001, 1e9, 1))}}

    def known(coin, rows, first):
        rows = tuple(c for c in rows if first <= c.time_ms and c.time_ms + STEP <= now)
        return traders.RunningSeries(coin + "_USDT_PERP", rows, ()) if rows else None

    coins = {}
    for coin, rows in new.items():
        first = listing.first_whole_day(rows[0].time_ms // DAY * DAY, rows[0].time_ms)
        coins[coin] = listing.NewCoin(first, RULE, known(coin, rows, first))
    return runner.simulate_listings(
        LISTINGS, config, {coin: known(coin, rows, FIRST) for coin, rows in OLDER.items()}, coins)


def test_the_rules_are_those_of_the_finished_plan() -> None:
    analyst = runner.load_listing_analyst(LISTINGS)
    assert (analyst.setting.holding_days, analyst.setting.places) == (14, 10)
    receipt = runner.load(LISTINGS["authority_receipt"])
    assert receipt["analyst"] == analyst.analyst_id and receipt["config"] == runner.LISTINGS
    assert set(CONFIG["coins"]) <= set(LISTINGS["known_perpetuals"])
    assert not any(LISTINGS["authority"].values())


def test_a_new_coin_is_sold_after_its_first_whole_day_for_two_weeks() -> None:
    rows = {"NEWCOIN": falling()}
    entry = START + 2 * DAY  # Listed during the first day, so the second one is the first whole.
    assert account(entry - STEP, rows)["open"] == []
    row = account(entry + 5 * STEP, rows)
    [trade] = row["open"]
    price = {c.time_ms: c.open for c in rows["NEWCOIN"]}
    assert trade["side"] == "SHORT" and trade["enteredAtMs"] == entry
    assert trade["entryPrice"] == price[entry]
    assert trade["notionalUsd"] == pytest.approx(500, abs=100)  # Half of the account in ten places.
    assert row["hedgeNotionalUsd"] == pytest.approx(500, abs=60)
    row = account(entry + 15 * DAY + STEP, rows)
    [trade] = row["closed"]
    assert row["open"] == [] and row["hedgeNotionalUsd"] == 0
    assert trade["exitedAtMs"] == entry + 14 * DAY and trade["exitReason"] == "new_listing"
    assert trade["exitPrice"] == price[entry + 14 * DAY] and trade["netPnlUsd"] > 0
    assert row["closedCount"] == row["winCount"] == 1
    assert row["equityUsd"] == pytest.approx(
        10_000 + trade["netPnlUsd"] + row["hedgePnlUsd"], abs=0.01)


def test_an_older_or_thin_coin_is_not_sold() -> None:
    now = START + 6 * DAY + STEP
    assert account(now, {"NEWCOIN": falling(volume=1.0)})["open"] == []
    # A coin whose first whole day ended before the start is too late.
    assert account(now, {"NEWCOIN": falling(START - DAY)})["open"] == []
    assert account(START - DAY, {})["equityUsd"] == 10_000


def test_a_later_run_does_not_change_what_already_happened() -> None:
    rows = {"NEWCOIN": falling(), "SECOND": falling(START + 4 * DAY, days=16)}
    old, new = account(START + 7 * DAY + 3 * STEP, rows), account(START + 21 * DAY + STEP, rows)
    assert old["days"] == new["days"][:7] and len(new["days"]) == 21
    assert {t["coin"]: t["enteredAtMs"] for t in new["closed"]} == {
        # A coin listed at midnight has a whole first day.
        "NEWCOIN": START + 2 * DAY, "SECOND": START + 5 * DAY}


class Client(FakeClient):
    def __init__(self, candles, symbols, now, broken=()):
        super().__init__({c: [x for x in rows if x.time_ms <= now] for c, rows in candles.items()},
                         broken)
        self.symbols = symbols

    def rows(self, path, key, **params):
        return [{"symbol": f"{coin}_USDT_PERP", "status": "TRADING", "baseCurrency": coin,
                 "baseStep": "1", "minSizeMarket": "1", "maxSizeMarket": "1000000",
                 "minNotional": "1"} for coin in self.symbols]

    def get_klines(self, symbol, interval, *, limit, end_time_ms=None):
        if interval != "1D":
            return super().get_klines(symbol, interval, limit=limit, end_time_ms=end_time_ms)
        rows = self.candles[symbol.split("_")[0]]
        return [c for c in rows if c.time_ms == rows[0].time_ms // DAY * DAY] or [
            Candle(rows[0].time_ms // DAY * DAY, 1, 1, 1, 1, 1)]


def test_only_new_crypto_coins_are_found_and_read_until_they_are_closed(tmp_path: Path) -> None:
    candles = {"NEWCOIN": falling(), "RETURNED": falling(START - 30 * DAY)}
    symbols = ["BTC", "NEWCOIN", "RETURNED", "STOCKX"]
    now, end = START + 3 * DAY + STEP, utc_ms(CONFIG["end_utc"])

    def refresh(at, broken=()):
        client = Client(candles, symbols, at, broken)
        return *runner.refresh_listings(client, tmp_path, LISTINGS, at, end), client.calls

    new, known, failed, _ = refresh(now)
    assert list(new) == ["NEWCOIN"] and new["NEWCOIN"].first_ms == START + DAY and not failed
    assert known == {"NEWCOIN": now}
    # A failed read keeps what is known and says so.
    _, known, failed, _ = refresh(now + 4 * STEP, ("NEWCOIN",))
    assert known == {"NEWCOIN": now} and failed == ["NEWCOIN"]
    new, known, _, _ = refresh(START + 16 * DAY + 4 * STEP)
    assert known and new["NEWCOIN"].series.end_ms == START + 16 * DAY + 4 * STEP
    new, known, failed, calls = refresh(START + 18 * DAY)
    assert (known, failed, calls) == ({}, [], 0) and new["NEWCOIN"].series


def test_an_unreadable_list_does_not_stop_the_league(tmp_path: Path) -> None:
    class Broken(Client):
        def rows(self, *args, **params):
            raise PionexAPIError("unavailable")

    new, known, failed = runner.refresh_listings(
        Broken({}, [], START), tmp_path, LISTINGS, START, START + DAY)
    assert (new, known) == ({}, {}) and len(failed) == 1


def test_the_league_records_it_from_its_own_start_and_nothing_else_changes(tmp_path: Path) -> None:
    config = {**CONFIG, "coins": OLD, "analysts": [
        row for row in CONFIG["analysts"] if row["id"] in ("breakout-1h", "long-short-10")]}
    candles = {**OLDER, "NEWCOIN": falling()}

    def run(name, now, listings, broken=()):
        remote = tmp_path / f"{name}.git"
        if not remote.exists():
            subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        view = runner.run(config, client=Client(candles, ["NEWCOIN"], now, broken), now_ms=now,
                          state=tmp_path / name, market=tmp_path / name / "market",
                          remote=str(remote), provenance={}, listings=listings)

        def day(date):
            text = subprocess.run(
                ["git", "--git-dir", str(remote), "show", f"{config['branch']}:days/{date}.json"],
                check=True, capture_output=True, text=True).stdout
            return json.loads(text)["traders"]
        return view, day

    view, day = run("with", START + 3 * DAY + 2 * STEP, LISTINGS)
    other, plain = run("without", START + 3 * DAY + 2 * STEP, None)
    assert view["traders"] == other["traders"] and view["control"] == other["control"]
    [row] = view["lateTraders"]
    assert row["startMs"] == START and [t["coin"] for t in row["open"]] == ["NEWCOIN"]
    assert set(day("2026-12-25")) == set(plain("2026-12-25")) == {
        "breakout-1h", "long-short-10", "equal-split"}
    assert set(day("2026-12-26")) - set(plain("2026-12-26")) == {"new-listing-short"}
    # The next day waits until the new coin can be read again.
    view, _ = run("with", START + 4 * DAY + 2 * STEP, LISTINGS, ("NEWCOIN",))
    assert view["record"]["addedDays"] == [] and view["failedCoins"] == ["NEWCOIN"]
    view, _ = run("with", START + 4 * DAY + 6 * STEP, LISTINGS)
    assert view["record"]["addedDays"] == ["days/2026-12-29.json"]
    assert view["record"]["changedDays"] == []
