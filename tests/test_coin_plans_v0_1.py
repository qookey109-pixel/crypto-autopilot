from __future__ import annotations

import json
import math
import os
import subprocess
import textwrap
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from crypto_autopilot.exchanges.pionex_public import PionexAPIError
from crypto_autopilot.features.regime import MarketRegimeSnapshot
from crypto_autopilot.historical import INTERVAL_MS
from crypto_autopilot.models import Candle
from crypto_autopilot.exchanges.pionex_usdt_pairs import CoinMarket
from crypto_autopilot.research.coin_plans_v0_1 import (
    PlanRules,
    coin_file_name,
    due_periods,
    evaluate_period,
    last_close_ms,
    summary,
    usable_candles,
    weekly_from_daily,
)
from crypto_autopilot.strategy_library import strategy_family_ids
from scripts import run_coin_plans_v0_1 as runner

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / runner.CONFIG).read_text(encoding="utf-8"))
RULES = PlanRules.from_config(CONFIG)
HOUR = 3_600_000
DAY = 24 * HOUR
NOW = int(datetime(2026, 12, 22, 9, 10, tzinfo=UTC).timestamp() * 1000)
TABLE = {"version": "v0.1", "periods": {}}
REGIME = MarketRegimeSnapshot(NOW - DAY, NOW - HOUR, .0, .0, .0, .0, .5, .5, 1, 1, 1, "MIXED")


def series(closes: list[float], interval: str = "60M", volume: float = 10.0) -> list[Candle]:
    """Candles that end at the latest closed bar before NOW."""
    step = INTERVAL_MS[interval]
    first = last_close_ms(interval, NOW) - len(closes) * step
    previous = closes[0]
    candles = []
    for index, close in enumerate(closes):
        high, low = max(previous, close) * 1.001, min(previous, close) * 0.999
        candles.append(Candle(first + index * step, previous, high, low, close, volume))
        previous = close
    return candles


def flat(count: int = 260) -> list[float]:
    return [100 + 0.5 * math.sin(index / 3) for index in range(count)]


def rising_breakout() -> list[Candle]:
    candles = series([*flat(), 100.6, 101.2, 103.0])
    return [*candles[:-1], replace(candles[-1], volume=40.0)]


def evaluate(candles: list[Candle], interval: str = "60M", **changes: object) -> dict:
    options = {"regime": REGIME, "crypto": True, "quote_amount": 1e6, "spread_bps": 2.0,
               "now_ms": NOW, "rules": RULES, **changes}
    return evaluate_period(usable_candles(candles, interval, now_ms=NOW), interval, **options)


def test_breakout_gives_the_tested_stop_and_target() -> None:
    result = evaluate(rising_breakout())
    assert (result["status"], result["family"], result["direction"]) == (
        "PLAN", "BREAKOUT", "LONG")
    risk = result["entry"] - result["stop"]
    assert result["entry"] == 103.0
    assert risk == pytest.approx(2.5 * result["facts"]["atrFraction"] * 103.0, rel=0.01)
    assert result["target"] - result["entry"] == pytest.approx(2 * risk, rel=1e-4)
    assert result["rewardRisk"] == 2.0
    assert result["barCloseMs"] == last_close_ms("60M", NOW)
    assert len(result["candles"]) == len(result["ema20"]) == 90


def test_falling_market_mirrors_the_levels() -> None:
    candles = series([*flat(), 99.4, 98.8, 97.0])
    result = evaluate([*candles[:-1], replace(candles[-1], volume=40.0)])
    assert (result["family"], result["direction"]) == ("BREAKOUT", "SHORT")
    assert result["target"] < result["entry"] < result["stop"]


def test_quiet_market_waits_and_names_the_next_levels() -> None:
    result = evaluate(series(flat()))
    assert (result["status"], result["reason"]) == ("WAIT", "NO_SETUP")
    assert "entry" not in result
    assert result["range"]["low"] < 100 < result["range"]["high"]


