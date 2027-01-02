from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import numpy as np
import pytest

from crypto_autopilot.lineage import sha256_bytes
from crypto_autopilot.models import Candle
from crypto_autopilot.research import analyst_seven_model_v0_1 as model
from crypto_autopilot.research import analyst_seven_plays_v0_1  # noqa: F401 - adds its methods
from crypto_autopilot.research import analyst_seven_v0_1 as seven
from crypto_autopilot.research import research_traders_v0_1 as traders
from crypto_autopilot.research.trend_family_evaluation_v0_1 import utc_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

FIRST, STEP, DAY, COST = utc_ms("2026-03-01T00:00:00Z"), seven.STEP_MS, seven.DAY_MS, 0.001
RULES = {"distance": 0.5, "stop_ranges": 2.0, "hold_bars": 4, "largest_coins": 2,
         "minimum_expected_r": 0.0, "minimum_lean": 0.1, "minimum_net_reward": 0.0}


def walk(seed: int, count: int, volume: float = 1e9) -> np.ndarray:
    """Made-up candles."""
    draw, price, rows = random.Random(seed), 100.0, []
    for _ in range(count):
        opened = price * (1 + draw.gauss(0, 0.0005))
        price = opened * (1 + draw.gauss(0, 0.004))
        high = max(opened, price) * (1 + abs(draw.gauss(0, 0.002)))
        low = min(opened, price) * (1 - abs(draw.gauss(0, 0.002)))
        rows.append((opened, high, low, price, volume * draw.uniform(0.5, 2)))
    return np.array(rows)


def coin(bars: np.ndarray, name: str = "X") -> seven.Coin:
    candles = tuple(Candle(FIRST + i * STEP, *map(float, row)) for i, row in enumerate(bars))
    return seven.Coin(name, traders.RunningSeries(name, candles, ()), 1e-9, 10**15)


def leaf(value: float) -> dict:
    return {"signal": [0], "threshold": [0.0], "left": [-1], "right": [-1], "value": [value]}


@pytest.fixture
def stored(tmp_path, monkeypatch):
    """Write models that always say the same, and give the rules that name them."""
    monkeypatch.setattr(model, "ROOT", tmp_path)

    def write(*trainings: tuple[str, str, dict[str, float]], **changes) -> dict:
        content = json.dumps({"signals": list(model.SIGNALS), "trainings": [
            {"train_end_exclusive_utc": end, "use_from_utc": start,
             "forests": {name: [leaf(says.get(name, 0.0))] for name in model.TARGETS}}
            for end, start, says in trainings]}).encode()
        (tmp_path / "model.json").write_bytes(content)
        return {**RULES, "model": "model.json", "model_sha256": sha256_bytes(content), **changes}
    return write


OLD = ("2025-08-01T00:00:00Z", "2025-09-01T00:00:00Z")


def test_a_signal_depends_only_on_closed_and_recent_candles() -> None:
    bars = walk(1, 600)
    whole = model.signals(bars)
    assert whole.shape == (600, len(model.SIGNALS)) and np.isfinite(whole).all()
    # Later candles change nothing, and neither does where the history begins.
    assert np.array_equal(model.signals(bars[:400]), whole[:400])
    late = model.signals(bars[200:])[model.MEMORY_BARS + 64:]
    assert np.allclose(late, whole[200 + model.MEMORY_BARS + 64:], atol=1e-4)
    # The price level does not matter.
    assert np.allclose(model.signals(bars * [3, 3, 3, 3, 1]), whole, atol=1e-3)


@pytest.mark.parametrize("side", (1, -1))
def test_training_counts_an_order_as_the_account_does(side: int) -> None:
    bars = walk(2, 900)
    told, unit, item = model.results(bars, side, RULES, COST), model.usual_range(bars), coin(bars)
    analyst = model.ModelOrders(RULES, COST)
    reasons = set()
    for i in range(200, 880, 3):
        at, close = FIRST + (i + 1) * STEP, side * bars[i, 3]
        plan = analyst.place(item, side, at, close - 0.5 * unit[i], close + 0.5 * unit[i], unit[i], 0)
        book = seven.Account(analyst, {"X": item}, {
            "minimum_order_usd": 0, "share_of_bar_volume": 1, "daily_loss": 1, "maximum_plans": 9,
            "risk_per_plan": 0.005, "risk_of_all_plans": 1, "money_per_plan": 1,
            "money_of_all_plans": 1}, {"X": [1e-9, 0, 1e12, 0]}, 10_000.0)
        for later in range(8):
            book.step(at + later * STEP, [plan] if not later else [])
        assert not book.held and not book.orders
        earned = book.closed[0]["r"] if book.closed else 0.0
        assert earned == pytest.approx(told[i], abs=0.0051)
        reasons |= {trade["exitReason"] for trade in book.closed}
    assert reasons >= {"stop", "target", "max_holding_time"}
    assert np.isnan(told[-6:]).all() and not np.isnan(told[:-6]).any()


