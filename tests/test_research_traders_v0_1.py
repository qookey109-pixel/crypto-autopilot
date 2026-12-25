from __future__ import annotations

import json
import math
import random
import subprocess
import sys
from pathlib import Path

import pytest

from crypto_autopilot.exchanges.pionex_public import PionexAPIError
from crypto_autopilot.models import Candle
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research.trend_family_evaluation_v0_1 import risk_from_config, utc_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_research_traders_v0_1 as runner  # noqa: E402

CONFIG = runner.load(runner.CONFIG)
ROSTER = {trader.trader_id: trader for trader in runner.load_traders(CONFIG)}
STEP, DAY = traders.STEP_MS, traders.DAY_MS
FIRST, START = utc_ms(CONFIG["candles_from_utc"]), utc_ms(CONFIG["start_utc"])
RISK = risk_from_config(runner.load("config/strategy_v0_1.json"))
FAST = ("trend-following-15m", "breakout-15m", "mean-reversion-15m")


def walk(seed: int, days: int, first: int = FIRST) -> tuple[Candle, ...]:
    """Invented prices with trends and noise."""
    rng, price, rows = random.Random(seed), 100.0, []
    for index in range(days * 96):
        close = price * math.exp(rng.gauss(0.0006 * math.sin(index / 150), 0.004))
        rows.append(Candle(first + index * STEP, price, max(price, close) * 1.001,
                           min(price, close) * 0.999, close, 100 + rng.random() * 200))
        price = close
    return tuple(rows)


CANDLES = {coin: walk(seed, 82) for seed, coin in enumerate(("AAA", "BBB"))}


def simulate(end_ms: int, names=FAST, candles=CANDLES) -> list[dict]:
    series = {coin: traders.RunningSeries(coin + "_USDT_PERP", tuple(
        c for c in rows if c.time_ms < end_ms), ()) for coin, rows in candles.items()}
    return traders.simulate([ROSTER[name] for name in names], series, start_ms=START,
                            end_ms=utc_ms(CONFIG["end_utc"]), capital=10_000.0,
                            cost=CONFIG["costs_bps_per_side"], risk=RISK)


def test_config_is_separate_research_with_every_horizon() -> None:
    assert len(ROSTER) == 16 and len(set(CONFIG["coins"])) == 20
    assert {trader.horizon for trader in ROSTER.values()} == {"SHORT", "SWING", "LONG"}
    assert not any(CONFIG["authority"].values()) and CONFIG["monthly_budget_usd"] == 0
    # The sealed week ends before the first candle that is read.
    assert FIRST > utc_ms("2026-09-04T00:00:00Z")
    receipt = json.loads((ROOT / CONFIG["authority_receipt"]).read_text(encoding="utf-8"))
    assert receipt["answer"] == "開研究區" and receipt["config"] == runner.CONFIG
    paper = [*(ROOT / "src/crypto_autopilot/paper").glob("*.py"),
             *(ROOT / "scripts").glob("*github_paper*.py")]
    assert not any("research_traders" in path.read_text(encoding="utf-8") for path in paper)


def test_unknown_candidate_is_refused() -> None:
    entry = {**CONFIG["traders"][0], "candidate_id": "sr-v0-1-0006-000000000000"}
    with pytest.raises(traders.ResearchTraderError, match="unknown candidate"):
        traders.load_trader(entry, runner.load_plan(entry["plan"]),
                            runner.load("config/strategy_research_loop_v0_1.json"))


def test_every_trader_runs_on_an_unfinished_day() -> None:
    rows = simulate(START + 5 * DAY + 7 * STEP, names=tuple(ROSTER))
    assert [row["id"] for row in rows] == list(ROSTER)
    assert all(len(row["days"]) == 5 for row in rows)
    assert sum(row["closedCount"] for row in rows) > 0


def test_a_later_run_does_not_change_what_already_happened() -> None:
    early, late = simulate(START + 4 * DAY + STEP), simulate(START + 9 * DAY + 5 * STEP)
    assert sum(row["closedCount"] for row in early) > 0
    for before, after in zip(early, late, strict=True):
        assert after["days"][:4] == before["days"]
        assert after["closed"][:before["closedCount"]] == before["closed"]


def test_only_signals_after_the_start_count_and_the_money_adds_up() -> None:
    waiting = simulate(START)
    assert all(row["equityUsd"] == 10_000 and not row["open"] and not row["days"]
               for row in waiting)
    for row in simulate(START + 9 * DAY + 5 * STEP):
        trades = [*row["closed"], *row["open"]]
        assert trades and all(trade["enteredAtMs"] > START for trade in trades)
        assert row["equityUsd"] - 10_000 == pytest.approx(
            sum(trade["netPnlUsd"] for trade in trades), abs=0.01)
        assert row["winCount"] <= row["closedCount"]


