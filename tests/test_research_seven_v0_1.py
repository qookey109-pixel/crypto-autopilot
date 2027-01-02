from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import analyst_seven_plays_v0_1 as plays
from crypto_autopilot.research import analyst_seven_v0_1 as seven
from crypto_autopilot.research import analyst_seven_liquidity_v0_1 as fed
from crypto_autopilot.research import analyst_seven_model_v0_1 as model
from crypto_autopilot.research import analyst_top_v0_1 as top
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import run_research_seven_v0_1 as contest  # noqa: E402
import run_research_traders_v0_1 as runner  # noqa: E402
from test_research_traders_v0_1 import walk  # noqa: E402

CONFIG = contest.load_config()
ENTRIES = {entry["id"]: entry for entry in CONFIG["analysts"]}
FIRST_THREE = ("cryptocred", "aoa", "brandt")
FULL = tuple(name for name, entry in ENTRIES.items() if "plays" in entry["rules"])
STEP, DAY, HOUR = seven.STEP_MS, seven.DAY_MS, seven.HOUR_MS
COST = 0.001
FIRST = utc_ms("2026-10-14T00:00:00Z")
# The random walks of the shared helper begin here, so the account starts earlier in tests.
WALKS = {coin: walk(seed, 90) for seed, coin in enumerate(CONFIG["coins"][:24])}
WALK_START = next(iter(WALKS.values()))[0].time_ms
START = WALK_START + 20 * DAY
TEST_CONFIG = {**CONFIG, "start_utc": "", "coins": list(WALKS),
               "price_steps": dict.fromkeys(WALKS, 0.01)}


def releases(change, count=40) -> list[dict[str, int]]:
    """Made-up weekly numbers that grow or shrink by one share a week."""
    return [{"published_ms": WALK_START + (i - 20) * 7 * DAY + 21 * HOUR, "reverse_repos": 0,
             "treasury_account": 0, "total_assets": round(7_000_000 * (1 + change) ** i)}
            for i in range(count)]


FACTS = {"liquidity": fed.Liquidity(releases(0.002))}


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
    if name not in FIRST_THREE:
        for play in entry["rules"]["plays"]:
            play["rules"] |= {"minimum_net_reward": 0.2} | {
                "DAILY_SWEEP": {"support_distance_atr": 5},
                "TREND_BOX": {"box_days": 14, "box_lengths": [14], "edge_band": 0.9, "days_between_tests": 1,
                              "minimum_net_reward": 0.05, "maximum_days": 4, "breakout_atr": 0, "trend_days": play["rules"].get("trend_days")},
                "MODEL_ORDERS": {"minimum_expected_r": -0.05},
                "EDGE_ORDERS": {"minimum_lean": 0.05},
                }.get(play["kind"], {})
            if name.startswith("hayes") and play["kind"] == "TREND_HOLD":
                del play["coins"]
        return entry
    entry["rules"] |= {
        "cryptocred": {"support_distance_atr": 5, "minimum_net_reward": 0.3},
        "aoa": {"edge_band": 0.3, "edge_tests": 1, "minimum_volume_ratio": 0.5},
        "brandt": {"box_days": 14, "edge_band": 0.9, "days_between_tests": 1,
                   "minimum_net_reward": 0.1, "maximum_days": 4},
    }[name]
    return entry


def simulate(name: str, end_ms: int, **changes) -> dict:
    return seven.simulate({**loose(name), **changes}, series(end_ms), TEST_CONFIG, FACTS)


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
    assert len(names) == len(set(names))
    assert len({row["inspired_by"] for row in (*CONFIG["analysts"], *CONFIG["preparing"])}) == 7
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


HOOKS = ("hour_plan", "day_plan", "manage", "keeps_waiting", "liquidity", "wanted", "order", "place")


def code(name: str) -> object:
    """The rule in the program that a line of the knowledge names."""
    first, *rest = name.split(".")
    found = {"fed": fed, "model": model}.get(first) or next(
        getattr(module, first) for module in (seven, plays, model) if hasattr(module, first))
    for part in rest:
        found = getattr(found, part)
    return found


def rules_of(entry: dict) -> set[str]:
    """Every rule of the program that this analyst runs, by class and method."""
    kinds = {play["kind"] for play in entry["rules"].get("plays", ())} | ({entry["kind"]} - {"PLAYBOOK"})
    return {f"{one.__name__}.{hook}" for kind in kinds for one in seven.KINDS[kind].__mro__
            if one not in (seven.Analyst, plays.HourPlay, plays.Playbook, object) for hook in HOOKS
            # A method that a later class replaces does not run.
            if hook in vars(one) and getattr(seven.KINDS[kind], hook) is vars(one)[hook]
            or hook in vars(one) and one is seven.LongBox}


@pytest.mark.parametrize("name", ENTRIES)
def test_knowledge_and_program_name_each_other(name: str) -> None:
    about = ENTRIES[name]["knowledge"]
    written = about["written_as"]
    # Every line of knowledge points to a rule that exists, and nothing else is listed.
    assert set(written) == {*about["uses"], *about["private"]}
    for rules in written.values():
        assert rules and all(code(rule) is not None for rule in rules)
    # Every rule that runs is explained by at least one line.
    named = {rule for rules in written.values() for rule in rules}
    assert rules_of(ENTRIES[name]) <= named
    # A method is explained only by an analyst that runs it.
    own = {one.__name__ for kind in seven.KINDS.values() for one in kind.__mro__} - {
        "Analyst", "HourPlay", "Playbook", "object"}
    running = {rule.split(".")[0] for rule in rules_of(ENTRIES[name])}
    assert {rule.split(".")[0] for rule in named} & own <= running
    if name in FULL:
        assert about["not_written"] and all(row["method"] and row["reason"] for row in about["not_written"])


@pytest.mark.parametrize("name", ENTRIES)
def test_a_later_run_does_not_change_what_already_happened(name: str) -> None:
    early, late = simulate(name, START + 30 * DAY + STEP), simulate(name, START + 45 * DAY + 7 * STEP)
    assert early["closedCount"] > (0 if name.startswith("hayes") else 2) and len(late["days"]) == 45
    assert late["days"][:30] == early["days"]
    done = [trade for trade in late["closed"] if trade["exitedAtMs"] <= START + 30 * DAY]
    assert done == [t for t in early["closed"] if t["exitedAtMs"] <= START + 30 * DAY]
    grid = name.startswith(("sam", "hayes"))
    for row in (early, late):
        total = sum(trade["netPnlUsd"] for trade in (*row["closed"], *row["open"]))
        assert row["equityUsd"] == pytest.approx(10_000 + total, abs=0.02)
        # A grid counts everything that it bought again, so only its others can be checked here.
        assert grid or all(
            "follows" in ENTRIES[name] or trade["notionalUsd"] <= 0.2 * 10_500 for trade in (*row["closed"], *row["open"]))
    sides = {trade["side"] for trade in late["closed"]}
    assert sides == {"LONG"} if name in ("sam", "sam-once", "hayes", "hayes-main") else sides <= {"LONG", "SHORT"} and "LONG" in sides


