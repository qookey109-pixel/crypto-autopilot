from __future__ import annotations

import json
from pathlib import Path

import pytest

from crypto_autopilot.research import research_traders_v0_1 as traders
from scripts import build_daily_brief as daily

DAY, HOUR = daily.DAY_MS, daily.HOUR_MS
START = 1_798_070_400_000
NOW = START + 2 * DAY + HOUR
SAFE = {"liveTradingAuthorized": False}


def account(name: str, equity: float, days: list[float], mark: float = 100.0) -> dict:
    trades = [{"coin": coin, "netPnlUsd": (equity - 10_000) / 3, "markPrice": mark,
               "enteredAtMs": START + HOUR, "entryPrice": 100.0} for coin in "ABC"]
    return {"id": name, "name": name.upper(), "equityUsd": equity,
            "returnPct": (equity / 10_000 - 1) * 100, "closedCount": 0, "closed": [], "open": trades,
            "days": [{"atMs": START + (i + 1) * DAY, "equityUsd": value} for i, value in enumerate(days)]}


def contest(*rows: dict, **changes: object) -> dict:
    return {"authority": False, "safetyBoundary": SAFE, "status": "READY", "generatedAtMs": NOW,
            "dataThroughMs": NOW - HOUR, "startMs": START, "endMs": START + 100 * DAY,
            "initialEquityUsd": 10_000, "minimumClosedTrades": 30, "traders": list(rows),
            "control": {"id": "split", "name": "SPLIT", "returnPct": 0.5}, **changes}


def paper(equity: list[float], realized: float) -> dict:
    return {"authority": False, "safetyBoundary": SAFE, "status": "READY",
            "decisions": {"recent": [{"decidedAtMs": NOW - HOUR}]},
            "equity": [{"atMs": START + i * DAY, "equityUsd": value} for i, value in enumerate(equity)],
            "account": {"initialEquityUsd": 10_000, "equityUsd": equity[-1],
                        "realizedPnlUsd": realized, "unrealizedPnlUsd": 0}}


GOOD = [account("a", 10_100, [10_000, 10_100]), account("b", 9_900, [10_000, 9_950]),
        account("c", 10_200, [10_050, 10_150])]


@pytest.fixture
def site(tmp_path: Path):
    def write(**views: dict) -> Path:
        plans = {"authority": False, "safetyBoundary": SAFE, "status": "READY", "generatedAtMs": NOW,
                 "pricesAtMs": NOW, "coins": [{"id": c, "file": c, "price": 100.5, "market": "PERP"} for c in "ABC"]}
        smart = {"authority": False, "safetyBoundary": SAFE, "status": "READY", "readAtMs": NOW}
        views = {"LEAGUE": contest(*GOOD), "SCORES": contest(*GOOD), "FIXED": contest(*GOOD),
                 "PLANS": plans, "SMART": smart, "PAPER": paper([10_000, 10_000], 0), **views}
        for name, data in views.items():
            path = tmp_path / "data" / f"{daily.FILES[name]}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data), encoding="utf-8")
        bars = tmp_path / "data/coin-plans/bars"
        bars.mkdir(exist_ok=True)
        for coin in "AB":  # C has no bars, which is no fault.
            (bars / f"{coin}-4H.json").write_text(json.dumps(
                {"startMs": START, "stepMs": 4 * HOUR, "bars": [[100, 101, 99, 100, 1]] * 12}))
        return tmp_path
    return write


def states(brief: dict) -> dict:
    return {row["id"]: row["state"] for row in brief["sources"]}


def test_ranks_the_analysts_and_finds_nothing_wrong_with_good_results(site) -> None:
    brief = daily.build(site(), NOW)
    assert brief["anomalies"] == [] and set(states(brief).values()) == {"READY"}
    league = brief["league"]
    assert [row["name"] for row in league["best"]] == ["C", "A", "B"]
    assert league["best"][0]["dayPct"] == pytest.approx(0.995, abs=1e-3)
    assert (league["aboveControl"], league["tooFewTrades"], league["last"]["name"]) == (2, 3, "B")
    # The time of the newest candle counts, not only that of the run.
    assert brief["sources"][0]["updatedAtMs"] == NOW - HOUR


@pytest.mark.parametrize(("row", "kind"), [
    (account("x", 14_000, [10_000, 14_000]), "JUMP"),
    ({**account("x", 10_100, [10_000, 10_100]), "equityUsd": 10_150}, "MONEY"),
    (account("x", 10_100, [10_000, 10_100], mark=112.0), "PRICE"),
])
def test_names_the_analyst_whose_result_contradicts_itself(site, row: dict, kind: str) -> None:
    [found] = daily.build(site(LEAGUE=contest(*GOOD, row)), NOW)["anomalies"]
    assert (found["source"], found["kind"], found["names"]) == ("LEAGUE", kind, ["X"])


