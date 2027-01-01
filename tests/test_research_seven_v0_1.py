from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import analyst_seven_v0_1 as seven
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import run_research_seven_v0_1 as contest  # noqa: E402
import run_research_traders_v0_1 as runner  # noqa: E402
from test_research_traders_v0_1 import walk  # noqa: E402

CONFIG = contest.load_config()
ENTRIES = {entry["id"]: entry for entry in CONFIG["analysts"]}
STEP, DAY, HOUR = seven.STEP_MS, seven.DAY_MS, seven.HOUR_MS
COST = 0.001
FIRST = utc_ms("2026-10-14T00:00:00Z")
# The random walks of the shared helper begin here, so the account starts earlier in tests.
WALKS = {coin: walk(seed, 90) for seed, coin in enumerate(CONFIG["coins"][:24])}
WALK_START = next(iter(WALKS.values()))[0].time_ms
START = WALK_START + 20 * DAY
TEST_CONFIG = {**CONFIG, "start_utc": "", "coins": list(WALKS),
               "price_steps": dict.fromkeys(WALKS, 0.01)}


@pytest.fixture(autouse=True)
def fixed_times(monkeypatch):
    monkeypatch.setattr(seven, "utc_ms", lambda text: utc_ms(text) if text else START)


def series(end_ms: int) -> dict[str, traders.RunningSeries]:
    return {coin: traders.RunningSeries(
        coin + "_USDT_PERP", tuple(c for c in rows if c.time_ms < end_ms),
        tuple(FundingPoint(coin + "_USDT_PERP", at, 0.0001)
              for at in range(START, end_ms, 8 * HOUR))) for coin, rows in WALKS.items()}


def loose(name: str) -> dict:
    """Rules so wide that random prices give enough trades to check the bookkeeping."""
    entry = deepcopy(ENTRIES[name])
    entry["rules"] |= {
        "cryptocred": {"support_distance_atr": 5, "minimum_net_reward": 0.3},
        "aoa": {"edge_band": 0.3, "edge_tests": 1, "minimum_volume_ratio": 0.5},
        "brandt": {"box_days": 14, "edge_band": 0.9, "days_between_tests": 1,
                   "minimum_net_reward": 0.1, "maximum_days": 4},
    }[name]
    return entry


def simulate(name: str, end_ms: int, **changes) -> dict:
    return seven.simulate({**loose(name), **changes}, series(end_ms), TEST_CONFIG)


# Hand-made candles -----------------------------------------------------------------------


def candles(rows, first=FIRST, volume=1e9) -> tuple[Candle, ...]:
    return tuple(Candle(first + i * STEP, *map(float, row[:4]), float(row[4] if len(row) > 4 else volume))
                 for i, row in enumerate(rows))


def one_day(opened, high, low, close) -> list[tuple]:
    """A day that first falls to its low, then rises to its high."""
    flat = lambda a, b: (a, max(a, b), min(a, b), b)  # noqa: E731
    return [flat(opened, low), flat(low, high), flat(high, close), *[(close,) * 4] * 93]


def coin(rows, tick=0.1) -> seven.Coin:
    return seven.Coin("X", traders.RunningSeries("X_USDT_PERP", candles(rows), ()), tick, 10**15)


def upside_down(rows, top=300.0):
    return [(top - o, top - low, top - high, top - c, *rest) for o, high, low, c, *rest in rows]


def account(item: seven.Coin, name: str) -> seven.Account:
    return seven.Account(seven.load_analyst(ENTRIES[name], CONFIG), {"X": item},
                         CONFIG["limits_per_account"], {"X": [0.001, 0.001, 1e9, 1]}, 10_000.0)


def play(rows, name: str, plan: seven.Plan, quantities: list[float]) -> seven.Account:
    """Give the account one plan with a fixed size and run it through the candles."""
    item = coin(rows)
    book = account(item, name)
    order = seven.Order(plan, quantities, plan.limit or item.candles[0].open, 50.0)
    if plan.limit is None:
        book.enter(order, FIRST, order.entry, quantities)
    else:
        book.orders["X"] = order
    for bar in item.candles:
        book.step(bar.time_ms, ())
    return book