def test_a_changed_or_broken_analyst_leaves_the_others_as_they_are(tmp_path, monkeypatch) -> None:
    now = START + 25 * DAY + STEP
    monkeypatch.setattr(contest, "stored_series", lambda folder, config: series(now))
    monkeypatch.setattr(runner, "utc_ms", lambda text: utc_ms(text) if text else START)
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    config = {**TEST_CONFIG, "analysts": [loose(name) for name in FIRST_THREE]}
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
    assert [row["id"] for row in view["failedAnalysts"]] == ["aoa", "top"] and set(fourth) == {
        "cryptocred", "brandt"}
    for name in ("cryptocred", "brandt"):
        assert first[name] == second[name] == third[name] == fourth[name]
    # Each one writes its own branch, so the missing one can still add its days later.
    assert len(view["record"]["addedDays"]) == 50
    again, _ = rows(config, remote)
    assert len(again["record"]["addedDays"]) == 25 and not again["record"]["changedDays"]
    branches = subprocess.run(["git", "--git-dir", str(remote), "branch", "--format=%(refname:short)"],
                              check=True, capture_output=True, text=True).stdout.split()
    assert set(branches) == {ENTRIES[name]["branch"] for name in FIRST_THREE}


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
    assert view["status"] == "WAITING" and len(view["traders"]) == len(ENTRIES) + 1 and view["preparing"] == []
    assert all(row["equityUsd"] == 10_000 and not row["days"] for row in view["traders"])
    assert {row["review"]["status"] for row in view["traders"]} == {"NOT_YET"}
    assert view["overlap"] == [] and view["bitcoinHoldPct"] is None


def test_the_hourly_command_ends_well_with_every_analyst(tmp_path, monkeypatch, capsys) -> None:
    now = START + 5 * DAY
    monkeypatch.setattr(contest, "load_config", lambda: TEST_CONFIG)
    monkeypatch.setattr(runner, "utc_ms", lambda text: utc_ms(text) if text else START)
    monkeypatch.setattr(contest, "stored_series", lambda folder, config: series(now))
    monkeypatch.setattr(contest.time, "time_ns", lambda: now * 1_000_000)
    monkeypatch.setattr(sys, "argv", ["run", "--state", str(tmp_path), "--market", str(tmp_path)])
    contest.main()
    out = capsys.readouterr().out
    assert "::error::" not in out, out[:800]
    said = json.loads(out)
    view = json.loads((tmp_path / "view.json").read_text(encoding="utf-8"))
    assert said["failed"] == [] and set(said["analysts"]) == {*ENTRIES, "top"}
    assert len(view["traders"]) == len(ENTRIES) + 1


def test_the_league_and_the_new_analysts_cannot_stop_each_other() -> None:
    workflow = (ROOT / ".github/workflows/research-traders-v0-1.yml").read_text(encoding="utf-8")
    step = workflow.split("Trade the candles with the new analysts")[1].split("- if:")[0]
    assert "!cancelled()" in step and "continue-on-error: true" in step
    assert "--market research-league-market" in step
    # The earlier analysts keep their own run, which the new ones do not read.
    assert "research_league_v0_1.json" in workflow and "research-league/view" not in step


# The complete versions ---------------------------------------------------------------------


def method(name: str, number: int) -> dict:
    return ENTRIES[name]["rules"]["plays"][number]


def found(kind: str, rules: dict, rows, side: int, market=None) -> list[seven.Plan]:
    item = coin(rows if side > 0 else upside_down(rows))
    analyst = seven.KINDS[kind](rules, COST)
    analyst.see({"X": item, **(market or {})})
    return [plan for plan in analyst.plans(item, FIRST) if plan.side == side]


def at_price(side: int, *values: float) -> list:
    return pytest.approx([value if side > 0 else 300 - value for value in values])


def hour(opened, high, low, close) -> list[tuple]:
    return [(opened, max(opened, close, high), min(opened, close, low), close),
            *[(close,) * 4] * 3]


def test_a_playbook_trades_only_where_a_method_fits() -> None:
    allowed = plays.Playbook.allowed
    for entry in (ENTRIES[name] for name in FULL):
        for play in entry["rules"]["plays"]:
            sides = play.get("sides")
            if sides is None:
                assert allowed(play, None) == (1, -1)
                continue
            assert allowed(play, None) == ()  # Too little history is no reason to guess.
            assert set(allowed(play, "MIXED_QUIET")) <= set(allowed(play, "MIXED_ACTIVE"))
    trend, ladder = method("cryptocred-full", 4), method("aoa-full", 1)
    assert allowed(trend, "UP_QUIET") == (1,) and allowed(trend, "DOWN_ACTIVE") == (-1,)
    assert allowed(trend, "MIXED_ACTIVE") == ()
    assert allowed(ladder, "MIXED_ACTIVE") == (1, -1) and allowed(ladder, "MIXED_QUIET") == ()


def test_the_first_method_of_the_list_wins_and_a_coin_has_one_position() -> None:
    book = account(coin([(100, 100.5, 99.5, 100)] * 3), "cryptocred")
    first, second = (limit_plan(limit=None, parts=(seven.Part(1.0, 98.0, 108.0),), order=order,
                                rank=rank, play=str(order), side=side)
                     for order, rank, side in ((0, 1.0, 1), (1, 9.0, 1)))
    book.step(FIRST, [second, first])
    assert book.held["X"].plan.play == "0"
    book.step(FIRST + STEP, [limit_plan(limit=None, at_ms=FIRST + STEP)])
    assert len(book.held) == 1 and book.placed == 1


def test_every_trade_names_its_method_and_its_situation() -> None:
    for name in FULL:
        names = {play["name"] for play in ENTRIES[name]["rules"]["plays"]}
        trades = simulate(name, START + 45 * DAY)["closed"]
        assert trades and {trade["play"] for trade in trades} <= names
        assert {trade["coin"] for trade in trades} <= set(
            ENTRIES[name]["rules"].get("coins", WALKS))


def ladder_plan(**changes) -> seven.Plan:
    return limit_plan(limit=100.0, parts=tuple(
        seven.Part(1 / 3, 94.0, target, limit)
        for limit, target in ((100.0, 103.0), (99.0, 106.0), (98.0, 106.0))), **changes)


