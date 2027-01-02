"""The history check with made-up prices only."""
from __future__ import annotations

import json
import sys
from array import array
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import analyst_seven_v0_1 as seven
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import pionex_all_coin_sources_v0_1 as sources
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research import seven_history_check_v0_1 as check
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import run_seven_history_check_v0_1 as script  # noqa: E402
from test_research_seven_v0_1 import ENTRIES, loose  # noqa: E402
from test_research_traders_v0_1 import walk  # noqa: E402

CONFIG, LIVE = script.load(script.CONFIG), script.live.load_config()
DAY, STEP = check.DAY_MS, check.STEP_MS
FIRST, START, END = (utc_ms(f"2021-{day}T00:00:00Z") for day in ("01-01", "03-01", "04-10"))
RULES = {**CONFIG["summary"], "resamples": 500}


def piece(name: str, seed: int, days: int = 99) -> check.Piece:
    bars = array("d", [v for c in walk(seed, days) for v in (
        c.open, c.high, c.low, c.close, c.volume)])
    funding = tuple(FundingPoint(name, FIRST + i * DAY // 3, 0.0001) for i in range(days * 3))
    months = {utc_ms(f"2021-{month}-01T00:00:00Z"): 1e9 - seed for month in ("03", "04")}
    return check.Piece(name, FIRST, bars, funding, 0.01, months)


NAMES = ["BTC", "ETH", "SOL", "XRP", "ADA", "DOGE"]
PIECES = [piece(name, seed) for seed, name in enumerate(NAMES)]


def live_config() -> dict:
    """The live engine with the free order sizes of the check."""
    return {**LIVE, "start_utc": "2021-03-01T00:00:00Z", "end_utc": "2021-04-10T00:00:00Z",
            "price_steps": dict.fromkeys(NAMES, 0.01),
            "order_rules": {"coins": dict.fromkeys(NAMES, check.FREE_SIZES)}}


@pytest.mark.parametrize("name", list(ENTRIES))
def test_the_check_trades_exactly_like_the_live_engine(name):
    entry, config = loose(name), live_config()
    series = {p.name: traders.RunningSeries(p.name, p.coin().candles, p.funding) for p in PIECES}
    expected = seven.simulate(entry, series, config)
    plans = [item for month in check.months_between(START, END) for item in check.month_plans(
        [entry], PIECES, month, cost=0.001, lookback_days=400, coins=100)[entry["id"]]]
    account, days = check.replay(
        entry, plans, check.Lanes(lambda index, _: PIECES[index].coin(), 9), config=config,
        cost=0.001, start_ms=START, end_ms=END)
    keys = ("coin", "side", "enteredAtMs", "entryPrice", "netPnlUsd", "r", "exits")
    closed = [t for t in account.closed if t["exitReason"] != "end_of_history"]
    wanted = expected["closed"]
    assert sorted([[t[k] for k in keys] for t in closed], key=str) == sorted(
        [[t[k] for k in keys] for t in wanted], key=str)
    assert [round(value, 4) for value in days] == [
        day["equityUsd"] for day in expected["days"]]
    assert account.placed == expected["ordersPlaced"]


def test_the_examples_above_contain_trades():
    config, series = live_config(), {
        p.name: traders.RunningSeries(p.name, p.coin().candles, p.funding) for p in PIECES}
    traded = [name for name in ENTRIES if seven.simulate(loose(name), series, config)["closed"]]
    assert len(traded) >= 6, traded


def test_plans_do_not_change_when_later_candles_do():
    later = [replace(p, bars=array("d", [*p.bars[:59 * 96 * 5], *(
        v * 3 for v in p.bars[59 * 96 * 5:])])) for p in PIECES]  # from 2021-03-01 on
    before = utc_ms("2021-02-01T00:00:00Z")
    early = [[replace(p, turnover={before: 1.0}) for p in group] for group in (PIECES, later)]
    entries = [loose(name) for name in ENTRIES]
    first, second = (check.month_plans(entries, group, before, cost=0.001, lookback_days=180,
                                       coins=100) for group in early)
    assert first == second and any(first.values())


def test_the_closed_year_cannot_be_read():
    candles = [sources.QuarterCandle(check.CLOSED_FROM_MS - (6 - i) * 4 * 3_600_000, 1, 1, 1, 1, 1,
                                     array("d", [1] * 80)) for i in range(12)]
    series = panel.contiguous_series("BTCUSDT", candles, ())[0]
    with pytest.raises(check.HistoryCheckError):
        check.piece_of(series, CONFIG["coins"]["eligibility"])
    moved = deepcopy(CONFIG)
    moved["periods"]["end_exclusive_utc"] = "2025-09-01T00:00:00Z"
    with pytest.raises(Exception, match="closed year"):
        script.check_scope(moved)
    late = replace(PIECES[0], first_ms=check.CLOSED_FROM_MS - DAY)
    assert late.coin().end == check.CLOSED_FROM_MS


def test_every_training_fold_ends_a_month_before_its_check():
    split, covered = CONFIG["training_split"], []
    for fold in split["folds"]:
        gap = utc_ms(fold["check"][0]) - utc_ms(fold["train_end_exclusive_utc"])
        assert gap >= split["gap_days"] * DAY
        covered += fold["check"]
    assert [covered[0], *covered[1::2]] == CONFIG["periods"]["year_boundaries_utc"]
    assert covered[2::2] == covered[1:-1:2]


def test_the_largest_coins_of_the_month_are_used():
    month = utc_ms("2021-03-01T00:00:00Z")
    assert [PIECES[i].name for i in check.universe(PIECES, month, 2)] == ["BTC", "ETH"]
    assert check.universe(PIECES, utc_ms("2021-02-01T00:00:00Z"), 2) == []


def test_a_coin_that_disappears_is_sold_at_its_last_price():
    entry = {**ENTRIES["brandt"]}
    gone = piece("XRP", 3, 70)
    at, price = FIRST + 69 * DAY, gone.price(FIRST + 69 * DAY)
    plan = seven.Plan(at, "XRP", 1, (seven.Part(0.5, price / 2, price * 2),) * 2,
                      leaves_ms=at + 30 * DAY, rank=1)
    account, days = check.replay(
        entry, [(0, plan)], check.Lanes(lambda *_: gone.coin(), 1), config=live_config(),
        cost=0.001, start_ms=START, end_ms=END)
    trade, = account.closed
    assert trade["exitReason"] == "no_longer_traded"
    assert trade["exitPrice"] == gone.bars[-2] and trade["exitedAtMs"] == gone.end_ms
    assert len(days) == (END - START) // DAY


def test_two_methods_in_one_coin_both_end_with_their_coin():
    entry, gone = ENTRIES["sam-main"], piece("BTC", 3, 95)
    first, second = START + 9 * DAY // 2, utc_ms("2021-04-02T00:00:00Z")
    plans = [seven.Plan(at, "BTC", 1, (seven.Part(1, gone.price(at) / 2, gone.price(at) * 2),),
                        leaves_ms=at + 30 * DAY, rank=1, play=play)
             for at, play in ((first, "a"), (second, "b"))]
    loaded = []

    def load(_, month):
        loaded.append(month)
        return gone.coin()
    account, _ = check.replay(
        entry, [(0, plan) for plan in plans], check.Lanes(load, 9), config=live_config(),
        cost=0.001, start_ms=START, end_ms=END)
    assert [t["exitReason"] for t in account.closed] == ["no_longer_traded"] * 2
    assert [t["enteredAtMs"] for t in account.closed] == [first, second]
    assert loaded == [START, utc_ms("2021-04-01T00:00:00Z")]


def test_fifteen_minute_candles_survive_the_merge():
    bars = [Candle(FIRST + i * STEP, 10 + i, 12 + i, 9 + i, 11 + i, 1.5) for i in range(96 * 101)]
    series, = panel.contiguous_series("SOLUSDT", sources.with_quarters(bars), ())
    rules = {**CONFIG["coins"]["eligibility"], "minimum_median_daily_volume_usd": 1}
    found = check.piece_of(series, rules)
    assert found.coin().candles == tuple(bars) and found.name == "SOL" and found.tick == 1
    assert check.price_step([0.1, 0.00012, 3.0]) == pytest.approx(1e-5)


def trades(values, start="2021-08-01T00:00:00Z", gap=10):
    return [{"coin": f"C{i % 9}", "side": "LONG", "situation": "UP_QUIET", "r": value,
             "costR": 0.1, "bitcoinPct": 1.0, "enteredAtMs": utc_ms(start) + i * gap * DAY}
            for i, value in enumerate(values)]


def test_verdicts_need_enough_trades_and_months():
    def verdict(rows):
        return check.summarize(rows, RULES, tries=100, seed="x")["verdict"]
    assert verdict(trades([1.0, 0.8] * 30)) == check.EARNED
    assert verdict(trades([-1.0, -0.8] * 30)) == check.LOST
    assert verdict(trades([1.0, -1.0] * 30)) == check.UNCLEAR
    assert verdict(trades([1.0] * 29)) == check.TOO_FEW
    assert verdict(trades([1.0] * 60, gap=1)) == check.TOO_FEW  # only two months


def test_a_method_that_lost_before_may_earn_now():
    rows = trades([-1.0, -0.6] * 36) + trades([1.0, 0.6] * 36, "2023-08-01T00:00:00Z")
    found = check.recent_change(rows, RULES, utc_ms("2023-08-01T00:00:00Z"), "x")
    assert found["change"] == check.BETTER
    assert found["earlier"]["averageR"] == -0.8 and found["recent"]["averageR"] == 0.8


def test_more_tries_make_the_strict_check_harder():
    rows = trades([1.0, -0.7] * 60, gap=31)
    assert check.summarize(rows, RULES, tries=1, seed="x")["earnedAfterCountingTries"]
    assert not check.summarize(rows, RULES, tries=5000, seed="x")["earnedAfterCountingTries"]


def test_nothing_runs_before_all_seven_are_ready(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(script, "fetch_published", lambda url: pytest.fail("no download"))
    monkeypatch.setattr(sys, "argv", ["x", "--earlier", str(tmp_path), "--output", str(tmp_path)])
    script.main()
    assert json.loads(capsys.readouterr().out)["status"] == "WAITING"
    assert not any(value for value in CONFIG["authority"].values())


def test_the_identity_follows_the_rules_and_not_the_switch():
    started = {**CONFIG, "status": "X", "authority": {"execution_authorized": True}}
    assert script.result_id(CONFIG, LIVE) == script.result_id(started, LIVE)
    changed = deepcopy(LIVE)
    changed["analysts"][0]["rules"]["plays"][0]["rules"]["maximum_hours"] += 1
    assert script.result_id(CONFIG, LIVE) != script.result_id(CONFIG, changed)


def test_the_whole_check_runs_on_made_up_prices():
    config = deepcopy(CONFIG)
    config["summary"] = RULES
    config["periods"] |= {
        "extra_year_start_utc": "2021-03-01T00:00:00Z", "check_start_utc": "2021-03-01T00:00:00Z",
        "recent_start_utc": "2021-04-01T00:00:00Z", "end_exclusive_utc": "2021-04-10T00:00:00Z",
        "year_boundaries_utc": ["2021-03-01T00:00:00Z", "2021-04-10T00:00:00Z"]}
    live = {**LIVE, "analysts": [loose(name) for name in ENTRIES]}
    report = script.evaluate(config, live, PIECES, ["an-older-rule"], workers=2)
    json.dumps(report, allow_nan=False)
    assert set(report["accounts"]) == set(ENTRIES)
    assert sum(method["all"]["trades"] for method in report["methods"]) > 0
    assert report["tries"]["rules"] == len({m["ruleId"] for m in report["methods"]}) + 1
    assert report == script.evaluate(config, live, PIECES, ["an-older-rule"], workers=1)