def test_candles_stop_at_a_gap() -> None:
    rows = CANDLES["AAA"][:10]
    assert traders.unbroken(rows[:4] + rows[5:], FIRST) == rows[:4]
    assert traders.unbroken(rows[1:], FIRST) == ()


class FakeClient:
    def __init__(self, candles, broken=()):
        self.candles, self.broken, self.calls = candles, set(broken), 0

    def get_klines(self, symbol, interval, *, limit, end_time_ms=None):
        self.calls += 1
        coin = symbol.split("_")[0]
        if coin in self.broken:
            raise PionexAPIError("unavailable")
        rows = [c for c in self.candles[coin] if end_time_ms is None or c.time_ms <= end_time_ms]
        return rows[-limit:]

    def get_funding_rates(self, symbol, *, limit, end_time_ms=None):
        self.calls += 1
        return []


def small_config() -> dict:
    return {**CONFIG, "coins": list(CANDLES),
            "traders": [row for row in CONFIG["traders"] if row["id"] in FAST]}


def go(state: Path, now: int, remote: Path | None, broken=()) -> tuple[dict, FakeClient]:
    client = FakeClient({coin: [c for c in rows if c.time_ms <= now]
                         for coin, rows in CANDLES.items()}, broken)
    view = runner.run(small_config(), client=client, state=state, now_ms=now,
                      remote=str(remote) if remote else None, provenance={"mainSha": "0" * 40})
    return view, client


def test_runs_continue_from_stored_candles_and_record_each_day_once(tmp_path: Path) -> None:
    remote, state = tmp_path / "remote.git", tmp_path / "state"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)

    view, _ = go(state, START - DAY, remote)
    assert view["status"] == "WAITING" and view["record"]["storedDays"] == 0
    # Exactly at the day's end the last value still contains the cost of a forced exit.
    view, _ = go(state, START + DAY, remote)
    assert view["status"] == "READY" and view["record"]["addedDays"] == []
    view, client = go(state, START + 2 * DAY + STEP, remote)
    assert client.calls == 4
    assert view["record"]["addedDays"] == ["days/2026-12-23.json", "days/2026-12-24.json"]
    head = view["record"]["commit"]
    view, _ = go(state, START + 2 * DAY + 3 * STEP, remote)
    assert view["record"]["commit"] == head and view["record"]["changedDays"] == []
    # A lost cache gives the same result.
    again, _ = go(tmp_path / "empty", START + 2 * DAY + 3 * STEP, remote)
    assert again == view
    assert view["authority"] is False and not any(view["safetyBoundary"].values())


def test_a_changed_past_is_reported_and_not_overwritten(tmp_path: Path) -> None:
    remote, state = tmp_path / "remote.git", tmp_path / "state"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    head = go(state, START + 3 * DAY + STEP, remote)[0]["record"]["commit"]
    for path in (state / "market").glob("*.json"):
        saved = json.loads(path.read_text())
        for row in saved["candles"]:
            if START + DAY <= row[0]:
                row[1:5] = [value * (1 + (row[0] // STEP % 7) / 100) for value in row[1:5]]
                row[2], row[3] = max(row[1:5]), min(row[1:5])
        path.write_text(json.dumps(saved))
    record = go(state, START + 3 * DAY + STEP, remote)[0]["record"]
    assert record["changedDays"] and "days/2026-12-23.json" not in record["changedDays"]
    assert record["commit"] == head


def test_a_failed_coin_keeps_its_candles_and_is_named(tmp_path: Path) -> None:
    go(tmp_path, START + DAY, None)
    view, _ = go(tmp_path, START + DAY + 4 * STEP, None, broken=["BBB"])
    assert view["failedCoins"] == ["BBB"] and view["lateCoins"] == ["BBB"]
    with pytest.raises(ValueError, match="no candles"):
        go(tmp_path / "new", START + DAY, None, broken=["BBB"])


def test_a_rounded_fraction_of_a_cent_is_no_changed_day() -> None:
    day = {"traders": {"a": {"candidateId": "x", "equityUsd": 10_109.8922, "closed": []}}}

    def changed(**values) -> list[str]:
        return traders.differences(day, {"traders": {"a": {**day["traders"]["a"], **values}}})

    assert changed() == changed(equityUsd=10_109.8925) == []
    assert changed(equityUsd=10_109.95) == changed(closed=[{"coin": "BTC"}]) == ["a"]
    assert traders.differences(day, {"traders": {}}) == ["a"]
