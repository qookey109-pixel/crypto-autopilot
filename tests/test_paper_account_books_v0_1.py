from __future__ import annotations

import copy
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from test_account_shadow_v0_1 import PLAN, Client, registered

from crypto_autopilot.paper import account_books_v0_1 as books
from crypto_autopilot.paper.account_risk_v0_1 import load_account_risk_policy
from crypto_autopilot.research import account_shadow_v0_1 as shadow
from crypto_autopilot.research import hedged_funding_account_v0_1 as hedged_account
from crypto_autopilot.research.account_replay_v0_1 import AccountRun, Leg, Position
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_paper_books_projection as projection  # noqa: E402
import promote_account_shadow_v0_1 as promotion  # noqa: E402
import run_paper_account_books_v0_1 as runner  # noqa: E402

DAY = books.DAY_MS
START = utc_ms("2027-09-28T00:00:00Z")
QUARTER = utc_ms("2027-10-01T00:00:00Z")
POLICY = load_account_risk_policy(ROOT)
CONFIG = json.loads((ROOT / books.CONFIG).read_text(encoding="utf-8"))
CONTRACT = json.loads((ROOT / shadow.CONTRACT).read_text(encoding="utf-8"))
ENTRY = {"strategy_id": "x", "name": "Two legs", "sha256": {}}


def replay(daily: dict[int, float] | None = None, size: float = 0.25):
    """Long spot and short perpetual in A all the time, and B for the first day only."""

    def run(start: int, end: int, cost: str, without: frozenset[str]) -> AccountRun:
        assert cost == "base" and not without
        returns = tuple((daily or {}).get(day, 0.01) for day in range(start, end, DAY))
        legs = (Leg("SPOT", "LONG", size), Leg("PERP", "SHORT", size))
        return AccountRun(returns, 2, {}, (
            Position("A_USDT_PERP", legs, start, None, 0.004),
            Position("A_USDT_PERP", legs, start, None, 0.001),
            Position("B_USDT_PERP", (Leg("PERP", "SHORT", 0.1),), start, start + DAY, -0.002)))
    return run


def days_of(run, count: int) -> list[dict]:
    days: list[dict] = []
    for _ in range(count):
        days.append(books.next_day(run, days, start_ms=START, capital=10_000, policy=POLICY))
    return days


def test_a_book_holds_two_legs_and_starts_its_slots_again_each_quarter() -> None:
    days = days_of(replay(), 5)
    assert [row["equity_usd"] for row in days] == [
        pytest.approx(10_000 * 1.01 ** n, abs=0.001) for n in range(1, 6)]
    assert days[0]["holdings"] == [{
        "symbol": "A_USDT_PERP", "entered_ms": START, "net_pnl_usd": 50.0,
        "legs": [{"market": "PERP", "side": "SHORT", "notional_usd": 5000.0},
                 {"market": "SPOT", "side": "LONG", "notional_usd": 5000.0}]}]
    assert days[0]["gross_exposure_usd"] == 10_000
    assert [row["symbol"] for row in days[1]["closed"]] == ["B_USDT_PERP"]
    assert days[2]["closed"] == []
    # The fourth day opens a quarter. It starts with the money of the third.
    assert START + 3 * DAY == QUARTER
    assert [row["reason"] for row in days[3]["closed"]] == ["new_quarter"]
    assert days[3]["holdings"][0]["entered_ms"] == QUARTER
    assert days[3]["holdings"][0]["net_pnl_usd"] == pytest.approx(0.005 * days[2]["equity_usd"])


def test_a_loss_beyond_the_line_keeps_the_book_as_shipped() -> None:
    days = days_of(replay({START + DAY: -0.12}), 2)
    assert [row["state"] for row in days] == [books.ACTIVE] * 2 and days[1]["holdings"]


def test_a_policy_that_stops_closes_the_whole_book(monkeypatch) -> None:
    monkeypatch.setitem(globals(), "POLICY", replace(POLICY, stops_at_drawdown_limit=True))
    days = days_of(replay({START + DAY: -0.12}), 2)
    assert days[0]["state"] == books.ACTIVE and days[1]["state"] == books.STOPPED
    assert days[1]["holdings"] == [] and days[1]["gross_exposure_usd"] == 0
    assert days[1]["closed"][-1]["reason"] == "drawdown_limit"
    assert days_of(replay({START: -0.09}), 1)[0]["state"] == books.ACTIVE
    assert days_of(replay({START: -0.1}), 1)[0]["state"] == books.STOPPED


