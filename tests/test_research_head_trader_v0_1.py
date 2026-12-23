from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from crypto_autopilot.models import Candle
from crypto_autopilot.research import research_head_trader_v0_1 as head
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research import strategy_fit_v0_1 as fit
from crypto_autopilot.research.trend_family_evaluation_v0_1 import risk_from_config, utc_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import run_research_traders_v0_1 as runner  # noqa: E402
import run_strategy_fit_v0_1 as fit_script  # noqa: E402
from test_research_traders_v0_1 import FakeClient, walk  # noqa: E402

LEAGUE, HEADS = runner.load(runner.LEAGUE), runner.load(runner.HEADS)
STEP, DAY = head.STEP_MS, traders.DAY_MS
FIRST, START = utc_ms(LEAGUE["candles_from_utc"]), utc_ms(LEAGUE["start_utc"])
RISK = risk_from_config(runner.load("config/strategy_v0_1.json"))
COINS = LEAGUE["coins"][:12]
CANDLES = {coin: walk(seed, 90) for seed, coin in enumerate(COINS)}


def made_table() -> dict:
    """Two real strategies per time frame. The past results are invented."""
    plan = runner.load("config/strategy_fit_plan_v0_1.json")
    registry = runner.load("config/strategy_research_loop_v0_1.json")
    periods = {}
    for period, settings in plan["periods"].items():
        source = "BINANCE_BTC_ETH_SOL" if period == "1H" else "PIONEX_ALL_COINS"
        proposal = fit_script.source_plan(plan["sources"][source])
        load = fit_script.binance_strategies if period == "1H" else fit_script.pionex_strategies
        trials = {c.candidate_id: c for c in load(proposal, registry).trials}
        strategies = {}
        for key in ("breakout", "mean-reversion"):
            row = settings["strategies"][key]
            candidate = trials[row["candidate_id"]]
            strategies[key] = {**row, "candidate": {
                "candidate_id": candidate.candidate_id, "family": candidate.family,
                "horizon": candidate.horizon, "parameters": dict(candidate.parameters),
                "hypothesis_sha256": candidate.hypothesis_sha256}}
        results = {
            "breakout": {"status": "UNCERTAIN", "trades": 80, "mean_r": 0.05},
            "mean-reversion": {"status": "UNCERTAIN", "trades": 90, "mean_r": -0.1}}
        periods[period] = {
            "rules": proposal["rules"], "strategies": strategies,
            "situations": {name: {
                "choice": None, "closest": "mean-reversion" if name == "UP_QUIET" else "breakout",
                "results": json.loads(json.dumps(results))} for name in fit.SITUATIONS}}
    return json.loads(json.dumps({"version": "test", "periods": periods}))


TABLE = made_table()


def series(end_ms: int) -> dict[str, traders.RunningSeries]:
    return {coin: traders.RunningSeries(
        coin + "_USDT_PERP", tuple(c for c in rows if c.time_ms < end_ms), ())
        for coin, rows in CANDLES.items()}


def simulate(end_ms: int, table: dict = TABLE) -> list[dict]:
    return head.simulate(HEADS, table, series(end_ms), {}, league_config=LEAGUE,
                         start_ms=START, end_ms=utc_ms(LEAGUE["end_utc"]), risk=RISK)


def test_scope_and_the_frozen_week() -> None:
    receipt = json.loads((ROOT / HEADS["authority_receipt"]).read_text(encoding="utf-8"))
    assert receipt["config"] == runner.HEADS and not any(HEADS["authority"].values())
    assert HEADS["account_rules"] == {
        **LEAGUE["account_rules"]["signals"], "one_position_per_coin": True}
    # Only daily bars may come from the frozen week. The four-hour request stops after it.
    rule = HEADS["older_bars"]["4H"]
    assert utc_ms(rule["from_utc"]) >= utc_ms("2026-09-04T00:00:00Z")
    assert rule["bars"] * 4 * 3_600_000 == FIRST - utc_ms(rule["from_utc"])


def test_the_real_table_gives_the_choices_of_the_plans_page() -> None:
    table = runner.load(HEADS["table"])
    assert table["valid_from_utc"] == LEAGUE["start_utc"] and table["validated"] is False
    for period in HEADS["time_frames"]:
        assert set(fit.load_strategies(table, period)) == set(table["periods"][period]["strategies"])
        rows = table["periods"][period]["situations"]
        assert head.picks(table, period, False) == {}
        assert head.picks(table, period, True) == {
            name: row["closest"] for name, row in rows.items() if row["closest"]}


