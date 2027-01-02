from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import random
import sys
import zipfile

import pytest

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.binance.vision import BinanceVisionEvidenceError
from crypto_autopilot.knowledge.bars import Bars
from crypto_autopilot.knowledge.cards import SUITABLE, UNPROVEN, card, cards
from crypto_autopilot.knowledge.rules import replay
from crypto_autopilot.models import Candle
from crypto_autopilot.research import knowledge_strategy_sources_v0_1 as sources
from crypto_autopilot.research import knowledge_strategy_test_v0_1 as study
from crypto_autopilot.research.pionex_all_coin_evaluation_v0_1 import Coin, month_start
from crypto_autopilot.research.strategy_fit_v0_1 import SITUATIONS, situations
from crypto_autopilot.research.trend_family_evaluation_v0_1 import SymbolSeries
from tests.test_knowledge_base_v0_1 import ENTRIES, ROOT, context, random_candles

sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location(
    "knowledge_strategy_script", ROOT / "scripts/run_knowledge_strategy_test_v0_1.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)
PLAN = script.load(script.PLAN)
STEP = 4 * 3_600_000
FIRST = study._edges(PLAN["first"]["year_boundaries_utc"])
SECOND = study._edges(PLAN["second"]["year_boundaries_utc"])
NAME = "supertrend"
SMALL = {**PLAN, "strategies": {NAME: {"periods": ["4H", "1D"]}}, "left_out": {}}
ONLY = {f"strategy.{NAME}": ENTRIES[f"strategy.{NAME}"]}
CELL = (f"{NAME}:LONG", "4H", "UP_ACTIVE")
PROPOSAL = script.evaluation.load_plan(PLAN["first"]["plan"])


def results(mean: float, edges: list[int], seed: int = 1, situation: str = "UP_ACTIVE"):
    """About five trades a week, with a fixed average in R."""
    rng = random.Random(seed)
    output = []
    for day in range((edges[-1] - edges[0]) // study.shared.DAY_MS):
        at = edges[0] + day * study.shared.DAY_MS
        value = mean + rng.choice((-1.0, 1.0))
        year = sum(at >= edge for edge in edges) - 1
        output.append(study.Result(f"C{day % 20}", situation, year, at // study.WEEK_MS, at,
                                   value, value - 0.05))
    return output


def coin(seed: int = 3, count: int = 3000) -> Coin:
    start = FIRST[0]
    candles = tuple(Candle(start + i * STEP, c.open, c.high, c.low, c.close, c.volume)
                    for i, c in enumerate(random_candles(seed, count, gaps=0.0)))
    funding = tuple(FundingPoint("AUSDT", c.time_ms, 0.001) for c in candles[::2])
    series = SymbolSeries("AUSDT", candles, funding, STEP)
    return Coin(series, frozenset(month_start(c.time_ms) for c in candles))


def test_the_plan_tests_or_explains_every_strategy_without_a_result() -> None:
    books = study.books(PLAN, ENTRIES)
    assert len(books) * len(SITUATIONS) == PLAN["trial_budget"]["cells"] == 708
    assert script.rules_sha256(PLAN, ENTRIES) == PLAN["rules_sha256"]
    late = {b.key.split(":")[0] for b in books if b.years == (1, 2)}
    assert late == {"open_interest_surge", "leverage_flush_rebound"}
    with pytest.raises(study.KnowledgeTestError, match="differ"):
        study.books({**PLAN, "left_out": {}}, ENTRIES)


def test_the_plan_keeps_closed_years_closed_and_grants_one_run() -> None:
    receipt = script.load(PLAN["authority_receipt"])
    assert receipt["plan"] == script.PLAN and receipt["maximum_results"] == 1
    assert {k for k, v in PLAN["authority"].items() if v} == {
        "execution_authorized", "provider_access_authorized", "workflow_created"}
    with pytest.raises(script.evaluation.NotAuthorizedError):
        script.evaluation.require_authority(PLAN, {})
    later = script.source_plan(PLAN["second"])
    assert later["data"]["end_exclusive_utc"] == later["partitions"]["validation_start_utc"]
    assert SECOND[0] == FIRST[-1]
    budget = script.load("config/strategy_trial_budget_pionex_v0_1.json")
    own = next(a for a in budget["allocations"] if a["source"] == script.PLAN)
    assert own["trials"] == PLAN["second"]["maximum_trials"]
    assert sum(a["trials"] for a in budget["allocations"]) <= budget["maximum_trials"]
    workflow = (ROOT / receipt["workflow"]).read_text(encoding="utf-8")
    assert "schedule:" not in workflow and "secrets." not in workflow
    assert "- knowledge-strategies-v0-1" in workflow


def test_luck_alone_rarely_passes_and_a_real_edge_does() -> None:
    settings = dict(samples=199, seed=5, weeks=4)
    noise = {i: results(0.0, FIRST, seed=i) for i in range(40)}
    alone = study.chance({0: noise[0]}, **settings)[0]
    together = study.chance({**noise, "edge": results(0.4, FIRST, seed=99)}, **settings)
    assert together["edge"] == 1 / 200
    assert min(p for k, p in together.items() if k != "edge") > 0.05
    assert together[0] >= alone


def test_each_rule_can_stop_a_cell() -> None:
    rules = PLAN["rules"]

    def status(rows, p_value=0.01):
        row = study.judge(rows, (0, 1, 2), rules, p_value, rules["alpha"])
        return row["status"], [k for k, passed in row["checks"].items() if not passed]

    good = results(0.3, FIRST)
    assert status(good) == ("FIT", [])
    assert status(good, 0.06) == ("UNCERTAIN", ["clear_of_chance"])
    assert status([r for r in good if r.year])[0] == "TOO_FEW"
    assert status(results(-0.3, FIRST))[0] == "LOSS"
    few = [study.Result("BEST" if r.base > 0 else r.symbol, *[
        getattr(r, k) for k in ("situation", "year", "week", "entry_ms", "base", "stress")])
        for r in good]
    assert status(few) == ("UNCERTAIN", ["profit_without_best_coins"])


def test_trades_follow_the_rule_with_costs_funding_and_a_minimum_risk() -> None:
    item = coin()
    books = study.books(SMALL, ONLY)
    found = study.coin_results(
        (item, None), books=books, edges=FIRST, costs=PROPOSAL["costs_bps_per_side"],
        maximum_cost_share=0.12)
    funding = [(p.time_ms, p.rate) for p in item.series.funding]
    bars = Bars(item.series.candles, funding=funding)
    names = situations(bars.candles)
    for direction, sign in (("LONG", 1), ("SHORT", -1)):
        entry = study.one_direction(ENTRIES[f"strategy.{NAME}"], direction)
        every = replay(entry, bars, cost_fraction_per_side=0)
        trades = replay(entry, bars, cost_fraction_per_side=0, minimum_risk_fraction=0.002 / 0.12)
        assert len(trades) < len(every) or all(
            abs(t.entry_price - t.plan.stop) >= t.entry_price / 60 for t in every)
        trades = [t for t in trades if names[t.plan.signal_index]]
        rows = found[f"{NAME}:{direction}", "4H"]
        assert trades and len(rows) == len(trades)
        for trade, row in zip(trades, rows, strict=True):
            risk = abs(trade.entry_price - trade.plan.stop)
            start = bars.candles[trade.entry_index].time_ms
            end = bars.candles[trade.exit_index].time_ms
            paid = [sum(r for t, r in funding if start < t <= last) for last in (end, end + STEP)]
            # The worse end of the exit bar counts: a long pays more, a short receives less.
            rate = max(paid) if sign > 0 else -min(paid)
            turnover = (trade.entry_price + trade.exit_price) / risk
            gross = trade.result_r - rate * trade.entry_price / risk
            assert row.base == pytest.approx(gross - 0.001 * turnover)
            assert row.stress == pytest.approx(gross - 0.0025 * turnover)
            assert row.situation == names[trade.plan.signal_index]


def test_rules_on_open_interest_skip_a_coin_without_it() -> None:
    books = tuple(b for b in study.books(PLAN, ENTRIES) if b.key.startswith("open_interest"))
    item = coin(51, 6000)
    interest = context(list(item.series.candles))["open_interest"]
    settings = dict(books=books, edges=FIRST, costs=PROPOSAL["costs_bps_per_side"],
                    maximum_cost_share=0.12)
    assert study.coin_results((item, None), **settings) == {}
    found = study.coin_results((item, interest), **settings)
    assert any(found.values())
    assert {r.year for rows in found.values() for r in rows} <= {1, 2}


def run(monkeypatch, first: float, second: float, delisted: float = 0.3):
    opened = []
    means = {"first": first, "second": second, "gone": delisted}

    def made(source, proposal, end_ms):
        return source

    def books_run(jobs, workers, *, edges, **_):
        name = jobs[0][0].series.symbol
        return {CELL[:2]: results(means[name], edges, seed=len(name))}

    def named(name):
        return [Coin(SymbolSeries(
            name, tuple(Candle(i * STEP, 1, 1, 1, 1, 1) for i in range(6)), (), STEP), frozenset())]

    def load_second(needs_interest):
        opened.append(needs_interest)
        return {"series": named("second"), "delisted": named("gone"), "proposal": PROPOSAL,
                "open_interest": {}}

    monkeypatch.setattr(study, "prepared", made)
    monkeypatch.setattr(study, "run_books", books_run)
    plan = {**SMALL, "rules": {**PLAN["rules"], "samples": 199}}
    report = study.evaluate(
        plan=plan, entries=ONLY, load_second=load_second,
        first={"series": named("first"), "proposal": PROPOSAL, "open_interest": {}})
    table = study.build_table(
        json.loads(json.dumps(report)), plan, ONLY, version="v0.1",
        valid_from_utc="2027-01-02T00:00:00Z", report_path="x.json")
    assert len(list(cards(table))) == 2 * 2 * 6
    return opened, report, card(table, CELL[0], CELL[1], CELL[2], "C0")


def test_the_second_history_stays_closed_when_nothing_passes(monkeypatch) -> None:
    opened, report, row = run(monkeypatch, 0.0, 0.3)
    assert opened == [] and not report["second"]["opened"] and not report["suitable"]
    assert row.verdict != SUITABLE and row.coin_trades is None


@pytest.mark.parametrize("second,delisted,fits", [(0.3, 0.3, True), (0.0, 0.3, False),
                                                  (0.3, -0.9, False)])
def test_a_pass_has_to_repeat_on_the_second_history(monkeypatch, second, delisted, fits) -> None:
    opened, report, row = run(monkeypatch, 0.3, second, delisted)
    assert opened == [False] and report["passed_first"] == [list(CELL)]
    assert report["suitable"] == ([list(CELL)] if fits else [])
    assert row.verdict == (SUITABLE if fits else UNPROVEN)
    assert row.name.endswith("（做多）")
    assert ("repeated_on_second_history" in row.failed_checks) is not fits
    assert row.coin_trades == (55 if fits else None)


def archive(symbol: str, day: str, rows: list[str]) -> tuple[bytes, bytes]:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as file:
        file.writestr(f"{symbol}-metrics-{day}.csv", "\n".join(
            ["create_time,symbol,sum_open_interest,sum_open_interest_value", *rows]))
    data = buffer.getvalue()
    return data, f"{hashlib.sha256(data).hexdigest()}  {symbol}-metrics-{day}.zip".encode()


def test_open_interest_keeps_the_last_value_before_each_close() -> None:
    day = "2022-05-10"
    data, checksum = archive("AUSDT", day, [
        f"{day} 00:00:00,AUSDT,5,1", f"{day} 03:55:00,AUSDT,7,1", f"{day} 03:50:00,AUSDT,6,1",
        f"{day} 04:00:00,AUSDT,9,1", f"{day} 07:55:00,AUSDT,0,1"])
    start = study.shared.utc_ms(f"{day}T00:00:00Z")
    minute = 60_000
    files = {sources.metrics_url("AUSDT", day): data,
             sources.metrics_url("AUSDT", day) + ".CHECKSUM": checksum}
    found, receipt = sources.load_open_interest(
        files.get, {"AUSDT": (day, "2022-05-11"), "BUSDT": (day, day)},
        maximum_requests=6, maximum_missing_day_share=None, workers=2)
    assert found == {"AUSDT": [(start + 235 * minute, 7.0), (start + 240 * minute, 9.0)]}
    assert (receipt["missing_days"], receipt["requests"]) == (2, 4)
    assert receipt["coins_without_data"] == ["BUSDT"]
    with pytest.raises(BinanceVisionEvidenceError, match="checksum"):
        sources.last_values("AUSDT", day, data + b"x", checksum)
    with pytest.raises(RuntimeError, match="missing"):
        sources.load_open_interest(files.get, {"BUSDT": (day, day)}, maximum_requests=2,
                                   maximum_missing_day_share=0.1)
    with pytest.raises(RuntimeError, match="more requests"):
        sources.load_open_interest(files.get, {"BUSDT": (day, day)}, maximum_requests=1,
                                   maximum_missing_day_share=None)


def test_coins_are_read_only_on_their_own_days() -> None:
    item = coin(count=12).series
    assert script.spans([item], "2020-07-01") == {"AUSDT": ("2020-08-01", "2020-08-02")}
    assert script.spans([item], "2020-08-02") == {"AUSDT": ("2020-08-02", "2020-08-02")}
    assert script.spans([item], "2021-01-01") == {}
    assert script.binance_symbol("PEPE_USDT_PERP", ["PEPE"]) == "1000PEPEUSDT"
    assert script.binance_symbol("ETH_USDT_PERP", ["PEPE"]) == "ETHUSDT"


def test_the_run_reads_pionex_and_named_binance_values_for_the_second_history(monkeypatch) -> None:
    item = coin(count=12).series
    own = SymbolSeries("PEPE_USDT_PERP", item.candles, (), STEP)
    gone = SymbolSeries("FTTUSDT", item.candles, (), STEP)
    asked = []

    def interest(read, wanted, **_):
        asked.append(dict(wanted))
        return {s: [(1, 1.0)] for s in wanted}, {"coins": len(wanted)}

    def evaluate(*, first, load_second, **_):
        later = load_second(True)
        assert later["series"] == [own] and later["delisted"] == [gone]
        assert {"PEPE_USDT_PERP", "1000PEPEUSDT", "FTTUSDT"} == set(later["open_interest"])
        assert later["proposal"]["data"]["end_exclusive_utc"] == "2025-08-01T00:00:00Z"
        assert load_second(False)["open_interest"] == {}
        return {}

    monkeypatch.setattr(script.sources, "load_delisted", lambda *_: ([gone], {}))
    monkeypatch.setattr(script.sources, "load_pionex", lambda *_: ([own], [], 4))
    monkeypatch.setattr(script.interest, "load_open_interest", interest)
    monkeypatch.setattr(script.test, "evaluate", evaluate)
    monkeypatch.setenv("GITHUB_SHA", "a")
    monkeypatch.setenv("GITHUB_RUN_ID", "1")
    plan = {**PLAN, "open_interest": {**PLAN["open_interest"], "start": "2020-08-01"}}
    report = script.run(plan, ENTRIES)
    days = ("2020-08-01", "2020-08-02")
    assert asked == [{"FTTUSDT": days}, {"1000PEPEUSDT": days, "FTTUSDT": days}]
    assert report["run"]["sources"]["second"]["requests"] == 4
