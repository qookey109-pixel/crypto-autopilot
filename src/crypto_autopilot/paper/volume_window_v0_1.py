"""Closed-bar readiness for Paper, simulation and prospective evidence."""

from dataclasses import replace

from crypto_autopilot.models import Candle
from crypto_autopilot.technical import TechnicalSnapshot, build_technical_series

_VOLUME_PERIOD = 20  # technical_analysis_v0_2.json, volume_sma20


def build_volume_checked_series(
    candles: list[Candle] | tuple[Candle, ...], interval: str,
) -> tuple[TechnicalSnapshot, ...]:
    """Reject a ratio over twenty observed zeros, regardless of earlier rounding.

    The shared rolling sum can retain a positive residue after fractional
    volumes leave the window. Count exact zeros on the audited prefix only.
    Never use a tolerance that would discard small positive observations.
    """
    series = list(build_technical_series(candles, interval))
    quiet = 0
    for index, snapshot in enumerate(series):
        quiet = quiet + 1 if snapshot.volume == 0 else 0
        if quiet >= _VOLUME_PERIOD and snapshot.volume_sma20 != 0:
            series[index] = replace(snapshot, volume_sma20=0.0, volume_ratio=None)
    return tuple(series)
