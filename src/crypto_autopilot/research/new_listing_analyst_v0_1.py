"""The short sale of new coins as a later participant of the research league. Research only.

It sells every new Pionex perpetual short for two weeks and buys the league's coins in the
same amount. Rules and settings come unchanged from the finished evaluation on earlier years,
which it failed. Only the prices are new. It has its own start, so the other accounts and
their control never change because of it. No result here qualifies a strategy.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar

from crypto_autopilot.research import coin_long_short_v0_1 as pairs
from crypto_autopilot.research import new_listing_short_v0_1 as study
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import research_league_v0_1 as league
from crypto_autopilot.research import research_traders_v0_1 as base

STEP_MS, DAY_MS = base.STEP_MS, base.DAY_MS


@dataclass(frozen=True, slots=True)
class NewListingShort:
    analyst_id: str
    name: str
    candidate_id: str
    plan: Mapping[str, Any]
    exit_reason: ClassVar[str] = "new_listing"
    style: ClassVar[str] = "NEW_LISTING_SHORT"

    @property
    def setting(self) -> study.Setting:
        (setting,) = study.settings(self.plan)
        return setting


@dataclass(frozen=True, slots=True)
class NewCoin:
    """A perpetual that Pionex listed after the fixed list of known ones was read."""

    first_ms: int  # The start of its first whole UTC day.
    order_rule: Sequence[float]
    series: base.RunningSeries | None


def first_whole_day(listed_day_ms: int, first_candle_ms: int) -> int:
    return listed_day_ms if first_candle_ms == listed_day_ms else listed_day_ms + DAY_MS


def leaves_at(first_ms: int, holding_days: int) -> int:
    """The open at which the position ends. It begins one day after `first_ms`."""
    return first_ms + (1 + holding_days) * DAY_MS


class Market(league.RankingMarket):
    """The league's coins as the older ones, and the new coins beside them."""

    def __init__(
        self, series: league.Series, new: Mapping[str, NewCoin], *, rules: Mapping[str, Any],
        start_ms: int, end_ms: int,
    ):
        super().__init__(series, rules=rules, start_ms=start_ms, end_ms=end_ms)
        added = [league._whole_days(coin.series) for coin in new.values() if coin.series]
        self.series = [*self.series, *added]
        # Without an eligible month a new coin is never one of the older coins.
        lanes = [study.Lane(coin) for coin in
                 (*self.coins, *(panel.Coin(item, frozenset()) for item in added))]
        self.market = study.Market(
            lanes, rules, self.days, first_day=start_ms // DAY_MS - 1,
            # The caller has checked the listing day, which can lie in the month before.
            listed={lane.symbol: study._month(lane.first) for lane in lanes})

    def targets(self, analyst: NewListingShort) -> list[dict[int, float]]:
        return pairs._together(*self.market.sides(analyst.setting))


def account(
    analyst: NewListingShort, series: league.Series, new: Mapping[str, NewCoin], *,
    capital: float, start_ms: int, end_ms: int, cost: Mapping[str, float],
    ranking_rules: Mapping[str, Any], order_rules: Mapping[str, Sequence[float]],
    minimum_change_usd: float,
) -> dict[str, Any]:
    """The account counts the new coins as its trades. All older coins together are one hedge."""
    rules = {**ranking_rules,
             "minimum_first_day_volume_usd": analyst.plan["rules"]["minimum_first_day_volume_usd"]}
    row = league.ranking_account(
        analyst, Market(series, new, rules=rules, start_ms=start_ms, end_ms=end_ms),
        capital=capital, start_ms=start_ms, cost=cost, minimum_change_usd=minimum_change_usd,
        order_rules={**order_rules, **{coin: item.order_rule for coin, item in new.items()}})
    hedge = [trade for trade in (*row["open"], *row["closed"]) if trade["side"] == "LONG"]
    closed = [trade for trade in row["closed"] if trade["side"] == "SHORT"]
    return {
        **row, "startMs": start_ms, "open": [t for t in row["open"] if t["side"] == "SHORT"],
        "closed": closed, "closedCount": len(closed),
        "winCount": sum(trade["netPnlUsd"] > 0 for trade in closed),
        "hedgePnlUsd": round(sum(trade["netPnlUsd"] for trade in hedge), 4),
        "hedgeNotionalUsd": round(sum(t["notionalUsd"] for t in row["open"]
                                      if t["side"] == "LONG"), 4),
    }