@pytest.mark.parametrize(("changes", "reason"), [
    ({"spread_bps": 45.0}, "SPREAD_TOO_WIDE"),
    ({"spread_bps": None}, "NO_ACTIVITY"),
    ({"quote_amount": 0.0}, "NO_ACTIVITY"),
    ({"regime": None}, "REGIME_UNAVAILABLE"),
    ({"regime": replace(REGIME, available_at_ms=NOW - 49 * HOUR)}, "REGIME_UNAVAILABLE"),
    ({"regime": replace(REGIME, available_at_ms=NOW + 1)}, "REGIME_UNAVAILABLE"),
    ({"regime": replace(REGIME, state="BROAD_RISK_OFF")}, "NO_SETUP"),
])
def test_missing_evidence_never_becomes_a_plan(changes: dict, reason: str) -> None:
    result = evaluate(rising_breakout(), **changes)
    assert (result["status"], result["reason"]) == ("WAIT", reason)


def test_a_compared_strategy_replaces_the_router() -> None:
    def fit(strategy: str | None, *signals: dict) -> dict:
        return {"reason": "FITS" if strategy else "NONE_FITS", "version": "v0.1",
                "situation": "UP_ACTIVE", "strategy": strategy, "signals": list(signals)}

    signal = {"strategy": "breakout", "direction": "LONG", "barsAgo": 3, "entry": 100.0,
              "stop": 95.0, "target": 115.0, "chosenThen": True}
    # The router has a plan here, but no compared strategy did well in this situation.
    none = evaluate(rising_breakout(), fit=fit(None, signal))
    assert (none["status"], none["reason"], "family" in none) == ("WAIT", "NONE_FITS", False)
    assert none["facts"] and none["range"] and none["fit"]["signals"] == [signal]
    for other in ((), ({**signal, "strategy": "x"},), ({**signal, "chosenThen": False},)):
        waits = evaluate(rising_breakout(), fit=fit("breakout", *other))
        assert (waits["reason"], waits["strategy"]) == ("NO_SIGNAL", "breakout")
    plan = evaluate(rising_breakout(), fit=fit("breakout", signal))
    assert {key: plan[key] for key in (
        "status", "strategy", "direction", "entry", "stop", "target", "rewardRisk", "barsAgo",
    )} == {"status": "PLAN", "strategy": "breakout", "direction": "LONG", "entry": 100.0,
           "stop": 95.0, "target": 115.0, "rewardRisk": 3.0, "barsAgo": 3}
    short = evaluate(rising_breakout(), fit=fit("fade", {
        **signal, "strategy": "fade", "direction": "SHORT", "stop": 104.0, "target": 92.0}))
    assert (short["direction"], short["rewardRisk"]) == ("SHORT", 2.0)
    # Without a comparison the router's reading of the chart stays.
    chart = evaluate(rising_breakout(), fit={
        "reason": "NO_TABLE", "version": "v0.1", "situation": "UP_ACTIVE"})
    assert (chart["status"], chart["family"]) == ("PLAN", "BREAKOUT")
    assert summary(chart)["situation"] == "UP_ACTIVE"
    # A plan nobody can fill stays out, and the present market state is not needed.
    assert evaluate(rising_breakout(), spread_bps=31.0, fit=fit("breakout", signal))[
        "reason"] == "SPREAD_TOO_WIDE"
    assert evaluate(rising_breakout(), regime=None, fit=fit("breakout", signal))["status"] == "PLAN"
    listed = summary(plan)
    assert (listed["situation"], listed["strategy"]) == ("UP_ACTIVE", "breakout")
    assert "fit" not in listed and "facts" not in listed


def test_crypto_market_state_does_not_apply_to_a_stock_token() -> None:
    assert evaluate(rising_breakout(), crypto=False, regime=None)["status"] == "PLAN"


def test_short_history_and_missing_market_are_named() -> None:
    result = evaluate(series(flat(199)))
    assert (result["status"], result["bars"]) == ("SHORT_HISTORY", 199)
    assert "facts" not in result
    assert evaluate([]) == {"status": "NO_DATA", "bars": 0, "barCloseMs": None}


def test_market_that_stopped_trading_has_no_plan() -> None:
    assert evaluate(rising_breakout()[:-2])["reason"] == "NO_ACTIVITY"


def test_only_closed_unbroken_allowed_bars_are_used() -> None:
    candles = series(flat(300))
    open_bar = replace(candles[-1], time_ms=last_close_ms("60M", NOW))
    assert usable_candles([*candles, open_bar], "60M", now_ms=NOW)[-1] == candles[-1]
    gapped = usable_candles(candles[:50] + candles[51:], "60M", now_ms=NOW)
    assert (len(gapped), gapped[0]) == (249, candles[51])
    limit = candles[100].time_ms
    assert usable_candles(candles, "60M", now_ms=NOW, not_before_ms=limit)[0] == candles[100]


