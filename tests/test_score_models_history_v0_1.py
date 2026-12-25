from __future__ import annotations

import itertools
import json
import math
import random
import sys
from array import array
from datetime import UTC, datetime
from pathlib import Path

import pytest

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import pionex_all_coin_sources_v0_1 as sources
from crypto_autopilot.research import score_models_history_v0_1 as history
from crypto_autopilot.research import score_models_v0_1 as contest
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_trend_family_evaluation_v0_1 as script  # noqa: E402

NAME = "score-models-history-v0-1"
PATH = script.PLANS[NAME][0]
PLAN = script.load_plan(PATH)
POLICY = json.loads((ROOT / PLAN["decision"]["edge_policy"]).read_text(encoding="utf-8"))
START = shared.utc_ms("2020-01-01T00:00:00Z")
HOUR, DAY, QUARTER = history.HOUR_MS, history.DAY_MS, sources.QUARTER_MS
FREE = {"fee": 0.0, "slippage": 0.0}
SYMBOLS = ("BTCUSDT", "ETHUSDT", "ADAUSDT", "XRPUSDT", "LTCUSDT", "TRXUSDT", "BNBUSDT",
           "ETCUSDT", "EOSUSDT", "XLMUSDT", "LINKUSDT", "ATOMUSDT")


def _iso(day: int) -> str:
    return datetime.fromtimestamp((START + day * DAY) / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _quarters(symbol: str, days: int, seed: int) -> shared.SymbolSeries:
    rng, close, rows = random.Random(seed), 100.0, []
    trend = 0.0
    for i in range(days * 96):
        if i % 480 == 0:
            trend = rng.gauss(0, 4e-4)
        opened, close = close, close * math.exp(rng.gauss(trend, 0.003))
        rows.append(Candle(
            START + i * QUARTER, opened, max(opened, close) * (1 + abs(rng.gauss(0, 0.001))),
            min(opened, close) * (1 - abs(rng.gauss(0, 0.001))), close,
            1e6 * math.exp(rng.gauss(0, 0.5))))
    funding = tuple(FundingPoint(symbol, START + i * 8 * HOUR, rng.gauss(1e-4, 3e-4))
                    for i in range(days * 3))
    return shared.SymbolSeries(symbol, tuple(rows), funding)


def _merged(item: shared.SymbolSeries) -> shared.SymbolSeries:
    return shared.SymbolSeries(
        item.symbol, tuple(sources.with_hours(item.candles)), item.funding, 4 * HOUR)


def _hourly(symbol: str, days: int, seed: int, trend: float) -> shared.SymbolSeries:
    """Hours whose direction holds for five days. Without a trend nothing can be learned."""
    rng, close, rows, push = random.Random(seed), 100.0, [], 0.0
    for i in range(days * 6):
        if i % 30 == 0:
            push = rng.choice((-1, 1)) * trend
        hours = []
        for _ in range(4):
            opened, close = close, close * math.exp(rng.gauss(push, 0.006))
            hours += [opened, max(opened, close) * 1.001, min(opened, close) * 0.999, close,
                      1e6 * math.exp(rng.gauss(0, 0.5))]
        rows.append(sources.HourCandle(
            START + i * 4 * HOUR, hours[0], max(hours[1::5]), min(hours[2::5]), close,
            sum(hours[4::5]), array("d", hours)))
    funding = tuple(FundingPoint(symbol, START + i * 8 * HOUR, 0.0) for i in range(days * 3))
    return shared.SymbolSeries(symbol, tuple(rows), funding, 4 * HOUR)


def _small_plan(**changes) -> dict:
    marks = [_iso(day) for day in (120, 220, 320, 420, 520, 620)]
    return {
        **PLAN, "weight_sets": {k: PLAN["weight_sets"][k] for k in ("trend", "breakout")},
        "periods": {"4H": PLAN["periods"]["4H"]},
        "random_twins": {**PLAN["random_twins"], "coin_offset": 5},
        "partitions": {"year_boundaries_utc": marks, "new_years_start_utc": marks[3]},
        "strategy": {**PLAN["strategy"], "settings": 8},
        "limits": {**PLAN["limits"], "minimum_trades_per_year": 10,
                   "minimum_held_coins_in_total": 5},
        "gates": {**PLAN["gates"], "best_coins_removed": 1}, **changes}


def _evaluate(trend: float, plan: dict, seed: int = 0) -> dict:
    series = [_hourly(symbol, 620, 100 * seed + i, trend) for i, symbol in enumerate(SYMBOLS)]
    return history.evaluate(series=series, proposal=plan, registry_config={}, edge_policy=POLICY,
                            strategy_config={})


def test_hours_are_kept_in_whole_four_hour_candles() -> None:
    rows = [Candle(START + i * QUARTER, 100 + i, 103 + i, 99 + i, 101 + i, 1.0)
            for i in range(40)]
    first, second = sources.with_hours(rows)
    assert (first.time_ms, second.time_ms) == (START, START + 4 * HOUR)
    assert list(first.hours[:10]) == [100, 106, 99, 104, 4, 104, 110, 103, 108, 4]
    assert (first.open, first.high, first.low, first.close, first.volume) == (
        100, 118, 99, 116, 16)
    del rows[20]
    assert [c.time_ms for c in sources.with_hours(rows)] == [START]


def test_the_scores_and_wishes_are_those_of_the_contest() -> None:
    raw = [_quarters(symbol, 130, seed) for seed, symbol in enumerate(SYMBOLS[:3])]
    config = {**PLAN, "rules": {**PLAN["rules"], "coins_per_month": 3}}
    market = history.Market([_merged(item) for item in raw], config)
    names = [item.symbol.removesuffix("USDT") for item in raw]
    paper = contest.ScoreMarket(dict(zip(names, raw, strict=True)), config)
    first = min(market.months)
    count = 0
    for model in contest.models(config):
        size = 1 if model.period == "1H" else 4
        expected = sorted(
            (START // HOUR + (s.bar + 1) * size, s.coin, s.side, round(s.score, 6))
            for s in paper.signals(model) if START + s.bar * size * HOUR >= first)
        found = sorted((w.entry, w.lane, w.side, round(w.score, 6)) for w in market.of(model))
        assert found == expected, model.model_id
        count += len(found)
    assert count > 200


def test_a_later_price_changes_no_earlier_wish() -> None:
    whole = [_hourly(symbol, 200, i, 0.002) for i, symbol in enumerate(SYMBOLS[:4])]
    cut = [shared.SymbolSeries(s.symbol, s.candles[: 170 * 6],
                               tuple(p for p in s.funding if p.time_ms < START + 170 * DAY),
                               4 * HOUR) for s in whole]
    end = START // HOUR + 170 * 24
    long, short = (history.Market(rows, PLAN) for rows in (whole, cut))
    for model in long.models:
        assert [w for w in long.of(model) if w.entry <= end] == [
            w for w in short.of(model) if w.entry <= end]


def _lane_market(prices: list[tuple[float, float, float, float]]) -> history.Market:
    """One coin whose bar before the entry closed at 100 with an ATR of 2."""
    market = object.__new__(history.Market)
    columns = [array("d", column) for column in zip((100, 100, 100, 100), *prices)]
    lane = history.Lane("AUSDT", 1000, *columns, [1001 * HOUR, 1003 * HOUR], [0, 0.01, 0.03], {})
    lane.atr["1H"] = array("d", [2.0] * len(columns[0]))
    market.proposal, market.lanes, market._exits = PLAN, [lane], {}
    return market


@pytest.mark.parametrize(("side", "prices", "last", "sold"), [
    (1, [(100, 101, 99, 100), (100, 111, 99, 110)], 1002, 110),
    (1, [(100, 101, 99, 100), (100, 111, 94, 110)], 1002, 95),  # The stop counts first.
    (1, [(100, 101, 99, 100), (93, 94, 92, 93)], 1002, 93),  # A gap is filled at the open.
    (-1, [(100, 101, 99, 100), (100, 101, 89, 90)], 1002, 90),
    (-1, [(100, 101, 99, 100), (100, 106, 99, 100)], 1002, 105),
    (1, [(100, 101, 99, 100)] * 60, 1049, 100),  # The longest holding time of 48 hours.
    (1, [(100, 101, 99, 100)] * 5, 1005, 100),  # The coin stops trading.
])
def test_exits_follow_the_contest(side, prices, last, sold) -> None:
    trade = _lane_market(prices).trade(history.Wish(1001, 80.0, 0, side), "1H", 9999)
    assert (trade.entry, trade.last, trade.bought, trade.sold) == (1001, last, 100, sold)


def test_an_account_pays_costs_and_funding() -> None:
    market = _lane_market([(100, 101, 99, 100), (100, 101, 99, 100), (100, 111, 99, 110)])
    trade = market.trade(history.Wish(1001, 80.0, 0, 1), "1H", 9999)
    market.lanes[0].start = 24 * 50
    moved = history.Trade(0, 1, 24 * 50 + 1, 24 * 50 + 3, trade.bought, trade.sold)
    market.lanes[0].paid_at = [(24 * 50 + 1) * HOUR, (24 * 50 + 3) * HOUR]
    account = market.account([moved], 24 * 50, 24 * 52, {"fee": 5.0, "slippage": 0.0})
    # The rate at the moment of the purchase belongs to the holder before it.
    assert account.daily[0] == pytest.approx(0.2 * (0.10 - 0.0005 * 2.1 - 0.02))
    assert account.daily[1] == 0
    assert sum(account.parts.values()) == pytest.approx(account.daily[0])
    assert (account.parts["price"], account.parts["funding"]) == pytest.approx((0.02, -0.004))
    short = history.Trade(0, -1, moved.entry, moved.last, 100, 90)
    account = market.account([short], 24 * 50, 24 * 52, FREE)
    assert account.daily[0] == pytest.approx(0.2 * (0.10 + 0.02))


def test_the_selection_needs_every_year_the_neighbour_and_more_than_luck() -> None:
    def row(minimum: int, total: float, sharpe: float, **changes) -> dict:
        return {"model": f"m{minimum}", "weight_set": "a", "minimum": minimum, "period": "1H",
                "sides": "LONG", "year_return_pct": [1.0, 2.0], "year_trades": [40, 40],
                "total_return_pct": total, "annualized_sharpe": sharpe, "twin_return_pct": 5.0,
                **changes}

    limits = PLAN["limits"]
    good = [row(70, 9.0, 1.0), row(80, 8.0, 2.0)]
    assert history.select(good, limits) == "m80"
    assert history.select([good[0], row(80, 4.0, 2.0)], limits) == "m70"
    assert history.select([good[0], row(80, -1.0, 2.0)], limits) is None
    assert history.select([row(70, 9.0, 1.0, twin_return_pct=9.5), good[1]], limits) is None
    for bad in ({"year_return_pct": [-1.0, 9.0]}, {"year_trades": [29, 90]}):
        assert history.select([row(70, 9.0, 1.0, **bad), row(80, 8.0, 2.0, **bad)], limits) is None


def test_lasting_moves_pass_and_noise_stays_closed() -> None:
    plan = _small_plan()
    good = _evaluate(0.004, plan)
    assert good["later_years_opened"] and good["outcome"] == "PIONEX_CLOSED_YEAR_TEST", good["result"]
    assert good["selected_model"] in {row["model"] for row in good["learning_years"]["models"]}
    assert good["result"]["alpha_used"] == pytest.approx(0.05 / 7)
    assert not any(good["authority"].values()) and good["relabeled_as_pionex"] is False
    noise = _evaluate(0.0, plan)
    assert noise["outcome"] == "REJECT"
    assert noise["later_years_opened"] is (noise["selected_model"] is not None)


def test_the_learning_years_do_not_read_the_later_ones(monkeypatch) -> None:
    plan = _small_plan()
    series = [_hourly(symbol, 620, i, 0.003) for i, symbol in enumerate(SYMBOLS)]
    split = 420 * 6
    broken = [shared.SymbolSeries(
        s.symbol, (*s.candles[:split], *(sources.HourCandle(
            c.time_ms, c.open, c.high, c.low, c.close, c.volume, array("d", [
                v * f for v, f in zip(c.hours, itertools.cycle((1, 1.4, 0.7, 1.1, 3)))]))
            for c in s.candles[split:])), s.funding, 4 * HOUR) for s in series]
    monkeypatch.setattr(history, "_later_years", lambda *_: {"outcome": "REJECT"})
    one, two = (history.evaluate(series=rows, proposal=plan, registry_config={},
                                 edge_policy=POLICY, strategy_config={})["learning_years"]
                for rows in (series, broken))
    assert one == two


def test_unknown_coins_and_later_prices_are_refused() -> None:
    plan = _small_plan()
    late = _hourly("BTCUSDT", 621, 0, 0.0)
    other = _hourly("NOPEUSDT", 620, 0, 0.0)
    for series in ([late], [other]):
        with pytest.raises(history.ScoreHistoryError):
            history.evaluate(series=series, proposal=plan, registry_config={}, edge_policy=POLICY,
                             strategy_config={})


def test_the_plan_grants_one_run_and_takes_the_models_of_the_contest() -> None:
    receipt = json.loads((ROOT / PLAN["authority_receipt"]).read_text(encoding="utf-8"))
    assert (receipt["plan"], receipt["maximum_results"]) == (PATH, 1)
    assert f"- {NAME}\n" in (ROOT / receipt["workflow"]).read_text(encoding="utf-8")
    assert {name for name, value in PLAN["authority"].items() if value} == {
        "execution_authorized", "provider_access_authorized", "workflow_created"}
    paper = json.loads((ROOT / "config/score_models_v0_1.json").read_text(encoding="utf-8"))
    assert contest.models(PLAN) == contest.models(paper)
    assert len(contest.models(PLAN)) == PLAN["strategy"]["settings"] == 48
    assert PLAN["exits"] == paper["exits"]
    before = json.loads(
        (ROOT / "config/dynamic_grid_plan_v0_1.json").read_text(encoding="utf-8"))["trial_budget"]
    used = before["used_before"] + before["used_by_this_plan"]
    assert (PLAN["trial_budget"]["used_before"], PLAN["strategy"]["versions_on_these_years"]) == (
        used, used + 1)
    assert "counts six" in before["later_tests_on_these_years"].replace("2025-07 ", "")
    assert PLAN["strategy"]["versions_on_later_years"] == 7
    assert PLAN["data"]["source_interval"] == "15m" and PLAN["data"]["hours"] is True
    assert len(PLAN["data"]["coins"]) == 463 and PLAN["monthly_budget_usd"] == 0