def test_scope_receipt_and_separation() -> None:
    contest.check_scope(CONFIG)
    receipt = json.loads((ROOT / CONFIG["authority_receipt"]).read_text(encoding="utf-8"))
    assert receipt["config"] == contest.CONFIG and (ROOT / receipt["module"]).is_file()
    assert CONFIG["monthly_budget_usd"] == 0 and set(CONFIG["price_steps"]) == set(CONFIG["coins"])
    league = runner.load(runner.LEAGUE)
    assert league["branch"] not in {entry["branch"] for entry in CONFIG["analysts"]}
    names = [*ENTRIES, *(row["id"] for row in CONFIG["preparing"])]
    assert len(names) == len(set(names)) == 7
    paper = [*(ROOT / "src/crypto_autopilot/paper").glob("*.py"),
             *(ROOT / "scripts").glob("*github_paper*.py")]
    assert not any("research_seven" in path.read_text(encoding="utf-8") for path in paper)
    with pytest.raises(ValueError, match="share one branch"):
        contest.check_scope({**CONFIG, "analysts": [
            {**entry, "branch": "same"} for entry in CONFIG["analysts"]]})


def test_each_analyst_uses_only_its_listed_and_pinned_knowledge() -> None:
    library = contest.read_knowledge()
    for entry in CONFIG["analysts"]:
        about = entry["knowledge"]
        assert set(about["sha256"]) == {*about["uses"], *about["counterexamples"]}
        assert about["private"] and set(about["sha256"]) <= set(library)
        assert all(uses and set(uses) <= contest.USES for uses in about["uses"].values())
        # A strategy that failed may warn an analyst but never give it an entry.
        assert not any(library[name]["rejected"] for name in about["uses"])
        # An edit of the library is named and changes no rule.
        name = next(iter(about["uses"]))
        edited = {**library, name: {**library[name], "sha256": "other"}}
        assert contest.knowledge_of(entry, edited)["changed"] == [
            *sorted({name, *contest.knowledge_of(entry, library)["changed"]})]


@pytest.mark.parametrize("name", ENTRIES)
def test_a_later_run_does_not_change_what_already_happened(name: str) -> None:
    early, late = simulate(name, START + 30 * DAY + STEP), simulate(name, START + 45 * DAY + 7 * STEP)
    assert early["closedCount"] > 2 and len(late["days"]) == 45
    assert late["days"][:30] == early["days"]
    done = [trade for trade in late["closed"] if trade["exitedAtMs"] <= START + 30 * DAY]
    assert done == [t for t in early["closed"] if t["exitedAtMs"] <= START + 30 * DAY]
    for row in (early, late):
        total = sum(trade["netPnlUsd"] for trade in (*row["closed"], *row["open"]))
        assert row["equityUsd"] == pytest.approx(10_000 + total, abs=0.02)
        assert all(trade["notionalUsd"] <= 0.2 * 10_500 for trade in (*row["closed"], *row["open"]))
    assert {"LONG", "SHORT"} == {trade["side"] for trade in late["closed"]}


def test_a_changed_or_broken_analyst_leaves_the_others_as_they_are(tmp_path, monkeypatch) -> None:
    now = START + 25 * DAY + STEP
    monkeypatch.setattr(contest, "stored_series", lambda folder, config: series(now))
    monkeypatch.setattr(runner, "utc_ms", lambda text: utc_ms(text) if text else START)
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    config = {**TEST_CONFIG, "analysts": [loose(name) for name in ENTRIES]}
    options = {"market": tmp_path, "state": tmp_path / "state", "now_ms": now, "provenance": {}}

    def rows(changed, remote=None):
        view = contest.run(changed, remote=remote and str(remote), **options)
        return view, {row["id"]: row for row in view["traders"]}

    _, first = rows(config)
    other = deepcopy(config)
    other["analysts"][1]["rules"]["minimum_volume_ratio"] = 0.9
    _, second = rows(other)
    assert first["aoa"]["candidateId"] != second["aoa"]["candidateId"]
    assert first["aoa"]["closed"] != second["aoa"]["closed"]
    # Two versions of one analyst run side by side, each with its own name and money.
    both = {**config, "analysts": [
        *config["analysts"], {**other["analysts"][1], "id": "aoa-next", "branch": "aoa-next"}]}
    _, third = rows(both)
    assert {k: v for k, v in third["aoa-next"].items() if k not in ("id", "candidateId")} == {
        k: v for k, v in second["aoa"].items() if k not in ("id", "candidateId")}
    broken = deepcopy(config)
    broken["analysts"][1]["rules"] = {}
    view, fourth = rows(broken, remote)
    assert [row["id"] for row in view["failedAnalysts"]] == ["aoa"] and set(fourth) == {
        "cryptocred", "brandt"}
    for name in ("cryptocred", "brandt"):
        assert first[name] == second[name] == third[name] == fourth[name]
    # Each one writes its own branch, so the missing one can still add its days later.
    assert len(view["record"]["addedDays"]) == 50
    again, _ = rows(config, remote)
    assert len(again["record"]["addedDays"]) == 25 and not again["record"]["changedDays"]
    branches = subprocess.run(["git", "--git-dir", str(remote), "branch", "--format=%(refname:short)"],
                              check=True, capture_output=True, text=True).stdout.split()
    assert set(branches) == {entry["branch"] for entry in CONFIG["analysts"]}