def test_the_exposure_limits_of_the_shared_account_apply() -> None:
    # One coin of 0.8 in two settings with two legs is 3.2 times the money.
    with pytest.raises(books.BookError, match="EXPOSURE"):
        days_of(replay(size=0.8), 1)
    with pytest.raises(books.BookError, match="EXPOSURE"):
        days_of(replay(size=0.4), 1)  # 1.6 times the money in one coin.


def test_the_frozen_strategy_gives_the_same_days_late_or_on_time() -> None:
    plan = {**PLAN, "data": {**PLAN["data"], "symbols": PLAN["data"]["symbols"][:24]}}
    start = utc_ms("2027-07-04T00:00:00Z")

    def account(last: int):
        return hedged_account.load(Client(0.0008), shadow.plan_for_window(
            plan, books.quarter_start(start), last, CONTRACT))

    late: list[dict] = []
    replay_late = account(start + 12 * DAY)
    for _ in range(12):
        late.append(books.next_day(replay_late, late, start_ms=start, capital=1e4, policy=POLICY))
    on_time = books.next_day(account(start + 10 * DAY), late[:9], start_ms=start, capital=1e4,
                             policy=POLICY)
    assert on_time == late[9]
    run = replay_late(start, start + 12 * DAY, "base", frozenset())
    assert run.positions and {leg.side for p in run.positions for leg in p.legs} == {
        "LONG", "SHORT"}
    # The positions explain the whole result of the account.
    total = 1.0
    for value in run.daily_returns:
        total *= 1 + value
    assert sum(p.net for p in run.positions) == pytest.approx(total - 1, abs=1e-4)
    assert late[-1]["equity_usd"] > 1e4 and late[-1]["holdings"]


def passed(root: Path) -> dict:
    """A repository copy with one registration and the report of its passed window."""

    entry = registered(root)
    for path, schema in ((shadow.REGISTRY, shadow.REGISTRY_SCHEMA), (books.CONFIG, books.SCHEMA)):
        original = json.loads((ROOT / path).read_text(encoding="utf-8"))
        original["strategies"] = [entry] if path == shadow.REGISTRY else []
        assert original["schema"] == schema
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(json.dumps(original), encoding="utf-8")
    item = shadow.with_id({
        "strategy_id": entry["strategy_id"], "name": entry["name"], "sha256": entry["sha256"],
        "state": shadow.PASSED, "window": {"days_observed": 60},
        "result": {"trades": 41.0, "coins_traded": 12, "return_pct": 1.5, "stress_return_pct": 0.9,
                   "daily_drawdown_pct": 0.4, "return_without_best_coins_pct": 0.3}})
    return {"run": {"run_id": "7"}, "strategies": [item]}


def test_a_passed_strategy_moves_to_its_book(tmp_path: Path) -> None:
    report = passed(tmp_path)
    promoted = books.promote(tmp_path, report, day="2027-09-07")
    config = json.loads((tmp_path / books.CONFIG).read_text(encoding="utf-8"))
    assert config["strategies"] == promoted and len(promoted) == 1
    assert json.loads((tmp_path / shadow.REGISTRY).read_text())["strategies"] == []
    assert books.load_books(config, tmp_path)[0][0] == promoted[0]
    text = promotion.describe(report)
    assert "+1.50%" in text and "虛擬資金" in text
    # The threshold file may get a new version later. The code of the strategy may not.
    with (tmp_path / shadow.CONTRACT).open("a", encoding="utf-8") as file:
        file.write("\n")
    books.load_books(config, tmp_path)
    source = tmp_path / "src/crypto_autopilot/research/hedged_funding_account_v0_1.py"
    source.write_text("# changed", encoding="utf-8")
    with pytest.raises(shadow.ShadowRejected):
        books.load_books(config, tmp_path)