def test_a_trade_outside_the_bar_of_its_time_is_impossible(site) -> None:
    """On 2026-12-24 four analysts read 15-minute candles as four-hour ones."""
    row = account("x", 10_100, [10_000, 10_100])
    for trade in row["open"][:2]:
        trade["entryPrice"] = 103.0
    [found] = daily.build(site(LEAGUE=contest(*GOOD, row)), NOW)["anomalies"]
    assert (found["kind"], found["names"], found["sinceMs"]) == ("PRICE", ["X"], START + HOUR)
    row["open"][0]["entryPrice"] = 100.0
    row["closed"], row["closedCount"] = [row["open"].pop(0) | {
        "exitedAtMs": START + 48 * HOUR, "exitPrice": 100.0}], 1
    assert daily.build(site(LEAGUE=contest(*GOOD, row)), NOW)["anomalies"] == []


def test_an_analyst_that_joined_later_is_checked_but_not_ranked(site) -> None:
    row = {**account("x", 10_100, [10_150]), "startMs": START + DAY, "hedgePnlUsd": 60.0}
    for trade in row["open"]:
        trade["netPnlUsd"] = 40 / 3
    row["days"][0]["atMs"] = START + 2 * DAY
    brief = daily.build(site(LEAGUE=contest(*GOOD, lateTraders=[row])), NOW)
    assert brief["anomalies"] == [] and brief["league"]["analysts"] == 3
    row["hedgePnlUsd"] = 0.0
    [found] = daily.build(site(LEAGUE=contest(*GOOD, lateTraders=[row])), NOW)["anomalies"]
    assert (found["kind"], found["names"]) == ("MONEY", ["X"])


def test_a_jump_leaves_the_alert_after_two_days(site) -> None:
    old = account("x", 14_000, [14_000, 14_000, 14_000, 14_000])
    late = contest(*GOOD, old, dataThroughMs=START + 5 * DAY)
    assert daily.contest_anomalies("LEAGUE", late, daily.Prices(Path(), None)) == []


def test_a_stored_day_may_differ_by_rounding_but_not_by_money() -> None:
    def record(**equity: float) -> dict:
        return {"traders": {name: {"equityUsd": value, "closed": []} for name, value in equity.items()}}

    accounts = traders.changed_accounts(
        record(a=10_000.0, b=9_901.1, gone=1.0), record(a=10_000.5, b=10_000.0, joined=1.0))
    assert accounts == [{"id": "a", "changeUsd": 0.5}, {"id": "b", "changeUsd": 98.9}]
    assert traders.changed_accounts(record(a=10_000.0), record(a=10_000.0005)) == []
    view = contest(*GOOD, record={"changedAccounts": [{"day": "2026-12-24", **row} for row in accounts]})
    [found] = daily.contest_anomalies("LEAGUE", view, daily.Prices(Path(), None))
    assert (found["kind"], found["names"], found["sinceMs"]) == ("RECALCULATED", ["B"], START)


def test_checks_the_simulated_account(site) -> None:
    brief = daily.build(site(PAPER=paper([10_000, 10_000, 6_000], 0)), NOW)
    assert [(row["source"], row["kind"]) for row in brief["anomalies"]] == [
        ("PAPER", "JUMP"), ("PAPER", "MONEY")]


def test_a_broken_source_is_named_and_does_not_stop_the_others(site) -> None:
    broken = contest({"id": "a"})
    brief = daily.build(site(LEAGUE=broken, SCORES={"status": "NOT_BUILT", "authority": False, "safetyBoundary": SAFE},
                             PAPER={**paper([10_000], 0), "status": "UNVERIFIED"},
                             FIXED={**contest(*GOOD), "authority": True}), NOW)
    assert states(brief) == {"LEAGUE": "UNREADABLE", "SCORES": "MISSING", "FIXED": "UNREADABLE",
                             "PLANS": "READY", "PAPER": "UNVERIFIED", "SMART": "READY"}
    assert brief["league"] is None and brief["anomalies"] == []


def test_data_that_is_gone_is_a_fault_and_not_a_first_result_that_is_awaited(site) -> None:
    empty = {"status": "NOT_BUILT", "authority": False, "safetyBoundary": SAFE}
    folder = site(SCORES=empty, SMART=empty, LEAGUE=empty)
    now = states(daily.build(folder, NOW))
    assert (now["SCORES"], now["SMART"], now["LEAGUE"]) == ("MISSING", "UNREADABLE", "UNREADABLE")
    assert states(daily.build(folder, NOW + 2 * DAY))["SCORES"] == "UNREADABLE"
