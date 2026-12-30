"""Count TA-Lib's candlesticks on invented candles, with and without gaps between them.

Crypto trades all day, so an open usually equals the previous close. The counts behind the
crypto_note of each candlestick entry come from the first column. They say how often a shape
appears on random prices and nothing about profit. Needs requirements/knowledge-base.txt.
"""

from __future__ import annotations

import numpy as np
import talib

BARS = 300_000


def candles(gap: float, seed: int) -> tuple[np.ndarray, ...]:
    rng = np.random.default_rng(seed)
    rng.normal(0, 0.05, BARS)  # keeps the published counts reproducible
    scale = np.exp(rng.normal(0, 0.6, BARS)) * 0.004
    rows, price = np.empty((4, BARS)), 100.0
    for i in range(BARS):
        opened = price * np.exp(gap * rng.normal(0, 0.006))
        path = opened * np.exp(np.cumsum(rng.normal(0, scale[i], rng.integers(1, 9))))
        price = path[-1]
        rows[:, i] = opened, max(opened, path.max()), min(opened, path.min()), price
        if not 30 <= price <= 300:
            price = 100.0
    return tuple(np.round(rows, 2))


def main() -> int:
    without, with_gaps = candles(0, 1), candles(1, 2)
    print(f"{'function':22}{'no gaps':>10}{'gaps':>10}")
    for name in talib.get_function_groups()["Pattern Recognition"]:
        function = getattr(talib, name)
        counts = [np.count_nonzero(function(*data)) for data in (without, with_gaps)]
        print(f"{name:22}{counts[0]:>10}{counts[1]:>10}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