@pytest.mark.parametrize("change", ["state", "edited", "other_code", "receipt"])
def test_a_book_needs_the_receipt_of_a_passed_window(tmp_path: Path, change: str) -> None:
    report = passed(tmp_path)
    item = report["strategies"][0]
    before = (tmp_path / books.CONFIG).read_bytes()
    if change == "receipt":
        books.promote(tmp_path, report, day="2027-09-07")
        config = json.loads((tmp_path / books.CONFIG).read_text(encoding="utf-8"))
        path = tmp_path / config["strategies"][0]["shadow_receipt"]["path"]
        path.write_text(path.read_text().replace("41.0", "42.0"), encoding="utf-8")
        with pytest.raises(ValueError):
            books.load_books(config, tmp_path)
        return
    if change == "state":
        report["strategies"][0] = shadow.with_id({**item, "state": shadow.NOT_PASSED})
        assert books.promote(tmp_path, report, day="2027-09-07") == []
    else:
        if change == "edited":
            item["result"]["return_pct"] = 99.0
        else:
            report["strategies"][0] = shadow.with_id({**item, "sha256": {"a": "b"}})
        with pytest.raises(books.BookError):
            books.promote(tmp_path, report, day="2027-09-07")
    assert (tmp_path / books.CONFIG).read_bytes() == before


def record(tmp_path: Path, remote: Path, name: str, now: int, run=None) -> list[dict]:
    entry = copy.deepcopy(ENTRY)
    return runner.run(
        CONFIG, [(entry, PLAN), ({**entry, "strategy_id": "broken"}, PLAN)], str(remote),
        tmp_path / name, now_ms=now, client=None, policy=POLICY, contract=CONTRACT,
        provenance={"main_sha": "0" * 40, "github_run_id": "1"},
        started=lambda _: START - 1, replays={"x": lambda client, plan: run or replay()})


def test_the_branch_gains_each_day_once_and_the_site_can_read_it(
        tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setitem(globals(), "POLICY", replace(POLICY, stops_at_drawdown_limit=True))
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    hour = 3_600_000
    assert record(tmp_path, remote, "a", START + DAY + hour - 1)[0]["added"] == []
    first = record(tmp_path, remote, "b", START + 2 * DAY + hour)
    assert first[0]["added"] == ["2027-09-28", "2027-09-29"]
    assert first[1]["state"] == "FAILED"  # It does not stop the other book.
    assert record(tmp_path, remote, "c", START + 2 * DAY + 5 * hour)[0]["added"] == []
    later = record(tmp_path, remote, "d", START + 4 * DAY + hour,
                   replay({QUARTER: -0.5}))
    assert later[0]["added"] == ["2027-09-30", "2027-10-01"]
    assert later[0]["state"] == books.STOPPED
    assert record(tmp_path, remote, "e", START + 9 * DAY)[0]["added"] == []

    view = projection.build(tmp_path / "e", CONFIG)
    book, = view["books"]
    assert view["unverified"] == [] and len(book["days"]) == 4
    assert book["state"] == books.STOPPED and book["maxDrawdownPct"] == pytest.approx(50)
    assert book["closed"][0]["coin"] == "A"
    stored = next((tmp_path / "e").glob("x-*/2027-09-29.json"))
    stored.unlink()
    broken = projection.build(tmp_path / "e", CONFIG)
    assert broken["books"] == [] and len(broken["unverified"]) == 1
    assert projection.build(None, CONFIG)["books"] == []


def test_the_scope_is_virtual_and_the_shared_account_is_unchanged() -> None:
    assert CONFIG["authority"]["real_money_order_authorized"] is False
    assert CONFIG["monthly_budget_usd"] == 0
    receipt = json.loads((ROOT / CONFIG["authority_receipt"]).read_text(encoding="utf-8"))
    assert receipt["config"] == books.CONFIG and receipt["monthly_budget_usd"] == 0
    assert all((ROOT / path).is_file() for path in receipt["carries_out"])
    assert (ROOT / CONTRACT["promotion_receipt"]).is_file()
    books.load_books(CONFIG, ROOT)
    text = (ROOT / ".github/workflows/account-shadow-validation-v0-1.yml").read_text()
    pages = (ROOT / ".github/workflows/dashboard-github-pages.yml").read_text()
    assert "secrets." not in text and "r2" not in text.lower()
    assert f"refs/heads/{CONFIG['branch']}" in pages
