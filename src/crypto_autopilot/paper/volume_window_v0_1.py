"""Closed-bar readiness for Paper, simulation and prospective evidence."""

from collections import deque
from dataclasses import replace
from fractions import Fraction

from crypto_autopilot.models import Candle
from crypto_autopilot.technical import TechnicalSnapshot, build_technical_series

_VOLUME_PERIOD = 20  # technical_analysis_v0_2.json, volume_sma20


def build_volume_checked_series(
    candles: list[Candle] | tuple[Candle, ...], interval: str,
) -> tuple[TechnicalSnapshot, ...]:
    """Keep volume evidence independent of bars outside the audited window.

    Add and remove the supplied numbers exactly. A rolling float difference
    can lose smaller values as an old spike leaves, or turn equal volumes
    into a below-average reading. Round only the two published fields.
    """
    series = list(build_technical_series(candles, interval))
    window: deque[Fraction] = deque()
    total = Fraction(0)
    for index, snapshot in enumerate(series):
        current = Fraction(snapshot.volume)
        window.append(current)
        total += current
        if len(window) < _VOLUME_PERIOD:
            continue
        if len(window) > _VOLUME_PERIOD:
            total -= window.popleft()

        average = total / _VOLUME_PERIOD
        # Keep a positive mean below float range distinct from observed zero.
        sma: float | None = float(average)
        if average and not sma:
            sma = None
        ratio = float(current / average) if sma else None
        if sma != snapshot.volume_sma20 or ratio != snapshot.volume_ratio:
            series[index] = replace(snapshot, volume_sma20=sma, volume_ratio=ratio)
    return tuple(series)