def test_very_volatile_coin_has_no_impossible_price() -> None:
    # Bars from 60 to 140 make 2R larger than the price, so a short target would be negative.
    candles = [replace(candle, high=140.0, low=60.0) for candle in series(flat(), "1D")]
    candles += [replace(series([55.0], "1D")[0], open=90.0, high=91.0, low=54.0, volume=40.0)]
    first = candles[-1].time_ms - (len(candles) - 1) * DAY
    candles = [replace(c, time_ms=first + index * DAY) for index, c in enumerate(candles)]
    result = evaluate(candles, "1D")
    assert (result["status"], result["reason"]) == ("WAIT", "LEVELS_NOT_POSSIBLE")
    assert "target" not in result


def test_weeks_run_from_monday_and_skip_incomplete_ones() -> None:
    monday = int(datetime(2026, 11, 30, tzinfo=UTC).timestamp() * 1000)
    days = [Candle(monday + index * DAY, 10 + index, 20 + index, 5 + index, 11 + index, 1)
            for index in range(-2, 16)]
    weeks = weekly_from_daily(days)
    assert [week.time_ms for week in weeks] == [monday, monday + 7 * DAY]
    assert weeks[0] == Candle(monday, 10, 26, 5, 17, 7)
    assert [w.time_ms for w in weekly_from_daily(days[:5] + days[6:])] == [monday + 7 * DAY]


def test_file_names_are_safe_and_distinct() -> None:
    assert coin_file_name("1INCH") == "1INCH"
    assert coin_file_name("牛来") == "u-725b-6765"
    assert coin_file_name("../x") == "u-2e-2e-2f-78"


def test_due_reads_favour_the_most_overdue_then_the_most_traded() -> None:
    def stored(hours: int, status: str = "WAIT") -> dict:
        checked = last_close_ms("60M", NOW) - hours * HOUR
        return {"1H": {"status": status, "checkedCloseMs": checked}}

    def due(*coins: tuple[str, dict], regime_ready: bool = False) -> list[str]:
        return [base for base, _ in due_periods(
            coins, {"1H": "60M"}, now_ms=NOW, hourly_coins=2, other_hourly_bars=4,
            missing_retry_ms=DAY, regime_ready=regime_ready)]

    assert due(("A", stored(1)), ("B", stored(0)), ("C", stored(3)), ("D", stored(4))) == ["A", "D"]
    assert due(("A", stored(1)), ("B", stored(2)), ("C", {})) == ["C", "B", "A"]
    assert due(("A", stored(5, "NO_DATA")), ("B", stored(24, "NO_DATA"))) == ["B"]

    # Plans held back for want of a market state are read again once there is one, but last.
    held = stored(0)
    held["1H"]["reason"] = "REGIME_UNAVAILABLE"
    assert due(("A", held), ("B", stored(1)), ("C", stored(0))) == ["B"]
    assert due(("A", held), ("B", stored(1)), ("C", stored(0)), regime_ready=True) == ["B", "A"]


def test_shipped_scope_is_display_only_and_keeps_the_frozen_week_closed_below_one_day() -> None:
    assert not any(CONFIG["authority"].values())
    assert CONFIG["budget_usd_per_month"] == 0
    assert set(RULES.family_order) == set(strategy_family_ids())
    first_allowed = {name: spec["not_before_utc"] for name, spec in CONFIG["periods"].items()}
    assert first_allowed == {
        "1H": "2026-09-04T00:00:00Z", "4H": "2026-09-04T00:00:00Z", "1D": None, "1W": None}
    # The chart shows one more period and the spot market, never a bar that plans may not read.
    charts = {name: spec["not_before_utc"] for name, spec in CONFIG["charts"].items()}
    shown = {"15M": "2026-09-04T00:00:00Z", **first_allowed}
    assert charts == {
        **shown, **{f"SPOT-{name}": first for name, first in shown.items() if name != "1W"}}
    assert CONFIG["daily_bars_in_frozen_week"]["use"] == "DISPLAY_ONLY"
    receipt = json.loads(
        (ROOT / CONFIG["daily_bars_in_frozen_week"]["receipt"]).read_text(encoding="utf-8"))
    assert receipt["frozen_week"]["bars_shorter_than_one_day"] == "NOT_READ"
    assert CONFIG["refresh"]["requests_per_second"] <= 3
    workflow = (ROOT / receipt["workflow"]).read_text(encoding="utf-8")
    assert "contents: read" in workflow
    for denied in ("secrets.", "contents: write", "pull_request"):
        assert denied not in workflow