# The worked examples of the owner's document ----------------------------------------------


def limit_plan(side=1, **changes) -> seven.Plan:
    return seven.Plan(**{
        "at_ms": FIRST, "coin": "X", "side": side, "parts": (seven.Part(1.0, 98.0, 108.0),),
        "leaves_ms": FIRST + DAY, "rank": 1.0, "limit": 101.0, "expires_ms": FIRST + 4 * STEP,
        **changes})


def test_cryptocred_money_example() -> None:
    analyst = seven.load_analyst(ENTRIES["cryptocred"], CONFIG)
    assert analyst.unit_risk(101, limit_plan().parts) == pytest.approx(3.199)
    assert analyst.net_reward(101, limit_plan().parts) == pytest.approx(6.791 / 3.199)
    assert analyst.net_reward(102, limit_plan().parts) < 1.4
    book = play([(102, 103, 100.9, 102), (102, 108.1, 101.5, 108)], "cryptocred", limit_plan(), [4.0])
    assert book.equity() == pytest.approx(10_027.164) and not book.held


def test_an_order_that_is_only_touched_or_missed_earns_nothing() -> None:
    for low in (101.1, 101.0):
        book = play([(102, 103, low, 103)] * 3 + [(103, 109, 102, 108)], "cryptocred",
                    limit_plan(), [4.0])
        assert book.equity() == 10_000 and not book.closed and book.unfilled == 1
    late = play([(102, 103, 101.5, 102)] * 4 + [(102, 102, 100, 101)], "cryptocred",
                limit_plan(), [4.0])
    assert late.equity() == 10_000 and late.unfilled == 1


def test_a_gap_fills_at_the_open_and_a_stop_comes_before_a_target() -> None:
    gap = play([(102, 102, 100.5, 101), (94, 95, 93, 94)], "cryptocred", limit_plan(), [4.0])
    assert gap.closed[0]["exitPrice"] == 94 and gap.closed[0]["exitReason"] == "stop_gap"
    both = play([(102, 102, 100.5, 101), (101, 109, 97, 108)], "cryptocred", limit_plan(), [4.0])
    assert both.closed[0]["exitPrice"] == 98 and both.closed[0]["exitReason"] == "stop"
    crash = play([(102, 109, 97, 100)], "cryptocred", limit_plan(), [4.0])
    assert crash.closed[0]["exitPrice"] == 98


def test_aoa_and_brandt_money_examples_count_as_one_trade() -> None:
    box = limit_plan(limit=None, parts=(seven.Part(.5, 95.0, 102.0), seven.Part(.5, 95.0, 107.0)))
    book = play([(97, 102.5, 96, 102), (102, 102, 94.5, 95)], "aoa", box, [2.0, 2.0])
    assert book.equity() == pytest.approx(10_005.218) and len(book.closed) == 1
    assert [(row["price"], row["share"]) for row in book.closed[0]["exits"]] == [(102, .5), (95, .5)]
    long = limit_plan(limit=None, leaves_ms=FIRST + 30 * DAY,
                      parts=(seven.Part(.5, 107.0, 116.0), seven.Part(.5, 106.0, 120.0)))
    book = play([(112, 113, 106.5, 107), (107, 107, 105, 106)], "brandt", long, [2.0, 2.0])
    assert book.equity() == pytest.approx(9_977.126) and len(book.closed) == 1


