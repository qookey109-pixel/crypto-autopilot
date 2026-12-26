from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from crypto_autopilot.models import Candle
from crypto_autopilot.research import account_shadow_v0_1 as shadow
from crypto_autopilot.research.account_replay_v0_1 import AccountRun
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_account_shadow_validation_v0_1 as runner  # noqa: E402

DAY = shadow.DAY_MS
CONTRACT = json.loads((ROOT / shadow.CONTRACT).read_text(encoding="utf-8"))
PLAN_PATH = "config/hedged_funding_forward_plan_v0_1.json"
PLAN = json.loads((ROOT / PLAN_PATH).read_text(encoding="utf-8"))
START = utc_ms("2027-07-04T00:00:00Z")
COINS = {f"C{n}": 10.0 - n for n in range(12)}


def replay(daily=0.001, stress=0.0005, trimmed=0.0005, trades=40.0, asked=None):
    def run(start: int, end: int, cost: str, without: frozenset[str]) -> AccountRun:
        assert (start, end) == (START, START + 60 * DAY)
        if asked is not None:
            asked.append((cost, without))
        value = trimmed if without else stress if cost == "stress" else daily
        # Two different days, because a Sharpe ratio needs some movement.
        return AccountRun((value * 2, 0.0) * 30, trades, COINS)
    return run


def test_the_account_is_judged_and_not_each_coin() -> None:
    asked: list = []
    found = shadow.judge(replay(asked=asked), START, START + 60 * DAY, CONTRACT)
    assert min(COINS.values()) < 0 and found["state"] == shadow.PASSED
    assert found["best_coins"] == ["C0", "C1", "C2", "C3", "C4"]
    assert asked == [("base", frozenset()), ("stress", frozenset()),
                     ("base", frozenset(found["best_coins"]))]


@pytest.mark.parametrize(("changes", "state"), [
    ({"daily": -0.001}, shadow.NOT_PASSED),
    ({"stress": -0.0001}, shadow.NOT_PASSED),
    ({"trimmed": -0.0001}, shadow.NOT_PASSED),
    ({"trimmed": 0.0}, shadow.NOT_PASSED),
    ({"trades": 4.9}, shadow.NOT_ENOUGH_TRADES),
    ({"trades": 4.9, "stress": -0.0001}, shadow.NOT_PASSED),
    ({"trades": 0.0, "daily": 0.0, "stress": 0.0, "trimmed": 0.0}, shadow.NOT_ENOUGH_TRADES),
    ({"trades": 5.0}, shadow.PASSED),
])
def test_each_threshold_decides(changes: dict, state: str) -> None:
    assert shadow.judge(replay(**changes), START, START + 60 * DAY, CONTRACT)["state"] == state


def test_the_thresholds_are_those_of_the_rule_for_single_coins() -> None:
    old = json.loads((ROOT / CONTRACT["single_coin_contract"]).read_text(encoding="utf-8"))
    for name in ("minimum_annualized_sharpe", "return_after_stress_costs_must_be_positive",
                 "periods_per_year", "minimum_trades_per_year"):
        assert CONTRACT["decision"][name] == old["decision"][name]
    assert old["decision"]["every_symbol_must_pass"] is True
    assert CONTRACT["clock"]["window_days"] == old["clock"]["window_days"] == 60
    receipt = json.loads((ROOT / CONTRACT["authority_receipt"]).read_text(encoding="utf-8"))
    assert receipt["contract"] == shadow.CONTRACT
    assert shadow.load_registered(runner._load(shadow.REGISTRY), ROOT) == []


def test_nothing_is_read_before_the_window_is_over() -> None:
    entry = {"strategy_id": "x", "name": "X", "sha256": {}}
    seen = []

    def build(client, plan):
        seen.append((plan["data"]["start_utc"], plan["data"]["end_exclusive_utc"]))
        return replay()

    def run(now: int) -> dict:
        return shadow.evaluate(entry, PLAN, START - 5 * 3_600_000, now_ms=now, contract=CONTRACT,
                               client=None, replays={"x": build})

    early = run(START + 60 * DAY + 5 * 3_600_000)
    assert early["state"] == shadow.COLLECTING and early["result"] is None and not seen
    assert early["window"] == {"start_ms": START, "end_ms": START + 60 * DAY, "days_observed": 60}
    assert run(START - 1)["window"]["days_observed"] == 0
    assert run(START + 60 * DAY + 6 * 3_600_000)["state"] == shadow.PASSED
    assert seen == [("2027-03-06T00:00:00Z", "2027-09-02T00:00:00Z")]
    first = shadow.plan_for_window(PLAN, utc_ms("2026-10-01T00:00:00Z"), START, CONTRACT)
    assert first["data"]["start_utc"] == "2026-09-04T00:00:00Z"  # Never the sealed week.


def registered(root: Path) -> dict:
    """A copy of the bound files with a research receipt that qualified."""

    paths = [shadow.CONTRACT, PLAN_PATH, *PLAN["frozen_code_sha256"],
             "src/crypto_autopilot/research/hedged_funding_account_v0_1.py"]
    for path in paths:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes((ROOT / path).read_bytes())
    receipt = "research/receipts/done.json"
    (root / receipt).parent.mkdir(parents=True)
    (root / receipt).write_text(json.dumps(
        {"plan": PLAN_PATH, "result": {"outcome": "SHADOW_WITH_BOTH_LEGS"}}), encoding="utf-8")
    return {"strategy_id": "hedged-funding", "name": "資金費率對沖", "plan": PLAN_PATH,
            "sha256": {path: shadow.file_sha256(root / path) for path in paths},
            "research_receipt": {"path": receipt, "sha256": shadow.file_sha256(root / receipt)}}