def test_the_strict_one_waits_and_the_bold_one_trades_only_its_choice() -> None:
    strict, bold = simulate(START + 9 * DAY + 5 * STEP)
    assert strict["closedCount"] == 0 and strict["open"] == [] and strict["equityUsd"] == 10_000
    trades = [*bold["closed"], *bold["open"]]
    assert bold["closedCount"] > 5
    assert {trade["timeFrame"] for trade in trades} >= {"1H", "4H"}
    for trade in trades:
        # The closest strategy after UP_QUIET lost money in the past, so nothing is traded.
        assert trade["situation"] != "UP_QUIET" and trade["strategy"] == "breakout"
        assert trade["fits"] is False and trade["pastTrades"] == 80
        bars = head.period_bars(CANDLES[trade["coin"]], (), trade["timeFrame"])
        closed = [bar for bar in bars if bar.time_ms < trade["enteredAtMs"]]
        step = bars[1].time_ms - bars[0].time_ms
        assert closed[-1].time_ms + step == trade["enteredAtMs"]
        assert fit.situations(closed)[-1] == trade["situation"]
    assert bold["equityUsd"] - 10_000 == pytest.approx(
        sum(trade["netPnlUsd"] for trade in trades), abs=0.05)


def test_one_position_per_coin() -> None:
    _, bold = simulate(START + 9 * DAY + 5 * STEP)
    trades = [*bold["closed"], *bold["open"]]
    for trade in trades:
        assert sum(other["coin"] == trade["coin"] and other["enteredAtMs"] <= trade["enteredAtMs"]
                   < other.get("exitedAtMs", 10**15) for other in trades) == 1


def test_a_fitting_strategy_is_traded_by_both() -> None:
    table = json.loads(json.dumps(TABLE))
    for row in table["periods"]["1H"]["situations"].values():
        row["choice"] = "breakout"
        row["results"]["breakout"]["status"] = "FIT"
    strict, bold = simulate(START + 5 * DAY + STEP, table)
    assert strict["closedCount"] > 0
    assert {trade["timeFrame"] for trade in strict["closed"]} == {"1H"}
    assert all(trade["fits"] for trade in strict["closed"])
    assert strict["coinsNow"]["4H"] == {"NONE": 12} and strict["coinsNow"]["1H"] == {"STRATEGY": 12}


def test_a_later_run_does_not_change_what_already_happened() -> None:
    early, late = simulate(START + 4 * DAY + STEP)[1], simulate(START + 9 * DAY + 5 * STEP)[1]
    assert early["closed"] and late["days"][:4] == early["days"]
    assert late["closed"][:early["closedCount"]] == early["closed"]


def test_older_bars_count_only_up_to_a_gap() -> None:
    candles = CANDLES[COINS[0]][:96]
    older = [Candle(FIRST - i * DAY, 1, 1, 1, 1, 1) for i in (1, 2, 3, 5)]
    bars = head.period_bars(candles, [*older, Candle(FIRST, 9, 9, 9, 9, 9)], "1D")
    assert [bar.time_ms for bar in bars] == [FIRST - 3 * DAY, FIRST - 2 * DAY, FIRST - DAY, FIRST]
    assert bars[-1].open == candles[0].open


def test_run_reads_older_bars_once_and_shows_both_beside_the_analysts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    load = runner.load
    monkeypatch.setattr(runner, "load", lambda path: TABLE if path == HEADS["table"] else load(path))
    config = {**LEAGUE, "coins": COINS, "analysts": [
        row for row in LEAGUE["analysts"] if row["id"] == "breakout-1h"]}
    now = START + 2 * DAY + 2 * STEP
    client = FakeClient({coin: [c for c in rows if c.time_ms <= now]
                         for coin, rows in CANDLES.items()})
    view = runner.run(config, client=client, state=tmp_path, now_ms=now, remote=None,
                      provenance={}, heads=HEADS)
    first = client.calls
    assert [row["id"] for row in view["headTraders"]] == ["head-strict", "head-bold"]
    assert [row["id"] for row in view["traders"]] == ["breakout-1h"]
    assert view["control"]["equityUsd"] == view["traders"][0]["equityUsd"]
    assert len(list((tmp_path / "market/older").glob("*.json"))) == len(COINS)
    again = runner.run(config, client=client, state=tmp_path, now_ms=now, remote=None,
                       provenance={}, heads=HEADS)
    assert again["headTraders"] == view["headTraders"]
    assert client.calls - first <= 2 * len(COINS) < first
