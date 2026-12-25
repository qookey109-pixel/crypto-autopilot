"""Buy coins that fell yesterday in quiet trading, and short coins that rose in quiet trading.

A published study finds that a price change on little trading is often taken back the next day,
because it came from someone who had to trade and not from news. It earns after costs in the
average of 80 exchanges, but loses on Binance alone. The strategy report of this project lists it
as untested. This plan tests the published rules once on all coins that have a perpetual, with
extra slippage. The result is never presented as a Pionex result.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import coin_long_short_v0_1 as pairs
from crypto_autopilot.research import coin_rotation_v0_1 as rotation
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

DAY_BARS = panel.DAY_BARS


@dataclass(frozen=True, slots=True)
class Setting:
    setting_id: str
    return_days: int
    volume_days: int
    groups: int


def settings(proposal: Mapping[str, Any]) -> tuple[Setting, ...]:
    grid, names = proposal["strategy"]["parameters"], ("return_days", "volume_days", "groups")
    if set(grid) != set(names) or any(len(values) != 1 for values in grid.values()):
        raise pairs.CoinLongShortError("the settings differ from the plan")
    parameters = {name: int(grid[name][0]) for name in names}
    digest = sha256_json({"family": "low_volume_reversal", "parameters": parameters})
    return (Setting(f"lv-{digest[:12]}", **parameters),)


def volume_shock(values: Sequence[float], window: int) -> float | None:
    """How unusual the last day's trading was for this coin.

    The log of that day over the average of the `window` days before it, divided by the standard
    deviation of the logs of those days.
    """

    if len(values) <= window:
        return None
    last, before = values[-1], values[-1 - window : -1]
    if last <= 0 or min(before) <= 0:
        return None
    spread = statistics.stdev(map(math.log, before))
    return math.log(last / statistics.fmean(before)) / spread if spread else None


class Lane(rotation.Lane):
    """One unbroken stretch of one coin, with the traded value of each day."""

    def __init__(self, coin: panel.Coin):
        super().__init__(coin)
        candles = coin.series.candles
        self.values = [
            sum(c.value for c in candles[i : i + DAY_BARS])
            for i in range(0, len(candles), DAY_BARS)
        ]

    def shock(self, day: int, window: int) -> float | None:
        """The trading of the last closed day, known at this day's open."""

        end = day - self.first
        return volume_shock(self.values[max(0, end - window - 1) : end], window) if end > 0 else None


class Market(pairs.Market):
    def quiet(self, day: int, setting: Setting) -> tuple[tuple[int, ...], tuple[int, ...]]:
        """The quiet part of the coins that fell most, and of those that rose most."""

        shocks = {i: self.lanes[i].shock(day, setting.volume_days) for i in self.open[day]}
        ranked = [i for i in self.ranked(day, setting.return_days) if shocks[i] is not None]
        if len(ranked) < int(self.rules["minimum_ranked_coins"]):
            return (), ()
        size = len(ranked) // setting.groups
        fewest = int(self.rules["minimum_held_coins"])

        def quietest(group: Sequence[int]) -> tuple[int, ...]:
            order = sorted(group, key=lambda i: (shocks[i], self.lanes[i].symbol))
            return tuple(order[: max(fewest, round(size / setting.groups))])

        return quietest(ranked[-size:]), quietest(ranked[:size])

    def sides(self, setting: Setting) -> tuple[list[pairs.Weights], list[pairs.Weights]]:
        """Half of the account long and half short, both renewed at every daily open."""

        every_day = frozenset(self.days)
        chosen = {day: self.quiet(day, setting) for day in self.open}

        def side(index: int, sign: int) -> list[pairs.Weights]:
            rows = self._spread(lambda day: chosen[day][index], every_day)
            return [{i: sign * w / 2 for i, w in row.items()} for row in rows]

        return side(0, 1), side(1, -1)


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Test the published reversal once."""

    if int(proposal["rules"]["days_to_replace_the_portfolio"]) != 1:
        raise pairs.CoinLongShortError("the reversal lasts one day")
    return pairs.evaluate_both_sides(
        series=series,
        proposal=proposal,
        edge_policy=edge_policy,
        members=settings(proposal),
        lane=Lane,
        market_of=Market,
        schema="qookey-low-volume-reversal-report-v0.1",
    )