def ladder(rows, side=1, volume=1e9):
    plan = ladder_plan()
    if side < 0:
        plan = limit_plan(
            side=-1, limit=200.0, parts=tuple(seven.Part(p.share, 300 - p.stop, 300 - p.target,
                                                         300 - p.limit) for p in plan.parts))
        rows = upside_down(rows)
    item = seven.Coin("X", traders.RunningSeries("X_USDT_PERP", candles(rows, volume=volume), ()),
                      0.1, 10**15)
    book = account(item, "aoa")
    book.step(FIRST, [plan])
    assert book.placed == 1
    for bar in item.candles[1:]:
        book.step(bar.time_ms, ())
    return book


@pytest.mark.parametrize("side", [1, -1])
def test_a_ladder_never_loses_more_than_its_plan(side: int) -> None:
    book = ladder([(101, 101, 99.5, 100), (100, 100, 97.5, 98), (98, 98, 93, 93.5)], side)
    (trade,) = book.closed
    assert trade["r"] == -1 and not book.held and not book.orders
    assert book.equity() == pytest.approx(10_000 - 50, abs=0.5)
    # The three shares are equal, so a worse price never brings a larger order.
    crash = ladder([(101, 101, 90, 92)], side)
    assert crash.closed[0]["r"] == -1 and not crash.orders


def test_a_ladder_keeps_only_what_was_filled_and_stops_waiting_after_an_exit() -> None:
    book = ladder([(101, 101, 99.5, 100), (100, 103.5, 100, 103), (103, 103, 95, 96), (96,) * 4])
    (trade,) = book.closed
    # One share of three gained 3 where the plan risked 6, 5 and 4, so 0.2 and not 0.5.
    assert trade["r"] == pytest.approx(trade["netPnlUsd"] / 50, abs=0.01) and 0.1 < trade["r"] < 0.25
    assert [row["reason"] for row in trade["exits"]] == ["target"] and trade["netPnlUsd"] > 0
    assert not book.held and not book.orders and book.unfilled == 0
    touched = ladder([(101, 101, 100, 100.5), (100.5, 104, 100, 103)])
    assert not touched.closed and touched.unfilled == 1 and touched.equity() == 10_000
    # Too little volume for even one smallest order is no fill.
    assert not ladder([(101, 101, 97, 100)] * 2, volume=1e-3).held
    used = ladder([(101, 101, 99.5, 100)])
    money, risk = used.used()
    assert risk == pytest.approx(50, abs=0.5) and len(used.orders) == len(used.held) == 1


@pytest.mark.parametrize("side", [1, -1])
def test_cryptocred_regains_a_level_quickly_or_not_at_all(side: int) -> None:
    rules = method("cryptocred-full", 2)["rules"]
    days = [bar for day in RISING for bar in day]

    def plans(*hours):
        return [p for p in found("CLEAN_RECLAIM", rules,
                                 days + [bar for item in hours for bar in hour(*item)] + [(97,) * 4],
                                 side) if p.at_ms > FIRST + len(RISING) * DAY]
    # The last confirmed daily low is 95.5.
    lost, below, back = (101, 101, 94, 95), (95, 95.2, 94.5, 95), (95, 97, 95, 97)
    (plan,) = plans(lost, back)
    assert [plan.parts[0].stop] == at_price(side, 93.9)
    assert len(plans(lost, below, below, back)) == 1
    assert plans(lost, below, below, below, back) == []  # Too slow.
    assert plans(lost, (95, 95.6, 94.5, 95), back) == []  # It came back to the level in between.
    assert plans((101, 101, 94, 96), back) == []  # It never closed below.


@pytest.mark.parametrize("side", [1, -1])
def test_cryptocred_waits_deep_in_the_pullback_after_a_break(side: int) -> None:
    rules = method("cryptocred-full", 3)["rules"]
    four = lambda o, h, low, c: [*hour(o, h, low, c), *[(c,) * 4] * 12]  # noqa: E731
    rows = [bar for item in [
        *[(100, 101, 99, 100)] * 3, (100, 110, 100, 105), (105, 106, 100, 101), (101, 102, 95, 96),
        (96, 90.5, 90, 95), (95, 99, 94, 98), (98, 100, 95, 99)] for bar in four(*item)]
    assert found("DEEP_PULLBACK", rules, [*rows, *four(99, 110.5, 99, 109.9), (109,) * 4], side) == []
    (plan,) = found("DEEP_PULLBACK", rules, [*rows, *four(99, 120, 99, 119), (119,) * 4], side)
    assert [plan.limit, plan.parts[0].stop, plan.parts[0].target] == at_price(side, 99, 89.9, 120)


def test_cryptocred_buys_a_crash_only_after_it_regained_the_day_before() -> None:
    rules = method("cryptocred-full", 0)["rules"]
    quiet = [bar for _ in range(8) for bar in one_day(120, 121, 119, 120)]
    crash = [*one_day(120, 120, 70, 75), *one_day(75, 80, 72, 78)]
    after = lambda close: [*[(78,) * 4] * 15, (78, close, 78, close), (close,) * 4]  # noqa: E731
    assert found("PANIC_RECLAIM", rules, [*quiet, *crash, *after(79.5)], 1) == []
    (plan,) = found("PANIC_RECLAIM", rules, [*quiet, *crash, *after(81)], 1)
    assert [v for p in plan.parts for v in (p.stop, p.target)] == pytest.approx([69.9, 101, 69.9, 121])
    mild = [*one_day(120, 120, 100, 105), *one_day(105, 107, 103, 106)]
    assert found("PANIC_RECLAIM", rules, [
        *quiet, *mild, *[(106,) * 4] * 15, (106, 108, 106, 108), (108,) * 4], 1) == []


@pytest.mark.parametrize("side", [1, -1])
def test_cryptocred_follows_only_a_coin_that_beats_bitcoin(side: int) -> None:
    rules = method("cryptocred-full", 4)["rules"]
    price, rows = 100.0, []
    for _ in range(200):
        rows += hour(price, price + 0.3, price, price + 0.2)
        price += 0.2
    dip = price - 3
    rows += [*hour(price, price, dip, dip + 1), *hour(dip + 1, price + 1, dip + 1, price + 0.5),
             (price + 0.5,) * 4]
    last = FIRST + 202 * HOUR

    def plans(bitcoin):
        shape = bitcoin if side > 0 else upside_down(bitcoin)
        other = seven.Coin("BTC", traders.RunningSeries("BTC", candles(shape), ()), 0.1, 10**15)
        return [p for p in found("TREND_PULLBACK", rules, rows, side, {"BTC": other})
                if p.at_ms == last]
    (plan,) = plans([(150,) * 4] * len(rows))
    risk = abs(rows[-1][0] - (plan.parts[0].stop if side > 0 else 300 - plan.parts[0].stop))
    assert abs(plan.parts[0].target - plan.parts[0].stop) == pytest.approx(3 * risk, abs=0.11)
    strong = [(100 + i / 4,) * 4 for i in range(len(rows))]
    assert plans(strong) == [] and found("TREND_PULLBACK", rules, rows, side) == []


