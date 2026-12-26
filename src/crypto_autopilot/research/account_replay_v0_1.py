"""What a strategy that trades many coins returns for one account over one period."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Leg:
    market: str  # SPOT or PERP
    side: str  # LONG or SHORT
    notional: float  # At the entry, as a share of the account at the start of the period.


@dataclass(frozen=True, slots=True)
class Position:
    """One holding of one coin. `exited_ms` is None while it is open at the period's end.

    `net` is its result after all costs, as a share of the account at the start of the period.
    An open position is valued as if it had been closed at the end.
    """

    symbol: str
    legs: tuple[Leg, ...]
    entered_ms: int
    exited_ms: int | None
    net: float


@dataclass(frozen=True, slots=True)
class AccountRun:
    """One account over a period: its daily returns, its trades and the result of each coin."""

    daily_returns: tuple[float, ...]
    trades: float
    by_coin: Mapping[str, float]
    positions: tuple[Position, ...] = ()


# Runs the frozen strategy from a first moment to a last one, with "base" or "stress" costs and
# without the named coins. It uses nothing from after the last moment.
Replay = Callable[[int, int, str, frozenset[str]], AccountRun]