# The entries ------------------------------------------------------------------------------


RISING = [one_day(*row) for row in [
    *[(100, 103, 97.5, 100)] * 4,
    (100, 104, 96, 100), (100, 105, 95, 100), (100, 116, 97, 101), (101, 104, 92, 100),
    (100, 103, 94, 100), (100, 104, 95, 101), (101, 105, 96, 102), (102, 118, 98, 103),
    (103, 108, 97, 101), (101, 107, 95.5, 100), (100, 106, 96.5, 101), (101, 107, 97, 101),
    (101, 106, 96, 101)]]


def sweep_rows(close=102.0, low=95.1) -> list[tuple]:
    return [bar for day in RISING for bar in day] + [
        (101, 101, 97, 97), (97, 97.5, low, 97), (97, max(102, close), 97, close),
        *[(close,) * 4] * 5]


@pytest.mark.parametrize("side", [1, -1])
def test_cryptocred_waits_at_todays_open_after_the_sweep(side: int) -> None:
    def plans(rows):
        rows = rows if side > 0 else upside_down(rows)
        analyst = seven.load_analyst(ENTRIES["cryptocred"], CONFIG)
        found = analyst.plans(coin(rows), FIRST + len(RISING) * DAY)
        return [plan for plan in found if plan.side == side]

    def price(value):
        return pytest.approx(value if side > 0 else 300 - value)

    assert plans(sweep_rows(low=96.2)) == []  # Yesterday's low still holds.
    assert plans(sweep_rows(close=100.9)) == []  # Today's open is not regained.
    (plan,) = plans(sweep_rows())
    opened = FIRST + len(RISING) * DAY
    assert (plan.at_ms, plan.expires_ms, plan.leaves_ms) == (
        opened + 3 * STEP, opened + 7 * STEP, opened + DAY)
    assert plan.limit == price(101) and plan.parts[0].stop == price(95.0)
    assert plan.parts[0].target == price(116)
    assert plan.rank > 2


def box_rows(close=97.0, volume=8.0, confirm=97.5) -> list[tuple]:
    def hour(opened, high, low, closed, traded=4.0):
        part = traded / 4
        return [(opened, high, low, closed, part), *[(closed,) * 4 + (part,)] * 3]
    quiet = [hour(102, 103, 101, 102) for _ in range(28)]
    box = [hour(102, 108, 101, 102), hour(102, 103, 96, 102)] * 2 + [hour(102, 103, 101, 102)] * 16
    return [bar for part in [*quiet, *box] for bar in part] + [
        (102, 102, 95.1, 96.2, volume / 4), *[(96.2, 96.3, 96.1, 96.2, volume / 4)] * 2,
        (96.2, max(97, close), min(96.2, close), close, volume / 4),
        (97, max(97.5, confirm), 96.9, confirm, 1), (97, 97, 97, 97, 1)]


@pytest.mark.parametrize("side", [1, -1])
def test_aoa_buys_back_into_the_box_only_on_volume(side: int) -> None:
    def plans(rows):
        rows = rows if side > 0 else upside_down(rows)
        return [p for p in seven.load_analyst(ENTRIES["aoa"], CONFIG).plans(coin(rows), FIRST)
                if p.side == side]

    assert plans(box_rows(volume=5)) == []
    assert plans(box_rows(close=95.5)) == []  # It closed outside the box.
    (plan,) = plans(box_rows())
    prices = [value if side > 0 else 300 - value for value in (95.0, 102.0, 107.0)]
    assert [plan.parts[0].stop, plan.parts[0].target, plan.parts[1].target] == pytest.approx(prices)
    assert plan.leaves_ms - plan.at_ms == 6 * HOUR


def long_box_rows(close=112.0, following=112.0) -> list[tuple]:
    days = []
    for day in range(70):
        high, low = (110, 104) if day in (10, 40) else (106, 100) if day in (20, 55) else (107, 103)
        days += one_day(105, high, low, 105)
    days[-96:] = one_day(108, 109, 106, 108)
    return [*days, *one_day(108, 112, 107, close), *[(following,) * 4] * 2]