@pytest.mark.parametrize("side", [1, -1])
def test_aoa_places_three_equal_orders_below_the_market(side: int) -> None:
    far = method("aoa-full", 1)["rules"]
    flat = [bar for _ in range(45) for bar in hour(150, 151, 149, 150)]
    (plan,) = found("VALUE_LADDER", far, [*flat, *hour(150, 150, 139, 140), (140,) * 4], side)
    limits = [side * part.limit for part in plan.parts]
    assert limits == sorted(limits, reverse=True) and limits[0] < side * (140 if side > 0 else 160)
    assert len({part.share for part in plan.parts}) == len({part.stop for part in plan.parts}) == 1
    assert found("VALUE_LADDER", far, [*flat, *hour(150, 150, 148, 148.5), (148.5,) * 4], side) == []
    run = method("aoa-full", 0)["rules"]
    days = [bar for _ in range(16) for bar in one_day(150, 152, 148, 150)]
    fall = [bar for start in (150, 145, 140) for bar in one_day(start, start, start - 6, start - 5)]
    (plan,) = found("RUN_FADE", run, [*days, *fall, (135,) * 4], side)
    assert plan.risk_scale == 0.5 and all(
        side * part.limit < side * (135 if side > 0 else 165) for part in plan.parts)
    assert found("RUN_FADE", run, [*days, *fall[:192], (140,) * 4], side) == []


@pytest.mark.parametrize("side", [1, -1])
def test_brandt_trades_a_small_box_of_four_to_eight_weeks_in_a_trend(side: int) -> None:
    rules = method("brandt-full", 1)["rules"]

    def plans(days, uneven=0.0):
        rise = [bar for i in range(40) for bar in one_day(60 + i, 61 + i, 59 + i, 61 + i)]
        # Two highs and two lows that differ by a part of the height of 10.
        turns = {4: (110, 104), 12: (106, 100), 18: (110 - uneven, 104),
                 23: (106, 100 + uneven)}
        box = [bar for day in range(days) for bar in one_day(105, *turns.get(day, (106, 104)), 105)]
        rows = [*rise, *box, *one_day(106, 112, 106, 111.9), *[(112,) * 4] * 2]
        return found("TREND_BOX", rules, rows, side)

    assert len(plans(28)) == len(plans(42)) == len(plans(56)) == 1
    assert len(plans(42, uneven=1.4)) == 1 and plans(42, uneven=1.7) == []
    assert plans(21) == []  # Too short.


@pytest.mark.parametrize("side", [1, -1])
def test_brandt_needs_a_trend_for_the_small_box_and_admits_a_mistake(side: int) -> None:
    rules = {**method("brandt-full", 1)["rules"], "box_lengths": [70], "edge_band": 0.05}
    box = long_box_rows()
    rise = [bar for i in range(28) for bar in one_day(80 + i, 81 + i, 79 + i, 81 + i)]
    assert found("TREND_BOX", rules, [*rise, *box], side) == []  # Only 2 beyond a box of 10.
    rules["breakout_atr"] = 0.2
    assert len(found("TREND_BOX", rules, [*rise, *box], side)) == 1
    assert found("TREND_BOX", rules, [*[(105,) * 4] * 28 * 96, *box], side) == []

    def reasons(closes, start):
        rows = [bar for close in closes for bar in one_day(100, max(101, close), min(99, close), close)]
        item = coin(rows if side > 0 else upside_down(rows))
        analyst = seven.KINDS["TREND_BOX"]({**rules, "average_days": 1}, COST)
        entry, stop, target = (100, 50, 150) if side > 0 else (200, 250, 150)
        plan = limit_plan(side=side, limit=None, at_ms=start,
                          parts=(seven.Part(.5, stop, target),) * 2)
        position = seven.Position(plan, start, entry, 2.0, [1.0, 1.0], [stop] * 2, 1.0, stop)
        output = []
        for at in range(start + DAY, item.end, DAY):
            analyst.manage(position, item, at)
            output.append(position.marks.pop("leave", None))
        return output
    # 2026-10-14 was a Wednesday: the third day to come, 10-17, is a Saturday.
    start = FIRST + 2 * DAY  # Friday 2026-10-16
    assert reasons([100, 100, 98, 102, 98, 98, 102], start) == ["losing_week", None, None, "losing_days"]
    assert reasons([100, 100, 102, 98, 102, 98, 102], start) == [None] * 4


def grid_plan(**changes) -> seven.Plan:
    """Two levels, 100 and 98, each sold 2 higher, with one stop below."""
    return limit_plan(limit=100.0, repeat=True, expires_ms=FIRST + DAY, parts=(
        seven.Part(.5, 96.0, 102.0, 100.0), seven.Part(.5, 96.0, 100.0, 98.0)), **changes)


def run_grid(rows, keeps=lambda plan, coin, at_ms: True) -> seven.Account:
    book = account(coin(rows), "aoa")
    book.analyst.keeps_waiting = keeps
    for i, bar in enumerate(book.coins["X"].candles):
        book.step(bar.time_ms, [] if i else [grid_plan()])
        money, risk = book.used()
        assert risk <= 50.5 and money <= 2_001  # Buying again never risks more than the plan.
    return book


def test_a_grid_sells_one_level_higher_and_buys_the_same_level_again() -> None:
    swing = [(101, 101, 99.5, 100), (100, 102.5, 100, 102)]
    once, twice = run_grid(swing), run_grid(swing * 2)
    assert (len(once.closed), len(twice.closed)) == (1, 2) and "X" in twice.orders
    gain = once.equity() - 10_000
    size = once.orders["X"].sizes[0]
    assert gain == pytest.approx(size * (2 - COST * 202)) and not twice.held
    assert twice.equity() - 10_000 == pytest.approx(2 * gain, rel=0.01)
    both = run_grid([(101, 101, 97.5, 98.5), (98.5, 100.5, 98.5, 100.2)])
    assert [row["price"] for row in both.held["X"].exits] == [100] and both.held["X"].left[0]