def workflow_script(step: str, end: str) -> str:
    workflow = (ROOT / ".github/workflows/coin-plans-v0-1.yml").read_text(encoding="utf-8")
    return textwrap.dedent(
        workflow.split(step, 1)[1].split("        run: |\n", 1)[1].split(end, 1)[0])


@pytest.mark.parametrize(("minute", "waits"), [
    (5, 0), (50, 15), (47, 18), (35, 30),   # back to minute 5 of the hour
    (34, None), (12, None),                 # too far away: refresh now, the next one is nearer
])
def test_a_refresh_off_the_hour_returns_to_minute_five(
    tmp_path: Path, minute: int, waits: int | None,
) -> None:
    now = 1_798_160_400 + minute * 60
    for name, body in (("date", f"echo {now}"), ("sleep", 'echo "$1" > slept')):
        (tmp_path / name).write_text(f"#!/bin/bash\n{body}\n", encoding="utf-8")
        (tmp_path / name).chmod(0o755)
    subprocess.run(
        ["bash", "-e", "-c", workflow_script("      - id: timer\n", "  refresh:\n")],
        cwd=tmp_path, check=True, env={
            "PATH": f"{tmp_path}:{os.environ['PATH']}", "ASKED_AT": str(now - 3000),
            "GITHUB_OUTPUT": str(tmp_path / "output")})
    slept = tmp_path / "slept"
    assert (int(slept.read_text()) if slept.exists() else None) == (None if waits is None else waits * 60)
    assert (tmp_path / "output").read_text() == "due=true\n"


@pytest.mark.parametrize(("others", "asks"), [
    ([], True),
    ([(4, "completed"), (6, "completed")], True),
    ([(4, "in_progress")], True),   # both end together: the newer run asks
    ([(6, "in_progress")], False),  # and the older one leaves it to the newer
    ([(4, "queued")], True),
    ([(4, "waiting")], False),      # on the timer, so it asks when its own turn comes
])
def test_exactly_one_of_two_runs_asks_for_the_next_refresh(
    tmp_path: Path, others: list[tuple[int, str]], asks: bool,
) -> None:
    runs = [{"id": 5, "status": "in_progress"}] + [
        {"id": number, "status": status} for number, status in others]
    (tmp_path / "runs").write_text(json.dumps({"workflow_runs": runs}), encoding="utf-8")
    (tmp_path / "gh").write_text(
        '#!/bin/bash\nif [[ "$1" == api ]]; then jq "$4" runs; else echo "$@" > asked; fi\n',
        encoding="utf-8")
    (tmp_path / "gh").chmod(0o755)
    subprocess.run(
        ["bash", "-e", "-c", workflow_script("      - name: Ask for the next refresh\n",
                                             "      - name:")],
        cwd=tmp_path, check=True, capture_output=True, text=True,
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}",
             "GH_REPO": "owner/repo", "GITHUB_RUN_ID": "5"})
    assert (tmp_path / "asked").exists() is asks


def test_dashboard_waits_until_the_paper_run_has_ended(tmp_path: Path) -> None:
    script = workflow_script("      - name: Start the Paper account and wait for it\n",
                             "      - name:")
    # The run is not listed at first, then one request fails, then the run ends.
    (tmp_path / "gh").write_text(
        '#!/bin/bash\necho "$1" >> asked\n[[ "$1" == workflow ]] && exit 0\n'
        'case "$(grep -c api asked)" in 1) echo none;; 2) exit 1;; 3) echo in_progress;;'
        ' *) echo completed;; esac\n', encoding="utf-8")
    (tmp_path / "gh").chmod(0o755)
    result = subprocess.run(
        ["bash", "-e", "-c", "sleep() { :; }\n" + script], cwd=tmp_path, check=True,
        capture_output=True, text=True,
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "GH_REPO": "owner/repo"})
    assert (tmp_path / "asked").read_text().split() == ["workflow", *["api"] * 4]
    assert "still running" not in result.stdout


