from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research import score_models_v0_1 as scores
from crypto_autopilot.research.trend_family_evaluation_v0_1 import risk_from_config, utc_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import run_research_traders_v0_1 as runner  # noqa: E402
import run_score_models_v0_1 as contest  # noqa: E402
from test_research_traders_v0_1 import walk  # noqa: E402

FULL = contest.load_config()
STEP, DAY, HOUR = traders.STEP_MS, traders.DAY_MS, 3_600_000
START, END = utc_ms(FULL["start_utc"]), utc_ms(FULL["end_utc"])
RISK = risk_from_config(runner.load("config/strategy_v0_1.json"))
COINS = FULL["coins"][:6]
CANDLES = {coin: walk(seed, 84) for seed, coin in enumerate(COINS)}
# Fewer models and coins keep the test short. The twins stay inside the six coins.
CONFIG = {**FULL, "coins": COINS, "minimum_scores": [70],
          "weight_sets": {name: FULL["weight_sets"][name] for name in ("trend", "pullback")},
          "random_twins": {"delay_hours": 72, "coin_offset": 1}}


def series(end_ms: int, candles=CANDLES) -> dict[str, traders.RunningSeries]:
    return {coin: traders.RunningSeries(
        coin + "_USDT_PERP", tuple(c for c in rows if c.time_ms < end_ms),
        tuple(FundingPoint(coin + "_USDT_PERP", at, (seed - 2) * 2e-4)
              for at in range(START - 7 * DAY, end_ms, 8 * HOUR)))
        for seed, (coin, rows) in enumerate(candles.items())}


def simulate(end_ms: int) -> tuple[list[dict], list[dict]]:
    return scores.simulate(series(end_ms), CONFIG, start_ms=START, end_ms=END, risk=RISK)


@pytest.fixture(scope="module")
def late() -> tuple[list[dict], list[dict]]:
    return simulate(START + 9 * DAY + 5 * STEP)


def test_config_is_research_only_and_every_model_is_different() -> None:
    models = scores.models(FULL)
    assert len(models) == len({model.model_id for model in models}) == 48
    assert not any(FULL["authority"].values()) and FULL["monthly_budget_usd"] == 0
    receipt = json.loads((ROOT / FULL["authority_receipt"]).read_text(encoding="utf-8"))
    assert receipt["config"] == contest.CONFIG
    assert FULL["branch"] not in {runner.load(name)["branch"]
                                  for name in (runner.CONFIG, runner.LEAGUE)}
    assert START < utc_ms(FULL["review"]["at_utc"]) < END
    paper = [*(ROOT / "src/crypto_autopilot/paper").glob("*.py"),
             *(ROOT / "scripts").glob("*github_paper*.py")]
    assert not any("score_models" in path.read_text(encoding="utf-8") for path in paper)
    with pytest.raises(ValueError, match="100"):
        scores.models({**FULL, "weight_sets": {
            "x": {**FULL["weight_sets"]["trend"], "trend": 41}}})


def test_a_later_run_does_not_change_what_already_happened(late) -> None:
    early = simulate(START + 4 * DAY + STEP)
    for before, after in zip([*early[0], *early[1]], [*late[0], *late[1]], strict=True):
        assert len(after["days"]) == 9
        assert after["days"][:4] == before["days"], before["id"]
        assert after["closed"][:before["closedCount"]] == before["closed"], before["id"]
    assert sum(row["closedCount"] for row in early[0]) > 0


def test_the_money_adds_up_and_the_limits_hold(late) -> None:
    sides = set()
    for row in [*late[0], *late[1]]:
        trades = [*row["closed"], *row["open"]]
        assert row["equityUsd"] - 10_000 == pytest.approx(
            sum(trade["netPnlUsd"] for trade in trades), abs=0.05)
        assert all(trade["score"] >= 70 and trade["enteredAtMs"] >= START for trade in trades)
        for trade in trades:
            running = [t for t in trades if t["enteredAtMs"] <= trade["enteredAtMs"]
                       < t.get("exitedAtMs", 10**15)]
            assert len(running) <= 10
            assert len({t["coin"] for t in running}) == len(running)
        if row["sides"] == "LONG":
            assert {trade["side"] for trade in trades} <= {"LONG"}
        sides |= {trade["side"] for trade in trades}
    assert sides == {"LONG", "SHORT"}


def test_a_score_uses_nothing_after_its_bar() -> None:
    whole = scores.ScoreMarket(series(START + 5 * DAY), CONFIG)
    part = scores.ScoreMarket(series(START + 2 * DAY), CONFIG)
    for key, rows in part.parts.items():
        for now, later in zip(rows, whole.parts[key], strict=True):
            assert any(now) and now == later[:len(now)]


def test_a_payment_at_the_close_is_not_known_yet() -> None:
    items = series(START + DAY)
    market = scores.ScoreMarket(items, CONFIG)
    last = market.bars["4H"][1]
    closes = last.candles[-1].time_ms + 4 * HOUR
    coin = items[COINS[1]]
    surprise = replace(coin, funding=(*coin.funding, FundingPoint(coin.symbol, closes, 0.05)))
    again = scores.ScoreMarket({**items, COINS[1]: surprise}, CONFIG)
    assert again.parts["4H", 1][1] == market.parts["4H", 1][1]