def test_a_grid_ends_below_its_range_or_when_a_trend_begins() -> None:
    stopped = run_grid([(101, 101, 97.5, 98), (98, 98, 95, 95.5), (97, 103, 97, 103)])
    assert not stopped.held and not stopped.orders and stopped.closed[0]["r"] == -1
    assert stopped.equity() == pytest.approx(9_950, abs=0.5)
    trend = run_grid([(101, 101, 100.5, 101)] * 2 + [(101, 101, 97, 98)],
                     keeps=lambda plan, coin, at_ms: at_ms < FIRST + STEP)
    assert not trend.orders and not trend.closed and trend.equity() == 10_000


def test_sam_opens_a_grid_near_the_middle_of_a_range(monkeypatch) -> None:
    rules = {**method("sam", 2)["rules"], "range_bars": 40}
    four = lambda o, h, low, c: [*hour(o, h, low, c), *[(c,) * 4] * 12]  # noqa: E731
    path = [*range(100, 110, 2), *range(110, 90, -2), *range(90, 100, 2)] * 3
    rows = [bar for a, b in zip([100, *path], [*path, 100]) for bar in four(
        a, max(a, b) + (b == 110), min(a, b) - (b == 90), b)]
    plan = [p for p in found("GRID", rules, [*rows, (100,) * 4], 1)][-1]
    assert plan.repeat and plan.parts[0].stop < 89 and all(
        part.limit < 100 and part.target > part.limit for part in plan.parts)
    assert all(p.target - p.limit >= 4 * COST * p.limit for p in plan.parts)
    high = [*rows, *four(100, 109, 100, 109), (109,) * 4]
    at = FIRST + len(high) // 16 * 4 * HOUR
    assert not [p for p in found("GRID", rules, high, 1) if p.at_ms == at]
    (once,) = [p for p in found("GRID", ENTRIES["sam-once"]["rules"]["plays"][0]["rules"] | {
        "range_bars": 40}, [*rows, (100,) * 4], 1) if p.at_ms == plan.at_ms]
    assert once.limit is None and once.parts[0].stop == plan.parts[0].stop
    grid = seven.KINDS["GRID"](rules, COST)
    for now, waits in (("MIXED_QUIET", True), ("UP_ACTIVE", False), (None, False)):
        monkeypatch.setattr(seven.Coin, "situation", lambda self, at_ms, now=now: now)
        assert grid.keeps_waiting(plan, coin(rows), FIRST) is waits


def test_sam_holds_a_rise_once_and_leaves_when_it_falls(monkeypatch) -> None:
    ways = lambda self, at_ms: "UP_QUIET" if at_ms >= FIRST + 20 * DAY else "MIXED_QUIET"  # noqa: E731
    monkeypatch.setattr(seven.Coin, "situation", ways)
    rows = [bar for _ in range(21) for bar in one_day(100, 102, 98, 100)]
    found_plans = found("TREND_HOLD", method("sam", 0)["rules"], [*rows, (100,) * 4], 1)
    assert found_plans and {plan.pattern_ms for plan in found_plans} == {FIRST + 20 * DAY}
    position = seven.Position(found_plans[0], FIRST, 100.0, 1.0, [1.0], [90.0], 1.0, 90.0)
    monkeypatch.setattr(seven.Coin, "situation", lambda self, at_ms: "DOWN_ACTIVE")
    seven.KINDS["TREND_HOLD"]({}, COST).manage(position, coin(rows), FIRST + DAY)
    assert position.marks["leave"] == "trend_ended"


def test_gcr_sells_a_soared_coin_only_after_it_turned_and_never_a_small_one() -> None:
    rules = method("gcr", 1)["rules"]
    days = [bar for _ in range(8) for bar in one_day(100, 101, 99, 100)]
    days += [*one_day(100, 130, 100, 130), *one_day(150, 160, 145, 155)]
    last = lambda close: [*days, *[(155,) * 4] * 15, (155, 155, close, close), (close,) * 4]  # noqa: E731
    sell = lambda close, **market: [p for p in found("PUMP_FADE", rules, last(close), 1, market)]  # noqa: E731
    assert sell(146) == []
    analyst = seven.KINDS["PUMP_FADE"](rules, COST)
    item = coin(last(140))
    analyst.see({"X": item})
    (plan,) = analyst.plans(item, FIRST)
    assert plan.side == -1 and plan.parts[0].stop == pytest.approx(160.1)
    assert [part.target for part in plan.parts] == pytest.approx([130, 115])
    bigger = seven.Coin("B", traders.RunningSeries("B", candles(last(140), volume=1e12), ()), .1, 10**15)
    analyst.see({"X": item, **{str(i): bigger for i in range(50)}})
    assert list(analyst.plans(item, FIRST)) == []


def test_gcr_buys_the_strongest_only_when_most_coins_rise(monkeypatch) -> None:
    rules = method("gcr", 2)["rules"]
    rows = [bar for i in range(30) for bar in one_day(100 + i, 102 + i, 99 + i, 101 + i)]
    rows += [*one_day(131, 136, 130, 135), (135,) * 4]
    flat = [(100,) * 4] * len(rows)
    at = FIRST + 31 * DAY

    def buys(rising, others=1):
        monkeypatch.setattr(seven.Coin, "situation", lambda self, at_ms: (
            "UP_QUIET" if self.name in rising else "MIXED_QUIET"))
        market = {name: seven.Coin(name, traders.RunningSeries(name, candles(flat), ()), .1, 10**15)
                  for name in ("BTC", "B", "C")}
        for i in range(others):
            steep = [(100 + j / 20,) * 4 for j in range(len(rows))]
            market[f"S{i}"] = seven.Coin("S", traders.RunningSeries("S", candles(steep), ()), .1, 10**15)
        return [p for p in found("STRONG_COIN", rules, rows, 1, market) if p.at_ms == at]
    assert len(buys({"BTC", "B", "X"})) == 1
    assert buys({"B", "X", "C"}) == []  # Bitcoin does not rise.
    assert buys({"BTC", "X"}) == []  # Too few coins rise.
    assert buys({"BTC", "B", "C", "X", "S"}, others=5) == []  # Five coins are stronger.


def test_hayes_buys_a_second_low_that_holds_near_the_first() -> None:
    rules = method("hayes", 0)["rules"]

    def buys(second=80.5, first=80.0):
        rows = [bar for _ in range(60) for bar in one_day(100, 101, 99, 100)]
        for opened, high, low, close in (
                (100, 100, 90, 91), (91, 92, 85, 86), (86, 88, first, 87), (87, 92, 86, 91),
                (91, 95, 90, 94), (94, 95, 89, 90), (90, 91, 86, 87), (87, 88, 84, 85),
                (85, 86, second, 84), (84, 86, 83, 85), (85, 87, 84, 84)):
            rows += one_day(opened, high, low, close)
        return found("SECOND_LOW", rules, [*rows, (84,) * 4], 1)
    plan, = buys()
    assert plan.at_ms == FIRST + 71 * DAY and plan.limit is None
    assert [part.stop for part in plan.parts] == pytest.approx([79.9] * 2)
    assert [part.target for part in plan.parts] == pytest.approx([95, 98])
    assert buys(second=76) == [] and buys(second=83) == []  # Too far from the first low.
    assert buys(first=90, second=90) == []  # It did not fall enough.


