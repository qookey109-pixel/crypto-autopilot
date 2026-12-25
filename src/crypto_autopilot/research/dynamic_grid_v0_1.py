"""A grid that starts again whenever the price leaves it, compared with simply holding the coins.

A grid sells a little at each line above the start price and buys a little at each line below.
A published study restarts it at every break: above the top with the whole capital, below the
bottom with the earlier profits, while the old grid keeps its coins. The strategy report of this
project names it as a control, because Pionex offers grids to everyone. This plan runs it once
on Bitcoin and Ether. It can never qualify a strategy by itself.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import product
from typing import Any

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.coin_rotation_v0_1 import payment_times
from crypto_autopilot.research.daily_breakout_earlier_years_v0_1 import _sharpe
from crypto_autopilot.strategy_edge_validation import (
    policy_from_dict,
    stationary_bootstrap_mean_test,
)

DAY_MS = panel.DAY_MS
BAR_MS = 15 * 60_000


class DynamicGridError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Setting:
    setting_id: str
    line_distance: float
    lines_each_side: int


def settings(proposal: Mapping[str, Any]) -> tuple[Setting, ...]:
    grid, names = proposal["strategy"]["parameters"], ("line_distance", "lines_each_side")
    if set(grid) != set(names):
        raise DynamicGridError("the settings differ from the plan")
    found = []
    for values in product(*(grid[name] for name in names)):
        parameters = dict(zip(names, values))
        digest = sha256_json({"family": "dynamic_grid", "parameters": parameters})
        found.append(Setting(f"dg-{digest[:12]}", **parameters))
    if len(found) != proposal["strategy"]["settings"]:
        raise DynamicGridError("the settings differ from the plan")
    return tuple(found)


class Grid:
    """Lines around a start price, each the same percentage from the next.

    `at` is the line that was touched last. Only the lines next to it are active, so a price
    that shakes around one line trades once.
    """

    __slots__ = ("lines", "at", "money", "cash", "coins")

    def __init__(self, price: float, money: float, setting: Setting):
        half = setting.lines_each_side
        self.lines = [price * (1 + setting.line_distance) ** j for j in range(-half, half + 1)]
        self.at, self.money, self.cash, self.coins = half, money, money, 0.0


class Account:
    """The grids of one coin and the profits that no grid uses."""

    def __init__(self, price: float, setting: Setting, cost: Mapping[str, float], smallest: float):
        self.setting, self.smallest = setting, smallest
        self.fee, self.slippage = float(cost["fee"]) / 10_000, float(cost["slippage"]) / 10_000
        self.traded = self.funding = self.wallet = 0.0
        self.grids: list[Grid] = []
        self.finished = self.fell_out = 0
        self.start(price, 1.0)

    def start(self, price: float, money: float) -> None:
        grid = Grid(price, money, self.setting)
        self.buy(grid, price, money / 2)
        self.grids.append(grid)
        self.look()

    def buy(self, grid: Grid, price: float, money: float) -> None:
        value = money / (1 + self.fee + self.slippage)
        grid.cash -= money
        grid.coins += value / price
        self.traded += value

    def sell(self, grid: Grid, price: float, coins: float) -> None:
        grid.coins -= coins
        grid.cash += coins * price * (1 - self.fee - self.slippage)
        self.traded += coins * price

    def look(self) -> None:
        """The nearest line above and below that would trade."""

        self.above = min(g.lines[g.at + 1] for g in self.grids)
        self.below = max((g.lines[g.at - 1] for g in self.grids if g.at), default=0.0)

    def move(self, price: float) -> None:
        """The price goes to `price` in one direction. Orders are filled at their lines."""

        while price >= self.above:
            line = self.above
            for grid in [g for g in self.grids if g.lines[g.at + 1] <= line]:
                grid.at += 1
                left = len(grid.lines) - grid.at
                self.sell(grid, line, grid.coins if left == 1 else grid.coins / left)
                if left == 1:  # The top. The capital starts again here and the profit is kept.
                    self.finished += 1
                    self.grids.remove(grid)
                    again = min(grid.cash, grid.money)
                    self.wallet += grid.cash - again
                    self.start(line, again)
            self.look()
        while price <= self.below:
            line = self.below
            for grid in [g for g in self.grids if g.at and g.lines[g.at - 1] >= line]:
                grid.at -= 1
                self.buy(grid, line, grid.cash / (grid.at + 1))
                if not grid.at:  # The bottom. It keeps its coins and waits for its next line up.
                    self.fell_out += 1
                    if self.wallet >= self.smallest:
                        money, self.wallet = self.wallet, 0.0
                        self.start(line, money)
            self.look()

    def coins(self) -> float:
        return sum(g.coins for g in self.grids)

    def pay(self, rate: float, price: float) -> None:
        """Pay the funding from the profits. When they are used up, sell a part of the coins."""

        held = self.coins() * price
        self.wallet -= held * rate
        self.funding -= held * rate
        if self.wallet < 0:  # Nothing is ever borrowed.
            sold = -self.wallet / (1 - self.fee - self.slippage)
            for grid in self.grids:
                grid.coins *= 1 - sold / held
            self.traded += sold
            self.wallet = 0.0

    def equity(self, price: float) -> float:
        return self.wallet + sum(g.cash for g in self.grids) + self.coins() * price

    def close(self, price: float) -> None:
        """Sell everything at the end."""

        for grid in self.grids:
            self.sell(grid, price, grid.coins)


class Holding(Account):
    """The control: all money in the coin from the first day to the last."""

    def __init__(self, price: float, cost: Mapping[str, float]):
        super().__init__(price, Setting("hold", 1.0, 1), cost, 0.0)
        self.invest(price)

    def invest(self, price: float) -> None:
        (grid,) = self.grids
        self.buy(grid, price, grid.cash)

    def move(self, price: float) -> None:
        return None

    def pay(self, rate: float, price: float) -> None:
        super().pay(rate, price)
        if self.wallet:  # Received funding buys more of the coin.
            self.grids[0].cash, self.wallet = self.wallet, 0.0
            self.invest(price)


@dataclass(frozen=True, slots=True)
class Result:
    daily: tuple[float, ...]
    average_exposure: float
    parts: dict[str, float]
    turnover: float
    finished: int
    fell_out: int
    grids_at_the_end: int


def run(series: shared.SymbolSeries, account: Account) -> Result:
    """Walk through the candles. A rising one is taken to go down first, a falling one up first."""

    due: dict[int, float] = {}
    for time, point in zip(payment_times(series.funding), series.funding, strict=True):
        bar = time // BAR_MS * BAR_MS
        due[bar] = due.get(bar, 0.0) + point.rate
    before, daily, exposure = 1.0, [], []
    last = series.candles[-1].time_ms
    for candle in series.candles:
        if candle.time_ms in due:  # It belongs to whoever held the coins until this moment.
            account.pay(due[candle.time_ms], candle.open)
        rises = candle.close >= candle.open
        account.move(candle.open)
        account.move(candle.low if rises else candle.high)
        account.move(candle.high if rises else candle.low)
        account.move(candle.close)
        if (candle.time_ms + BAR_MS) % DAY_MS == 0:
            exposure.append(account.coins() * candle.close / account.equity(candle.close))
            if candle.time_ms == last:
                account.close(candle.close)
            equity = account.equity(candle.close)
            if equity <= 0:
                raise DynamicGridError("simulated equity is not positive")
            daily.append(equity / before - 1)
            before = equity
    fees, slippage = account.traded * account.fee, account.traded * account.slippage
    return Result(
        daily=tuple(daily),
        average_exposure=statistics.fmean(exposure),
        parts={
            "price": before - 1 - account.funding + fees + slippage,
            "funding": account.funding,
            "fees": -fees,
            "slippage": -slippage,
        },
        turnover=account.traded,
        finished=account.finished,
        fell_out=account.fell_out,
        grids_at_the_end=len(account.grids),
    )


def _mean(rows: Sequence[Sequence[float]]) -> tuple[float, ...]:
    return tuple(statistics.fmean(values) for values in zip(*rows, strict=True))


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Run all settings on every coin together once. Nothing is selected from the result."""

    data, costs = proposal["data"], proposal["costs_bps_per_side"]
    if [item.symbol for item in series] != data["symbols"]:
        raise DynamicGridError("the coins differ from the plan")
    edges = [shared.utc_ms(v) for v in proposal["partitions"]["year_boundaries_utc"]]
    folds = tuple(zip(edges, edges[1:]))
    for item in series:
        times = [c.time_ms for c in item.candles]
        if times != list(range(edges[0], edges[-1], BAR_MS)):
            raise DynamicGridError("the candles do not cover exactly the planned years")
    members = settings(proposal)
    smallest = float(proposal["rules"]["smallest_new_grid"])

    def years(daily: Sequence[float]) -> list[float]:
        return [
            panel._compound_pct(daily[(a - edges[0]) // DAY_MS : (b - edges[0]) // DAY_MS])
            for a, b in folds
        ]

    def grids(cost: str) -> dict[tuple[str, str], Result]:
        return {
            (item.symbol, member.setting_id): run(
                item, Account(item.candles[0].open, member, costs[cost], smallest)
            )
            for item in series
            for member in members
        }

    results = grids("base")
    daily = _mean([r.daily for r in results.values()])
    stressed = panel._compound_pct(_mean([r.daily for r in grids("stress").values()]))
    holding = {
        item.symbol: run(item, Holding(item.candles[0].open, costs["base"])) for item in series
    }
    held = _mean([r.daily for r in holding.values()])

    policy, periods = policy_from_dict(edge_policy), proposal["decision"]["periods_per_year"]
    alpha = policy.alpha / proposal["strategy"]["versions_on_these_years"]
    bootstrap = stationary_bootstrap_mean_test(
        daily,
        samples=policy.bootstrap_samples,
        mean_block_length=policy.stationary_bootstrap_mean_block_length,
        seed=policy.deterministic_seed + 1,
    )
    total, drawdown, returns = panel._compound_pct(daily), shared._drawdown_pct(daily), years(daily)
    sharpe, held_sharpe = _sharpe(daily, periods), _sharpe(held, periods)
    checks = {
        "profit_in_every_year": min(returns) > 0,
        "profit_after_stress_costs": stressed > 0,
        "mean_return_is_significant": bootstrap["p_value"] <= alpha,
        "more_profit_than_holding": total > panel._compound_pct(held),
        "better_sharpe_than_holding": None not in (sharpe, held_sharpe) and sharpe > held_sharpe,
        "profit_exceeds_drawdown": total > drawdown,
    }
    outcome = proposal["strategy"]["outcome_if_passed"] if all(checks.values()) else "REJECT"
    return {
        "schema": "qookey-dynamic-grid-report-v0.1",
        "provider": data["provider"],
        "relabeled_as_pionex": False,
        "coverage": {"coins_with_candles": len(series)},
        "settings": {
            s.setting_id: {
                "line_distance": s.line_distance, "lines_each_side": s.lines_each_side,
            }
            for s in members
        },
        "setting_year_return_pct": {
            s.setting_id: years(_mean([results[item.symbol, s.setting_id].daily for item in series]))
            for s in members
        },
        "coin_year_return_pct": {
            item.symbol: years(_mean([results[item.symbol, s.setting_id].daily for s in members]))
            for item in series
        },
        "result": {
            "outcome": outcome,
            "checks": checks,
            "alpha_used": alpha,
            "year_return_pct": returns,
            "year_buy_and_hold_return_pct": years(held),
            "total_return_pct": total,
            "total_return_with_stress_costs_pct": stressed,
            "annualized_sharpe": sharpe,
            "daily_drawdown_pct": drawdown,
            "worst_day_pct": 100 * min(daily),
            "holding": {
                "total_return_pct": panel._compound_pct(held),
                "annualized_sharpe": held_sharpe,
                "daily_drawdown_pct": shared._drawdown_pct(held),
                "coin_year_return_pct": {k: years(r.daily) for k, r in holding.items()},
            },
            "average_exposure": statistics.fmean(r.average_exposure for r in results.values()),
            # In percent of the money at the start, as the mean of all accounts.
            "result_parts_pct": {
                name: 100 * statistics.fmean(r.parts[name] for r in results.values())
                for name in ("price", "funding", "fees", "slippage")
            },
            "average_yearly_turnover": statistics.fmean(r.turnover for r in results.values())
            / len(folds),
            "grids": {
                f"{symbol} {setting}": {
                    "reached_the_top": r.finished,
                    "fell_below_the_bottom": r.fell_out,
                    "open_at_the_end": r.grids_at_the_end,
                    "year_return_pct": years(r.daily),
                }
                for (symbol, setting), r in results.items()
            },
            "bootstrap": bootstrap,
        },
        "outcome": outcome,
        "authority": {name: False for name in proposal["authority"]},
    }
