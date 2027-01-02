"""top hears the seven analysts as they stood before each moment. Made-up prices only."""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import run_research_seven_v0_1 as contest  # noqa: E402
import test_research_seven_v0_1 as made_up  # noqa: E402
from crypto_autopilot.research import analyst_seven_v0_1 as seven  # noqa: E402
from crypto_autopilot.research import analyst_top_v0_1 as top  # noqa: E402
from test_research_seven_v0_1 import CONFIG, DAY, FACTS, FIRST, HOUR, START, STEP  # noqa: E402
from test_research_seven_v0_1 import coin, fixed_times, one_day  # noqa: E402, F401

ENTRY, = contest.eighth(CONFIG)
RANKED = [entry for entry in CONFIG["analysts"] if "follows" in entry and "compare" not in entry]


def voice(name: str, *trades, plans=()) -> top.Voice:
    return top.Voice(name, seven.Analyst({}, 0.001), plans, trades)


def trade(name: str, side="LONG", since=0, until=None, r=1.0, **more) -> dict:
    return {"coin": name, "side": side, "enteredAtMs": since, "r": r, "play": "one",
            **({} if until is None else {"exitedAtMs": until}), **more}


def choose(*voices, number=0, at=10 * DAY, side=1, name="X"):
    analyst = top.Top(ENTRY["rules"], 0.001)
    analyst.voices = [*voices, *(voice(str(i)) for i in range(7 - len(voices)))]
    plan = seven.Plan(at, name, side, (seven.Part(1, 90, 120),), leaves_ms=at + DAY, rank=1, play="one")
    return analyst.score(number, plan)


def test_top_has_an_account_and_a_receipt_of_its_own() -> None:
    contest.check_scope(CONFIG)
    about = CONFIG["top"]
    receipt = json.loads((ROOT / about["authority_receipt"]).read_text(encoding="utf-8"))
    assert receipt["config_part"] == "top" and ENTRY["id"] == "top"
    assert ENTRY["branch"] not in {entry["branch"] for entry in CONFIG["analysts"]}
    assert ENTRY["rules"]["voices"] == len(RANKED) == 7
    assert seven.candidate_id(ENTRY) != seven.candidate_id(
        {**ENTRY, "limits": {**ENTRY["limits"], "risk_per_plan": 0.01}})


def test_a_position_is_known_only_after_its_candle_and_until_its_end() -> None:
    one = voice("a", trade("X", since=DAY, until=2 * DAY), trade("X", since=5 * DAY),
                trade("Y", since=DAY, until=DAY + STEP), trade("Z", "SHORT", DAY, 3 * DAY))
    assert one.holds(DAY) == {} and one.holds(DAY + STEP) == {"X": 1, "Z": -1}
    assert one.holds(2 * DAY - 1) == {"X": 1, "Z": -1} and one.holds(2 * DAY) == {"Z": -1}
    assert one.holds(4 * DAY) == {} and one.holds(9 * DAY) == {"X": 1}
    assert one.record("one", 2 * DAY - 1) == [1.0] and len(one.record("one", 3 * DAY)) == 3


def test_analysts_with_mostly_the_same_positions_are_one_voice() -> None:
    held = [{"A": 1, "B": 1}, {"A": 1}, {}, {"C": 1}, {"A": -1}]
    assert sorted(map(sorted, top.groups(held, 0.5))) == [[0, 1], [3], [4]]
    # Two voices that a third one joins become one.
    assert top.groups([{"A": 1}, {"B": 1}, {"A": 1, "B": 1}], 0.5) == [{0, 1, 2}]


def test_a_plan_needs_a_second_opinion_or_a_good_record() -> None:
    assert choose(voice("a")) is None
    agrees, against = voice("b", trade("X")), voice("c", trade("X", "SHORT"))
    assert choose(voice("a"), agrees) > 0
    assert choose(voice("a"), agrees, against) is None
    assert choose(voice("a"), voice("b", trade("BTC"))) > 0  # Bitcoin speaks for the market.
    # An analyst that holds the same as the first one is no second opinion.
    assert choose(voice("a", trade("X")), agrees) is None
    good = [trade("Q", since=i, until=i + STEP * 2, r=1.0) for i in range(10)]
    bad = [{**row, "r": -1.0} for row in good]
    assert choose(voice("a", *good)) == pytest.approx(10 / 30)
    assert choose(voice("a", *good[:9])) is None
    assert choose(voice("a", *bad), agrees) is None
    # Trades that end later are not known yet.
    later = [{**row, "exitedAtMs": 11 * DAY} for row in good]
    assert choose(voice("a", *later)) is None


