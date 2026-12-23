from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.exchanges.pionex_public import PionexAPIError
from crypto_autopilot.models import Candle
from crypto_autopilot.research import hedged_funding_analyst_v0_1 as hedge
from crypto_autopilot.research import research_league_v0_1 as league
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research.trend_family_evaluation_v0_1 import (
    aggregate,
    risk_from_config,
    utc_ms,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import run_research_traders_v0_1 as runner  # noqa: E402
from test_research_traders_v0_1 import walk  # noqa: E402

CONFIG = runner.load(runner.LEAGUE)
ANALYST = next(a for a in runner.load_analysts(CONFIG) if isinstance(a, hedge.HedgedFunding))
COST, HOUR = CONFIG["costs_bps_per_side"], 3_600_000
STEP, DAY, BAR = traders.STEP_MS, traders.DAY_MS, hedge.BAR_MS
START, FIRST = utc_ms(CONFIG["start_utc"]), utc_ms(CONFIG["candles_from_utc"])
RATE = 0.0003  # Three payments a day are 33 percent a year, so every setting enters.


def flat(days: int = 90, price: float = 100.0) -> tuple[Candle, ...]:
    return tuple(Candle(FIRST + i * STEP, *(price,) * 4, 5_000.0) for i in range(days * 96))


def payments(coin: str, rate, until: int) -> tuple[FundingPoint, ...]:
    return tuple(FundingPoint(coin + "_USDT_PERP", at, rate(at) if callable(rate) else rate)
                 for at in range(START - 7 * DAY, until, 8 * HOUR))


def market(rows: dict, now: int, rate=RATE) -> tuple[dict, dict]:
    """What a run at this moment knows. The last spot candle may still be running."""
    series, spot = {}, {}
    for coin, candles in rows.items():
        known = tuple(c for c in candles if c.time_ms + STEP <= now)
        series[coin] = traders.RunningSeries(coin + "_USDT_PERP", known, payments(coin, rate, now))
        spot[coin] = hedge._four_hours(known)
    return series, spot


def account(rows: dict, now: int, rate=RATE, **changes) -> dict:
    series, spot = market(rows, now, rate)
    return hedge.account(replace(ANALYST, coins=tuple(rows)), series, changes.get("spot", spot),
                         capital=10_000.0, start_ms=START, end_ms=utc_ms(CONFIG["end_utc"]),
                         cost=COST)


def test_the_analyst_keeps_the_rules_of_the_finished_plan() -> None:
    plan = json.loads((ROOT / "config/hedged_funding_plan_v0_1.json").read_text(encoding="utf-8"))
    assert ANALYST.plan["rules"] == plan["rules"] and ANALYST.plan["strategy"]["slots"] == 10
    base = ANALYST.plan["costs_bps_per_side"]["base"]
    assert {key: base[key] for key in COST} == COST
    assert set(ANALYST.coins) <= set(CONFIG["coins"]) and len(ANALYST.coins) == 52
    receipt = runner.load("research/receipts/2026-12-23-research-league-hedged-funding-v0-1-authority.json")
    assert receipt["config"] == runner.LEAGUE and receipt["analyst"] == ANALYST.analyst_id


def test_one_coin_earns_its_funding_minus_costs() -> None:
    row = account({"BTC": flat()}, START + 5 * DAY + STEP)
    # Half of a slot is in each leg. Opening costs 5 + 10 bps on spot and 5 + 5 on the perpetual.
    opened = 1 - 0.5 * 0.0025
    for number, day in enumerate(row["days"], start=1):
        # The payment at midnight belongs to the next day, because its candle starts there.
        slot = opened * (1 + 0.5 * RATE * (3 * number - 1))
        assert day["equityUsd"] == pytest.approx(9_000 + 1_000 * slot, abs=0.01)
    assert len(row["days"]) == 5 and row["closed"] == []
    [position] = row["open"]
    assert position["side"] == "HEDGED" and position["notionalUsd"] == pytest.approx(1_000)
    assert position["fundingUsd"] < 0 < position["feesUsd"]
    assert row["equityUsd"] == pytest.approx(10_000 + position["netPnlUsd"], abs=0.01)


def test_a_position_ends_when_funding_falls_and_the_money_adds_up() -> None:
    coins = {coin: walk(seed, 90) for seed, coin in enumerate(ANALYST.coins[:14])}
    row = account(coins, START + 12 * DAY + 5 * STEP,
                  lambda at: RATE if at < START + 4 * DAY else -RATE)
    assert row["closed"] and not row["open"]
    assert {trade["exitReason"] for trade in row["closed"]} == {"funding"}
    assert row["equityUsd"] == pytest.approx(
        10_000 + sum(trade["netPnlUsd"] for trade in row["closed"]), abs=0.05)
    first = [trade for trade in row["closed"] if trade["enteredAtMs"] == START]
    # Fourteen coins wanted a place and there are ten. Settings can leave on different days.
    assert len({trade["coin"] for trade in first}) == 10
    assert sum(trade["notionalUsd"] for trade in first) == pytest.approx(10_000, abs=0.01)


@pytest.mark.parametrize("early", [4 * DAY + STEP, 4 * DAY + 3 * HOUR, 6 * DAY + 23 * HOUR])
def test_a_later_run_does_not_change_what_already_happened(early: int) -> None:
    coins = {coin: walk(seed, 90) for seed, coin in enumerate(ANALYST.coins[:14])}

    def rate(at: int) -> float:
        return RATE if (at - START + 11 * DAY) // (4 * DAY) % 2 == 0 else -3 * RATE

    old, new = account(coins, START + early, rate), account(coins, START + 11 * DAY + BAR, rate)
    assert old["days"] == new["days"][:len(old["days"])] and len(old["days"]) == early // DAY
    assert old["closed"] and old["closed"] == [
        trade for trade in new["closed"] if trade["exitedAtMs"] <= START + early]


def test_nothing_happens_before_the_start_or_without_a_spot_price() -> None:
    row = account({"BTC": flat()}, START - DAY)
    assert row["days"] == [] and row["equityUsd"] == 10_000
    row = account({"BTC": flat()}, START + 2 * DAY + STEP, spot={})
    assert row["open"] == row["closed"] == [] and len(row["days"]) == 2


def test_a_stopped_spot_market_closes_the_position_after_one_day() -> None:
    now = START + 6 * DAY + STEP
    _, spot = market({"BTC": flat()}, now)
    kept = [c for c in spot["BTC"] if c.time_ms < START + 2 * DAY]
    row = account({"BTC": flat()}, now, spot={"BTC": kept})
    assert row["open"] == [] and len(row["closed"]) == 1 and len(row["days"]) == 6
    # The spot leg is sold one percent below its last price.
    assert row["closed"][0]["netPnlUsd"] < -0.004 * 1_000


def test_the_league_counts_it_and_the_other_accounts_do_not_change() -> None:
    coins = {coin: walk(seed, 90) for seed, coin in enumerate(CONFIG["coins"][:24])}
    series, spot = market(coins, START + 5 * DAY + STEP)
    later = {coin: replace(item, funding=tuple(p for p in item.funding if p.time_ms >= START))
             for coin, item in series.items()}

    def simulate(analysts, data):
        return league.simulate(analysts, data, config=CONFIG, start_ms=START,
                               end_ms=utc_ms(CONFIG["end_utc"]), spot=spot,
                               risk=risk_from_config(runner.load("config/strategy_v0_1.json")))

    analysts = runner.load_analysts(CONFIG)
    *rows, control = simulate(analysts, series)
    assert rows[-1]["id"] == ANALYST.analyst_id and rows[-1]["open"]
    assert control["equityUsd"] == pytest.approx(
        sum(row["equityUsd"] for row in rows) / len(analysts), abs=0.001)
    # Funding from the week before the start is read for this analyst only.
    assert rows[:-1] == simulate(analysts[:-1], later)[:-1]


class Client:
    def __init__(self, candles: tuple[Candle, ...], now: int):
        self.candles, self.now, self.spot_works, self.calls = candles, now, True, []

    def get_klines(self, symbol, interval, *, limit, end_time_ms=None):
        self.calls.append((symbol, interval))
        if interval == "4H" and not self.spot_works:
            raise PionexAPIError("unavailable")
        rows = [c for c in self.candles if c.time_ms <= min(self.now, end_time_ms or self.now)]
        return (hedge._four_hours(rows) if interval == "4H" else rows)[-limit:]

    def get_funding_rates(self, symbol, *, limit, end_time_ms=None):
        return []


def test_spot_candles_are_kept_apart_and_a_failed_read_waits_one_day(tmp_path: Path) -> None:
    config = {**CONFIG, "coins": ["BTC", "HYPE"], "analysts": [
        {**row, "coins": ["BTC"]} for row in CONFIG["analysts"] if row["kind"] == "HEDGED"]}
    now = START + 5 * HOUR
    client = Client(flat(), now)
    series, spot, failed = runner.refresh(client, tmp_path, config, now)
    assert failed == [] and set(series) == {"BTC", "HYPE"} and set(spot) == {"BTC"}
    assert {call for call in client.calls if call[1] == "4H"} == {("BTC_USDT", "4H")}
    stored = json.loads((tmp_path / "spot/BTC.json").read_text(encoding="utf-8"))
    # The candle that started at 04:00 still runs. It is used, but it is not stored.
    assert spot["BTC"][-1].time_ms == START + BAR and stored[-1][0] == START
    assert len(aggregate(series["BTC"].candles, 16)) == len(stored)

    client.spot_works, client.now = False, now + 6 * HOUR
    again, spot, failed = runner.refresh(client, tmp_path, config, client.now)
    assert failed == ["BTC"] and again["BTC"].end_ms == series["BTC"].end_ms
    assert again["HYPE"].end_ms > series["HYPE"].end_ms and spot["BTC"][-1].time_ms == START
    client.now = now + DAY
    again, spot, failed = runner.refresh(client, tmp_path, config, client.now)
    assert failed == [] and again["BTC"].end_ms > series["BTC"].end_ms


def test_the_running_bar_uses_the_candles_known_so_far() -> None:
    rows = walk(3, 1)[:18]
    whole, running = hedge._four_hours(rows)
    assert whole == aggregate(rows, 16)[0] and running.time_ms == FIRST + BAR
    assert running.open == rows[16].open and running.close == rows[17].close
    assert [c.time_ms for c in aggregate(rows, 16)] == [FIRST]