def test_an_order_waits_for_one_candle_where_a_profit_is_expected(stored) -> None:
    item = coin(walk(3, 96 * 70))
    start = FIRST + 61 * DAY

    def orders(**says: float) -> list[seven.Plan]:
        analyst = model.ModelOrders(stored((*OLD, says)), COST)
        analyst.see({"X": item})
        return list(analyst.plans(item, start))
    assert orders(buy=-0.1, sell=-0.1) == [] == orders()
    buys = orders(buy=0.2, sell=0.1)
    assert {plan.side for plan in buys} == {1} and {plan.side for plan in orders(sell=0.1)} == {-1}
    assert [plan.at_ms for plan in buys] == list(range(start, item.end, STEP))
    plan, close = buys[0], item.candles[item.index(start) - 1].close
    unit = (close - plan.limit) / 0.5
    assert plan.parts[0].stop == pytest.approx(plan.limit - 2 * unit)
    assert plan.parts[0].target == pytest.approx(close + 0.5 * unit)
    assert plan.expires_ms == start + STEP and plan.leaves_ms == start + 5 * STEP


def test_only_a_model_that_ended_before_may_decide(stored) -> None:
    item = coin(walk(3, 96 * 70))
    rules = stored((*OLD, {"buy": 0.1}), ("2026-04-01T00:00:00Z", "2026-05-02T00:00:00Z", {"sell": 0.1}))
    analyst = model.ModelOrders(rules, COST)
    analyst.see({"X": item})
    sides = {(plan.at_ms >= utc_ms("2026-05-02T00:00:00Z"), plan.side)
             for plan in analyst.plans(item, FIRST + 31 * DAY)}
    assert sides == {(False, 1), (True, -1)}
    late = stored(("2027-01-01T00:00:00Z", "2027-02-01T00:00:00Z", {"buy": 1.0}))
    analyst = model.ModelOrders(late, COST)
    analyst.see({"X": item})
    assert list(analyst.plans(item, FIRST + 31 * DAY)) == []
    with pytest.raises(ValueError, match="own training time"):
        model.load_models("model.json", stored(
            ("2026-05-01T00:00:00Z", "2026-04-01T00:00:00Z", {}))["model_sha256"])
    with pytest.raises(ValueError, match="differs"):
        model.load_models("model.json", "other")


def test_only_the_largest_coins_of_the_month_trade(stored) -> None:
    market = {name: coin(walk(seed, 96 * 70, volume), name)
              for seed, (name, volume) in enumerate((("A", 1e6), ("B", 9e6), ("C", 5e6)))}
    analyst = model.ModelOrders(stored((*OLD, {"buy": 0.1})), COST)
    analyst.see(market)
    assert {name for name, item in market.items()
            if list(analyst.plans(item, FIRST + 31 * DAY))} == {"B", "C"}


def test_the_second_method_waits_at_the_predicted_edge(stored) -> None:
    item = coin(walk(3, 96 * 70))

    def orders(high: float, low: float, **changes) -> list[seven.Plan]:
        analyst = model.EdgeOrders(stored((*OLD, {"high": high, "low": low}), **changes), COST)
        analyst.see({"X": item})
        return list(analyst.plans(item, FIRST + 61 * DAY))
    up, close = orders(1.0, -0.4)[0], item.candles[61 * 96 - 1].close
    assert up.side == 1 and up.limit < close < up.parts[0].target
    assert (up.parts[0].target - close) / (close - up.limit) == pytest.approx(2.5, rel=1e-3)
    down = orders(0.4, -1.0)[0]
    assert down.side == -1 and down.parts[0].target < close < down.limit
    assert orders(0.5, -0.5) == [] and orders(1.0, -0.4, minimum_net_reward=5) == []


def test_a_new_order_may_follow_at_once_only_for_this_analyst(stored) -> None:
    rules = stored((*OLD, {"buy": 0.1}))
    book = seven.KINDS["PLAYBOOK"]({"plays": [{"name": "a", "kind": "MODEL_ORDERS", "rules": rules}]}, COST)
    assert book.renews and not seven.KINDS["PLAYBOOK"]({"plays": []}, COST).renews
    bars = walk(3, 96 * 70)
    bars[61 * 96:, 1:3] = bars[61 * 96:, 3:4]  # No candle reaches an order any more.
    bars[61 * 96:, 0] = bars[61 * 96:, 3]
    item = coin(bars)
    book.see({"X": item})
    plans = {plan.at_ms: plan for plan in book.plans(item, FIRST + 61 * DAY)}
    limits = {"minimum_order_usd": 0, "share_of_bar_volume": 1, "daily_loss": 1, "maximum_plans": 9,
              "risk_per_plan": 0.005, "risk_of_all_plans": 1, "money_per_plan": 1, "money_of_all_plans": 1}
    account = seven.Account(book, {"X": item}, limits, {"X": [1e-9, 0, 1e12, 0]}, 10_000.0)
    for i in range(4):
        at = FIRST + 61 * DAY + i * STEP
        account.step(at, [plans[at]] if at in plans else [])
    assert account.placed == 4


def test_stored_trees_repeat_the_trained_ones() -> None:
    lightgbm = pytest.importorskip("lightgbm")
    import train_analyst_seven_model_v0_1 as trainer
    config = json.loads((ROOT / trainer.CONFIG).read_text(encoding="utf-8"))
    assert config["lightgbm"] == lightgbm.__version__
    draw = np.random.default_rng(1)
    x = draw.normal(size=(5_000, len(model.SIGNALS))).astype(np.float32)
    y = np.where(x[:, 2] > 0.3, 1.0, -1.0) + x[:, 5]
    trees = trainer.fit(x, y, {**config["trees"], "min_data_in_leaf": 20, "num_iterations": 20})
    assert np.corrcoef(model.Forest.of(trees).predict(x), y)[0, 1] > 0.8
    # Nothing to split on gives one value for all.
    assert np.ptp(model.Forest.of(trainer.fit(x[:100], y[:100], config["trees"])).predict(x)) == 0
