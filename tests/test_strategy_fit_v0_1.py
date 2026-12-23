from __future__ import annotations

import copy
import hashlib
import json
import math
import random
import sys
from pathlib import Path

import pytest

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import strategy_fit_evaluation_v0_1 as evaluation
from crypto_autopilot.research import strategy_fit_v0_1 as fit
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.short_and_grid_windows_v0_1 import ShortTradePlan

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_strategy_fit_v0_1 as script  # noqa: E402

HOUR = 3_600_000


def load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


PLAN = load("config/strategy_fit_plan_v0_1.json")
RULES = PLAN["rule"]
REGISTRY = load("config/strategy_research_loop_v0_1.json")


def walk(seed: str, first_ms: int, step_ms: int, count: int) -> list[Candle]:
    rng, price, candles = random.Random(seed), 100.0, []
    for i in range(count):
        before = price
        price *= math.exp(0.004 * math.sin(i / 90) + rng.gauss(0, 0.014))
        high, low = max(before, price) * 1.004, min(before, price) * 0.996
        candles.append(Candle(
            first_ms + i * step_ms, before, high, low, price, 1e5 * rng.lognormvariate(0, 0.6)))
    return candles


def coin(symbol: str, start: str, days: int, step_ms: int = panel.STEP_MS) -> shared.SymbolSeries:
    first = shared.utc_ms(start)
    candles = walk(symbol, first, step_ms, days * shared.DAY_MS // step_ms)
    funding = tuple(FundingPoint(symbol, first + i * 8 * HOUR, 0.0001) for i in range(days * 3))
    return shared.SymbolSeries(symbol, tuple(candles), funding, step_ms)


def test_situations_use_only_closed_earlier_bars() -> None:
    candles = walk("causal", 0, HOUR, 420)
    names = fit.situations(candles)
    assert names[:199] == (None,) * 199
    assert set(names[199:]) <= set(fit.SITUATIONS)
    assert len(set(names[199:])) > 2
    for count in (200, 250, 333):
        assert fit.situations(candles[:count]) == names[:count]


def test_direction_and_movement_follow_the_written_rule() -> None:
    def bars(change: float, last_range: float) -> list[Candle]:
        price, output = 100.0, []
        for i in range(260):
            before, price = price, price * (1 + change)
            width = last_range if i >= 250 else 0.01
            output.append(Candle(i * HOUR, before, max(before, price) * (1 + width),
                                 min(before, price) * (1 - width), price, 1.0))
        return output

    assert fit.situations(bars(0.002, 0.05))[-1] == "UP_ACTIVE"
    assert fit.situations(bars(0.002, 0.001))[-1] == "UP_QUIET"
    assert fit.situations(bars(-0.002, 0.05))[-1] == "DOWN_ACTIVE"
    assert fit.situations(bars(0.0, 0.001))[-1] == "MIXED_QUIET"


def test_each_strategy_is_the_steadiest_setting_of_its_finished_evaluation() -> None:
    folder = "research/receipts/"
    pionex = load(f"{folder}2026-12-23-generated-pionex-batch-2-evaluation-v0-1-report.json")
    groups = [group["candidates"] for group in pionex["groups"].values()]
    trend = load(f"{folder}2026-12-22-trend-family-evaluation-v0-1-report.json")["candidates"]
    families = load(f"{folder}2026-12-22-price-family-evaluation-v0-2-report.json")["families"]
    ideas = load(f"{folder}2026-12-22-generated-batch-1-evaluation-v0-1-report.json")["ideas"]
    hourly = [trend, *(f["candidates"] for f in families.values()),
              *(i["candidates"] for i in ideas.values())]
    for group in hourly:
        groups.append({k: v for k, v in group.items() if v["horizon"] == "MULTIDAY"})
    leaders = {max(g, key=lambda k: (g[k]["worst_fold_return_pct"], k)) for g in groups if g}
    for period, settings in PLAN["periods"].items():
        ids = [row["candidate_id"] for row in settings["strategies"].values()]
        assert len(ids) == len(set(ids)) == {"1H": 6, "4H": 12, "1D": 12}[period]
        assert set(ids) <= leaders


def test_the_run_ends_with_the_learning_years_and_grants_nothing_else() -> None:
    receipt = load(PLAN["authority_receipt"])
    assert receipt["plan"] == script.PLAN and receipt["maximum_results"] == 1
    assert {name for name, value in PLAN["authority"].items() if value} == {
        "execution_authorized", "provider_access_authorized", "workflow_created"}
    for settings in PLAN["sources"].values():
        plan = script.source_plan(settings)
        assert plan["data"]["end_exclusive_utc"] == plan["partitions"]["validation_start_utc"]
        with pytest.raises(ValueError, match="learning years"):
            script.source_plan({**settings, "end_exclusive_utc": "2026-08-01T00:00:00Z"})
    with pytest.raises(script.evaluation.NotAuthorizedError):
        script.evaluation.require_authority(PLAN, {})
    workflow = (ROOT / receipt["workflow"]).read_text(encoding="utf-8")
    assert "schedule:" not in workflow and "secrets." not in workflow
    assert 'test "$prior" = "0"' in workflow


@pytest.fixture(scope="module")
def report() -> dict:
    """Two time frames on made-up prices, with shorter label tests."""
    plan = copy.deepcopy(PLAN)
    plan["rule"]["label_shifts"] = 5
    plan["periods"] = {
        "1H": {**plan["periods"]["1H"], "strategies": {
            key: plan["periods"]["1H"]["strategies"][key] for key in ("trend-pullback", "volume-thrust-long-trend")}},
        "4H": {**plan["periods"]["4H"], "strategies": {
            key: plan["periods"]["4H"]["strategies"][key]
            for key in ("trend-following", "failed-breakout-short", "volume-thrust")}},
    }

    def source(name: str, coins, delisted, strategies) -> dict:
        proposal = script.source_plan(PLAN["sources"][name])
        return {"coins": coins, "delisted": delisted, "proposal": proposal,
                "strategies": strategies(proposal, REGISTRY),
                "risk": shared.risk_from_config(load(proposal["rules"]["risk_config"]))}

    def pionex() -> dict:
        rules = script.source_plan(PLAN["sources"]["PIONEX_ALL_COINS"])["eligibility"]
        listed = [coin(f"COIN{i}_USDT_PERP", "2023-01-01T00:00:00Z", 943) for i in range(4)]
        gone = [coin("GONEUSDT", "2023-02-01T00:00:00Z", 600)]
        return source("PIONEX_ALL_COINS", panel.eligible_coins(listed, rules),
                      panel.eligible_coins(gone, rules), script.pionex_strategies)

    def binance() -> dict:
        series = coin("BTCUSDT", "2022-08-01T00:00:00Z", 1096, shared.STEP_MS)
        return source("BINANCE_BTC_ETH_SOL", [evaluation.every_month(series)], None,
                      script.binance_strategies)

    result = evaluation.evaluate(
        plan=plan, sources={"PIONEX_ALL_COINS": pionex, "BINANCE_BTC_ETH_SOL": binance})
    return {"report": json.loads(json.dumps(result)), "plan": plan}


def test_situations_split_the_results_without_changing_them(report: dict) -> None:
    result = report["report"]
    assert result["outcome"] == "REFERENCE_ONLY"
    assert not any(result["authority"].values())
    for period, years in (("1H", 3), ("4H", 2)):
        row = result["periods"][period]
        assert row["provider"] == ("binance_usdm" if period == "1H" else "pionex_public_futures")
        assert sum(row["bars_share"].values()) == pytest.approx(1)
        for key, strategy in row["strategies"].items():
            cells = [row["situations"][name]["results"][key] for name in fit.SITUATIONS]
            split = sum(cell["trades"] for cell in cells)
            # Only trades from the first 200 bars have no situation.
            assert split <= strategy["trades"]
            assert split or key == "failed-breakout-short"
            assert split == sum(item[0] for coins in row["by_coin"].values()
                                for item in coins.get(key, {}).values())
            for cell in cells:
                assert len(cell["years"]) == years
                assert sum(count for count, _ in cell["years"]) == cell["trades"]
                assert (cell["delisted"] is None) == (period == "1H")
        for name in fit.SITUATIONS:
            found = row["situations"][name]
            fits = [k for k, cell in found["results"].items() if cell["status"] == "FIT"]
            assert (found["choice"] in fits) if fits else found["choice"] is None
        assert len(row["choice_check"]["steps"]) == years - 1


def test_the_table_answers_every_bar_and_rebuilds_the_tested_signals(report: dict) -> None:
    made = copy.deepcopy(report["report"])
    made["periods"]["4H"]["situations"]["UP_QUIET"]["choice"] = "volume-thrust"
    table = json.loads(json.dumps(evaluation.build_table(
        made, report["plan"], version="v0.1", valid_from_utc="2026-12-24T00:00:00Z",
        report_path="report.json")))
    assert table["validated"] is False and table["authority"] is False
    candles = walk("live", 5 * panel.STEP_MS, panel.STEP_MS, 420)
    answers = fit.choices(candles, "4H", table)
    assert answers[0] == fit.Choice(fit.SHORT_HISTORY)
    for count in (150, 200, 301, 420):
        assert fit.choose(candles[:count], "4H", table) == answers[count - 1]
    fitting = [a for a in answers if a.situation == "UP_QUIET"]
    cell = table["periods"]["4H"]["situations"]["UP_QUIET"]["results"]["volume-thrust"]
    assert fitting and set(fitting) == {fit.Choice(
        fit.FITS, "UP_QUIET", "volume-thrust",
        PLAN["periods"]["4H"]["strategies"]["volume-thrust"]["candidate_id"], cell["trades"])}
    assert fit.choose(candles, "1W", table) == fit.Choice(fit.NO_TABLE)
    assert fit.choose((), "4H", table) == fit.Choice(fit.SHORT_HISTORY)

    # The website and the traders read the same answer, with the signals of every strategy.
    at = max(i for i, answer in enumerate(answers) if answer.situation == "UP_QUIET") + 1
    shown = fit.describe(candles[:at], "4H", table, "LIVE_USDT_PERP")
    assert (shown["reason"], shown["situation"], shown["strategy"], shown["version"]) == (
        fit.FITS, "UP_QUIET", "volume-thrust", "v0.1")
    assert shown["signals"] == [
        {"strategy": s.strategy, "direction": s.direction, "barsAgo": s.bars_ago,
         "entry": s.entry, "stop": s.stop, "target": s.target}
        for item in fit.load_strategies(table, "4H").values()
        if (s := fit.current_signal(item, candles[:at], "4H", "LIVE_USDT_PERP"))]
    assert fit.describe(candles[:150], "4H", table, "X") == {
        "reason": fit.SHORT_HISTORY, "version": "v0.1"}
    # Without a comparison the situation is still named, once there are enough bars.
    assert fit.describe(candles, "1W", table, "X") == {
        "reason": fit.NO_TABLE, "version": "v0.1", "situation": answers[-1].situation}
    assert fit.describe(candles[:150], "1W", table, "X") == {
        "reason": fit.SHORT_HISTORY, "version": "v0.1"}

    # The live signals on bars of the time frame equal the tested ones on the source candles.
    hourly = coin("BTCUSDT", "2022-08-01T00:00:00Z", 60, shared.STEP_MS)
    proposal = script.source_plan(PLAN["sources"]["BINANCE_BTC_ETH_SOL"])
    trials = {c.candidate_id: c for c in script.binance_strategies(proposal, REGISTRY).trials}
    strategies = fit.load_strategies(table, "1H")
    assert set(strategies) == {"trend-pullback", "volume-thrust-long-trend"}
    for strategy in strategies.values():
        tested = script.methods.build_plans(
            hourly, trials[strategy.candidate.candidate_id], proposal["rules"])
        live = fit.signal_plans(strategy, shared.aggregate(hourly.candles, 4), "1H", "BTCUSDT")
        assert strategy.candidate == trials[strategy.candidate.candidate_id]
        assert tested and [(p.plan_id, p.stop_price, p.target_price) for p in live] == [
            (p.plan_id, p.stop_price, p.target_price) for p in tested]


def test_the_closest_strategy_is_named_without_making_it_fit() -> None:
    def row(status: str, low: float, *failed: str) -> dict:
        return {"status": status, "low_r": low,
                "checks": {name: name not in failed for name in ("a", "b", "c")}}

    results = {
        "lucky": row("TOO_FEW", 0.9, "a"), "loses": row("LOSS", -0.1, "a"),
        "two": row("UNCERTAIN", 0.1, "a", "b"), "one": row("UNCERTAIN", -0.2, "a"),
        "one-better": row("UNCERTAIN", -0.1, "b"),
    }
    assert evaluation.closest(results) == "one-better"
    assert evaluation.closest({key: results[key] for key in ("lucky", "loses")}) is None


def test_the_shipped_table_is_the_finished_report() -> None:
    table = load("config/strategy_fit_table_v0_1.json")
    text = (ROOT / table["report"]).read_text(encoding="utf-8")
    completion = load("research/receipts/2026-12-23-strategy-fit-v0-1-completion.json")
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == completion["report"]["sha256"]
    assert table == json.loads(json.dumps(evaluation.build_table(
        json.loads(text), PLAN, version=table["version"], valid_from_utc=table["valid_from_utc"],
        report_path=table["report"])))
    cells = [cell for row in table["periods"].values() for cell in row["situations"].values()]
    assert len(cells) == 18 == completion["result"]["situations_compared"]
    assert sum(cell["choice"] is not None for cell in cells) == completion["result"]["with_a_fit"]
    for cell in cells:
        # Nothing fits unless it passed every check of the plan.
        for key, result in cell["results"].items():
            assert (result["status"] == "FIT") == all(result["checks"].values())
            assert cell["choice"] != key or result["status"] == "FIT"
    # The page gets no results of single coins from the table and none of its parameters.
    public = load("web/data/strategy-fit.json")
    assert public == json.loads(json.dumps(fit.public_table(table)))
    assert public["authority"] is False and public["validated"] is False
    assert set(public["periods"]) == {"1H", "4H", "1D"}
    for row in public["periods"].values():
        assert not {"by_coin", "rules"} & set(row)
        assert all("candidate" not in item for item in row["strategies"].values())
    # Every strategy of the table can be followed on live bars.
    for period, step in (("1H", HOUR), ("4H", 4 * HOUR), ("1D", 24 * HOUR)):
        candles = walk("shipped", 0, step, 500)
        shown = fit.describe(candles, period, table, "BTC_USDT_PERP")
        assert (shown["reason"], shown["strategy"]) == (fit.NONE_FITS, None)
        # Binance writes the symbol without an underscore. Both lead to the coin's own record.
        own = table["periods"][period]["by_coin"]["BTCUSDT" if period == "1H" else "BTC_USDT_PERP"]
        assert set(shown["ownTrades"]) == {
            key for key, cells in own.items() if shown["situation"] in cells}
        assert all(not signal["chosenThen"] for signal in shown["signals"])


def test_a_running_trade_is_the_one_the_evaluation_would_hold() -> None:
    proposal = script.source_plan(PLAN["sources"]["PIONEX_ALL_COINS"])
    trials = {c.candidate_id: c for c in script.pionex_strategies(proposal, REGISTRY).trials}
    risk = shared.risk_from_config(load(proposal["rules"]["risk_config"]))
    compared = running = 0
    for number in range(12):
        series = coin(f"RUN{number}_USDT_PERP", "2023-01-01T00:00:00Z", 100)
        for key in ("volume-thrust", "macd-turn-long-trend", "failed-breakout-short"):
            candidate = trials[PLAN["periods"]["4H"]["strategies"][key]["candidate_id"]]
            strategy = fit.Strategy(key, candidate, proposal["rules"], script.price.holding_minutes(
                candidate, proposal["rules"]))
            held = script.methods.run_window(
                series, script.methods.build_plans(series, candidate, proposal["rules"]),
                start_ms=series.candles[0].time_ms,
                end_ms=series.candles[-1].time_ms + panel.STEP_MS, cost={"fee": 0, "slippage": 0},
                maximum_holding_minutes=strategy.holding_minutes, risk=risk).trades
            found = fit.current_signal(strategy, series.candles, "4H", series.symbol)
            if found is not None and found.bars_ago == 0:
                continue
            compared += 1
            last = held[-1] if held and held[-1].exit_reason == "end_of_data" else None
            assert (found is None) == (last is None)
            if found:
                running += 1
                assert found.direction == ("SHORT" if key == "failed-breakout-short" else "LONG")
                assert found.entry == pytest.approx(last.raw_entry_price)
                assert last.signal_time_ms == series.candles[-1 - found.bars_ago].time_ms
    assert compared > 20 and running > 3


def test_the_direction_shown_is_the_direction_traded() -> None:
    proposal = script.source_plan(PLAN["sources"]["PIONEX_ALL_COINS"])
    trials = {c.candidate_id: c for c in script.pionex_strategies(proposal, REGISTRY).trials}
    series = coin("COIN_USDT_PERP", "2023-01-01T00:00:00Z", 900)
    for period in ("4H", "1D"):
        for row in PLAN["periods"][period]["strategies"].values():
            plans = script.methods.build_plans(series, trials[row["candidate_id"]], proposal["rules"])
            kinds = {isinstance(plan, ShortTradePlan) for plan in plans}
            assert kinds <= {row["direction"] == "SHORT"}


def tally(*results: float) -> evaluation.Tally:
    output = evaluation.Tally()
    for week, result in enumerate(results):
        output.add(week, result)
    return output


@pytest.mark.parametrize(("years", "siblings", "extra", "status"), [
    ([[1.0, 0.8] * 20, [1.2, 0.7] * 20], [1, 1], {}, "FIT"),
    ([[1.0, 0.8] * 20, [1.2, 0.7] * 5], [1, 1], {}, "TOO_FEW"),
    ([[1.0, 0.8] * 20, [-0.2, 0.1] * 20], [1, 1], {}, "UNCERTAIN"),
    ([[1.0, 0.8] * 20, [1.2, 0.7] * 20], [1, -1, -1], {}, "UNCERTAIN"),
    ([[1.0, 0.8] * 20, [1.2, 0.7] * 20], [1, 1], {"stress_mean": -0.1}, "UNCERTAIN"),
    ([[1.0, 0.8] * 20, [1.2, 0.7] * 20], [1, 1], {"with_delisted_mean": -0.1}, "UNCERTAIN"),
    ([[2.0, -1.9] * 20, [2.0, -1.9] * 20], [1, 1], {}, "UNCERTAIN"),
    ([[-1.0, 0.8] * 20, [-1.0, 0.7] * 20], [1, 1], {}, "LOSS"),
])
def test_a_fit_needs_every_part_of_the_rule(years, siblings, extra, status) -> None:
    assert evaluation.judge([tally(*year) for year in years], siblings, RULES, **extra)[0] == status


def test_coins_that_move_together_count_as_one_week() -> None:
    spread, together = evaluation.Tally(), evaluation.Tally()
    for i, result in enumerate([1.0, 0.6, -0.4, 0.8] * 30):
        spread.add(i, result)
        together.add(i // 30, [1.0, 0.6, -0.4, 0.8][i // 30])
    assert spread.mean == pytest.approx(together.mean)
    assert spread.lower_bound(1.645) > 0 > together.lower_bound(1.645)


def test_the_check_chooses_without_the_year_it_tests() -> None:
    coins = [evaluation.every_month(coin("COIN_USDT_PERP", "2023-01-01T00:00:00Z", 943))]
    book = evaluation.Book(coins, "4H")
    rng, trades = random.Random(3), {}
    for name, edge in (("good", 0.5), ("bad", -0.5)):
        trades[name] = [
            evaluation.Trade(0, rng.randrange(1300, 5600), year, i, rng.gauss(edge, 0.5))
            for year in (0, 1) for i in range(600)]
    groups = {"good": ["good"], "bad": ["bad"]}
    step = evaluation.learn_and_test(book, trades, groups, RULES, learn=(0,), test=1)
    assert step["picked"] and set(step["picked"].values()) == {"good"}
    turned = {name: [t if t.year == 0 else evaluation.Trade(
        t.series, t.bar, t.year, t.week, -t.result) for t in rows] for name, rows in trades.items()}
    again = evaluation.learn_and_test(book, turned, groups, RULES, learn=(0,), test=1)
    assert again["picked"] == step["picked"]
    assert again["result"].total == pytest.approx(-step["result"].total)
