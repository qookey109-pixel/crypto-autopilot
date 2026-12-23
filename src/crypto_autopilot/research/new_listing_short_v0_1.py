"""Sell every new perpetual short for two weeks and buy the older coins in the same amount.

A public study of all coins that Binance listed finds that they fall after their first day, and
that most of them fall far. Attention peaks at the listing, early owners sell, and before the
contract nobody could sell short. This plan tests whether that pays after funding and costs,
with the market risk removed. The result is never presented as a Pionex result.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from crypto_autopilot.lineage import sha256_json
from crypto_autopilot.research import coin_long_short_v0_1 as pairs
from crypto_autopilot.research import coin_rotation_v0_1 as rotation
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import trend_family_evaluation_v0_1 as shared

DAY_MS = panel.DAY_MS
Weights = rotation.Weights


@dataclass(frozen=True, slots=True)
class Setting:
    setting_id: str
    holding_days: int
    places: int


def settings(proposal: Mapping[str, Any]) -> tuple[Setting, ...]:
    grid = proposal["strategy"]["parameters"]
    if set(grid) != {"holding_days", "places"} or any(len(v) != 1 for v in grid.values()):
        raise pairs.CoinLongShortError("the settings differ from the plan")
    parameters = {name: values[0] for name, values in grid.items()}
    digest = sha256_json({"family": "new_listing_short", "parameters": parameters})
    return (Setting(f"nl-{digest[:12]}", **parameters),)


class Lane(rotation.Lane):
    """One unbroken stretch of one coin, with the traded value of its first whole day."""

    def __init__(self, coin: panel.Coin):
        super().__init__(coin)
        first_day = coin.series.candles[: panel.DAY_BARS]
        self.first_volume = sum(c.close * c.volume for c in first_day)


class Market(pairs.Market):
    """The new coins of each day, and the older ones that balance them."""

    def __init__(
        self,
        coins: Sequence[Lane],
        rules: Mapping[str, Any],
        days: range,
        *,
        listed: Mapping[str, str],
        first_day: int,
    ):
        super().__init__(coins, rules, days)
        self.new = tuple(
            i for i, lane in enumerate(self.lanes)
            if lane.first > first_day
            # A coin whose first months are missing is not new when its data begin.
            and _month(lane.first) == listed[lane.symbol]
            and lane.first_volume >= float(rules["minimum_first_day_volume_usd"])
        )

    def shorts(self, setting: Setting) -> list[Weights]:
        """Each new coin from the open after its first whole day, for `holding_days` days."""

        output = []
        for day in self.days:
            held = [
                i for i in self.new
                if 1 <= day - self.lanes[i].first <= setting.holding_days
                and day < self.lanes[i].after
            ]
            enough = len(self.open[day]) >= int(self.rules["minimum_ranked_coins"])
            share = 0.5 / max(setting.places, len(held)) if held and enough else 0.0
            output.append(dict.fromkeys(held, -share) if share else {})
        return output

    def sides(self, setting: Setting) -> tuple[list[Weights], list[Weights]]:
        short = self.shorts(setting)
        long = []
        for day, row in zip(self.days, short, strict=True):
            older = [i for i in self.open[day] if i not in row] if row else []
            amount = -sum(row.values()) / len(older) if older else 0.0
            long.append(dict.fromkeys(older, amount))
        return long, short


def _month(day: int) -> str:
    return datetime.fromtimestamp(day * DAY_MS / 1000, UTC).strftime("%Y-%m")


def _certainty(totals: Mapping[str, float]) -> float:
    """How far the average month lies above zero, in its own standard errors."""

    values = list(totals.values())
    spread = statistics.stdev(values) if len(values) > 1 else 0.0
    return statistics.fmean(values) / spread * math.sqrt(len(values)) if spread else 0.0


def older_coins_test(
    market: Market, weights: Sequence[Weights], *, samples: int, seed: int
) -> dict[str, Any]:
    """Sell a random older coin short in place of each new one, on the same days.

    Each short position is compared with all older coins on its days, so the market drops out.
    New coins move far more than older ones, and a wide spread alone would look like skill.
    The test therefore compares how certain the average month is, not how large. Costs are
    left out on both sides.
    """

    average: dict[int, float] = {}
    held: dict[int, list[tuple[int, float]]] = {}
    for day, row in zip(market.days, weights, strict=True):
        if row:
            average[day] = statistics.fmean(market.lanes[i].gain(day) for i in market.open[day])
        for i, weight in row.items():
            if weight < 0:
                held.setdefault(i, []).append((day, weight))

    def value(i: int, rows: Sequence[tuple[int, float]]) -> float:
        lane = market.lanes[i]
        return sum(weight * (lane.gain(day) - average[day]) for day, weight in rows)

    observed: dict[str, float] = {}
    choices: list[tuple[str, list[float]]] = []
    for i, rows in sorted(held.items()):
        month = _month(rows[0][0])
        observed[month] = observed.get(month, 0.0) + value(i, rows)
        others = [
            j for j in market.open[rows[0][0]]
            if all(market.lanes[j].trades_on(day) for day, _ in rows)
        ]
        choices.append((month, [value(j, rows) for j in others]))
    rng, at_least, drawn = random.Random(seed), 0, []
    certainty = _certainty(observed)
    for _ in range(samples):
        totals: dict[str, float] = {}
        for month, values in choices:
            totals[month] = totals.get(month, 0.0) + (rng.choice(values) if values else 0.0)
        drawn.append(sum(totals.values()))
        at_least += _certainty(totals) >= certainty
    return {
        "method": "certainty_of_random_older_coins_sold_short_on_the_same_days",
        "observed_mean_daily_return_before_costs": sum(observed.values()) / len(market.days),
        "random_mean_daily_return_before_costs": (
            statistics.fmean(drawn) / len(market.days) if drawn else 0.0
        ),
        "observed_certainty": certainty,
        "p_value": (at_least + 1) / (samples + 1),
        "samples": samples,
    }


def evaluate(
    *,
    series: Sequence[shared.SymbolSeries],
    proposal: Mapping[str, Any],
    registry_config: Mapping[str, Any],
    edge_policy: Mapping[str, Any],
    strategy_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Test the short sale of new coins once."""

    data = proposal["data"]
    listed = {coin["symbol"]: coin["first_month"] for coin in data["coins"]}
    first_day = shared.utc_ms(data["start_utc"]) // DAY_MS
    markets: list[Market] = []

    def market_of(lanes: Sequence[Lane], rules: Mapping[str, Any], days: range) -> Market:
        markets.append(Market(lanes, rules, days, listed=listed, first_day=first_day))
        return markets[-1]

    members = settings(proposal)
    report = pairs.evaluate_both_sides(
        series=series,
        proposal=proposal,
        edge_policy=edge_policy,
        members=members,
        lane=Lane,
        market_of=market_of,
        schema="qookey-new-listing-short-report-v0.1",
        with_new_coins=True,
        ranking_test=older_coins_test,
    )
    return {**report, "new_coins": _summary(markets[0], members[0], proposal)}


def _summary(market: Market, setting: Setting, proposal: Mapping[str, Any]) -> dict[str, Any]:
    """How the new coins moved while they were held. It decides nothing."""

    edges = [shared.utc_ms(v) // DAY_MS for v in proposal["partitions"]["year_boundaries_utc"]]
    rows = market.shorts(setting)
    held = [len(row) for row in rows]
    years = []
    for start, end in zip(edges, edges[1:]):
        moves = []
        for i in market.new:
            lane = market.lanes[i]
            first = lane.first + 1
            if start <= first < end and first < lane.after:
                last = min(first + setting.holding_days, lane.after, market.days.stop)
                value = 1.0
                for day in range(first, last):
                    value *= 1 + lane.moves[day - lane.first]
                moves.append(100 * (value - 1))
        years.append({
            "coins": len(moves),
            "average_price_change_pct": statistics.fmean(moves) if moves else None,
            "median_price_change_pct": statistics.median(moves) if moves else None,
        })
    return {
        "coins_sold_short": len({i for row in rows for i in row}),
        "years": years,
        "average_held": statistics.fmean(held),
        "most_held": max(held),
        "share_of_days_without_a_position": sum(n == 0 for n in held) / len(held),
    }
