from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import fixed_risk_pullback_v0_1 as pullback
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import run_high_risk_contracts_v0_1 as contest  # noqa: E402
from test_research_traders_v0_1 import walk  # noqa: E402

FULL = contest.load_config(contest.PULLBACK)
STEP, DAY = pullback.STEP_MS, pullback.DAY_MS
START = utc_ms(FULL["start_utc"])
FIRST = START - 40 * DAY
# Invented prices rarely rise by 30 percent, so these tests ask for less strength.
CONFIG = {**FULL, "rules": {**FULL["rules"], "minimum_gain": 0.0},
          "random": {**FULL["random"], "accounts": 3}}
CANDLES = {f"C{seed}": walk(seed, 80, FIRST) for seed in range(8)}


def series(end_ms: int, candles=CANDLES, rate: float = 1e-4) -> dict[str, traders.RunningSeries]:
    return {coin: traders.RunningSeries(coin, tuple(c for c in rows if c.time_ms < end_ms), tuple(
        FundingPoint(coin, at, rate) for at in range(FIRST, end_ms, DAY // 3)))
        for coin, rows in candles.items()}


def steady(*, dip: float = 0.0, last: int = 3) -> tuple[Candle, ...]:
    """A steady rise of two percent a day. `dip` lowers one candle before the start."""
    rows, price = [], 100.0
    for i in range((40 + last) * 96):
        close = price * 1.02 ** (1 / 96)
        rows.append(Candle(FIRST + i * STEP, price, close, price, close, 1.0))
        price = close
    at = 40 * 96 - 5
    rows[at] = replace(rows[at], low=rows[at].low * (1 - dip))
    return tuple(rows)


@pytest.fixture(scope="module")
def late() -> tuple[dict, list[dict]]:
    return pullback.simulate(series(START + 30 * DAY + 5 * STEP), CONFIG)


def test_config_is_research_only_and_fixed_before_its_start() -> None:
    assert not any(FULL["authority"].values()) and FULL["monthly_budget_usd"] == 0
    receipt = json.loads((ROOT / FULL["authority_receipt"]).read_text(encoding="utf-8"))
    assert receipt["config"] == contest.PULLBACK
    assert FULL["branch"] != contest.load_config()["branch"]
    assert START < utc_ms(FULL["review"]["at_utc"]) < utc_ms(FULL["end_utc"])
    paper = [*(ROOT / "src/crypto_autopilot/paper").glob("*.py"),
             *(ROOT / "scripts").glob("*github_paper*.py")]
    assert not any("fixed_risk_pullback" in path.read_text(encoding="utf-8") for path in paper)


def test_a_later_run_does_not_change_what_already_happened(late) -> None:
    early = pullback.simulate(series(START + 12 * DAY + STEP), CONFIG)
    for before, after in zip([early[0], *early[1]], [late[0], *late[1]], strict=True):
        assert len(before["days"]) == 12 and after["days"][:12] == before["days"]
        assert after["closed"][:before["closedCount"]] == before["closed"]
    assert late[0]["closedCount"] > 10


def test_every_trade_risks_the_same_share_and_the_limit_holds(late) -> None:
    rules = CONFIG["rules"]
    for row in [late[0], *late[1]]:
        trades = [*row["closed"], *row["open"]]
        assert row["equityUsd"] - 10_000 == pytest.approx(
            sum(trade["netPnlUsd"] for trade in trades), abs=0.05)
        values = {day["atMs"]: day["equityUsd"] for day in row["days"]}
        for trade in trades:
            at = trade["enteredAtMs"]
            about = values.get(at // DAY * DAY, 10_000)
            risked = trade["notionalUsd"] * (1 - trade["stopPrice"] / trade["entryPrice"])
            assert risked <= rules["risk_per_trade"] * about * 1.05
            running = [t for t in trades if t["enteredAtMs"] <= at < t.get("exitedAtMs", 10**15)]
            assert len({t["coin"] for t in running}) == len(running)
            assert sum(t["notionalUsd"] for t in running) <= rules["maximum_exposure"] * about * 1.1
        assert {trade["exitReason"] for trade in row["closed"]} <= {"stop", "trend_end"}


def test_only_a_strong_coin_that_came_back_is_bought() -> None:
    def found(rows, **rules) -> list[pullback.Entry]:
        config = {**FULL, "rules": {**FULL["rules"], **rules}}
        coins = {"A": pullback.Coin(series(START + DAY, {"A": rows})["A"], config["rules"])}
        return pullback.entries(coins, config)

    # Without a touch of the average there is no entry. A stop beyond four percent is skipped.
    assert found(steady()) == [] and found(steady(dip=0.02)) == []
    first = found(steady(dip=0.10), maximum_stop=0.2)[0]
    assert first.at_ms == START and first.distance == pytest.approx(0.10, abs=0.005)
    assert first.strength == pytest.approx(1.02 ** 20 - 1)
    assert found(steady(dip=0.10)) == []
    assert found(steady(dip=0.10), maximum_stop=0.2, minimum_gain=0.6) == []


def test_an_entry_uses_closed_candles_and_the_next_open_only(late) -> None:
    items = series(START + 10 * DAY)
    coins = {name: pullback.Coin(item, CONFIG["rules"]) for name, item in items.items()}
    whole = pullback.entries(coins, CONFIG)
    cut = START + 5 * DAY
    part = pullback.entries({name: pullback.Coin(item, CONFIG["rules"])
                             for name, item in series(cut + STEP).items()}, CONFIG)
    assert part and part == [entry for entry in whole if entry.at_ms <= cut]


def one_trade(*changes: tuple[int, dict], rate: float = 0.0) -> dict:
    """A purchase at the start with a stop three percent below, in otherwise flat prices."""
    rows = [Candle(FIRST + i * STEP, 100.0, 100.0, 100.0, 100.0, 1.0) for i in range(43 * 96)]
    for index, values in changes:
        rows[40 * 96 + index] = replace(rows[40 * 96 + index], **values)
    coins = {"A": pullback.Coin(series(START + 3 * DAY, {"A": tuple(rows)}, rate)["A"],
                                FULL["rules"])}
    return pullback.account({"id": "x"}, [pullback.Entry(START, "A", 0.03, 1.0)], coins, FULL)


def test_the_stop_loses_half_a_percent_and_a_gap_loses_more() -> None:
    normal = one_trade((10, {"low": 96.0}))["closed"][0]
    assert normal["exitReason"] == "stop"
    assert normal["exitPrice"] == pytest.approx(97 * 0.9995)
    # Costs of both sides come on top of the half percent.
    assert normal["r"] == pytest.approx(-1.05, abs=0.02)
    assert normal["netPnlUsd"] == pytest.approx(-52.5, abs=1)
    gap = one_trade((10, {"open": 90.0, "low": 89.0, "close": 90.0}))["closed"][0]
    assert gap["exitPrice"] == pytest.approx(90 * 0.9995) and gap["r"] < -3


def test_funding_is_paid_after_the_entry_and_the_trend_ends_the_trade() -> None:
    row = one_trade(rate=0.001)
    # Eight payments in three days. The one at the entry belongs to earlier holders.
    assert row["open"][0]["fundingUsd"] == pytest.approx(
        8 * 0.001 * row["open"][0]["notionalUsd"], rel=1e-3)
    ended = one_trade((95, {"close": 98.0, "low": 98.0}))["closed"][0]
    assert ended["exitReason"] == "trend_end" and ended["exitedAtMs"] == START + DAY


def test_random_accounts_take_the_same_trades_later() -> None:
    real = [pullback.Entry(START + n * pullback.FOUR_HOURS, "A", 0.02, 0.4) for n in range(50)]
    later = pullback.random_entries(real, 1, FULL)
    waits = [(b.at_ms - a.at_ms) // pullback.FOUR_HOURS for a, b in zip(real, later, strict=True)]
    assert min(waits) >= 1 and max(waits) <= 42 and len(set(waits)) > 10
    assert [b.distance for b in later] == [a.distance for a in real]
    assert later == pullback.random_entries(real, 1, FULL) != pullback.random_entries(real, 2, FULL)


def test_the_review_needs_trades_a_gain_and_more_than_luck() -> None:
    at = utc_ms(FULL["review"]["at_utc"])

    def row(value: float, closed: int = 30) -> dict:
        return {"days": [{"atMs": at, "equityUsd": value}], "closed": [{"exitedAtMs": at}] * closed}

    assert pullback.review(row(10_100), [row(10_050)], FULL) is True
    assert pullback.review(row(10_100), [row(10_100)], FULL) is False
    assert pullback.review(row(9_900), [row(9_000)], FULL) is False
    assert pullback.review(row(10_100, 29), [row(9_000)], FULL) is False
    assert pullback.review({"days": [], "closed": []}, [], FULL) is None
