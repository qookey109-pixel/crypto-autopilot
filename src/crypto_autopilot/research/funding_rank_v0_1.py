"""Long the coins with the lowest funding and short those with the highest, in equal amounts.

A high funding rate means that many traders pay to be long. A published factor sells such coins
short, buys the others and collects the difference in funding. It needs no spot market, and the
two sides cancel most of the market risk. This plan takes that factor as it was published and
tests it on the years before its sample. The result is never presented as a Pionex result.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Mapping, Sequence
from itertools import accumulate, groupby
from typing import Any

from crypto_autopilot.research import coin_long_short_v0_1 as pairs
from crypto_autopilot.research import coin_rotation_v0_1 as rotation
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

DAY_MS = panel.DAY_MS
Weights = rotation.Weights


class Lane(rotation.Lane):
    """One unbroken stretch of one coin that is ranked by its funding."""

    def __init__(self, coin: panel.Coin):
        super().__init__(coin)
        points = coin.series.funding
        times = rotation.payment_times(points)
        self.payment_times = times
        paid = [0.0, *accumulate(point.rate for point in points)]
        # The sum of all rates that were published before a day opens. A payment at the
        # moment of the open is left out, because the order is placed at that moment.
        self.paid = [
            paid[bisect_left(times, (self.first + day) * DAY_MS)]
            for day in range(len(self.closes) + 1)
        ]

    def score(self, day: int, lookback: int) -> float | None:
        """Mean daily funding of the last days, turned around: the lowest rate ranks first."""

        today = day - self.first
        if today < lookback:
            return None
        # Rates have eight decimals. Rounding makes equal sums equal again.
        return -round(self.paid[today] - self.paid[today - lookback], 10) / lookback


def shares(scores: Mapping[int, float], places: int) -> dict[int, float]:
    """An equal share for each of the best places. Coins with the same score divide theirs.

    Many coins pay exactly the standard rate. Without this rule their names would decide.
    """

    output: dict[int, float] = {}
    left = places
    for _, same in groupby(sorted(scores, key=lambda i: (-scores[i], i)), key=scores.get):
        group = list(same)
        output.update(dict.fromkeys(group, min(left, len(group)) / len(group) / places))
        left -= len(group)
        if left <= 0:
            break
    return output


class Market(pairs.Market):
    def sides(self, setting: pairs.Setting) -> tuple[list[Weights], list[Weights]]:
        """Half of the account in the lowest funding and half short in the highest."""

        every_day = frozenset(self.days)
        ranked = {day: self.ranked(day, setting.lookback_days) for day in self.open}

        def side(sign: int) -> list[Weights]:
            def chosen(day: int) -> Weights:
                scores = {
                    i: sign * self.lanes[i].score(day, setting.lookback_days) for i in ranked[day]
                }
                return shares(scores, self.count(ranked[day], setting.side_share))

            rows = self.spread(chosen, every_day)
            return [{i: sign * w / 2 for i, w in row.items()} for row in rows]

        return side(1), side(-1)


def settings(proposal: Mapping[str, Any]) -> tuple[pairs.Setting, ...]:
    return pairs.settings(proposal, family="funding_rank", prefix="fr")


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Test the ranking by funding once."""

    return pairs.evaluate_both_sides(
        series=series,
        proposal=proposal,
        edge_policy=edge_policy,
        members=settings(proposal),
        lane=Lane,
        market_of=Market,
        schema="qookey-funding-rank-report-v0.1",
    )