def test_a_short_scores_the_mirror_image() -> None:
    """Prices upside down give a short the score that a long had."""
    def flip(rows: tuple[Candle, ...]) -> tuple[Candle, ...]:
        return tuple(Candle(c.time_ms, 300 - c.open, 300 - c.low, 300 - c.high, 300 - c.close,
                            c.volume) for c in rows)

    up = {coin: walk(seed, 84) for seed, coin in enumerate(COINS[:2])}
    items = series(START + DAY, up)
    turned = {coin: replace(item, candles=flip(item.candles),
                            funding=tuple(replace(p, rate=-p.rate) for p in item.funding))
              for coin, item in items.items()}
    long = scores.ScoreMarket(items, CONFIG).parts["1H", 1][1]
    short = scores.ScoreMarket(turned, CONFIG).parts["1H", -1][1]
    compared = [(a, b) for a, b in zip(long, short, strict=True) if a and b]
    assert len(compared) > 100
    for a, b in compared:
        # Strength is a percentage of the price, so only that part may differ.
        assert [*a[:4], a[5]] == pytest.approx([*b[:4], b[5]], abs=1e-6)


def test_a_twin_repeats_the_signals_later_in_another_coin() -> None:
    market = scores.ScoreMarket(series(START + 9 * DAY), CONFIG)
    model = scores.models(CONFIG)[0]
    real, twin = list(market.signals(model)), list(market.twins(model, CONFIG["random_twins"]))
    assert real and len(real) == len(twin)
    for one, other in zip(real, twin, strict=True):
        assert (other.coin, other.bar, other.side) == ((one.coin + 1) % 6, one.bar + 72, one.side)


def row(name: str, value: float, *, minimum: int = 70, closed: int = 30) -> dict:
    return {"id": name, "weightSet": name.split("-")[0], "period": "1H", "sides": "LONG",
            "minimumScore": minimum, "returnPct": value / 100 - 100,
            "days": [{"atMs": DAY, "equityUsd": value}, {"atMs": 2 * DAY, "equityUsd": 99_999}],
            "closed": [{"exitedAtMs": DAY}] * closed}


def test_the_review_reads_one_day_and_needs_every_condition() -> None:
    twins = [row("t", 10_300), row("u", 9_000)]
    rows = [row("good-70", 10_500), row("good-80", 10_100, minimum=80),
            row("alone-70", 10_900), row("alone-80", 9_900, minimum=80),
            row("few-70", 10_800, closed=29), row("few-80", 10_200, minimum=80)]
    options = {"capital": 10_000, "minimum_closed": 30}
    assert scores.review(rows, twins, at_ms=DAY, **options) == ["good-70"]
    assert scores.review(rows, twins, at_ms=3 * DAY, **options) is None
    assert scores.luck(rows, twins)["modelsAboveBest"] == 3


def test_run_reads_stored_candles_and_records_complete_days(tmp_path: Path) -> None:
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    now = START + DAY + 2 * STEP
    for coin, item in series(now).items():
        runner.write(tmp_path / "market" / f"{coin}.json", {
            "candles": [[c.time_ms, c.open, c.high, c.low, c.close, c.volume]
                        for c in item.candles],
            "funding": [[p.time_ms, p.rate] for p in item.funding]})
    options = {"market": tmp_path / "market", "state": tmp_path / "state", "now_ms": now,
               "remote": str(remote), "provenance": {}}
    view = contest.run(CONFIG, **options)
    assert view["schema"] == contest.VIEW_SCHEMA and view["status"] == "READY"
    assert view["record"]["branch"] == "research-score-models-v0-1"
    assert view["record"]["addedDays"] == ["days/2026-12-26.json"]
    assert len(view["traders"]) == 8 and view["control"]["id"] == "random-twins"
    assert view["worthATest"] is None and view["luck"]["twins"] == 8
    assert json.loads((tmp_path / "state/view.json").read_text(encoding="utf-8")) == view
    stored = json.loads(subprocess.run(
        ["git", "-C", str(remote), "show", "research-score-models-v0-1:days/2026-12-26.json"],
        check=True, capture_output=True, text=True).stdout)
    assert set(stored["twins"]) == {f"{row['id']}-twin" for row in view["traders"]}
    _, twins = scores.simulate(series(now), CONFIG, start_ms=START, end_ms=now, risk=RISK)
    assert stored["twins"] == {row["id"]: next(
        day["equityUsd"] for day in row["days"] if day["atMs"] == START + DAY) for row in twins}
    again = contest.run(CONFIG, **options)["record"]
    assert again["addedDays"] == [] and again["changedDays"] == []
    (tmp_path / "market" / f"{COINS[0]}.json").unlink()
    with pytest.raises(ValueError, match="No stored candles"):
        contest.run(CONFIG, **options)


def test_a_cancelled_run_cannot_block_the_candles_of_the_day() -> None:
    workflow = (ROOT / ".github/workflows/research-traders-v0-1.yml").read_text(encoding="utf-8")
    league, score = workflow.split("  score-models:\n")
    run = "-${{ github.run_id }}-${{ github.run_attempt }}\n"
    market = "key: research-league-market-v0-1-${{ %s.outputs.date }}"
    assert market % "steps.today" + run in league
    assert market % "needs.league" + run in score
    assert score.count("restore-keys: ") == 2
    # A missing entry fails the job, so a day without trades cannot look like a success.
    assert "fail-on-cache-miss: true" in score
