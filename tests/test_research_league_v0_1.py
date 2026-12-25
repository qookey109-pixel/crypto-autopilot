from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from crypto_autopilot.backtest import BacktestTrade, FundingPoint
from crypto_autopilot.research import coin_rotation_v0_1 as rotation
from crypto_autopilot.research import research_league_v0_1 as league
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research.trend_family_evaluation_v0_1 import risk_from_config, utc_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import run_research_traders_v0_1 as runner  # noqa: E402
from test_research_traders_v0_1 import FakeClient, walk  # noqa: E402

CONFIG = runner.load(runner.LEAGUE)
ANALYSTS = {getattr(a, "trader_id", None) or a.analyst_id: a for a in runner.load_analysts(CONFIG)}
STEP, DAY = league.STEP_MS, league.DAY_MS
START = utc_ms(CONFIG["start_utc"])
RISK = risk_from_config(runner.load("config/strategy_v0_1.json"))
COINS = CONFIG["coins"][:24]
CANDLES = {coin: walk(seed, 90) for seed, coin in enumerate(COINS)}


def series(end_ms: int) -> dict[str, traders.RunningSeries]:
    return {coin: traders.RunningSeries(
        coin + "_USDT_PERP", tuple(c for c in rows if c.time_ms < end_ms),
        tuple(FundingPoint(coin + "_USDT_PERP", at, 0.0001)
              for at in range(START, end_ms, 8 * 3_600_000)))
        for coin, rows in CANDLES.items()}


def simulate(end_ms: int, names=tuple(ANALYSTS)) -> list[dict]:
    return league.simulate([ANALYSTS[name] for name in names], series(end_ms), config=CONFIG,
                           start_ms=START, end_ms=utc_ms(CONFIG["end_utc"]), risk=RISK)


def test_config_is_separate_from_the_running_traders_and_the_paper_account() -> None:
    first = runner.load(runner.CONFIG)
    assert CONFIG["branch"] != first["branch"] and START > utc_ms(first["start_utc"])
    assert len(ANALYSTS) == 13 and len(set(CONFIG["coins"])) == 100
    assert set(CONFIG["order_rules"]["coins"]) == set(CONFIG["coins"])
    assert not any(CONFIG["authority"].values()) and CONFIG["monthly_budget_usd"] == 0
    assert utc_ms(CONFIG["candles_from_utc"]) > utc_ms("2026-09-04T00:00:00Z")
    receipt = json.loads((ROOT / CONFIG["authority_receipt"]).read_text(encoding="utf-8"))
    assert receipt["config"] == runner.LEAGUE
    paper = [*(ROOT / "src/crypto_autopilot/paper").glob("*.py"),
             *(ROOT / "scripts").glob("*github_paper*.py")]
    assert not any("research_league" in path.read_text(encoding="utf-8") for path in paper)


def test_a_later_run_does_not_change_what_already_happened() -> None:
    early, late = simulate(START + 4 * DAY + STEP), simulate(START + 9 * DAY + 5 * STEP)
    assert sum(row["closedCount"] for row in early) > 0
    for before, after in zip(early, late, strict=True):
        assert len(after["days"]) == 9
        assert after["days"][:4] == before["days"], before["id"]
        assert after["closed"][:before["closedCount"]] == before["closed"], before["id"]