def test_a_registration_binds_code_plan_and_result(tmp_path: Path) -> None:
    entry = registered(tmp_path)

    def load(item: dict) -> list:
        return shadow.load_registered(
            {"schema": shadow.REGISTRY_SCHEMA, "strategies": [item]}, tmp_path)

    assert load(entry)[0][1] == PLAN
    with pytest.raises(shadow.ShadowRejected, match="REPLAY_MISSING"):
        load({**entry, "strategy_id": "other"})
    less = copy.deepcopy(entry)
    less["sha256"].pop(shadow.CONTRACT)
    with pytest.raises(shadow.ShadowRejected, match="INCOMPLETE"):
        load(less)
    receipt = tmp_path / entry["research_receipt"]["path"]
    receipt.write_text(json.dumps({"plan": PLAN_PATH, "result": {"outcome": "REJECT"}}),
                       encoding="utf-8")
    with pytest.raises(shadow.ShadowRejected, match="NOT_QUALIFIED"):
        load({**entry, "research_receipt": {**entry["research_receipt"],
                                            "sha256": shadow.file_sha256(receipt)}})
    with (tmp_path / PLAN_PATH).open("a", encoding="utf-8") as file:
        file.write("\n")
    with pytest.raises(shadow.ShadowRejected, match="CHANGED_AFTER_REGISTRATION"):
        load(entry)


class Client:
    """Pionex with steady prices and a funding payment that half of the coins pay."""

    def __init__(self, rate: float) -> None:
        self.rate = rate

    def get_klines(self, symbol, interval, *, limit, end_time_ms):
        step = 4 * 3_600_000
        last = end_time_ms // step
        rows = []
        for i in range(max(last - limit + 1, utc_ms("2027-03-01T00:00:00Z") // step), last + 1):
            price = 100 + i % 2
            rows.append(Candle(i * step, price, 101.5, 99.5, 101 - i % 2, 1e6))
        return rows

    def get_funding_rates(self, symbol, *, limit, end_time_ms):
        step = 8 * 3_600_000
        last = end_time_ms // step
        pays = PLAN["data"]["symbols"].index(symbol) % 2
        return [SimpleNamespace(funding_time_ms=i * step, funding_rate=self.rate * pays)
                for i in range(max(last - limit + 1, utc_ms("2027-03-01T00:00:00Z") // step),
                               last + 1)]


@pytest.mark.parametrize(("rate", "state"), [
    (0.0008, shadow.PASSED), (0.0, shadow.NOT_ENOUGH_TRADES)])
def test_a_strategy_with_two_legs_runs_from_the_data_to_the_state(rate: float, state: str) -> None:
    plan = {**PLAN, "data": {**PLAN["data"], "symbols": PLAN["data"]["symbols"][:24]}}
    entry = {"strategy_id": "hedged-funding", "name": "x", "sha256": {}}
    report = shadow.evaluate(entry, plan, START - 1, now_ms=START + 61 * DAY, contract=CONTRACT,
                             client=Client(rate))
    assert report["state"] == state, report
    if rate:
        assert report["result"]["coins_traded"] == 10 and report["result"]["trades"] >= 10
        assert report["result"]["return_pct"] > report["result"]["stress_return_pct"] > 0


def test_the_registration_time_is_when_main_first_held_the_entry(tmp_path: Path) -> None:
    def git(*arguments: str, at: str = "2027-07-01T00:00:00Z") -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        *arguments], cwd=tmp_path, check=True, capture_output=True,
                       env={"PATH": "/usr/bin:/bin", "GIT_COMMITTER_DATE": at,
                            "GIT_AUTHOR_DATE": at})

    git("init", "-q")
    path = tmp_path / shadow.REGISTRY
    path.parent.mkdir()
    entry = {"strategy_id": "a"}
    for at, rows in (("2027-07-01T00:00:00Z", []), ("2027-07-03T05:00:00Z", [entry]),
                     ("2027-07-09T00:00:00Z", [entry, {"strategy_id": "b"}])):
        path.write_text(json.dumps({"strategies": rows}), encoding="utf-8")
        git("add", ".")
        git("commit", "-qm", "x", at=at)
    assert runner.registered_ms(entry, tmp_path) == utc_ms("2027-07-03T05:00:00Z")
    with pytest.raises(RuntimeError, match="not on main"):
        runner.registered_ms({"strategy_id": "c"}, tmp_path)


def test_the_check_follows_a_workflow_that_has_a_schedule() -> None:
    folder = ROOT / ".github/workflows"
    text = (folder / "account-shadow-validation-v0-1.yml").read_text(encoding="utf-8")
    source = (folder / "resource-hub-supply-chain-v0-2.yml").read_text(encoding="utf-8")
    assert f'workflows: ["{source.splitlines()[0].removeprefix("name: ")}"]' in text
    assert "- cron: " in source and "secrets." not in text
