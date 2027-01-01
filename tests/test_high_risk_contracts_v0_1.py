from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from crypto_autopilot.backtest import FundingPoint
from crypto_autopilot.models import Candle
from crypto_autopilot.research import high_risk_contracts_v0_1 as risk
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import run_high_risk_contracts_v0_1 as contest  # noqa: E402
import run_research_traders_v0_1 as runner  # noqa: E402
from test_research_traders_v0_1 import walk  # noqa: E402

FULL = contest.load_config()
STEP, DAY = risk.STEP_MS, risk.DAY_MS
START = utc_ms(FULL["start_utc"])
FIRST = START - 15 * DAY
COINS = ("BTC", "AAA", "BBB", "CCC")
FIXED = {**contest.load_config(contest.PULLBACK), "coins": list(COINS)}
CONFIG = {**FULL, "coins": list(COINS), "random": {**FULL["random"], "accounts": 3},
          "liquidation": {**FULL["liquidation"], "rates": dict.fromkeys(COINS, 0.02)}}
CANDLES = {coin: walk(seed, 40, FIRST) for seed, coin in enumerate(COINS)}


def series(end_ms: int, candles=CANDLES) -> dict[str, traders.RunningSeries]:
    return {coin: traders.RunningSeries(
        coin + "_USDT_PERP", tuple(c for c in rows if c.time_ms < end_ms),
        tuple(FundingPoint(coin + "_USDT_PERP", at, 1e-4)
              for at in range(FIRST, end_ms, DAY // 3)))
        for coin, rows in candles.items()}


def flat(price: float = 100.0, days: int = 30, **changes: tuple) -> dict[str, traders.RunningSeries]:
    """Prices that stand still, except in the given bars after the start."""
    rows = [Candle(FIRST + i * STEP, price, price, price, price, 1.0) for i in range(days * 96)]
    for index, values in changes.items():
        at = 15 * 96 + int(index[1:])
        rows[at] = replace(rows[at], **dict(values))
    return {coin: traders.RunningSeries(coin, tuple(rows), ()) for coin in COINS}


@pytest.fixture(scope="module")
def late() -> tuple[list[dict], list[dict]]:
    return risk.simulate(series(START + 16 * DAY + 5 * STEP), CONFIG)


def test_config_is_research_only_and_separate() -> None:
    assert FULL["status"] == "OWNER_APPROVED_RESEARCH_ONLY" and FULL["monthly_budget_usd"] == 0
    assert not any(FULL["authority"].values())
    receipt = json.loads((ROOT / FULL["authority_receipt"]).read_text(encoding="utf-8"))
    assert receipt["config"] == contest.CONFIG
    others = [json.loads(path.read_text(encoding="utf-8")) for path in
              (ROOT / "config").glob("*.json") if path.name != Path(contest.CONFIG).name]
    assert FULL["branch"] not in {item.get("branch") for item in others if isinstance(item, dict)}
    assert set(FULL["liquidation"]["rates"]) <= set(FULL["coins"])
    assert max(FULL["liquidation"]["rates"].values()) <= 0.025
    assert START < utc_ms(FULL["review"]["at_utc"]) < utc_ms(FULL["end_utc"])
    paper = [*(ROOT / "src/crypto_autopilot/paper").glob("*.py"),
             *(ROOT / "scripts").glob("*github_paper*.py")]
    assert not any("high_risk" in path.read_text(encoding="utf-8") for path in paper)


def test_a_later_run_does_not_change_what_already_happened(late) -> None:
    early = risk.simulate(series(START + 9 * DAY + STEP), CONFIG)
    for before, after in zip([*early[0], *early[1]], [*late[0], *late[1]], strict=True):
        assert len(before["days"]) == 9 and len(after["days"]) == 16
        assert after["days"][:9] == before["days"], before["id"]
        assert after["closed"][:before["closedCount"]] == before["closed"], before["id"]


def test_the_money_adds_up_and_at_most_one_position_opens_a_day(late) -> None:
    for row in [*late[0], *late[1]]:
        trades = [*row["closed"], *row["open"]]
        assert row["equityUsd"] - 10_000 == pytest.approx(
            sum(trade["netPnlUsd"] for trade in trades), abs=0.05)
        assert row["equityUsd"] >= 0
        entries = sorted(trade["enteredAtMs"] for trade in trades)
        # A day without free money opens nothing.
        assert len(set(entries)) == len(entries) and entries[:5] == [
            START + day * DAY for day in range(5)]
        assert set(entries) <= {START + day * DAY for day in range(17)}
        assert all(trade["exitedAtMs"] - trade["enteredAtMs"] <= 7 * DAY for trade in row["closed"])
        for trade in trades:
            assert trade["netPnlUsd"] >= -trade["marginUsd"] - 0.01
            assert trade["notionalUsd"] == pytest.approx(
                trade["marginUsd"] * row["leverage"], abs=0.1)
    assert {row["id"] for row in late[0]} >= {"btc-long-3x", "btc-trend-10x", "strongest-5x"}


def test_costs_and_funding_are_charged_on_the_whole_position() -> None:
    items = flat()
    paid = tuple(FundingPoint("BTC", START + hours * 3_600_000, 0.001) for hours in (0, 8, 16))
    items["BTC"] = replace(items["BTC"], funding=paid)
    market = risk.Market(items, CONFIG)
    long, short = (market.outcome("BTC", side, START, 10) for side in (1, -1))
    # The payment at the entry belongs to earlier holders. Two payments of 0.1 % remain.
    assert long.funding == pytest.approx(0.02, rel=1e-3)
    assert short.funding == pytest.approx(-0.02, rel=1e-3)
    # Fee and slippage are each 0.05 % a side, on ten times the margin.
    assert long.value == pytest.approx(1 - 0.02 - 0.02, abs=2e-4)
    assert short.value == pytest.approx(1 + 0.02 - 0.02, abs=2e-4)
    assert long.reason == "max_holding_time" and long.ends_ms == START + 7 * DAY


@pytest.mark.parametrize(("side", "field", "enough", "too_little"), [
    (1, "low", 91.8, 92.1), (-1, "high", 107.8, 107.5)])
def test_a_wick_through_the_liquidation_price_loses_the_whole_margin(
    side: int, field: str, enough: float, too_little: float,
) -> None:
    """Ten times leverage and a 2 % rate leave about 8 % before costs."""
    for price, reason in ((enough, "liquidation"), (too_little, "max_holding_time")):
        found = risk.Market(flat(_200=((field, price),)), CONFIG).outcome("BTC", side, START, 10)
        assert found.reason == reason
        if reason == "liquidation":
            assert found.value == 0 and found.ends_ms == START + 201 * STEP
            assert len(found.days) == 2 and found.after(2) > 0 and found.after(3) == 0
        else:
            assert found.value > 0.9
    assert risk.Market(flat(_200=((field, enough),)), CONFIG).outcome(
        "BTC", side, START, 3).reason == "max_holding_time"


def test_a_signal_uses_closed_candles_only() -> None:
    items = series(START + 5 * DAY)
    first = risk.Market(items, CONFIG)
    changed = {coin: replace(item, candles=tuple(
        c if c.time_ms < START else replace(c, open=c.open * 9, high=c.high * 9, low=c.low * 9,
                                            close=c.close * 9) for c in item.candles))
               for coin, item in items.items()}
    again = risk.Market(changed, CONFIG)
    for direction in CONFIG["directions"]:
        assert first.signal(direction, START, 5) == again.signal(direction, START, 5)
    returns = {coin: first.past_return(coin, START) for coin in COINS}
    assert first.signal("strongest", START, 5) == (max(returns, key=returns.get), 1)
    assert first.signal("btc-trend", START, 5) == ("BTC", 1 if returns["BTC"] > 0 else -1)


def test_a_coin_without_new_candles_does_not_stop_the_accounts() -> None:
    items = series(START + 9 * DAY)
    items["AAA"] = replace(items["AAA"], candles=tuple(
        c for c in items["AAA"].candles if c.time_ms < START + 2 * DAY + 5 * STEP))
    rows, chance = risk.simulate(items, CONFIG)
    assert all(len(row["days"]) == 9 for row in [*rows, *chance])


def test_nothing_happens_before_the_start() -> None:
    rows, chance = risk.simulate(series(START - DAY), CONFIG)
    assert all(row["equityUsd"] == 10_000 and not row["days"] and not row["open"]
               for row in [*rows, *chance])
    assert [item["liquidatedPct"] for item in risk.luck(chance)] == [None] * 3
    assert risk.review(rows, chance, CONFIG) is None


def league_view(days: int) -> dict:
    def item(name: str, step: float) -> dict:
        return {"id": name, "name": name, "days": [
            {"atMs": START + day * DAY, "equityUsd": 5000 * (1 + step * day)}
            for day in range(days + 1)]}
    return {"traders": [item("hedged-funding", 0.01), item("funding-rank", 0.0)],
            "lateTraders": [item("new-listing-short", 0.05)]}


def test_the_mix_starts_equal_and_is_never_moved() -> None:
    assert risk.mix(league_view(0), CONFIG) is None
    found = risk.mix(league_view(3), CONFIG)
    assert found["returnPct"] == pytest.approx((3 + 0 + 15) / 3)
    assert [part["returnPct"] for part in found["parts"]] == pytest.approx([3, 0, 15])
    assert [day["atMs"] for day in found["days"]] == [START + day * DAY for day in (1, 2, 3)]


def test_the_review_wants_a_gain_that_no_random_account_reached() -> None:
    at = utc_ms(CONFIG["review"]["at_utc"])

    def row(direction: str, leverage: int, value: float, closed: int = 30) -> dict:
        return {"direction": direction, "leverage": leverage,
                "days": [{"atMs": at, "equityUsd": value}],
                "closed": [{"exitedAtMs": at}] * closed}

    chance = [row("random-01", leverage, 12_000) for leverage in CONFIG["leverages"]]
    rows = [row("btc-long", leverage, 12_001) for leverage in (3, 5, 10)]
    rows += [row("btc-trend", leverage, value) for leverage, value in ((3, 99_999), (5, 12_000),
                                                                       (10, 99_999))]
    rows += [row("strongest", leverage, 99_999, 29) for leverage in (3, 5, 10)]
    assert risk.review(rows, chance, CONFIG) == ["btc-long"]
    lost = [row("random-01", leverage, 5_000) for leverage in CONFIG["leverages"]]
    assert risk.review([row("btc-long", leverage, 9_999) for leverage in (3, 5, 10)], lost,
                       {**CONFIG, "directions": {"btc-long": {}}}) == []


def test_the_run_writes_a_view_and_records_complete_days(tmp_path, monkeypatch) -> None:
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    now = START + 2 * DAY + 5 * STEP
    monkeypatch.setattr(contest, "stored_series", lambda folder, config: series(now))
    league = tmp_path / "league.json"
    league.write_text(json.dumps(league_view(2)), encoding="utf-8")
    options = {"market": tmp_path, "league": league, "state": tmp_path / "state", "now_ms": now,
               "remote": str(remote), "provenance": {"mainSha": "a"}, "fixed": FIXED}
    view = contest.run(CONFIG, **options)
    assert view == json.loads((tmp_path / "state/view.json").read_text(encoding="utf-8"))
    assert view["status"] == "READY" and len(view["accounts"]) == 9 and len(view["random"]) == 3
    assert view["fixedRisk"]["status"] == "READY" and not view["fixedRisk"]["account"]["days"]
    assert view["fixedRisk"]["record"]["branch"] == FIXED["branch"]
    assert view["mix"]["returnPct"] > 0 and view["worthATest"] is None
    assert contest.run(CONFIG, **options)["record"]["changedDays"] == []
    names = subprocess.run(
        ["git", "--git-dir", str(remote), "ls-tree", "-r", "--name-only", CONFIG["branch"]],
        check=True, capture_output=True, text=True).stdout.split()
    assert names == ["README.md", "days/2026-12-28.json", "days/2026-12-29.json"]
    assert runner.SAFETY_BOUNDARY == view["safetyBoundary"]


def test_a_run_before_the_start_waits_without_a_record(tmp_path, monkeypatch) -> None:
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    now = START - DAY
    monkeypatch.setattr(contest, "stored_series", lambda folder, config: series(now))
    league = tmp_path / "league.json"
    before = league_view(0)
    for row in [*before["traders"], *before["lateTraders"]]:
        row["days"] = [{"atMs": now, "equityUsd": 5000}]
    league.write_text(json.dumps(before), encoding="utf-8")
    view = contest.run(CONFIG, market=tmp_path, league=league, state=tmp_path / "state",
                       now_ms=now, remote=str(remote), provenance={}, fixed=FIXED)
    assert view["status"] == view["fixedRisk"]["status"] == "WAITING" and view["mix"] is None
    assert view["record"]["addedDays"] == []


def test_a_cancelled_run_cannot_block_the_candles_of_the_day() -> None:
    workflow = (ROOT / ".github/workflows/research-traders-v0-1.yml").read_text(encoding="utf-8")
    league, risky = workflow.split("  high-risk:\n")
    run = "-${{ github.run_id }}-${{ github.run_attempt }}\n"
    market = "key: research-league-market-v0-1-${{ %s.outputs.date }}"
    assert market % "steps.today" + run in league
    assert market % "needs.league" + run in risky
    # A missing entry fails the job, so a day without trades cannot look like a success.
    assert "fail-on-cache-miss: true" in risky