def test_it_returns_after_a_stop_only_when_the_price_proves_the_direction() -> None:
    play = top.WashedOut(ENTRY["rules"]["own"][1]["rules"], 0.001)
    days = [one_day(100, 101, 99, 100), one_day(100, 100, 90, 92), one_day(92, 103, 91, 102),
            one_day(102, 103, 101, 102)]
    item = coin([row for day in days for row in day])
    lost = trade("X", since=FIRST, until=FIRST + DAY + HOUR, r=-1.0, entryPrice=100.0,
                 exitPrice=94.0, exitReason="stop")
    play.voices = [voice("a", lost), voice("b", lost)]
    plan, = play.plans(item, FIRST)
    assert plan.side == 1 and plan.at_ms > FIRST + 2 * DAY
    assert plan.parts[0].stop == pytest.approx(90 - 0.1)
    entry = item.candles[item.index(plan.at_ms)].open
    assert plan.parts[0].target == pytest.approx(entry + 2 * (entry - 89.9), abs=0.11)
    for changes in ({"entryPrice": 110.0, "exitPrice": 104.0}, {"exitReason": "target"},
                    {"exitPrice": 98.0}):
        play.voices = [voice("a", {**lost, **changes})]
        assert play.plans(item, FIRST) == []


def test_the_majority_opens_bitcoin_and_leaves_when_it_is_gone() -> None:
    play = top.Majority(ENTRY["rules"]["own"][0]["rules"], 0.001)
    rows = [row for _ in range(40) for row in one_day(100, 102, 98, 100)]
    item = replace(coin(rows), name="BTC") if hasattr(coin(rows), "__dataclass_fields__") else coin(rows)
    item.name = "BTC"
    until = FIRST + 33 * DAY
    play.voices = [voice(str(i), trade(f"C{i}", since=FIRST + 30 * DAY, until=until)) for i in range(3)]
    plans = list(play.plans(item, FIRST))
    assert [plan.at_ms for plan in plans] == [FIRST + 31 * DAY, FIRST + 32 * DAY]
    assert all(plan.side == 1 for plan in plans)
    position = seven.Position(plans[0], plans[0].at_ms, 100, 1, [1.0], [90.0], 10, 90)
    play.manage(position, item, FIRST + 32 * DAY)
    assert not position.marks
    play.manage(position, item, until)
    assert position.marks["leave"] == "voices_gone"


def simulate(end_ms: int) -> tuple[dict, dict]:
    voices, kept = [], {}
    for entry in RANKED:
        keep: dict = {}
        row = seven.simulate(made_up.loose(entry["id"]), made_up.series(end_ms),
                             made_up.TEST_CONFIG, FACTS, keep)
        voices.append(top.Voice(entry["inspired_by"], keep["analyst"], keep["plans"],
                                (*row["closed"], *row["open"])))
    return seven.simulate(ENTRY, made_up.series(end_ms), made_up.TEST_CONFIG,
                          {**FACTS, "voices": voices}, kept), kept


def test_a_later_run_does_not_change_what_top_already_did() -> None:
    early, _ = simulate(START + 20 * DAY + STEP)
    late, kept = simulate(START + 30 * DAY)
    assert early["closedCount"] > 2 and late["days"][:20] == early["days"]
    assert [t for t in late["closed"] if t["exitedAtMs"] <= START + 20 * DAY] == [
        t for t in early["closed"] if t["exitedAtMs"] <= START + 20 * DAY]
    # Hearing and the own ideas add up to the account.
    heard, own = top.parts(late)
    assert heard["tradeCount"] + own["tradeCount"] == len(late["closed"]) + len(late["open"])
    assert heard["tradeCount"] and heard["netPnlUsd"] + own["netPnlUsd"] == pytest.approx(
        late["equityUsd"] - 10_000, abs=0.05)
    analyst = kept["analyst"]
    assert all(analyst.origin(plan)[1].parts == plan.parts for plan in kept["plans"])


def test_without_all_seven_nothing_is_calculated() -> None:
    with pytest.raises(ValueError, match="all seven"):
        seven.simulate(ENTRY, made_up.series(START + DAY), made_up.TEST_CONFIG, {"voices": []})
