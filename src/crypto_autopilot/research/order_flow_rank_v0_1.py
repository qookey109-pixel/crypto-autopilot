"""Buy the coins that takers bought more than their price shows, and short the opposite ones.

A trade starts with a buyer or a seller who does not wait. A published study finds that coins
with much such buying in one week do better in the next, above all when the part that already
moved the price is taken out. Earlier plans ranked coins by price, funding or age, and none
looked at who started the trades. This plan tests the published ranking once on our own data,
with costs. The result is never presented as a Pionex result.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from crypto_autopilot.research import coin_long_short_v0_1 as pairs
from crypto_autopilot.research import coin_rotation_v0_1 as rotation
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared
from crypto_autopilot.research.pionex_all_coin_sources_v0_1 import TakerCandle

DAY_BARS = panel.DAY_BARS
WEEK = 7
SPREAD_DAYS = 30


def balance(bought: float, sold: float) -> float | None:
    """The log of taker buying over taker selling, or nothing when one of them is missing."""

    return math.log(bought / sold) if bought > 0 and sold > 0 else None


def weekly_flow(candles: Sequence[TakerCandle]) -> list[float | None]:
    """After each closed day, the balance of the last week in units of the usual daily spread."""

    bought, sold = [], []
    for i in range(0, len(candles), DAY_BARS):
        bars = candles[i : i + DAY_BARS]
        bought.append(sum(c.taker_buy_value for c in bars))
        sold.append(sum(c.value - c.taker_buy_value for c in bars))
    daily = [balance(*pair) for pair in zip(bought, sold, strict=True)]
    output: list[float | None] = []
    for day in range(len(daily)):
        month = daily[max(0, day - SPREAD_DAYS + 1) : day + 1]
        if len(month) < SPREAD_DAYS or None in month:
            output.append(None)
            continue
        spread = statistics.stdev(month)
        week = slice(day - WEEK + 1, day + 1)
        total = balance(sum(bought[week]), sum(sold[week]))
        output.append(total / spread if spread else None)
    return output


def beyond_the_price(
    flow: Sequence[float | None], move: Sequence[float | None]
) -> Iterator[float | None]:
    """The part of each value that the price change of the same week does not explain.

    The line between the two uses all days of the coin up to that one and no later day.
    """

    n, mean_x, mean_y, xx, xy = 0, 0.0, 0.0, 0.0, 0.0
    for y, x in zip(flow, move, strict=True):
        if x is None or y is None:
            yield None
            continue
        n += 1
        dx, dy = x - mean_x, y - mean_y
        mean_x += dx / n
        mean_y += dy / n
        xx += dx * (x - mean_x)
        xy += dx * (y - mean_y)
        yield y - mean_y - (xy / xx * (x - mean_x) if xx else 0.0)


class Lane(rotation.Lane):
    """One unbroken stretch of one coin that is ranked by its order flow."""

    def __init__(self, coin: panel.Coin):
        super().__init__(coin)
        moves = [
            math.log(close / self.closes[day - WEEK]) if day >= WEEK else None
            for day, close in enumerate(self.closes)
        ]
        self.scores = list(beyond_the_price(weekly_flow(coin.series.candles), moves))

    def score(self, day: int, lookback: int) -> float | None:
        """The buying of the last closed week, known at this day's open."""

        if lookback != WEEK:
            raise pairs.CoinLongShortError("the order flow is measured over one week")
        last = day - 1 - self.first
        return self.scores[last] if last >= 0 else None


def settings(proposal: Mapping[str, Any]) -> tuple[pairs.Setting, ...]:
    return pairs.settings(proposal, family="order_flow_rank", prefix="of")


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Test the ranking by order flow once."""

    return pairs.evaluate_both_sides(
        series=series,
        proposal=proposal,
        edge_policy=edge_policy,
        members=settings(proposal),
        lane=Lane,
        market_of=pairs.Market,
        schema="qookey-order-flow-rank-report-v0.1",
    )