@pytest.mark.parametrize(("asked_ago", "minute", "due", "slept"), [
    (3000, 57, True, ["480"]),   # near the full hour: start at minute 5
    (3000, 5, True, ["0"]),
    (3000, 20, True, []),
    (30, 57, False, []),         # no wait timer is set: the chain must end here
])
def test_next_refresh_waits_for_the_timer_and_never_loops_without_it(
    tmp_path: Path, asked_ago: int, minute: int, due: bool, slept: list[str],
) -> None:
    script = workflow_script("      - id: timer\n", "  refresh:\n")
    now = 1_797_940_800 + minute * 60
    stubs = f"date() {{ echo {now}; }}\nsleep() {{ echo \"$1\" >> slept; }}\n"
    result = subprocess.run(
        ["bash", "-e", "-c", stubs + script], cwd=tmp_path, check=True, capture_output=True,
        text=True,
        env={**os.environ, "ASKED_AT": str(now - asked_ago), "GITHUB_OUTPUT": "output"})
    written = {path.name: path.read_text(encoding="utf-8").split() for path in tmp_path.iterdir()}
    assert written.get("output", []) == (["due=true"] if due else [])
    assert written.get("slept", []) == slept
    assert ("no wait timer" in result.stdout) is not due


class FakeClient(runner.PlanClient):
    def __init__(self, answer, **options: int) -> None:
        super().__init__(requests_per_second=1e6,
                         **{"request_limit": 100, "failure_limit": 3, **options})
        self.answer = answer
        self.asked: list[tuple] = []

    def get_klines(self, symbol, interval, *, limit=500, end_time_ms=None):
        self._pace()
        self.asked.append((symbol, interval, end_time_ms))
        return self.answer(symbol, interval, limit, end_time_ms)


def coin(base: str, spot_symbol: str | None = None) -> CoinMarket:
    return CoinMarket(base, f"{base}_USDT_PERP", "PERP", "crypto", spot_symbol,
                      100.0, 99.0, 1e6, 5, 2.0,
                      *((100.5, 98.0, 2e6) if spot_symbol else ()))


def run(client: FakeClient, coins: list[CoinMarket], stored: dict,
        charts: dict | None = None, table: dict = TABLE, now: int = NOW, **options) -> dict:
    return runner.refresh(config=CONFIG, client=client, coins=coins, regime=REGIME,
                          stored=stored, charts={} if charts is None else charts, table=table,
                          clock_ms=lambda: now, **options)