@pytest.mark.parametrize("side", [1, -1])
def test_brandt_needs_a_daily_close_outside_the_box(side: int) -> None:
    def plans(rows):
        rows = rows if side > 0 else upside_down(rows)
        return [p for p in seven.load_analyst(ENTRIES["brandt"], CONFIG).plans(coin(rows), FIRST)
                if p.side == side]

    assert plans(long_box_rows(close=109.9)) == []
    assert plans(long_box_rows(following=121)) == []  # The target is already behind.
    (plan,) = plans(long_box_rows())
    prices = [value if side > 0 else 300 - value for value in (107.0, 120.0, 106.0, 120.0)]
    assert [v for part in plan.parts for v in (part.stop, part.target)] == pytest.approx(prices)


def test_brandt_three_day_rule_and_the_falling_average() -> None:
    analyst = seven.load_analyst(ENTRIES["brandt"], CONFIG)
    flat = [(110, 111, 109, 110)] * 9
    later = [(112, 115, 111, 114), (114, 114, 110, 110.5), (110, 110, 100, 101), (101, 102, 99, 100)]
    item = coin([bar for day in [*flat, *later] for bar in one_day(*day)] + [(100,) * 4])
    at = FIRST + 9 * DAY
    plan = limit_plan(limit=None, at_ms=at, leaves_ms=at + 30 * DAY,
                      parts=(seven.Part(.5, 105.0, 150.0), seven.Part(.5, 90.0, 150.0)))
    position = seven.Position(plan, at, 112.0, 2.0, [1.0, 1.0], [105.0, 90.0], 1.0, 105.0)
    stops = []
    for day in range(1, 5):
        analyst.manage(position, item, at + day * DAY)
        stops.append(tuple(position.stops))
    # The high day, then a close below its low sets the stop under the low of that later day.
    assert stops[0] == (105.0, 90.0) and stops[1][0] == pytest.approx(109.9)
    # The average fell and a whole day stayed below it, so the slow half gets a stop as well.
    assert stops[3][1] == pytest.approx(98.9)


def test_the_daily_loss_stops_new_orders_and_cancels_waiting_ones() -> None:
    book = account(coin([(102, 102, 101.5, 102)] * 3), "cryptocred")
    book.orders["X"] = seven.Order(limit_plan(), [1.0], 101.0, 3.0)
    book.cash -= 150
    book.step(FIRST + STEP, ())
    assert book.orders and not book.halted
    book.cash -= 60
    book.step(FIRST + 2 * STEP, [limit_plan(at_ms=FIRST + 2 * STEP)])
    assert book.halted and not book.orders and not book.held


def test_the_size_follows_the_stop_and_the_limits() -> None:
    book = account(coin([(102, 102, 101.5, 102)]), "cryptocred")
    assert sum(book.accept(limit_plan(), 101.0).quantities) == pytest.approx(50 / 3.199, abs=0.001)
    tight = limit_plan(parts=(seven.Part(1.0, 100.9, 108.0),))
    assert sum(book.accept(tight, 101.0).quantities) * 101 == pytest.approx(2_000, abs=0.2)
    assert book.accept(limit_plan(most_units=0.05), 101.0) is None


def test_a_run_before_the_start_waits_without_a_trade(tmp_path, monkeypatch) -> None:
    now = utc_ms(CONFIG["start_utc"]) - DAY
    flat = {coin: traders.RunningSeries(f"{coin}_USDT_PERP", candles(
        [(100,) * 4] * ((now - FIRST) // STEP)), ()) for coin in ("BTC", "ETH")}
    monkeypatch.setattr(contest, "stored_series", lambda folder, config: flat)
    view = contest.run(CONFIG, market=tmp_path, state=tmp_path, now_ms=now, remote=None,
                       provenance={})
    assert view["status"] == "WAITING" and len(view["traders"]) == 3 and len(view["preparing"]) == 4
    assert all(row["equityUsd"] == 10_000 and not row["days"] for row in view["traders"])


def test_the_league_and_the_new_analysts_cannot_stop_each_other() -> None:
    workflow = (ROOT / ".github/workflows/research-traders-v0-1.yml").read_text(encoding="utf-8")
    step = workflow.split("Trade the candles with the new analysts")[1].split("- if:")[0]
    assert "!cancelled()" in step and "continue-on-error: true" in step
    assert "--market research-league-market" in step
    # The earlier analysts keep their own run, which the new ones do not read.
    assert "research_league_v0_1.json" in workflow and "research-league/view" not in step