@pytest.mark.parametrize("change, trades", [(0.002, True), (0.0, False), (-0.002, False)])
def test_hayes_buys_only_while_liquidity_rises(change: float, trades: bool) -> None:
    entry = loose("hayes")
    entry["rules"]["plays"] = [play for play in entry["rules"]["plays"] if play["kind"] != "SECOND_LOW"]
    row = seven.simulate(entry, series(START + 30 * DAY), TEST_CONFIG,
                         {"liquidity": fed.Liquidity(releases(change))})
    assert bool(row["ordersPlaced"]) is trades
    assert seven.simulate(entry, series(START + 30 * DAY), TEST_CONFIG)["ordersPlaced"] == 0


def test_hayes_sells_everything_when_liquidity_falls_but_not_when_a_week_is_late() -> None:
    entry, weeks = loose("hayes"), releases(0.002)
    now = START + 30 * DAY
    turn = next(i for i, row in enumerate(weeks) if row["published_ms"] > START + 15 * DAY)
    fell = [{**row, "total_assets": 5_000_000} if i >= turn else row for i, row in enumerate(weeks)]
    row = seven.simulate(entry, series(now), TEST_CONFIG, {"liquidity": fed.Liquidity(fell)})
    sold = [t for t in row["closed"] if t["exitReason"] == "liquidity_fell"]
    first = weeks[turn]["published_ms"]
    assert sold and all(t["exitedAtMs"] == first for t in sold)
    assert not row["open"] and all(t["enteredAtMs"] < first for t in row["closed"])
    late = seven.simulate(entry, series(now), TEST_CONFIG,
                          {"liquidity": fed.Liquidity(weeks[:turn - 1])})
    assert not any(t["exitReason"] == "liquidity_fell" for t in late["closed"])


def test_the_page_names_the_liquidity_that_was_public() -> None:
    weeks = releases(0.002)
    shown = contest.liquidity_now(ENTRIES["hayes"], fed.Liquidity(weeks), weeks[20]["published_ms"])
    assert shown == {"state": "RISING", "publishedMs": weeks[20]["published_ms"], "changePct": 2.63}
    assert contest.liquidity_now(ENTRIES["hayes"], fed.Liquidity([]), START)["state"] is None


def days(*rows) -> list[tuple]:
    return [bar for row in rows for bar in one_day(*row)]


def slide(first: float, last: float, count: int, wide=0.5) -> list[tuple]:
    """Days that move evenly from one price to another."""
    step = (last - first) / count
    return [(first + i * step, max(first + i * step, first + (i + 1) * step) + wide,
             min(first + i * step, first + (i + 1) * step) - wide, first + (i + 1) * step)
            for i in range(count)]


def ratio(number: int, *rows, tick=0.001, scale=0.001) -> list[seven.Plan]:
    """The made-up prices are around 100, so they are divided to cost less than one dollar."""
    small = [tuple(value * scale for value in row) for row in days(*rows, rows[-1])]
    return found("RATIO_LADDER", method("sam-2026", number)["rules"], small, 1)


def test_sam_buys_a_cheap_coin_near_the_bottom_of_its_range(monkeypatch) -> None:
    monkeypatch.setitem(globals(), "coin", lambda rows, tick=0.00001: seven.Coin(
        "X", traders.RunningSeries("X", candles(rows), ()), tick, 10**15))
    fall = [*[(150, 151, 149, 150)] * 9, (150, 200.5, 149, 200), *slide(200, 100.5, 70)]
    calm = [(100.5, 104, 101, 103)] * 3
    plan = ratio(0, *fall, *calm)[0]
    low, width = 0.1, 0.1005
    assert plan.risk_scale == 0.5 and plan.parts[0].stop == pytest.approx(low - 0.00001)
    assert [part.target for part in plan.parts] == pytest.approx(
        [low + share * width for share in (0.618, 0.786, 1.0)], abs=2e-5)
    # The second purchase waits until the price touched the second line and came back.
    assert ratio(1, *fall, *calm) == []
    back = [*fall, *calm, (103, 140, 102, 120)]
    assert all(plan.at_ms <= FIRST + len(fall + calm) * DAY for plan in ratio(0, *back))
    again = [plan for plan in ratio(1, *back, (120, 121, 110, 112))]
    assert again and again[0].parts[0].stop == pytest.approx(
        low + 0.382 * 0.236 * width - 0.00001, abs=2e-5)
    # A dear coin and a platform coin are left alone.
    assert [*found("RATIO_LADDER", method("sam-2026", 0)["rules"], days(*fall, *calm, calm[-1]), 1)] == []


def test_sam_ignores_the_first_break_and_buys_the_second() -> None:
    rules = method("sam-2026", 2)["rules"]
    fall = [*[(200, 201, 199, 200)] * 40, (200, 210, 199, 200), *slide(200, 100.5, 40)]
    line = 100 + 0.382 * 110
    up = [(100.5, 120, 100.2, 118), (118, 146, 117, 145), (145, 146, 130, 132)]
    second = (132, 147, 131, 146)
    assert found("SECOND_BREAK", rules, days(*fall, *up, up[-1]), 1) == []
    plans = found("SECOND_BREAK", rules, days(*fall, *up, second, second), 1)
    assert len(plans) == 1 and 145 > line
    assert plans[0].parts[0].stop == pytest.approx(100 + 0.236 * 110 - 0.1)
    assert [part.target for part in plans[0].parts] == pytest.approx([186.4, 210], abs=0.11)


def test_sam_sells_short_after_a_bounce_and_buys_back_in_two_parts() -> None:
    rules = method("sam-2026", 4)["rules"]
    rows = [*[(120, 121, 119, 120)] * 20, *slide(120, 101, 5), (101, 102, 100, 101.5),
            *slide(101.5, 112, 4), (112, 113, 111, 112), *slide(112, 101, 4)]
    down = (101, 101.5, 98, 99)

    def sells(*more) -> list[seven.Plan]:
        analyst = seven.KINDS["SPLIT_SHORT"](rules, COST)
        return list(analyst.plans(coin(days(*rows, *more, (99,) * 4)), FIRST))
    plan, = sells(down)
    top = 113
    assert plan.side == -1 and [part.stop for part in plan.parts] == pytest.approx([top + 0.1] * 2)
    assert [part.share for part in plan.parts] == pytest.approx([0.75, 0.25])
    near, whole = (part.target for part in plan.parts)
    assert near == pytest.approx(100 - 0.786 * 13, abs=0.11) and whole == pytest.approx(87, abs=0.11)
    # Without a close below the earlier low nothing is sold.
    assert sells((101, 101.5, 98, 100.5)) == []