def test_the_money_adds_up_and_the_limits_hold() -> None:
    rows = simulate(START + 9 * DAY + 5 * STEP)
    *analysts, control = rows
    rules = CONFIG["account_rules"]["signals"]
    for row in analysts:
        trades = [*row["closed"], *row["open"]]
        # The hedged analyst has no spot prices here. Its own test module covers it.
        # All coins pay the same funding here, so the ranking by funding stays in cash.
        assert trades or row["id"] in (
            "failed-breakout-short-4h", "hedged-funding", "funding-rank"), row["id"]
        assert row["equityUsd"] - 10_000 == pytest.approx(
            sum(trade["netPnlUsd"] for trade in trades), abs=0.05), row["id"]
        if isinstance(ANALYSTS[row["id"]], league.Ranking | league.FundingRanking):
            continue
        days = [trade["enteredAtMs"] // DAY for trade in trades]
        assert all(days.count(day) <= rules["maximum_new_positions_per_day"] for day in days)
        for trade in trades:
            others = [t for t in trades if t["enteredAtMs"] <= trade["enteredAtMs"]
                      < t.get("exitedAtMs", 10**15)]
            assert len(others) <= rules["maximum_open_positions"]
    assert control["equityUsd"] == pytest.approx(
        sum(row["equityUsd"] for row in analysts) / len(analysts), abs=0.01)


def trade(entered: int, exited: int, pnl: float, *, quantity=10.0, coin="BTC") -> BacktestTrade:
    return BacktestTrade(
        plan_id="p", symbol=coin + "_USDT_PERP", signal_time_ms=entered - STEP,
        entry_time_ms=entered, exit_time_ms=exited, raw_entry_price=100, entry_price=100,
        raw_exit_price=100, exit_price=100, quantity=quantity, risk_usd=10, notional_usd=1000,
        gross_pnl_usd=pnl, fees_usd=0, funding_usd=0, slippage_cost_usd=0, net_pnl_usd=pnl,
        r_multiple=1, exit_reason="target")


def test_places_go_to_the_earlier_entry_and_then_to_the_earlier_coin() -> None:
    rules = {"maximum_open_positions": 1, "maximum_new_positions_per_day": 2,
             "position_share_of_equity": 0.2}
    first, same_time = trade(0, 5 * STEP, 100), trade(0, STEP, 1, coin="ETH")
    blocked, after = trade(5 * STEP, 7 * STEP, 1), trade(6 * STEP, 7 * STEP, 1, coin="ETH")
    too_many = trade(9 * STEP, 9 * STEP, 1)
    taken = league.choose_trades(
        [[first, blocked, too_many], [same_time, after]], capital=10_000, rules=rules,
        order_rules={"BTC": [1, 1, 1000, 1], "ETH": [1, 1, 1000, 1]})
    # 20 percent of 10,000 is 20 pieces. The profit of 200 then makes 20.4, rounded to 20.
    assert taken == [(first, 2.0), (after, 2.0)]


def test_order_sizes_follow_the_exchange() -> None:
    assert league.order_quantity(100, 30, [0.5, 0.5, 10, 1]) == 3.0
    assert league.order_quantity(1000, 30, [0.5, 0.5, 10, 1]) == 10
    assert league.order_quantity(10, 30, [0.5, 0.5, 10, 1]) == 0
    assert league.order_quantity(0.9, 0.1, [1, 1, 10**9, 1]) == 0


def test_a_ranking_account_agrees_with_the_rotation_study() -> None:
    items = series(START + 6 * DAY)
    rules = {**CONFIG["account_rules"]["ranking"], "minimum_change_usd": 0}
    market = league.RankingMarket(items, rules=rules, start_ms=START, end_ms=START + 6 * DAY)
    analyst = replace(ANALYSTS["strongest-10"], market_average_days=None)
    cost = CONFIG["costs_bps_per_side"]
    row = league.ranking_account(
        analyst, market, capital=10_000, start_ms=START, cost=cost, minimum_change_usd=0,
        order_rules={coin: [1e-9, 1e-9, 1e12, 0] for coin in items})
    equity = 10_000.0
    for value in rotation.run_account(market.market, market.targets(analyst), cost).daily:
        equity *= 1 + value
    # The study subtracts the entry cost before it sizes the position. The account does so after.
    assert row["equityUsd"] == pytest.approx(equity, rel=2e-4)
    assert row["fundingUsd"] > 0  # A long position pays a positive rate.


def test_a_ranking_account_uses_the_real_price_and_the_real_days() -> None:
    # Two days and two candles, checked against the candles alone.
    end = START + 2 * DAY + 2 * STEP
    items = series(end)
    market = league.RankingMarket(items, rules=CONFIG["account_rules"]["ranking"],
                                  start_ms=START, end_ms=end)
    analyst = replace(ANALYSTS["strongest-10"], market_average_days=None)
    row = league.ranking_account(
        analyst, market, capital=10_000, start_ms=START, cost=CONFIG["costs_bps_per_side"],
        minimum_change_usd=0, order_rules={coin: [1e-9, 1e-9, 1e12, 0] for coin in items})

    def candle(coin: str, at: int):
        found = items[coin].candles[(at - items[coin].candles[0].time_ms) // STEP]
        assert found.time_ms == at
        return found

    trades = [*row["open"], *row["closed"]]
    assert trades and len(row["days"]) == 2
    for trade in trades:
        assert trade["entryPrice"] == candle(trade["coin"], trade["enteredAtMs"]).open
        if "markPrice" in trade:
            assert trade["markPrice"] == items[trade["coin"]].candles[-1].close
    rise = {coin: candle(coin, START - STEP).close / candle(coin, START - 28 * DAY - STEP).close
            for coin in items}
    strongest = tuple(sorted(rise, key=rise.get, reverse=True)[:10])
    first = START // DAY
    assert {market.market.lanes[i].symbol.split("_")[0]
            for i in market.picks(first, analyst, strongest=True)} == set(strongest)


def test_shorts_and_leverage_have_the_planned_size() -> None:
    market = league.RankingMarket(
        series(START + 3 * DAY), rules=CONFIG["account_rules"]["ranking"], start_ms=START,
        end_ms=START + 3 * DAY)
    both = market.targets(ANALYSTS["long-short-10"])[-1]
    assert sum(both.values()) == pytest.approx(0, abs=1e-9) and min(both.values()) < 0
    double = replace(ANALYSTS["strongest-5-double"], market_average_days=None)
    assert sum(market.targets(double)[-1].values()) == pytest.approx(2)


def paying(end_ms: int, *, since: int = 7) -> dict[str, traders.RunningSeries]:
    """The first coins pay the least. Payments are known from `since` days before the start."""
    return {coin: replace(item, funding=tuple(
        FundingPoint(item.symbol, at, (place - 12) * 1e-5)
        for at in range(START - since * DAY, end_ms, 8 * 3_600_000)))
        for place, (coin, item) in enumerate(series(end_ms).items())}


def funding_rank_account(items: dict, end_ms: int) -> dict:
    return league.simulate([ANALYSTS["funding-rank"]], items, config=CONFIG, start_ms=START,
                           end_ms=end_ms, risk=RISK)[0]


def test_low_funding_is_bought_and_high_funding_is_sold_short() -> None:
    end = START + 9 * DAY + 5 * STEP
    row = funding_rank_account(paying(end), end)
    assert row["candidateId"] == "fr-d78274c056ec" and row["style"] == "FUNDING_RANKING"
    sides = {trade["coin"]: trade["side"] for trade in row["open"]}
    assert sides == {**dict.fromkeys(COINS[:8], "LONG"), **dict.fromkeys(COINS[16:], "SHORT")}
    assert row["fundingUsd"] < 0  # Both sides receive it.
    assert row["equityUsd"] - 10_000 == pytest.approx(
        sum(trade["netPnlUsd"] for trade in [*row["open"], *row["closed"]]), abs=0.05)
    # The account grows by one seventh a day and never borrows.
    market = league.RankingMarket(
        paying(end), rules=CONFIG["account_rules"]["ranking"], start_ms=START, end_ms=end)
    sizes = [sum(map(abs, target.values())) for target in market.targets(ANALYSTS["funding-rank"])]
    assert sizes == pytest.approx([min(day, 7) / 7 for day in range(1, 11)])


def test_the_funding_ranking_waits_for_a_whole_week_of_payments() -> None:
    end = START + 3 * DAY + STEP
    late = funding_rank_account(paying(end, since=5), end)
    assert min(trade["enteredAtMs"] for trade in late["open"]) == START + 2 * DAY
    early = funding_rank_account(paying(end), end)
    assert min(trade["enteredAtMs"] for trade in early["open"]) == START
    later = funding_rank_account(paying(end + 4 * DAY), end + 4 * DAY)
    assert later["days"][:3] == early["days"]


def test_run_records_the_league_on_its_own_branch(tmp_path: Path) -> None:
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    config = {**CONFIG, "coins": COINS, "analysts": [
        row for row in CONFIG["analysts"] if row["id"] in ("breakout-1h", "long-short-10")]}
    now = START + DAY + 2 * STEP
    client = FakeClient({coin: [c for c in rows if c.time_ms <= now]
                         for coin, rows in CANDLES.items()})
    view = runner.run(config, client=client, state=tmp_path / "state", now_ms=now,
                      market=tmp_path / "market", remote=str(remote), provenance={})
    assert view["schema"] == "qookey-research-league-view-v0.1"
    assert view["record"]["branch"] == "research-league-v0-1"
    assert view["record"]["addedDays"] == ["days/2026-12-24.json"]
    assert len(view["traders"]) == 2 and view["control"]["id"] == "equal-split"
    assert not (tmp_path / "state" / "market").exists()