def test_refresh_publishes_every_coin_and_reads_nothing_twice(tmp_path: Path) -> None:
    def answer(symbol, interval, limit, end_ms):
        if symbol.startswith("GONE"):
            raise PionexAPIError("Pionex request failed: TAPI_QUOTE_INVALID_SYMBOL Invalid Symbol")
        return series(flat(300), interval)

    coins = [coin("BTC", "BTC_USDT"), coin("GONE"), coin("牛来")]
    stored: dict = {}
    charts: dict = {}
    client = FakeClient(answer)
    result = run(client, coins, stored, charts)
    assert (result["due"], result["refreshed"], result["failed"]) == (19, 19, 0)
    # Weekly bars come from the daily bars of the spot market when there is one.
    assert ("BTC_USDT", "1D", None) in client.asked
    index = runner.publish(tmp_path, config=CONFIG, coins=coins, regime=REGIME, stored=stored,
                           charts=charts, run=result, prices_at_ms=NOW - 5, now_ms=NOW)
    rows = {row["id"]: row for row in index["coins"]}
    assert rows["GONE"]["plans"]["1H"]["status"] == "NO_DATA"
    assert rows["BTC"]["plans"]["1W"] == {
        "status": "SHORT_HISTORY", "bars": 42, "barCloseMs": last_close_ms("1W", NOW),
        "checkedCloseMs": last_close_ms("1W", NOW)}
    assert "candles" not in rows["BTC"]["plans"]["1H"]
    assert not any(index["safetyBoundary"].values())
    assert index["authority"] is False
    assert (index["pricesAtMs"], index["generatedAtMs"]) == (NOW - 5, NOW)
    detail = json.loads((tmp_path / f"{rows['牛来']['file']}.json").read_text(encoding="utf-8"))
    assert set(detail["periods"]) == {"1H", "4H", "1D", "1W"}

    # The chart page gets every bar that was read, one file for each period.
    names = sorted(path.name for path in (tmp_path / "bars").iterdir())
    usual, spot = ["15M", "1H", "4H", "1D", "1W"], ["SPOT-15M", "SPOT-1H", "SPOT-4H", "SPOT-1D"]
    assert names == sorted(
        [f"BTC-{period}.json" for period in usual + spot]
        + [f"{rows['牛来']['file']}-{period}.json" for period in usual])
    assert rows["BTC"]["charts"] == usual + spot
    assert rows["BTC"]["spot"] == {
        "symbol": "BTC_USDT", "price": 100.5, "open24h": 98.0, "amount24h": 2_000_000}
    assert rows["牛来"]["spot"] is None
    assert rows["GONE"]["charts"] == []
    chart = json.loads((tmp_path / "bars/BTC-4H.json").read_text(encoding="utf-8"))
    plan = json.loads((tmp_path / "BTC.json").read_text(encoding="utf-8"))["periods"]["4H"]
    assert (chart["authority"], chart["stepMs"], len(chart["bars"])) == (False, 4 * HOUR, plan["bars"])
    for index_from_end in (1, 90):
        time_ms, *prices = plan["candles"][-index_from_end]
        assert chart["bars"][-index_from_end][:4] == prices
        assert chart["startMs"] + (len(chart["bars"]) - index_from_end) * 4 * HOUR == time_ms

    kept = runner.load_chart_names(tmp_path)
    again = run(FakeClient(answer), coins, runner.load_state(tmp_path), kept,
                folder=tmp_path / "bars")
    assert (again["due"], again["requests"]) == (0, 0)

    runner.publish(tmp_path, config=CONFIG, coins=coins[:1], regime=None, stored=stored,
                   charts={}, run=again, prices_at_ms=NOW, now_ms=NOW)
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "BTC.json", "bars", "index.json", "market.json"]
    assert sorted(path.name for path in (tmp_path / "bars").iterdir()) == sorted(
        f"BTC-{period}.json" for period in usual + spot)


def test_a_new_strategy_table_answers_again_without_a_request(tmp_path: Path) -> None:
    def answer(symbol, interval, limit, end_ms):
        return series(flat(300), interval)

    coins = [coin("BTC"), replace(coin("NVDAX"), asset_class="stock"), coin("NEW")]
    stored: dict = {}
    charts: dict = {}
    result = run(FakeClient(answer), coins, stored, charts)
    del charts["NEW-4H.json"]
    runner.publish(tmp_path, config=CONFIG, coins=coins, regime=REGIME, stored=stored,
                   charts=charts, run=result, prices_at_ms=NOW, now_ms=NOW)
    before = runner.load_state(tmp_path)
    # Three hundred days are too few for a weekly situation.
    assert {period: plan["fit"]["reason"] for period, plan in before["BTC"].items()} == {
        "1H": "NO_TABLE", "4H": "NO_TABLE", "1D": "NO_TABLE", "1W": "SHORT_HISTORY"}

    shipped = json.loads((ROOT / CONFIG["strategy_fit_table"]).read_text(encoding="utf-8"))
    newer = {**shipped, "version": "next"}
    options = {"config": CONFIG, "coins": coins, "folder": tmp_path / runner.BARS_FOLDER,
               "table": newer}
    after = runner.load_state(tmp_path)
    assert runner.renew_answers(stored=after, **options) == 11
    assert runner.renew_answers(stored=after, **options) == 0
    # The same bars read from Pionex give the same answer.
    fresh: dict = {}
    run(FakeClient(answer), coins, fresh, {}, newer)
    for base, period in (("BTC", "1H"), ("BTC", "4H"), ("BTC", "1D"), ("NVDAX", "4H")):
        renewed = after[base][period]
        for key in ("status", "reason", "bars", "barCloseMs", "checkedCloseMs", "range"):
            assert renewed.get(key) == fresh[base][period].get(key)
        for key in ("reason", "situation", "version"):
            assert renewed["fit"][key] == fresh[base][period]["fit"][key]
    assert after["BTC"]["4H"]["reason"] == "NONE_FITS"
    # What was never compared keeps its reading of the chart. Bars that are not stored wait.
    for base, period in (("BTC", "1W"), ("NVDAX", "4H")):
        assert {**after[base][period], "fit": None} == {**before[base][period], "fit": None}
        assert after[base][period]["fit"] == {**before[base][period]["fit"], "version": "next"}
    assert after["NEW"]["4H"] == before["NEW"]["4H"]