# The main accounts, which handle their money as the traders described ----------------------


MAIN = [entry for entry in CONFIG["analysts"] if entry["id"].endswith("-main")]
BORROWED = [entry for entry in CONFIG["analysts"] if "borrow" in entry.get("limits", {})]


def test_every_analyst_has_one_main_account_with_the_same_methods() -> None:
    assert len(MAIN) + len(CONFIG["preparing"]) == 7
    assert len({entry["inspired_by"] for entry in MAIN}) == len(MAIN)
    for entry in MAIN:
        other = ENTRIES[entry["follows"]]
        assert entry["knowledge"] == other["knowledge"] and entry["sizing"]
        assert [(p["name"], p["kind"]) for p in entry["rules"]["plays"]] == [
            (p["name"], p["kind"]) for p in other["rules"]["plays"]]
        assert seven.candidate_id(entry) != seven.candidate_id(
            {**entry, "limits": {**entry["limits"], "risk_per_plan": 0.001}})
        limits = {**CONFIG["limits_per_account"], **entry["limits"]}
        # No borrowed money, and sizes may only shrink after losses.
        assert limits["money_of_all_plans"] == 1.0
        assert limits["risk_per_plan"] <= limits["risk_of_all_plans"]
        shares = limits.get("after_losses", {}).get("shares", [1])
        assert shares[0] == 1 and shares == sorted(shares, reverse=True) and shares[-1] > 0
        names = {play["name"] for play in entry["rules"]["plays"]}
        assert set(limits.get("money_of_play", {})) <= names
    for row in CONFIG["own_sizes"]["accounts"]:
        assert row["said_in_public"] and row["added_by_us"]
    assert (ROOT / CONFIG["own_sizes"]["authority_receipt"]).is_file()


def test_sizes_shrink_after_losses_and_grow_back_only_to_the_start() -> None:
    book = account(coin([(101, 102, 100, 101)] * 200), "cryptocred")
    plan = replace(limit_plan(), play="one")
    usual = sum(book.accept(plan, 101.0).quantities)
    book.limits = {**book.limits, "scale_money": True,
                   "after_losses": {"for_each_play": True, "shares": [1, 0.5, 0.25]}}
    sizes = []
    for earned in (-1, -1, -1, 1, 1, 1):
        book.learn(plan, earned)
        sizes.append(sum(book.accept(plan, 101.0).quantities) / usual)
        # The losses of one method leave the others alone.
        assert sum(book.accept(replace(plan, play="two"), 101.0).quantities) == usual
    assert sizes == pytest.approx([0.5, 0.25, 0.25, 0.5, 1, 1], abs=0.01)


def test_two_methods_may_share_a_coin_only_in_one_direction() -> None:
    book = account(coin([(101, 102, 100, 101)] * 200), "cryptocred")
    one, two = replace(limit_plan(), play="one"), replace(limit_plan(), play="two")
    book.choose([one])
    assert len(book.orders) == 1 and not book.is_free(two)
    book = account(coin([(101, 102, 100, 101)] * 200), "cryptocred")
    book.limits = {**book.limits, "plays_share_a_coin": True, "new_plans_at_once": 2}
    book.choose([one, two])
    assert len(book.orders) == 2 and not book.is_free(one)
    assert not book.is_free(replace(one, play="three", side=-1))


@pytest.mark.parametrize("name", [entry["id"] for entry in MAIN])
def test_a_main_account_never_borrows(name: str, monkeypatch) -> None:
    most, accept = [0.0], seven.Account.accept

    def watched(self, plan, entry):
        order = accept(self, plan, entry)
        if order:
            most.append((self.used()[0] + sum(order.quantities) * entry) / self.equity())
            coins = {}
            for held in self.held.values():
                assert coins.setdefault(held.plan.coin, held.plan.side) == held.plan.side
        return order
    monkeypatch.setattr(seven.Account, "accept", watched)
    simulate(name, START + 30 * DAY)
    assert 0 < max(most) <= 1.0 + 1e-9


# Accounts with borrowed money ---------------------------------------------------------------


def borrowing(rows, plan: seven.Plan, *, paid=0.0) -> tuple[seven.Account, seven.Order]:
    """An account that may borrow three times its own money, with funding every eight hours."""
    item = seven.Coin("X", traders.RunningSeries("X_USDT_PERP", candles(rows), tuple(
        FundingPoint("X_USDT_PERP", FIRST + i * 8 * HOUR, paid) for i in range(60) if paid)),
        0.1, 10**15)
    book = account(item, "aoa")
    book.limits = {**book.limits, "risk_per_plan": 0.5, "risk_of_all_plans": 1, "daily_loss": 1,
                   "borrow": {"times": 3, "stop_within": 0.75, "plays": ["one"], "rates": {"X": 0.02}}}
    order = book.accept(plan, rows[0][0])
    book.enter(order, FIRST, rows[0][0], order.quantities)
    for bar in item.candles:
        book.step(bar.time_ms, ())
    return book, order


def market_plan(side: int, stop: float, play="one") -> seven.Plan:
    return seven.Plan(FIRST, "X", side, (seven.Part(1.0, stop, 100 + side * 99),),
                      leaves_ms=FIRST + 50 * DAY, rank=1, play=play)


@pytest.mark.parametrize("side", [1, -1])
def test_the_stop_comes_well_before_the_exchange_takes_the_position(side: int) -> None:
    times = []
    for away in (1, 5, 10, 20, 25, 30, 40, 60, 80):
        book, order = borrowing([(100, 100, 100, 100)], market_plan(side, 100 - side * away))
        position, rate = book.held["X"], 0.02
        times.append(order.times)
        assert 1 <= order.times <= 3
        # Three times the money for the same share of the account.
        assert order.quantities[0] * 100 / order.times == pytest.approx(2_000, rel=0.02) or away > 20
        if order.times == 1:
            assert book.taken_at(position) is None
            continue
        taken, gone = book.taken_at(position)
        assert away <= 0.75 * abs(100 - taken) + 1e-6
        # What is left there is just the share that the exchange asks for.
        own = 100 / order.times + side * (taken - 100)
        assert own == pytest.approx(rate * taken) and side * gone < side * taken
    assert times == sorted(times, reverse=True) and times[0] == 3 and times[-1] == 1
    # A method that the trader does not borrow for uses its own money only.
    assert borrowing([(100, 100, 100, 100)], market_plan(side, 99, "other"))[1].times == 1


