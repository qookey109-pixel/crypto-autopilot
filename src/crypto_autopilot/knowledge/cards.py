"""Cards that say in which situation a tested strategy is worth using.

A card is a view of one cell of a strategy fit table: strategy, time frame and market
situation, with an optional coin. It adds no number of its own, so a strategy without a test
has no card. Only SUITABLE allows a research trade. Every other verdict, and a card past its
date, reads as "do not trade yet".
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from .bars import KnowledgeError

SUITABLE, NOT_SUITABLE = "SUITABLE", "NOT_SUITABLE"
UNPROVEN, TOO_FEW = "UNPROVEN", "TOO_FEW"
# The states of the table. A strategy that made money but not clearly more than luck is unproven.
VERDICTS = {"FIT": SUITABLE, "LOSS": NOT_SUITABLE, "UNCERTAIN": UNPROVEN, "TOO_FEW": TOO_FEW}
SITUATIONS = tuple(f"{way}_{pace}" for way in ("UP", "DOWN", "MIXED") for pace in ("ACTIVE", "QUIET"))
VALID_DAYS = 90
MINIMUM_COIN_TRADES = 30


@dataclass(frozen=True, slots=True)
class Card:
    strategy: str
    name: str
    period: str
    situation: str
    symbol: str | None
    verdict: str
    trades: int
    mean_r: float | None
    low_r: float | None
    years: tuple[tuple[int, float], ...]
    failed_checks: tuple[str, ...]
    coin_trades: int | None  # None: the table does not keep the coins of this cell
    coin_mean_r: float | None
    provider: str
    tested_years: tuple[str, ...]
    calculated_on: date
    review_by: date

    def allows_research_trade(self, today: date) -> bool:
        return self.verdict == SUITABLE and self.calculated_on <= today <= self.review_by


def card(
    table: Mapping[str, Any], strategy: str, period: str, situation: str, symbol: str | None = None
) -> Card:
    """Read one card. A coin can only lower the verdict of all coins, never raise it."""

    if situation not in SITUATIONS:
        raise KnowledgeError(f"unknown situation: {situation}")
    try:
        rows = table["periods"][period]
        cell = rows["situations"][situation]["results"][strategy]
        name = rows["strategies"][strategy]["name"]
    except KeyError as exc:
        raise KnowledgeError(f"not tested: {strategy} on {period}") from exc
    verdict = VERDICTS[cell["status"]]
    count, total = 0, 0.0
    if symbol is not None:
        own = rows["by_coin"].get(symbol, {}).get(strategy, {}).get(situation)
        if own:
            count, total = int(own[0]), float(own[1])
        if verdict == SUITABLE and count >= MINIMUM_COIN_TRADES and total <= 0:
            verdict = NOT_SUITABLE
    kept = rows.get("by_coin_kept") != "SUITABLE_ONLY" or cell["status"] == "FIT"
    made = date.fromisoformat(table["valid_from_utc"][:10])
    return Card(
        strategy=strategy,
        name=name,
        period=period,
        situation=situation,
        symbol=symbol,
        verdict=verdict,
        trades=cell["trades"],
        mean_r=cell["mean_r"] if cell["trades"] else None,
        low_r=cell["low_r"],
        years=tuple((int(n), float(mean)) for n, mean in cell["years"]),
        failed_checks=tuple(k for k, passed in cell["checks"].items() if not passed),
        coin_trades=count if symbol is None or kept else None,
        coin_mean_r=total / count if count else None,
        provider=rows["provider"],
        tested_years=tuple(v[:10] for v in rows["learning_years"]),
        calculated_on=made,
        review_by=made + timedelta(days=VALID_DAYS),
    )


def cards(table: Mapping[str, Any]) -> Iterator[Card]:
    """Every card of a table, for all coins together."""

    for period, rows in table["periods"].items():
        for strategy in rows["strategies"]:
            for situation in SITUATIONS:
                yield card(table, strategy, period, situation)