def test_a_missing_chart_file_is_read_again_after_the_due_plans() -> None:
    def answer(symbol, interval, limit, end_ms):
        return series(flat(300), interval)

    coins = [coin("BTC"), coin("ETH")]
    stored: dict = {}
    charts: dict = {}
    run(FakeClient(answer), coins, stored, charts)
    del charts["BTC-4H.json"]
    stored["ETH"]["1H"]["checkedCloseMs"] -= 4 * HOUR
    stored["ETH"]["4H"] = {"status": "NO_DATA", "checkedCloseMs": last_close_ms("4H", NOW)}
    del charts["ETH-4H.json"]
    client = FakeClient(answer, request_limit=1)
    assert run(client, coins, stored, charts)["due"] == 2
    assert client.asked == [("ETH_USDT_PERP", "60M", None)]
    assert "BTC-4H.json" not in charts
    run(FakeClient(answer), coins, stored, charts)
    assert "BTC-4H.json" in charts
    assert "ETH-4H.json" not in charts


def test_charts_grow_back_in_time_and_never_reach_the_frozen_week() -> None:
    first_allowed = int(datetime(2026, 9, 4, tzinfo=UTC).timestamp() * 1000)
    listed = int(datetime(2023, 1, 10, tzinfo=UTC).timestamp() * 1000)
    now = int(datetime(2026, 12, 25, tzinfo=UTC).timestamp() * 1000)
    asked = []

    def answer(symbol, interval, limit, end_ms):
        step = INTERVAL_MS[interval]
        last = ((end_ms or now) // step) * step
        times = [last - at * step for at in reversed(range(limit))]
        if interval != "1D":
            asked.append((interval, times[0]))
        return [Candle(at, 100.0, 101.0, 99.0, 100.0, 1.0) for at in times if at >= listed]

    stored: dict = {}
    charts: dict = {}
    client = FakeClient(answer)
    result = run(client, [coin("BTC")], stored, charts, now=now)
    # The weekly file has read every page there is, so four are left.
    assert result["history"] == {"due": 4, "refreshed": 4, "failed": 0, "leftForNextRun": 0}
    assert all(chart["complete"] for chart in charts.values())
    assert (charts["BTC-15M.json"]["startMs"], len(charts["BTC-15M.json"]["bars"])) == (
        now - 1000 * 900_000, 1000)
    assert charts["BTC-4H.json"]["startMs"] == first_allowed
    assert charts["BTC-1D.json"]["startMs"] == listed
    assert min(start for _, start in asked) >= first_allowed
    # A plan still reads the newest 500 bars, as before.
    assert stored["BTC"]["1D"]["bars"] == 499

    # The next hour adds only new bars and keeps the older ones.
    later = now + 24 * HOUR
    now += 24 * HOUR
    client = FakeClient(answer)
    assert run(client, [coin("BTC")], stored, charts, now=later)["history"]["due"] == 0
    assert charts["BTC-1D.json"]["startMs"] == listed
    assert charts["BTC-4H.json"]["startMs"] == first_allowed
    assert len(charts["BTC-15M.json"]["bars"]) == 1000
    assert {end for *_, end in client.asked} == {None}


def test_spot_charts_read_the_spot_pair_after_everything_else() -> None:
    def answer(symbol, interval, limit, end_ms):
        return series(flat(300), interval)

    stored: dict = {}
    charts: dict = {}
    coins = [coin("ETH", "ETH_USDT"), coin("NEW"),
             replace(coin("OLD", "OLD_USDT"), symbol="OLD_USDT", market="SPOT")]
    client = FakeClient(answer)
    run(client, coins, stored, charts)
    spot = [name for name in charts if "SPOT" in name]
    assert sorted(spot) == [f"ETH-SPOT-{name}.json" for name in ("15M", "1D", "1H", "4H")]
    assert all(charts[name]["source"] == "PIONEX_PUBLIC" for name in spot)
    assert {("ETH_USDT", interval, None) for interval in ("15M", "60M", "4H", "1D")} <= {
        *client.asked}

    # One hour later the short bars are read again, and the longer ones after their next close.
    client = FakeClient(answer, request_limit=0)
    due = run(client, coins, stored, charts, now=NOW + HOUR)["due"]
    assert due == 3 * 2 + 2


def test_stored_bars_behind_a_gap_are_dropped_and_read_again() -> None:
    files = runner.ChartFiles(CONFIG["charts"], {}, None)
    bars = series(flat(20), "4H")
    files.write("BTC", "4H", bars[:8], complete=True)
    files.add_newest("BTC", "4H", bars[10:], complete=False)
    chart = files.read("BTC", "4H")
    assert (chart["startMs"], len(chart["bars"]), chart["complete"]) == (bars[10].time_ms, 10, False)
    files.add_newest("BTC", "4H", bars[15:], complete=False)
    assert len(files.read("BTC", "4H")["bars"]) == 10


def test_request_limit_leaves_the_rest_for_the_next_run(tmp_path: Path) -> None:
    client = FakeClient(lambda *_: series(flat(300)), request_limit=2)
    result = run(client, [coin("BTC")], {})
    assert (result["requests"], result["stoppedBy"]) == (2, "REQUEST_LIMIT")
    assert result["refreshed"] + result["leftForNextRun"] == 5


def test_failed_read_keeps_the_previous_plan() -> None:
    def answer(*_):
        raise OSError("timed out")

    old = {"status": "WAIT", "checkedCloseMs": 0}
    stored = {"BTC": {"1H": old}}
    result = run(FakeClient(answer), [coin("BTC")], stored)
    assert (result["failed"], result["refreshed"]) == (5, 0)
    assert stored == {"BTC": {"1H": old}}


def test_rate_limit_and_repeated_failures_stop_the_run(monkeypatch) -> None:
    from email.message import Message
    from urllib.error import HTTPError

    from crypto_autopilot.exchanges import pionex_public

    def client_after(error: Exception, calls: int) -> runner.PlanClient:
        def urlopen(*_, **__):
            raise error

        monkeypatch.setattr(pionex_public, "urlopen", urlopen)
        client = runner.PlanClient(request_limit=99, failure_limit=3, requests_per_second=1e6)
        for _ in range(calls):
            with pytest.raises(type(error)):
                client.get_klines("BTC_USDT_PERP", "60M")
        return client

    limited = client_after(HTTPError("u", 429, "Too Many Requests", Message(), None), 1)
    assert limited.stopped_by == "RATE_LIMITED"
    with pytest.raises(runner.RunStopped):
        limited.get_klines("BTC_USDT_PERP", "60M")
    assert client_after(OSError("down"), 2).stopped_by is None
    assert client_after(OSError("down"), 3).stopped_by == "PROVIDER_UNAVAILABLE"


def test_unknown_previous_state_starts_from_nothing(tmp_path: Path) -> None:
    assert runner.load_state(tmp_path) == {}
    (tmp_path / "index.json").write_text('{"schema": "other"}', encoding="utf-8")
    assert runner.load_state(tmp_path) == {}
    assert runner.read_regime(None) is None


def test_market_state_comes_from_the_newest_paper_decision_that_holds_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def context(state: str | None) -> dict:
        if state is None:
            return {"status": "ALREADY_USED_TODAY", "last_regime_day": "2026-12-21"}
        return {"status": "READY", "regime": asdict(replace(REGIME, state=state))}

    decisions = {"99": "BROAD_RISK_OFF", "100": "MIXED", "101": None, "102": None}
    read: list[str] = []

    class Ledger:
        def __init__(self, root: Path) -> None: ...

        def list_json_ids(self, kind: str) -> list[str]:
            return list(decisions)

    def committed_report(store: Ledger, slot: str) -> dict:
        read.append(slot)
        return {"market": {"daily_context": context(decisions[slot])}}

    monkeypatch.setattr(runner, "SharedRecordStore", Ledger)
    monkeypatch.setattr(runner, "latest_committed_slot", lambda store, **options: "102")
    monkeypatch.setattr(runner, "committed_report", committed_report)
    assert runner.read_regime(tmp_path) == replace(REGIME, state="MIXED")
    assert read == ["102", "101", "100"]

    decisions = {str(slot): None for slot in range(1000, 1100)} | {"999": "MIXED"}
    read.clear()
    assert runner.read_regime(tmp_path) is None
    assert len(read) == runner.REGIME_LOOKBACK_SLOTS