@pytest.mark.parametrize("side", [1, -1])
def test_a_jump_beyond_the_last_price_loses_the_own_money_and_no_more(side: int) -> None:
    jump = 100 - side * 60
    book, order = borrowing([(100, 100, 100, 100), (jump,) * 4], market_plan(side, 100 - side * 10))
    trade, = book.closed
    own = order.quantities[0] * 100 / 3
    assert trade["exitReason"] == "liquidation" and trade["leverage"] == 3
    assert trade["ownMoneyUsd"] == pytest.approx(own, abs=0.01)
    assert trade["netPnlUsd"] + trade["feesUsd"] == pytest.approx(-own, abs=0.01)
    # Without a jump the stop ends the trade first.
    slow = [(100, 100, 100, 100), (100, 100, 85, 86) if side > 0 else (100, 115, 100, 114)]
    trade, = borrowing(slow, market_plan(side, 100 - side * 10))[0].closed
    assert trade["exitReason"] == "stop" and trade["exitPrice"] == 100 - side * 10


def test_funding_is_paid_from_the_own_money_and_may_end_the_position() -> None:
    rows = [(100, 100, 100, 100)] * (20 * 96) + [(100, 100, 92, 92)]
    trade, = borrowing(rows, market_plan(1, 90), paid=0.005)[0].closed
    assert trade["exitReason"] == "liquidation" and trade["exitPrice"] > 90
    assert trade["netPnlUsd"] + trade["feesUsd"] == pytest.approx(-trade["ownMoneyUsd"], rel=0.001)
    assert not borrowing(rows, market_plan(1, 90))[0].closed


@pytest.mark.parametrize("entry", BORROWED, ids=lambda entry: entry["id"])
def test_an_account_borrows_only_within_its_limits(entry: dict, monkeypatch) -> None:
    about, main = CONFIG["borrowed_accounts"], ENTRIES[entry["follows"]]
    most = entry["limits"]["borrow"]["times"]
    assert "compare" in main and "compare" not in entry
    assert entry["rules"] == main["rules"] and entry["knowledge"] == main["knowledge"]
    assert set(about["rates"]) == set(CONFIG["coins"]) and most <= 10
    assert 0 < entry["limits"]["borrow"]["stop_within"] < 1
    assert (ROOT / about["authority_receipt"]).is_file()
    seen, accept = [], seven.Account.accept

    def watched(self, plan, price):
        order = accept(self, plan, price)
        if order:
            size = sum(order.quantities) * price
            seen.append(order.times)
            assert order.times == 1 or plan.play in entry["limits"]["borrow"]["plays"]
            assert size / order.times <= self.free_money() * (1 + 1e-9)
            assert self.used()[0] + size / order.times <= self.equity() * (1 + 1e-9)
        return order
    monkeypatch.setattr(seven.Account, "accept", watched)
    row = simulate(entry["id"], START + 30 * DAY)
    assert 1 < max(seen) <= entry["limits"]["borrow"].get("times_with_gains", most) and row["closedCount"]
    assert all(trade["liquidationPrice"] > 0 for trade in row["open"] if "leverage" in trade)


def test_seven_accounts_are_ranked_one_for_each_person() -> None:
    ranked = [entry for entry in CONFIG["analysts"] if "follows" in entry and "compare" not in entry]
    assert len(ranked) == 7 == len({entry["inspired_by"] for entry in ranked})


def test_more_is_borrowed_only_when_the_account_has_earned_the_own_money() -> None:
    book, _ = borrowing([(100, 100, 100, 100)], market_plan(1, 99))
    book.limits["borrow"]["times_with_gains"] = 10
    book.held.clear()
    book.cash = 12_000
    assert book.times_for(market_plan(1, 99), 100) == 3
    book.cash = 13_000
    assert book.times_for(market_plan(1, 99), 100) == 10
    # The distance of the stop still decides.
    assert book.times_for(market_plan(1, 80), 100) < 4


def test_the_page_names_and_explains_every_account() -> None:
    page = (ROOT / "web/assets/js/trader-guide.js").read_text(encoding="utf-8")
    for entry in CONFIG["analysts"]:
        assert f'"{seven.candidate_id(entry)}": [' in page, entry["id"]
        assert f'"{entry["id"]}": [' in page, entry["id"]


def test_a_short_whose_target_is_below_zero_is_not_closed_at_once() -> None:
    # The box is much higher than the price after the fall, as in OM on 2025-05-31.
    deep = [(o, h, 60.0 if low == 100 else low, *rest) for o, h, low, *rest in long_box_rows()]
    rows = upside_down(deep, top=118.0)
    item = coin(rows)
    (plan,) = [p for p in seven.load_analyst(ENTRIES["brandt"], CONFIG).plans(item, FIRST)
               if p.side < 0]
    assert plan.possible(6.0) and {part.target for part in plan.parts} == {item.tick}
    book = play([(6.0,) * 4] * 96, "brandt", plan, [1.0, 1.0])
    assert not book.closed and sum(book.held["X"].left) == 2


@pytest.mark.parametrize("kind, number", [
    ("TREND_PULLBACK", None), ("MAJORITY", 0), ("WASHED_OUT", 1)])
def test_a_price_below_zero_becomes_the_smallest_price(kind: str, number: int | None) -> None:
    rules = {"minimum_net_reward": 0.1, "maximum_hours": 24}
    analyst = seven.KINDS[kind](rules, COST) if number is None else (
        (top.Majority, top.WashedOut)[number](rules, COST))
    item = coin([(1.0,) * 4] * 8, tick=0.01)
    short = analyst.market_order(item, -1, FIRST, -1.5, [0.5, 2.0], FIRST)
    long = analyst.market_order(item, 1, FIRST, -0.5, [4.0, 7.0], FIRST)
    assert [(part.stop, part.target) for part in short.parts] == [(1.5, 0.01)] * 2
    assert [(part.stop, part.target) for part in long.parts] == [(0.01, 4.0), (0.01, 7.0)]
    assert short.possible(1.0) and long.possible(1.0)


def test_an_account_refuses_a_plan_with_a_price_on_the_wrong_side(monkeypatch) -> None:
    part = seven.Part(1.0, 1.1, 6.3)  # A short that wants to buy back far above its entry.
    monkeypatch.setattr(seven.LongBox, "plans", lambda self, coin, start: [
        seven.Plan(start, coin.name, -1, (part,), start + seven.DAY_MS, 0.0)])
    with pytest.raises(ValueError, match="wrong side"):
        simulate("brandt", START + 20 * seven.DAY_MS)
